"""Coordinator managing camera capture, motion triggers, and event dispatching."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.components.camera import async_get_image
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import (
    DOMAIN,
    CONF_CAMERA_ENTITY,
    CONF_TRIGGER_ENTITY,
    CONF_MODE,
    CONF_BURST_COUNT,
    CONF_BURST_INTERVAL,
    CONF_INTERVAL,
    MODE_TRIGGER,
    MODE_INTERVAL,
    EVENT_DETECTION,
    DEFAULT_BURST_COUNT,
    DEFAULT_BURST_INTERVAL,
    DEFAULT_INTERVAL,
)
from .engine.orchestrator import RecognitionOrchestrator, RecognitionResult

_LOGGER = logging.getLogger(__name__)


class RecognitionCoordinator:
    """Coordinates camera capture, detection, and updates."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        config: Dict[str, Any],
        orchestrator: RecognitionOrchestrator,
    ) -> None:
        """Initialize coordinator."""
        self.hass = hass
        self.entry_id = entry_id
        self.config = config
        self.orchestrator = orchestrator

        self.camera_entity = config[CONF_CAMERA_ENTITY]
        self.trigger_entity = config.get(CONF_TRIGGER_ENTITY)
        self.mode = config.get(CONF_MODE, MODE_TRIGGER)
        self.burst_count = config.get(CONF_BURST_COUNT, DEFAULT_BURST_COUNT)
        self.burst_interval = config.get(CONF_BURST_INTERVAL, DEFAULT_BURST_INTERVAL)
        self.interval = config.get(CONF_INTERVAL, DEFAULT_INTERVAL)

        self._unsub_listeners = []
        self._is_processing = False
        self.last_result: Optional[RecognitionResult] = None
        self.last_plate: Optional[str] = None
        self.last_plate_person: Optional[str] = None
        self.last_face_person: Optional[str] = None
        self.last_detection_time: Optional[datetime] = None
        self.last_annotated_image: Optional[bytes] = None

    async def async_setup(self) -> None:
        """Start tracking triggers or intervals."""
        if self.mode == MODE_TRIGGER and self.trigger_entity:
            _LOGGER.info(
                "Configured trigger entity %s for camera %s",
                self.trigger_entity,
                self.camera_entity,
            )

            @callback
            def _state_changed_listener(event):
                new_state = event.data.get("new_state")
                if new_state is None:
                    return

                # Check if state changed to 'on' (motion detected)
                if new_state.state == "on":
                    _LOGGER.info(
                        "Motion trigger fired by %s! Starting burst capture for %s",
                        self.trigger_entity,
                        self.camera_entity,
                    )
                    self.hass.async_create_task(self.async_trigger_burst())

            unsub = async_track_state_change_event(
                self.hass, [self.trigger_entity], _state_changed_listener
            )
            self._unsub_listeners.append(unsub)

        elif self.mode == MODE_INTERVAL:
            from datetime import timedelta

            _LOGGER.info(
                "Configured interval polling (%ds) for camera %s",
                self.interval,
                self.camera_entity,
            )

            async def _interval_listener(_now):
                await self.async_scan_once()

            unsub = async_track_time_interval(
                self.hass, _interval_listener, timedelta(seconds=self.interval)
            )
            self._unsub_listeners.append(unsub)

    async def async_unload(self) -> None:
        """Unsubscribe all listeners."""
        for unsub in self._unsub_listeners:
            unsub()
        self._unsub_listeners.clear()

    async def async_trigger_burst(self) -> None:
        """Execute a burst of frame captures upon motion trigger."""
        if self._is_processing:
            _LOGGER.debug("Already processing a burst for %s, skipping", self.camera_entity)
            return

        self._is_processing = True
        try:
            for i in range(self.burst_count):
                _LOGGER.debug(
                    "Burst frame %d/%d for %s", i + 1, self.burst_count, self.camera_entity
                )
                hit = await self.async_scan_once()
                # If a recognized known person/plate is detected with high confidence, we can complete
                if hit and self.last_result and self.last_result.matched_persons:
                    _LOGGER.info(
                        "Recognized %s on burst frame %d! Finishing burst early.",
                        self.last_result.matched_persons,
                        i + 1,
                    )
                    break
                await asyncio.sleep(self.burst_interval)
        finally:
            self._is_processing = False

    async def async_scan_once(self) -> bool:
        """Capture one frame from camera and run recognition."""
        try:
            image_output = await async_get_image(self.hass, self.camera_entity)
            image_bytes = image_output.content
        except Exception as err:
            _LOGGER.warning("Could not fetch image from %s: %s", self.camera_entity, err)
            return False

        result: RecognitionResult = await self.hass.async_add_executor_job(
            self.orchestrator.process_image, image_bytes
        )

        now = datetime.now(timezone.utc)
        self.last_result = result
        self.last_detection_time = now

        if result.annotated_image_bytes:
            self.last_annotated_image = result.annotated_image_bytes

        # Process detections & fire events
        has_new_hit = False

        for plate in result.plates:
            has_new_hit = True
            self.last_plate = plate.plate_text
            self.last_plate_person = plate.person_name

            event_data = {
                "camera_entity": self.camera_entity,
                "detection_type": "plate",
                "plate": plate.plate_text,
                "person": plate.person_name,
                "known": plate.person_name is not None and plate.person_name != "Unknown",
                "confidence": plate.confidence,
                "timestamp": now.isoformat(),
            }
            _LOGGER.info(
                "Plate detected: %s (Person: %s, Conf: %.2f)",
                plate.plate_text,
                plate.person_name,
                plate.confidence,
            )
            self.hass.bus.async_fire(EVENT_DETECTION, event_data)

        for face in result.faces:
            has_new_hit = True
            self.last_face_person = face.person_name

            event_data = {
                "camera_entity": self.camera_entity,
                "detection_type": "face",
                "person": face.person_name,
                "known": face.person_name is not None and face.person_name != "Unknown",
                "confidence": face.confidence,
                "timestamp": now.isoformat(),
            }
            _LOGGER.info(
                "Face detected: %s (Conf: %.2f)",
                face.person_name,
                face.confidence,
            )
            self.hass.bus.async_fire(EVENT_DETECTION, event_data)

        # Notify sensor and image entities to refresh
        async_dispatcher_send(self.hass, f"{DOMAIN}_{self.entry_id}_update")
        return has_new_hit
