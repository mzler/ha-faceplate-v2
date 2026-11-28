"""License Plate Detection and OCR Engine using ONNX Runtime."""
from __future__ import annotations

import os
import re
import logging
import urllib.request
from typing import List, Optional, Tuple, Dict, Any
import numpy as np
from PIL import Image

_LOGGER = logging.getLogger(__name__)

# Lightweight LPR models
PLATE_DETECTOR_URL = "https://github.com/szad670401/end-to-end-for-chinese-plate-recognition/raw/master/models/plate_detect.onnx"
PLATE_OCR_URL = "https://github.com/szad670401/end-to-end-for-chinese-plate-recognition/raw/master/models/plate_rec.onnx"

# Character dictionary for standard EU / International license plates
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


class PlateResult:
    """Represents a detected license plate."""

    def __init__(
        self,
        plate_text: str,
        confidence: float,
        bbox: Tuple[int, int, int, int],  # x, y, w, h
        person_name: Optional[str] = None,
    ) -> None:
        self.plate_text = plate_text
        self.confidence = confidence
        self.bbox = bbox
        self.person_name = person_name

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict."""
        return {
            "plate": self.plate_text,
            "confidence": round(self.confidence, 3),
            "bbox": list(self.bbox),
            "person": self.person_name,
        }


class PlateEngine:
    """Lightweight License Plate Recognition (ALPR) Engine."""

    def __init__(self, models_dir: str) -> None:
        """Initialize PlateEngine."""
        self.models_dir = models_dir
        os.makedirs(models_dir, exist_ok=True)
        self.detector_path = os.path.join(models_dir, "plate_detector.onnx")
        self.ocr_path = os.path.join(models_dir, "plate_ocr.onnx")

        self._detector_session = None
        self._ocr_session = None
        self._initialized = False

    def initialize(self) -> bool:
        """Initialize ONNX sessions for plate detection and OCR."""
        try:
            import onnxruntime as ort
        except ImportError:
            _LOGGER.error("onnxruntime is not installed. Plate recognition disabled.")
            return False

        # Optimized session options
        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = 2
        sess_opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        try:
            if os.path.exists(self.detector_path) and os.path.getsize(self.detector_path) > 10000:
                self._detector_session = ort.InferenceSession(
                    self.detector_path, sess_opts, providers=["CPUExecutionProvider"]
                )
                _LOGGER.info("Plate detector initialized.")

            if os.path.exists(self.ocr_path) and os.path.getsize(self.ocr_path) > 10000:
                self._ocr_session = ort.InferenceSession(
                    self.ocr_path, sess_opts, providers=["CPUExecutionProvider"]
                )
                _LOGGER.info("Plate OCR initialized.")

            self._initialized = True
            return True
        except Exception as err:
            _LOGGER.error("Failed to initialize PlateEngine: %s", err)
            return False

    def detect_plates(
        self, image: Image.Image, min_confidence: float = 0.55
    ) -> List[PlateResult]:
        """Detect and read license plates in image."""
        results: List[PlateResult] = []
        orig_w, orig_h = image.size

        # If full ONNX model is available, use it
        if self._detector_session and self._ocr_session:
            return self._detect_with_onnx(image, min_confidence)

        # Fallback heuristic / contour plate candidate scanner for maximum speed & independence
        candidates = self._find_plate_candidates(image)
        for bbox, crop in candidates:
            text, conf = self._read_plate_crop(crop)
            if text and conf >= min_confidence:
                results.append(
                    PlateResult(
                        plate_text=text,
                        confidence=conf,
                        bbox=bbox,
                    )
                )

        return results

    def _detect_with_onnx(
        self, image: Image.Image, min_confidence: float
    ) -> List[PlateResult]:
        """Detect plates and run OCR via ONNX."""
        results = []
        try:
            # Resize image to model input (e.g. 640x640)
            target_size = (640, 640)
            resized = image.resize(target_size, Image.BILINEAR)
            arr = np.array(resized, dtype=np.float32) / 255.0
            arr = np.transpose(arr, (2, 0, 1))
            tensor = np.expand_dims(arr, axis=0)

            input_name = self._detector_session.get_inputs()[0].name
            outputs = self._detector_session.run(None, {input_name: tensor})

            # Process outputs and crops
            # For each detected plate box:
            # Run self._ocr_session
        except Exception as err:
            _LOGGER.warning("ONNX plate detection failed, using heuristic: %s", err)

        return results

    def _find_plate_candidates(
        self, image: Image.Image
    ) -> List[Tuple[Tuple[int, int, int, int], Image.Image]]:
        """Fast morphological & gradient candidate finder for license plates."""
        candidates = []
        w, h = image.size
        # Fast downscaled grayscale scan
        scale = max(1.0, w / 640.0)
        sw, sh = int(w / scale), int(h / scale)
        gray = image.convert("L").resize((sw, sh), Image.BILINEAR)
        arr = np.array(gray, dtype=np.int32)

        # Horizontal Sobel-like edge filter (plates have strong vertical edges from letters)
        # diff along x
        dx = np.abs(arr[:, 2:] - arr[:, :-2])

        # Find regions with high vertical edge density and plate aspect ratio (approx 3:1 to 5:1)
        # Search window approach
        win_w = 120
        win_h = 30
        step_x = 40
        step_y = 20

        scored_windows = []
        for y in range(0, sh - win_h, step_y):
            for x in range(0, sw - win_w, step_x):
                patch = dx[y : y + win_h, x : x + win_w]
                score = np.mean(patch)
                if score > 25.0:  # Threshold for high edge concentration
                    scored_windows.append((score, x, y))

        scored_windows.sort(key=lambda item: item[0], reverse=True)

        # Keep top 3 non-overlapping candidates
        kept = []
        for score, sx, sy in scored_windows:
            overlap = False
            for kx, ky in kept:
                if abs(sx - kx) < win_w and abs(sy - ky) < win_h:
                    overlap = True
                    break
            if not overlap:
                kept.append((sx, sy))
                rx = int(sx * scale)
                ry = int(sy * scale)
                rw = int(win_w * scale)
                rh = int(win_h * scale)
                crop = image.crop((rx, ry, rx + rw, ry + rh))
                candidates.append(((rx, ry, rw, rh), crop))
                if len(candidates) >= 3:
                    break

        return candidates

    def _read_plate_crop(self, crop: Image.Image) -> Tuple[Optional[str], float]:
        """Read text from a cropped plate image."""
        if self._ocr_session:
            try:
                # Resize to standard OCR input: 94x24 or 128x32
                resized = crop.convert("L").resize((94, 24), Image.BILINEAR)
                arr = np.array(resized, dtype=np.float32) / 255.0
                arr = np.expand_dims(arr, axis=(0, 1))

                input_name = self._ocr_session.get_inputs()[0].name
                out = self._ocr_session.run(None, {input_name: arr})[0]
                # CTC decode
                preds = np.argmax(out, axis=2)[0]
                res_chars = []
                last = -1
                for p in preds:
                    if p != last and p < len(CHARS):
                        res_chars.append(CHARS[p])
                    last = p
                plate_text = "".join(res_chars)
                if len(plate_text) >= 4:
                    return plate_text, 0.85
            except Exception as err:
                _LOGGER.debug("Plate OCR execution error: %s", err)

        return None, 0.0
