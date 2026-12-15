import importlib
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
import numpy as np
from netCDF4 import Dataset
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from tests.common import OfflineTestCase
from tests.fixtures import write_aircraft,write_corrections,write_spectra
from uwagi.readers.read_ka import read_ka
from uwagi.utility.data_corr import nev_corr
from uwagi.utility.utc import read_time
from uwagi.utility.validity import read_numeric


class ExportTests(OfflineTestCase):
    def test_import_safe(self):
        modules=[]
        with patch('netCDF4.Dataset',side_effect=AssertionError('I/O on import')):
            for name in ('qc_scripts.nev_qual_flag_test','qc_scripts.nev_corr_output_netcdf'):
                module=importlib.import_module(name)
                importlib.reload(module)
                modules.append(module)
        # Restore imported aliases so this test cannot poison later writer calls.
        for module in modules:
            importlib.reload(module)

    def test_flagged_writer_validity_and_plot_series(self):
        from qc_scripts.nev_corr_output_netcdf import write_corrected
        from qc_scripts.nev_qual_flag_test import plot_flags
        times=np.datetime64('2017-01-19T16:57:49')+np.arange(4).astype('timedelta64[s]')
        ka=read_ka(write_aircraft(self.tmp/'20170119a.c1.nc',times,nevlwc=[1,1,np.nan,1],nevtwc=[2,2,2,1]))
        corr=write_corrections(self.tmp/'corr.csv',[[5,'total',165750,165750,-9999]])
        corrected={var:nev_corr(ka,5,var=var,file=corr,qc_flag=1) for var in ('lwc','twc','iwc')}
        path=self.tmp/'flags.nc';write_corrected(path,ka,corrected)
        with Dataset(path) as nc:
            np.testing.assert_array_equal(read_time(nc,path),times)
            np.testing.assert_allclose(read_numeric(nc['neviwc']),[1.05,np.nan,np.nan,0],rtol=1e-6,atol=1e-8,equal_nan=True)
            np.testing.assert_allclose(read_numeric(nc['iwcflag']),[1,2,np.nan,1],equal_nan=True)
            np.testing.assert_allclose(read_numeric(nc['nevtwc']),[2,2,2,1],equal_nan=True)
        # Distinct vectors ensure a mislabeled/swapped series cannot pass.
        distinct={'lwc':np.array([0,1,2,np.nan]),'twc':np.array([1,2,0,np.nan]),'iwc':np.array([2,0,1,np.nan])}
        other=self.tmp/'distinct.nc'
        write_corrected(other,ka,{key:(np.ones(4),flags) for key,flags in distinct.items()})
        fig,ax=plot_flags(other,output=self.tmp/'flags.png')
        for line,(key,flags) in zip(ax.lines,distinct.items()):
            self.assertEqual(line.get_label(),key.upper()+' quality flag')
            np.testing.assert_array_equal(line.get_xdata(),times)
            np.testing.assert_allclose(line.get_ydata(),flags,equal_nan=True)
        self.assertIn('UTC',ax.get_xlabel());self.assertTrue((self.tmp/'flags.png').is_file());plt.close(fig)
        proc=subprocess.run([sys.executable,'-B','-m','qc_scripts.nev_qual_flag_test',str(other),'--output',str(self.tmp/'cli.png')],capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stderr)

    def test_spectral_csv_and_hov_use_own_rows(self):
        from uwagi.utility import csv_out
        from uwagi.readers.read_sizedist import read_sd
        import pandas as pd
        plot=importlib.import_module('uwagi.plot.plot')
        t=np.datetime64('2017-01-08T02:45:10')+np.arange(5).astype('timedelta64[s]')
        ka=read_ka(write_aircraft(self.tmp/'a.nc',t,avlat=[40,41,42,43,44],avlon=[-116]*5))
        st=t[[1,2,4]]
        sd=read_sd(write_spectra(self.tmp/'s.nc',st,bins=(10,20,30)))
        with patch.object(csv_out,'read_ka',return_value=ka),patch.object(csv_out,'read_sd',return_value=sd):
            path=csv_out.sd_time_csv(1,start=24510,end=24515,outdir=self.tmp)
        frame=pd.read_csv(path)
        self.assertEqual(frame['Time (UTC)'].tolist(),[str(v)+'Z' for v in st])
        self.assertEqual(frame['Latitude'].tolist(),[41,42,44])
        self.assertEqual(frame['Seconds since start'].tolist(),[0,1,3])
        with patch.object(plot,'read_ka',return_value=ka),patch.object(plot,'read_sd',return_value=sd):
            fig,ax=plot.plot_sd_hov(1,start=24510,end=24515,x_axis='time',second_var='lat')
            np.testing.assert_array_equal(fig.axes[-1].lines[0].get_xdata(),st)
            np.testing.assert_array_equal(fig.axes[-1].lines[0].get_ydata(),[41,42,44]);plt.close(fig)
