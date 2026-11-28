"""Image entity displaying the latest detection with bounding boxes."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from homeassistant.components.image import ImageEntity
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
    """Set up image entity."""
    coordinator: RecognitionCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    camera_entity = entry.data[CONF_CAMERA_ENTITY]

    device_info = DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=f"Plate & Face Recognition ({camera_entity})",
        manufacturer="Plate & Face AI",
        model="ONNX Real-time Vision",
    )

    async_add_entities(
        [AnnotatedSnapshotEntity(hass, coordinator, entry.entry_id, camera_entity, device_info)]
    )


class AnnotatedSnapshotEntity(ImageEntity):
    """Represents the latest annotated snapshot with detections."""

    _attr_has_entity_name = True
    _attr_name = "Latest Annotated Snapshot"

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: RecognitionCoordinator,
        entry_id: str,
        camera_entity: str,
        device_info: DeviceInfo,
    ) -> None:
        """Initialize image entity."""
        super().__init__(hass)
        self.coordinator = coordinator
        self.entry_id = entry_id
        self.camera_entity = camera_entity
        self._attr_device_info = device_info
        self._attr_unique_id = f"{entry_id}_annotated_image"
        self._unsub_dispatcher = None

    async def async_added_to_hass(self) -> None:
        """Register dispatcher."""
        self._unsub_dispatcher = async_dispatcher_connect(
            self.hass, f"{DOMAIN}_{self.entry_id}_update", self._handle_update
        )

    async def async_will_remove_from_hass(self) -> None:
        """Unregister dispatcher."""
        if self._unsub_dispatcher:
            self._unsub_dispatcher()

    @callback
    def _handle_update(self) -> None:
        """Update image timestamp when new detection arrives."""
        self._attr_image_last_updated = datetime.now(timezone.utc)
        self.async_write_ha_state()

    async def async_image(self) -> Optional[bytes]:
        """Return bytes of latest annotated image."""
        return self.coordinator.last_annotated_image
