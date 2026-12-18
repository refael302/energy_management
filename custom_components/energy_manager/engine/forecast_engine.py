"""
Solar forecast engine using Open-Meteo (GHI, DNI, DHI) and pvlib for POA and power.
Supports multiple panel strings (tilt, azimuth, system_size_kw).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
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
    OPEN_METEO_BASE_URL,
    OPEN_METEO_FORECAST_DAYS,
    OPEN_METEO_HOURLY,
)
from ..integration_log import async_log_event
from .forecast_series import (
    SolarForecast,
    build_forecast_from_power_series,
    parse_series_times,
)
from .pv_azimuth import ui_azimuth_to_pvlib

_LOGGER = logging.getLogger(__name__)

# Re-export for callers/tests that historically imported from this module.
__all__ = [
    "ForecastEngine",
    "SolarForecast",
    "StringConfig",
    "build_forecast_from_power_series",
    "ui_azimuth_to_pvlib",
]

# Open-Meteo hourly radiation is the MEAN over the PRECEDING hour: the value labelled
# 10:00 is the average for 09:00–10:00. Solar geometry is taken at the middle of the
# sunlit part of that window (midday → label − 30 min). Sampling the label instant, or
# zeroing the whole hour because the window starts before sunrise, shifts the curve.
# (Changing this alters cached kW shape → forecast_cache fingerprint bumped.)


@dataclass
class StringConfig:
    """One PV string: size (kW), tilt (°), azimuth in pvlib degrees (0=North)."""

    system_size_kw: float
    tilt: float
    azimuth: float


def _solar_zenith(ts: datetime, lat: float, lon: float) -> float:
    solpos = solarposition.get_solarposition(pd.Timestamp(ts), lat, lon)
    return float(solpos["zenith"].iloc[0])


def _sun_sample_time(interval_end: datetime, lat: float, lon: float) -> datetime | None:
    """Instant that represents the sun over the hour ending at ``interval_end``.

    ``None`` when the sun is down for the whole preceding hour.
    """
    interval_start = interval_end - timedelta(hours=1)
    z_start = _solar_zenith(interval_start, lat, lon)
    z_end = _solar_zenith(interval_end, lat, lon)
    if z_start >= 90.0 and z_end >= 90.0:
        return None
    if z_start < 90.0 and z_end < 90.0:
        return interval_start + timedelta(minutes=30)

    lo = interval_start
    hi = interval_end
    if z_start >= 90.0:
        for _ in range(12):
            mid = lo + (hi - lo) / 2
            if _solar_zenith(mid, lat, lon) >= 90.0:
                lo = mid
            else:
                hi = mid
        lit_start, lit_end = hi, interval_end
    else:
        for _ in range(12):
            mid = lo + (hi - lo) / 2
            if _solar_zenith(mid, lat, lon) >= 90.0:
                hi = mid
            else:
                lo = mid
        lit_start, lit_end = interval_start, lo
    return lit_start + (lit_end - lit_start) / 2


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
            sample = _sun_sample_time(t, lat, lon)
            if sample is None:
                for s in range(len(strings)):
                    poa_per_string[s].append(0.0)
                    power_per_string[s].append(0.0)
                continue
            sample_ts = pd.Timestamp(sample)
            solpos = solarposition.get_solarposition(sample_ts, lat, lon)
            solar_zenith = float(solpos["zenith"].iloc[0])
            solar_azimuth = float(solpos["azimuth"].iloc[0])
            dni_extra = float(irradiance.get_extra_radiation(sample_ts))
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
        try:
            times = parse_series_times(list(times_iso), local_zone)
            kw = [float(x) for x in total_kw_after_pr]
        except (TypeError, ValueError):
            return None
        return build_forecast_from_power_series(
            now, times, kw, inverter_size_kw, local_zone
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
            now, times, total_kw_after_pr, inverter_size_kw, local_zone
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
