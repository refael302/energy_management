"""Unit tests for critical safety fixes (azimuth, learned-kw gate, runtime options)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from energy_manager.const import (
    CONF_CONSUMER_CYCLE_ENABLED,
    CONF_MANUAL_MODE,
    CONF_MANUAL_MODE_OVERRIDE,
    CONF_STRINGS,
    CONSUMER_ACTIVE_POWER_THRESHOLD_KW,
    RUNTIME_OPTION_KEYS,
)


def _load_pv_azimuth():
    if "energy_manager.engine.pv_azimuth" in sys.modules:
        return sys.modules["energy_manager.engine.pv_azimuth"]
    root = Path(__file__).resolve().parents[1]
    path = (
        root
        / "custom_components"
        / "energy_manager"
        / "engine"
        / "pv_azimuth.py"
    )
    spec = importlib.util.spec_from_file_location(
        "energy_manager.engine.pv_azimuth", path
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["energy_manager.engine.pv_azimuth"] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_expose_learned():
    """Load expose_learned_kw without full ConsumerLearner HA deps."""
    root = Path(__file__).resolve().parents[1]
    path = root / "custom_components" / "energy_manager" / "engine" / "consumer_learn.py"
    text = path.read_text(encoding="utf-8")
    from energy_manager.const import CONSUMER_ACTIVE_POWER_THRESHOLD_KW as thr

    ns: dict = {"CONSUMER_ACTIVE_POWER_THRESHOLD_KW": thr}
    start = text.index("def expose_learned_kw")
    end = text.index("\ndef _load_max_power_kw_from_stored")
    exec(compile(text[start:end], str(path), "exec"), ns)
    return ns["expose_learned_kw"]


def test_ui_azimuth_to_pvlib_south_is_180() -> None:
    az = _load_pv_azimuth()
    assert az.ui_azimuth_to_pvlib(0.0) == 180.0
    assert az.ui_azimuth_to_pvlib(-90.0) == 90.0  # East
    assert az.ui_azimuth_to_pvlib(90.0) == 270.0  # West
    assert az.ui_azimuth_to_pvlib(180.0) == 0.0  # North
    assert az.ui_azimuth_to_pvlib(-180.0) == 0.0


def test_expose_learned_kw_skips_zero_placeholder() -> None:
    expose = _load_expose_learned()
    metrics = {
        "switch.a": {
            "max_power_kw": 0.0,
            "energy_per_hour_latest_kwh": 0.0,
            "energy_per_hour_active_avg_kwh": 0.0,
        },
        "switch.b": {
            "max_power_kw": 2.5,
            "energy_per_hour_latest_kwh": 2.1,
            "energy_per_hour_active_avg_kwh": 2.1,
        },
    }
    out = expose(metrics)
    assert "switch.a" not in out
    assert out["switch.b"] == 2.1
    assert CONSUMER_ACTIVE_POWER_THRESHOLD_KW < 2.1


def test_runtime_option_keys_cover_toggles() -> None:
    assert CONF_MANUAL_MODE_OVERRIDE in RUNTIME_OPTION_KEYS
    assert CONF_MANUAL_MODE in RUNTIME_OPTION_KEYS
    assert CONF_CONSUMER_CYCLE_ENABLED in RUNTIME_OPTION_KEYS
    assert CONF_STRINGS not in RUNTIME_OPTION_KEYS


def test_options_changed_keys_detects_runtime_only() -> None:
    """Mirror __init__._options_changed_keys without importing HA-bound module."""

    def options_changed_keys(old: dict, new: dict) -> set[str]:
        keys = set(old) | set(new)
        return {k for k in keys if old.get(k) != new.get(k)}

    old = {CONF_MANUAL_MODE_OVERRIDE: False, CONF_STRINGS: [{"a": 1}]}
    new = {CONF_MANUAL_MODE_OVERRIDE: True, CONF_STRINGS: [{"a": 1}]}
    changed = options_changed_keys(old, new)
    assert changed == {CONF_MANUAL_MODE_OVERRIDE}
    assert changed.issubset(RUNTIME_OPTION_KEYS)

    new2 = {CONF_MANUAL_MODE_OVERRIDE: False, CONF_STRINGS: [{"a": 2}]}
    changed2 = options_changed_keys(old, new2)
    assert not changed2.issubset(RUNTIME_OPTION_KEYS)
