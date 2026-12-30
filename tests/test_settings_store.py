"""Dashboard settings keep one config copy and never return the Telegram token."""

from energy_manager.settings_store import SettingsError, apply_settings, public_settings


def _base() -> dict:
    return {
        "battery_soc_sensor": "sensor.soc",
        "battery_power_sensor": "sensor.battery_power",
        "solar_production_sensor": "sensor.solar",
        "house_consumption_sensor": "sensor.house",
        "battery_capacity": 20,
        "forecast_pr": 0.75,
        "strings": [
            {"system_size_kw": 8, "tilt": 5, "azimuth": 0},
            {"system_size_kw": 7, "tilt": 5, "azimuth": 180},
        ],
        "consumers": [
            {"switch_entity_id": "switch.boiler", "power_sensor_entity_id": "sensor.boiler"}
        ],
        "telegram_bot_token": "secret-token",
        "telegram_chat_ids": "123",
        "manual_mode": "normal",
    }


def test_public_settings_hides_telegram_token() -> None:
    public = public_settings(_base())
    assert "telegram_bot_token" not in public
    assert public["telegram_token_set"] is True
    assert public["strings"][1]["azimuth"] == 180


def test_blank_token_keeps_saved_token() -> None:
    incoming = public_settings(_base())
    incoming["telegram_enabled"] = True
    incoming["telegram_bot_token"] = ""
    updated = apply_settings(_base(), incoming)
    assert updated["telegram_bot_token"] == "secret-token"
    assert updated["manual_mode"] == "normal"
    assert updated["strings"][0]["tilt"] == 5


def test_enabled_telegram_requires_chat_and_token() -> None:
    incoming = public_settings(_base())
    incoming["telegram_enabled"] = True
    incoming["telegram_chat_ids"] = ""
    try:
        apply_settings(_base(), incoming)
    except SettingsError as err:
        assert err.code == "telegram_chat_ids"
    else:
        raise AssertionError("expected telegram_chat_ids")
