"""Sensor entities for Plate & Face Recognition integration."""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo

from .const import DOMAIN, CONF_CAMERA_ENTITY
from .coordinator import RecognitionCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities
) -> None:
    """Set up sensors from config entry."""
    coordinator: RecognitionCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    camera_entity = entry.data[CONF_CAMERA_ENTITY]

    device_info = DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=f"Plate & Face Recognition ({camera_entity})",
        manufacturer="Plate & Face AI",
        model="ONNX Real-time Vision",
    )

    entities = [
        PlateSensor(coordinator, entry.entry_id, camera_entity, device_info),
        PersonSensor(coordinator, entry.entry_id, camera_entity, device_info),
        LastDetectionSensor(coordinator, entry.entry_id, camera_entity, device_info),
    ]

    async_add_entities(entities)


class BaseRecognitionSensor(SensorEntity):
    """Base sensor class."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: RecognitionCoordinator,
        entry_id: str,
        camera_entity: str,
        device_info: DeviceInfo,
    ) -> None:
        """Initialize sensor."""
        self.coordinator = coordinator
        self.entry_id = entry_id
        self.camera_entity = camera_entity
        self._attr_device_info = device_info
        self._unsub_dispatcher = None

    async def async_added_to_hass(self) -> None:
        """Connect dispatcher when entity is added."""
        self._unsub_dispatcher = async_dispatcher_connect(
            self.hass, f"{DOMAIN}_{self.entry_id}_update", self._handle_update
        )

    async def async_will_remove_from_hass(self) -> None:
        """Disconnect dispatcher."""
        if self._unsub_dispatcher:
            self._unsub_dispatcher()

    @callback
    def _handle_update(self) -> None:
        """Handle coordinator update."""
        self.async_write_ha_state()


class PlateSensor(BaseRecognitionSensor):
    """Sensor for last detected license plate."""

    _attr_name = "Last License Plate"
    _attr_icon = "mdi:car"

    def __init__(self, coordinator, entry_id, camera_entity, device_info) -> None:
        super().__init__(coordinator, entry_id, camera_entity, device_info)
        self._attr_unique_id = f"{entry_id}_last_plate"

    @property
    def native_value(self) -> Optional[str]:
        """Return plate text."""
        return self.coordinator.last_plate

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        """Return attributes."""
        attrs = {
            "camera_entity": self.camera_entity,
            "person": self.coordinator.last_plate_person,
            "timestamp": (
                self.coordinator.last_detection_time.isoformat()
                if self.coordinator.last_detection_time
                else None
            ),
        }
        return attrs


class PersonSensor(BaseRecognitionSensor):
    """Sensor for last detected person."""

    _attr_name = "Last Person"
    _attr_icon = "mdi:account"

    def __init__(self, coordinator, entry_id, camera_entity, device_info) -> None:
        super().__init__(coordinator, entry_id, camera_entity, device_info)
        self._attr_unique_id = f"{entry_id}_last_person"

    @property
    def native_value(self) -> Optional[str]:
        """Return person name."""
        return self.coordinator.last_face_person or self.coordinator.last_plate_person

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        """Return attributes."""
        return {
            "camera_entity": self.camera_entity,
            "timestamp": (
                self.coordinator.last_detection_time.isoformat()
                if self.coordinator.last_detection_time
                else None
            ),
        }


class LastDetectionSensor(BaseRecognitionSensor):
    """Sensor for last detection overview."""

    _attr_name = "Last Detection Summary"
    _attr_icon = "mdi:cctv"

    def __init__(self, coordinator, entry_id, camera_entity, device_info) -> None:
        super().__init__(coordinator, entry_id, camera_entity, device_info)
        self._attr_unique_id = f"{entry_id}_last_detection"

    @property
    def native_value(self) -> Optional[str]:
        """Return timestamp or status."""
        if self.coordinator.last_detection_time:
            return self.coordinator.last_detection_time.strftime("%H:%M:%S")
        return "None"

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        """Return detection details."""
        if self.coordinator.last_result:
            return self.coordinator.last_result.to_dict()
        return {}
