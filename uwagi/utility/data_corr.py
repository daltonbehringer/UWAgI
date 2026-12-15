'''Includes data corrections and for data from SNOWIE 2017'''

import numpy as np
import pandas as pd

def sd_corr(sd, start_time, end_time, t_flag, *, target_2ds=None, return_info=False):
    """Rebin without extrapolating missing widths; see ``spectra.corrected_spectra``."""
    from .spectra import corrected_spectra
    return corrected_spectra(sd, start_time, end_time, t_flag,
                             target_2ds=target_2ds, return_info=return_info)


def nev_corr(ka, iop, var=None, file=None, test_flag=0, qc_flag=0):
    """Apply manual offsets and validity-aware Nevzorov corrections, in g m^-3.

    Normal mode removes 5% of (total - liquid) from positive liquid when total
    exceeds liquid, then enforces total >= liquid for VALID parent pairs.
    test_flag=1 applies table offsets/rejections but skips those adjustments.
    qc_flag=0 returns values; qc_flag=1 returns (values, flags), with 0 raw,
    1 evaluated (corrected when needed), 2 suspect, NaN missing. Suspect parent
    values may be retained in flagged mode, but do not enter derived ice or
    cross-parent adjustments. Ice is missing if either parent is invalid.
    Supply file= for an approved local CSV, bypassing the historical lookup.
    """
    from .iop import get_times, LEG_NUMBERS
    from .utc import object_times, axis_counts, leg_bounds, interval_mask, request_bounds
    from .validity import numeric
    from netCDF4 import default_fillvals
    if var not in ('lwc', 'twc', 'iwc'):
        raise ValueError(f'Invalid water-content selector: {var!r}')
    if test_flag not in (0,1) or qc_flag not in (0,1):
        raise ValueError('test_flag and qc_flag must each be 0 or 1')
    get_times(iop=iop)
    times=object_times(ka); axis_counts(times,reject_duplicates=True)
    missing=(-9999.,default_fillvals['f4'],default_fillvals['f8'])
    liquid=numeric(ka.fields['nev_lwc'],missing_values=missing)
    total=numeric(ka.fields['nev_twc'],missing_values=missing)
    if liquid.shape != times.shape or total.shape != times.shape:
        raise ValueError(f'IOP {iop} leg unknown: water-content/time shapes differ')
    liquid[np.isnat(times)]=np.nan;total[np.isnat(times)]=np.nan
    evaluated=np.zeros(len(times),dtype=bool)
    for leg in LEG_NUMBERS[iop]:
        evaluated |= interval_mask(times,*leg_bounds(iop,leg))
    liquid_flag=np.where(np.isfinite(liquid),evaluated.astype(float),np.nan)
    total_flag=np.where(np.isfinite(total),evaluated.astype(float),np.nan)

    def _get_sheet(iop):
        if iop == 1:
            link = 'https://docs.google.com/spreadsheets/d/1c_OBUn973tWVQvMJB9QwACl9A3c3PvIfND45h2-FOGI/export?gid=0&format=csv'
        if iop == 2:
            link = 'https://docs.google.com/spreadsheets/d/1MN2lnpb6IQ_DOrM3SHnZYavGq2GsRnDx6kRQGzAcvbk/export?gid=0&format=csv'
        if iop == 3:
            link = 'https://docs.google.com/spreadsheets/d/1A1MQj0DHq7jFHjwt6JmjF_4padPwvFJMJ81ZBNs3ERM/export?gid=0&format=csv'
        if iop == 4:
            link = 'https://docs.google.com/spreadsheets/d/1QFxzhyLfFp0qMalODrILlS-EtIll6B3yuBSFMKHx6XM/export?gid=0&format=csv'
        if iop == 5:
            link = 'https://docs.google.com/spreadsheets/d/1V2CnGCfI-kMe5_nVQzW5Oo2pP9j1NW1mRMft97OvwSo/export?gid=0&format=csv'
        if iop == 6:
            link = 'https://docs.google.com/spreadsheets/d/1jBMiAZXulBUw7-YR_RQ_b7NpcPJgRbNk7_W_HkMU0Ow/export?gid=0&format=csv'
        if iop == 7:
            link = 'https://docs.google.com/spreadsheets/d/143vrgE9bgYGNeK7MTVYYT2anG-cmPJ9i004I7ZVu3Lk/export?gid=0&format=csv'
        if iop == 8:
            link = 'https://docs.google.com/spreadsheets/d/1hJkTQCO8T-gNalwH5T3n8mVBWADTijreLlbuT-99YaQ/export?gid=0&format=csv'
        if iop == 9:
            link = 'https://docs.google.com/spreadsheets/d/1zsLgYIEb0ZY0p2t1S262K-Joi8BWENbR5uOLfgfTn-A/export?gid=0&format=csv'
        if iop == 10:
            link = 'https://docs.google.com/spreadsheets/d/19Ah6nAxPK0TYdaKjp_N_jvSmHEVGDpuSJtiOVCjB3og/export?gid=0&format=csv'
        if iop == 11:
            link = 'https://docs.google.com/spreadsheets/d/1ym4VsjBhK9FmJ-Y6LoBNI4xj3ksOgWTE2VNvvyLn9l0/export?gid=0&format=csv'    
        if iop == 12:
            link = 'https://docs.google.com/spreadsheets/d/1HlWb4bUmejq4zO35M3pqbJIrvB8qYtv-YoN8kIagJdE/export?gid=0&format=csv'
        if iop == 13:
            link = 'https://docs.google.com/spreadsheets/d/1URz_ER6sLkZyGqgBzsWe0NA63siey0lup51416vntdo/export?gid=0&format=csv'
        if iop == 14:
            link = 'https://docs.google.com/spreadsheets/d/12U-Uwts6XkP-ZI9VPA3g9YL_IatNKVdxy9rTWR0q6bY/export?gid=0&format=csv'
        if iop == 15:
            link = 'https://docs.google.com/spreadsheets/d/1hPT0f3lUH6VCFOJmaQK1AZbhEUaeecAy_EhYX8b8MAs/export?gid=0&format=csv'
        if iop == 16:
            link = 'https://docs.google.com/spreadsheets/d/1Pwzk8kT33ZToDL-Ev4cGrxF2nSP_ppdj9pdeqoTtIG8/export?gid=0&format=csv'
        if iop == 17:
            link = 'https://docs.google.com/spreadsheets/d/1Xw_m-zufcrc2iFGh4WeVPAqvyH8n0w1QDaxpiOY5Ro0/export?gid=0&format=csv'
        if iop == 18:
            raise ValueError('NO RESEARCH FLIGHT FOR IOP18.')
        if iop == 19:
            link = 'https://docs.google.com/spreadsheets/d/13d28e22k8AqPIuoSpHheXl9J59I7qDmVFBFLrpuBMZg/export?gid=0&format=csv'
        if iop == 20:
            link = 'https://docs.google.com/spreadsheets/d/1Bojh1c4GX4T56r0GfvFZi3GjoEFQ35x2uC0awpexAI0/export?gid=0&format=csv'
        if iop == 21:
            link = 'https://docs.google.com/spreadsheets/d/1sosGH4buoWgme6Az-pPI9y__tiz41EGq3UxH2NgmaMg/export?gid=0&format=csv'
        if iop == 22:
            link = 'https://docs.google.com/spreadsheets/d/1IAFSjDjmoQt6RFa5jfyBBpMGaIoN00-dxzNGaSDZ1bY/export?gid=0&format=csv'
        if iop == 23:
            link = 'https://docs.google.com/spreadsheets/d/1aMpPHUTdk8NafWYV4RuyL__5C-zyMDmrEVE0v2V1hyc/export?gid=0&format=csv'
        if iop == 24:
            link = 'https://docs.google.com/spreadsheets/d/169qvLp8zQAY3B5lskxMDUW6FPsEw-RlDAFKllRH1pZU/export?gid=0&format=csv'

        df = pd.read_csv(link)

        return df

    df=pd.read_csv(file) if file is not None else _get_sheet(iop)
    import re
    numbers=sorted({int(m.group(1)) for c in df.columns if (m:=re.fullmatch(r'start_time(\d+)',c))})
    required={'leg','var_flag'} | {stem+str(n) for n in numbers for stem in ('start_time','end_time','correction')}
    if not numbers or set(df.columns) != required:
        raise ValueError(f'IOP {iop} leg unknown: expected leg, var_flag and complete start_timeN/end_timeN/correctionN columns')
    for row in df.to_dict('records'):
        leg=row['leg'];context=f'IOP {iop} leg {leg}'
        try:
            if not np.isfinite(float(leg)) or float(leg) != int(leg): raise ValueError('invalid leg number')
            leg=int(leg);context=f'IOP {iop} leg {leg}'
            begin,finish=leg_bounds(iop,leg)
            if row['var_flag'] not in ('liquid','total'): raise ValueError('var_flag must be liquid or total')
            values,flags=(liquid,liquid_flag) if row['var_flag']=='liquid' else (total,total_flag)
            # The historical leg supplies the date even if its boundaries are absent.
            context_times=np.array([begin,finish-np.timedelta64(1,'s')])
            for n in numbers:
                start,end,offset=(row[stem+str(n)] for stem in ('start_time','end_time','correction'))
                absent=[pd.isna(v) for v in (start,end,offset)]
                if all(absent): continue
                if any(absent): raise ValueError(f'incomplete correction window {n}')
                offset=float(offset)
                if not np.isfinite(offset): raise ValueError(f'nonfinite correction {n}')
                left,right=request_bounds(start=start,end=end,times=context_times,allow_equal=True)
                chosen=interval_mask(times,left,right,inclusive_end=True)
                if offset == -9999:
                    flags[chosen]=2
                    if not qc_flag: values[chosen]=np.nan
                else:
                    values[chosen]+=offset
        except (ValueError,TypeError,OverflowError) as exc:
            raise ValueError(f'{context}: malformed correction table: {exc}') from exc
    liquid[~np.isfinite(liquid)]=np.nan;total[~np.isfinite(total)]=np.nan
    liquid_flag[~np.isfinite(liquid) & (liquid_flag != 2)]=np.nan
    total_flag[~np.isfinite(total) & (total_flag != 2)]=np.nan
    valid_liquid=np.isfinite(liquid) & (liquid_flag != 2)
    valid_total=np.isfinite(total) & (total_flag != 2)
    both=valid_liquid & valid_total
    if not test_flag:
        adjust=both & (total>liquid) & (liquid>0)
        liquid[adjust]-=.05*(total[adjust]-liquid[adjust])
        constrain=both & (total<liquid)
        total[constrain]=liquid[constrain]
    ice=np.full(len(times),np.nan)
    ice[both]=total[both]-liquid[both]
    ice_flag=np.where(both,np.maximum(liquid_flag,total_flag),np.nan)
    ice_flag[(liquid_flag==2)|(total_flag==2)]=2
    values,flags={'lwc':(liquid,liquid_flag),'twc':(total,total_flag),'iwc':(ice,ice_flag)}[var]
    return (values,flags) if qc_flag else values
