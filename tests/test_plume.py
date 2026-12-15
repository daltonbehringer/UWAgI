from datetime import datetime, timedelta
import importlib
import os
from types import SimpleNamespace
from unittest.mock import patch
import warnings

import numpy as np
from netCDF4 import Dataset

from examples.corrected_lwc import DEFAULT_INPUT
from tests.common import OfflineTestCase
from uwagi.utility import utc

with warnings.catch_warnings():
    warnings.simplefilter("ignore", SyntaxWarning)
    plume = importlib.import_module("uwagi.utility.plume")


def aircraft(start="2017-01-19T16:55:50", end="2017-01-19T17:07:51"):
    times = np.arange(np.datetime64(start), np.datetime64(end), np.timedelta64(1, "s"))
    clocks = np.array([str(t)[11:].replace(":", "") for t in times])
    return SimpleNamespace(fields={"time": times, "HHMMSS": clocks,
                                  "lat": np.full(len(times), 44.207692),
                                  "lon": np.linspace(-116.2, -115.8, len(times))})


class PlumeTests(OfflineTestCase):
    def test_public_positional_calls_and_directories(self):
        ka = aircraft()
        distances = np.arange(len(ka.fields["time"]), dtype=float) / 10
        for directory in (None, "synthetic", "synthetic/"):
            for name in ("get_plume", "get_out_plume"):
                with self.subTest(function=name, directory=directory):
                    with patch.object(plume, "read_ka", return_value=ka) as read, patch.object(plume, "dist", return_value=distances):
                        kwargs = {} if directory is None else {"indir": directory}
                        result = (plume.get_plume(5, 5, **kwargs) if name == "get_plume"
                                  else plume.get_out_plume(5, 5, 4.5, **kwargs))
                    read.assert_called_once_with(os.path.join(directory or "", "20170119a.c1.nc"))
                    self.assertEqual(result.dtype, np.dtype(bool))
                    self.assertEqual(result.shape, ka.fields["time"].shape)
                    expected = np.zeros(len(result), dtype=bool)
                    if name == "get_plume":
                        expected[119:134] = True
                    else:
                        expected[134:179] = True
                    np.testing.assert_array_equal(result, expected)

    def test_leg_and_union_coordinates(self):
        ka = aircraft()
        leg = utc.interval_mask(ka.fields["time"], *utc.leg_bounds(5, 5))
        self.assertEqual(int(leg.sum()), 718)
        self.assertFalse(leg[0]); self.assertFalse(leg[-1])
        ka = aircraft("2017-01-19T17:10:00", "2017-01-19T17:24:00")
        a = plume.get_plume(5, 6, plume="A", aircraft=ka)
        b = plume.get_plume(5, 6, plume="B", aircraft=ka)
        union = plume.get_plume(5, 6, aircraft=ka)
        self.assertEqual((int(a.sum()), int(b.sum()), int(union.sum())), (34, 11, 45))
        np.testing.assert_array_equal(union, a | b)
        selected = ka.fields["time"][union]
        self.assertEqual(str(selected[0]), "2017-01-19T17:17:28")
        self.assertEqual(str(selected[-1]), "2017-01-19T17:18:47")
        self.assertFalse(np.any(a & b))

    def test_no_plume_and_unresolved_annotation(self):
        ka = aircraft("2017-01-22T21:50:00", "2017-01-22T22:20:00")
        mask, info = plume.get_plume(8, 4, aircraft=ka, return_info=True)
        self.assertFalse(mask.any()); self.assertEqual(info["status"], "no_plume")
        self.assertTrue(info["reason"])
        for call in (lambda: plume.get_plume(8, 5, plume="A", aircraft=ka),
                     lambda: plume.get_plume(8, 5, aircraft=ka),
                     lambda: plume.get_out_plume(8, 5, 4.5, aircraft=ka)):
            with self.assertRaisesRegex(ValueError, "23:13:18.*22:13:30"):
                call()
        b = plume.get_plume(8, 5, plume="B", aircraft=ka)
        self.assertEqual(int(b.sum()), 10)

    def test_published_outside_reference(self):
        with Dataset(DEFAULT_INPUT) as nc:
            ka = SimpleNamespace(fields={"time": utc.read_time(nc, DEFAULT_INPUT),
                "lat": np.asarray(nc.variables["lat"][:], dtype=np.float64),
                "lon": np.asarray(nc.variables["lon"][:], dtype=np.float64)})
        outside = plume.get_out_plume(5, 5, 4.5, aircraft=ka)
        inside = plume.get_plume(5, 5, aircraft=ka)
        self.assertEqual(int(outside.sum()), 40)
        self.assertEqual(str(ka.fields["time"][outside][0]), "2017-01-19T16:58:04")
        self.assertEqual(str(ka.fields["time"][outside][-1]), "2017-01-19T16:58:43")
        self.assertFalse(np.any(inside & outside))
        distances = plume.dist(ka.fields["lat"], ka.fields["lon"])
        anchor = np.flatnonzero(ka.fields["time"] == np.datetime64("2017-01-19T16:58:03"))[0]
        next_row = np.flatnonzero(ka.fields["time"] == np.datetime64("2017-01-19T16:58:44"))[0]
        self.assertAlmostEqual(float(distances[next_row] - distances[anchor]), 4.50054, places=4)

    def test_distance_bounds_reversed_track_and_invalid_inputs(self):
        ka = aircraft()
        ka.fields = {key: value[[1, 118, 119, 133, 134, 135, -2]] for key, value in ka.fields.items()}
        with patch.object(plume, "dist", return_value=np.array([-2., 0., .5, 1., 5.5, 5.50054, 6.])):
            result = plume.get_out_plume(5, 5, 4.5, aircraft=ka)
            np.testing.assert_array_equal(result, [False, False, False, False, True, False, False])
        with patch.object(plume, "dist", return_value=np.array([5., 4., 3., 2., 1., 0., -1.])):
            result = plume.get_out_plume(5, 5, 2., aircraft=ka)
            np.testing.assert_array_equal(result, [False, True, False, False, False, False, False])
        for limit in [0, -1, np.nan, np.inf]:
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "finite positive"):
                plume.get_out_plume(5, 5, limit, aircraft=ka)
        ka.fields["lat"][3] = np.nan
        with self.assertRaisesRegex(ValueError, "reference.*coordinates"):
            plume.get_out_plume(5, 5, 4.5, aircraft=ka)
        ka = aircraft()
        ka.fields = {key: np.delete(value, 133) for key, value in ka.fields.items()}
        with self.assertRaisesRegex(ValueError, "reference.*16:58:03"):
            plume.get_out_plume(5, 5, 4.5, aircraft=ka)

    def test_invalid_selectors_and_every_annotation_classified(self):
        ka = aircraft()
        for kwargs in ({"iop": 5, "leg": 99}, {"iop": 5, "leg": 6, "plume": "Z"}, {"iop": 1, "leg": 1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                plume.get_plume(aircraft=ka, **kwargs)
        inventory = plume.annotation_inventory()
        self.assertEqual(len(inventory), 22)
        unsupported = [row for row in inventory if row["status"] == "unsupported"]
        self.assertEqual([(r["iop"], r["leg"], r["plume"]) for r in unsupported], [(8, 5, "A")])
        self.assertTrue(all(row["reason"] for row in inventory))


class AlignmentTests(OfflineTestCase):
    def test_exact_seconds_shift_gap_and_duplicates(self):
        base = np.datetime64("2017-01-19T17:00:00")
        a = base + np.arange(5).astype("timedelta64[s]")
        b = base + np.array([1, 2, 4, 5]).astype("timedelta64[s]")
        left, right, info = utc.align_seconds(a, b, np.ones(5, dtype=bool))
        np.testing.assert_array_equal(left, [1, 2, 4]); np.testing.assert_array_equal(right, [0, 1, 2])
        self.assertEqual(info["common_seconds"], 3)
        self.assertEqual(info["aircraft_unmatched_selected"], 2)
        self.assertEqual(info["spectra_unmatched_aircraft"], 1)
        self.assertEqual(info["spectra"]["missing_seconds"], 1)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            utc.align_seconds(a, np.append(b, b[-1]), np.ones(5, dtype=bool))

    def test_missing_boundaries_and_midnight(self):
        times = utc.decode_hhmmss([235959, 0, 1], "2017-01-22")
        start, end = utc.request_bounds(8, start=235958, end=2, times=times)
        np.testing.assert_array_equal(utc.interval_mask(times, start, end), [True, True, True])
        left, right, info = utc.align_seconds(times, times[1:], np.ones(3, dtype=bool))
        np.testing.assert_array_equal(left, [1, 2]); np.testing.assert_array_equal(right, [0, 1])
        self.assertEqual(info["common_seconds"], 2)
        missing_zero = times[[0, 2]]
        start, end = utc.request_bounds(8, start=0, end=2, times=missing_zero)
        np.testing.assert_array_equal(utc.interval_mask(missing_zero, start, end), [False, True])
