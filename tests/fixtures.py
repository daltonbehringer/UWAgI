"""Small synthetic netCDF/CSV inputs. No research observations or sheet data."""
import csv
from pathlib import Path
import numpy as np
from netCDF4 import Dataset

# Deliberately independent list, covering the real aircraft reader's input schema.
AIRCRAFT_VARIABLES = ('avux avvy avlat avlon DATE HOUR MINUTE SECOND avalt avwmag '
    'avwdir avroll lwc100 nevlwc nevtwc cdplwc_NRB cdpconc_NRB pvmlwc trf tdp70 tas').split()


def write_aircraft(path, times, **values):
    times = np.asarray(times, dtype='datetime64[s]')
    with Dataset(path, 'w') as nc:
        nc.createDimension('time', len(times))
        time = nc.createVariable('time', 'f8', ('time',))
        # A nonzero origin second detects the original reader's discarded seconds.
        origin = times[0] - np.timedelta64(7, 's')
        time.units = 'seconds since ' + str(origin).replace('T', ' ') + ' UTC'
        time[:] = (times-origin).astype('timedelta64[s]').astype(int)
        for name in AIRCRAFT_VARIABLES:
            var = nc.createVariable(name, 'f8', ('time',), fill_value=-9999.)
            var[:] = values.get(name, np.ones(len(times)))
    return Path(path)


def write_spectra(path, times, *, bins=(0., 10., 30.), absent=(), **values):
    times = np.asarray(times, dtype='datetime64[s]')
    widths = np.diff(bins); n = len(widths)
    with Dataset(path, 'w') as nc:
        nc.createDimension('time', len(times)); nc.createDimension('bins', n)
        t = nc.createVariable('time', 'f8', ('time',))
        t.units = 'seconds since ' + str(times[0]).replace('T', ' ') + ' UTC'
        t[:] = (times-times[0]).astype('timedelta64[s]').astype(int)
        for probe in ('2DS', '2DP', 'CDP', 'CIP'):
            for label, vector in [('min', bins[:-1]), ('max', bins[1:]),
                                  ('mid', (np.array(bins[:-1])+bins[1:])/2), ('dD', widths)]:
                v = nc.createVariable(f'bin_{label}_{probe}', 'f8', ('bins',)); v.units = 'um'; v[:] = vector
            for channel in (('_H', '_V') if probe == '2DS' else ('',)):
                for stem, dims, default in [('size_dist', ('time','bins'), np.ones((len(times),n))),
                                            ('total_conc', ('time',), np.ones(len(times)))]:
                    name = f'{stem}_{probe}{channel}'
                    if name in absent: continue
                    v=nc.createVariable(name, 'f8', dims, fill_value=-9999.)
                    v.units = 'cm-3 um-1' if stem == 'size_dist' else 'cm-3'
                    v[:] = values.get(name, default)
    return Path(path)


def write_corrections(path, rows=None, *, leg=5, start=165551, end=170748):
    if rows is None:
        rows = [[leg, 'liquid', start, end, 0], [leg, 'total', start, end, 0]]
    with open(path, 'w', newline='') as f:
        writer=csv.writer(f); writer.writerow(['leg', 'var_flag', 'start_time1', 'end_time1', 'correction1']); writer.writerows(rows)
    return Path(path)
