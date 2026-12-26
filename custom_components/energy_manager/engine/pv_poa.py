"""Plane-of-array irradiance for one PV string (pvlib Hay-Davies)."""

from __future__ import annotations

from pvlib import irradiance


def poa_global_wm2(
    *,
    tilt: float,
    azimuth: float,
    solar_zenith: float,
    solar_azimuth: float,
    ghi: float,
    dni: float,
    dhi: float,
    dni_extra: float,
) -> float:
    """Return global POA irradiance in W/m².

    ``ghi``, ``dni`` and ``dhi`` are passed to pvlib by name. pvlib's positional
    order is ``dni, ghi, dhi``; swapping the first two underestimates beam
    irradiance on the panel.
    """
    poa = irradiance.get_total_irradiance(
        surface_tilt=tilt,
        surface_azimuth=azimuth,
        solar_zenith=solar_zenith,
        solar_azimuth=solar_azimuth,
        dni=float(dni),
        ghi=float(ghi),
        dhi=float(dhi),
        dni_extra=float(dni_extra),
        model="haydavies",
    )
    val = poa["poa_global"]
    poa_global = float(val.iloc[0]) if hasattr(val, "iloc") else float(val)
    if poa_global < 0:
        return 0.0
    return poa_global
