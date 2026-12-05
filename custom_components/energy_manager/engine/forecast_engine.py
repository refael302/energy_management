"""
Solar forecast engine using Open-Meteo (GHI, DNI, DHI) and pvlib for POA and power.
Supports multiple panel strings (tilt, azimuth, system_size_kw).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

import aiohttp
from pvlib import irradiance, solarposition
import pandas as pd

from ..const import (
    DEFAULT_AZIMUTH,
    DEFAULT_SYSTEM_SIZE_KW,
    DEFAULT_TILT,
    NIGHT_BRIDGE_FORECAST_PV_THRESHOLD_KW,
    OPEN_METEO_BASE_URL,
    OPEN_METEO_FORECAST_DAYS,
    OPEN_METEO_HOURLY,
)
from ..integration_log import async_log_event
from .pv_azimuth import ui_azimuth_to_pvlib

_LOGGER = logging.getLogger(__name__)

# Re-export for callers/tests that historically imported from this module.
__all__ = ["ForecastEngine", "SolarForecast", "StringConfig", "ui_azimuth_to_pvlib"]


@dataclass
class StringConfig:
    """One PV string: size (kW), tilt (°), azimuth in pvlib degrees (0=North)."""

    system_size_kw: float
    tilt: float
    azimuth: float


@dataclass
class SolarForecast:
    """Forecast result: next hour, today remaining, tomorrow, current power."""

    forecast_next_hour_kwh: float = 0.0
    forecast_today_remaining_kwh: float = 0.0
    forecast_tomorrow_kwh: float = 0.0
    forecast_current_power_kw: float = 0.0
    forecast_today_remaining_hourly_kw: list[float] = field(default_factory=list)
    # First 24 API hours (today block): kW and ISO time per slot (for charts)
    forecast_today_full_hourly_kw: list[float] = field(default_factory=list)
    forecast_today_hourly_times_iso: list[str] = field(default_factory=list)
    forecast_today_remaining_hourly_times_iso: list[str] = field(default_factory=list)
    # Index 0..23 in first-day block where "now" falls; -1 if "now" is outside that block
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


def build_forecast_from_power_series(
    now: datetime,
    times: list[datetime],
    total_kw_after_pr: list[float],
    inverter_size_kw: float = 0.0,
) -> SolarForecast | None:
    """
    Build SolarForecast from per-string-aggregated kW after PR (before inverter cap).
    Applies inverter cap here so cached values stay valid if inverter limit changes.
    """
    if not times or not total_kw_after_pr or len(times) != len(total_kw_after_pr):
        return None
    if inverter_size_kw > 0:
        total_power_per_hour = [
            min(p, inverter_size_kw) for p in total_kw_after_pr
        ]
    else:
        total_power_per_hour = list(total_kw_after_pr)
    n = len(times)
    now_ts = now.timestamp()
    t0_ts = times[0].timestamp()
    hour_index = int((now_ts - t0_ts) / 3600)
    hour_index = max(0, min(hour_index, n - 1))

    th_pv = NIGHT_BRIDGE_FORECAST_PV_THRESHOLD_KW
    first_pv_idx: int | None = None
    for i in range(hour_index, n):
        if total_power_per_hour[i] > th_pv:
            first_pv_idx = i
            break
    if first_pv_idx is None:
        hours_until_first_pv = float(max(0, n - hour_index))
    else:
        hours_until_first_pv = float(first_pv_idx - hour_index)

    current_power_kw = total_power_per_hour[hour_index]
    next_hour_kwh = (
        total_power_per_hour[hour_index + 1]
        if hour_index + 1 < n
        else 0.0
    )
    today_end_idx = min(24, n)
    today_remaining_kwh = sum(
        total_power_per_hour[i] for i in range(hour_index, today_end_idx)
    )
    tomorrow_end = min(48, n)
    tomorrow_hourly_kw = [
        round(total_power_per_hour[i], 2)
        for i in range(24, tomorrow_end)
    ]
    tomorrow_kwh = sum(total_power_per_hour[i] for i in range(24, tomorrow_end))
    today_remaining_hourly_kw = [
        round(total_power_per_hour[i], 2)
        for i in range(hour_index, min(24, n))
    ]
    today_full_kw = [
        round(total_power_per_hour[i], 2) for i in range(today_end_idx)
    ]
    today_times_iso = [times[i].isoformat() for i in range(today_end_idx)]
    remaining_times_iso = [
        times[i].isoformat() for i in range(hour_index, today_end_idx)
    ]
    current_in_first_day = hour_index if hour_index < 24 else -1
    tomorrow_times_iso = [
        times[i].isoformat() for i in range(24, tomorrow_end)
    ]

    return SolarForecast(
        forecast_next_hour_kwh=round(next_hour_kwh, 2),
        forecast_today_remaining_kwh=round(today_remaining_kwh, 2),
        forecast_tomorrow_kwh=round(tomorrow_kwh, 2),
        forecast_current_power_kw=round(current_power_kw, 2),
        forecast_today_remaining_hourly_kw=today_remaining_hourly_kw,
        forecast_today_full_hourly_kw=today_full_kw,
        forecast_today_hourly_times_iso=today_times_iso,
        forecast_today_remaining_hourly_times_iso=remaining_times_iso,
        forecast_current_hour_index=current_in_first_day,
        forecast_tomorrow_hourly_kw=tomorrow_hourly_kw,
        forecast_tomorrow_hourly_times_iso=tomorrow_times_iso,
        hourly_poa_per_string=[],
        hourly_power_per_string=[],
        available=True,
        hours_until_first_pv=round(hours_until_first_pv, 2),
        from_cache=True,
    )


def _compute_poa_and_power_sync(
    lat: float,
    lon: float,
    times: list[datetime],
    ghi: list[float],
    dni: list[float],
    dhi: list[float],
    strings: list[StringConfig],
) -> tuple[list[list[float]], list[list[float]]]:
    """
    Synchronous computation: for each time step, sun position -> POA per string -> power.
    Returns (hourly_poa_per_string, hourly_power_per_string) where each is [string_idx][hour_idx].
    """
    poa_per_string: list[list[float]] = [[] for _ in strings]
    power_per_string: list[list[float]] = [[] for _ in strings]
    _logged_solpos_fail = False
    _logged_poa_fail = False
    for t, g, n, d in zip(times, ghi, dni, dhi):
        if g is None or n is None or d is None:
            g, n, d = 0.0, 0.0, 0.0
        try:
            solpos = solarposition.get_solarposition(
                pd.Timestamp(t), lat, lon
            )
            solar_zenith = float(solpos["zenith"].iloc[0])
            solar_azimuth = float(solpos["azimuth"].iloc[0])
            dni_extra = float(irradiance.get_extra_radiation(pd.Timestamp(t)))
        except Exception as e:
            if not _logged_solpos_fail:
                _LOGGER.warning(
                    "pvlib solar position failed for hour %s: %s",
                    t,
                    e,
                )
                _logged_solpos_fail = True
            for s in range(len(strings)):
                poa_per_string[s].append(0.0)
                power_per_string[s].append(0.0)
            continue
        if solar_zenith > 90:
            for s in range(len(strings)):
                poa_per_string[s].append(0.0)
                power_per_string[s].append(0.0)
            continue
        for s, cfg in enumerate(strings):
            try:
                poa = irradiance.get_total_irradiance(
                    cfg.tilt,
                    cfg.azimuth,
                    solar_zenith,
                    solar_azimuth,
                    g,
                    n,
                    d,
                    dni_extra=dni_extra,
                    model="haydavies",
                )
                val = poa["poa_global"]
                poa_global = float(val.iloc[0]) if hasattr(val, "iloc") else float(val)
                if poa_global < 0:
                    poa_global = 0.0
            except Exception as e:
                if not _logged_poa_fail:
                    _LOGGER.warning(
                        "pvlib get_total_irradiance failed (hour %s, string %s): %s",
                        t,
                        s,
                        e,
                    )
                    _logged_poa_fail = True
                poa_global = 0.0
            poa_per_string[s].append(poa_global)
            power_per_string[s].append(
                round(cfg.system_size_kw * (poa_global / 1000.0), 4)
            )
    return poa_per_string, power_per_string


class ForecastEngine:
    """Fetches irradiance from Open-Meteo and computes POA + expected power per string."""

    def __init__(
        self,
        latitude: float,
        longitude: float,
        strings: list[dict[str, Any]],
        pr_factor: float = 1.0,
    ) -> None:
        self.latitude = latitude
        self.longitude = longitude
        self.pr_factor = pr_factor
        self.strings = [
            StringConfig(
                system_size_kw=float(s.get("system_size_kw", DEFAULT_SYSTEM_SIZE_KW)),
                tilt=float(s.get("tilt", DEFAULT_TILT)),
                # Config/UI store 0=South; pvlib needs 0=North.
                azimuth=ui_azimuth_to_pvlib(float(s.get("azimuth", DEFAULT_AZIMUTH))),
            )
            for s in (strings or [])
        ]
        if not self.strings:
            self.strings = [
                StringConfig(
                    DEFAULT_SYSTEM_SIZE_KW,
                    DEFAULT_TILT,
                    ui_azimuth_to_pvlib(DEFAULT_AZIMUTH),
                )
            ]
        self._last: SolarForecast | None = None
        # Last successful hourly series (after PR, before inverter) for disk cache
        self._last_cache_payload: dict[str, Any] | None = None

    def get_cache_payload(self) -> dict[str, Any] | None:
        """Serializable hourly forecast for Store; None if no successful fetch yet."""
        return self._last_cache_payload

    def build_from_stored(
        self,
        hass: Any,
        now: datetime,
        times_iso: list[str],
        total_kw_after_pr: list[float],
        inverter_size_kw: float = 0.0,
    ) -> SolarForecast | None:
        """Rebuild SolarForecast from persisted hourly kW (after PR)."""
        if not times_iso or len(times_iso) != len(total_kw_after_pr):
            return None
        tz_name = getattr(hass.config, "time_zone", None) or "UTC"
        try:
            local_zone = ZoneInfo(tz_name)
        except Exception:
            local_zone = ZoneInfo("UTC")

        def _parse_iso(ts: str) -> datetime:
            s = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=local_zone)
            return dt

        times = [_parse_iso(t) for t in times_iso]
        return build_forecast_from_power_series(
            now, times, total_kw_after_pr, inverter_size_kw
        )

    async def fetch_and_compute(
        self,
        hass: Any,
        now: datetime | None = None,
        inverter_size_kw: float = 0.0,
        *,
        integration_entry_id: str | None = None,
    ) -> SolarForecast:
        """
        Fetch hourly GHI, DNI, DHI from Open-Meteo; compute POA and power in executor.
        When inverter_size_kw > 0, cap each hour's power so daily totals reflect real output.

        ``now`` should be timezone-aware, typically ``homeassistant.util.dt.now()`` so
        hour_index aligns with Open-Meteo hourly times in hass.config.time_zone.
        """
        if now is None:
            now = datetime.now(timezone.utc)
        # Align hourly slots with Home Assistant wall clock (not UTC-only API).
        tz_name = getattr(hass.config, "time_zone", None) or "UTC"
        try:
            local_zone = ZoneInfo(tz_name)
        except Exception:
            _LOGGER.warning(
                "Invalid Home Assistant time_zone %r; using UTC for Open-Meteo",
                tz_name,
            )
            if integration_entry_id:
                await async_log_event(
                    hass,
                    integration_entry_id,
                    "WARN",
                    "FORECAST",
                    "forecast_invalid_timezone",
                    "Invalid HA time_zone; using UTC for Open-Meteo",
                    {"reason_code": "invalid_timezone", "time_zone": str(tz_name)},
                )
            tz_name = "UTC"
            local_zone = ZoneInfo("UTC")
        tz_param = quote(tz_name, safe="")
        url = (
            f"{OPEN_METEO_BASE_URL}?"
            f"latitude={self.latitude}&longitude={self.longitude}"
            f"&hourly={OPEN_METEO_HOURLY}&forecast_days={OPEN_METEO_FORECAST_DAYS}"
            f"&timezone={tz_param}"
        )
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status != 200:
                        _LOGGER.warning(
                            "Open-Meteo returned %s for %s", resp.status, url
                        )
                        if integration_entry_id:
                            await async_log_event(
                                hass,
                                integration_entry_id,
                                "WARN",
                                "FORECAST",
                                "open_meteo_http_error",
                                f"Open-Meteo HTTP {resp.status}",
                                {
                                    "reason_code": "http_error",
                                    "http_status": str(resp.status),
                                },
                            )
                        return SolarForecast(available=False)
                    data = await resp.json()
        except asyncio.TimeoutError:
            _LOGGER.warning("Open-Meteo request timeout")
            if integration_entry_id:
                await async_log_event(
                    hass,
                    integration_entry_id,
                    "WARN",
                    "FORECAST",
                    "open_meteo_timeout",
                    "Open-Meteo request timeout",
                    {"reason_code": "timeout"},
                )
            return SolarForecast(available=False)
        except Exception as e:
            _LOGGER.warning("Open-Meteo request failed: %s", e)
            if integration_entry_id:
                await async_log_event(
                    hass,
                    integration_entry_id,
                    "WARN",
                    "FORECAST",
                    "open_meteo_request_failed",
                    "Open-Meteo request failed",
                    {"reason_code": "request_failed", "error": str(e)},
                )
            return SolarForecast(available=False)

        hourly = data.get("hourly", {})
        times_str = hourly.get("time", [])
        ghi = hourly.get("shortwave_radiation", [])
        dni = hourly.get("direct_normal_irradiance", [])
        dhi = hourly.get("diffuse_radiation", [])

        _LOGGER.debug(
            "Open-Meteo: %d hours, first=%s last=%s, GHI sample=%s",
            len(times_str),
            times_str[0] if times_str else None,
            times_str[-1] if times_str else None,
            ghi[:5] if len(ghi) >= 5 else ghi,
        )

        if not times_str or not ghi:
            if integration_entry_id:
                await async_log_event(
                    hass,
                    integration_entry_id,
                    "WARN",
                    "FORECAST",
                    "open_meteo_empty_response",
                    "Open-Meteo returned empty hourly data",
                    {"reason_code": "empty_hourly"},
                )
            return SolarForecast(available=False)

        def _parse_time(ts: str) -> datetime:
            if ts.endswith("Z"):
                ts = ts[:-1] + "+00:00"
            dt = datetime.fromisoformat(ts)
            if dt.tzinfo is None:
                # Open-Meteo returns local wall time without offset when timezone= is set
                dt = dt.replace(tzinfo=local_zone)
            return dt

        times = [_parse_time(ts) for ts in times_str]
        _LOGGER.debug(
            "Forecast now=%s, times range %s .. %s",
            now.isoformat(),
            times[0].isoformat() if times else None,
            times[-1].isoformat() if times else None,
        )

        # Ensure same length
        n = len(times)
        ghi = (ghi + [None] * n)[:n]
        dni = (dni + [None] * n)[:n] if dni else [None] * n
        dhi = (dhi + [None] * n)[:n] if dhi else [None] * n

        poa_per_string, power_per_string = await hass.async_add_executor_job(
            _compute_poa_and_power_sync,
            self.latitude,
            self.longitude,
            times,
            ghi,
            dni,
            dhi,
            self.strings,
        )

        # Aggregate total power per hour (sum over strings), after PR; inverter cap in builder
        total_kw_after_pr = [
            sum(p[hour_idx] for p in power_per_string) * self.pr_factor
            for hour_idx in range(len(times))
        ]

        # Index-based: which hour slot does "now" fall into (robust to timezone/year)
        now_ts = now.timestamp()
        t0_ts = times[0].timestamp()
        hour_index = int((now_ts - t0_ts) / 3600)
        hour_index = max(0, min(hour_index, len(times) - 1))

        result = build_forecast_from_power_series(
            now, times, total_kw_after_pr, inverter_size_kw
        )
        if result is None:
            return SolarForecast(available=False)
        result.hourly_poa_per_string = poa_per_string
        result.hourly_power_per_string = power_per_string
        result.from_cache = False

        capped = [
            min(p, inverter_size_kw) if inverter_size_kw > 0 else p
            for p in total_kw_after_pr
        ]
        if sum(capped) == 0:
            _LOGGER.warning(
                "Forecast computed all zeros (hour_index=%s, now=%s)",
                hour_index,
                now.isoformat(),
            )
            if integration_entry_id:
                await async_log_event(
                    hass,
                    integration_entry_id,
                    "WARN",
                    "FORECAST",
                    "forecast_all_zeros",
                    "Forecast hourly power sums to zero",
                    {
                        "reason_code": "all_zeros",
                        "hour_index": str(hour_index),
                    },
                )
        _LOGGER.debug(
            "Forecast next_hour_kwh=%s, today_remaining=%s, tomorrow=%s",
            result.forecast_next_hour_kwh,
            result.forecast_today_remaining_kwh,
            result.forecast_tomorrow_kwh,
        )

        self._last_cache_payload = {
            "times_iso": [t.isoformat() for t in times],
            "total_kw_after_pr": list(total_kw_after_pr),
        }
        self._last = result
        return result
