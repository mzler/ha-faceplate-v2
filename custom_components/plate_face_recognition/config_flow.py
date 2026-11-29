"""Config flow for Plate & Face Recognition integration."""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    DOMAIN,
    CONF_CAMERA_ENTITY,
    CONF_TRIGGER_ENTITY,
    CONF_MODE,
    CONF_FACES_DIR,
    CONF_FACE_CONFIDENCE,
    CONF_PLATE_CONFIDENCE,
    CONF_BURST_COUNT,
    CONF_BURST_INTERVAL,
    CONF_PLATE_MAPPINGS,
    MODE_TRIGGER,
    MODE_INTERVAL,
    DEFAULT_MODE,
    DEFAULT_FACES_DIR,
    DEFAULT_FACE_CONFIDENCE,
    DEFAULT_PLATE_CONFIDENCE,
    DEFAULT_BURST_COUNT,
    DEFAULT_BURST_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


class PlateFaceConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Plate & Face Recognition."""

    VERSION = 1

    async def async_step_user(
        self, user_input: Optional[Dict[str, Any]] = None
    ) -> config_entries.FlowResult:
        """Handle the initial step."""
        errors: Dict[str, str] = {}

        if user_input is not None:
            camera_entity = user_input[CONF_CAMERA_ENTITY]
            await self.async_set_unique_id(f"{DOMAIN}_{camera_entity}")
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title=f"Recognition ({camera_entity})",
                data=user_input,
            )

        data_schema = vol.Schema(
            {
                vol.Required(CONF_CAMERA_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="camera")
                ),
                vol.Optional(CONF_TRIGGER_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=["binary_sensor", "input_boolean"])
                ),
                vol.Required(CONF_MODE, default=DEFAULT_MODE): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            {"value": MODE_TRIGGER, "label": "Motion-Triggered Burst (Eufy / Battery)"},
                            {"value": MODE_INTERVAL, "label": "Periodic Interval (Wired / Continuous)"},
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(CONF_FACES_DIR, default=DEFAULT_FACES_DIR): selector.TextSelector(
                    selector.TextSelectorConfig()
                ),
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Get options flow."""
        return PlateFaceOptionsFlowHandler(config_entry)


class PlateFaceOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options flow."""

    def __init__(self, config_entry: Optional[config_entries.ConfigEntry] = None) -> None:
        """Initialize options flow."""
        super().__init__()
        if config_entry is not None:
            self._entry_fallback = config_entry
        else:
            self._entry_fallback = None

    @property
    def _entry(self) -> config_entries.ConfigEntry:
        """Get config entry safely across HA versions."""
        try:
            if hasattr(self, "config_entry") and self.config_entry is not None:
                return self.config_entry
        except Exception:
            pass
        return self._entry_fallback

    async def async_step_init(
        self, user_input: Optional[Dict[str, Any]] = None
    ) -> config_entries.FlowResult:
        """Manage options."""
        entry = self._entry
        if user_input is not None:
            raw_plates = user_input.get("plate_mappings_text", "")
            mapping = {}
            for line in raw_plates.splitlines():
                if ":" in line:
                    plate, person = line.split(":", 1)
                    if plate.strip() and person.strip():
                        mapping[plate.strip()] = person.strip()

            user_input[CONF_PLATE_MAPPINGS] = mapping
            return self.async_create_entry(title="", data=user_input)

        current = {}
        if entry:
            current = {**entry.data, **entry.options}

        existing_mapping = current.get(CONF_PLATE_MAPPINGS, {})
        mapping_text = "\n".join(f"{p}: {name}" for p, name in existing_mapping.items())

        suggested = {
            CONF_TRIGGER_ENTITY: current.get(CONF_TRIGGER_ENTITY),
            CONF_FACE_CONFIDENCE: current.get(CONF_FACE_CONFIDENCE, DEFAULT_FACE_CONFIDENCE),
            CONF_PLATE_CONFIDENCE: current.get(CONF_PLATE_CONFIDENCE, DEFAULT_PLATE_CONFIDENCE),
            CONF_BURST_COUNT: current.get(CONF_BURST_COUNT, DEFAULT_BURST_COUNT),
            CONF_BURST_INTERVAL: current.get(CONF_BURST_INTERVAL, DEFAULT_BURST_INTERVAL),
            "plate_mappings_text": mapping_text,
        }

        options_schema = vol.Schema(
            {
                vol.Optional(CONF_TRIGGER_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=["binary_sensor", "input_boolean"])
                ),
                vol.Optional(CONF_FACE_CONFIDENCE, default=DEFAULT_FACE_CONFIDENCE): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.3, max=0.95, step=0.05, mode=selector.NumberSelectorMode.SLIDER
                    )
                ),
                vol.Optional(CONF_PLATE_CONFIDENCE, default=DEFAULT_PLATE_CONFIDENCE): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.3, max=0.95, step=0.05, mode=selector.NumberSelectorMode.SLIDER
                    )
                ),
                vol.Optional(CONF_BURST_COUNT, default=DEFAULT_BURST_COUNT): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1, max=10, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Optional(CONF_BURST_INTERVAL, default=DEFAULT_BURST_INTERVAL): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.1, max=2.0, step=0.1, mode=selector.NumberSelectorMode.SLIDER
                    )
                ),
                vol.Optional("plate_mappings_text"): selector.TextSelector(
                    selector.TextSelectorConfig(multiline=True)
                ),
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(options_schema, suggested),
        )
