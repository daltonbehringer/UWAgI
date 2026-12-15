import importlib
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
import numpy as np

from tests.common import OfflineTestCase
from tests.fixtures import write_aircraft, write_spectra, write_corrections
from uwagi.readers.read_ka import read_ka
from uwagi.readers.read_sizedist import read_sd
from uwagi.utility.utc import object_times


class StatisticsTests(OfflineTestCase):
    def fixture(self, date='2017-01-19', leg=5):
        # Irregular axes: no exact leg boundaries and different instrument starts.
        clocks = ['16:55:52','16:57:49','16:58:03','16:58:04','16:58:05','17:07:48']
        if leg == 4: clocks = ['21:58:00','21:58:01','21:58:02','21:58:03','21:58:04','21:58:05']
        times=np.array([date+'T'+c for c in clocks], dtype='datetime64[s]')
        ka=write_aircraft(self.tmp/'aircraft.nc', times, avlat=np.full(6,44.207692),
                         avlon=np.array([-116.1,-116.09,-116.08,-116.079,-116.078,-115.9]),
                         nevlwc=np.arange(1,7.), nevtwc=np.arange(1,7.)+1,
                         cdplwc_NRB=np.arange(1,7.)*2, cdpconc_NRB=[5,5,5,5,np.nan,5])
        # Remove first aircraft second, add unmatched spectra second at the end.
        st=np.append(times[1:], times[-1]+np.timedelta64(1,'s'))
        sd=write_spectra(self.tmp/'spectra.nc', st, bins=(110.,120.,140.),
                         total_conc_2DP=[.001,.001,.001,np.nan,.001,.001])
        correction=write_corrections(self.tmp/'correction.csv',leg=leg,
                         start=165551 if leg==5 else 215000,end=170748 if leg==5 else 220000)
        return ka, sd, correction, times, st

    def test_import_has_no_file_or_network_io(self):
        with patch('uwagi.read_ka', side_effect=AssertionError('read on import')):
            module=importlib.import_module('plume_stats_scripts.get_plume_stats')
            importlib.reload(module)
            self.assertTrue(callable(module.run))

    def test_real_entry_point_modes_and_metadata_alignment(self):
        from plume_stats_scripts.get_plume_stats import run
        ka,sd,corr,times,st=self.fixture()
        np.testing.assert_array_equal(object_times(read_ka(ka)),times)
        np.testing.assert_array_equal(object_times(read_sd(sd)),st)
        expected={'whole':([1,2,3,4,5],4,3.7,4,1.05),
                  'inside':([1,2],2,2.45,2,1.05),
                  'outside':([3,4],1,3.95,1,1.05)}
        for mode,(indices,lc,lmean,ic,imean) in expected.items():
            with self.subTest(mode=mode):
                output=self.tmp/(mode+'.json')
                r=run(iop=5,leg=5,mode=mode,aircraft_path=ka,spectra_path=sd,
                      correction_csv=corr,output=output,distance_km=4.5)
                self.assertTrue(output.is_file())
                self.assertEqual(r['matched_times_utc'],[str(t)+'Z' for t in times[indices]])
                self.assertEqual(r['statistics']['lwc']['count'],lc)
                self.assertAlmostEqual(r['statistics']['lwc']['mean'],lmean)
                self.assertEqual(r['statistics']['iwc']['count'],ic)
                self.assertAlmostEqual(r['statistics']['iwc']['mean'],imean)
                self.assertEqual(r['alignment']['common_seconds'],len(indices))
                self.assertEqual(r['alignment']['spectra_unmatched_aircraft'],1)
        self.assertEqual(r['statistics']['lwc']['excluded'],1)

    def test_empty_group_and_cli(self):
        from plume_stats_scripts.get_plume_stats import run
        ka,sd,corr,times,st=self.fixture('2017-01-22',4)
        r=run(iop=8,leg=4,mode='inside',aircraft_path=ka,spectra_path=sd,
              correction_csv=corr,output=self.tmp/'empty.json')
        self.assertEqual(r['selection']['status'],'no_plume')
        self.assertEqual(r['statistics']['lwc']['count'],0)
        self.assertIsNone(r['statistics']['lwc']['mean'])
        self.assertEqual(r['matched_times_utc'],[])
        # Inherits the OS network sandbox used to launch the suite.
        p=subprocess.run([sys.executable,'-B','-m','plume_stats_scripts.get_plume_stats',
            '--iop','8','--leg','4','--mode','outside','--aircraft',str(ka),'--spectra',str(sd),
            '--corrections',str(corr),'--output',str(self.tmp/'cli.json')], capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertTrue((self.tmp/'cli.json').is_file())

    def test_missing_and_low_concentrations_are_excluded(self):
        from netCDF4 import Dataset
        from plume_stats_scripts.get_plume_stats import run
        ka,sd,corr,times,st=self.fixture()
        with Dataset(sd,'a') as nc:
            # First matched row has missing 2D-S despite valid 2D-P.
            for name in ('size_dist_2DS_H','size_dist_2DS_V'):
                nc[name][0,:]=np.nan
                nc[name][1,:]=0.
            # Second has valid measured zero ice in both probes (below threshold).
            nc['total_conc_2DP'][1]=0.
        with Dataset(ka,'a') as nc: nc['cdpconc_NRB'][1]=4.9
        r=run(iop=5,leg=5,mode='whole',aircraft_path=ka,spectra_path=sd,
              correction_csv=corr,output=self.tmp/'thresholds.json')
        self.assertEqual(r['statistics']['iwc']['used_times_utc'],[str(times[i])+'Z' for i in [3,5]])
        self.assertEqual(r['statistics']['lwc']['used_times_utc'],[str(times[i])+'Z' for i in [2,3,5]])
        self.assertEqual(r['threshold_excluded'],{'liquid':2,'ice':3})
