"""Device automation triggers for Plate & Face Recognition integration."""
from __future__ import annotations

import logging
from typing import List
import voluptuous as vol

from homeassistant.components.device_automation import DEVICE_TRIGGER_BASE_SCHEMA
from homeassistant.components.homeassistant.triggers import event as event_trigger
from homeassistant.const import CONF_DEVICE_ID, CONF_DOMAIN, CONF_PLATFORM, CONF_TYPE
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, EVENT_DETECTION

_LOGGER = logging.getLogger(__name__)

TRIGGER_TYPE_PLATE = "plate_detected"
TRIGGER_TYPE_FACE = "face_detected"
TRIGGER_TYPE_PERSON = "person_detected"

TRIGGER_TYPES = {
    TRIGGER_TYPE_PLATE,
    TRIGGER_TYPE_FACE,
    TRIGGER_TYPE_PERSON,
}

TRIGGER_SCHEMA = DEVICE_TRIGGER_BASE_SCHEMA.extend(
    {
        vol.Required(CONF_TYPE): vol.In(TRIGGER_TYPES),
    }
)


async def async_get_triggers(
    hass: HomeAssistant, device_id: str
) -> List[dict[str, str]]:
    """List device triggers."""
    triggers = []
    base_trigger = {
        CONF_PLATFORM: "device",
        CONF_DEVICE_ID: device_id,
        CONF_DOMAIN: DOMAIN,
    }

    for trig_type in TRIGGER_TYPES:
        triggers.append({**base_trigger, CONF_TYPE: trig_type})

    return triggers


async def async_attach_trigger(
    hass: HomeAssistant,
    config: ConfigType,
    action: CALLBACK_TYPE,
    trigger_info: dict,
) -> CALLBACK_TYPE:
    """Attach a trigger to event bus."""
    trigger_type = config[CONF_TYPE]

    event_data = {}
    if trigger_type == TRIGGER_TYPE_PLATE:
        event_data["detection_type"] = "plate"
    elif trigger_type == TRIGGER_TYPE_FACE:
        event_data["detection_type"] = "face"
    elif trigger_type == TRIGGER_TYPE_PERSON:
        event_data["known"] = True

    event_config = event_trigger.TRIGGER_SCHEMA(
        {
            event_trigger.CONF_PLATFORM: "event",
            event_trigger.CONF_EVENT_TYPE: EVENT_DETECTION,
            event_trigger.CONF_EVENT_DATA: event_data,
        }
    )

    return await event_trigger.async_attach_trigger(
        hass, event_config, action, trigger_info, platform_type="device"
    )
