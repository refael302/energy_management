"""PV azimuth convention helpers (no Home Assistant / pvlib imports)."""

from __future__ import annotations


def ui_azimuth_to_pvlib(ui_azimuth: float) -> float:
    """Convert UI azimuth (0=South, -90=East, 90=West) to pvlib (0=North, 180=South)."""
    return (float(ui_azimuth) + 180.0) % 360.0
