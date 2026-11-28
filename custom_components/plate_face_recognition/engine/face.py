"""Face detection and recognition engine using ONNX Runtime."""
from __future__ import annotations

import os
import logging
import urllib.request
from typing import List, Optional, Tuple, Dict, Any
import numpy as np
from PIL import Image

_LOGGER = logging.getLogger(__name__)

# Model download URLs for lightweight models (optimized for ARM64 CM4)
YUNET_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
MOBILEFACENET_URL = "https://github.com/sirius-ai/MobileFaceNet_TF/raw/master/model/mobilefacenet.onnx"


class FaceResult:
    """Represents a detected face."""

    def __init__(
        self,
        bbox: Tuple[int, int, int, int],  # x, y, w, h
        confidence: float,
        embedding: Optional[np.ndarray] = None,
        person_name: Optional[str] = None,
    ) -> None:
        self.bbox = bbox
        self.confidence = confidence
        self.embedding = embedding
        self.person_name = person_name

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict."""
        return {
            "bbox": list(self.bbox),
            "confidence": round(self.confidence, 3),
            "person": self.person_name,
        }


class FaceEngine:
    """Lightweight Face Detection and Recognition Engine."""

    def __init__(self, models_dir: str) -> None:
        """Initialize FaceEngine."""
        self.models_dir = models_dir
        os.makedirs(models_dir, exist_ok=True)
        self.detector_path = os.path.join(models_dir, "face_detection_yunet.onnx")
        self.recognizer_path = os.path.join(models_dir, "mobilefacenet.onnx")

        self._detector_session = None
        self._recognizer_session = None
        self._initialized = False

    def initialize(self) -> bool:
        """Download models if missing and initialize ONNX sessions."""
        try:
            import onnxruntime as ort
        except ImportError:
            _LOGGER.error("onnxruntime is not installed. Face recognition disabled.")
            return False

        # Download models if needed
        self._ensure_model(self.detector_path, YUNET_URL, "YuNet Face Detector")
        self._ensure_model(self.recognizer_path, MOBILEFACENET_URL, "MobileFaceNet Recognizer")

        # Session options optimized for ARM64 CPU
        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = 2
        sess_opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        try:
            if os.path.exists(self.detector_path) and os.path.getsize(self.detector_path) > 10000:
                self._detector_session = ort.InferenceSession(
                    self.detector_path, sess_opts, providers=["CPUExecutionProvider"]
                )
                _LOGGER.info("YuNet face detector initialized.")

            if os.path.exists(self.recognizer_path) and os.path.getsize(self.recognizer_path) > 10000:
                self._recognizer_session = ort.InferenceSession(
                    self.recognizer_path, sess_opts, providers=["CPUExecutionProvider"]
                )
                _LOGGER.info("MobileFaceNet recognizer initialized.")

            self._initialized = (self._detector_session is not None) or (
                self._recognizer_session is not None
            )
            return self._initialized
        except Exception as err:
            _LOGGER.error("Failed to initialize FaceEngine ONNX sessions: %s", err)
            return False

    def _ensure_model(self, path: str, url: str, name: str) -> None:
        """Ensure model file exists or download it."""
        if not os.path.exists(path) or os.path.getsize(path) < 10000:
            _LOGGER.info("Downloading %s to %s...", name, path)
            try:
                urllib.request.urlretrieve(url, path)
                _LOGGER.info("Downloaded %s successfully.", name)
            except Exception as err:
                _LOGGER.warning("Could not download %s from %s: %s", name, url, err)

    def extract_embedding_from_file(self, img_path: str) -> Optional[np.ndarray]:
        """Extract embedding from an image file (e.g. from faces folder)."""
        try:
            img = Image.open(img_path).convert("RGB")
            # Detect face in image
            faces = self.detect_and_recognize(img)
            if faces:
                return faces[0].embedding

            # If no face detected by detector, use whole cropped image (assumed portrait)
            return self._compute_embedding(img)
        except Exception as err:
            _LOGGER.error("Error extracting embedding from %s: %s", img_path, err)
            return None

    def _compute_embedding(self, face_img: Image.Image) -> Optional[np.ndarray]:
        """Compute embedding from a cropped face image (112x112)."""
        if not self._recognizer_session:
            return None

        try:
            face_resized = face_img.resize((112, 112), Image.BILINEAR)
            arr = np.array(face_resized, dtype=np.float32)

            # MobileFaceNet expects RGB, normalized (x - 127.5)/128.0 or standard normalization
            arr = (arr - 127.5) / 128.0
            # [112, 112, 3] -> [1, 3, 112, 112]
            arr = np.transpose(arr, (2, 0, 1))
            input_tensor = np.expand_dims(arr, axis=0)

            input_name = self._recognizer_session.get_inputs()[0].name
            outputs = self._recognizer_session.run(None, {input_name: input_tensor})
            emb = outputs[0].flatten()

            norm = np.linalg.norm(emb)
            if norm > 0:
                emb = emb / norm
            return emb
        except Exception as err:
            _LOGGER.error("Error computing face embedding: %s", err)
            return None

    def detect_and_recognize(
        self, image: Image.Image, min_confidence: float = 0.55
    ) -> List[FaceResult]:
        """Detect faces in an image and compute embeddings."""
        results: List[FaceResult] = []
        orig_w, orig_h = image.size

        # If detector is not available, we can't detect
        if not self._detector_session:
            return results

        try:
            # Resize image for fast detection on CM4 (320x320 or 640x640)
            target_w, target_h = 320, 320
            resized = image.resize((target_w, target_h), Image.BILINEAR)
            img_arr = np.array(resized, dtype=np.float32)

            # YuNet expects [1, 3, H, W] in BGR or RGB depending on export
            input_tensor = np.transpose(img_arr, (2, 0, 1))
            input_tensor = np.expand_dims(input_tensor, axis=0)

            input_name = self._detector_session.get_inputs()[0].name
            output_names = [o.name for o in self._detector_session.get_outputs()]
            detections = self._detector_session.run(output_names, {input_name: input_tensor})

            # Parse detections: output shape is typically [N, 15] or [1, N, 15]
            # [x, y, w, h, x_re, y_re, x_le, y_le, x_nt, y_nt, x_rcm, y_rcm, x_lcm, y_lcm, score]
            raw_dets = detections[0]
            if len(raw_dets.shape) == 3:
                raw_dets = raw_dets[0]

            scale_x = orig_w / float(target_w)
            scale_y = orig_h / float(target_h)

            for det in raw_dets:
                score = float(det[-1]) if len(det) > 4 else 0.0
                if score < min_confidence:
                    continue

                rx, ry, rw, rh = det[0], det[1], det[2], det[3]
                # Scale back to original resolution
                x = max(0, int(rx * scale_x))
                y = max(0, int(ry * scale_y))
                w = min(orig_w - x, int(rw * scale_x))
                h = min(orig_h - y, int(rh * scale_y))

                if w < 20 or h < 20:
                    continue

                # Crop face with slight margin for embedding
                pad_w = int(w * 0.1)
                pad_h = int(h * 0.1)
                cx1 = max(0, x - pad_w)
                cy1 = max(0, y - pad_h)
                cx2 = min(orig_w, x + w + pad_w)
                cy2 = min(orig_h, y + h + pad_h)

                crop = image.crop((cx1, cy1, cx2, cy2))
                emb = self._compute_embedding(crop)

                results.append(
                    FaceResult(
                        bbox=(x, y, w, h),
                        confidence=score,
                        embedding=emb,
                    )
                )

        except Exception as err:
            _LOGGER.error("Face detection error: %s", err)

        return results
