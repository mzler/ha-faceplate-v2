"""The Plate & Face Recognition Home Assistant Integration."""
from __future__ import annotations

import logging
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv

from .const import (
    DOMAIN,
    CONF_CAMERA_ENTITY,
    CONF_FACES_DIR,
    CONF_FACE_CONFIDENCE,
    CONF_PLATE_CONFIDENCE,
    CONF_PLATE_MAPPINGS,
    DEFAULT_FACES_DIR,
    DEFAULT_FACE_CONFIDENCE,
    DEFAULT_PLATE_CONFIDENCE,
)
from .engine.orchestrator import RecognitionOrchestrator
from .coordinator import RecognitionCoordinator
from .panel import async_register_panel, async_unregister_panel

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.IMAGE]

SERVICE_SCAN_CAMERA = "scan_camera"
SERVICE_RELOAD_FACES = "reload_faces"
SERVICE_REGISTER_PLATE = "register_plate"

SERVICE_SCAN_SCHEMA = vol.Schema(
    {
        vol.Required("camera_entity"): cv.entity_id,
    }
)

SERVICE_REGISTER_PLATE_SCHEMA = vol.Schema(
    {
        vol.Required("plate"): cv.string,
        vol.Required("person"): cv.string,
    }
)


async def async_setup_services(hass: HomeAssistant) -> None:
    """Set up services if not already registered."""
    if hass.data.get(DOMAIN, {}).get("_services_registered"):
        return

    async def handle_scan_camera(call: ServiceCall) -> None:
        """Trigger scan on a camera entity."""
        cam = call.data["camera_entity"]
        for entry_id, data in hass.data.get(DOMAIN, {}).items():
            if isinstance(data, dict) and "coordinator" in data:
                coord: RecognitionCoordinator = data["coordinator"]
                if coord.camera_entity == cam:
                    _LOGGER.info("Manual scan triggered for camera %s", cam)
                    await coord.async_scan_once()
                    return
        _LOGGER.warning("No Plate & Face Recognition instance found for %s", cam)

    async def handle_reload_faces(call: ServiceCall) -> None:
        """Reload all face embeddings from disk."""
        _LOGGER.info("Reloading all face templates from disk...")
        for entry_id, data in hass.data.get(DOMAIN, {}).items():
            if isinstance(data, dict) and "orchestrator" in data:
                orch: RecognitionOrchestrator = data["orchestrator"]
                await orch.person_manager.async_load_faces(orch.face_engine)

    async def handle_register_plate(call: ServiceCall) -> None:
        """Dynamically register a license plate for a person."""
        plate = call.data["plate"]
        person = call.data["person"]
        for entry_id, data in hass.data.get(DOMAIN, {}).items():
            if isinstance(data, dict) and "orchestrator" in data:
                orch: RecognitionOrchestrator = data["orchestrator"]
                orch.person_manager.register_plate(plate, person)
        _LOGGER.info("Registered plate %s for person %s", plate, person)

    hass.services.async_register(
        DOMAIN, SERVICE_SCAN_CAMERA, handle_scan_camera, schema=SERVICE_SCAN_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_RELOAD_FACES, handle_reload_faces)
    hass.services.async_register(
        DOMAIN,
        SERVICE_REGISTER_PLATE,
        handle_register_plate,
        schema=SERVICE_REGISTER_PLATE_SCHEMA,
    )

    hass.data.setdefault(DOMAIN, {})["_services_registered"] = True


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up from YAML configuration."""
    hass.data.setdefault(DOMAIN, {})
    await async_setup_services(hass)
    await async_register_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Plate & Face Recognition from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    await async_setup_services(hass)
    await async_register_panel(hass)

    data = {**entry.data, **entry.options}
    camera_entity = data[CONF_CAMERA_ENTITY]
    faces_dir = data.get(CONF_FACES_DIR, DEFAULT_FACES_DIR)
    face_conf = data.get(CONF_FACE_CONFIDENCE, DEFAULT_FACE_CONFIDENCE)
    plate_conf = data.get(CONF_PLATE_CONFIDENCE, DEFAULT_PLATE_CONFIDENCE)
    plate_mappings = data.get(CONF_PLATE_MAPPINGS, {})

    models_dir = hass.config.path("models/plate_face")

    orchestrator = RecognitionOrchestrator(
        hass=hass,
        models_dir=models_dir,
        faces_dir=faces_dir,
        plate_mappings=plate_mappings,
        face_confidence=face_conf,
        plate_confidence=plate_conf,
    )

    await orchestrator.async_initialize()

    coordinator = RecognitionCoordinator(
        hass=hass,
        entry_id=entry.entry_id,
        config=data,
        orchestrator=orchestrator,
    )

    await coordinator.async_setup()

    hass.data[DOMAIN][entry.entry_id] = {
        "orchestrator": orchestrator,
        "coordinator": coordinator,
    }

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(update_listener))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    await coordinator.async_unload()

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)

    # If no more entries, unregister panel
    remaining = [k for k in hass.data.get(DOMAIN, {}) if not k.startswith("_")]
    if not remaining:
        await async_unregister_panel(hass)

    return unload_ok


async def update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
