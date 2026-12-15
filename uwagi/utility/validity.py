"""Masked numerical input handling: zero and finite negative noise are data."""

import numpy as np


def numeric(values, missing_values=()):
    """Return a float64 copy, representing masks/nonfinite/sentinels with NaN."""
    result = np.ma.asarray(values, dtype=np.float64).filled(np.nan).copy()
    result[~np.isfinite(result)] = np.nan
    for missing in np.atleast_1d(missing_values):
        if np.isfinite(missing):
            result[result == missing] = np.nan
    return result


def read_numeric(variable):
    """Honor netCDF masks, explicit missing values and implicit default fills."""
    from netCDF4 import default_fillvals

    missing = []
    for attr in ("_FillValue", "missing_value"):
        missing.extend(np.atleast_1d(getattr(variable, attr, [])).tolist())
    key = variable.dtype.kind + str(variable.dtype.itemsize)
    if key in default_fillvals:
        missing.append(default_fillvals[key])
    return numeric(variable[:], missing)
