"""Explicit local-input statistics; importing this module performs no I/O.

Thresholds retain the historical 5 cm^-3 CDP and 0.001 cm^-3 ice criteria.
Missing concentrations are excluded, never turned into zeros. Outside denotes
only the historical signed-distance selection, not a verified control group.
"""
import argparse
import json
from pathlib import Path
import numpy as np

from uwagi.readers.read_ka import read_ka
from uwagi.readers.read_sizedist import read_sd
from uwagi.utility.data_corr import nev_corr
from uwagi.utility.plume import get_plume, get_out_plume
from uwagi.utility.utc import object_times, interval_mask, leg_bounds, align_seconds
from uwagi.utility.validity import numeric


def summarize(values, times):
    values = numeric(values)
    good = np.isfinite(values)
    used = values[good]
    return {'count': int(good.sum()), 'excluded': int((~good).sum()),
            'used_times_utc': [str(t)+'Z' for t in times[good]],
            'mean': float(used.mean()) if len(used) else None,
            'max': float(used.max()) if len(used) else None,
            'percentiles_10_25_75_90': np.percentile(used, [10,25,75,90]).tolist() if len(used) else None}


def ice_concentration(sd, minimum_size):
    """Native 2D-S bins whose lower edge exceeds the historical size threshold.

    Require all represented bins for a threshold decision; an incomplete sum
    must not masquerade as a complete concentration.
    """
    lower, upper = numeric(sd.bin_min_2DS), numeric(sd.bin_max_2DS)
    bins = lower > minimum_size
    values = numeric(sd.dist_2DS)[:, bins]
    widths = (upper-lower)[bins]
    if not len(widths) or np.any(widths <= 0):
        raise ValueError('No positive-width 2D-S bins above the particle-size threshold')
    valid = np.all(np.isfinite(values), axis=1)
    return np.where(valid, np.sum(values * widths, axis=1), np.nan)


def run(*, iop, leg, mode, aircraft_path, spectra_path, correction_csv, output,
        distance_km=4.5, minimum_size_um=100.):
    """Write JSON statistics for whole/inside/outside, using explicit local files."""
    if mode not in ('whole', 'inside', 'outside'):
        raise ValueError(f'Invalid statistics mode: {mode!r}')
    for path in (aircraft_path, spectra_path, correction_csv):
        if not Path(path).is_file():
            raise ValueError(f'Required local input is missing: {path}')
    ka, sd = read_ka(aircraft_path), read_sd(spectra_path)
    a, s = object_times(ka), object_times(sd)
    if mode == 'whole':
        mask = interval_mask(a, *leg_bounds(iop, leg))
        info = {'status': 'supported', 'reason': 'Whole half-open leg', 'selected_seconds': int(mask.sum())}
    elif mode == 'inside':
        mask, info = get_plume(iop=iop, leg=leg, aircraft=ka, return_info=True)
    else:
        mask, info = get_out_plume(iop=iop, leg=leg, dist_out=distance_km, aircraft=ka, return_info=True)
    ai, si, alignment = align_seconds(a, s, mask)
    times = a[ai]
    values = {name: np.array([], dtype=float) for name in ('lwc','twc','iwc','cdp')}
    liquid_ok = ice_ok = np.zeros(len(ai), dtype=bool)
    if len(ai):
        cdp_conc = numeric(ka.fields['cdp_conc'])[ai]
        c2ds, c2dp = ice_concentration(sd, minimum_size_um)[si], numeric(sd.fields['conc_2DP'])[si]
        liquid_ok = np.isfinite(cdp_conc) & (cdp_conc >= 5)
        ice_ok = np.isfinite(c2ds) & np.isfinite(c2dp) & ((c2ds >= .001) | (c2dp >= .001))
        for name in ('lwc','twc','iwc'):
            values[name] = numeric(nev_corr(ka=ka, iop=iop, var=name, file=correction_csv))[ai]
        values['cdp'] = numeric(ka.fields['cdp_lwc'])[ai]
        values['lwc'][~liquid_ok] = np.nan
        values['cdp'][~liquid_ok] = np.nan
        values['iwc'][~ice_ok] = np.nan
        values['twc'][~(liquid_ok & ice_ok)] = np.nan
    result = {'iop': iop, 'leg': leg, 'mode': mode, 'units': 'g m-3',
              'selection': info, 'alignment': alignment,
              'selected_times_utc': [str(t)+'Z' for t in a[mask]],
              'matched_times_utc': [str(t)+'Z' for t in times],
              'threshold_excluded': {'liquid': int((~liquid_ok).sum()), 'ice': int((~ice_ok).sum())},
              'statistics': {name: summarize(value, times) for name,value in values.items()},
              'interpretation': 'Software statistics only; signed distance does not establish downwind or uncontaminated controls.'}
    output = Path(output); output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iop',type=int,required=True); parser.add_argument('--leg',type=int,required=True)
    parser.add_argument('--mode',choices=('whole','inside','outside'),required=True)
    parser.add_argument('--aircraft',type=Path,required=True); parser.add_argument('--spectra',type=Path,required=True)
    parser.add_argument('--corrections',type=Path,required=True); parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--distance-km',type=float,default=4.5)
    parser.add_argument('--minimum-size-um',type=float,default=100.)
    args=parser.parse_args(argv)
    try:
        run(iop=args.iop,leg=args.leg,mode=args.mode,aircraft_path=args.aircraft,
            spectra_path=args.spectra,correction_csv=args.corrections,output=args.output,
            distance_km=args.distance_km,minimum_size_um=args.minimum_size_um)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f'Saved {args.output}')


if __name__ == '__main__':
    main()
