"""
Pure forecast-series helpers (no Home Assistant / pvlib imports, unit-testable).

The coordinator keeps the last good hourly PV series (times + kW after PR) and rebuilds a
``SolarForecast`` from it on every tick with the current ``now`` — a SolarForecast object is
a snapshot tied to the ``now`` it was built with and must not be reused across ticks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

from ..const import NIGHT_BRIDGE_FORECAST_PV_THRESHOLD_KW

_SLOT = timedelta(hours=1)


@dataclass
class SolarForecast:
    """Forecast result: next hour, today remaining, tomorrow, current power."""

    forecast_next_hour_kwh: float = 0.0
    forecast_today_remaining_kwh: float = 0.0
    forecast_tomorrow_kwh: float = 0.0
    forecast_current_power_kw: float = 0.0
    forecast_today_remaining_hourly_kw: list[float] = field(default_factory=list)
    # Slots on the local calendar date of "now": kW and ISO time per slot (for charts)
    forecast_today_full_hourly_kw: list[float] = field(default_factory=list)
    forecast_today_hourly_times_iso: list[str] = field(default_factory=list)
    forecast_today_remaining_hourly_times_iso: list[str] = field(default_factory=list)
    # Index into forecast_today_full_hourly_kw where "now" falls; -1 if not in today's slots
    forecast_current_hour_index: int = -1
    forecast_tomorrow_hourly_kw: list[float] = field(default_factory=list)
    forecast_tomorrow_hourly_times_iso: list[str] = field(default_factory=list)
    hourly_poa_per_string: list[list[float]] = field(default_factory=list)
    hourly_power_per_string: list[list[float]] = field(default_factory=list)
    available: bool = True  # False when fetch failed or data empty
    # Whole hours from current slot until first hour with PV above threshold (0 = this hour)
    hours_until_first_pv: float = 0.0
    # True when built from persisted hourly cache (Open-Meteo unreachable)
    from_cache: bool = False


def parse_series_times(times_iso: list[str], local_zone: tzinfo | str | None) -> list[datetime]:
    """Parse ISO timestamps; naive values are interpreted in ``local_zone``."""
    if isinstance(local_zone, str) or local_zone is None:
        try:
            zone: tzinfo = ZoneInfo(local_zone) if local_zone else timezone.utc
        except Exception:  # noqa: BLE001
            zone = timezone.utc
    else:
        zone = local_zone
    out: list[datetime] = []
    for ts in times_iso:
        s = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=zone)
        out.append(dt)
    return out


def series_covers_now(times: list[datetime], now: datetime) -> bool:
    """True if ``now`` falls inside the hourly series (1 h slack before, 2 h after)."""
    if not times:
        return False
    now_ts = now.timestamp()
    return times[0].timestamp() - 3600 <= now_ts <= times[-1].timestamp() + 7200


def build_forecast_from_power_series(
    now: datetime,
    times: list[datetime],
    total_kw_after_pr: list[float],
    inverter_size_kw: float = 0.0,
    local_zone: tzinfo | None = None,
) -> SolarForecast | None:
    """
    Build SolarForecast from per-string-aggregated kW after PR (before inverter cap).

    Applies inverter cap here so cached values stay valid if inverter limit changes.
    "Today" / "tomorrow" are sliced by the local calendar date of each slot vs ``now``
    (not by fixed indices from the start of the series), so a series fetched yesterday
    still yields correct today/tomorrow values after midnight.
    """
    if not times or not total_kw_after_pr or len(times) != len(total_kw_after_pr):
        return None
    if inverter_size_kw > 0:
        power = [min(float(p), inverter_size_kw) for p in total_kw_after_pr]
    else:
        power = [float(p) for p in total_kw_after_pr]
    n = len(times)
    zone = local_zone or times[0].tzinfo or now.tzinfo
    now_local = now.astimezone(zone) if zone is not None else now
    today = now_local.date()
    tomorrow = today + timedelta(days=1)

    def _local_date(t: datetime):
        return (t.astimezone(zone) if zone is not None else t).date()

    # Open-Meteo hourly radiation is the mean over the hour ENDING at the label.
    # Slot i therefore covers [times[i] - 1h, times[i]). Treating the label as the
    # start of the slot shows each hour one hour late on the history graph.
    now_ts = now.timestamp()
    slot_s = _SLOT.total_seconds()
    hour_index = 0
    for i in range(n):
        if times[i].timestamp() - slot_s <= now_ts:
            hour_index = i
        else:
            break
    in_series = times[0].timestamp() - slot_s <= now_ts < times[-1].timestamp()

    th_pv = NIGHT_BRIDGE_FORECAST_PV_THRESHOLD_KW
    first_pv_idx: int | None = None
    for i in range(hour_index, n):
        if power[i] > th_pv:
            first_pv_idx = i
            break
    if first_pv_idx is None:
        hours_until_first_pv = float(max(0, n - hour_index))
    else:
        hours_until_first_pv = float(first_pv_idx - hour_index)

    current_power_kw = power[hour_index] if in_series else 0.0
    next_hour_kwh = power[hour_index + 1] if hour_index + 1 < n else 0.0

    today_idx = [i for i in range(n) if _local_date(times[i]) == today]
    tomorrow_idx = [i for i in range(n) if _local_date(times[i]) == tomorrow]
    remaining_idx = [i for i in today_idx if i >= hour_index]

    current_in_today = (
        today_idx.index(hour_index) if in_series and hour_index in today_idx else -1
    )

    return SolarForecast(
        forecast_next_hour_kwh=round(next_hour_kwh, 2),
        forecast_today_remaining_kwh=round(sum(power[i] for i in remaining_idx), 2),
        forecast_tomorrow_kwh=round(sum(power[i] for i in tomorrow_idx), 2),
        forecast_current_power_kw=round(current_power_kw, 2),
        forecast_today_remaining_hourly_kw=[round(power[i], 2) for i in remaining_idx],
        forecast_today_full_hourly_kw=[round(power[i], 2) for i in today_idx],
        forecast_today_hourly_times_iso=[times[i].isoformat() for i in today_idx],
        forecast_today_remaining_hourly_times_iso=[
            times[i].isoformat() for i in remaining_idx
        ],
        forecast_current_hour_index=current_in_today,
        forecast_tomorrow_hourly_kw=[round(power[i], 2) for i in tomorrow_idx],
        forecast_tomorrow_hourly_times_iso=[times[i].isoformat() for i in tomorrow_idx],
        hourly_poa_per_string=[],
        hourly_power_per_string=[],
        available=True,
        hours_until_first_pv=round(hours_until_first_pv, 2),
        from_cache=True,
    )
