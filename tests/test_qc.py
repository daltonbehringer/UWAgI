import importlib
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pandas as pd
from netCDF4 import Dataset
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from tests.common import OfflineTestCase
from tests.fixtures import write_aircraft, write_spectra, write_corrections
from uwagi.readers.read_ka import read_ka
from uwagi.readers.read_sizedist import read_sd
from uwagi.utility.data_corr import sd_corr, nev_corr
from uwagi.utility.utc import hhmmss

RTOL, ATOL = 1e-6, 1e-8


class ChannelTests(OfflineTestCase):
    def test_masked_cells_concentrations_zero_and_midpoints(self):
        times=np.datetime64('2017-01-08T02:45:10')+np.arange(4).astype('timedelta64[s]')
        h=np.array([0,4,-9999,-9999.]); v=np.array([2,-9999,6,-9999.])
        path=write_spectra(self.tmp/'spectra.nc',times,
            size_dist_2DS_H=np.column_stack([h,h]), size_dist_2DS_V=np.column_stack([v,v]),
            total_conc_2DS_H=h,total_conc_2DS_V=v)
        sd=read_sd(path)
        expected=[1,4,6,np.nan]
        np.testing.assert_allclose(sd.dist_2DS[:,0],expected,rtol=RTOL,atol=ATOL,equal_nan=True)
        np.testing.assert_allclose(sd.conc_2DS,expected,rtol=RTOL,atol=ATOL,equal_nan=True)
        self.assertEqual(sd.diagnostics['2DS_size_dist']['one_valid'],4)
        self.assertEqual(sd.diagnostics['2DS_concentration']['one_valid'],2)
        for probe in ('CDP','2DS','2DP','CIP'):
            np.testing.assert_array_equal(sd.fields['bin_mid_'+probe],[5,20])
        path=write_spectra(self.tmp/'zeros.nc',times,size_dist_2DS_H=np.zeros((4,2)),
                          size_dist_2DS_V=np.zeros((4,2)),total_conc_2DS_H=np.zeros(4),total_conc_2DS_V=np.zeros(4))
        sd=read_sd(path)
        np.testing.assert_array_equal(sd.dist_2DS,np.zeros((4,2)))
        np.testing.assert_array_equal(sd.conc_2DS,np.zeros(4))

    def test_absent_channels_and_units(self):
        times=np.array(['2017-01-08T02:45:11'],dtype='datetime64[s]')
        for absent, expected in [(('size_dist_2DS_H','total_conc_2DS_H'),1.),
            (('size_dist_2DS_H','total_conc_2DS_H','size_dist_2DS_V','total_conc_2DS_V'),np.nan)]:
            path=write_spectra(self.tmp/'absent.nc',times,absent=absent)
            sd=read_sd(path)
            np.testing.assert_allclose(sd.dist_2DS,[[expected,expected]],equal_nan=True)
            np.testing.assert_allclose(sd.conc_2DS,[expected],equal_nan=True)
        with Dataset(path,'a') as nc: nc.variables['bin_min_2DS'].units='seconds'
        with self.assertRaisesRegex(ValueError,'units'):
            read_sd(path)


class SpectraTests(OfflineTestCase):
    def fixture(self, values):
        values=np.array(values,dtype=float)
        times=np.datetime64('2017-01-08T02:45:10')+np.arange(len(values)).astype('timedelta64[s]')
        return read_sd(write_spectra(self.tmp/'sd.nc',times, size_dist_2DS_H=values,size_dist_2DS_V=values,
                      size_dist_CDP=values,size_dist_2DP=values)),times

    def test_production_rebin_conservation_missing_zero_and_partial_overlap(self):
        cases=[([2,4],100.,30.,1.,100/30),([2,np.nan],20.,10.,1/3,2.),
               ([2,0],20.,30.,1.,20/30),([np.nan,np.nan],np.nan,0.,0.,np.nan)]
        for values,integral,width,coverage,density in cases:
            with self.subTest(values=values):
                sd,t=self.fixture([values])
                result,info=sd_corr(sd,t[0],t[0],1,target_2ds=([0],[30]),return_info=True)
                np.testing.assert_allclose(result[1],[density],rtol=RTOL,atol=ATOL,equal_nan=True)
                d=info['2DS']
                for key,expected in [('observed_integral',integral),('represented_width_um',width),('coverage',coverage)]:
                    np.testing.assert_allclose(d[key],[expected],rtol=RTOL,atol=ATOL,equal_nan=True)
        sd,t=self.fixture([[2,4]])
        result,info=sd_corr(sd,t[0],t[0],1,target_2ds=([5,20],[20,40]),return_info=True)
        np.testing.assert_allclose(info['2DS']['observed_integral'],[50,40],rtol=RTOL,atol=ATOL)
        np.testing.assert_allclose(info['2DS']['coverage'],[1,.5],rtol=RTOL,atol=ATOL)
        # Matching native geometry: no shared-edge double counting.
        result,info=sd_corr(sd,t[0],t[0],1,target_2ds=([0,10],[10,30]),return_info=True)
        np.testing.assert_allclose(result[1],[2,4],rtol=RTOL,atol=ATOL)
        self.assertAlmostEqual(float(np.sum(info['2DS']['observed_integral'])),100.)

    def test_single_average_zeros_no_mutation_and_invalid_geometry(self):
        sd,t=self.fixture([[0,0],[2,4],[4,8]])
        before={p:getattr(sd,'dist_'+p).copy() for p in ('CDP','2DS','2DP')}
        result=sd_corr(sd,t[0],t[0],1)
        for row in result[:3]: np.testing.assert_array_equal(row,[0,0])
        result=sd_corr(sd,t[1],t[2]+np.timedelta64(1,'s'),0)
        for row in result[:3]: np.testing.assert_allclose(row,[3,6],rtol=RTOL,atol=ATOL)
        for p in before: np.testing.assert_array_equal(getattr(sd,'dist_'+p),before[p])
        sd.bin_dD_2DS[0]=0
        with self.assertRaisesRegex(ValueError,'width'): sd_corr(sd,t[0],t[0],1)

    def test_overlap_geometry_and_averaged_partial_coverage(self):
        sd,t=self.fixture([[2,np.nan],[2,4]])
        result,info=sd_corr(sd,t[0],t[-1]+np.timedelta64(1,'s'),0,
                            target_2ds=([0],[30]),return_info=True)
        # 120 observed particles across 40 sample-µm, over two samples.
        np.testing.assert_allclose(result[1],[3.],rtol=RTOL,atol=ATOL)
        np.testing.assert_allclose(info['2DS']['coverage'],[2/3],rtol=RTOL,atol=ATOL)
        np.testing.assert_allclose(info['2DS']['observed_integral'],[60.],rtol=RTOL,atol=ATOL)
        with self.assertRaisesRegex(ValueError,'overlapping'):
            sd_corr(sd,t[0],t[0],1,target_2ds=([0,5],[10,30]))
        sd.bin_min_2DS[:]=[10,0]
        with self.assertRaises(ValueError): sd_corr(sd,t[0],t[0],1)


class TimeSelectionTests(OfflineTestCase):
    def fixture(self, times=None):
        if times is None: times=np.datetime64('2017-01-08T02:45:10')+np.arange(5).astype('timedelta64[s]')
        data=np.array([100.,2.,4.,8.,100.])[:len(times)]
        ka=read_ka(write_aircraft(self.tmp/'ka.nc',times,cdplwc_NRB=data))
        sd=read_sd(write_spectra(self.tmp/'sd.nc',times,
                  size_dist_CDP=np.column_stack([data,data]),size_dist_2DS_H=np.column_stack([data,data]),
                  size_dist_2DS_V=np.column_stack([data,data]),size_dist_2DP=np.column_stack([data,data])))
        return ka,sd,times,data

    def test_csv_and_plot_exact_coordinates_clock_spelling_and_leg(self):
        from uwagi.utility import csv_out
        plot=importlib.import_module('uwagi.plot.plot')
        ka,sd,times,data=self.fixture()
        for start in ('024511',24511):
            with patch.object(csv_out,'read_sd',return_value=sd):
                path=csv_out.sd_to_csv(1,start=start,end=24514,outdir=self.tmp)
            frame=pd.read_csv(path)
            np.testing.assert_allclose(frame['size_dist (#/cm^3/um)'],14/3,rtol=RTOL,atol=ATOL)
            with patch.object(plot,'read_ka',return_value=ka):
                fig,ax=plot.plot_ts(''.join(['cdp','_lwc']),iop=1,start=start,end=24514)
            np.testing.assert_array_equal(ax.lines[0].get_xdata(),times[1:4])
            np.testing.assert_array_equal(ax.lines[0].get_ydata(),[2,4,8]);plt.close(fig)
        with patch.object(csv_out,'read_sd',return_value=sd):
            path=csv_out.sd_to_csv(1,leg=1,outdir=self.tmp)
        # Leg starts at 02:45:11, beyond file's last sample at 02:45:14.
        np.testing.assert_allclose(pd.read_csv(path)['size_dist (#/cm^3/um)'],28.5,rtol=RTOL,atol=ATOL)
        for args in ({},{'start':24511},{'start':24511,'end':24514,'leg':1},{'start':30000,'end':30001}):
            with patch.object(csv_out,'read_sd',return_value=sd),self.assertRaises(ValueError): csv_out.sd_to_csv(1,outdir=self.tmp,**args)
            with patch.object(plot,'read_ka',return_value=ka),self.assertRaises(ValueError): plot.plot_ts('cdp_lwc',iop=1,**args)

    def test_midnight_csv_and_plot(self):
        from uwagi.utility import csv_out
        plot=importlib.import_module('uwagi.plot.plot')
        times=np.datetime64('2017-01-22T23:59:58')+np.arange(5).astype('timedelta64[s]')
        ka,sd,times,data=self.fixture(times)
        with patch.object(csv_out,'read_sd',return_value=sd): path=csv_out.sd_to_csv(8,start=235959,end=2,outdir=self.tmp)
        np.testing.assert_allclose(pd.read_csv(path)['size_dist (#/cm^3/um)'],14/3,rtol=RTOL,atol=ATOL)
        with patch.object(plot,'read_ka',return_value=ka): fig,ax=plot.plot_ts('cdp_lwc',iop=8,start=235959,end=2)
        np.testing.assert_array_equal(ax.lines[0].get_xdata(),times[1:4]);plt.close(fig)


class WaterContentTests(OfflineTestCase):
    def ka(self,liquid,total,times=None):
        if times is None: times=np.datetime64('2017-01-19T16:57:49')+np.arange(len(liquid)).astype('timedelta64[s]')
        return SimpleNamespace(fields={'time':times,'HHMMSS':hhmmss(times),'nev_lwc':np.array(liquid,dtype=float),'nev_twc':np.array(total,dtype=float)})

    def test_valid_and_invalid_parents_both_qc_modes(self):
        ka=self.ka([1,2,1,np.nan,np.nan,1,1],[2,1,np.nan,2,np.nan,1,-9999])
        path=write_corrections(self.tmp/'corr.csv')
        expected={'lwc':[.95,2,1,np.nan,np.nan,1,1],
                  'twc':[2,2,np.nan,2,np.nan,1,np.nan],
                  'iwc':[1.05,0,np.nan,np.nan,np.nan,0,np.nan]}
        for qc in (0,1):
            for var,want in expected.items():
                result=nev_corr(ka,5,var=var,file=path,qc_flag=qc)
                actual=result[0] if qc else result
                np.testing.assert_array_equal(np.isnan(actual),np.isnan(want))
                np.testing.assert_allclose(actual,want,rtol=RTOL,atol=ATOL,equal_nan=True)
        np.testing.assert_array_equal(ka.fields['nev_lwc'],[1,2,1,np.nan,np.nan,1,1])

    def test_rejections_flags_inclusive_endpoints_and_test_mode(self):
        times=np.array(['2017-01-19T16:55:50','2017-01-19T16:57:49','2017-01-19T16:57:50','2017-01-19T16:57:51'],dtype='datetime64[s]')
        ka=self.ka([1]*4,[2]*4,times)
        path=write_corrections(self.tmp/'corr.csv',[[5,'liquid',165749,165750,-9999],[5,'total',165751,165751,-9999]])
        expected_flags={'lwc':[0,2,2,1],'twc':[0,1,1,2],'iwc':[0,2,2,2]}
        for test in (0,1):
            for var,flags in expected_flags.items():
                values,f=nev_corr(ka,5,var=var,file=path,qc_flag=1,test_flag=test)
                np.testing.assert_array_equal(f,flags)
                if var=='iwc':
                    self.assertTrue(np.isnan(values[1:]).all())
                    self.assertAlmostEqual(values[0],1 if test else 1.05)
                if var=='lwc': np.testing.assert_array_equal(values[1:3],[1,1])
                unflagged=nev_corr(ka,5,var=var,file=path,qc_flag=0,test_flag=test)
                self.assertTrue(np.isnan(unflagged[np.array(flags)==2]).all())
        equal=self.ka([1],[1]); path=write_corrections(self.tmp/'equal.csv')
        self.assertEqual(nev_corr(equal,5,var='iwc',file=path)[0],0.)

    def test_midnight_and_malformed_context(self):
        times=np.datetime64('2017-01-22T23:59:58')+np.arange(5).astype('timedelta64[s]')
        ka=self.ka([1]*5,[2]*5,times)
        path=write_corrections(self.tmp/'corr.csv',[[11,'total',235959,1,-9999]])
        value,flag=nev_corr(ka,8,var='iwc',file=path,qc_flag=1)
        np.testing.assert_array_equal(flag,[1,2,2,2,1])
        np.testing.assert_array_equal(np.isnan(value),[False,True,True,True,False])
        path=write_corrections(self.tmp/'bad.csv',[[11,'total',246001,1,0]])
        with self.assertRaisesRegex(ValueError,'IOP 8 leg 11'): nev_corr(ka,8,var='twc',file=path,qc_flag=1)
        path=write_corrections(self.tmp/'bad.csv',[[99,'total',235959,1,0]])
        with self.assertRaisesRegex(ValueError,'IOP 8.*leg 99'): nev_corr(ka,8,var='twc',file=path,qc_flag=1)

    def test_offsets_nonfinite_and_test_branch(self):
        ka=self.ka([1,1,np.inf],[2,np.inf,2])
        path=write_corrections(self.tmp/'offset.csv',[[5,'liquid',165749,165749,.2],
                                                   [5,'total',165749,165749,.5]])
        for test,expected in [(0,{'lwc':1.135,'twc':2.5,'iwc':1.365}),
                              (1,{'lwc':1.2,'twc':2.5,'iwc':1.3})]:
            for var,want in expected.items():
                value,flag=nev_corr(ka,5,var=var,file=path,test_flag=test,qc_flag=1)
                self.assertAlmostEqual(value[0],want)
                self.assertEqual(flag[0],1)
                if var=='iwc': self.assertTrue(np.isnan(value[1:]).all())
