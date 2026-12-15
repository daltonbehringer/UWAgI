"""Plot aircraft and spectra using explicit shared UTC selection."""
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from matplotlib import colors

from ..utility.iop import get_times
from ..utility.utc import object_times, request_bounds, interval_mask, axis_counts, align_seconds, seconds_grid, format_axis
from ..utility.validity import numeric
from ..utility.data_corr import sd_corr
from ..utility.distance import dist
from ..utility.var_labels import get_label
from ..readers.read_ka import read_ka
from ..readers.read_sizedist import read_sd


def _path(indir,iop,suffix):
    return Path(indir or '.')/(get_times(iop=iop)+suffix)


def _select(obj,iop,leg,start,end):
    t=object_times(obj);axis_counts(t,reject_duplicates=True)
    left,right=request_bounds(iop=iop,leg=leg,start=start,end=end,times=t)
    mask=interval_mask(t,left,right)
    if not mask.any(): raise ValueError('Requested interval contains no observations')
    return t,left,right,mask


def _axes(fig,ax,size):
    if ax is not None: return ax.figure,ax
    if fig is None: return plt.subplots(figsize=size)
    return fig,fig.add_subplot(111)


def plot_ts(var,iop=None,start=None,end=None,leg=None,indir=None,time_format='%H%M%S',
            tz=None,x_min_tick_format='minute',title=None,y_label=None,ax=None,fig=None,
            tighten=True,ls=None,c=None,marker=None,**kwargs):
    """Plot the requested half-open UTC interval; no file-extent fallback."""
    ka=read_ka(_path(indir,iop,'.c1.nc'))
    t,left,right,mask=_select(ka,iop,leg,start,end)
    if var not in ka.fields: raise ValueError(f'Unknown aircraft field {var!r}')
    x,ys=seconds_grid(t[mask],numeric(ka.fields[var])[mask])
    fig,ax=_axes(fig,ax,(10,4))
    ax.plot(x,ys[0],ls=ls or '-',c=c or 'k',marker=marker,**kwargs)
    format_axis(ax,left,right,time_format)
    dates=str(left)[:10]+('–'+str(right)[:10] if str(left)[:10]!=str(right)[:10] else '')
    ax.set_xlim(left,right);ax.set_xlabel(f'Time, UTC · {dates}')
    ax.set_ylabel(y_label or get_label(var))
    ax.set_title(title or f'IOP {iop}'+(f' · Leg {leg}' if leg is not None else ''))
    ax.grid(True,alpha=.25)
    if tighten: fig.tight_layout()
    return fig,ax


def plot_sd(iop,leg=None,start=None,end=None,indir=None,title=None,y_label=None,
            ax=None,fig=None,tighten=True,ls=None,c=None,marker=None,**kwargs):
    sd=read_sd(_path(indir,iop,'.SD.cdf'))
    _,left,right,_=_select(sd,iop,leg,start,end)
    result,info=sd_corr(sd,left,right,0,return_info=True)
    fig,ax=_axes(fig,ax,(6,6))
    for j,probe in enumerate(('CDP','2DS','2DP')):
        ax.plot(result[j+3][1],result[j],ls=ls or '-',c=c,marker=marker,label=probe,**kwargs)
    ax.set_xscale('log');ax.set_yscale('log')
    ax.set_xlabel('Particle diameter (µm)');ax.set_ylabel(y_label or 'Valid-width mean (cm⁻³ µm⁻¹)')
    ax.set_title(title or f'IOP {iop} · {left}–{right} UTC');ax.legend()
    if tighten: fig.tight_layout()
    return fig,ax


def plot_sd_hov(iop,leg=None,start=None,end=None,indir=None,time_format='%H%M%S',
                x_axis=None,second_var=None,cmap=None,vmin=None,vmax=None,title=None,
                y_label=None,ax=None,fig=None,tighten=True,**kwargs):
    """Complete-coverage spectral cells; exact UTC join for aircraft overlays.

    Partial coverage and nonpositive densities are omitted from the log color
    scale. All numerical values and coverage remain available through sd_corr.
    second_var names the raw aircraft field to overlay; no implicit correction
    table lookup is performed by plotting.
    """
    sd=read_sd(_path(indir,iop,'.SD.cdf'))
    t,left,right,mask=_select(sd,iop,leg,start,end)
    ka=None;ai=None
    if x_axis=='space' or second_var is not None:
        ka=read_ka(_path(indir,iop,'.c1.nc'))
        at=object_times(ka);amask=interval_mask(at,left,right)
        ai,si,_=align_seconds(at,t,amask)
        times=t[si]
    else: times=t[mask]
    if not len(times): raise ValueError('No common aircraft/spectra observations')
    results=[sd_corr(sd,s,s,1,return_info=True) for s in times]
    if x_axis=='space':
        x=dist(numeric(ka.fields['lat'])[ai],numeric(ka.fields['lon'])[ai]);xlabel='Signed radial distance from PJ (km)'
    elif x_axis=='time': x=times;xlabel='Time, UTC'
    elif x_axis in (None,'seconds'):
        x=(times-times[0]).astype('timedelta64[s]').astype(int);xlabel='Seconds since first selected UTC observation'
    else: raise ValueError('x_axis must be time, seconds or space')
    overlay_x=x
    grid=times
    if x_axis!='space':
        grid=np.arange(times[0],times[-1]+np.timedelta64(1,'s'),np.timedelta64(1,'s'))
        positions=(times-grid[0]).astype('timedelta64[s]').astype(int)
        x=grid if x_axis=='time' else (grid-grid[0]).astype('timedelta64[s]').astype(int)
    fig,ax=_axes(fig,ax,(10,4))
    norm=colors.LogNorm(vmin=1e-10 if vmin is None else vmin,vmax=1e2 if vmax is None else vmax)
    for j,probe in enumerate(('CDP','2DS','2DP')):
        data=np.array([r[j] for r,info in results]).T
        coverage=np.array([info[probe]['coverage'] for r,info in results]).T
        data=np.ma.masked_where((coverage<1)|(data<=0)|~np.isfinite(data),data)
        if x_axis!='space':
            expanded=np.ma.masked_all((data.shape[0],len(grid)))
            expanded[:,positions]=data
            data=expanded
        mesh=ax.pcolormesh(x,results[0][0][j+3][1],data,norm=norm,cmap=cmap or 'plasma',shading='nearest')
    if x_axis=='time': format_axis(ax,left,right,time_format)
    fig.colorbar(mesh,ax=ax,label='Complete-coverage density (cm⁻³ µm⁻¹)')
    ax.set_xlabel(xlabel);ax.set_ylabel(y_label or 'Particle diameter (µm)');ax.set_yscale('log')
    if second_var is not None:
        if second_var not in ka.fields: raise ValueError(f'Unknown aircraft overlay {second_var!r}')
        overlay=ax.twinx();overlay.plot(overlay_x,numeric(ka.fields[second_var])[ai],color='k',**kwargs)
        overlay.set_ylabel(get_label(second_var))
    ax.set_title(title or f'IOP {iop} · {left}–{right} UTC')
    if tighten: fig.tight_layout()
    return fig,ax


def parse_fig(fig,x,y):
    return plt.figure(figsize=(x,y)) if fig is None else fig


def parse_ax(ax):
    return plt.gca() if ax is None else ax
