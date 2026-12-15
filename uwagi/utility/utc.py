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
        result = array.astype("datetime64[s]")
        if np.any((~np.isnat(array)) & (array != result)):
            raise ValueError("Subsecond timestamps cannot be matched as exact UTC seconds")
        return result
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


def hhmmss(times):
    """Legacy padded clock labels; internal selection always uses UTC dates."""
    return np.array([str(t)[11:19].replace(":", "") if not np.isnat(t) else ""
                     for t in np.asarray(times, dtype="datetime64[s]")])


def format_axis(ax, start, end, clock_format="%H:%M:%S"):
    """UTC tick labels without repeated subsecond ticks on second-rate data."""
    from datetime import timezone
    from matplotlib.dates import DateFormatter, SecondLocator, AutoDateLocator
    span = float((end - start) / np.timedelta64(1, "s"))
    locator = (SecondLocator(interval=max(1, int(np.ceil(span / 6))), tz=timezone.utc)
               if span <= 60 else AutoDateLocator(minticks=3, maxticks=8, tz=timezone.utc))
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(DateFormatter(clock_format, tz=timezone.utc))


def object_times(obj):
    """Use a reader's own decoded metadata, never another instrument's axis."""
    if hasattr(obj, "utc_time"):
        return decode_time(obj.utc_time)
    values = obj.fields.get("time", getattr(obj, "time", None))
    if values is None:
        raise ValueError("Reader has no time axis")
    if np.issubdtype(np.asanyarray(values).dtype, np.datetime64):
        return decode_time(values)
    return decode_time(values, date=flight_date(getattr(obj, "filename", "")))


def leg_bounds(iop, leg):
    """Resolve historical leg clocks chronologically, with midnight dates."""
    from .iop import get_times, LEG_NUMBERS
    get_times(iop=iop, leg=leg)  # validate before iterating
    day = flight_date(get_times(iop=iop)).astype("datetime64[s]")
    previous = None
    for number in LEG_NUMBERS[iop]:
        start, end, _ = get_times(iop=iop, leg=number)
        first, last = clock_seconds(start), clock_seconds(end)
        if previous is not None and first < previous:
            if previous < 23 * 3600 or first >= 3600:
                raise ValueError(f"IOP {iop} leg {number}: unverified backwards leg start")
            day += np.timedelta64(1, "D")
        begin = day + np.timedelta64(first, "s")
        finish = day + np.timedelta64(last, "s")
        if last < first:
            if first < 23 * 3600 or last >= 3600:
                raise ValueError(f"IOP {iop} leg {number}: invalid reversed leg bounds")
            finish += np.timedelta64(1, "D")
        if finish <= begin:
            raise ValueError(f"IOP {iop} leg {number}: empty leg bounds")
        if number == leg:
            return begin, finish
        previous = first


def request_bounds(iop=None, leg=None, start=None, end=None, *, times=None, allow_equal=False):
    """A leg OR complete explicit interval; never default to the file extent.

    Explicit ISO dates remove clock-date ambiguity. Clock-only midnight requests
    require an observed axis spanning midnight. Endpoints need not be sampled.
    """
    if leg is not None:
        if start is not None or end is not None:
            raise ValueError("Choose a leg OR an explicit interval")
        return leg_bounds(iop, leg)
    if start is None or end is None:
        raise ValueError("A leg or complete start/end interval is required")
    dated = [isinstance(v, np.datetime64) or "T" in str(v) or "-" in str(v) for v in (start, end)]
    if any(dated):
        if not all(dated):
            raise ValueError("Both explicit bounds must include UTC dates")
        begin, finish = decode_time(np.array([np.datetime64(start), np.datetime64(end)]))
    else:
        first, last = clock_seconds(start), clock_seconds(end)
        valid = np.asarray(times, dtype="datetime64[s]") if times is not None else np.array([], dtype="datetime64[s]")
        valid = valid[~np.isnat(valid)]
        if len(valid):
            day = valid[0].astype("datetime64[D]").astype("datetime64[s]")
            # Resolve an absent boundary by interval overlap with the observed
            # date span, including a clock just after a verified rollover.
            candidates = []
            for candidate in np.unique(valid.astype("datetime64[D]")):
                left = candidate.astype("datetime64[s]") + np.timedelta64(first, "s")
                right = candidate.astype("datetime64[s]") + np.timedelta64(last, "s")
                if last < first:
                    right += np.timedelta64(1, "D")
                if right >= valid[0] and left <= valid[-1]:
                    candidates.append(candidate)
            if len(candidates) > 1:
                raise ValueError("Ambiguous repeated clock date; supply ISO UTC bounds")
            if candidates:
                day = candidates[0].astype("datetime64[s]")
            # A clock that occurs after an observed rollover belongs to that day.
            matches = valid[(valid - valid.astype("datetime64[D]")).astype("timedelta64[s]").astype(int) == first]
            if len(matches):
                days = np.unique(matches.astype("datetime64[D]"))
                if len(days) != 1:
                    raise ValueError("Ambiguous repeated clock date; supply ISO UTC bounds")
                day = days[0].astype("datetime64[s]")
        else:
            from .iop import get_times
            day = flight_date(get_times(iop=iop)).astype("datetime64[s]")
        begin, finish = day + np.timedelta64(first, "s"), day + np.timedelta64(last, "s")
        if last < first:
            verified = len(valid) and valid[-1].astype("datetime64[D]") > day.astype("datetime64[D]")
            if first < 23 * 3600 or last >= 3600 or not verified:
                raise ValueError("Unverified reversed interval; provide dated UTC bounds")
            finish += np.timedelta64(1, "D")
    if np.isnat(begin) or np.isnat(finish) or finish < begin or (finish == begin and not allow_equal):
        raise ValueError("Empty or reversed interval")
    return begin, finish


def interval_mask(times, start, end, *, inclusive_end=False):
    times = decode_time(np.asarray(times))
    return (~np.isnat(times)) & (times >= start) & ((times <= end) if inclusive_end else (times < end))


def align_seconds(aircraft, spectra, selected):
    """Exact, unique UTC-second join; return each instrument's own indices."""
    aircraft, spectra = decode_time(aircraft), decode_time(spectra)
    left_info = axis_counts(aircraft, reject_duplicates=True)
    right_info = axis_counts(spectra, reject_duplicates=True)
    selected = np.asarray(selected)
    if selected.dtype != bool or selected.shape != aircraft.shape:
        raise ValueError("Selection must be a Boolean mask on the full aircraft axis")
    left = np.flatnonzero(selected & ~np.isnat(aircraft))
    right = np.flatnonzero(~np.isnat(spectra))
    common, li, ri = np.intersect1d(aircraft[left], spectra[right], return_indices=True)
    used_left, used_right = left[li], right[ri]
    all_aircraft = aircraft[~np.isnat(aircraft)]
    info = {"aircraft": left_info, "spectra": right_info, "common_seconds": len(common),
            "aircraft_selected": int(selected.sum()),
            "aircraft_selected_missing_timestamps": int((selected & np.isnat(aircraft)).sum()),
            "aircraft_outside_group": int((~selected).sum()),
            "aircraft_unmatched_selected": len(left) - len(common),
            "spectra_unmatched_aircraft": int((~np.isin(spectra[right], all_aircraft)).sum()),
            "aircraft_excluded": len(aircraft) - len(common),
            "spectra_excluded": len(spectra) - len(common),
            "aircraft_used": len(common), "spectra_used": len(common)}
    return used_left, used_right, info
