"""Dashboard JS must reference unique_id suffixes that the integration registers."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "energy_manager"

# unique_id overrides that differ from the coordinator data key.
UNIQUE_ID_OVERRIDES = {
    "consumer_total_actual_power",
    "battery_runtime_hhmm",
    "battery_time_to_full_hhmm",
}

# Quoted snake_case tokens in the JS that are not entity unique_id suffixes.
NON_ENTITY = {
    "entry_id",
    "power_sensor",
    "cycle_switch",
    "auto_control",
    "no_entry",
    "no_consumers",
    "hours_to_show",
    "vertical-stack",
    "history-graph",
    "energy_manager",
    "dashboard_map",
    "settings_get",
    "settings_set",
    "input_boolean",
    "battery_capacity",
    "battery_horizon_verbose_attributes",
    "battery_power_sensor",
    "battery_soc_sensor",
    "forecast_pr",
    "house_consumption_sensor",
    "invert_battery_power",
    "inverter_size_kw",
    "lights_to_turn_off",
    "max_battery_charge_power_kw",
    "max_battery_discharge_power_kw",
    "recommended_to_turn_off",
    "solar_production_sensor",
    "telegram_bot_token",
    "telegram_chat_ids",
    "telegram_commands_enabled",
    "telegram_enabled",
    "telegram_min_interval_sec",
    "telegram_notify_mode",
}


def _entity_unique_id_suffixes() -> set[str]:
    """Collect unique_id suffixes from entity modules and known const keys."""
    text = "\n".join(
        (ROOT / f).read_text(encoding="utf-8")
        for f in (
            "entities/sensors.py",
            "entities/switches.py",
            "entities/selects.py",
            "const.py",
        )
    )
    suffixes: set[str] = set(UNIQUE_ID_OVERRIDES)
    # f"{entry.entry_id}_{key}" where key is a string literal in super().__init__
    for m in re.finditer(
        r'super\(\).__init__\(\s*[^,]+,\s*[^,]+,\s*"([a-z][a-z0-9_]*)"',
        text,
    ):
        suffixes.add(m.group(1))
    for m in re.finditer(
        r'_attr_unique_id\s*=\s*f?"\{[^}]+\}_([a-z][a-z0-9_]*)"',
        text,
    ):
        suffixes.add(m.group(1))
    for m in re.finditer(
        r'_attr_unique_id\s*=\s*f"\{[^}]+\}_\{([^}]+)\}"',
        text,
    ):
        # e.g. {SENSOR_KEY_INTEGRATION_LAST_ALERT}
        const_name = m.group(1)
        cm = re.search(rf'{const_name}\s*=\s*"([a-z][a-z0-9_]*)"', text)
        if cm:
            suffixes.add(cm.group(1))
    # CONF_* = "manual_mode_override" etc. used as unique_id keys for switches/selects
    for m in re.finditer(
        r'CONF_MANUAL_[A-Z_]+\s*=\s*"([a-z][a-z0-9_]*)"',
        text,
    ):
        suffixes.add(m.group(1))
    return suffixes


def test_dashboard_keys_exist_in_entities():
    js = (ROOT / "frontend" / "energy-manager-dashboard.js").read_text(encoding="utf-8")
    keys = {k for k in re.findall(r'"([a-z][a-z0-9]*(?:_[a-z0-9]+)+)"', js)}
    keys -= NON_ENTITY
    known = _entity_unique_id_suffixes()
    missing = sorted(k for k in keys if k not in known)
    assert not missing, missing


def test_dashboard_uses_unique_id_overrides_not_data_keys():
    """JS must use registry unique_id suffixes for entities that override unique_id."""
    js = (ROOT / "frontend" / "energy-manager-dashboard.js").read_text(encoding="utf-8")
    assert "battery_runtime_hhmm" in js
    assert "battery_time_to_full_hhmm" in js
    assert "consumer_total_actual_power" in js
    assert '"battery_runtime_hours"' not in js
    assert '"battery_time_to_full_hours"' not in js
    assert '"consumer_total_actual_power_kw"' not in js


def test_forecast_chart_reads_existing_hourly_attributes():
    """The forecast chart plots the hourly series exposed on the forecast sensors."""
    js = (ROOT / "frontend" / "energy-manager-dashboard.js").read_text(encoding="utf-8")
    sensors = (ROOT / "entities" / "sensors.py").read_text(encoding="utf-8")
    assert "energy-manager-forecast-chart" in js
    for attr in (
        "hourly_forecast_today_full",
        "forecast_today_hourly_times_iso",
        "hourly_forecast",
        "forecast_tomorrow_hourly_times_iso",
    ):
        assert f'"{attr}"' in sensors
        assert f".{attr}" in js
