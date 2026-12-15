"""UTC-second decoding and intervals shared by examples and analysis tools."""

import re

import numpy as np

from .validity import numeric, read_numeric


def flight_date(*sources):
    """Read a flight date from ISO metadata or a YYYYMMDD aircraft filename."""
    for source in sources:
        match = re.search(r"(?<!\d)(20\d{2})-?(\d{2})-?(\d{2})(?!\d)", str(source))
        if match:
            return np.datetime64("-".join(match.groups()), "D")
    raise ValueError("Flight date is required in metadata or a YYYYMMDD input filename")


def clock_seconds(value):
    """Decode HHMMSS, including 024511 and integer 24511; reject invalid fields."""
    try:
        number = float(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"Invalid HHMMSS clock: {value!r}") from exc
    if not np.isfinite(number) or number != int(number) or not 0 <= number <= 235959:
        raise ValueError(f"Invalid HHMMSS clock: {value!r}")
    hms = f"{int(number):06d}"
    hour, minute, second = int(hms[:2]), int(hms[2:4]), int(hms[4:])
    if minute >= 60 or second >= 60:
        raise ValueError(f"Invalid HHMMSS clock: {value!r}")
    return hour * 3600 + minute * 60 + second


def decode_hhmmss(values, date):
    """Decode ordered clocks with a verified near-midnight rollover.

    A rollover must advance from 23:xx to 00:xx by at most one hour. Other
    backwards jumps are errors. Masked times remain NaT; duplicates remain
    visible for callers to diagnose or reject.
    """
    values = np.ma.asarray(values)
    if values.ndim != 1:
        raise ValueError("Time must be a one-dimensional axis")
    result = np.full(len(values), np.datetime64("NaT", "s"))
    day = np.datetime64(date, "D").astype("datetime64[s]")
    previous = None
    for index, value in enumerate(values):
        if np.ma.is_masked(value) or (isinstance(value, (float, np.floating)) and not np.isfinite(value)):
            continue
        second = clock_seconds(value)
        if previous is not None and second < previous:
            if previous >= 23 * 3600 and second < 3600 and 86400 - previous + second <= 3600:
                day += np.timedelta64(1, "D")
            else:
                raise ValueError(f"Unverified backwards clock jump at row {index}: {value!r}")
        result[index] = day + np.timedelta64(second, "s")
        previous = second
    return result


def decode_time(values, *, date=None, units=None, calendar="standard"):
    """Normalize datetime, CF elapsed-time or HHMMSS metadata to UTC seconds."""
    array = np.asanyarray(values)
    if np.issubdtype(array.dtype, np.datetime64):
        return array.astype("datetime64[s]")
    if units and "since" in units.lower():
        from netCDF4 import num2date

        data = numeric(values)
        good = np.isfinite(data)
        result = np.full(data.shape, np.datetime64("NaT", "s"))
        dates = num2date(data[good], units=units, calendar=calendar,
                        only_use_cftime_datetimes=False, only_use_python_datetimes=True)
        if any(value.microsecond for value in dates):
            raise ValueError("Timestamp metadata contains subsecond observations; exact seconds required")
        result[good] = np.array([np.datetime64(value.replace(tzinfo=None), "s") for value in dates])
        return result
    if date is None:
        raise ValueError("HHMMSS timestamps require the flight date")
    return decode_hhmmss(values, date)


def read_time(dataset, path, name="time"):
    if name not in dataset.variables:
        raise ValueError(f"{path}: required variable {name!r} is missing")
    variable = dataset.variables[name]
    units = getattr(variable, "units", "")
    date = None if "since" in units.lower() else flight_date(
        getattr(dataset, "OriginalFile", ""), getattr(dataset, "flight_date", ""), path)
    return decode_time(read_numeric(variable), date=date, units=units,
                       calendar=getattr(variable, "calendar", "standard"))


def axis_counts(times, *, reject_duplicates=False):
    times = np.asarray(times, dtype="datetime64[s]")
    valid = times[~np.isnat(times)]
    unique, counts = np.unique(valid, return_counts=True)
    duplicates = int(np.sum(counts - 1))
    if reject_duplicates and duplicates:
        raise ValueError(f"Ambiguous duplicate UTC seconds: {duplicates}")
    if len(valid) > 1 and np.any(np.diff(valid).astype(int) < 0):
        raise ValueError("UTC observations must be chronological")
    span = int((unique[-1] - unique[0]) / np.timedelta64(1, "s")) + 1 if len(unique) else 0
    return {"rows": len(times), "distinct_seconds": len(unique), "missing_timestamps": int(np.isnat(times).sum()),
            "duplicate_seconds": duplicates, "missing_seconds": span - len(unique),
            "start_utc": str(unique[0]) + "Z" if len(unique) else None,
            "end_utc": str(unique[-1]) + "Z" if len(unique) else None}


def seconds_grid(times, *values):
    """Insert NaN gaps rather than drawing lines across absent UTC seconds."""
    axis_counts(times, reject_duplicates=True)
    good = ~np.isnat(times)
    if not np.any(good):
        raise ValueError("No valid UTC observations to plot")
    valid = np.asarray(times)[good]
    grid = np.arange(valid[0], valid[-1] + np.timedelta64(1, "s"), np.timedelta64(1, "s"))
    positions = (valid - grid[0]).astype("timedelta64[s]").astype(int)
    result = []
    for values_ in values:
        row = np.full(len(grid), np.nan)
        row[positions] = numeric(values_)[good]
        result.append(row)
    return grid, result
