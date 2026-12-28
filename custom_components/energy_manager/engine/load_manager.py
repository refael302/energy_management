"""
Load manager – ACTIONS: turn on/off consumer switches (and optional lights) by priority.
Wasting mode uses learned consumer budget from coordinator (greedy target set by list order),
with turn-on attempts advancing strictly along the user list (round-robin cursor): each tick
scans forward from the cursor, skipping ineligible / unavailable / already-on consumers until
one turn-on is issued or the list is exhausted once.
1 min between actions for learned entities and 5 min for unlearned (learning path).
After the integration turns a consumer on, it is not turned off again until
CONSUMER_MIN_ON_MINUTES (learned) or CONSUMER_MIN_ON_UNLEARNED_MINUTES have elapsed
(saving / discharge_over_limit exempt).
After the integration turns a consumer off (wasting not-in-target, normal LIFO, or
discharge shed), re-turn-on is blocked for CONSUMER_MIN_OFF_MINUTES (discharge shed
uses the same floor via DISCHARGE_SHED_COOLDOWN_SEC).
Saving mode runs bulk turn-off only on entry to saving (still only calls turn_off
for entities that are on). Emergency saving repeats bulk at EMERGENCY_SAVING_BULK_INTERVAL_SEC
while the mode stays active.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from ..const import (
    CONSUMER_ACTION_DELAY_LEARNED_MINUTES,
    CONSUMER_ACTION_DELAY_UNLEARNED_MINUTES,
    CONSUMER_MIN_OFF_MINUTES,
    CONSUMER_MIN_ON_MINUTES,
    CONSUMER_MIN_ON_UNLEARNED_MINUTES,
    CONSUMER_SKIP_LOG_INTERVAL_SEC,
    CONSUMER_UNLEARNED_ASSUMED_KW,
    DISCHARGE_SHED_COOLDOWN_SEC,
    SYSTEM_MODE_EMERGENCY_SAVING,
    SYSTEM_MODE_SAVING,
    SYSTEM_MODE_WASTING,
)
from ..decision_context import DecisionContext
from ..integration_log import async_log_event
from .consumer_budget import (
    committed_learned_kw,
    fits_discharge_ceiling_after_extra,
    learned_on_load_kw,
)

_LOGGER = logging.getLogger(__name__)

# Consumer switches / input_booleans: only act when HA reports a definite on/off.
_NON_ACTIONABLE_SKIP_LOG = "Skipping consumer %s - state is %s"


def _action_summary_bulk_consumers_off(
    decision_context: DecisionContext, *, count: int, reason_code: str
) -> str:
    d = decision_context.to_flat_log_dict()
    return (
        f"Bulk off {count} consumers | {reason_code} | "
        f"mode={d['system_mode']} soc={d['battery_soc_percent']}%"
    )[:200]


def _action_summary_super_saving(*, count: int, reason_code: str) -> str:
    return f"Super-saving off {count} devices | {reason_code}"[:200]


def _action_summary_entity_off(
    decision_context: DecisionContext, entity_id: str, reason_code: str
) -> str:
    d = decision_context.to_flat_log_dict()
    return (
        f"Turn off {entity_id} | {reason_code} | mode={d['system_mode']}"
    )[:200]


def _action_summary_entity_on(
    decision_context: DecisionContext, entity_id: str, reason_code: str
) -> str:
    d = decision_context.to_flat_log_dict()
    return f"Turn on {entity_id} | {reason_code} | mode={d['system_mode']}"[:200]


def _action_summary_discharge_noop(decision_context: DecisionContext) -> str:
    return "Discharge limit noop | discharge_over_limit_no_targets"[:200]


# Entities that can be used as consumers (turn_on/turn_off).
CONSUMER_DOMAINS = ("switch", "input_boolean")

# Domains that can be turned off in super-saving (light, switch, input_boolean, fan).
SUPER_SAVING_TURN_OFF_DOMAINS = ("light", "switch", "input_boolean", "fan")


@dataclass
class WastingContext:
    """Budget-driven wasting session from coordinator (one update tick).

    learned_target is built greedily in config order by select_learned_consumers; the load
    manager advances turn-on attempts in that same order (see _wasting_turn_on_cursor).
    """

    consumers_ordered: list[str]
    learned_kw: dict[str, float]
    learned_target: set[str]
    discharge_headroom_kw: float
    marginal_battery_per_kw: float
    # Snapshot for projected discharge gating (unlearned turn-on path).
    # solar_production_kw is the available PV (forecast during full-battery clip).
    solar_production_kw: float = 0.0
    house_consumption_kw: float = 0.0
    battery_discharge_kw: float = 0.0
    max_battery_discharge_kw: float = 0.0
    currently_on: frozenset[str] = frozenset()
    # Effective (hysteresis-locked) total wasting budget kW, covering on and off learned
    # consumers; None = unknown (no budget gate).
    effective_budget_kw: float | None = None
    # Diagnostics: why learned consumers were left out of learned_target.
    skip_reasons: dict[str, str] = field(default_factory=dict)
    budget_limit: str = ""


# Persisted LoadManager state (HA Store payload layout version).
LOAD_MANAGER_STATE_VERSION = 1
# Battery discharge (kW) above which an on, unlearned, integration-managed consumer is
# considered battery-served when the wasting budget is ~0 (shed after min-on).
_UNLEARNED_SHED_DISCHARGE_KW = 0.1
_BUDGET_ZERO_KW = 0.05


@dataclass
class LoadManagerState:
    """Consumers turned on by this integration (LIFO for normal mode ramp-down)."""

    consumers_turned_on_by_wasting: list[str] = field(default_factory=list)


def _parse_utc(raw: Any) -> datetime | None:
    if not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class LoadManager:
    """
    - wasting: match switch states to learned_target + unlearned slots; turn-ons advance
      strictly along consumers_ordered (round-robin), not always from the head of the list.
    - normal: turn off one consumer per user delay_minutes (LIFO, integration-managed list).
    - saving: turn off all consumer switches (and optional lights when super_saving).
    discharge_over_limit: turn off one on-consumer if any; log when none to turn off.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        consumer_entity_ids: list[str],
        lights_entity_ids: list[str],
        delay_minutes: int,
        schedule_consumer_learn: Callable[[str], None] | None = None,
        *,
        integration_entry_id: str | None = None,
        state_store: Any | None = None,
    ) -> None:
        self.hass = hass
        # Optional HA Store (async_load / async_save) so the managed list survives restarts.
        self._state_store = state_store
        self._state_loaded = False
        self._last_saved_state: dict[str, Any] | None = None
        self._integration_entry_id = integration_entry_id or ""
        self.consumer_entity_ids = consumer_entity_ids or []
        self.lights_entity_ids = lights_entity_ids or []
        self.delay_minutes = delay_minutes
        self._schedule_consumer_learn = schedule_consumer_learn
        self.state = LoadManagerState()
        self._last_turn_off_time: datetime | None = None
        self._last_turn_on_time: datetime | None = None
        self._last_turn_on_delay_sec: int = CONSUMER_ACTION_DELAY_UNLEARNED_MINUTES * 60
        self._last_turn_off_delay_sec: int = CONSUMER_ACTION_DELAY_LEARNED_MINUTES * 60
        self._integration_turn_on_at_utc: dict[str, datetime] = {}
        self._integration_turn_on_eids_this_apply: list[str] = []
        # Anti-flap: after integration turn-off, block re-turn-on until this UTC time.
        self._turn_on_blocked_until_utc: dict[str, datetime] = {}
        self._last_emergency_saving_bulk_utc: datetime | None = None
        # Wasting: next consumer index to consider for turn-on (strict list order, wraps).
        self._wasting_turn_on_cursor: int = 0
        # Wasting session guard: consumers manually turned off while in wasting are
        # blocked from auto turn-on until the next wasting entry.
        self._wasting_manual_off_blocked: set[str] = set()
        # Last time a stalled turn-on cycle was logged; None → log on the next stall.
        self._last_skip_log_utc: datetime | None = None

    async def _log_action(
        self,
        level: str,
        event: str,
        summary: str,
        context: dict[str, Any] | None = None,
    ) -> None:
        if not self._integration_entry_id:
            return
        await async_log_event(
            self.hass,
            self._integration_entry_id,
            level,
            "ACTION",
            event,
            summary,
            context,
        )

    # --- Persistence (survive reload/restart so normal-mode LIFO + min-on still work) ---

    def state_snapshot(self) -> dict[str, Any]:
        """Serializable managed-consumer state."""
        return {
            "v": LOAD_MANAGER_STATE_VERSION,
            "consumers_turned_on_by_wasting": list(
                self.state.consumers_turned_on_by_wasting
            ),
            "turn_on_at_utc": {
                eid: t.isoformat() for eid, t in self._integration_turn_on_at_utc.items()
            },
            "turn_on_blocked_until_utc": {
                eid: t.isoformat() for eid, t in self._turn_on_blocked_until_utc.items()
            },
        }

    def restore_state(
        self, data: dict[str, Any] | None, valid_entity_ids: list[str] | None = None
    ) -> None:
        """Restore from a state_snapshot() dict; drops unknown / no-longer-configured IDs."""
        if not isinstance(data, dict):
            return
        valid = set(valid_entity_ids) if valid_entity_ids is not None else None

        def ok(eid: Any) -> bool:
            return isinstance(eid, str) and (valid is None or eid in valid)

        managed = data.get("consumers_turned_on_by_wasting")
        if isinstance(managed, list):
            self.state.consumers_turned_on_by_wasting = []
            for eid in managed:
                if ok(eid) and eid not in self.state.consumers_turned_on_by_wasting:
                    self.state.consumers_turned_on_by_wasting.append(eid)
        on_at = data.get("turn_on_at_utc")
        if isinstance(on_at, dict):
            self._integration_turn_on_at_utc = {}
            for eid, raw in on_at.items():
                t = _parse_utc(raw)
                if ok(eid) and t is not None:
                    self._integration_turn_on_at_utc[eid] = t
        blocked = data.get("turn_on_blocked_until_utc")
        if isinstance(blocked, dict):
            now = datetime.now(timezone.utc)
            self._turn_on_blocked_until_utc = {}
            for eid, raw in blocked.items():
                t = _parse_utc(raw)
                if ok(eid) and t is not None and t > now:
                    self._turn_on_blocked_until_utc[eid] = t

    async def async_ensure_state_loaded(self) -> None:
        """Load persisted state once (no-op without a store)."""
        if self._state_loaded:
            return
        self._state_loaded = True
        if self._state_store is None:
            return
        try:
            raw = await self._state_store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("LoadManager state load failed: %s", err)
            return
        self.restore_state(raw if isinstance(raw, dict) else None, self.consumer_entity_ids)
        self._last_saved_state = self._persistable_view()

    def _persistable_view(self) -> dict[str, Any]:
        snap = self.state_snapshot()
        # Expiring blocks alone should not force a write every tick; compare membership.
        snap["turn_on_blocked_until_utc"] = sorted(self._turn_on_blocked_until_utc)
        return snap

    async def async_persist_state_if_changed(self) -> None:
        """Save when the managed list / turn-on times / block set changed."""
        if self._state_store is None:
            return
        view = self._persistable_view()
        if view == self._last_saved_state:
            return
        try:
            await self._state_store.async_save(self.state_snapshot())
            self._last_saved_state = view
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("LoadManager state save failed: %s", err)

    def _consumer_entity_ids(self, entity_ids: list[str]) -> list[str]:
        """Return only switch/input_boolean entities (consumers we can turn on/off)."""
        return [
            eid
            for eid in entity_ids
            if eid.split(".", 1)[0] in CONSUMER_DOMAINS
        ]

    def _purge_expired_turn_on_blocks(self, now_utc: datetime) -> None:
        expired = [
            eid
            for eid, until in self._turn_on_blocked_until_utc.items()
            if until <= now_utc
        ]
        for eid in expired:
            del self._turn_on_blocked_until_utc[eid]

    def _is_under_turn_on_cooldown(self, entity_id: str, *, now_utc: datetime) -> bool:
        until = self._turn_on_blocked_until_utc.get(entity_id)
        return until is not None and until > now_utc

    def turn_on_blocked_off_ids(
        self, *, now_utc: datetime | None = None
    ) -> frozenset[str]:
        """
        Consumers blocked from turn-on that are not currently on.

        Coordinator excludes these from learned_target so they do not hold budget while
        stuck (e.g. after turn_on had no effect).
        """
        now = now_utc or datetime.now(timezone.utc)
        self._purge_expired_turn_on_blocks(now)
        out: set[str] = set()
        for eid in self._turn_on_blocked_until_utc:
            if self._is_under_turn_on_cooldown(eid, now_utc=now) and (
                self._consumer_on_or_off(eid) != "on"
            ):
                out.add(eid)
        return frozenset(out)

    def note_turn_off_cooldown(
        self, entity_id: str, *, cooldown_sec: int | None = None
    ) -> None:
        """Block re-turn-on after an integration turn-off (anti-flap)."""
        if cooldown_sec is None:
            sec = max(1, int(CONSUMER_MIN_OFF_MINUTES) * 60)
        else:
            sec = max(1, int(cooldown_sec))
        now = datetime.now(timezone.utc)
        until = now + timedelta(seconds=sec)
        prev = self._turn_on_blocked_until_utc.get(entity_id)
        if prev is None or until > prev:
            self._turn_on_blocked_until_utc[entity_id] = until

    def note_discharge_shed(self, entity_id: str) -> None:
        """Call after turning a consumer off due to discharge ceiling (coordinator / tests)."""
        self.note_turn_off_cooldown(
            entity_id, cooldown_sec=max(1, int(DISCHARGE_SHED_COOLDOWN_SEC))
        )

    def emergency_saving_bulk_due(self, interval_sec: int) -> bool:
        """While already in emergency_saving: True if a bulk turn-off pass may run again."""
        last = self._last_emergency_saving_bulk_utc
        if last is None:
            return True
        elapsed = (datetime.now(timezone.utc) - last).total_seconds()
        return elapsed >= float(interval_sec)

    def _delay_seconds_for_entity(
        self, entity_id: str, learned_kw: dict[str, float]
    ) -> int:
        if entity_id in learned_kw:
            return CONSUMER_ACTION_DELAY_LEARNED_MINUTES * 60
        return CONSUMER_ACTION_DELAY_UNLEARNED_MINUTES * 60

    def _can_turn_on_after_delay(self, entity_id: str, learned_kw: dict[str, float]) -> bool:
        need = self._delay_seconds_for_entity(entity_id, learned_kw)
        if self._last_turn_on_time is None:
            return True
        elapsed = (datetime.now(timezone.utc) - self._last_turn_on_time).total_seconds()
        return elapsed >= max(need, self._last_turn_on_delay_sec)

    def _can_turn_off_after_delay(self, entity_id: str, learned_kw: dict[str, float]) -> bool:
        need = self._delay_seconds_for_entity(entity_id, learned_kw)
        if self._last_turn_off_time is None:
            return True
        elapsed = (datetime.now(timezone.utc) - self._last_turn_off_time).total_seconds()
        return elapsed >= max(need, self._last_turn_off_delay_sec)

    def _min_on_seconds(self, entity_id: str, learned_kw: dict[str, float]) -> float:
        if entity_id in learned_kw:
            return float(CONSUMER_MIN_ON_MINUTES) * 60.0
        return float(CONSUMER_MIN_ON_UNLEARNED_MINUTES) * 60.0

    def _can_turn_off_after_min_on(
        self, entity_id: str, learned_kw: dict[str, float]
    ) -> bool:
        """Block turn-off until min-on minutes after we turned this entity on."""
        t0 = self._integration_turn_on_at_utc.get(entity_id)
        if t0 is None:
            return True
        elapsed = (datetime.now(timezone.utc) - t0).total_seconds()
        return elapsed >= self._min_on_seconds(entity_id, learned_kw)

    async def _turn_on_consumer(self, entity_id: str) -> None:
        """turn_on consumer and record UTC time when we transition off -> on."""
        if not self._domain(entity_id):
            return
        state = self.hass.states.get(entity_id)
        was_off = state is None or state.state != "on"
        invoked = await self._call_turn_on(entity_id)
        if invoked and was_off:
            self._integration_turn_on_at_utc[entity_id] = datetime.now(timezone.utc)
            self._integration_turn_on_eids_this_apply.append(entity_id)

    def drain_integration_turn_ons(self) -> list[str]:
        """Entity IDs the integration turned on (off→on) during the last apply_mode call."""
        out = list(self._integration_turn_on_eids_this_apply)
        self._integration_turn_on_eids_this_apply.clear()
        return out

    async def apply_mode(
        self,
        system_mode: str,
        super_saving: bool = False,
        *,
        apply_saving_bulk: bool = True,
        house_consumption_entity_id: str | None = None,
        wasting_context: WastingContext | None = None,
        suppress_wasting_turn_ons: bool = False,
        decision_context: DecisionContext | None = None,
        consumer_learned_kw: dict[str, float] | None = None,
        cycle_disabled: frozenset[str] | None = None,
    ) -> None:
        """
        Apply actions for the given system mode.
        wasting_context: when mode is wasting, carries greedy learned_target, discharge hints,
        and consumers_ordered; turn-ons advance in list order via an internal round-robin cursor.
        suppress_wasting_turn_ons: when True, still allow wasting turn-offs but no new turn-ons.
        apply_saving_bulk: when False, saving/emergency_saving skip consumer/super-saving bulk (coordinator).
        decision_context: per-tick snapshot from coordinator for ACTION logs (required when logging).
        cycle_disabled: entity IDs with auto control off — skip turn-ons and wasting/normal turn-offs.
        """
        self._integration_turn_on_eids_this_apply.clear()
        disabled = cycle_disabled or frozenset()
        if disabled:
            self._purge_cycle_disabled(disabled)
        if system_mode != SYSTEM_MODE_WASTING:
            self._wasting_turn_on_cursor = 0
            self._wasting_manual_off_blocked.clear()
            self._last_skip_log_utc = None
        if system_mode != SYSTEM_MODE_EMERGENCY_SAVING:
            self._last_emergency_saving_bulk_utc = None
        consumers = self._consumer_entity_ids(self.consumer_entity_ids)
        dc = decision_context
        if system_mode == SYSTEM_MODE_WASTING:
            if wasting_context is not None:
                await self._apply_wasting_budget(
                    wasting_context,
                    house_consumption_entity_id,
                    suppress_turn_ons=suppress_wasting_turn_ons,
                    decision_context=dc,
                    cycle_disabled=disabled,
                )
            else:
                # Coordinator always supplies a context in wasting mode.
                _LOGGER.debug("Wasting mode without wasting_context: no action")
        elif system_mode == SYSTEM_MODE_EMERGENCY_SAVING:
            await self._apply_saving(
                consumers,
                super_saving=True,
                decision_context=dc,
                run_bulk=apply_saving_bulk,
                record_emergency_bulk_time=True,
            )
        elif system_mode == SYSTEM_MODE_SAVING:
            await self._apply_saving(
                consumers,
                super_saving,
                decision_context=dc,
                run_bulk=apply_saving_bulk,
                record_emergency_bulk_time=False,
            )
        else:
            await self._apply_off_once(
                consumers,
                learned_kw=consumer_learned_kw or {},
                decision_context=dc,
                cycle_disabled=disabled,
            )

    def _purge_cycle_disabled(self, cycle_disabled: frozenset[str]) -> None:
        """Stop managing consumers excluded from the auto-control cycle."""
        for eid in cycle_disabled:
            self._remove_managed(eid)
            self._wasting_manual_off_blocked.discard(eid)

    def _domain(self, entity_id: str) -> str | None:
        """Return entity domain if it is a supported consumer, else None."""
        d = entity_id.split(".", 1)[0] if "." in entity_id else ""
        return d if d in CONSUMER_DOMAINS else None

    def _consumer_on_or_off(self, entity_id: str) -> str | None:
        """Return 'on', 'off', or None if missing or not a definite on/off (unavailable, unknown, …)."""
        st = self.hass.states.get(entity_id)
        if st is None:
            return None
        if st.state in ("on", "off"):
            return st.state
        return None

    def _debug_skip_consumer_not_on_off(self, entity_id: str) -> None:
        st = self.hass.states.get(entity_id)
        label = st.state if st is not None else "missing"
        _LOGGER.debug(_NON_ACTIONABLE_SKIP_LOG, entity_id, label)

    async def _call_turn_on(self, entity_id: str) -> bool:
        """Call turn_on unless already on or state is not on/off. Returns True if service was invoked."""
        domain = self._domain(entity_id)
        if not domain:
            return False
        state = self.hass.states.get(entity_id)
        if state is not None and state.state == "on":
            return False
        if state is None or state.state not in ("on", "off"):
            self._debug_skip_consumer_not_on_off(entity_id)
            return False
        await self.hass.services.async_call(
            domain, "turn_on", {"entity_id": entity_id}, blocking=True
        )
        return True

    async def _call_turn_off(self, entity_ids: list[str]) -> list[str]:
        """Call turn_off for each entity using its domain (switch or input_boolean).

        Only send a turn_off when the current state is not already 'off', to avoid
        repeatedly sending identical commands (e.g. to IR-based devices that beep on
        every command even if they stay off).

        Returns entity IDs for which a turn_off service call was issued (order follows
        entity_ids).
        """
        by_domain: dict[str, list[str]] = {}
        turned_off: list[str] = []
        for eid in entity_ids:
            domain = self._domain(eid)
            if not domain:
                continue
            state = self.hass.states.get(eid)
            if state is None or state.state != "on":
                continue
            by_domain.setdefault(domain, []).append(eid)
            turned_off.append(eid)
        for domain, eids in by_domain.items():
            await self.hass.services.async_call(
                domain, "turn_off", {"entity_id": eids}, blocking=True
            )
        return turned_off

    def _can_turn_off_another_normal(self) -> bool:
        """True if at least delay_minutes have passed since last turn_off (normal mode)."""
        if self._last_turn_off_time is None:
            return True
        elapsed = (datetime.now(timezone.utc) - self._last_turn_off_time).total_seconds()
        return elapsed >= self.delay_minutes * 60

    def _append_managed(self, entity_id: str) -> None:
        if entity_id not in self.state.consumers_turned_on_by_wasting:
            self.state.consumers_turned_on_by_wasting.append(entity_id)

    def _remove_managed(self, entity_id: str) -> None:
        self._integration_turn_on_at_utc.pop(entity_id, None)
        while entity_id in self.state.consumers_turned_on_by_wasting:
            self.state.consumers_turned_on_by_wasting.remove(entity_id)

    async def _apply_off_once(
        self,
        consumers: list[str],
        *,
        learned_kw: dict[str, float],
        decision_context: DecisionContext | None,
        cycle_disabled: frozenset[str] | None = None,
    ) -> None:
        """Turn off one integration-managed consumer (LIFO), per user delay_minutes."""
        disabled = cycle_disabled or frozenset()
        to_consider = [
            eid
            for eid in self.state.consumers_turned_on_by_wasting
            if self._domain(eid) and eid not in disabled
        ]
        if not to_consider or not self._can_turn_off_another_normal():
            return
        for entity_id in reversed(to_consider):
            if not self._can_turn_off_after_min_on(entity_id, learned_kw):
                continue
            self._remove_managed(entity_id)
            await self._call_turn_off([entity_id])
            self._last_turn_off_time = datetime.now(timezone.utc)
            self.note_turn_off_cooldown(entity_id)
            _LOGGER.debug("Turned off (normal, LIFO): %s", entity_id)
            if decision_context is not None:
                await self._log_action(
                    "INFO",
                    "consumer_turned_off",
                    _action_summary_entity_off(
                        decision_context, entity_id, "normal_lifo"
                    ),
                    decision_context.merge_action_context(
                        reason_code="normal_lifo", entity_id=entity_id
                    ),
                )
            return

    def _super_saving_entity_ids(self, entity_ids: list[str]) -> list[str]:
        """Return only entities in domains we can turn off in super-saving."""
        return [
            eid
            for eid in entity_ids
            if eid.split(".", 1)[0] in SUPER_SAVING_TURN_OFF_DOMAINS
        ]

    async def _turn_off_super_saving_entities(self, entity_ids: list[str]) -> list[str]:
        """Call turn_off for each entity by domain (light, switch, input_boolean, fan).

        Returns entity IDs for which a turn_off service call was issued (order follows
        filtered list order).
        """
        filtered = self._super_saving_entity_ids(entity_ids)
        if not filtered:
            return []
        by_domain: dict[str, list[str]] = {}
        turned_off: list[str] = []
        for eid in filtered:
            domain = eid.split(".", 1)[0]
            state = self.hass.states.get(eid)
            if state is None or state.state != "on":
                continue
            by_domain.setdefault(domain, []).append(eid)
            turned_off.append(eid)
        for domain, eids in by_domain.items():
            await self.hass.services.async_call(
                domain, "turn_off", {"entity_id": eids}, blocking=True
            )
        return turned_off

    async def _apply_saving(
        self,
        consumers: list[str],
        super_saving: bool,
        *,
        decision_context: DecisionContext | None,
        run_bulk: bool = True,
        record_emergency_bulk_time: bool = False,
    ) -> None:
        """Turn off all consumer switches/input_booleans; if super_saving, also turn off configured devices (lights, switches, etc.)."""
        if not run_bulk:
            return
        if consumers:
            turned = await self._call_turn_off(consumers)
            _LOGGER.debug("Turned off all consumers: %s", consumers)
            if decision_context is not None and turned:
                n = len(turned)
                await self._log_action(
                    "INFO",
                    "consumers_turned_off_bulk",
                    _action_summary_bulk_consumers_off(
                        decision_context, count=n, reason_code="saving"
                    ),
                    decision_context.merge_action_context(
                        reason_code="saving", count=str(n)
                    ),
                )
        if super_saving and self.lights_entity_ids:
            lights_turned = await self._turn_off_super_saving_entities(
                self.lights_entity_ids
            )
            _LOGGER.debug(
                "Turned off super-saving devices: %s", self.lights_entity_ids
            )
            if decision_context is not None and lights_turned:
                n = len(lights_turned)
                await self._log_action(
                    "INFO",
                    "super_saving_devices_off",
                    _action_summary_super_saving(
                        count=n, reason_code="super_saving"
                    ),
                    decision_context.merge_action_context(
                        reason_code="super_saving", count=str(n)
                    ),
                )
        self.state.consumers_turned_on_by_wasting.clear()
        self._integration_turn_on_at_utc.clear()
        if record_emergency_bulk_time:
            self._last_emergency_saving_bulk_utc = datetime.now(timezone.utc)

    @staticmethod
    def _remaining_budget_kw(ctx: WastingContext) -> float | None:
        """Total budget left after the learned consumers that already claim it."""
        if ctx.effective_budget_kw is None:
            return None
        return float(ctx.effective_budget_kw) - committed_learned_kw(
            ctx.consumers_ordered, ctx.learned_kw, ctx.learned_target, ctx.currently_on
        )

    def _wasting_turn_on_reason_code(
        self, entity_id: str, ctx: WastingContext, learned_kw: dict[str, float]
    ) -> str | None:
        """Return log reason for a wasting turn-on, or None if this entity must not be turned on."""
        if self._wasting_turn_on_block_reason(entity_id, ctx, learned_kw) is not None:
            return None
        return "wasting_target" if entity_id in learned_kw else "wasting_learn_path"

    def _wasting_turn_on_block_reason(
        self, entity_id: str, ctx: WastingContext, learned_kw: dict[str, float]
    ) -> str | None:
        """Why budget/discharge rules keep this entity off, or None if it may turn on."""
        if entity_id in learned_kw:
            if entity_id in ctx.learned_target:
                return None
            return ctx.skip_reasons.get(entity_id, "not_in_target")
        # Unlearned: project assumed load on top of learned targets not yet on.
        pending = sum(
            float(learned_kw[e])
            for e in ctx.learned_target
            if e not in ctx.currently_on and e in learned_kw
        )
        # Must also fit the wasting budget (not only the discharge ceiling): with budget ≈ 0
        # (e.g. negative daily margin / no surplus) never probe an unknown load.
        remaining = self._remaining_budget_kw(ctx)
        if remaining is not None and remaining + 1e-6 < CONSUMER_UNLEARNED_ASSUMED_KW:
            return "unlearned_over_budget"
        if ctx.max_battery_discharge_kw > 0:
            if not fits_discharge_ceiling_after_extra(
                solar_production_kw=ctx.solar_production_kw,
                house_consumption_kw=ctx.house_consumption_kw,
                battery_discharge_kw=ctx.battery_discharge_kw,
                max_battery_discharge_kw=ctx.max_battery_discharge_kw,
                extra_load_kw=pending + CONSUMER_UNLEARNED_ASSUMED_KW,
            ):
                return "unlearned_discharge_ceiling"
        else:
            m = max(0.0, min(1.0, ctx.marginal_battery_per_kw))
            if m >= 0.99 and ctx.discharge_headroom_kw < CONSUMER_UNLEARNED_ASSUMED_KW:
                return "unlearned_discharge_ceiling"
        return None

    @staticmethod
    def _unlearned_over_budget(ctx: WastingContext) -> bool:
        """
        True when on-and-unlearned consumers should be shed: the battery is already past the
        operational discharge ceiling, or it is discharging while the wasting budget is ~0
        (their load is in the house reading, so no extra assumed kW is added here).
        """
        if ctx.max_battery_discharge_kw > 0 and not fits_discharge_ceiling_after_extra(
            solar_production_kw=ctx.solar_production_kw,
            house_consumption_kw=ctx.house_consumption_kw,
            battery_discharge_kw=ctx.battery_discharge_kw,
            max_battery_discharge_kw=ctx.max_battery_discharge_kw,
            extra_load_kw=0.0,
            safety_kw=0.0,
        ):
            return True
        if ctx.effective_budget_kw is None:
            return False
        spare = float(ctx.effective_budget_kw) - learned_on_load_kw(
            ctx.consumers_ordered, ctx.learned_kw, ctx.currently_on
        )
        return (
            spare <= _BUDGET_ZERO_KW
            and float(ctx.battery_discharge_kw) > _UNLEARNED_SHED_DISCHARGE_KW
        )

    async def _log_turn_on_stall(
        self,
        ctx: WastingContext,
        skipped: list[tuple[str, str]],
        decision_context: DecisionContext | None,
    ) -> None:
        """Write why the turn-on cycle stopped to the ops log (throttled, file only)."""
        if not skipped or decision_context is None or not self._integration_entry_id:
            return
        now = datetime.now(timezone.utc)
        last = self._last_skip_log_utc
        if last is not None and (now - last).total_seconds() < CONSUMER_SKIP_LOG_INTERVAL_SEC:
            return
        self._last_skip_log_utc = now
        eid, reason = skipped[0]
        need = float(ctx.learned_kw.get(eid, CONSUMER_UNLEARNED_ASSUMED_KW))
        remaining = self._remaining_budget_kw(ctx)
        left = "n/a" if remaining is None else f"{round(remaining, 2):g}"
        more = f" (+{len(skipped) - 1} more)" if len(skipped) > 1 else ""
        context = decision_context.merge_action_context(reason_code=reason, entity_id=eid)
        context.update(
            {
                "consumer_kw": f"{round(need, 2):g}",
                "remaining_budget_kw": left,
                "budget_limit": ctx.budget_limit or "n/a",
                "available_solar_kw": f"{round(ctx.solar_production_kw, 2):g}",
            }
        )
        # Keep the diagnostic fields ahead of the long decision reasons so they survive
        # the context length limit.
        for key in ("mode_reason", "strategy_reason", "evening_margin_kwh"):
            context.pop(key, None)
        await async_log_event(
            self.hass,
            self._integration_entry_id,
            "INFO",
            "ACTION",
            "consumer_turn_on_skipped",
            f"Skip {eid} | {reason} | need={round(need, 2):g}kW left={left}kW"
            f" limit={ctx.budget_limit or 'n/a'}{more}",
            context,
            integration_alerts=False,
        )

    async def _apply_wasting_budget(
        self,
        ctx: WastingContext,
        house_consumption_entity_id: str | None,
        *,
        suppress_turn_ons: bool = False,
        decision_context: DecisionContext | None = None,
        cycle_disabled: frozenset[str] | None = None,
    ) -> None:
        """One turn-on or turn-off per eligible tick, prioritizing turn-off for safety.

        cycle_disabled blocks both turn-ons and turn-offs for those consumers.
        Coordinator should already omit them from consumers_ordered / learned_target.
        """
        now_utc = datetime.now(timezone.utc)
        self._purge_expired_turn_on_blocks(now_utc)
        learned_kw = ctx.learned_kw
        ordered = ctx.consumers_ordered
        target = ctx.learned_target
        disabled = cycle_disabled or frozenset()
        self._remember_manual_offs_in_wasting_session()

        def is_on(eid: str) -> bool:
            """True only for a definite HA on state; unavailable/unknown are not 'on'."""
            return self._consumer_on_or_off(eid) == "on"

        unlearned_over_budget = self._unlearned_over_budget(ctx)
        managed = set(self.state.consumers_turned_on_by_wasting)
        rev = list(reversed(ordered))
        for eid in rev:
            if eid in disabled:
                continue
            if eid in learned_kw:
                if eid in target:
                    continue
                # Only shed integration-started loads that fell out of target. A user
                # manual turn-on is left alone (same policy as unlearned user loads);
                # discharge_over_limit / saving still protect the battery.
                if eid not in managed:
                    continue
                reason = "wasting_not_in_target"
            else:
                # Unlearned: only shed loads this integration started, and only when the
                # battery is serving them with no budget left (or over the ceiling).
                if not unlearned_over_budget:
                    continue
                if eid not in managed:
                    continue
                reason = "wasting_unlearned_over_budget"
            if not is_on(eid):
                continue
            if not self._can_turn_off_after_delay(eid, learned_kw):
                continue
            if not self._can_turn_off_after_min_on(eid, learned_kw):
                continue
            await self._call_turn_off([eid])
            self._remove_managed(eid)
            self._last_turn_off_time = datetime.now(timezone.utc)
            self._last_turn_off_delay_sec = self._delay_seconds_for_entity(eid, learned_kw)
            self.note_turn_off_cooldown(eid)
            _LOGGER.debug("Wasting budget: turned off %s (%s)", eid, reason)
            if decision_context is not None:
                await self._log_action(
                    "INFO",
                    "consumer_turned_off",
                    _action_summary_entity_off(decision_context, eid, reason),
                    decision_context.merge_action_context(
                        reason_code=reason, entity_id=eid
                    ),
                )
            return

        n = len(ordered)
        if suppress_turn_ons:
            waiting = [
                (eid, "discharge_max")
                for eid in ordered
                if eid not in disabled and not is_on(eid)
            ]
            await self._log_turn_on_stall(ctx, waiting, decision_context)
            return

        if n == 0:
            return
        start = self._wasting_turn_on_cursor % n
        acted = False
        delay_blocked = False
        skipped: list[tuple[str, str]] = []
        for k in range(n):
            idx = (start + k) % n
            eid = ordered[idx]
            if eid in disabled:
                continue
            on_off = self._consumer_on_or_off(eid)
            if on_off == "on":
                continue
            if eid in self._wasting_manual_off_blocked:
                skipped.append((eid, "manual_off"))
                continue
            if self._is_under_turn_on_cooldown(eid, now_utc=now_utc):
                skipped.append((eid, "cooldown"))
                continue
            reason_code = self._wasting_turn_on_reason_code(eid, ctx, learned_kw)
            if reason_code is None:
                block = self._wasting_turn_on_block_reason(eid, ctx, learned_kw)
                if on_off != "off":
                    block = "unavailable"
                skipped.append((eid, block or "not_in_target"))
                continue
            if on_off != "off":
                self._debug_skip_consumer_not_on_off(eid)
                self._wasting_turn_on_cursor = (idx + 1) % n
                skipped.append((eid, "unavailable"))
                continue
            if not self._can_turn_on_after_delay(eid, learned_kw):
                delay_blocked = True
                continue
            try:
                await self._turn_on_consumer(eid)
            except (HomeAssistantError, OSError, TimeoutError) as err:
                _LOGGER.warning("Wasting: turn_on failed for %s: %s", eid, err)
                # Free budget for other consumers while this one is stuck.
                self.note_turn_off_cooldown(eid)
                self._wasting_turn_on_cursor = (idx + 1) % n
                if decision_context is not None:
                    await self._log_action(
                        "WARN",
                        "consumer_turn_on_failed",
                        f"Turn on {eid} failed | wasting_order | {err}"[:200],
                        decision_context.merge_action_context(
                            reason_code="wasting_turn_on_failed", entity_id=eid
                        ),
                    )
                continue
            if not is_on(eid):
                _LOGGER.warning(
                    "Wasting: turn_on did not result in on state for %s", eid
                )
                # Do not keep reserving learned_target budget for a dead switch.
                self.note_turn_off_cooldown(eid)
                self._wasting_turn_on_cursor = (idx + 1) % n
                if decision_context is not None:
                    await self._log_action(
                        "WARN",
                        "consumer_turn_on_no_effect",
                        f"Turn on {eid} had no effect | wasting_order | mode=wasting"[:200],
                        decision_context.merge_action_context(
                            reason_code="wasting_turn_on_no_effect", entity_id=eid
                        ),
                    )
                continue
            self._append_managed(eid)
            self._last_turn_on_time = datetime.now(timezone.utc)
            self._last_turn_on_delay_sec = self._delay_seconds_for_entity(eid, learned_kw)
            self._wasting_turn_on_cursor = (idx + 1) % n
            self._last_skip_log_utc = None
            acted = True
            _LOGGER.debug("Wasting budget: turned on %s (%s)", eid, reason_code)
            if decision_context is not None:
                await self._log_action(
                    "INFO",
                    "consumer_turned_on",
                    _action_summary_entity_on(
                        decision_context, eid, reason_code
                    ),
                    decision_context.merge_action_context(
                        reason_code=reason_code, entity_id=eid
                    ),
                )
            if self._schedule_consumer_learn:
                self._schedule_consumer_learn(eid)
            return
        # Do not rotate while the global turn-on delay is the only blocker: otherwise the
        # cursor drifts every tick during the delay window and skips eligible consumers.
        if not acted and not delay_blocked:
            self._wasting_turn_on_cursor = (start + 1) % n
            order_i = {e: i for i, e in enumerate(ordered)}
            skipped.sort(key=lambda item: order_i.get(item[0], n))
            await self._log_turn_on_stall(ctx, skipped, decision_context)

    def _remember_manual_offs_in_wasting_session(self) -> None:
        """
        Track consumers that were integration-managed in wasting and are now off.
        This is treated as a manual off intent; keep them blocked until wasting exits.
        """
        for eid in self.state.consumers_turned_on_by_wasting:
            if self._consumer_on_or_off(eid) == "off":
                self._wasting_manual_off_blocked.add(eid)

    async def discharge_over_limit_turn_off_one(
        self,
        consumer_entity_ids: list[str],
        *,
        decision_context: DecisionContext | None = None,
    ) -> None:
        """Turn off one on-consumer: lowest config priority first (inverse of turn-on order)."""
        consumers = self._consumer_entity_ids(consumer_entity_ids or [])
        on_list = [
            eid
            for eid in consumers
            if (st := self.hass.states.get(eid)) and st.state == "on"
        ]
        if not on_list:
            if decision_context is not None:
                await self._log_action(
                    "INFO",
                    "discharge_over_limit_no_action",
                    _action_summary_discharge_noop(decision_context),
                    decision_context.merge_action_context(
                        reason_code="discharge_over_limit_no_targets"
                    ),
                )
            return
        order_i = {e: i for i, e in enumerate(consumers)}
        on_list.sort(key=lambda e: order_i.get(e, 999), reverse=True)
        entity_id = on_list[0]
        domain = self._domain(entity_id)
        if domain:
            await self.hass.services.async_call(
                domain,
                "turn_off",
                {"entity_id": entity_id},
                blocking=True,
            )
            self._remove_managed(entity_id)
            self.note_discharge_shed(entity_id)
            _LOGGER.debug(
                "Discharge over limit: turned off one consumer %s",
                entity_id,
            )
            if decision_context is not None:
                d = decision_context.to_flat_log_dict()
                summary = (
                    f"Turn off {entity_id} | discharge_over_limit | "
                    f"dis={d['battery_discharge_kw']} ceiling={d['discharge_ceiling_kw']}"
                )[:200]
                await self._log_action(
                    "WARN",
                    "consumer_turned_off",
                    summary,
                    decision_context.merge_action_context(
                        reason_code="discharge_over_limit", entity_id=entity_id
                    ),
                )
