"""AI Orchestrator uniting PersonManager, FaceEngine, and PlateEngine."""
from __future__ import annotations

import io
import logging
from typing import Dict, Any, List, Optional
from PIL import Image, ImageDraw, ImageFont

from .person_manager import PersonManager
from .face import FaceEngine, FaceResult
from .plate import PlateEngine, PlateResult

_LOGGER = logging.getLogger(__name__)


class RecognitionResult:
    """Holds the complete result of an image scan."""

    def __init__(
        self,
        faces: List[FaceResult],
        plates: List[PlateResult],
        matched_persons: List[str],
        annotated_image_bytes: Optional[bytes] = None,
    ) -> None:
        self.faces = faces
        self.plates = plates
        self.matched_persons = matched_persons
        self.annotated_image_bytes = annotated_image_bytes

    @property
    def has_detection(self) -> bool:
        """Return True if any face or plate was found."""
        return bool(self.faces or self.plates)

    def to_dict(self) -> Dict[str, Any]:
        """Convert results to a dict for HA attributes & events."""
        return {
            "faces": [f.to_dict() for f in self.faces],
            "plates": [p.to_dict() for p in self.plates],
            "matched_persons": self.matched_persons,
        }


class RecognitionOrchestrator:
    """Coordinates face and license plate recognition."""

    def __init__(
        self,
        hass,
        models_dir: str,
        faces_dir: str,
        plate_mappings: Dict[str, str],
        face_confidence: float = 0.60,
        plate_confidence: float = 0.60,
    ) -> None:
        """Initialize Orchestrator."""
        self.hass = hass
        self.models_dir = models_dir
        self.face_confidence = face_confidence
        self.plate_confidence = plate_confidence

        self.person_manager = PersonManager(hass, faces_dir, plate_mappings)
        self.face_engine = FaceEngine(models_dir)
        self.plate_engine = PlateEngine(models_dir)

    async def async_initialize(self) -> None:
        """Initialize models and load face database."""
        await self.hass.async_add_executor_job(self._init_sync)
        await self.person_manager.async_load_faces(self.face_engine)

    def _init_sync(self) -> None:
        """Synchronous initialization."""
        self.face_engine.initialize()
        self.plate_engine.initialize()

    def process_image(
        self, image_bytes: bytes, draw_annotations: bool = True
    ) -> RecognitionResult:
        """Process image bytes synchronously in executor thread."""
        try:
            image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        except Exception as err:
            _LOGGER.error("Failed to decode image bytes: %s", err)
            return RecognitionResult([], [], [])

        matched_persons = set()

        # 1. Face Recognition
        face_results = self.face_engine.detect_and_recognize(
            image, min_confidence=self.face_confidence
        )
        for face in face_results:
            if face.embedding is not None:
                person, sim = self.person_manager.match_face(
                    face.embedding, threshold=self.face_confidence
                )
                if person:
                    face.person_name = person
                    face.confidence = sim
                    matched_persons.add(person)
                else:
                    face.person_name = "Unknown"

        # 2. License Plate Recognition
        plate_results = self.plate_engine.detect_plates(
            image, min_confidence=self.plate_confidence
        )
        for plate in plate_results:
            person, normalized_plate = self.person_manager.match_plate(plate.plate_text)
            plate.plate_text = normalized_plate
            if person:
                plate.person_name = person
                matched_persons.add(person)
            else:
                plate.person_name = "Unknown"

        # 3. Optional Annotation Drawing
        annotated_bytes = None
        if draw_annotations and (face_results or plate_results):
            annotated_bytes = self._draw_annotations(image, face_results, plate_results)

        return RecognitionResult(
            faces=face_results,
            plates=plate_results,
            matched_persons=sorted(list(matched_persons)),
            annotated_image_bytes=annotated_bytes,
        )

    def _draw_annotations(
        self,
        image: Image.Image,
        faces: List[FaceResult],
        plates: List[PlateResult],
    ) -> bytes:
        """Draw bounding boxes and labels on image."""
        annotated = image.copy()
        draw = ImageDraw.Draw(annotated)

        # Draw faces in Green (if known) or Yellow (if unknown)
        for face in faces:
            x, y, w, h = face.bbox
            color = (46, 204, 113) if face.person_name != "Unknown" else (241, 196, 15)
            draw.rectangle([x, y, x + w, y + h], outline=color, width=3)
            label = f"{face.person_name} ({int(face.confidence * 100)}%)"
            draw.rectangle([x, max(0, y - 20), x + len(label) * 8 + 6, y], fill=color)
            draw.text((x + 3, max(0, y - 18)), label, fill=(0, 0, 0))

        # Draw plates in Blue (if known) or Orange (if unknown)
        for plate in plates:
            x, y, w, h = plate.bbox
            color = (52, 152, 219) if plate.person_name != "Unknown" else (230, 126, 34)
            draw.rectangle([x, y, x + w, y + h], outline=color, width=3)
            label = f"{plate.plate_text}"
            if plate.person_name != "Unknown":
                label += f" ({plate.person_name})"
            draw.rectangle([x, max(0, y - 20), x + len(label) * 8 + 6, y], fill=color)
            draw.text((x + 3, max(0, y - 18)), label, fill=(0, 0, 0))

        buf = io.BytesIO()
        annotated.save(buf, format="JPEG", quality=85)
        return buf.getvalue()
