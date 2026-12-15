# UWAgI

**Project status.** UWAgI contains historical research tools for the 2017 SNOWIE campaign. The scripts read and plot University of Wyoming King Air and seeding aircraft observations, process particle size spectra, and support manual quality control of Nevzorov water content.

**Published data.** Jeffrey R. French and Dalton Behringer (2021). [UW King Air Manually Corrected Nevzorov Liquid/Total/Ice Water Content](https://doi.org/10.26023/2QRK-XSBA-RS0P), version 1.0, NSF NCAR Earth Observing Laboratory. See the [dataset guide](corrected_nevzorov/SNOWIE_CORRECTED_NEVZOROV_README.pdf) for variables, missing values, and quality flags.

**Analysis limits.** The legacy plume routines use manually identified time windows for intensive observation periods (IOPs) 5 and 8. They do not process radar volumes or automatically detect plumes. Filename, call and indexing errors are repaired and covered by synthetic tests. The IOP 5 leg 5 signed-distance selection also matches the published corrected flight. Real raw-aircraft/spectra/correction-table replay and scientific interpretation remain unverified. For IOP 8, leg 5 (22:07:55-22:18:10 UTC), the recorded start of plume A is 23:13:18 UTC, after its end at 22:13:30 UTC. The selector explicitly rejects plume A, its complete union, and dependent outside comparisons; plume B can be selected separately. Treat that interval and comparisons that depend on it as unsupported pending review of the original annotations.

## Data access

   - [UW King Air 1-second aircraft data](http://flights.uwyo.edu/projects/snowie17/order_1hz.shtml)
   - [UW King Air Size Spectra data](https://doi.org/10.5065/D6GT5KXK)
   - [UW King Air Manually Corrected Nevzorov data](https://doi.org/10.26023/2QRK-XSBA-RS0P)
   - [SNOWIE '17 dataset master list](https://data.eol.ucar.edu/master_lists/generated/snowie/)

## Offline example: published corrected LWC

Tested with Python 3.12.14, NumPy 2.3.5, pandas 2.2.3, matplotlib 3.11.2, and netCDF4 1.7.5.1.post1. Exact dependency versions are in [requirements.txt](requirements.txt). From the repository root, set up an environment once:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Then run this command, including on a headless machine with network access disabled:

```sh
python -m examples.corrected_lwc
```

It reads the checked-in corrected IOP 5 flight directly and writes `output/corrected_lwc/comparison.png` and `output/corrected_lwc/summary.json`. It does not run `nev_corr`, fetch working tables, or use the legacy demo's local paths. Use `--input` and `--output-dir` to specify other local locations; a missing input or required variable is an error.

The reference input SHA-256 is `512067586d4db6ddf32c5152a159d26dc7a8a3dc6b39a05f0082c4b381363e45`. It has 12,125 distinct consecutive UTC seconds from 2017-01-19 15:14:58 to 18:37:02, inclusive. All 12,125 CDP values are independently valid, including 6,305 measured zeros. There are 8,251 evaluated, valid Nevzorov observations and 8,251 valid instrument pairs. LWC flags comprise 2,197 raw, 8,251 evaluated, zero suspect, and 1,677 missing values. Flag 1 means evaluated, with correction applied when needed; flag 2 may retain a numerical value but is excluded from this comparison. The JSON records counts, exclusions, timestamps and the input checksum.

![Published IOP 5 CDP and evaluated Nevzorov LWC comparison](docs/images/iop5-lwc.png)

Only paired, finite observations with `lwcflag == 1` are plotted; excluded or absent seconds leave gaps. Measured zeros and finite negative noise are retained. CDP informed the manual Nevzorov baseline adjustments, so this plot illustrates the published data and does not establish independent validation. The joint dataset citation and guide above apply.

Run the offline regression suite with `python -B -m unittest discover -s tests -v`. Synthetic fixtures test software behavior and are never substituted into the published example.

## Numerical QC and local exports

The regression suite checks shared UTC windows, masked channels, represented bin widths, parent validity and quality flags using synthetic files. These results establish software behavior; raw research-data replay still requires the original aircraft/spectra inputs and an approved correction table.

- `plot_ts` and CSV exports require a leg **or** complete explicit `[start, end)` interval. Clock strings such as `"024511"`, integer `24511`, and dated UTC timestamps are supported. Midnight clocks require verified date rollover. Missing boundaries do not require an exact sampled endpoint; empty or ambiguous requests are errors. Aircraft and spectra use their own time metadata.
- `read_sd` retains measured zeros, uses each cell's available 2D-S channels, and records single-channel/missing-channel counts in `sd.diagnostics`. Geometry must include explicit micrometre units, increasing non-overlapping edges, valid midpoints and positive widths. Incompatible or absent geometry metadata is an error; validate it against the source before making any metadata conversion.
- `sd_corr(sd, start, end, 0)` returns the same six-array tuple: three densities and three `[minimum, midpoint, maximum]` bin arrays. Mode `1` selects one exact second. Add `return_info=True` for `(six_arrays, diagnostics)` with observed integrals, represented widths, coverage and valid sample counts. The historical 30-bin 2D-S grouping is retained when at least 99 native bins are present; smaller geometries retain their native bins, or use explicit `target_2ds=(lower_edges, upper_edges)`. All native CDP and 2D-P bins, including the previously omitted first 2D-P bin, are retained. Callers now size arrays from the returned geometry.
- A density is an observed-width mean. Integrate using its **represented width**, or use the reported observed integral. Multiplying a partially covered density by the full bin width would extrapolate missing observations. Interval averages pool observed sample/bin widths; coverage includes missing samples. CSVs include these diagnostics and return the written `Path` (the legacy return was `None`). Spectral time CSVs label probe identities and align aircraft coordinates by UTC. The spectral heatmap displays complete-coverage positive cells on a log scale; `second_var` overlays the named raw aircraft field without an implicit correction-table lookup.
- `nev_corr` excludes invalid and suspect parent inputs before the 5% liquid adjustment, total ≥ liquid constraint and derived ice. Valid equal parents can still give zero ice. `qc_flag=1` returns `(values, flags)` with 0 raw, 1 evaluated, 2 suspect and NaN missing. Suspect parent values can remain numerical with flag 2, but cannot supply valid derived ice. `test_flag=1` applies manual table offsets/rejections while skipping the 5% adjustment and total constraint. Table windows include both endpoints; malformed rows identify the IOP and leg.

Create a new local output file (an existing output is never overwritten):

```sh
python -m qc_scripts.nev_corr_output_netcdf --iop 5 \
  --aircraft inputs/20170119a.c1.nc --spectra inputs/20170119a.SD.cdf \
  --corrections inputs/approved_corrections.csv --output output/local-nevcorr.nc
python -m qc_scripts.nev_qual_flag_test output/local-nevcorr.nc --output output/quality-flags.png
```

The writer and flag viewer perform no I/O on import. The writer preserves missing-value masks and stores CF UTC seconds. If `--spectra` is omitted, it explicitly marks the concentration fields as unavailable. Concentration exports use complete native 2D-S bins above the stated lower-edge threshold; they are not a regenerated published product. Archived observations and the dataset guide remain unchanged.

## Function index

### 1. Plotting Functions ([`uwagi.plot`](https://github.com/daltonbehringer/UWAgI/tree/master/uwagi/plot))

   - [`plot.py`](https://github.com/daltonbehringer/UWAgI/blob/master/uwagi/plot/plot.py)
      - `plot_ts` -> plots time series of given var (refer to `utility/var_labels.py` for list of vars)
      - `plot_sd` -> plots QC'ed size distribution
      - `plot_sd_hov` -> plots QC'ed size dist over time or space

### 2. Data Ingest ([`uwagi.readers`](https://github.com/daltonbehringer/UWAgI/tree/master/uwagi/readers))

   - [`read_ka.py`](https://github.com/daltonbehringer/UWAgI/blob/master/uwagi/readers/read_ka.py) -> reads NetCDF files from the UWKA
   - [`read_seeder.py`](https://github.com/daltonbehringer/UWAgI/blob/master/uwagi/readers/read_seeder.py) -> reads csv files from the seeder aircraft
   - [`read_sizedist.py`](https://github.com/daltonbehringer/UWAgI/blob/master/uwagi/readers/read_sizedist.py) -> reads NetCDF files containing size distribution info from OAPs
   - [`read_2DP.py`](https://github.com/daltonbehringer/UWAgI/blob/master/uwagi/readers/read_2DP.py) -> reads raw files from the 2DP probe
   - [`read_2DS.py`](https://github.com/daltonbehringer/UWAgI/blob/master/uwagi/readers/read_2DS.py) -> reads raw files from the 2DS probe

### 3. QC and other utilities ([`uwagi.utility`](https://github.com/daltonbehringer/UWAgI/tree/master/uwagi/utility))

   - [`csv_out.py`](https://github.com/daltonbehringer/UWAgI/blob/master/uwagi/utility/csv_out.py)
      - `sd_to_csv` -> returns time-averaged size distribution in CSV format
      - `sd_time_csv` -> returns time-series size distribution in CSV format
      - `ts_to_csv` -> returns time-series of relevant UWKA vars in CSV format
   - [`data_corr.py`](https://github.com/daltonbehringer/UWAgI/blob/master/uwagi/utility/data_corr.py)
      - `sd_corr` -> rebins and returns size distribution info from the CDP, 2DS, and 2DP probes
      - `nev_corr` -> performs corrections for liquid, ice, and total water content from the Nevzorov probe
   - [`distance.py`](https://github.com/daltonbehringer/UWAgI/blob/master/uwagi/utility/distance.py)
      - `dist` -> calculates and returns distance from the Packer John DOW
      - `ac_dist` -> calculates and returns distance between seeder AC and UWKA
   - [`iop.py`](https://github.com/daltonbehringer/UWAgI/blob/master/uwagi/utility/iop.py)
      - `get_times` -> returns file names and IOP/leg dates and times for functions that plot or gather data based on IOP and leg number
   - [`plume.py`](uwagi/utility/plume.py) -> historical manual windows for IOPs 5 and 8; real-data replay remains unverified.
      - `get_plume(5, 5)` -> a 1-D Boolean mask on the **full aircraft time axis**, including both annotated plume seconds, confined to the half-open leg `[start, end)`.
      - `get_out_plume(5, 5, 4.5)` -> the same mask shape and dtype, for non-plume samples with `0 < signed distance − historical reference ≤ 4.5 km`. This does not establish a downwind or uncontaminated control.
      - Apply either mask exactly once: `ka.fields["time"][mask]`. Optional `aircraft=ka` avoids loading; `indir=` accepts either directory spelling; `return_info=True` returns `(mask, status_and_reason)`. These masks replace the inconsistent legacy tuple/integer indices. Named intervals and unions share one annotation source. A documented no-plume leg returns an empty mask and reason; unsupported annotations raise an error.
   - [`plume_stats_scripts/get_plume_stats.py`](plume_stats_scripts/get_plume_stats.py) -> import-safe whole-leg, inside or outside statistics with exact UTC-second aircraft/spectra alignment, explicit local corrections, and JSON counts, exclusions and selected times. Synthetic file tests cover all three modes, missing concentrations and an empty group; they do not establish scientific validity.

For an actual analysis, supply the appropriate local raw inputs explicitly (none are downloaded or replaced with synthetic data):

```sh
python -m plume_stats_scripts.get_plume_stats --iop 5 --leg 5 --mode inside \
  --aircraft inputs/20170119a.c1.nc --spectra inputs/20170119a.SD.cdf \
  --corrections inputs/approved_corrections.csv --output output/inside.json
```

Use `--mode whole` or `--mode outside --distance-km 4.5` for the other groups. Liquid requires finite CDP concentration ≥5 cm⁻³. Ice requires finite concentrations from both ice probes and at least one ≥0.001 cm⁻³; incomplete 2D-S bin coverage cannot supply a complete concentration. Total requires both conditions. Empty groups have null statistics, not measured zeros. Duplicate UTC seconds are rejected; absent seconds are neither interpolated nor shifted.

### 4. QC Scripts ([`qc_scripts`](qc_scripts/))

The scripts in the root `qc_scripts/` directory support manual review of Nevzorov liquid, total, and ice water content. `uwagi.utility.data_corr.nev_corr()` applies time-window corrections to aircraft observations using a working correction table. These tables are correction inputs, separate from the published corrected observations cited above.

Without `file=`, `nev_corr()` looks up a Google Sheets CSV export for the requested IOP. This requires network access and access to that export; working-table access and permission to redistribute the table must be confirmed with its owner. A historical source-code reference alone does not establish either permission.

An approved local correction CSV can instead be supplied as `nev_corr(ka, iop, var="lwc", file="/path/to/approved_corrections.csv")`. This bypasses the sheet lookup. Use the correction table for that IOP in the schema expected by the parser. The statistics entry point requires an explicit local correction CSV. Other legacy callers may still use the default lookup; pass `file=` at those call sites to use local corrections.
