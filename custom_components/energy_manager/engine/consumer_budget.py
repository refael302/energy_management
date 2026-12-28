"""
Consumer load budget (kW): combine instantaneous sensors, daily margin, night bridge,
and battery discharge headroom (fixed fraction of max discharge kW). Pure functions + hysteresis + greedy selection.

Instant surplus (v1):
  charge_kw = max(0, -battery_power_kw)  # negative battery power = charging (HA convention)
  a = max(0, solar_production_kw - house_consumption_kw - charge_kw)
       → PV not absorbed by house or battery charge (export / unused production proxy)
  b = max(0, inverter_size_kw - solar_production_kw) is a capacity ceiling, not surplus.
    It is added only when PV > ~0.5 kW and the battery charges at >= 90% of max charge
    (production likely clipped). instant_kw = a + b in that case, else a only.

When solar cannot be absorbed by the battery (charge at max current, or full-battery clip
confirmed by hourly forecast), compose_raw_budget_kw bypasses strategic/night-spread caps
so unused PV is wasted into consumers (goal: keep the battery full).

Full-battery clip (curtailable inverters; measured PV often ≈ house + inverter draw):
  stage1: SOC≥95%, charge 0–100 W, and
          (0.9 × PV) within ±10% of (house + 0.3 kW inverter self-consumption);
  stage2: forecast kW for this hour ≥ measured PV → clipping confirmed;
  budget headroom ≈ forecast_hour_kw − house_kw.

Budget basis: the composed budget is the *total* kW allowed for learned consumers,
including those already on. Ceilings measured after the current house load (instant
surplus, discharge headroom) get the learned kW of on consumers added back, because
select_learned_consumers charges those consumers against the budget again.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from ..const import (
    CONSUMER_BUDGET_MARGIN_HIGH_CAP_KW,
    CONSUMER_BUDGET_MARGIN_LARGE_CAP_KW,
    CONSUMER_BUDGET_MARGIN_MEDIUM_CAP_KW,
    CONSUMER_BUDGET_MARGIN_NEG_CAP_KW,
    CONSUMER_DISCHARGE_HEADROOM_SAFETY_KW,
    CONSUMER_UNLEARNED_ASSUMED_KW,
    DISCHARGE_HEADROOM_FRACTION,
    FULL_BATTERY_CLIP_CHARGE_MAX_KW,
    FULL_BATTERY_CLIP_INVERTER_SELF_KW,
    FULL_BATTERY_CLIP_MIN_SOC_PERCENT,
    FULL_BATTERY_CLIP_PV_FACTOR,
    FULL_BATTERY_CLIP_PV_HOUSE_TOLERANCE,
    MIN_EFFECTIVE_MAX_BATTERY_POWER_KW,
    MARGIN_HIGH_THRESHOLD,
    MARGIN_MEDIUM_MAX,
)

from .battery_horizon import compute_battery_edge_horizons

if TYPE_CHECKING:
    from .energy_model import EnergyModel

_BATTERY_LOAD_MARGIN = 0.05
_TRIM_MIN_HORIZON_HOURS = 4
_TRIM_MAX_HORIZON_HOURS = 24
_TRIM_PV_RAMP_HOURS = 2
_CHARGE_AT_MAX_FRACTION = 0.9
_MIN_SOLAR_FOR_INVERTER_HEADROOM_KW = 0.5


@dataclass
class ConsumerBudgetCeilings:
    """Per-ceiling breakdown for diagnostics (kW, all >= 0)."""

    instant_kw: float
    strategic_kw: float
    night_spread_kw: float
    discharge_kw: float
    # True when PV cannot be absorbed by the battery (full SOC or charge-current ceiling).
    solar_absorption_blocked: bool = False
    # PV kW available to consumers: forecast for this hour during full-battery clip,
    # otherwise measured production. Shared by the budget and the discharge projections.
    available_solar_kw: float = 0.0
    # Learned kW of currently-on consumers added back into instant_kw / discharge_kw.
    on_learned_kw: float = 0.0


def _charge_kw(battery_power_kw: float) -> float:
    """Positive charge power (HA: negative battery_power_kw = charging)."""
    return max(0.0, -float(battery_power_kw))


def charging_at_max_rate(
    battery_power_kw: float,
    max_battery_charge_kw: float,
) -> bool:
    """True when battery charge power is at/near the configured/learned max."""
    max_c = float(max_battery_charge_kw)
    if max_c <= 0:
        return False
    return _charge_kw(battery_power_kw) >= _CHARGE_AT_MAX_FRACTION * max_c


def pv_matches_local_sink(
    solar_production_kw: float,
    house_consumption_kw: float,
    *,
    pv_factor: float = FULL_BATTERY_CLIP_PV_FACTOR,
    inverter_self_kw: float = FULL_BATTERY_CLIP_INVERTER_SELF_KW,
    tolerance: float = FULL_BATTERY_CLIP_PV_HOUSE_TOLERANCE,
) -> bool:
    """
    True when measured PV is explained by house load + inverter self-consumption.

    clip_pv = pv_factor × solar
    load_cmp = house + inverter_self_kw
    Match when |clip_pv − load_cmp| / max(clip_pv, load_cmp) ≤ tolerance.

    Example: house 0.3 kW, charge 0, solar 0.6 kW → clip 0.54 vs load 0.6 (within 10%).
    """
    solar = max(0.0, float(solar_production_kw))
    house = max(0.0, float(house_consumption_kw))
    clip_pv = max(0.0, float(pv_factor)) * solar
    load_cmp = house + max(0.0, float(inverter_self_kw))
    denom = max(clip_pv, load_cmp)
    if denom < _MIN_SOLAR_FOR_INVERTER_HEADROOM_KW:
        return False
    return abs(clip_pv - load_cmp) / denom <= max(0.0, float(tolerance))


# Back-compat alias for older tests / imports.
def pv_matches_house_load(
    solar_production_kw: float,
    house_consumption_kw: float,
    *,
    tolerance: float = FULL_BATTERY_CLIP_PV_HOUSE_TOLERANCE,
) -> bool:
    return pv_matches_local_sink(
        solar_production_kw,
        house_consumption_kw,
        tolerance=tolerance,
    )


def full_battery_clip_stage1(
    *,
    battery_soc_percent: float,
    battery_power_kw: float,
    solar_production_kw: float,
    house_consumption_kw: float,
    min_soc_percent: float = FULL_BATTERY_CLIP_MIN_SOC_PERCENT,
    charge_max_kw: float = FULL_BATTERY_CLIP_CHARGE_MAX_KW,
) -> bool:
    """
    Preconditions for full-battery PV clip (before forecast confirm):
      SOC at/above full, charge into battery in [0, 100 W], not discharging,
      and (0.9×PV) ≈ (house + inverter self-consumption).
    """
    if float(battery_soc_percent) + 1e-9 < float(min_soc_percent):
        return False
    # Reject meaningful discharge (charge window is 0–100 W only).
    if float(battery_power_kw) > float(charge_max_kw):
        return False
    charge = _charge_kw(battery_power_kw)
    if charge - float(charge_max_kw) > 1e-9:
        return False
    return pv_matches_local_sink(solar_production_kw, house_consumption_kw)


def full_battery_clipping(
    *,
    battery_soc_percent: float,
    battery_power_kw: float,
    solar_production_kw: float,
    house_consumption_kw: float,
    forecast_current_hour_kw: float | None,
) -> bool:
    """
    Full-battery clip: stage1 sensors, then forecast for this hour >= measured PV.

    When the inverter curtails, measured PV often tracks the house load — surplus is
    invisible on sensors; the hourly forecast confirms expected production was higher.
    """
    if not full_battery_clip_stage1(
        battery_soc_percent=battery_soc_percent,
        battery_power_kw=battery_power_kw,
        solar_production_kw=solar_production_kw,
        house_consumption_kw=house_consumption_kw,
    ):
        return False
    if forecast_current_hour_kw is None:
        return False
    fc = float(forecast_current_hour_kw)
    if fc <= 0:
        return False
    return fc + 1e-6 >= max(0.0, float(solar_production_kw))


def solar_absorption_blocked(
    *,
    solar_production_kw: float,
    house_consumption_kw: float,
    battery_power_kw: float,
    max_battery_charge_kw: float,
    battery_soc_percent: float,
    forecast_current_hour_kw: float | None = None,
) -> bool:
    """
    True when solar cannot be absorbed by the battery right now.

    Same underlying state, two easy sensor paths:
      - charge current already at max (current-limit clip), or
      - full-battery clip (SOC full + tiny charge + PV≈house, confirmed by hour forecast).
    """
    if (
        float(solar_production_kw) > _MIN_SOLAR_FOR_INVERTER_HEADROOM_KW
        and charging_at_max_rate(battery_power_kw, max_battery_charge_kw)
    ):
        return True
    return full_battery_clipping(
        battery_soc_percent=battery_soc_percent,
        battery_power_kw=battery_power_kw,
        solar_production_kw=solar_production_kw,
        house_consumption_kw=house_consumption_kw,
        forecast_current_hour_kw=forecast_current_hour_kw,
    )


def full_battery_clip_headroom_kw(
    *,
    house_consumption_kw: float,
    forecast_current_hour_kw: float,
) -> float:
    """kW that can still be wasted on consumers while staying on forecast PV capability."""
    return max(0.0, float(forecast_current_hour_kw) - max(0.0, float(house_consumption_kw)))


def _instant_surplus_parts(
    solar_production_kw: float,
    house_consumption_kw: float,
    battery_power_kw: float,
    inverter_size_kw: float,
    max_battery_charge_kw: float = 0.0,
) -> tuple[float, float]:
    """Return (signed PV balance after house and charge, inverter headroom while clipping)."""
    charge_kw = _charge_kw(battery_power_kw)
    balance = solar_production_kw - house_consumption_kw - charge_kw
    if inverter_size_kw and inverter_size_kw > 0:
        if (
            solar_production_kw > _MIN_SOLAR_FOR_INVERTER_HEADROOM_KW
            and charging_at_max_rate(battery_power_kw, max_battery_charge_kw)
        ):
            return balance, max(0.0, inverter_size_kw - solar_production_kw)
    return balance, 0.0


def compute_instant_surplus_kw(
    solar_production_kw: float,
    house_consumption_kw: float,
    battery_power_kw: float,
    inverter_size_kw: float,
    max_battery_charge_kw: float = 0.0,
) -> float:
    """
    Estimate kW that can be diverted to additional household consumers without relying
    on new PV physics — export-like surplus plus optional inverter headroom.

    battery_power_kw: positive = discharge, negative = charge (see Energy Manager sensors).

    (inverter - solar) is a capacity ceiling, not surplus. It is only counted when PV is
    producing and the battery is charging at ~its max rate (production likely clipped);
    never at night / low sun / while the battery still has charge headroom.
    """
    balance, headroom = _instant_surplus_parts(
        solar_production_kw,
        house_consumption_kw,
        battery_power_kw,
        inverter_size_kw,
        max_battery_charge_kw,
    )
    return max(0.0, balance) + headroom


def strategic_waste_cap_kw(model: EnergyModel) -> float:
    """Tighter cap when daily margin is small; 0 when EOD target unreachable."""
    if not getattr(model, "forecast_available", True):
        return CONSUMER_BUDGET_MARGIN_HIGH_CAP_KW
    margin = float(getattr(model, "daily_margin_kwh", -1.0))
    if margin < 0:
        return CONSUMER_BUDGET_MARGIN_NEG_CAP_KW
    if margin <= MARGIN_HIGH_THRESHOLD:
        return CONSUMER_BUDGET_MARGIN_HIGH_CAP_KW
    if margin <= MARGIN_MEDIUM_MAX:
        return CONSUMER_BUDGET_MARGIN_MEDIUM_CAP_KW
    return CONSUMER_BUDGET_MARGIN_LARGE_CAP_KW


def night_spread_cap_kw(model: EnergyModel) -> float:
    """
    Average kW to spread night_bridge usable energy until first PV, when night bridge is relaxed.
    """
    if not getattr(model, "night_bridge_relaxed", False):
        return CONSUMER_BUDGET_MARGIN_LARGE_CAP_KW
    usable = float(getattr(model, "night_bridge_usable_kwh", 0.0))
    hours = float(getattr(model, "hours_until_first_pv", 0.0))
    hours = max(hours, 0.25)
    return max(0.0, usable / hours)


def _battery_discharge_headroom_kw(
    model: EnergyModel, on_learned_kw: float = 0.0
) -> float:
    """
    kW margin before hitting operational discharge ceiling (max kW × (1 - headroom)).
    When not discharging, returns a large cap (not binding).

    on_learned_kw is added back so the result is a total-consumer allowance: the
    remaining headroom for new consumers is unchanged.
    """
    discharge_kw = max(0.0, model.battery_power_kw)
    if discharge_kw <= 0.01:
        return CONSUMER_BUDGET_MARGIN_LARGE_CAP_KW

    m_kw = max(MIN_EFFECTIVE_MAX_BATTERY_POWER_KW, float(model.max_battery_discharge_kw))
    operational_ceiling_kw = m_kw * (1.0 - DISCHARGE_HEADROOM_FRACTION)
    if operational_ceiling_kw <= 0:
        return CONSUMER_BUDGET_MARGIN_LARGE_CAP_KW

    return max(0.0, operational_ceiling_kw - discharge_kw + max(0.0, on_learned_kw))


def marginal_battery_load_fraction(
    solar_production_kw: float,
    house_consumption_kw: float,
) -> float:
    """
    Fraction of each additional kW of consumer load expected to come from battery discharge
    when PV is not already covering house (conservative 0..1).

    Note: this is the *current* snapshot. For turn-on gating prefer
    ``battery_load_delta_kw`` / ``projected_discharge_kw`` which evaluate house+extra.
    """
    if solar_production_kw + 0.05 >= house_consumption_kw:
        return 0.0
    return 1.0


def battery_load_delta_kw(
    solar_production_kw: float,
    house_consumption_kw: float,
    extra_load_kw: float,
) -> float:
    """
    Increase in battery-served house load (kW) after adding extra_load_kw to the house.

    If PV still covers house+extra → 0. If PV already short → full extra.
    If PV covers only part of the extra → only the overflow hits the battery.
    """
    extra = max(0.0, float(extra_load_kw))
    if extra <= 1e-9:
        return 0.0
    solar = max(0.0, float(solar_production_kw))
    house = max(0.0, float(house_consumption_kw))
    before = max(0.0, house - solar)
    after = max(0.0, house + extra - solar)
    return max(0.0, after - before)


def operational_discharge_ceiling_kw(max_battery_discharge_kw: float) -> float:
    """Operational discharge ceiling (kW): max × (1 - headroom fraction)."""
    m_kw = max(MIN_EFFECTIVE_MAX_BATTERY_POWER_KW, float(max_battery_discharge_kw))
    return max(0.0, m_kw * (1.0 - DISCHARGE_HEADROOM_FRACTION))


def projected_discharge_kw(
    *,
    solar_production_kw: float,
    house_consumption_kw: float,
    battery_discharge_kw: float,
    extra_load_kw: float,
) -> float:
    """Estimated battery discharge kW after adding extra_load not yet in the house reading."""
    delta = battery_load_delta_kw(
        solar_production_kw, house_consumption_kw, extra_load_kw
    )
    return max(0.0, float(battery_discharge_kw)) + delta


def fits_discharge_ceiling_after_extra(
    *,
    solar_production_kw: float,
    house_consumption_kw: float,
    battery_discharge_kw: float,
    max_battery_discharge_kw: float,
    extra_load_kw: float,
    safety_kw: float | None = None,
) -> bool:
    """True if projected discharge after extra_load stays within operational ceiling + safety."""
    safety = (
        max(0.0, float(CONSUMER_DISCHARGE_HEADROOM_SAFETY_KW))
        if safety_kw is None
        else max(0.0, float(safety_kw))
    )
    ceiling = operational_discharge_ceiling_kw(max_battery_discharge_kw)
    projected = projected_discharge_kw(
        solar_production_kw=solar_production_kw,
        house_consumption_kw=house_consumption_kw,
        battery_discharge_kw=battery_discharge_kw,
        extra_load_kw=extra_load_kw,
    )
    return projected + safety - ceiling <= 1e-6


def learned_on_load_kw(
    consumers_ordered: list[str],
    learned_kw: dict[str, float],
    currently_on: set[str] | frozenset[str],
) -> float:
    """Learned kW of the listed consumers that are currently on."""
    return sum(
        max(0.0, float(learned_kw[e]))
        for e in consumers_ordered
        if e in currently_on and e in learned_kw
    )


def committed_learned_kw(
    consumers_ordered: list[str],
    learned_kw: dict[str, float],
    target: set[str] | frozenset[str],
    currently_on: set[str] | frozenset[str],
) -> float:
    """
    Learned kW already claimed from the total budget: selected consumers plus any
    on consumer left out of the target (it is still drawing power).
    """
    return sum(
        max(0.0, float(learned_kw[e]))
        for e in consumers_ordered
        if e in learned_kw and (e in target or e in currently_on)
    )


def compute_raw_budget_kw(
    model: EnergyModel,
    inverter_size_kw: float,
    on_learned_kw: float = 0.0,
) -> ConsumerBudgetCeilings:
    """
    Compose ceiling components; caller takes min(...) for raw budget.

    on_learned_kw: learned kW of consumers already on. Their load is inside
    house_consumption_kw, so it is added back to the instant and discharge ceilings.
    A deficit (house above available PV) is subtracted before that add-back.
    """
    on_kw = max(0.0, float(on_learned_kw))
    max_charge = float(getattr(model, "max_battery_charge_kw", 0.0))
    solar = float(model.solar_production_kw)
    house = float(model.house_consumption_kw)
    batt_p = float(model.battery_power_kw)
    soc = float(getattr(model, "battery_soc", 0.0))
    fc_hour = float(getattr(model, "forecast_current_hour_kw", 0.0) or 0.0)
    fc_arg: float | None = fc_hour if fc_hour > 0 else None

    balance, headroom = _instant_surplus_parts(
        solar,
        house,
        batt_p,
        inverter_size_kw,
        max_battery_charge_kw=max_charge,
    )
    instant = max(0.0, balance) + headroom + max(0.0, on_kw + min(0.0, balance))
    available_solar = solar
    # Full-battery clip: measured PV≈house so sensor surplus is ~0; use forecast−house.
    if full_battery_clipping(
        battery_soc_percent=soc,
        battery_power_kw=batt_p,
        solar_production_kw=solar,
        house_consumption_kw=house,
        forecast_current_hour_kw=fc_arg,
    ):
        available_solar = max(solar, fc_hour)
        clip_headroom = full_battery_clip_headroom_kw(
            house_consumption_kw=house,
            forecast_current_hour_kw=fc_hour,
        )
        clip_deficit = max(0.0, house - fc_hour)
        instant = max(instant, clip_headroom + max(0.0, on_kw - clip_deficit))

    strategic = strategic_waste_cap_kw(model)
    night_sp = night_spread_cap_kw(model)
    discharge = _battery_discharge_headroom_kw(model, on_kw)
    blocked = solar_absorption_blocked(
        solar_production_kw=solar,
        house_consumption_kw=house,
        battery_power_kw=batt_p,
        max_battery_charge_kw=max_charge,
        battery_soc_percent=soc,
        forecast_current_hour_kw=fc_arg,
    )
    return ConsumerBudgetCeilings(
        instant_kw=round(instant, 3),
        strategic_kw=round(strategic, 3),
        night_spread_kw=round(night_sp, 3),
        discharge_kw=round(discharge, 3),
        solar_absorption_blocked=blocked,
        available_solar_kw=available_solar,
        on_learned_kw=round(on_kw, 3),
    )


def compose_raw_budget_kw(
    ceilings: ConsumerBudgetCeilings,
    *,
    marginal_battery_per_kw: float,
    battery_discharging_kw: float,
) -> float:
    """
    Take min of instant, strategic, night spread, and (if relevant) discharge ceiling.

    When PV cannot be absorbed by the battery (full SOC or charge-current limit),
    forecast conservatism (strategic / night-spread) is bypassed: unused solar should be
    wasted into consumers. Discharge ceiling still applies when the battery is already
    discharging (physical safety).

    Discharge ceiling is ignored (non-binding) when extra load is expected to be served
    from PV (marginal_battery ~ 0) and battery is not discharging.
    """
    _, value = _binding_ceiling(
        ceilings,
        marginal_battery_per_kw=marginal_battery_per_kw,
        battery_discharging_kw=battery_discharging_kw,
    )
    return max(0.0, value)


def _binding_ceiling(
    ceilings: ConsumerBudgetCeilings,
    *,
    marginal_battery_per_kw: float,
    battery_discharging_kw: float,
) -> tuple[str, float]:
    use_discharge = (
        marginal_battery_per_kw > _BATTERY_LOAD_MARGIN
        or battery_discharging_kw > 0.05
    )
    d = ceilings.discharge_kw if use_discharge else CONSUMER_BUDGET_MARGIN_LARGE_CAP_KW
    candidates = [("instant", float(ceilings.instant_kw))]
    if not ceilings.solar_absorption_blocked:
        candidates += [
            ("strategic", float(ceilings.strategic_kw)),
            ("night_spread", float(ceilings.night_spread_kw)),
        ]
    candidates.append(("discharge", float(d)))
    return min(candidates, key=lambda c: c[1])


def binding_budget_limit(
    ceilings: ConsumerBudgetCeilings,
    *,
    marginal_battery_per_kw: float,
    battery_discharging_kw: float,
) -> str:
    """Name of the ceiling that limits the composed budget (for diagnostics)."""
    return _binding_ceiling(
        ceilings,
        marginal_battery_per_kw=marginal_battery_per_kw,
        battery_discharging_kw=battery_discharging_kw,
    )[0]


def apply_hysteresis(
    raw_budget_kw: float,
    locked_budget_kw: float | None,
    hysteresis_ratio: float,
    *,
    epsilon_kw: float = 0.05,
) -> tuple[float, bool]:
    """
    Return (budget_to_use, did_update_lock).
    If locked is None, always adopt raw. Else keep locked unless relative change >= ratio.
    """
    hyst = max(0.01, min(0.95, hysteresis_ratio))
    if locked_budget_kw is None:
        return max(0.0, raw_budget_kw), True
    locked = max(0.0, locked_budget_kw)
    raw = max(0.0, raw_budget_kw)
    denom = max(locked, epsilon_kw)
    if abs(raw - locked) / denom >= hyst:
        return raw, True
    return locked, False


def select_learned_consumers(
    consumers_ordered: list[str],
    learned_kw: dict[str, float],
    budget_kw: float,
    discharge_headroom_kw: float,
    marginal_battery_per_kw: float,
    *,
    solar_production_kw: float | None = None,
    house_consumption_kw: float | None = None,
    battery_discharge_kw: float | None = None,
    max_battery_discharge_kw: float | None = None,
    currently_on: set[str] | frozenset[str] | None = None,
    exclude_ids: set[str] | frozenset[str] | None = None,
    skip_reasons: dict[str, str] | None = None,
) -> set[str]:
    """
    Greedy selection under budget + discharge gates.

    budget_kw is the total allowance for all learned consumers, on and off.

    Two passes (each in config priority order):
      1) Keep currently-on learned consumers that still fit — avoids shedding a working
         load just to reserve budget for a higher-priority consumer that is off (or stuck).
      2) Fill remaining budget with off consumers by priority. On consumers that did not
         fit still hold their share, since they keep drawing until they are turned off.

    ``skip_reasons``, when given, is filled with why each learned consumer was left out.

    ``exclude_ids`` skips consumers entirely (e.g. turn-on cooldown after no-effect), so
    they do not hold budget slots while they cannot be started.

    When solar/house/max_discharge are provided, gate on *projected* discharge after the
    new load (house+extra), not only the current marginal snapshot (which is 0 whenever
    PV covers the house *before* the consumer turns on).

    Legacy path (no solar/house): ``(total * marginal) + safety <= discharge_headroom``.
    """
    selected: set[str] = set()
    total_learned = 0.0
    budget = max(0.0, budget_kw)
    d_head = max(0.0, discharge_headroom_kw)
    m = max(0.0, min(1.0, marginal_battery_per_kw))
    on = set(currently_on or ())
    exclude = set(exclude_ids or ())
    use_projected = (
        solar_production_kw is not None
        and house_consumption_kw is not None
        and battery_discharge_kw is not None
        and max_battery_discharge_kw is not None
    )

    safety = max(0.0, float(CONSUMER_DISCHARGE_HEADROOM_SAFETY_KW))

    def _skip(eid: str, reason: str) -> bool:
        if skip_reasons is not None:
            skip_reasons[eid] = reason
        return False

    def _try_add(eid: str) -> bool:
        nonlocal total_learned
        if eid in selected or eid in exclude:
            return False
        kw = learned_kw.get(eid)
        if kw is None or eid not in learned_kw:
            return False
        if total_learned + kw - budget > 1e-6:
            return _skip(eid, "over_budget")
        if use_projected:
            tentative = selected | {eid}
            extra_new = sum(
                float(learned_kw[e]) for e in tentative if e not in on and e in learned_kw
            )
            if not fits_discharge_ceiling_after_extra(
                solar_production_kw=float(solar_production_kw),
                house_consumption_kw=float(house_consumption_kw),
                battery_discharge_kw=float(battery_discharge_kw),
                max_battery_discharge_kw=float(max_battery_discharge_kw),
                extra_load_kw=extra_new,
                safety_kw=safety,
            ):
                return _skip(eid, "discharge_ceiling")
        else:
            load_on_battery = (total_learned + kw) * m
            if load_on_battery + safety - d_head > 1e-6:
                return _skip(eid, "discharge_ceiling")
        selected.add(eid)
        total_learned += kw
        return True

    for eid in consumers_ordered:
        if eid in on:
            _try_add(eid)
    for eid in consumers_ordered:
        if eid in on and eid not in selected and eid in learned_kw:
            total_learned += max(0.0, float(learned_kw[eid]))
    for eid in consumers_ordered:
        if eid not in on:
            _try_add(eid)

    return selected


def next_unlearned_for_sampling(
    consumers_ordered: list[str],
    learned_kw: dict[str, float],
    on_targets: set[str],
    *,
    discharge_headroom_kw: float,
    marginal_battery_per_kw: float,
    min_headroom_for_unknown_kw: float = CONSUMER_UNLEARNED_ASSUMED_KW,
    solar_production_kw: float | None = None,
    house_consumption_kw: float | None = None,
    battery_discharge_kw: float | None = None,
    max_battery_discharge_kw: float | None = None,
    currently_on: set[str] | frozenset[str] | None = None,
    pending_extra_kw: float = 0.0,
) -> str | None:
    """
    First (priority) consumer that is off, not learned, not already targeted for turn-on.
    Skip if projected discharge after assumed unknown load would breach the ceiling
    (or, legacy: headroom below min when already on battery).
    """
    use_projected = (
        solar_production_kw is not None
        and house_consumption_kw is not None
        and battery_discharge_kw is not None
        and max_battery_discharge_kw is not None
    )
    if use_projected:
        # pending_extra: learned targets not yet on; assumed kw for the unlearned probe.
        extra = max(0.0, float(pending_extra_kw)) + max(
            0.0, float(min_headroom_for_unknown_kw)
        )
        if not fits_discharge_ceiling_after_extra(
            solar_production_kw=float(solar_production_kw),
            house_consumption_kw=float(house_consumption_kw),
            battery_discharge_kw=float(battery_discharge_kw),
            max_battery_discharge_kw=float(max_battery_discharge_kw),
            extra_load_kw=extra,
        ):
            return None
    else:
        m = max(0.0, min(1.0, marginal_battery_per_kw))
        if m >= 0.99 and discharge_headroom_kw < min_headroom_for_unknown_kw:
            return None
    for eid in consumers_ordered:
        if eid in learned_kw:
            continue
        if eid in on_targets:
            continue
        if use_projected and eid in set(currently_on or ()):
            continue
        return eid
    return None


def trim_learned_consumers_for_very_low_horizon(
    selected: set[str],
    consumers_ordered: list[str],
    learned_kw: dict[str, float],
    marginal_battery_per_kw: float,
    *,
    now_local: datetime,
    soc_percent: float,
    capacity_kwh: float,
    very_low_percent: float,
    target_full_percent: float,
    max_charge_kw: float,
    max_discharge_kw: float,
    baseline_hourly_kw: list[float],
    pv_kw_slots: list[float],
    time_iso_slots: list[str],
    hours_until_first_pv: float,
    solar_production_kw: float | None = None,
    house_consumption_kw: float | None = None,
    currently_on: set[str] | frozenset[str] | None = None,
) -> set[str]:
    """
    Drop lowest-priority selected consumers until PV+baseline+extra projection does not
    cross very_low within the hourly forecast horizon (or until a simple kWh fallback passes).

    When solar/house are provided, battery-served extra load uses projected overflow
    (house+new consumers − PV), not only the current marginal snapshot.
    """
    m = max(0.0, min(1.0, marginal_battery_per_kw))
    use_projected = solar_production_kw is not None and house_consumption_kw is not None
    on = set(currently_on or ())

    ordered_sel = [eid for eid in consumers_ordered if eid in selected]
    if not ordered_sel:
        return set()

    def _battery_extra_kw(eids: list[str]) -> float:
        if use_projected:
            extra_new = sum(
                float(learned_kw.get(eid, 0.0)) for eid in eids if eid not in on
            )
            return battery_load_delta_kw(
                float(solar_production_kw),
                float(house_consumption_kw),
                extra_new,
            )
        return sum(learned_kw.get(eid, 0.0) for eid in eids) * m

    # No battery impact projected and current marginal says PV covers house → keep set.
    if _battery_extra_kw(ordered_sel) < _BATTERY_LOAD_MARGIN and m < _BATTERY_LOAD_MARGIN:
        return set(selected)

    forecast_ok = (
        len(pv_kw_slots) >= 1
        and len(pv_kw_slots) == len(time_iso_slots)
        and capacity_kwh > 0
    )
    if forecast_ok:
        # Realistic window: until first PV (+ ramp slots), not the whole 48 h forecast.
        n_win = int(
            min(
                _TRIM_MAX_HORIZON_HOURS,
                max(
                    _TRIM_MIN_HORIZON_HOURS,
                    math.ceil(max(0.0, float(hours_until_first_pv or 0.0)))
                    + _TRIM_PV_RAMP_HOURS,
                ),
            )
        )
        pv_kw_slots = pv_kw_slots[:n_win]
        time_iso_slots = time_iso_slots[:n_win]

    while ordered_sel:
        total_kw = _battery_extra_kw(ordered_sel)
        if total_kw < _BATTERY_LOAD_MARGIN:
            break
        safe = False
        if forecast_ok:
            _, to_vl = compute_battery_edge_horizons(
                now_local=now_local,
                soc_percent=soc_percent,
                capacity_kwh=capacity_kwh,
                max_charge_kw=max_charge_kw,
                max_discharge_kw=max_discharge_kw,
                pv_kw_slots=pv_kw_slots,
                time_iso_slots=time_iso_slots,
                baseline_hourly_kw=baseline_hourly_kw,
                target_full_percent=target_full_percent,
                target_very_low_percent=very_low_percent,
                extra_house_load_kw=total_kw,
            )
            safe = to_vl.hours_until is None
        else:
            h = max(0.5, float(hours_until_first_pv or 12.0))
            usable = max(
                0.0,
                (soc_percent - very_low_percent) / 100.0 * capacity_kwh,
            )
            safe = total_kw * h <= usable * 0.95
        if safe:
            break
        ordered_sel.pop()

    return set(ordered_sel)
