"""Person and Plate Manager for Plate & Face Recognition integration."""
from __future__ import annotations

import os
import json
import logging
import re
from typing import Dict, List, Optional, Tuple
import numpy as np

_LOGGER = logging.getLogger(__name__)


def normalize_plate(plate: str) -> str:
    """Normalize a license plate string (remove spaces, hyphens, uppercase)."""
    if not plate:
        return ""
    return re.sub(r"[^A-Za-z0-9]", "", plate).upper()


class PersonManager:
    """Manages known persons, face embeddings, and license plates."""

    def __init__(self, hass, faces_dir: str, plate_mappings: Dict[str, str] = None) -> None:
        """Initialize PersonManager."""
        self.hass = hass
        self.faces_dir = hass.config.path(faces_dir) if faces_dir else hass.config.path("faces")
        # plate_mappings is { "normalized_plate": "person_name" }
        self._plate_mappings: Dict[str, str] = {}
        if plate_mappings:
            for plate, person in plate_mappings.items():
                self.register_plate(plate, person)

        # { person_name: [list of normalized embeddings (np.ndarray)] }
        self._face_database: Dict[str, List[np.ndarray]] = {}
        self._cache_file = os.path.join(self.faces_dir, ".embeddings_cache.json")

    @property
    def known_persons(self) -> List[str]:
        """Return list of known person names."""
        persons = set(self._face_database.keys())
        persons.update(self._plate_mappings.values())
        return sorted(list(persons))

    def register_plate(self, plate: str, person: str) -> None:
        """Register a license plate for a person."""
        clean = normalize_plate(plate)
        if clean:
            self._plate_mappings[clean] = person.strip()
            _LOGGER.debug("Registered plate %s for %s", clean, person)

    def unregister_plate(self, plate: str) -> None:
        """Unregister a license plate."""
        clean = normalize_plate(plate)
        self._plate_mappings.pop(clean, None)

    def match_plate(self, raw_plate: str) -> Tuple[Optional[str], str]:
        """Match a detected raw plate to a person.

        Returns (person_name or None, normalized_plate)
        """
        clean = normalize_plate(raw_plate)
        if not clean:
            return None, ""

        # Direct match
        if clean in self._plate_mappings:
            return self._plate_mappings[clean], clean

        # Partial match / fuzzy match (allow 1 character diff for OCR errors)
        for known_plate, person in self._plate_mappings.items():
            if len(known_plate) == len(clean):
                diffs = sum(1 for a, b in zip(known_plate, clean) if a != b)
                if diffs <= 1:
                    _LOGGER.info(
                        "Fuzzy matched plate %s to registered %s (%s)",
                        clean,
                        known_plate,
                        person,
                    )
                    return person, known_plate

        return None, clean

    def match_face(
        self, query_embedding: np.ndarray, threshold: float = 0.60
    ) -> Tuple[Optional[str], float]:
        """Match a face embedding against known face embeddings.

        Returns (person_name or None, max_similarity)
        """
        if query_embedding is None or not self._face_database:
            return None, 0.0

        best_person = None
        best_similarity = -1.0

        # Normalize query embedding
        norm = np.linalg.norm(query_embedding)
        if norm > 0:
            query_embedding = query_embedding / norm

        for person, embeddings in self._face_database.items():
            for emb in embeddings:
                # Cosine similarity
                sim = float(np.dot(query_embedding, emb))
                if sim > best_similarity:
                    best_similarity = sim
                    if sim >= threshold:
                        best_person = person

        return best_person, max(0.0, best_similarity)

    async def async_load_faces(self, face_engine) -> None:
        """Load and compute face embeddings for all persons in faces_dir."""
        await self.hass.async_add_executor_job(self._sync_load_faces, face_engine)

    def _sync_load_faces(self, face_engine) -> None:
        """Synchronous face loading executed in executor thread."""
        if not os.path.exists(self.faces_dir):
            try:
                os.makedirs(self.faces_dir, exist_ok=True)
                _LOGGER.info("Created faces directory at %s", self.faces_dir)
            except Exception as err:
                _LOGGER.error("Could not create faces directory %s: %s", self.faces_dir, err)
                return

        cache_data = {}
        if os.path.exists(self._cache_file):
            try:
                with open(self._cache_file, "r", encoding="utf-8") as f:
                    cache_data = json.load(f)
            except Exception:
                cache_data = {}

        new_cache = {}
        new_database: Dict[str, List[np.ndarray]] = {}

        # Scan subdirectories: faces/<person_name>/*.jpg
        for entry in os.scandir(self.faces_dir):
            if entry.is_dir() and not entry.name.startswith("."):
                person_name = entry.name
                person_embeddings: List[np.ndarray] = []

                for img_file in os.scandir(entry.path):
                    if img_file.is_file() and img_file.name.lower().endswith(
                        (".jpg", ".jpeg", ".png", ".webp")
                    ):
                        mtime = os.path.getmtime(img_file.path)
                        cache_key = f"{person_name}/{img_file.name}"

                        # Check cache validity
                        if (
                            cache_key in cache_data
                            and cache_data[cache_key].get("mtime") == mtime
                        ):
                            emb = np.array(cache_data[cache_key]["embedding"], dtype=np.float32)
                            person_embeddings.append(emb)
                            new_cache[cache_key] = cache_data[cache_key]
                        else:
                            # Compute embedding using face engine
                            emb = face_engine.extract_embedding_from_file(img_file.path)
                            if emb is not None:
                                norm = np.linalg.norm(emb)
                                if norm > 0:
                                    emb = emb / norm
                                person_embeddings.append(emb)
                                new_cache[cache_key] = {
                                    "mtime": mtime,
                                    "embedding": emb.tolist(),
                                }
                                _LOGGER.debug(
                                    "Extracted embedding for %s from %s",
                                    person_name,
                                    img_file.name,
                                )

                if person_embeddings:
                    new_database[person_name] = person_embeddings
                    _LOGGER.info(
                        "Loaded %d face template(s) for %s",
                        len(person_embeddings),
                        person_name,
                    )

        self._face_database = new_database

        # Save updated cache
        try:
            with open(self._cache_file, "w", encoding="utf-8") as f:
                json.dump(new_cache, f)
        except Exception as err:
            _LOGGER.warning("Failed to save face cache: %s", err)
