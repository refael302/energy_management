"""Consumer budget selection (discharge headroom + projected post-load gating)."""

from __future__ import annotations

from energy_manager.const import (
    CONSUMER_DISCHARGE_HEADROOM_SAFETY_KW,
    CONSUMER_UNLEARNED_ASSUMED_KW,
    DISCHARGE_HEADROOM_FRACTION,
)
from energy_manager.engine.consumer_budget import (
    ConsumerBudgetCeilings,
    battery_load_delta_kw,
    binding_budget_limit,
    committed_learned_kw,
    compose_raw_budget_kw,
    compute_raw_budget_kw,
    learned_on_load_kw,
    marginal_battery_load_fraction,
    fits_discharge_ceiling_after_extra,
    full_battery_clip_headroom_kw,
    full_battery_clip_stage1,
    full_battery_clipping,
    next_unlearned_for_sampling,
    operational_discharge_ceiling_kw,
    select_learned_consumers,
    solar_absorption_blocked,
)


def test_full_battery_clip_stage1_accounts_for_inverter_self_consumption() -> None:
    # House 300 W, charge 0, measured solar 600 W → explained by inverter ~300 W.
    assert full_battery_clip_stage1(
        battery_soc_percent=96.0,
        battery_power_kw=0.0,
        solar_production_kw=0.6,
        house_consumption_kw=0.3,
    )
    # Charge above 100 W → not stage1
    assert not full_battery_clip_stage1(
        battery_soc_percent=96.0,
        battery_power_kw=-0.2,
        solar_production_kw=0.6,
        house_consumption_kw=0.3,
    )
    # Real surplus (PV ≫ house+inverter) → not stage1
    assert not full_battery_clip_stage1(
        battery_soc_percent=96.0,
        battery_power_kw=0.0,
        solar_production_kw=8.0,
        house_consumption_kw=2.0,
    )


def test_full_battery_clipping_needs_forecast_ge_measured() -> None:
    # Stage1 ok, forecast says more PV available than measured → clip
    assert full_battery_clipping(
        battery_soc_percent=100.0,
        battery_power_kw=0.0,
        solar_production_kw=0.6,
        house_consumption_kw=0.3,
        forecast_current_hour_kw=7.0,
    )
    # Forecast below measured → not clip
    assert not full_battery_clipping(
        battery_soc_percent=100.0,
        battery_power_kw=0.0,
        solar_production_kw=0.6,
        house_consumption_kw=0.3,
        forecast_current_hour_kw=0.4,
    )
    # No forecast → not clip
    assert not full_battery_clipping(
        battery_soc_percent=100.0,
        battery_power_kw=0.0,
        solar_production_kw=0.6,
        house_consumption_kw=0.3,
        forecast_current_hour_kw=None,
    )


def test_full_battery_clip_headroom_is_forecast_minus_house() -> None:
    assert full_battery_clip_headroom_kw(
        house_consumption_kw=3.0, forecast_current_hour_kw=7.0
    ) == 4.0


def test_solar_absorption_blocked_when_charging_at_max() -> None:
    assert solar_absorption_blocked(
        solar_production_kw=10.0,
        house_consumption_kw=2.0,
        battery_power_kw=-5.0,
        max_battery_charge_kw=5.0,
        battery_soc_percent=80.0,
    )


def test_solar_absorption_blocked_full_battery_via_forecast() -> None:
    assert solar_absorption_blocked(
        solar_production_kw=0.6,
        house_consumption_kw=0.3,
        battery_power_kw=0.0,
        max_battery_charge_kw=5.0,
        battery_soc_percent=100.0,
        forecast_current_hour_kw=8.0,
    )
    # Visible surplus without PV≈(house+inverter) is NOT full-battery clip
    assert not solar_absorption_blocked(
        solar_production_kw=8.0,
        house_consumption_kw=2.0,
        battery_power_kw=0.0,
        max_battery_charge_kw=5.0,
        battery_soc_percent=100.0,
        forecast_current_hour_kw=8.0,
    )


def test_compose_bypasses_strategic_when_absorption_blocked() -> None:
    """Full battery + PV surplus must not be choked by the 3 kW strategic tier."""
    ceilings = ConsumerBudgetCeilings(
        instant_kw=6.0,
        strategic_kw=0.0,  # negative daily margin would normally force 0
        night_spread_kw=80.0,
        discharge_kw=80.0,
        solar_absorption_blocked=True,
    )
    assert compose_raw_budget_kw(
        ceilings, marginal_battery_per_kw=0.0, battery_discharging_kw=0.0
    ) == 6.0
    ceilings_no_clip = ConsumerBudgetCeilings(
        instant_kw=6.0,
        strategic_kw=3.0,
        night_spread_kw=80.0,
        discharge_kw=80.0,
        solar_absorption_blocked=False,
    )
    assert compose_raw_budget_kw(
        ceilings_no_clip, marginal_battery_per_kw=0.0, battery_discharging_kw=0.0
    ) == 3.0


def test_select_learned_consumers_respects_discharge_safety_slack() -> None:
    """Legacy path: without safety slack both fit; with slack only the first fits."""
    ordered = ["switch.a", "switch.b"]
    learned = {"switch.a": 2.0, "switch.b": 2.0}
    budget = 10.0
    d_head = 4.0
    m = 1.0
    sel = select_learned_consumers(ordered, learned, budget, d_head, m)
    assert sel == {"switch.a"}


def test_battery_load_delta_partial_pv_overflow() -> None:
    """PV covers house but only part of the new load → overflow hits battery."""
    # solar 2, house 1, extra 2 → after house+extra=3, overflow 1
    assert battery_load_delta_kw(2.0, 1.0, 2.0) == 1.0
    # PV still covers house+extra
    assert battery_load_delta_kw(5.0, 1.0, 2.0) == 0.0
    # Already short → full extra on battery
    assert battery_load_delta_kw(0.5, 1.0, 2.0) == 2.0


def test_select_blocks_when_pv_covers_house_but_not_consumer() -> None:
    """Current marginal would be 0 (PV≥house), but projected overflow breaches ceiling."""
    ordered = ["switch.dvd"]
    learned = {"switch.dvd": 3.0}
    # max discharge 3 → ceiling 3*(1-0.3)=2.1; projected 0+3=3 > 2.1
    max_dis = 3.0
    ceiling = operational_discharge_ceiling_kw(max_dis)
    assert ceiling == 3.0 * (1.0 - DISCHARGE_HEADROOM_FRACTION)
    sel = select_learned_consumers(
        ordered,
        learned,
        budget_kw=10.0,
        discharge_headroom_kw=80.0,  # legacy would allow
        marginal_battery_per_kw=0.0,  # PV covers house *now*
        solar_production_kw=1.0,
        house_consumption_kw=0.8,
        battery_discharge_kw=0.0,
        max_battery_discharge_kw=max_dis,
        currently_on=set(),
    )
    assert sel == set()


def test_select_allows_when_projected_fits_ceiling() -> None:
    ordered = ["switch.dvd"]
    learned = {"switch.dvd": 2.0}
    # max 10 → ceiling 7; projected discharge 2 + safety 0.25 < 7
    sel = select_learned_consumers(
        ordered,
        learned,
        budget_kw=10.0,
        discharge_headroom_kw=80.0,
        marginal_battery_per_kw=0.0,
        solar_production_kw=0.5,
        house_consumption_kw=0.5,
        battery_discharge_kw=0.0,
        max_battery_discharge_kw=10.0,
        currently_on=set(),
    )
    assert sel == {"switch.dvd"}


def test_select_does_not_double_count_already_on() -> None:
    """Consumer already on is in house reading — do not add its kw again as extra."""
    ordered = ["switch.dvd"]
    learned = {"switch.dvd": 3.0}
    # With currently_on: extra=0 → projected=1.0 stays under ceiling 2.1.
    # If double-counted (extra=3): projected≈4 → would be excluded.
    sel = select_learned_consumers(
        ordered,
        learned,
        budget_kw=10.0,
        discharge_headroom_kw=80.0,
        marginal_battery_per_kw=1.0,
        solar_production_kw=0.0,
        house_consumption_kw=3.0,
        battery_discharge_kw=1.0,
        max_battery_discharge_kw=3.0,
        currently_on={"switch.dvd"},
    )
    assert sel == {"switch.dvd"}
    sel_double = select_learned_consumers(
        ordered,
        learned,
        budget_kw=10.0,
        discharge_headroom_kw=80.0,
        marginal_battery_per_kw=1.0,
        solar_production_kw=0.0,
        house_consumption_kw=3.0,
        battery_discharge_kw=1.0,
        max_battery_discharge_kw=3.0,
        currently_on=set(),  # wrongly treat as off → double count vs house
    )
    assert sel_double == set()


def test_select_prefers_currently_on_over_higher_priority_off() -> None:
    """Keep a fitting on load; do not reserve its slot for a higher-priority off consumer."""
    ordered = ["switch.high", "switch.girls"]
    learned = {"switch.high": 2.0, "switch.girls": 2.0}
    sel = select_learned_consumers(
        ordered,
        learned,
        budget_kw=2.5,
        discharge_headroom_kw=80.0,
        marginal_battery_per_kw=0.0,
        currently_on={"switch.girls"},
    )
    assert sel == {"switch.girls"}


def test_select_exclude_ids_frees_budget_for_next() -> None:
    """Stuck / cooldown consumers must not hold learned_target budget."""
    ordered = ["switch.stuck", "switch.girls"]
    learned = {"switch.stuck": 2.0, "switch.girls": 2.0}
    sel = select_learned_consumers(
        ordered,
        learned,
        budget_kw=2.5,
        discharge_headroom_kw=80.0,
        marginal_battery_per_kw=0.0,
        currently_on=set(),
        exclude_ids={"switch.stuck"},
    )
    assert sel == {"switch.girls"}


def test_fits_discharge_ceiling_helper() -> None:
    assert fits_discharge_ceiling_after_extra(
        solar_production_kw=0.0,
        house_consumption_kw=0.5,
        battery_discharge_kw=0.5,
        max_battery_discharge_kw=10.0,
        extra_load_kw=2.0,
        safety_kw=CONSUMER_DISCHARGE_HEADROOM_SAFETY_KW,
    )
    assert not fits_discharge_ceiling_after_extra(
        solar_production_kw=0.0,
        house_consumption_kw=0.5,
        battery_discharge_kw=0.5,
        max_battery_discharge_kw=3.0,
        extra_load_kw=3.0,
        safety_kw=CONSUMER_DISCHARGE_HEADROOM_SAFETY_KW,
    )


def test_next_unlearned_requires_headroom_when_on_battery() -> None:
    ordered = ["switch.a", "switch.b"]
    learned: dict[str, float] = {}
    on_targets: set[str] = set()
    m = 1.0
    assert (
        next_unlearned_for_sampling(
            ordered,
            learned,
            on_targets,
            discharge_headroom_kw=1.5,
            marginal_battery_per_kw=m,
        )
        is None
    )
    assert (
        next_unlearned_for_sampling(
            ordered,
            learned,
            on_targets,
            discharge_headroom_kw=2.0,
            marginal_battery_per_kw=m,
        )
        == "switch.a"
    )


def test_next_unlearned_projected_blocks_tight_ceiling() -> None:
    ordered = ["switch.x"]
    # Assumed 2 kW with solar 1 / house 0.5 → battery delta 1.5; max 2 → ceiling 1.4.
    assert (
        next_unlearned_for_sampling(
            ordered,
            {},
            set(),
            discharge_headroom_kw=80.0,
            marginal_battery_per_kw=0.0,
            solar_production_kw=1.0,
            house_consumption_kw=0.5,
            battery_discharge_kw=0.0,
            max_battery_discharge_kw=2.0,
            currently_on=set(),
        )
        is None
    )


def test_next_unlearned_default_min_headroom_matches_assumed_kw() -> None:
    """Default gate uses CONSUMER_UNLEARNED_ASSUMED_KW (2 kW)."""
    ordered = ["switch.x"]
    learned: dict[str, float] = {}
    on_targets: set[str] = set()
    assert (
        next_unlearned_for_sampling(
            ordered,
            learned,
            on_targets,
            discharge_headroom_kw=CONSUMER_UNLEARNED_ASSUMED_KW - 0.01,
            marginal_battery_per_kw=1.0,
        )
        is None
    )
    assert (
        next_unlearned_for_sampling(
            ordered,
            learned,
            on_targets,
            discharge_headroom_kw=CONSUMER_UNLEARNED_ASSUMED_KW,
            marginal_battery_per_kw=1.0,
        )
        == "switch.x"
    )


def test_next_unlearned_skips_learned_and_on_targets_only() -> None:
    ordered = ["switch.first", "switch.second"]
    learned = {"switch.first": 1.0}
    on_targets = {"switch.second"}
    out = next_unlearned_for_sampling(
        ordered,
        learned,
        on_targets,
        discharge_headroom_kw=5.0,
        marginal_battery_per_kw=0.0,
    )
    assert out is None


def _budget_model(**kw):
    from energy_manager.engine.energy_model import EnergyModel

    base = dict(
        battery_soc=100.0,
        battery_power_kw=0.0,
        solar_production_kw=1.4,
        house_consumption_kw=1.0,
        max_battery_discharge_kw=5.0,
        max_battery_charge_kw=5.0,
        forecast_current_hour_kw=8.0,
        forecast_available=True,
    )
    base.update(kw)
    m = EnergyModel(**base)
    m.daily_margin_kwh = kw.get("daily_margin_kwh", 50.0)
    return m


def _run_budget(model, ordered, learned, on):
    ceilings = compute_raw_budget_kw(
        model, 10.0, on_learned_kw=learned_on_load_kw(ordered, learned, on)
    )
    solar = ceilings.available_solar_kw
    marginal = marginal_battery_load_fraction(solar, model.house_consumption_kw)
    discharge = max(0.0, model.battery_power_kw)
    budget = compose_raw_budget_kw(
        ceilings, marginal_battery_per_kw=marginal, battery_discharging_kw=discharge
    )
    reasons: dict[str, str] = {}
    target = select_learned_consumers(
        ordered,
        learned,
        budget,
        ceilings.discharge_kw,
        marginal,
        solar_production_kw=solar,
        house_consumption_kw=model.house_consumption_kw,
        battery_discharge_kw=discharge,
        max_battery_discharge_kw=model.max_battery_discharge_kw,
        currently_on=on,
        skip_reasons=reasons,
    )
    return ceilings, budget, target, reasons


def test_full_battery_clip_cycle_uses_whole_surplus() -> None:
    """Turning consumers on one by one must not shrink the total budget."""
    ordered = ["switch.a", "switch.b", "switch.c", "switch.d"]
    learned = {e: 2.0 for e in ordered}
    on: set[str] = set()
    for _ in range(3):
        house = 1.0 + 2.0 * len(on)
        model = _budget_model(house_consumption_kw=house, solar_production_kw=house * 1.1 + 0.3)
        ceilings, budget, target, _ = _run_budget(model, ordered, learned, on)
        assert ceilings.solar_absorption_blocked
        assert ceilings.available_solar_kw == 8.0
        assert abs(budget - 7.0) < 1e-6
        assert target == {"switch.a", "switch.b", "switch.c"}
        on.add(next(e for e in ordered if e in target and e not in on))
    house = 7.0
    model = _budget_model(house_consumption_kw=house, solar_production_kw=house * 1.1 + 0.3)
    _, budget, target, reasons = _run_budget(model, ordered, learned, on)
    assert abs(budget - 7.0) < 1e-6
    assert target == on
    assert reasons["switch.d"] == "over_budget"


def test_deficit_reduces_total_budget_below_on_load() -> None:
    ordered = ["switch.a", "switch.b"]
    learned = {"switch.a": 2.0, "switch.b": 2.0}
    # House 5 (1 base + 4 consumers), PV 3.5 → 1.5 kW deficit → total 2.5.
    model = _budget_model(
        battery_soc=80.0,
        battery_power_kw=1.5,
        solar_production_kw=3.5,
        house_consumption_kw=5.0,
        max_battery_discharge_kw=10.0,
        forecast_current_hour_kw=3.5,
    )
    ceilings, budget, target, _ = _run_budget(model, ordered, learned, set(ordered))
    assert abs(ceilings.instant_kw - 2.5) < 1e-6
    assert abs(budget - 2.5) < 1e-6
    assert target == {"switch.a"}


def test_strategic_cap_stays_a_total_cap() -> None:
    ordered = ["switch.a", "switch.b"]
    learned = {"switch.a": 2.0, "switch.b": 2.0}
    model = _budget_model(
        battery_soc=80.0,
        battery_power_kw=-1.0,
        solar_production_kw=12.0,
        house_consumption_kw=3.0,
        daily_margin_kwh=10.0,
    )
    ceilings, budget, target, _ = _run_budget(model, ordered, learned, {"switch.a"})
    assert ceilings.instant_kw == 10.0  # 12 - 3 - 1 + 2
    assert budget == 3.0
    assert target == {"switch.a"}
    assert binding_budget_limit(
        ceilings, marginal_battery_per_kw=0.0, battery_discharging_kw=0.0
    ) == "strategic"


def test_discharge_headroom_on_total_basis() -> None:
    model = _budget_model(battery_power_kw=1.0, max_battery_discharge_kw=10.0)
    ceilings = compute_raw_budget_kw(model, 10.0, on_learned_kw=2.0)
    # ceiling 7 - discharge 1 + on 2
    assert abs(ceilings.discharge_kw - 8.0) < 1e-6


def test_unselected_on_consumer_keeps_its_budget_share() -> None:
    ordered = ["switch.manual", "switch.small"]
    learned = {"switch.manual": 3.0, "switch.small": 1.0}
    reasons: dict[str, str] = {}
    sel = select_learned_consumers(
        ordered,
        learned,
        budget_kw=2.0,
        discharge_headroom_kw=80.0,
        marginal_battery_per_kw=0.0,
        currently_on={"switch.manual"},
        skip_reasons=reasons,
    )
    assert sel == set()
    assert reasons["switch.small"] == "over_budget"
    assert committed_learned_kw(ordered, learned, sel, {"switch.manual"}) == 3.0


def test_available_solar_is_measured_without_clip() -> None:
    model = _budget_model(battery_soc=70.0, solar_production_kw=4.0, house_consumption_kw=1.0)
    assert compute_raw_budget_kw(model, 10.0).available_solar_kw == 4.0
