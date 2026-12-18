"""Tests for v1.18.6 High-priority fixes (H6–H15 pure logic)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from energy_manager.const import (
    CONF_CONSUMERS,
    CONF_CONSUMER_POWER_SENSOR_ENTITY_ID,
    CONF_CONSUMER_SWITCH_ENTITY_ID,
    CONF_HOUSE_CONSUMPTION_SENSOR,
    CONSUMER_MIN_ON_UNLEARNED_MINUTES,
    STRATEGY_FULL,
    STRATEGY_HIGH,
    STRATEGY_LOW,
    SYSTEM_MODE_EMERGENCY_SAVING,
    SYSTEM_MODE_NORMAL,
    SYSTEM_MODE_SAVING,
    SYSTEM_MODE_WASTING,
)
from energy_manager.engine.battery_peak_math import decay_peak, update_peak
from energy_manager.engine.energy_model import EnergyModel
from energy_manager.engine.forecast_series import (
    build_forecast_from_power_series,
    parse_series_times,
)
from energy_manager.engine.learn_fingerprints import (
    baseline_profile_fingerprint,
    consumer_learn_fingerprint,
    consumer_power_sensor_map,
    legacy_consumer_learn_fingerprint,
    stale_consumer_ids,
)
from energy_manager.engine.policy.forecast_strategy_advisor import (
    recommend_battery_strategy,
    recommend_battery_strategy_no_forecast,
)
from energy_manager.engine.policy.mode_dwell import dwell_applies

from test_load_manager_antiflap import _FakeHass, _load_load_manager

TZ = timezone(timedelta(hours=2))


# --- H6: strategy uses residual/baseline, not raw house (feedback loop) ---


def _forecast_model(**kw: Any) -> EnergyModel:
    m = EnergyModel(
        battery_soc=80.0,
        forecast_available=True,
        evening_margin_kwh=100.0,
        morning_floor_margin_kwh=5.0,
        sun_below_horizon=False,
        forecast_next_hour_kwh=2.0,
        can_refill_tomorrow_to_full=True,
        can_drain_to_morning_floor=True,
        **kw,
    )
    m.battery_status = "high"
    return m


def test_strategy_ignores_consumers_we_turned_on() -> None:
    # House 5 kW because wasting turned on a 4 kW boiler; residual baseline is 0.8 kW.
    m = _forecast_model(house_consumption_kw=5.0, strategy_house_kw=0.8)
    strat, _ = recommend_battery_strategy(m)
    assert strat == STRATEGY_LOW


def test_strategy_falls_back_to_house_when_no_residual() -> None:
    m = _forecast_model(house_consumption_kw=5.0)
    strat, _ = recommend_battery_strategy(m)
    assert strat == STRATEGY_FULL


# --- H7: no-forecast night never wastes ---


def test_no_forecast_night_is_full() -> None:
    m = EnergyModel(forecast_available=False, sun_below_horizon=True)
    m.battery_status = "full"
    assert recommend_battery_strategy_no_forecast(m)[0] == STRATEGY_FULL


def test_no_forecast_day_keeps_soc_bands() -> None:
    m = EnergyModel(forecast_available=False, sun_below_horizon=False)
    m.battery_status = "full"
    assert recommend_battery_strategy_no_forecast(m)[0] == STRATEGY_HIGH


# --- H8: today/tomorrow sliced by local calendar date ---


def _series(start: datetime, hours: int) -> tuple[list[datetime], list[float]]:
    times = [start + timedelta(hours=i) for i in range(hours)]
    # PV only between 08:00 and 16:00 local; value encodes the day offset for checking.
    kw = []
    for t in times:
        day = (t.date() - start.date()).days
        kw.append(float(day + 1) if 8 <= t.hour < 16 else 0.0)
    return times, kw


def test_forecast_slices_by_local_date_not_index() -> None:
    start = datetime(2026, 12, 4, 0, 0, tzinfo=TZ)  # series fetched "yesterday"
    times, kw = _series(start, 72)
    now = datetime(2026, 12, 5, 10, 30, tzinfo=TZ)
    fc = build_forecast_from_power_series(now, times, kw, 0.0, TZ)
    assert fc is not None
    assert len(fc.forecast_today_full_hourly_kw) == 24
    assert all(t.startswith("2026-12-05") for t in fc.forecast_today_hourly_times_iso)
    # 10:30 falls in the hour ending at 11:00 (Open-Meteo label is the interval end).
    assert fc.forecast_current_hour_index == 11
    assert fc.forecast_today_hourly_times_iso[fc.forecast_current_hour_index].startswith(
        "2026-12-05T11:00"
    )
    # Today = day offset 1 → 2 kW for labels 11..15 remaining = 5 h × 2
    assert fc.forecast_today_remaining_kwh == pytest.approx(10.0)
    # Tomorrow = offset 2 → 3 kW × 8 h
    assert fc.forecast_tomorrow_kwh == pytest.approx(24.0)
    assert fc.forecast_next_hour_kwh == pytest.approx(2.0)
    assert fc.forecast_current_power_kw == pytest.approx(2.0)


def test_forecast_rebuild_moves_with_clock() -> None:
    start = datetime(2026, 12, 5, 0, 0, tzinfo=TZ)
    times, kw = _series(start, 48)
    fc1 = build_forecast_from_power_series(
        datetime(2026, 12, 5, 9, 0, tzinfo=TZ), times, kw, 0.0, TZ
    )
    fc2 = build_forecast_from_power_series(
        datetime(2026, 12, 5, 14, 0, tzinfo=TZ), times, kw, 0.0, TZ
    )
    assert fc1 is not None and fc2 is not None
    assert fc1.forecast_today_remaining_kwh > fc2.forecast_today_remaining_kwh
    # After midnight the old "tomorrow" becomes today.
    fc3 = build_forecast_from_power_series(
        datetime(2026, 12, 6, 7, 0, tzinfo=TZ), times, kw, 0.0, TZ
    )
    assert fc3 is not None
    assert fc3.forecast_today_remaining_kwh == pytest.approx(16.0)
    assert fc3.forecast_tomorrow_kwh == 0.0
    # 07:00 is already inside the hour that ends at 08:00, which has PV.
    assert fc3.hours_until_first_pv == 0.0


def test_parse_series_times_naive_uses_zone() -> None:
    out = parse_series_times(["2026-12-05T10:00", "2026-12-05T08:00Z"], TZ)
    assert out[0].utcoffset() == timedelta(hours=2)
    assert out[1].utcoffset() == timedelta(0)


# --- H11: robust battery peak ---


def test_peak_follows_max_before_established() -> None:
    up = update_peak(2.0, 6.0, sample_ticks=5)
    assert up.changed and up.peak_kw == 6.0


def test_peak_rejects_single_spike_after_established() -> None:
    up = update_peak(5.0, 50.0, sample_ticks=1000)
    assert not up.changed and up.rejected and up.peak_kw == 5.0
    assert up.outlier_streak == 1


def test_peak_accepts_sustained_high_plateau() -> None:
    streak = 0
    peak = 5.0
    for _ in range(3):
        up = update_peak(peak, 9.0, sample_ticks=1000, outlier_streak=streak)
        streak, peak = up.outlier_streak, up.peak_kw
    assert peak == 9.0


def test_peak_moderate_increase_accepted() -> None:
    up = update_peak(5.0, 6.0, sample_ticks=1000)
    assert up.changed and up.peak_kw == 6.0


def test_peak_decay_floor() -> None:
    assert decay_peak(10.0, 2.0) == pytest.approx(9.95)
    assert decay_peak(2.001, 2.0) == 2.0


def test_charge_state_max_at_95_percent_of_peak() -> None:
    m = EnergyModel(battery_power_kw=-4.8, max_battery_charge_kw=5.0)
    m.update_derived(None)
    assert m.charge_state == "max"
    m2 = EnergyModel(battery_power_kw=-4.5, max_battery_charge_kw=5.0)
    m2.update_derived(None)
    assert m2.charge_state == "on"


# --- H12: learning fingerprints ---


def _cfg(consumers: list[tuple[str, str]], house: str = "sensor.house") -> dict:
    return {
        CONF_HOUSE_CONSUMPTION_SENSOR: house,
        CONF_CONSUMERS: [
            {
                CONF_CONSUMER_SWITCH_ENTITY_ID: s,
                CONF_CONSUMER_POWER_SENSOR_ENTITY_ID: p or None,
            }
            for s, p in consumers
        ],
    }


def test_consumer_fp_stable_when_consumer_added() -> None:
    a = _cfg([("switch.a", "")])
    b = _cfg([("switch.a", ""), ("switch.b", "sensor.b")])
    assert consumer_learn_fingerprint(a) == consumer_learn_fingerprint(b)
    assert legacy_consumer_learn_fingerprint(a) != legacy_consumer_learn_fingerprint(b)
    c = _cfg([("switch.a", "")], house="sensor.other")
    assert consumer_learn_fingerprint(a) != consumer_learn_fingerprint(c)


def test_baseline_fp_only_house() -> None:
    a = _cfg([("switch.a", "")])
    b = _cfg([("switch.x", "sensor.x")])
    assert baseline_profile_fingerprint(a) == baseline_profile_fingerprint(b)
    assert baseline_profile_fingerprint(a) != baseline_profile_fingerprint(
        _cfg([], house="sensor.h2")
    )


def test_stale_consumer_ids_merge() -> None:
    stored = {"switch.a": "", "switch.b": "sensor.b", "switch.c": ""}
    current = consumer_power_sensor_map(
        _cfg([("switch.a", ""), ("switch.b", "sensor.b2"), ("switch.d", "")])
    )
    stale = stale_consumer_ids(stored, current, {"switch.a", "switch.b", "switch.c"})
    assert stale == {"switch.b", "switch.c"}  # sensor changed / removed; a kept
    # Legacy store (no map): only removed consumers dropped.
    assert stale_consumer_ids(None, current, {"switch.a", "switch.c"}) == {"switch.c"}


# --- H13: LoadManager state persistence ---


class _MemStore:
    def __init__(self) -> None:
        self.data: Any = None
        self.saves = 0

    async def async_load(self) -> Any:
        return self.data

    async def async_save(self, data: Any) -> None:
        self.data = data
        self.saves += 1


def test_load_manager_state_survives_restart() -> None:
    lm = _load_load_manager()

    async def _run() -> None:
        store = _MemStore()
        hass = _FakeHass()
        mgr = lm.LoadManager(hass, ["switch.a", "switch.b"], [], 5, state_store=store)
        await mgr.async_ensure_state_loaded()
        mgr._append_managed("switch.a")
        mgr._append_managed("switch.b")
        t0 = datetime.now(timezone.utc) - timedelta(minutes=3)
        mgr._integration_turn_on_at_utc["switch.b"] = t0
        await mgr.async_persist_state_if_changed()
        assert store.saves == 1
        await mgr.async_persist_state_if_changed()
        assert store.saves == 1  # unchanged → no write

        # "Restart": new manager; switch.b removed from config is dropped.
        mgr2 = lm.LoadManager(hass, ["switch.a"], [], 5, state_store=store)
        await mgr2.async_ensure_state_loaded()
        assert mgr2.state.consumers_turned_on_by_wasting == ["switch.a"]
        mgr3 = lm.LoadManager(hass, ["switch.a", "switch.b"], [], 5, state_store=store)
        await mgr3.async_ensure_state_loaded()
        assert mgr3.state.consumers_turned_on_by_wasting == ["switch.a", "switch.b"]
        assert abs(
            (mgr3._integration_turn_on_at_utc["switch.b"] - t0).total_seconds()
        ) < 1

    asyncio.run(_run())


# --- H14: unlearned consumers respect the budget ---


def _ctx(lm: Any, eid: str, budget: float, **kw: Any) -> Any:
    return lm.WastingContext(
        consumers_ordered=[eid],
        learned_kw={},
        learned_target=set(),
        discharge_headroom_kw=80.0,
        marginal_battery_per_kw=0.0,
        solar_production_kw=kw.get("solar", 5.0),
        house_consumption_kw=kw.get("house", 1.0),
        battery_discharge_kw=kw.get("discharge", 0.0),
        max_battery_discharge_kw=10.0,
        effective_budget_kw=budget,
    )


def test_unlearned_not_turned_on_with_zero_budget() -> None:
    lm = _load_load_manager()

    async def _run() -> None:
        hass = _FakeHass()
        hass.states.set("switch.u", "off")
        mgr = lm.LoadManager(hass, ["switch.u"], [], 5)
        await mgr._apply_wasting_budget(_ctx(lm, "switch.u", 0.0), None)
        assert hass.states.get("switch.u").state == "off"
        await mgr._apply_wasting_budget(_ctx(lm, "switch.u", 3.0), None)
        assert hass.states.get("switch.u").state == "on"

    asyncio.run(_run())


def test_unlearned_managed_shed_when_battery_serves_it() -> None:
    lm = _load_load_manager()

    async def _run() -> None:
        hass = _FakeHass()
        hass.states.set("switch.u", "on")
        hass.states.set("switch.user", "on")
        mgr = lm.LoadManager(hass, ["switch.u", "switch.user"], [], 5)
        mgr._append_managed("switch.u")
        mgr._integration_turn_on_at_utc["switch.u"] = datetime.now(
            timezone.utc
        ) - timedelta(minutes=CONSUMER_MIN_ON_UNLEARNED_MINUTES + 1)
        ctx = lm.WastingContext(
            consumers_ordered=["switch.u", "switch.user"],
            learned_kw={},
            learned_target=set(),
            discharge_headroom_kw=80.0,
            marginal_battery_per_kw=1.0,
            solar_production_kw=0.5,
            house_consumption_kw=3.0,
            battery_discharge_kw=2.5,
            max_battery_discharge_kw=10.0,
            effective_budget_kw=0.0,
        )
        await mgr._apply_wasting_budget(ctx, None)
        assert hass.states.get("switch.u").state == "off"
        # User-started unlearned device is never shed by this path.
        assert hass.states.get("switch.user").state == "on"

    asyncio.run(_run())


def test_unlearned_kept_when_budget_available() -> None:
    lm = _load_load_manager()

    async def _run() -> None:
        hass = _FakeHass()
        hass.states.set("switch.u", "on")
        mgr = lm.LoadManager(hass, ["switch.u"], [], 5)
        mgr._append_managed("switch.u")
        mgr._integration_turn_on_at_utc["switch.u"] = datetime.now(
            timezone.utc
        ) - timedelta(minutes=CONSUMER_MIN_ON_UNLEARNED_MINUTES + 1)
        await mgr._apply_wasting_budget(_ctx(lm, "switch.u", 2.0), None)
        assert hass.states.get("switch.u").state == "on"

    asyncio.run(_run())


# --- H15: dwell covers wasting ↔ saving ---


@pytest.mark.parametrize(
    ("committed", "want", "expected"),
    [
        (SYSTEM_MODE_WASTING, SYSTEM_MODE_SAVING, True),
        (SYSTEM_MODE_SAVING, SYSTEM_MODE_WASTING, True),
        (SYSTEM_MODE_WASTING, SYSTEM_MODE_NORMAL, True),
        (SYSTEM_MODE_NORMAL, SYSTEM_MODE_WASTING, True),
        (SYSTEM_MODE_SAVING, SYSTEM_MODE_NORMAL, False),
        (SYSTEM_MODE_WASTING, SYSTEM_MODE_EMERGENCY_SAVING, False),
        (SYSTEM_MODE_EMERGENCY_SAVING, SYSTEM_MODE_WASTING, False),
        (None, SYSTEM_MODE_WASTING, False),
        (SYSTEM_MODE_WASTING, SYSTEM_MODE_WASTING, False),
    ],
)
def test_dwell_applies(committed: str | None, want: str, expected: bool) -> None:
    assert dwell_applies(committed, want) is expected
