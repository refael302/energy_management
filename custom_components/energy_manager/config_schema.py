"""
Central place for Home Assistant config flow schemas (integration UI settings).

Keys and numeric defaults remain in const.py; this module only builds voluptuous Schema
objects for the initial setup step and the options flow — single definition path for field sets.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.helpers import selector

from .const import (
    CONF_AZIMUTH,
    CONF_BATTERY_CAPACITY,
    CONF_BATTERY_POWER_SENSOR,
    CONF_BATTERY_SOC_SENSOR,
    CONF_CONSUMERS,
    CONF_CONSUMER_SWITCHES,
    CONF_CONSUMER_SWITCH_ENTITY_ID,
    CONF_CONSUMER_POWER_SENSOR_ENTITY_ID,
    CONF_FORECAST_PR,
    CONF_HOUSE_CONSUMPTION_SENSOR,
    CONF_INVERTER_SIZE_KW,
    CONF_INVERT_BATTERY_POWER,
    DEFAULT_INVERT_BATTERY_POWER,
    CONF_BATTERY_HORIZON_VERBOSE_ATTRIBUTES,
    CONF_LIGHTS_TO_TURN_OFF,
    CONF_RECOMMENDED_TO_TURN_OFF,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_MAX_BATTERY_CHARGE_POWER_KW,
    CONF_MAX_BATTERY_DISCHARGE_POWER_KW,
    CONF_SOLAR_PRODUCTION_SENSOR,
    CONF_SYSTEM_SIZE_KW,
    CONF_TILT,
    CONF_TELEGRAM_BOT_TOKEN,
    CONF_TELEGRAM_CHAT_IDS,
    CONF_TELEGRAM_COMMANDS_ENABLED,
    CONF_TELEGRAM_ENABLED,
    CONF_TELEGRAM_MIN_INTERVAL_SEC,
    CONF_TELEGRAM_NOTIFY_MODE,
    DEFAULT_TELEGRAM_MIN_INTERVAL_SEC,
    DEFAULT_TELEGRAM_NOTIFY_MODE,
    TELEGRAM_NOTIFY_ALL,
    TELEGRAM_NOTIFY_EMERGENCY,
    DEFAULT_BATTERY_CAPACITY,
    DEFAULT_FORECAST_PR,
    DEFAULT_INVERTER_SIZE_KW,
    DEFAULT_LATITUDE,
    DEFAULT_LONGITUDE,
    DEFAULT_SYSTEM_SIZE_KW,
    DEFAULT_TILT,
    DEFAULT_AZIMUTH,
)


def sensor_selector() -> selector.Selector:
    return selector.EntitySelector(
        selector.EntityFilterSelectorConfig(domain=["sensor"])
    )


class OptionalConsumerPowerEntitySelector(selector.EntitySelector):
    """Entity picker for an optional sensor; blank submission is valid (None)."""

    def __call__(self, data: Any) -> str | None:
        if data is None:
            return None
        if isinstance(data, str) and not data.strip():
            return None
        return super().__call__(data)


def battery_sensor_selector() -> selector.Selector:
    return selector.EntitySelector(
        selector.EntityFilterSelectorConfig(domain=["sensor"])
    )


def consumer_entity_selector() -> selector.EntitySelector:
    return selector.EntitySelector(
        selector.EntityFilterSelectorConfig(
            domain=["switch", "input_boolean"], multiple=True
        ),
    )


def super_saving_entity_selector() -> selector.EntitySelector:
    return selector.EntitySelector(
        selector.EntityFilterSelectorConfig(
            domain=["light", "switch", "input_boolean", "fan"],
            multiple=True,
        ),
    )


def list_or_empty(val: Any) -> list[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return val
    if isinstance(val, tuple):
        return list(val)
    return [val] if val else []


def _consumer_switch_defaults(merged: dict[str, Any]) -> list[str]:
    """Return default consumer switches from either legacy or current config shape."""
    direct = list_or_empty(merged.get(CONF_CONSUMER_SWITCHES))
    if direct:
        return direct
    raw_consumers = merged.get(CONF_CONSUMERS)
    if not isinstance(raw_consumers, list):
        return []
    out: list[str] = []
    for item in raw_consumers:
        if not isinstance(item, dict):
            continue
        entity_id = item.get(CONF_CONSUMER_SWITCH_ENTITY_ID)
        if isinstance(entity_id, str) and entity_id:
            out.append(entity_id)
    return out


def power_sensor_by_switch(merged: dict[str, Any]) -> dict[str, str]:
    """Map switch_entity_id → existing power_sensor_entity_id (non-empty only)."""
    raw_consumers = merged.get(CONF_CONSUMERS)
    if not isinstance(raw_consumers, list):
        return {}
    out: dict[str, str] = {}
    for item in raw_consumers:
        if not isinstance(item, dict):
            continue
        switch_eid = item.get(CONF_CONSUMER_SWITCH_ENTITY_ID)
        sensor_eid = item.get(CONF_CONSUMER_POWER_SENSOR_ENTITY_ID)
        if (
            isinstance(switch_eid, str)
            and switch_eid
            and isinstance(sensor_eid, str)
            and sensor_eid.strip()
        ):
            out[switch_eid] = sensor_eid.strip()
    return out


def _home_lat_lon(hass: HomeAssistant) -> tuple[float, float]:
    try:
        return float(hass.config.latitude), float(hass.config.longitude)
    except (TypeError, ValueError):
        return DEFAULT_LATITUDE, DEFAULT_LONGITUDE


def main_params_schema_minimal(
    merged: dict[str, Any] | None = None,
) -> vol.Schema:
    """Step 1: sensors, consumer switches, and battery capacity (kWh)."""
    if merged is None:
        return vol.Schema(
            {
                vol.Required(CONF_BATTERY_SOC_SENSOR): battery_sensor_selector(),
                vol.Required(CONF_BATTERY_POWER_SENSOR): sensor_selector(),
                vol.Required(CONF_SOLAR_PRODUCTION_SENSOR): sensor_selector(),
                vol.Required(CONF_HOUSE_CONSUMPTION_SENSOR): sensor_selector(),
                vol.Required(CONF_CONSUMER_SWITCHES): consumer_entity_selector(),
                vol.Required(
                    CONF_BATTERY_CAPACITY, default=DEFAULT_BATTERY_CAPACITY
                ): vol.Coerce(float),
            }
        )
    return vol.Schema(
        {
            vol.Required(
                CONF_BATTERY_SOC_SENSOR,
                default=merged.get(CONF_BATTERY_SOC_SENSOR) or "",
            ): battery_sensor_selector(),
            vol.Required(
                CONF_BATTERY_POWER_SENSOR,
                default=merged.get(CONF_BATTERY_POWER_SENSOR) or "",
            ): sensor_selector(),
            vol.Required(
                CONF_SOLAR_PRODUCTION_SENSOR,
                default=merged.get(CONF_SOLAR_PRODUCTION_SENSOR) or "",
            ): sensor_selector(),
            vol.Required(
                CONF_HOUSE_CONSUMPTION_SENSOR,
                default=merged.get(CONF_HOUSE_CONSUMPTION_SENSOR) or "",
            ): sensor_selector(),
            vol.Required(
                CONF_CONSUMER_SWITCHES,
                default=_consumer_switch_defaults(merged),
            ): consumer_entity_selector(),
            vol.Required(
                CONF_BATTERY_CAPACITY,
                default=merged.get(CONF_BATTERY_CAPACITY, DEFAULT_BATTERY_CAPACITY),
            ): vol.Coerce(float),
        }
    )


def consumer_power_sensor_schema(current_sensor: str | None = None) -> vol.Schema:
    """Per-consumer optional power sensor step (prefill existing mapping when set)."""
    field: Any
    if current_sensor:
        field = vol.Optional(
            CONF_CONSUMER_POWER_SENSOR_ENTITY_ID,
            default=current_sensor,
        )
    else:
        field = vol.Optional(CONF_CONSUMER_POWER_SENSOR_ENTITY_ID)
    return vol.Schema(
        {
            field: OptionalConsumerPowerEntitySelector(
                selector.EntityFilterSelectorConfig(domain=["sensor"])
            ),
        }
    )


def consumers_only_schema(merged: dict[str, Any]) -> vol.Schema:
    """Options: add/edit consumer switches only (no global sensors)."""
    return vol.Schema(
        {
            vol.Required(
                CONF_CONSUMER_SWITCHES,
                default=_consumer_switch_defaults(merged),
            ): consumer_entity_selector(),
        }
    )


def main_params_schema_sensors_only(merged: dict[str, Any]) -> vol.Schema:
    """Options main: global sensors and battery capacity (consumers edited separately)."""
    return vol.Schema(
        {
            vol.Required(
                CONF_BATTERY_SOC_SENSOR,
                default=merged.get(CONF_BATTERY_SOC_SENSOR) or "",
            ): battery_sensor_selector(),
            vol.Required(
                CONF_BATTERY_POWER_SENSOR,
                default=merged.get(CONF_BATTERY_POWER_SENSOR) or "",
            ): sensor_selector(),
            vol.Required(
                CONF_SOLAR_PRODUCTION_SENSOR,
                default=merged.get(CONF_SOLAR_PRODUCTION_SENSOR) or "",
            ): sensor_selector(),
            vol.Required(
                CONF_HOUSE_CONSUMPTION_SENSOR,
                default=merged.get(CONF_HOUSE_CONSUMPTION_SENSOR) or "",
            ): sensor_selector(),
            vol.Required(
                CONF_BATTERY_CAPACITY,
                default=merged.get(CONF_BATTERY_CAPACITY, DEFAULT_BATTERY_CAPACITY),
            ): vol.Coerce(float),
        }
    )


def main_params_schema_advanced(base: dict[str, Any]) -> vol.Schema:
    """Step 2: numeric params and optional entities. Lat/lon are set in the flow."""
    return vol.Schema(
        {
            vol.Required(
                CONF_FORECAST_PR,
                default=base.get(CONF_FORECAST_PR, DEFAULT_FORECAST_PR),
            ): vol.Coerce(float),
            vol.Optional(
                CONF_INVERTER_SIZE_KW,
                default=base.get(CONF_INVERTER_SIZE_KW, DEFAULT_INVERTER_SIZE_KW),
            ): vol.Coerce(float),
            vol.Optional(
                CONF_MAX_BATTERY_DISCHARGE_POWER_KW,
                default=float(
                    base.get(CONF_MAX_BATTERY_DISCHARGE_POWER_KW) or 0
                ),
            ): vol.Coerce(float),
            vol.Optional(
                CONF_MAX_BATTERY_CHARGE_POWER_KW,
                default=float(base.get(CONF_MAX_BATTERY_CHARGE_POWER_KW) or 0),
            ): vol.Coerce(float),
            vol.Optional(
                CONF_INVERT_BATTERY_POWER,
                default=bool(
                    base.get(CONF_INVERT_BATTERY_POWER, DEFAULT_INVERT_BATTERY_POWER)
                ),
            ): bool,
            vol.Optional(
                CONF_LIGHTS_TO_TURN_OFF,
                default=list_or_empty(base.get(CONF_LIGHTS_TO_TURN_OFF)),
            ): super_saving_entity_selector(),
            vol.Optional(
                CONF_RECOMMENDED_TO_TURN_OFF,
                default=list_or_empty(base.get(CONF_RECOMMENDED_TO_TURN_OFF)),
            ): super_saving_entity_selector(),
            vol.Optional(
                CONF_BATTERY_HORIZON_VERBOSE_ATTRIBUTES,
                default=bool(base.get(CONF_BATTERY_HORIZON_VERBOSE_ATTRIBUTES, False)),
            ): bool,
        }
    )


def strings_schema_install_defaults() -> vol.Schema:
    """PV strings step after advanced params (defaults only)."""
    return vol.Schema(
        {
            vol.Required(
                "string_0_system_size_kw", default=DEFAULT_SYSTEM_SIZE_KW
            ): vol.Coerce(float),
            vol.Required("string_0_tilt", default=DEFAULT_TILT): vol.Coerce(float),
            vol.Required("string_0_azimuth", default=DEFAULT_AZIMUTH): vol.Coerce(float),
            vol.Required(
                "string_1_system_size_kw", default=DEFAULT_SYSTEM_SIZE_KW
            ): vol.Coerce(float),
            vol.Required("string_1_tilt", default=DEFAULT_TILT): vol.Coerce(float),
            vol.Required("string_1_azimuth", default=DEFAULT_AZIMUTH): vol.Coerce(float),
        }
    )


def _telegram_notify_mode_default(merged: dict[str, Any]) -> str:
    """Prefer explicit notify mode; infer emergency from legacy level-only config."""
    raw = merged.get(CONF_TELEGRAM_NOTIFY_MODE)
    if raw in (TELEGRAM_NOTIFY_ALL, TELEGRAM_NOTIFY_EMERGENCY):
        return str(raw)
    legacy_levels = {str(l).upper() for l in list_or_empty(merged.get("telegram_out_levels"))}
    if legacy_levels and legacy_levels <= {"WARN", "ERROR"}:
        return TELEGRAM_NOTIFY_EMERGENCY
    return DEFAULT_TELEGRAM_NOTIFY_MODE


def telegram_options_schema(merged: dict[str, Any]) -> vol.Schema:
    """Optional Telegram: chat ID, notify level, anti-spam, inbound commands."""
    return vol.Schema(
        {
            vol.Required(
                CONF_TELEGRAM_ENABLED,
                default=bool(merged.get(CONF_TELEGRAM_ENABLED)),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_TELEGRAM_BOT_TOKEN,
                default="",
            ): selector.TextSelector(
                selector.TextSelectorConfig(
                    type=selector.TextSelectorType.PASSWORD,
                    autocomplete="off",
                )
            ),
            vol.Optional(
                CONF_TELEGRAM_CHAT_IDS,
                default=str(merged.get(CONF_TELEGRAM_CHAT_IDS) or ""),
            ): selector.TextSelector(),
            vol.Required(
                CONF_TELEGRAM_NOTIFY_MODE,
                default=_telegram_notify_mode_default(merged),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        {"value": TELEGRAM_NOTIFY_ALL, "label": "All notifications"},
                        {"value": TELEGRAM_NOTIFY_EMERGENCY, "label": "Emergency only"},
                    ],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                CONF_TELEGRAM_MIN_INTERVAL_SEC,
                default=float(
                    merged.get(CONF_TELEGRAM_MIN_INTERVAL_SEC)
                    if merged.get(CONF_TELEGRAM_MIN_INTERVAL_SEC) is not None
                    else DEFAULT_TELEGRAM_MIN_INTERVAL_SEC
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0,
                    max=3600,
                    step=1,
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_TELEGRAM_COMMANDS_ENABLED,
                default=bool(merged.get(CONF_TELEGRAM_COMMANDS_ENABLED)),
            ): selector.BooleanSelector(),
        }
    )


def strings_schema_from_config(strings: list[dict[str, Any]]) -> vol.Schema:
    """PV strings options step: defaults from existing CONF_STRINGS."""
    s0 = strings[0] if len(strings) > 0 else {}
    s1 = strings[1] if len(strings) > 1 else {}
    return vol.Schema(
        {
            vol.Required(
                "string_0_system_size_kw",
                default=float(s0.get(CONF_SYSTEM_SIZE_KW, DEFAULT_SYSTEM_SIZE_KW)),
            ): vol.Coerce(float),
            vol.Required(
                "string_0_tilt",
                default=float(s0.get(CONF_TILT, DEFAULT_TILT)),
            ): vol.Coerce(float),
            vol.Required(
                "string_0_azimuth",
                default=float(s0.get(CONF_AZIMUTH, DEFAULT_AZIMUTH)),
            ): vol.Coerce(float),
            vol.Required(
                "string_1_system_size_kw",
                default=float(s1.get(CONF_SYSTEM_SIZE_KW, DEFAULT_SYSTEM_SIZE_KW)),
            ): vol.Coerce(float),
            vol.Required(
                "string_1_tilt",
                default=float(s1.get(CONF_TILT, DEFAULT_TILT)),
            ): vol.Coerce(float),
            vol.Required(
                "string_1_azimuth",
                default=float(s1.get(CONF_AZIMUTH, DEFAULT_AZIMUTH)),
            ): vol.Coerce(float),
        }
    )
