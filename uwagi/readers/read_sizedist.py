"""Detached spectra, metadata-aware missingness, and per-cell 2D-S channels."""
from types import SimpleNamespace
import numpy as np
from netCDF4 import Dataset

from ..utility.utc import read_time, hhmmss
from ..utility.validity import read_numeric
from ..utility.spectra import geometry


def combine_channels(horizontal, vertical):
    """Average available channels; a measured zero is a valid observation."""
    h,v=np.asarray(horizontal,dtype=float),np.asarray(vertical,dtype=float)
    if h.shape != v.shape: raise ValueError('2D-S channel shapes differ')
    valid_h,valid_v=np.isfinite(h),np.isfinite(v)
    count=valid_h.astype(int)+valid_v.astype(int)
    result=np.divide(np.where(valid_h,h,0)+np.where(valid_v,v,0),count,
                     out=np.full(h.shape,np.nan),where=count>0)
    return result, {'both_valid':int((count==2).sum()),'one_valid':int((count==1).sum()),
                    'neither_valid':int((count==0).sum())}


def read_sd(filename):
    """Read bins in µm and differential concentrations in cm⁻³ µm⁻¹.

    Missing/invalid cells become NaN; zeros remain zero. Geometry metadata must
    state micrometres. ``utc_time``/``fields['time']`` use the file's own metadata;
    ``time`` retains legacy HHMMSS values (NaN for a missing timestamp).
    """
    sd=SimpleNamespace(filename=str(filename),fields={},diagnostics={},bin_units={})
    with Dataset(filename) as nc:
        sd.utc_time=read_time(nc,filename)
        clocks=hhmmss(sd.utc_time)
        sd.time=np.array([float(c) if c else np.nan for c in clocks])
        sd.fields['time']=sd.utc_time
        for probe in ('2DS','2DP','CIP','CDP'):
            for label in ('min','mid','max','dD'):
                name=f'bin_{label}_{probe}'
                if name not in nc.variables: raise ValueError(f'{filename}: missing required bin geometry {name}')
                variable=nc.variables[name]; unit=getattr(variable,'units','')
                # Validate every geometry field's units, including widths.
                from ..utility.spectra import MICROMETRES
                if unit.strip().lower() not in MICROMETRES:
                    raise ValueError(f'{filename}: {name} units must be micrometres, got {unit!r}')
                values=read_numeric(variable)
                setattr(sd,name,values);sd.fields[name]=values
            sd.bin_units[probe]='um'
            lower,_,upper=geometry(getattr(sd,'bin_min_'+probe),getattr(sd,'bin_max_'+probe),
                widths=getattr(sd,'bin_dD_'+probe),midpoints=getattr(sd,'bin_mid_'+probe))
            def read_or_missing(name,shape):
                if name not in nc.variables:
                    sd.diagnostics[name]='variable absent; no observations supplied'
                    return np.full(shape,np.nan)
                values=read_numeric(nc.variables[name])
                if values.shape != shape: raise ValueError(f'{filename}: {name} has incompatible shape {values.shape}')
                return values
            n=len(sd.utc_time); shape=(n,len(lower))
            if probe=='2DS':
                for suffix in ('H','V'):
                    setattr(sd,'dist_2DS_'+suffix,read_or_missing('size_dist_2DS_'+suffix,shape))
                    setattr(sd,'conc_2DS_'+suffix,read_or_missing('total_conc_2DS_'+suffix,(n,)))
                    sd.fields['size_dist_2DS_'+suffix]=getattr(sd,'dist_2DS_'+suffix)
                density,sd.diagnostics['2DS_size_dist']=combine_channels(sd.dist_2DS_H,sd.dist_2DS_V)
                concentration,sd.diagnostics['2DS_concentration']=combine_channels(sd.conc_2DS_H,sd.conc_2DS_V)
            else:
                density=read_or_missing('size_dist_'+probe,shape)
                concentration=read_or_missing('total_conc_'+probe,(n,))
            setattr(sd,'dist_'+probe,density);setattr(sd,'conc_'+probe,concentration)
            sd.fields['size_dist_'+probe]=density;sd.fields['conc_'+probe]=concentration
    return sd
