"""Plot published corrected observations directly; no correction-table lookup."""

import argparse
import hashlib
import json
from pathlib import Path
from datetime import timezone

import numpy as np
from netCDF4 import Dataset

from uwagi.utility.utc import axis_counts, read_time, seconds_grid
from uwagi.utility.validity import read_numeric

DEFAULT_INPUT = Path(__file__).resolve().parents[1] / "corrected_nevzorov/20170119a.c1.nevcorr.nc"
CITATION = "Jeffrey R. French and Dalton Behringer (2021), version 1.0, NSF NCAR EOL, https://doi.org/10.26023/2QRK-XSBA-RS0P"


def load_observations(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"Input file not found: {path}. Supply a local corrected netCDF file with --input; no download is attempted.")
    with Dataset(path) as dataset:
        required = {"time", "cdplwc", "nevlwc", "lwcflag"}
        missing = sorted(required - dataset.variables.keys())
        if missing:
            raise ValueError(f"{path.name}: required variables missing: {', '.join(missing)}")
        times = read_time(dataset, path)
        data = {key: read_numeric(dataset.variables[key]) for key in required - {"time"}}
    if any(value.shape != times.shape for value in data.values()):
        raise ValueError("LWC variables must match the one-dimensional time axis")
    return times, data


def summarize(path, times, data):
    counts = axis_counts(times, reject_duplicates=True)
    cdp, nev, flag = (data[key] for key in ("cdplwc", "nevlwc", "lwcflag"))
    cdp_valid, nev_valid = np.isfinite(cdp), np.isfinite(nev)
    evaluated = flag == 1
    paired = ~np.isnat(times) & cdp_valid & nev_valid & evaluated
    counts.update({
        "input": Path(path).name, "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        "citation": CITATION, "units": "g m-3",
        "lwcflag": {"raw": int((flag == 0).sum()), "evaluated": int(evaluated.sum()),
                    "suspect": int((flag == 2).sum()), "missing": int((~np.isfinite(flag)).sum()),
                    "other": int((np.isfinite(flag) & ~np.isin(flag, [0, 1, 2])).sum())},
        "cdp_valid": int(cdp_valid.sum()), "cdp_measured_zeros": int((cdp_valid & (cdp == 0)).sum()),
        "nev_valid": int(nev_valid.sum()), "nev_evaluated_valid": int((nev_valid & evaluated).sum()),
        "paired_seconds": int(paired.sum()),
        "excluded": {"cdp_invalid": int((~cdp_valid).sum()), "nev_invalid": int((~nev_valid).sum()),
                     "flag_not_evaluated": int((~evaluated).sum()), "not_paired": int((~paired).sum())},
        "paired_start_utc": str(times[paired][0]) + "Z" if paired.any() else None,
        "paired_end_utc": str(times[paired][-1]) + "Z" if paired.any() else None,
        "interpretation": "CDP informed manual Nevzorov baseline adjustments; this is a data illustration, not independent validation.",
    })
    return counts, paired


def plot_comparison(times, data, paired, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as dates

    cdp = np.where(paired, data["cdplwc"], np.nan)
    nev = np.where(paired, data["nevlwc"], np.nan)
    grid, (cdp, nev) = seconds_grid(times, cdp, nev)
    fig, ax = plt.subplots(figsize=(11, 4.8), layout="constrained")
    ax.plot(grid, cdp, color="#b64a24", linewidth=0.8, label="CDP")
    ax.plot(grid, nev, color="#1766a3", linewidth=0.9, alpha=0.85, label="Nevzorov, evaluated")
    ax.set(title=f"SNOWIE · {str(grid[0])[:10]} · {summary['paired_seconds']:,} paired seconds",
           xlabel="Time (UTC)", ylabel="Liquid water content (g m⁻³)")
    ax.xaxis.set_major_formatter(dates.DateFormatter("%H:%M", tz=timezone.utc))
    ax.grid(alpha=0.2)
    ax.legend(loc="upper right")
    fig.text(0.5, -0.025, "CDP informed manual baseline adjustments; this comparison is not independent validation.",
             ha="center", fontsize=9)
    return fig, ax


def run(input_path=DEFAULT_INPUT, output_dir="output/corrected_lwc"):
    times, data = load_observations(input_path)
    summary, paired = summarize(input_path, times, data)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    fig, _ = plot_comparison(times, data, paired, summary)
    fig.savefig(output / "comparison.png", dpi=150, bbox_inches="tight")
    import matplotlib.pyplot as plt
    plt.close(fig)
    (output / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=Path("output/corrected_lwc"))
    args = parser.parse_args(argv)
    try:
        summary = run(args.input, args.output_dir)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
