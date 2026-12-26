"""POA irradiance must treat DNI as beam and GHI as horizontal."""

from __future__ import annotations

import pandas as pd
from pvlib import irradiance

from energy_manager.engine.pv_poa import poa_global_wm2


def _raw_poa(*, dni: float, ghi: float, dhi: float) -> float:
    zenith = 56.8
    solar_azimuth = 180.0
    tilt = 30.0
    panel_azimuth = 180.0  # south, pvlib convention
    sample = pd.Timestamp("2026-12-21 12:30", tz="Asia/Jerusalem")
    dni_extra = float(irradiance.get_extra_radiation(sample))
    poa = irradiance.get_total_irradiance(
        surface_tilt=tilt,
        surface_azimuth=panel_azimuth,
        solar_zenith=zenith,
        solar_azimuth=solar_azimuth,
        dni=dni,
        ghi=ghi,
        dhi=dhi,
        dni_extra=dni_extra,
        model="haydavies",
    )
    val = poa["poa_global"]
    return float(val.iloc[0]) if hasattr(val, "iloc") else float(val)


def test_poa_passes_dni_and_ghi_in_pvlib_order() -> None:
    # Clear winter noon: direct beam is much stronger than horizontal global.
    ghi, dni, dhi = 582.0, 862.7, 96.0
    sample = pd.Timestamp("2026-12-21 12:30", tz="Asia/Jerusalem")
    dni_extra = float(irradiance.get_extra_radiation(sample))
    got = poa_global_wm2(
        tilt=30.0,
        azimuth=180.0,
        solar_zenith=56.8,
        solar_azimuth=180.0,
        ghi=ghi,
        dni=dni,
        dhi=dhi,
        dni_extra=dni_extra,
    )
    correct = _raw_poa(dni=dni, ghi=ghi, dhi=dhi)
    swapped = _raw_poa(dni=ghi, ghi=dni, dhi=dhi)
    assert got == correct
    assert got > swapped * 1.2
