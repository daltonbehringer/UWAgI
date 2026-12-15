"""Load King Air observations and normalize their own time metadata to UTC."""
from types import SimpleNamespace
import numpy as np
from netCDF4 import Dataset

from ..utility.utc import read_time, hhmmss
from ..utility.validity import read_numeric

# Public fields and legacy attributes are retained; data are detached from netCDF.
FIELDS = {
    'u_wind': ('avux', 'u'), 'v_wind': ('avvy', 'v'),
    'lat': ('avlat', 'lat'), 'lon': ('avlon', 'lon'),
    'date': ('DATE', 'date'), 'hour': ('HOUR', 'hour'),
    'minute': ('MINUTE', 'min'), 'second': ('SECOND', 'sec'),
    'alt': ('avalt', 'alt'), 'wind_mag': ('avwmag', 'wind_mag'),
    'wind_dir': ('avwdir', 'wind_dir'), 'roll': ('avroll', 'roll'),
    'lwc100': ('lwc100', 'lwc100'), 'nev_lwc': ('nevlwc', 'nevlwc'),
    'nev_twc': ('nevtwc', 'nevtwc'), 'cdp_lwc': ('cdplwc_NRB', 'cdplwc'),
    'cdp_conc': ('cdpconc_NRB', 'cdpconc'), 'lwc_pvm': ('pvmlwc', 'pvmlwc'),
    'temperature': ('trf', 'temp'), 'dewpoint': ('tdp70', 'dwpt'),
    'airspeed': ('tas', 'airspeed'),
}


def read_ka(filename):
    """Read fields as float64 with invalid/masked cells represented by NaN.

    ``time``, ``utc_time`` and ``fields['time']`` are detached UTC datetime64[s]
    arrays. ``fields['HHMMSS']`` retains padded legacy clock labels.
    """
    result = SimpleNamespace(filename=str(filename), fields={})
    with Dataset(filename) as nc:
        result.utc_time = read_time(nc, filename)
        for field, (variable, attribute) in FIELDS.items():
            if variable not in nc.variables:
                raise ValueError(f"{filename}: required aircraft variable {variable!r} is missing")
            values = read_numeric(nc.variables[variable])
            if values.shape != result.utc_time.shape:
                raise ValueError(f"{filename}: {variable} must have one value per UTC second")
            result.fields[field] = values
            setattr(result, attribute, values)
    result.time = result.utc_time
    result.fields['time'] = result.utc_time
    result.fields['HHMMSS'] = hhmmss(result.utc_time)
    return result
