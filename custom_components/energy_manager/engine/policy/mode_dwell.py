"""Mode dwell (anti-flap) rules — pure, used by the coordinator."""

from __future__ import annotations

from ...const import (
    SYSTEM_MODE_EMERGENCY_SAVING,
    SYSTEM_MODE_NORMAL,
    SYSTEM_MODE_SAVING,
    SYSTEM_MODE_WASTING,
)


def dwell_applies(committed: str | None, want: str) -> bool:
    """
    True when a switch committed → want must wait for the dwell timer.

    Any transition into or out of WASTING from/to NORMAL or SAVING is held. SAVING is
    included because max-charge wasting (emergency advisor) has no exit hysteresis: the
    consumers it turns on drop charge below max, the override disappears and the mode would
    fall straight back to saving (bulk off) → max charge again → flap.
    emergency_saving is never delayed; saving↔normal is not delayed.
    """
    if committed is None or want == committed:
        return False
    if SYSTEM_MODE_EMERGENCY_SAVING in (want, committed):
        return False
    if SYSTEM_MODE_WASTING not in (want, committed):
        return False
    return {want, committed} <= {
        SYSTEM_MODE_NORMAL,
        SYSTEM_MODE_SAVING,
        SYSTEM_MODE_WASTING,
    }
