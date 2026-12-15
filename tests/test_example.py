import numpy as np
from netCDF4 import Dataset, default_fillvals

from examples.corrected_lwc import DEFAULT_INPUT, load_observations, summarize, plot_comparison
from tests.common import OfflineTestCase
from uwagi.utility.utc import decode_hhmmss, decode_time


class ExampleTests(OfflineTestCase):
    def test_published_reference_counts(self):
        times, data = load_observations(DEFAULT_INPUT)
        result, paired = summarize(DEFAULT_INPUT, times, data)
        expected = {
            "sha256": "512067586d4db6ddf32c5152a159d26dc7a8a3dc6b39a05f0082c4b381363e45",
            "start_utc": "2017-01-19T15:14:58Z", "end_utc": "2017-01-19T18:37:02Z",
            "rows": 12125, "distinct_seconds": 12125, "missing_seconds": 0,
            "duplicate_seconds": 0, "missing_timestamps": 0,
            "cdp_valid": 12125, "cdp_measured_zeros": 6305,
            "nev_evaluated_valid": 8251, "paired_seconds": 8251,
            "lwcflag": {"raw": 2197, "evaluated": 8251, "suspect": 0, "missing": 1677, "other": 0},
        }
        for key, value in expected.items():
            with self.subTest(check=key):
                self.assertEqual(result[key], value)
        self.assertEqual(int(paired.sum()), 8251)

    def synthetic_file(self):
        path = self.tmp / "20170119.synthetic.nc"
        with Dataset(path, "w") as nc:
            nc.createDimension("time", 7)
            time = nc.createVariable("time", "i4", ("time",))
            time.units = "UTC"
            time[:] = [24511, 24512, 24513, 24514, 24515, 24516, 24518]
            nc.createVariable("cdplwc", "f4", ("time",))[:] = [0, 1, 2, 3, -0.02, np.nan, 7]
            nc.createVariable("nevlwc", "f4", ("time",))[:] = [0, 1, 2, 3, -0.01, 6, default_fillvals["f4"]]
            nc.createVariable("lwcflag", "i4", ("time",))[:] = [1, 0, 2, default_fillvals["i4"], 1, 1, 1]
        return path

    def test_masks_flags_zero_and_negative_noise(self):
        path = self.synthetic_file()
        times, data = load_observations(path)
        result, paired = summarize(path, times, data)
        with Dataset(path) as nc:
            self.assertNotIn("_FillValue", nc.variables["nevlwc"].ncattrs())
        np.testing.assert_array_equal(paired, [True, False, False, False, True, False, False])
        self.assertTrue(np.isnan(data["nevlwc"][-1]))
        self.assertEqual(result["lwcflag"], {"raw": 1, "evaluated": 4, "suspect": 1, "missing": 1, "other": 0})
        self.assertEqual(result["cdp_valid"], 6)
        self.assertEqual(result["nev_evaluated_valid"], 3)
        self.assertEqual(result["paired_seconds"], 2)
        self.assertEqual(result["cdp_measured_zeros"], 1)
        self.assertEqual(result["missing_seconds"], 1)
        fig, ax = plot_comparison(times, data, paired, result)
        self.addCleanup(lambda: __import__("matplotlib.pyplot", fromlist=["close"]).close(fig))
        for line in ax.lines:
            self.assertEqual(len(line.get_xdata()), 8)
            values = line.get_ydata()
            self.assertEqual(values[0], 0)
            self.assertLess(values[4], 0)
            self.assertTrue(np.isnan(values[[1, 2, 3, 5, 6, 7]]).all())

    def test_clock_padding_midnight_and_invalid_fields(self):
        result = decode_hhmmss(["024511", 24512], "2017-01-08")
        np.testing.assert_array_equal(result, np.array(["2017-01-08T02:45:11", "2017-01-08T02:45:12"], dtype="datetime64[s]"))
        result = decode_hhmmss([235958, 235959, 0, 1], "2017-01-22")
        np.testing.assert_array_equal(result, np.arange(np.datetime64("2017-01-22T23:59:58"), np.datetime64("2017-01-23T00:00:02")))
        for invalid in [240000, 126000, 123460, -1, 123.5, "bad"]:
            with self.subTest(clock=invalid), self.assertRaisesRegex(ValueError, "Invalid HHMMSS"):
                decode_hhmmss([invalid], "2017-01-19")
        with self.assertRaisesRegex(ValueError, "Unverified backwards"):
            decode_hhmmss([231318, 221330], "2017-01-22")

    def test_cf_time_uses_own_origin_including_seconds(self):
        result = decode_time([0, 1, 2], units="seconds since 2017-01-19 00:00:30 +00:00")
        np.testing.assert_array_equal(result, np.array(["2017-01-19T00:00:30", "2017-01-19T00:00:31", "2017-01-19T00:00:32"], dtype="datetime64[s]"))

    def test_missing_input_or_variable_errors(self):
        with self.assertRaisesRegex(ValueError, "Input file not found.*no download"):
            load_observations(self.tmp / "absent.nc")
        path = self.tmp / "20170119.missing.nc"
        with Dataset(path, "w"):
            pass
        with self.assertRaisesRegex(ValueError, "required variables missing.*cdplwc"):
            load_observations(path)
