"""Historical manual windows, not an automatic plume or seeding-effect model.

Both public selectors return a one-dimensional Boolean mask, length equal to
 the FULL aircraft time axis. Apply it once. Legs are half-open; manually
annotated plume endpoints are inclusive. ``return_info=True`` also returns a
status/reason dictionary. ``aircraft=`` separates selection from file loading.
"""

import os
import numpy as np

from .iop import get_times
from .distance import dist
from .utc import object_times, leg_bounds, interval_mask, axis_counts, clock_seconds
from .validity import numeric
from ..readers.read_ka import read_ka

# Transcribed without changing any historical annotation or reference second.
# Single-plume legs use the name A. The reversed IOP 8/A interval stays blocked.
WINDOWS = {
    (5, 4): {"A": ("165053", "165054")},
    (5, 5): {"A": ("165749", "165803")},
    (5, 6): {"A": ("171814", "171847"), "B": ("171728", "171738")},
    (5, 7): {"A": ("172839", "172926"), "B": ("172951", "173015")},
    (5, 8): {"A": ("174121", "174210"), "B": ("174050", "174111")},
    (5, 9): {"A": ("175850", "175936"), "B": ("175951", "180029")},
    (5, 10): {"A": ("180410", "180429"), "B": ("180438", "180458")},
    (8, 5): {"A": ("231318", "221330"), "B": ("221159", "221208")},
    (8, 6): {"A": ("222512", "222535")},
    (8, 7): {"A": ("224400", "224410")},
    (8, 8): {"C": ("230134", "230144"), "D": ("230415", "230417"), "E": ("230618", "230625")},
    (8, 9): {"A": ("232005", "232015")},
    (8, 10): {"C": ("232936", "232957"), "E": ("233427", "233452")},
}
REFERENCES = {(5, 4): "165053", (5, 5): "165803", (5, 6): "171728",
              (5, 7): "173015", (5, 8): "174050", (5, 9): "180029", (5, 10): "180438",
              (8, 5): "221330", (8, 6): "222512", (8, 7): "224410", (8, 8): "230134",
              (8, 9): "232015", (8, 10): "232936"}
NO_PLUME = {(5, 1), (5, 2), (5, 3), (8, 1), (8, 2), (8, 3), (8, 4), (8, 11), (8, 12)}


def _annotation(iop, leg, name, clocks):
    start, end = leg_bounds(iop, leg)
    day = start.astype("datetime64[D]").astype("datetime64[s]")
    first, last = (day + np.timedelta64(clock_seconds(c), "s") for c in clocks)
    if last < first or first < start or last >= end:
        raise ValueError(f"IOP {iop} leg {leg} plume {name}: unsupported annotation "
                         f"{str(first)[11:]}–{str(last)[11:]} outside leg or reversed; "
                         "requires a separately reviewed source-record correction")
    return first, last


def annotation_inventory():
    """Classify every retained interval against its leg without repairing it."""
    rows = []
    for (iop, leg), windows in WINDOWS.items():
        for name, clocks in windows.items():
            try:
                _annotation(iop, leg, name, clocks)
                status, reason = "supported", "Inclusive annotation lies inside the half-open leg"
            except ValueError as exc:
                status, reason = "unsupported", str(exc)
            rows.append(dict(iop=iop, leg=leg, plume=name, start=clocks[0], end=clocks[1],
                             status=status, reason=reason))
    return rows


def _load(iop, leg, indir, aircraft):
    get_times(iop=iop, leg=leg)
    if (iop, leg) not in WINDOWS and (iop, leg) not in NO_PLUME:
        raise ValueError(f"IOP {iop} leg {leg}: no supported plume annotations")
    if aircraft is None:
        filename = get_times(iop=iop) + ".c1.nc"
        aircraft = read_ka(os.path.join(os.fspath(indir) if indir is not None else "", filename))
    times = object_times(aircraft)
    axis_counts(times, reject_duplicates=True)
    return aircraft, times


def get_plume(iop=None, leg=None, plume=None, indir=None, *, aircraft=None, return_info=False):
    """Full-aircraft Boolean mask of one named plume or the inclusive union."""
    aircraft, times = _load(iop, leg, indir, aircraft)
    name = "ALL" if plume is None else str(plume).upper()
    windows = WINDOWS.get((iop, leg), {})
    if name != "ALL" and name not in windows:
        raise ValueError(f"IOP {iop} leg {leg}: invalid plume selector {plume!r}")
    mask = np.zeros(len(times), dtype=bool)
    if (iop, leg) in NO_PLUME:
        info = {"status": "no_plume", "reason": "No plume identified in the historical annotations"}
    else:
        for label, clocks in windows.items():
            if name in ("ALL", label):
                mask |= interval_mask(times, *_annotation(iop, leg, label, clocks), inclusive_end=True)
        mask &= interval_mask(times, *leg_bounds(iop, leg))
        info = {"status": "supported", "reason": "Historical inclusive manual windows within the leg"}
    info["selected_seconds"] = int(mask.sum())
    return (mask, info) if return_info else mask


def get_out_plume(iop=None, leg=None, dist_out=None, indir=None, *, aircraft=None, return_info=False):
    """Non-plume samples with 0 < signed radial distance − reference ≤ limit.

    Units are km, as defined by ``dist``. This is a signed-distance comparison;
    wind direction and uncontaminated conditions are not established here.
    """
    if dist_out is None or not np.isfinite(dist_out) or dist_out <= 0:
        raise ValueError("Outside distance limit must be finite positive km")
    aircraft, times = _load(iop, leg, indir, aircraft)
    inside, info = get_plume(iop=iop, leg=leg, aircraft=aircraft, return_info=True)
    if info["status"] == "no_plume":
        return (inside, info) if return_info else inside
    start, end = leg_bounds(iop, leg)
    reference = start.astype("datetime64[D]").astype("datetime64[s]") + np.timedelta64(clock_seconds(REFERENCES[iop, leg]), "s")
    rows = np.flatnonzero(times == reference)
    if len(rows) != 1:
        raise ValueError(f"IOP {iop} leg {leg}: missing unique reference time {str(reference)[11:]}")
    lat, lon = (numeric(aircraft.fields[key]) for key in ("lat", "lon"))
    if lat.shape != times.shape or lon.shape != times.shape:
        raise ValueError("Aircraft coordinates must match the full time axis")
    valid = np.isfinite(lat) & np.isfinite(lon) & (np.abs(lat) <= 90) & (np.abs(lon) <= 180)
    if not valid[rows[0]]:
        raise ValueError(f"IOP {iop} leg {leg}: reference has invalid coordinates")
    distances = dist(lat, lon)  # float64, no rounding before the bounds test
    delta = distances - distances[rows[0]]
    mask = interval_mask(times, start, end) & ~inside & valid & (delta > 0) & (delta <= dist_out)
    info = {"status": "supported", "reason": "Historical signed-distance comparison",
            "reference_utc": str(reference) + "Z", "distance_limit_km": float(dist_out),
            "invalid_coordinates": int((~valid).sum()), "selected_seconds": int(mask.sum())}
    return (mask, info) if return_info else mask
