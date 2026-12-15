"""Write a new local corrected file from explicit inputs; no I/O on import."""
import argparse
from pathlib import Path
import numpy as np
from netCDF4 import Dataset

from uwagi.utility.utc import object_times,axis_counts,align_seconds
from uwagi.utility.validity import numeric
from uwagi.utility.data_corr import nev_corr
from uwagi.utility.spectra import threshold_concentration
from uwagi.readers.read_ka import read_ka
from uwagi.readers.read_sizedist import read_sd


def write_corrected(output,aircraft,corrected,*,concentrations=None):
    """Isolated writer: corrected maps lwc/twc/iwc to (values, flags).

    Creates a new file only. NaN values and flags become netCDF fill masks;
    suspect finite parent values and their flag 2 are retained. UTC uses a CF
    origin rather than an ambiguous clock-only field. No archived file is edited.
    """
    times=object_times(aircraft);axis_counts(times,reject_duplicates=True)
    output=Path(output)
    if output.exists(): raise ValueError(f'Refusing to overwrite existing output: {output}')
    arrays={}
    for key in ('lwc','twc','iwc'):
        values,flags=map(numeric,corrected[key])
        if values.shape != times.shape or flags.shape != times.shape:
            raise ValueError(f'{key}: values/flags must match the full aircraft time axis')
        if np.any(np.isfinite(flags)&~np.isin(flags,[0,1,2])):
            raise ValueError(f'{key}: unknown quality flag')
        arrays[key]=(values,flags)
    output.parent.mkdir(parents=True,exist_ok=True)
    with Dataset(output,'w',format='NETCDF4',clobber=False) as nc:
        nc.Title='Locally processed Nevzorov water content; raw-data replay requires scientific review'
        nc.OriginalFile=Path(getattr(aircraft,'filename','local-aircraft')).name
        nc.Conventions='CF-1.8'
        nc.createDimension('time',len(times))
        def write(name,values,units='',dtype='f8',description=''):
            variable=nc.createVariable(name,dtype,('time',),fill_value=-9999)
            variable.units=units
            variable.long_name=description or name
            data=numeric(values)
            valid=np.isfinite(data)
            variable[:]=np.ma.array(np.where(valid,data,-9999).astype(dtype),mask=~valid)
            return variable
        seconds=(times-np.datetime64('1970-01-01T00:00:00')).astype('timedelta64[s]').astype(float)
        seconds[np.isnat(times)]=np.nan
        write('time',seconds,'seconds since 1970-01-01 00:00:00 UTC',description='UTC time')
        for field,units in (('lat','degrees_north'),('lon','degrees_east')):
            write(field,aircraft.fields[field],units)
        write('cdplwc',aircraft.fields['cdp_lwc'],'g m-3')
        for key,(values,flags) in arrays.items():
            write('nev'+key,values,'g m-3')
            variable=write(key+'flag',flags,dtype='i4',description=f'{key.upper()} quality: 0 raw, 1 evaluated, 2 suspect')
            variable.flag_values=np.array([0,1,2],dtype='i4')
            variable.flag_meanings='raw evaluated suspect'
        for threshold in (50,100):
            values=(concentrations or {}).get(threshold,np.full(len(times),np.nan))
            if np.shape(values) != times.shape: raise ValueError('Concentrations must match aircraft timestamps')
            write(f'conc2ds{threshold}',values,'cm-3',description=f'Complete native 2D-S bins with lower edge > {threshold} um')
        nc.spectra_status='not supplied; concentrations missing' if concentrations is None else 'exact UTC-second alignment; incomplete concentrations missing'
    return output


def run(*,iop,aircraft_path,correction_csv,output,spectra_path=None):
    for path in (aircraft_path,correction_csv):
        if not Path(path).is_file(): raise ValueError(f'Required local input missing: {path}')
    ka=read_ka(aircraft_path)
    corrected={key:nev_corr(ka=ka,iop=iop,var=key,file=correction_csv,qc_flag=1) for key in ('lwc','twc','iwc')}
    concentrations=None
    if spectra_path is not None:
        sd=read_sd(spectra_path);a=object_times(ka)
        ai,si,_=align_seconds(a,object_times(sd),np.ones(len(a),dtype=bool))
        concentrations={}
        for threshold in (50,100):
            values=np.full(len(a),np.nan)
            values[ai]=threshold_concentration(sd,threshold)[si]
            concentrations[threshold]=values
    return write_corrected(output,ka,corrected,concentrations=concentrations)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--iop',type=int,required=True);p.add_argument('--aircraft',type=Path,required=True)
    p.add_argument('--corrections',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--spectra',type=Path)
    a=p.parse_args(argv)
    try: result=run(iop=a.iop,aircraft_path=a.aircraft,correction_csv=a.corrections,output=a.output,spectra_path=a.spectra)
    except (ValueError,OSError) as exc: p.error(str(exc))
    print(f'Saved {result}')


if __name__=='__main__': main()
