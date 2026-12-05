"""Medium-priority audit fixes (pure logic): M19/M20/M21/M23/M27."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from energy_manager.const import INTEGRATION_LOG_DEDUPE_CATEGORIES
from energy_manager.engine.battery_horizon import compute_battery_edge_horizons
from energy_manager.engine.consumer_budget import (
    compute_instant_surplus_kw,
    trim_learned_consumers_for_very_low_horizon,
)
from energy_manager.engine.house_delta_sample_math import ema_active_avg


# --- M20: inverter headroom is a ceiling, not surplus -------------------------------


def test_instant_surplus_no_inverter_headroom_at_night() -> None:
    assert compute_instant_surplus_kw(0.0, 1.0, 1.0, 15.0, max_battery_charge_kw=5.0) == 0.0


def test_instant_surplus_no_inverter_headroom_when_battery_not_clipping() -> None:
    # PV 10 kW, house 2, battery charging 3 of max 8 → no clipping → only real surplus (5).
    out = compute_instant_surplus_kw(10.0, 2.0, -3.0, 15.0, max_battery_charge_kw=8.0)
    assert abs(out - 5.0) < 1e-9


def test_instant_surplus_inverter_headroom_when_charging_at_max() -> None:
    # PV 10, house 2, charging 8 (== max) → balance 0, headroom 15-10=5 counted.
    out = compute_instant_surplus_kw(10.0, 2.0, -8.0, 15.0, max_battery_charge_kw=8.0)
    assert abs(out - 5.0) < 1e-9


# --- M21: EMA ------------------------------------------------------------------------


def test_ema_first_value_taken_as_is() -> None:
    assert ema_active_avg(0.0, 2.0) == 2.0


def test_ema_blends_toward_new_value() -> None:
    assert abs(ema_active_avg(2.0, 3.0, 0.3) - 2.3) < 1e-9


# --- M23: ACTION is not throttled ------------------------------------------------------


def test_action_not_in_log_dedupe_categories() -> None:
    assert "ACTION" not in INTEGRATION_LOG_DEDUPE_CATEGORIES
    assert "SYSTEM" in INTEGRATION_LOG_DEDUPE_CATEGORIES


# --- M27: partial current hour is prorated ---------------------------------------------


def test_battery_horizon_prorates_current_hour() -> None:
    now = datetime(2026, 6, 1, 10, 30, tzinfo=timezone.utc)
    slots = ["2026-06-01T10:00:00+00:00", "2026-06-01T11:00:00+00:00"]
    to_full, _ = compute_battery_edge_horizons(
        now_local=now,
        soc_percent=50.0,
        capacity_kwh=10.0,
        max_charge_kw=5.0,
        max_discharge_kw=5.0,
        pv_kw_slots=[0.0, 0.0],
        time_iso_slots=slots,
        baseline_hourly_kw=[1.0] * 24,
        target_full_percent=95.0,
        target_very_low_percent=20.0,
    )
    deltas = [s["delta_soc_kwh"] for s in to_full.hourly_steps]
    assert abs(deltas[0] - (-0.5)) < 1e-6  # half of the current hour remains
    assert abs(deltas[1] - (-1.0)) < 1e-6


def test_battery_horizon_skips_elapsed_slots() -> None:
    now = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
    to_full, _ = compute_battery_edge_horizons(
        now_local=now,
        soc_percent=50.0,
        capacity_kwh=10.0,
        max_charge_kw=5.0,
        max_discharge_kw=5.0,
        pv_kw_slots=[0.0, 0.0],
        time_iso_slots=["2026-06-01T10:00:00+00:00", "2026-06-01T12:00:00+00:00"],
        baseline_hourly_kw=[1.0] * 24,
        target_full_percent=95.0,
        target_very_low_percent=20.0,
    )
    assert len(to_full.hourly_steps) == 1


# --- M19: trim horizon is bounded and uses the passed floor ------------------------------


def test_trim_keeps_consumer_when_deficit_only_after_first_pv_window() -> None:
    """A deficit hours after sunrise (beyond the bounded window) must not drop consumers."""
    now = datetime(2026, 6, 1, 22, 0, tzinfo=timezone.utc)
    base = datetime(2026, 6, 1, 22, tzinfo=timezone.utc)
    times = [(base + timedelta(hours=i)).isoformat() for i in range(40)]
    pv = [5.0] * 8 + [0.0] * 32  # covered for 8 h, drains afterwards (beyond window)
    out = trim_learned_consumers_for_very_low_horizon(
        {"switch.a"},
        ["switch.a"],
        {"switch.a": 1.0},
        1.0,
        now_local=now,
        soc_percent=40.0,
        capacity_kwh=10.0,
        very_low_percent=20.0,
        target_full_percent=95.0,
        max_charge_kw=5.0,
        max_discharge_kw=5.0,
        baseline_hourly_kw=[1.0] * 24,
        pv_kw_slots=pv,
        time_iso_slots=times,
        hours_until_first_pv=0.0,
        solar_production_kw=0.0,
        house_consumption_kw=1.0,
    )
    assert out == {"switch.a"}
