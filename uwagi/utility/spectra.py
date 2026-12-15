"""Bin geometry and integration by represented diameter width (µm)."""
import numpy as np
from .validity import numeric

MICROMETRES = {'um', 'µm', 'μm', 'micron', 'microns', 'micrometer', 'micrometers', 'micrometre', 'micrometres'}


def geometry(lower, upper, *, widths=None, midpoints=None, units='um'):
    lower, upper = numeric(lower), numeric(upper)
    if str(units).strip().lower() not in MICROMETRES:
        raise ValueError(f'Bin units must be explicit micrometres (um), got {units!r}')
    if lower.ndim != 1 or upper.shape != lower.shape or not len(lower):
        raise ValueError('Bin edges must be nonempty one-dimensional arrays of equal length')
    width = upper-lower
    if not np.all(np.isfinite(lower) & np.isfinite(upper) & (width > 0)):
        raise ValueError('Bin edges must be finite with positive widths')
    if np.any(np.diff(lower) <= 0) or np.any(lower[1:] < upper[:-1]):
        raise ValueError('Bin edges must be increasing and non-overlapping')
    if widths is not None and (np.shape(widths) != width.shape or not np.allclose(numeric(widths),width,rtol=1e-6,atol=1e-8)):
        raise ValueError('Bin widths must be positive and agree with the edges')
    mid = (lower+upper)/2 if midpoints is None else numeric(midpoints)
    if mid.shape != lower.shape or not np.all(np.isfinite(mid) & (mid > lower) & (mid < upper)):
        raise ValueError('Bin midpoints must lie inside their edges')
    return lower, mid, upper


def rebin(values, lower, upper, target_lower, target_upper):
    """Valid-width density, observed integral, represented width and coverage.

    Each native bin contributes only its overlap with a target interval. A
    shared edge has zero width, so it is never counted twice. Partial coverage
    is reported; multiplying the returned density by the FULL target width
    would incorrectly extrapolate missing observations.
    """
    lower, _, upper = geometry(lower, upper)
    target_lower, _, target_upper = geometry(target_lower,target_upper)
    values = numeric(values)
    if values.shape[-1] != len(lower):
        raise ValueError('Spectral values do not match the bin geometry')
    overlap = np.maximum(0., np.minimum(target_upper[:,None],upper)-np.maximum(target_lower[:,None],lower))
    valid = np.isfinite(values)
    width = valid.astype(float) @ overlap.T
    integral = np.where(valid,values,0.) @ overlap.T
    density = np.divide(integral,width,out=np.full_like(integral,np.nan),where=width>0)
    integral = np.where(width>0,integral,np.nan)
    return density, {'observed_integral': integral, 'represented_width_um': width,
                     'coverage': width/(target_upper-target_lower)}


def native_geometry(sd, probe):
    return geometry(getattr(sd,'bin_min_'+probe),getattr(sd,'bin_max_'+probe),
                    widths=getattr(sd,'bin_dD_'+probe),midpoints=getattr(sd,'bin_mid_'+probe),
                    units=getattr(sd,'bin_units',{}).get(probe,'um'))


def corrected_spectra(sd,start_time,end_time,t_flag,*,target_2ds=None,return_info=False):
    """Six legacy arrays; optional ``(arrays, diagnostics)`` includes coverage.

    t_flag=1 selects one exact UTC second, t_flag=0 pools an interval's observed
    sample/bin widths. Native CDP/2D-P bins (including zeros) are retained.
    The historical 30-bin 2D-S grouping is retained when its 99 input bins are
    present; smaller geometries retain native bins unless a target is supplied.
    No source arrays are modified. Missing observations never supply width.
    """
    from .utc import object_times, request_bounds, interval_mask, axis_counts
    times=object_times(sd); axis_counts(times,reject_duplicates=True)
    if t_flag not in (0,1): raise ValueError('t_flag must be 0 (average) or 1 (single second)')
    if t_flag == 0:
        start,end=request_bounds(start=start_time,end=end_time,times=times)
        selected=interval_mask(times,start,end)
    else:
        start,_=request_bounds(start=start_time,end=start_time,times=times,allow_equal=True)
        selected=times==start
    if not selected.any(): raise ValueError('Requested spectral interval contains no observations')
    outputs=[]; bins=[]; info={'selected_seconds':int(selected.sum()),'times_utc':times[selected]}
    for probe in ('CDP','2DS','2DP'):
        lower,mid,upper=native_geometry(sd,probe)
        target=(lower,upper)
        if probe == '2DS':
            if target_2ds is not None: target=target_2ds
            elif len(lower) >= 99:
                first=np.r_[np.arange(5,15),np.arange(15,35,2),np.arange(35,59,4),np.arange(59,83,8),83]
                last=np.r_[np.arange(5,15),np.arange(16,36,2),np.arange(38,62,4),np.arange(66,90,8),98]
                target=(lower[first],upper[last])
        lo,mi,hi=geometry(*target)
        data=numeric(getattr(sd,'dist_'+probe))
        if data.shape != (len(times),len(lower)): raise ValueError(f'{probe}: spectra/time/bin shape mismatch')
        density,detail=rebin(data[selected],lower,upper,lo,hi)
        n=int(selected.sum())
        width=detail['represented_width_um'].sum(axis=0)/n
        integral=np.nansum(detail['observed_integral'],axis=0)/n
        averaged=np.divide(integral,width,out=np.full_like(integral,np.nan),where=width>0)
        info[probe]={'represented_width_um':width,'observed_integral':np.where(width>0,integral,np.nan),
                     'coverage':width/(hi-lo),'valid_samples':np.sum(np.isfinite(density),axis=0)}
        outputs.append(averaged);bins.append(np.array([lo,mi,hi]))
    result=tuple(outputs+bins)
    return (result,info) if return_info else result


def threshold_concentration(sd, minimum_size_um):
    """Complete native-bin concentration above a lower-edge threshold, cm^-3.

    A missing contributing bin yields NaN, rather than an extrapolated total.
    The threshold follows the historical strict lower-edge comparison.
    """
    if not np.isfinite(minimum_size_um) or minimum_size_um < 0:
        raise ValueError('Particle-size threshold must be finite and nonnegative')
    lower,_,upper=native_geometry(sd,'2DS')
    bins=lower>minimum_size_um
    if not bins.any(): raise ValueError('No 2D-S bins above the particle-size threshold')
    values=numeric(sd.dist_2DS)[:,bins]
    complete=np.all(np.isfinite(values),axis=1)
    total=np.sum(np.where(np.isfinite(values),values,0)*(upper-lower)[bins],axis=1)
    return np.where(complete,total,np.nan)
