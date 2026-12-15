"""CSV exports with explicit UTC windows and represented-width diagnostics."""
from pathlib import Path
import numpy as np
import pandas as pd

from .data_corr import sd_corr, nev_corr
from .iop import get_times
from .utc import object_times, request_bounds, interval_mask, align_seconds, axis_counts
from .validity import numeric
from .distance import dist
from ..readers.read_ka import read_ka
from ..readers.read_sizedist import read_sd


def _path(indir,iop,suffix):
    return Path(indir or '.')/(get_times(iop=iop)+suffix)


def _window(obj,iop,leg,start,end):
    times=object_times(obj);axis_counts(times,reject_duplicates=True)
    left,right=request_bounds(iop=iop,leg=leg,start=start,end=end,times=times)
    mask=interval_mask(times,left,right)
    if not mask.any(): raise ValueError('Requested interval contains no observations')
    return times,left,right,mask


def _save(frame,outdir,stem,left,right):
    folder=Path(outdir or '.');folder.mkdir(parents=True,exist_ok=True)
    tag=lambda t: str(t).replace('-','').replace(':','')
    path=folder/f'{stem}_{tag(left)}_{tag(right)}.csv'
    frame.to_csv(path,index=False)
    return path


def sd_to_csv(iop,leg=None,start=None,end=None,indir=None,outdir=None):
    """Export observed-width means and coverage; return the written Path.

    A leg or complete interval is required. Three probe groups retain separate
    identities. Coverage must accompany density when integrating partial bins.
    """
    sd=read_sd(_path(indir,iop,'.SD.cdf'))
    times,left,right,mask=_window(sd,iop,leg,start,end)
    result,info=sd_corr(sd,left,right,0,return_info=True)
    rows=[]
    for j,probe in enumerate(('CDP','2DS','2DP')):
        bins=result[j+3];detail=info[probe]
        rows.append(pd.DataFrame({'probe':probe,'bin_min (microns)':bins[0],
            'bin_mid (microns)':bins[1],'bin_max (microns)':bins[2],
            'size_dist (#/cm^3/um)':result[j], 'coverage':detail['coverage'],
            'represented_width (microns)':detail['represented_width_um'],
            'observed_integral (#/cm^3)':detail['observed_integral'],
            'selected_seconds':info['selected_seconds'], 'valid_samples':detail['valid_samples']}))
    return _save(pd.concat(rows,ignore_index=True),outdir,'sizedist',left,right)


def sd_time_csv(iop,leg=None,start=None,end=None,indir=None,outdir=None):
    """Export aligned spectra with UTC timestamps and per-bin coverage."""
    sd=read_sd(_path(indir,iop,'.SD.cdf'));ka=read_ka(_path(indir,iop,'.c1.nc'))
    a,left,right,mask=_window(ka,iop,leg,start,end)
    ai,si,_=align_seconds(a,object_times(sd),mask)
    if not len(ai): raise ValueError('Requested interval has no common aircraft/spectra seconds')
    times=a[ai];lat=numeric(ka.fields['lat'])[ai];lon=numeric(ka.fields['lon'])[ai]
    frame=pd.DataFrame({'Time (UTC)':[str(t)+'Z' for t in times],
        'Seconds since start':(times-times[0]).astype('timedelta64[s]').astype(int),
        'Dist from PJ (km)':dist(lat,lon),'Latitude':lat,'Longitude':lon})
    results=[sd_corr(sd,t,t,1,return_info=True) for t in times]
    for j,probe in enumerate(('CDP','2DS','2DP')):
        for b,mid in enumerate(results[0][0][j+3][1]):
            key=f'{probe} {mid:g} um'
            frame[key]=[r[j][b] for r,info in results]
            frame[key+' coverage']=[info[probe]['coverage'][b] for r,info in results]
    return _save(frame,outdir,'sizedist_ts',left,right)


def ts_to_csv(iop,leg=None,start=None,end=None,indir=None,outdir=None,*,correction_file=None):
    """Export a UTC aircraft interval. Pass correction_file for local corrections."""
    ka=read_ka(_path(indir,iop,'.c1.nc'));times,left,right,mask=_window(ka,iop,leg,start,end)
    selected=times[mask]
    frame=pd.DataFrame({'Time (UTC)':[str(t)+'Z' for t in selected],
        'Seconds since start':(selected-selected[0]).astype('timedelta64[s]').astype(int)})
    for field,label in [('lat','Latitude'),('lon','Longitude'),('alt','Altitude (m)'),
        ('airspeed','True Airspeed (m/s)'),('wind_mag','Wind Spd (m/s)'),('wind_dir','Wind Dir (deg)'),
        ('temperature','Temp (C)'),('dewpoint','Dewpoint (C)'),('cdp_lwc','CDP LWC (g/m^3)'),
        ('cdp_conc','CDP Total Concentration (#/cm^3)')]:
        frame[label]=numeric(ka.fields[field])[mask]
    for var in ('lwc','twc','iwc'):
        frame[f'Nevzorov {var.upper()} (g/m^3)']=nev_corr(ka=ka,iop=iop,var=var,file=correction_file)[mask]
    return _save(frame,outdir,f'timeseries_IOP{iop}',left,right)
