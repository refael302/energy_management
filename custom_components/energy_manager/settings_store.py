"""Dashboard settings: public view of the config entry and validated updates.

No Home Assistant imports, so the merge rules can be unit-tested. The config entry
remains the single stored copy; this module only shapes and validates values.
"""

from __future__ import annotations

from typing import Any

from .const import (
    CONF_AZIMUTH,
    CONF_BATTERY_CAPACITY,
    CONF_BATTERY_HORIZON_VERBOSE_ATTRIBUTES,
    CONF_BATTERY_POWER_SENSOR,
    CONF_BATTERY_SOC_SENSOR,
    CONF_CONSUMERS,
    CONF_CONSUMER_POWER_SENSOR_ENTITY_ID,
    CONF_CONSUMER_SWITCH_ENTITY_ID,
    CONF_FORECAST_PR,
    CONF_HOUSE_CONSUMPTION_SENSOR,
    CONF_INVERTER_SIZE_KW,
    CONF_INVERT_BATTERY_POWER,
    CONF_LATITUDE,
    CONF_LIGHTS_TO_TURN_OFF,
    CONF_LONGITUDE,
    CONF_MAX_BATTERY_CHARGE_POWER_KW,
    CONF_MAX_BATTERY_DISCHARGE_POWER_KW,
    CONF_RECOMMENDED_TO_TURN_OFF,
    CONF_SOLAR_PRODUCTION_SENSOR,
    CONF_STRINGS,
    CONF_SYSTEM_SIZE_KW,
    CONF_TELEGRAM_BOT_TOKEN,
    CONF_TELEGRAM_CHAT_IDS,
    CONF_TELEGRAM_COMMANDS_ENABLED,
    CONF_TELEGRAM_ENABLED,
    CONF_TELEGRAM_MIN_INTERVAL_SEC,
    CONF_TELEGRAM_NOTIFY_MODE,
    CONF_TILT,
    DEFAULT_AZIMUTH,
    DEFAULT_BATTERY_CAPACITY,
    DEFAULT_FORECAST_PR,
    DEFAULT_INVERT_BATTERY_POWER,
    DEFAULT_INVERTER_SIZE_KW,
    DEFAULT_SYSTEM_SIZE_KW,
    DEFAULT_TELEGRAM_MIN_INTERVAL_SEC,
    DEFAULT_TELEGRAM_NOTIFY_MODE,
    DEFAULT_TILT,
    MAX_STRINGS,
    TELEGRAM_NOTIFY_ALL,
    TELEGRAM_NOTIFY_EMERGENCY,
)

SENSOR_KEYS = (
    CONF_BATTERY_SOC_SENSOR,
    CONF_BATTERY_POWER_SENSOR,
    CONF_SOLAR_PRODUCTION_SENSOR,
    CONF_HOUSE_CONSUMPTION_SENSOR,
)

ENTITY_LIST_KEYS = (CONF_LIGHTS_TO_TURN_OFF, CONF_RECOMMENDED_TO_TURN_OFF)


class SettingsError(ValueError):
    """Invalid dashboard settings payload. ``code`` is translated by the UI."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _float(value: Any, code: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise SettingsError(code) from None
    if number != number or number in (float("inf"), float("-inf")):
        raise SettingsError(code)
    return number


def _entity_id(value: Any, *, required: bool, code: str) -> str:
    text = str(value or "").strip()
    if not text:
        if required:
            raise SettingsError(code)
        return ""
    if "." not in text or text.startswith(".") or text.endswith("."):
        raise SettingsError(code)
    return text


def _entity_list(value: Any, code: str) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        raise SettingsError(code)
    out: list[str] = []
    for item in items:
        entity = _entity_id(item, required=False, code=code)
        if entity and entity not in out:
            out.append(entity)
    return out


def _strings_from_config(merged: dict[str, Any]) -> list[dict[str, float]]:
    raw = merged.get(CONF_STRINGS)
    rows = raw if isinstance(raw, list) else []
    out: list[dict[str, float]] = []
    for index in range(MAX_STRINGS):
        row = rows[index] if index < len(rows) and isinstance(rows[index], dict) else {}
        out.append(
            {
                CONF_SYSTEM_SIZE_KW: float(row.get(CONF_SYSTEM_SIZE_KW, DEFAULT_SYSTEM_SIZE_KW)),
                CONF_TILT: float(row.get(CONF_TILT, DEFAULT_TILT)),
                CONF_AZIMUTH: float(row.get(CONF_AZIMUTH, DEFAULT_AZIMUTH)),
            }
        )
    return out


def _consumers_from_config(merged: dict[str, Any]) -> list[dict[str, str]]:
    raw = merged.get(CONF_CONSUMERS)
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        switch = str(item.get(CONF_CONSUMER_SWITCH_ENTITY_ID) or "").strip()
        if not switch:
            continue
        sensor = str(item.get(CONF_CONSUMER_POWER_SENSOR_ENTITY_ID) or "").strip()
        out.append(
            {
                CONF_CONSUMER_SWITCH_ENTITY_ID: switch,
                CONF_CONSUMER_POWER_SENSOR_ENTITY_ID: sensor,
            }
        )
    return out


def public_settings(merged: dict[str, Any]) -> dict[str, Any]:
    """Values safe to show on the dashboard. The Telegram token is never included."""
    token = str(merged.get(CONF_TELEGRAM_BOT_TOKEN) or "").strip()
    notify = merged.get(CONF_TELEGRAM_NOTIFY_MODE)
    if notify not in (TELEGRAM_NOTIFY_ALL, TELEGRAM_NOTIFY_EMERGENCY):
        notify = DEFAULT_TELEGRAM_NOTIFY_MODE
    interval = merged.get(CONF_TELEGRAM_MIN_INTERVAL_SEC)
    return {
        CONF_BATTERY_SOC_SENSOR: str(merged.get(CONF_BATTERY_SOC_SENSOR) or ""),
        CONF_BATTERY_POWER_SENSOR: str(merged.get(CONF_BATTERY_POWER_SENSOR) or ""),
        CONF_SOLAR_PRODUCTION_SENSOR: str(merged.get(CONF_SOLAR_PRODUCTION_SENSOR) or ""),
        CONF_HOUSE_CONSUMPTION_SENSOR: str(merged.get(CONF_HOUSE_CONSUMPTION_SENSOR) or ""),
        CONF_BATTERY_CAPACITY: float(
            merged.get(CONF_BATTERY_CAPACITY, DEFAULT_BATTERY_CAPACITY)
        ),
        CONF_FORECAST_PR: float(merged.get(CONF_FORECAST_PR, DEFAULT_FORECAST_PR)),
        CONF_INVERTER_SIZE_KW: float(
            merged.get(CONF_INVERTER_SIZE_KW, DEFAULT_INVERTER_SIZE_KW) or 0
        ),
        CONF_MAX_BATTERY_DISCHARGE_POWER_KW: float(
            merged.get(CONF_MAX_BATTERY_DISCHARGE_POWER_KW) or 0
        ),
        CONF_MAX_BATTERY_CHARGE_POWER_KW: float(
            merged.get(CONF_MAX_BATTERY_CHARGE_POWER_KW) or 0
        ),
        CONF_INVERT_BATTERY_POWER: bool(
            merged.get(CONF_INVERT_BATTERY_POWER, DEFAULT_INVERT_BATTERY_POWER)
        ),
        CONF_LIGHTS_TO_TURN_OFF: _entity_list(
            merged.get(CONF_LIGHTS_TO_TURN_OFF), "lights_to_turn_off"
        ),
        CONF_RECOMMENDED_TO_TURN_OFF: _entity_list(
            merged.get(CONF_RECOMMENDED_TO_TURN_OFF), "recommended_to_turn_off"
        ),
        CONF_BATTERY_HORIZON_VERBOSE_ATTRIBUTES: bool(
            merged.get(CONF_BATTERY_HORIZON_VERBOSE_ATTRIBUTES, False)
        ),
        CONF_LATITUDE: merged.get(CONF_LATITUDE),
        CONF_LONGITUDE: merged.get(CONF_LONGITUDE),
        CONF_STRINGS: _strings_from_config(merged),
        CONF_CONSUMERS: _consumers_from_config(merged),
        CONF_TELEGRAM_ENABLED: bool(merged.get(CONF_TELEGRAM_ENABLED)),
        "telegram_token_set": bool(token),
        CONF_TELEGRAM_CHAT_IDS: str(merged.get(CONF_TELEGRAM_CHAT_IDS) or ""),
        CONF_TELEGRAM_NOTIFY_MODE: str(notify),
        CONF_TELEGRAM_MIN_INTERVAL_SEC: float(
            interval if interval is not None else DEFAULT_TELEGRAM_MIN_INTERVAL_SEC
        ),
        CONF_TELEGRAM_COMMANDS_ENABLED: bool(merged.get(CONF_TELEGRAM_COMMANDS_ENABLED)),
    }


def apply_settings(merged: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    """Return a new merged config. Runtime keys already in ``merged`` are kept."""
    if not isinstance(incoming, dict):
        raise SettingsError("invalid")
    updated = dict(merged)

    for key in SENSOR_KEYS:
        updated[key] = _entity_id(incoming.get(key), required=True, code=key)

    capacity = _float(incoming.get(CONF_BATTERY_CAPACITY), CONF_BATTERY_CAPACITY)
    if capacity <= 0:
        raise SettingsError(CONF_BATTERY_CAPACITY)
    updated[CONF_BATTERY_CAPACITY] = capacity

    pr = _float(incoming.get(CONF_FORECAST_PR), CONF_FORECAST_PR)
    if pr <= 0 or pr > 1.5:
        raise SettingsError(CONF_FORECAST_PR)
    updated[CONF_FORECAST_PR] = pr

    for key in (
        CONF_INVERTER_SIZE_KW,
        CONF_MAX_BATTERY_DISCHARGE_POWER_KW,
        CONF_MAX_BATTERY_CHARGE_POWER_KW,
    ):
        number = _float(incoming.get(key, 0), key)
        if number < 0:
            raise SettingsError(key)
        updated[key] = number

    updated[CONF_INVERT_BATTERY_POWER] = bool(incoming.get(CONF_INVERT_BATTERY_POWER))
    updated[CONF_BATTERY_HORIZON_VERBOSE_ATTRIBUTES] = bool(
        incoming.get(CONF_BATTERY_HORIZON_VERBOSE_ATTRIBUTES)
    )
    for key in ENTITY_LIST_KEYS:
        updated[key] = _entity_list(incoming.get(key), key)

    raw_strings = incoming.get(CONF_STRINGS)
    if not isinstance(raw_strings, list) or len(raw_strings) != MAX_STRINGS:
        raise SettingsError(CONF_STRINGS)
    strings: list[dict[str, float]] = []
    for row in raw_strings:
        if not isinstance(row, dict):
            raise SettingsError(CONF_STRINGS)
        size = _float(row.get(CONF_SYSTEM_SIZE_KW), CONF_STRINGS)
        tilt = _float(row.get(CONF_TILT), CONF_STRINGS)
        azimuth = _float(row.get(CONF_AZIMUTH), CONF_STRINGS)
        if size <= 0 or tilt < 0 or tilt > 90 or azimuth < -180 or azimuth > 180:
            raise SettingsError(CONF_STRINGS)
        strings.append(
            {
                CONF_SYSTEM_SIZE_KW: size,
                CONF_TILT: tilt,
                CONF_AZIMUTH: azimuth,
            }
        )
    updated[CONF_STRINGS] = strings

    raw_consumers = incoming.get(CONF_CONSUMERS)
    if not isinstance(raw_consumers, list) or not raw_consumers:
        raise SettingsError(CONF_CONSUMERS)
    consumers: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in raw_consumers:
        if not isinstance(row, dict):
            raise SettingsError(CONF_CONSUMERS)
        switch = _entity_id(
            row.get(CONF_CONSUMER_SWITCH_ENTITY_ID),
            required=True,
            code=CONF_CONSUMERS,
        )
        if switch in seen:
            raise SettingsError(CONF_CONSUMERS)
        seen.add(switch)
        sensor = _entity_id(
            row.get(CONF_CONSUMER_POWER_SENSOR_ENTITY_ID),
            required=False,
            code=CONF_CONSUMERS,
        )
        consumers.append(
            {
                CONF_CONSUMER_SWITCH_ENTITY_ID: switch,
                CONF_CONSUMER_POWER_SENSOR_ENTITY_ID: sensor or None,
            }
        )
    updated[CONF_CONSUMERS] = consumers

    enabled = bool(incoming.get(CONF_TELEGRAM_ENABLED))
    chat_ids = str(incoming.get(CONF_TELEGRAM_CHAT_IDS) or "").strip()
    new_token = str(incoming.get(CONF_TELEGRAM_BOT_TOKEN) or "").strip()
    old_token = str(merged.get(CONF_TELEGRAM_BOT_TOKEN) or "").strip()
    token = new_token or old_token
    if enabled and not chat_ids:
        raise SettingsError(CONF_TELEGRAM_CHAT_IDS)
    if enabled and not token:
        raise SettingsError(CONF_TELEGRAM_BOT_TOKEN)
    notify = incoming.get(CONF_TELEGRAM_NOTIFY_MODE, DEFAULT_TELEGRAM_NOTIFY_MODE)
    if notify not in (TELEGRAM_NOTIFY_ALL, TELEGRAM_NOTIFY_EMERGENCY):
        raise SettingsError(CONF_TELEGRAM_NOTIFY_MODE)
    interval = _float(
        incoming.get(CONF_TELEGRAM_MIN_INTERVAL_SEC, DEFAULT_TELEGRAM_MIN_INTERVAL_SEC),
        CONF_TELEGRAM_MIN_INTERVAL_SEC,
    )
    if interval < 0 or interval > 3600:
        raise SettingsError(CONF_TELEGRAM_MIN_INTERVAL_SEC)

    updated[CONF_TELEGRAM_ENABLED] = enabled
    updated[CONF_TELEGRAM_CHAT_IDS] = chat_ids
    updated[CONF_TELEGRAM_NOTIFY_MODE] = str(notify)
    updated[CONF_TELEGRAM_MIN_INTERVAL_SEC] = interval
    updated[CONF_TELEGRAM_COMMANDS_ENABLED] = bool(
        incoming.get(CONF_TELEGRAM_COMMANDS_ENABLED)
    )
    if token:
        updated[CONF_TELEGRAM_BOT_TOKEN] = token
    else:
        updated.pop(CONF_TELEGRAM_BOT_TOKEN, None)
    return updated


def referenced_entities(settings: dict[str, Any]) -> list[str]:
    """Entity ids that a save refers to, for an existence check."""
    found: list[str] = []
    for key in SENSOR_KEYS:
        value = str(settings.get(key) or "").strip()
        if value:
            found.append(value)
    for key in ENTITY_LIST_KEYS:
        found.extend(_entity_list(settings.get(key), key))
    for row in settings.get(CONF_CONSUMERS) or []:
        if not isinstance(row, dict):
            continue
        switch = str(row.get(CONF_CONSUMER_SWITCH_ENTITY_ID) or "").strip()
        sensor = str(row.get(CONF_CONSUMER_POWER_SENSOR_ENTITY_ID) or "").strip()
        if switch:
            found.append(switch)
        if sensor:
            found.append(sensor)
    return found
