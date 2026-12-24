"""Pavement design inputs that are pure formulas: design traffic and subgrade modulus.

Thickness itself comes from the IRC design catalogues / charts (IRC:37 and IRC:SP:72 for bituminous, IRC:58 and
IRC:SP:62 for concrete). Those tables are not built in: they are loaded as a catalogue in a profile, with their source,
when SVCPE provides the documents. Until then the layers are engineer inputs and are compared with nothing.
"""
from __future__ import annotations


def cumulative_vehicles(a0: float, growth: float, life: float, years_to_open: float = 0.0) -> float:
    """Commercial vehicles over the design life. a0: CVPD counted now; growth as a fraction (0.05 = 5 %).
    Traffic at opening A = a0 (1 + r)^x; total = 365 A [(1 + r)^n - 1] / r (365 A n when r = 0)."""
    a = a0 * (1 + growth) ** years_to_open
    return 365 * a * (((1 + growth) ** life - 1) / growth if growth > 0 else life)


def design_msa(a0: float, growth: float, life: float, vdf: float, ldf: float, years_to_open: float = 0.0) -> float:
    """Cumulative standard axles in million (msa): N = cumulative vehicles x VDF x LDF / 10^6."""
    return cumulative_vehicles(a0, growth, life, years_to_open) * vdf * ldf / 1e6


def subgrade_modulus_mpa(cbr: float) -> float:
    """Resilient modulus of the subgrade from CBR: M_R = 10 CBR for CBR <= 5 %, 17.6 CBR^0.64 above (MPa)."""
    return 10 * cbr if cbr <= 5 else 17.6 * cbr ** 0.64


def catalogue_minimum(catalogue: list[dict], road_type: str, traffic: float, cbr: float) -> dict | None:
    """The catalogue row that governs: same road type, traffic up to its limit, subgrade CBR at least its value.
    Rows: {road_type, traffic_max, cbr_min, min_total_mm, min_surface_mm, source}. None if no row applies."""
    rows = [r for r in catalogue if r.get("road_type") == road_type and traffic <= r["traffic_max"] and cbr >= r["cbr_min"]]
    if not rows:
        return None
    return min(rows, key=lambda r: (r["traffic_max"], -r["cbr_min"]))
