"""Config flow for Energy Manager integration."""

from __future__ import annotations

from typing import Any

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback

from .config_schema import (
    _home_lat_lon,
    consumer_power_sensor_schema,
    consumers_only_schema,
    main_params_schema_advanced,
    main_params_schema_minimal,
    main_params_schema_sensors_only,
    power_sensor_by_switch,
    strings_schema_from_config,
    strings_schema_install_defaults,
    telegram_options_schema,
)
from .const import (
    CONF_CONSUMERS,
    CONF_CONSUMER_POWER_SENSOR_ENTITY_ID,
    CONF_CONSUMER_SWITCHES,
    CONF_CONSUMER_SWITCH_ENTITY_ID,
    CONF_AZIMUTH,
    CONF_LATITUDE,
    CONF_LIGHTS_TO_TURN_OFF,
    CONF_LONGITUDE,
    CONF_RECOMMENDED_TO_TURN_OFF,
    CONF_STRINGS,
    CONF_SYSTEM_SIZE_KW,
    CONF_TILT,
    CONF_TELEGRAM_BOT_TOKEN,
    CONF_TELEGRAM_CHAT_IDS,
    CONF_TELEGRAM_ENABLED,
    DEFAULT_AZIMUTH,
    DEFAULT_SYSTEM_SIZE_KW,
    DEFAULT_TILT,
    DOMAIN,
)


def _apply_advanced_optional_entities(user_input: dict[str, Any]) -> None:
    """Normalize optional entity fields from an advanced-step form submission."""
    lights = user_input.pop(CONF_LIGHTS_TO_TURN_OFF, None) or []
    recommended = user_input.pop(CONF_RECOMMENDED_TO_TURN_OFF, None) or []
    user_input[CONF_LIGHTS_TO_TURN_OFF] = lights
    user_input[CONF_RECOMMENDED_TO_TURN_OFF] = recommended


def _latitude_longitude_for_new_entry(hass: HomeAssistant) -> tuple[float, float]:
    """Use HA home location for solar forecast (same as former user-step defaults)."""
    return _home_lat_lon(hass)


def _latitude_longitude_preserve_or_home(
    hass: HomeAssistant, merged: dict[str, Any]
) -> tuple[float, float]:
    home_lat, home_lon = _home_lat_lon(hass)
    try:
        lat = float(merged.get(CONF_LATITUDE, home_lat))
    except (TypeError, ValueError):
        lat = home_lat
    try:
        lon = float(merged.get(CONF_LONGITUDE, home_lon))
    except (TypeError, ValueError):
        lon = home_lon
    return lat, lon


class EnergyManagerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Energy Manager."""

    VERSION = 9

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Initialize."""
        super().__init__(*args, **kwargs)
        self._user_input: dict[str, Any] | None = None
        self._consumer_switches: list[str] = []
        self._consumer_defs: list[dict[str, Any]] = []
        self._consumer_idx: int = 0

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Step 1: required sensors and consumer switches."""
        if user_input is not None:
            self._user_input = dict(user_input)
            raw_switches = self._user_input.get(CONF_CONSUMER_SWITCHES) or []
            self._consumer_switches = list(raw_switches) if isinstance(raw_switches, list) else [raw_switches]
            self._consumer_defs = []
            self._consumer_idx = 0
            return await self.async_step_consumer_power_sensor()
        return self.async_show_form(
            step_id="user",
            data_schema=main_params_schema_minimal(),
        )

    async def async_step_consumer_power_sensor(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Per-consumer optional power sensor assignment."""
        if self._user_input is None:
            return await self.async_step_user()
        if self._consumer_idx >= len(self._consumer_switches):
            self._user_input[CONF_CONSUMERS] = list(self._consumer_defs)
            self._user_input.pop(CONF_CONSUMER_SWITCHES, None)
            return await self.async_step_advanced()
        switch_entity_id = self._consumer_switches[self._consumer_idx]
        if user_input is not None:
            sensor_eid = user_input.get(CONF_CONSUMER_POWER_SENSOR_ENTITY_ID) or None
            self._consumer_defs.append(
                {
                    CONF_CONSUMER_SWITCH_ENTITY_ID: switch_entity_id,
                    CONF_CONSUMER_POWER_SENSOR_ENTITY_ID: sensor_eid,
                }
            )
            self._consumer_idx += 1
            return await self.async_step_consumer_power_sensor()
        return self.async_show_form(
            step_id="consumer_power_sensor",
            data_schema=consumer_power_sensor_schema(),
            description_placeholders={
                "consumer_index": str(self._consumer_idx + 1),
                "consumer_total": str(len(self._consumer_switches)),
                "consumer_entity_id": switch_entity_id,
            },
        )

    async def async_step_advanced(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Step 2: numeric parameters and optional entities; inject lat/lon from HA."""
        if self._user_input is None:
            return await self.async_step_user()
        if user_input is not None:
            user_input = dict(user_input)
            _apply_advanced_optional_entities(user_input)
            lat, lon = _latitude_longitude_for_new_entry(self.hass)
            self._user_input = {**self._user_input, **user_input, CONF_LATITUDE: lat, CONF_LONGITUDE: lon}
            return await self.async_step_strings()
        base = dict(self._user_input)
        return self.async_show_form(
            step_id="advanced",
            data_schema=main_params_schema_advanced(base),
        )

    async def async_step_strings(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Configure PV strings (2 strings: system_size_kw, tilt, azimuth)."""
        if user_input is not None and self._user_input is not None:
            strings = [
                {
                    CONF_SYSTEM_SIZE_KW: user_input["string_0_system_size_kw"],
                    CONF_TILT: user_input["string_0_tilt"],
                    CONF_AZIMUTH: user_input["string_0_azimuth"],
                },
                {
                    CONF_SYSTEM_SIZE_KW: user_input["string_1_system_size_kw"],
                    CONF_TILT: user_input["string_1_tilt"],
                    CONF_AZIMUTH: user_input["string_1_azimuth"],
                },
            ]
            data = {**self._user_input, CONF_STRINGS: strings}
            return self.async_create_entry(title="Energy Manager", data=data)
        return self.async_show_form(
            step_id="strings", data_schema=strings_schema_install_defaults()
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Get the options flow for this handler (HA attaches self.config_entry)."""
        return EnergyManagerOptionsFlow()


class EnergyManagerOptionsFlow(config_entries.OptionsFlow):
    """Handle Energy Manager options (sensors / consumers / Telegram).

    Modern HA pattern (2024.11+): no config_entry in __init__; HA sets ``self.config_entry``
    when the flow is attached (OptionsFlowWithConfigEntry is deprecated).
    """

    def __init__(self) -> None:
        self._pending_options: dict[str, Any] | None = None
        self._options_partial: dict[str, Any] = {}
        self._consumer_switches: list[str] = []
        self._consumer_defs: list[dict[str, Any]] = []
        self._consumer_idx: int = 0
        self._existing_power_by_switch: dict[str, str] = {}
        self._consumers_only: bool = False

    @staticmethod
    def _has_new_consumers_config(merged: dict[str, Any]) -> bool:
        raw = merged.get(CONF_CONSUMERS)
        return isinstance(raw, list) and len(raw) > 0

    def _merged_config(self) -> dict[str, Any]:
        """Current config = data + options."""
        return {
            **self.config_entry.data,
            **(self.config_entry.options or {}),
        }

    def _start_consumer_power_loop(self, switches: list[str], *, consumers_only: bool) -> None:
        """Prepare per-consumer power-sensor steps, preserving existing mappings."""
        self._consumer_switches = switches
        self._consumer_defs = []
        self._consumer_idx = 0
        self._consumers_only = consumers_only
        self._existing_power_by_switch = power_sensor_by_switch(self._merged_config())

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Choose: sensors/forecast, consumers, or Telegram."""
        merged = self._merged_config()
        if not self._has_new_consumers_config(merged):
            return self.async_abort(reason="reconfigure_required")
        return self.async_show_menu(
            step_id="init",
            menu_options=["main", "consumers", "telegram"],
        )

    async def async_step_main(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Global sensors and battery capacity (consumers are edited separately)."""
        merged = self._merged_config()
        if not self._has_new_consumers_config(merged):
            return self.async_abort(reason="reconfigure_required")
        if user_input is not None:
            self._options_partial = dict(user_input)
            self._options_partial.pop(CONF_CONSUMER_SWITCHES, None)
            return await self.async_step_advanced()
        return self.async_show_form(
            step_id="main",
            data_schema=main_params_schema_sensors_only(merged),
        )

    async def async_step_consumers(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Add/edit consumer switches and their optional power sensors only."""
        merged = self._merged_config()
        if not self._has_new_consumers_config(merged):
            return self.async_abort(reason="reconfigure_required")
        if user_input is not None:
            self._options_partial = dict(user_input)
            raw_switches = self._options_partial.get(CONF_CONSUMER_SWITCHES) or []
            switches = list(raw_switches) if isinstance(raw_switches, list) else [raw_switches]
            switches = [s for s in switches if isinstance(s, str) and s]
            if not switches:
                return self.async_show_form(
                    step_id="consumers",
                    data_schema=consumers_only_schema(merged),
                    errors={"base": "required"},
                )
            self._start_consumer_power_loop(switches, consumers_only=True)
            return await self.async_step_consumer_power_sensor()
        return self.async_show_form(
            step_id="consumers",
            data_schema=consumers_only_schema(merged),
        )

    async def async_step_telegram(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Telegram Bot API: outbound ops-log + optional commands."""
        merged = self._merged_config()
        if user_input is not None:
            data = dict(user_input)
            enabled = bool(data.get(CONF_TELEGRAM_ENABLED))
            chat_ids = str(data.get(CONF_TELEGRAM_CHAT_IDS) or "").strip()
            tok = str(data.get(CONF_TELEGRAM_BOT_TOKEN, "")).strip()
            prev_tok = str(merged.get(CONF_TELEGRAM_BOT_TOKEN) or "").strip()
            errors: dict[str, str] = {}
            if enabled and not chat_ids:
                errors["telegram_chat_ids"] = "required"
            if enabled and not tok and not prev_tok:
                errors["telegram_bot_token"] = "required"
            if errors:
                return self.async_show_form(
                    step_id="telegram",
                    data_schema=telegram_options_schema(merged),
                    errors=errors,
                )
            if tok:
                data[CONF_TELEGRAM_BOT_TOKEN] = tok
            else:
                data.pop(CONF_TELEGRAM_BOT_TOKEN, None)
                if prev_tok:
                    data[CONF_TELEGRAM_BOT_TOKEN] = prev_tok
            new_cfg = {**merged, **data}
            return self.async_create_entry(data=new_cfg)
        return self.async_show_form(
            step_id="telegram",
            data_schema=telegram_options_schema(merged),
        )

    async def async_step_consumer_power_sensor(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        if not self._consumers_only and not self._options_partial:
            return await self.async_step_init()
        if self._consumer_idx >= len(self._consumer_switches):
            self._options_partial[CONF_CONSUMERS] = list(self._consumer_defs)
            self._options_partial.pop(CONF_CONSUMER_SWITCHES, None)
            if self._consumers_only:
                new_cfg = {**self._merged_config(), **self._options_partial}
                return self.async_create_entry(data=new_cfg)
            return await self.async_step_advanced()
        switch_entity_id = self._consumer_switches[self._consumer_idx]
        if user_input is not None:
            if CONF_CONSUMER_POWER_SENSOR_ENTITY_ID in user_input:
                sensor_eid = user_input.get(CONF_CONSUMER_POWER_SENSOR_ENTITY_ID) or None
            else:
                sensor_eid = self._existing_power_by_switch.get(switch_entity_id)
            self._consumer_defs.append(
                {
                    CONF_CONSUMER_SWITCH_ENTITY_ID: switch_entity_id,
                    CONF_CONSUMER_POWER_SENSOR_ENTITY_ID: sensor_eid,
                }
            )
            self._consumer_idx += 1
            return await self.async_step_consumer_power_sensor()
        current = self._existing_power_by_switch.get(switch_entity_id)
        return self.async_show_form(
            step_id="consumer_power_sensor",
            data_schema=consumer_power_sensor_schema(current),
            description_placeholders={
                "consumer_index": str(self._consumer_idx + 1),
                "consumer_total": str(len(self._consumer_switches)),
                "consumer_entity_id": switch_entity_id,
            },
        )

    async def async_step_advanced(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Step 2: numbers and optional entities; keep or repair lat/lon."""
        merged = self._merged_config()
        if not self._options_partial:
            return await self.async_step_main()
        if user_input is not None:
            user_input = dict(user_input)
            _apply_advanced_optional_entities(user_input)
            base = {**merged, **self._options_partial}
            lat, lon = _latitude_longitude_preserve_or_home(self.hass, base)
            self._pending_options = {
                **base,
                **user_input,
                CONF_LATITUDE: lat,
                CONF_LONGITUDE: lon,
            }
            return await self.async_step_strings()
        base = {**merged, **self._options_partial}
        return self.async_show_form(
            step_id="advanced",
            data_schema=main_params_schema_advanced(base),
        )

    async def async_step_strings(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Step 3: PV strings."""
        if user_input is not None and self._pending_options is not None:
            strings = [
                {
                    CONF_SYSTEM_SIZE_KW: user_input["string_0_system_size_kw"],
                    CONF_TILT: user_input["string_0_tilt"],
                    CONF_AZIMUTH: user_input["string_0_azimuth"],
                },
                {
                    CONF_SYSTEM_SIZE_KW: user_input["string_1_system_size_kw"],
                    CONF_TILT: user_input["string_1_tilt"],
                    CONF_AZIMUTH: user_input["string_1_azimuth"],
                },
            ]
            data = {**self._pending_options, CONF_STRINGS: strings}
            return self.async_create_entry(data=data)
        merged = self._merged_config()
        strings = merged.get(
            CONF_STRINGS,
            [
                {
                    CONF_SYSTEM_SIZE_KW: DEFAULT_SYSTEM_SIZE_KW,
                    CONF_TILT: DEFAULT_TILT,
                    CONF_AZIMUTH: DEFAULT_AZIMUTH,
                },
                {
                    CONF_SYSTEM_SIZE_KW: DEFAULT_SYSTEM_SIZE_KW,
                    CONF_TILT: DEFAULT_TILT,
                    CONF_AZIMUTH: DEFAULT_AZIMUTH,
                },
            ],
        )
        schema = strings_schema_from_config(strings)
        return self.async_show_form(step_id="strings", data_schema=schema)
