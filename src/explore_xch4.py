"""Explore Sentinel-5P TROPOMI methane (XCH4) over a region with the Earth Engine Python API.

Usage:
    EE_PROJECT=<your-cloud-project-id> python src/explore_xch4.py

Writes to outputs/:
    xch4_anomaly.png   mean XCH4 over the period, as a difference from the regional median,
                       leaving out cells with too few valid retrievals (MIN_RETRIEVAL_FRACTION)
    xch4_monthly.csv   monthly regional mean XCH4 over the same cells, and how many valid
                       retrievals went into it
    xch4_monthly.png   time-series chart of the CSV

The Earth Engine calls live in main(), the two fetch_* functions and their helpers. Everything
else is plain Python so it can be unit-tested without an Earth Engine account.
"""

import os
import sys
from pathlib import Path

import ee
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator

BBOX = (52.5, 37.5, 55.5, 40.5)  # west, south, east, north: western Turkmenistan, a known methane hotspot
START, END = "2023-01-01", "2026-01-01"  # END is exclusive
COLLECTION = "COPERNICUS/S5P/OFFL/L3_CH4"
BAND = "CH4_column_volume_mixing_ratio_dry_air_bias_corrected"  # ppb, corrected for surface albedo
GRID_STEP = 0.05  # degrees, ~4-5.5 km here: the map grid, no finer than the data supports
MIN_RETRIEVAL_FRACTION = 0.25  # drop cells with fewer valid retrievals than this share of the median
MAP_LIMIT = 20  # ppb, colour scale runs from -MAP_LIMIT to +MAP_LIMIT
NO_DATA = -9999
OUT_DIR = Path("outputs")

# Reference points to help orient the map, (lon, lat)
PLACES = {"Turkmenbashi": (52.96, 40.02), "Balkanabat": (54.37, 39.51)}

INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e1e0d9", "#fcfcfb"
SERIES = "#2a78d6"
DIVERGING = LinearSegmentedColormap.from_list("xch4_anomaly", ["#2a78d6", "#f0efec", "#e34948"])


# --- Pure logic (no Earth Engine) -------------------------------------------------------


def month_starts(start: str, end: str) -> list[str]:
    """First day of each whole month from start up to, but not including, end."""
    return pd.date_range(start, end, freq="MS", inclusive="left").strftime("%Y-%m-%d").tolist()


def anomaly(values) -> np.ndarray:
    """Difference of each value from the median of all values, ignoring NaN gaps."""
    values = np.asarray(values, dtype=float)
    return values - np.nanmedian(values)


def retrieval_threshold(counts, fraction: float) -> float:
    """Fewest valid retrievals a cell needs to be kept: fraction of the median over all cells."""
    return fraction * float(np.median(counts))


def mask_sparse(values, counts, threshold: float) -> np.ndarray:
    """Set cells with fewer than threshold valid retrievals to NaN, so they are left out."""
    values = np.array(values, dtype=float)
    values[np.asarray(counts) < threshold] = np.nan
    return values


def monthly_series(months: list[str], means, counts, keep) -> pd.DataFrame:
    """Regional mean XCH4 and mean valid retrievals per cell for each month, over the kept cells.

    means and counts are (month, row, column) grids, NaN where a month had no valid retrievals;
    keep is a (row, column) boolean grid. A month with no data in the kept cells is kept as NaN
    rather than dropped, so the gap stays visible in the CSV and the chart.
    """
    rows = []
    for month, mean, count in zip(months, np.asarray(means), np.asarray(counts), strict=True):
        values = mean[keep]
        values = values[np.isfinite(values)]
        rows.append(
            {
                "month": month[:7],
                "xch4_ppb": round(float(values.mean()), 2) if values.size else np.nan,
                "obs_per_pixel": round(float(count[keep].mean()), 2),
            }
        )
    return pd.DataFrame(rows, columns=["month", "xch4_ppb", "obs_per_pixel"])


def annual_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Mean of the monthly values for each year, with the number of months that had data."""
    years = df["month"].str[:4].rename("year")
    out = df.groupby(years)["xch4_ppb"].agg(["mean", "count"]).reset_index()
    out.columns = ["year", "xch4_ppb", "months"]
    out["xch4_ppb"] = out["xch4_ppb"].round(1)
    return out


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED, labelcolor=MUTED, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#c3c2b7")


def plot_monthly(df: pd.DataFrame, path: Path) -> None:
    """Monthly regional mean XCH4, with the number of valid retrievals per pixel below it."""
    months = pd.to_datetime(df["month"])
    fig = Figure(figsize=(9, 5.5), facecolor=SURFACE, layout="constrained")
    top, bottom = fig.subplots(2, 1, sharex=True, height_ratios=[3, 1])

    _style(top)
    top.plot(
        months,
        df["xch4_ppb"],
        color=SERIES,
        linewidth=1.5,
        marker="o",
        markersize=5,
        markeredgecolor=SURFACE,
        markeredgewidth=1.5,
    )
    median = np.nanmedian(df["xch4_ppb"])
    top.axhline(median, color=MUTED, linewidth=1)
    top.annotate(
        f"median {median:.0f} ppb",
        (months.iloc[0], median),
        xytext=(0, 5),
        textcoords="offset points",
        color=MUTED,
        fontsize=9,
    )
    top.set_ylabel("XCH4 (ppb)", color=MUTED)
    top.set_title(
        "Monthly mean XCH4 over western Turkmenistan, Sentinel-5P TROPOMI", loc="left", color=INK, fontsize=12
    )

    _style(bottom)
    bottom.bar(months, df["obs_per_pixel"], width=20, color="#9ec5f4")
    bottom.set_ylabel("Valid retrievals\nper pixel", color=MUTED)
    bottom.yaxis.set_major_locator(MaxNLocator(nbins=3, integer=True))

    fig.savefig(path, dpi=150)


def plot_anomaly(grid: np.ndarray, bbox: tuple, path: Path, places: dict | None = None) -> None:
    """Map of the XCH4 anomaly grid (ppb, NaN where there is no data) over bbox."""
    west, south, east, north = bbox
    fig = Figure(figsize=(7, 6.2), facecolor=SURFACE, layout="constrained")
    ax = fig.subplots()
    ax.set_facecolor(SURFACE)
    # Hatching shows through wherever the grid is NaN: no valid retrievals
    ax.add_patch(
        Rectangle(
            (west, south),
            east - west,
            north - south,
            fill=False,
            hatch="////",
            edgecolor="#c3c2b7",
            linewidth=0,
            zorder=0,
        )
    )
    cmap = DIVERGING.with_extremes(bad=(0, 0, 0, 0))
    image = ax.imshow(
        np.ma.masked_invalid(grid),
        extent=(west, east, south, north),
        origin="upper",
        cmap=cmap,
        vmin=-MAP_LIMIT,
        vmax=MAP_LIMIT,
        interpolation="nearest",
        zorder=1,
    )
    for name, (lon, lat) in (places or {}).items():
        ax.plot(lon, lat, "o", color=INK, markersize=4, zorder=2)
        ax.annotate(
            name, (lon, lat), xytext=(5, 4), textcoords="offset points", color=INK, fontsize=9, zorder=2
        )
    bar = fig.colorbar(image, ax=ax, extend="both", shrink=0.8)
    bar.set_label("XCH4 minus regional median (ppb)", color=MUTED)
    bar.outline.set_visible(False)
    bar.ax.tick_params(colors=MUTED, length=0)
    ax.set_xlabel("Longitude (°E)", color=MUTED)
    ax.set_ylabel("Latitude (°N)", color=MUTED)
    ax.tick_params(colors=MUTED, labelcolor=MUTED)
    for spine in ax.spines.values():
        spine.set_color("#c3c2b7")
    period = f"{START[:7]} to {month_starts(START, END)[-1][:7]}"  # END is exclusive
    ax.set_title(
        f"Mean XCH4 anomaly, {period} (hatched = no or sparse data)", loc="left", color=INK, fontsize=11
    )
    fig.savefig(path, dpi=150)


# --- Earth Engine -----------------------------------------------------------------------


def _mean_and_count(col: ee.ImageCollection, suffix: str = "") -> ee.Image:
    """Two bands: mean XCH4 (NO_DATA where there is none) and the number of valid retrievals."""
    # A fully masked placeholder keeps the collection from being empty, so both bands always exist
    placeholder = ee.Image.constant(0).toFloat().rename(BAND).updateMask(0)
    col = col.merge(ee.ImageCollection([placeholder]))
    mean = col.mean().unmask(NO_DATA).toDouble().rename(f"mean{suffix}")
    count = col.count().unmask(0).toDouble().rename(f"count{suffix}")
    return mean.addBands(count)


def _compute_grid(image: ee.Image, bbox: tuple, step: float) -> np.ndarray:
    """Sample an image onto a regular lon/lat grid over bbox, as a structured array of bands."""
    west, south, east, north = bbox
    grid = {
        "dimensions": {"width": round((east - west) / step), "height": round((north - south) / step)},
        "affineTransform": {
            "scaleX": step,
            "shearX": 0,
            "translateX": west,
            "shearY": 0,
            "scaleY": -step,
            "translateY": north,
        },
        "crsCode": "EPSG:4326",
    }
    return ee.data.computePixels({"expression": image, "fileFormat": "NUMPY_NDARRAY", "grid": grid})


def _no_data_to_nan(values: np.ndarray) -> np.ndarray:
    values = values.astype(float)
    values[values == NO_DATA] = np.nan
    return values


def fetch_grids(col: ee.ImageCollection, bbox: tuple, step: float) -> tuple[np.ndarray, np.ndarray]:
    """Mean XCH4 and the number of valid retrievals over the whole collection, on the map grid."""
    pixels = _compute_grid(_mean_and_count(col), bbox, step)
    return _no_data_to_nan(pixels["mean"]), pixels["count"].astype(float)


def fetch_monthly_grids(
    col: ee.ImageCollection, bbox: tuple, step: float, months: list[str]
) -> tuple[np.ndarray, np.ndarray]:
    """Mean XCH4 and the number of valid retrievals for each month, as (month, row, column) grids."""
    bands = []
    for i, m in enumerate(months):
        start = ee.Date(m)
        bands.append(_mean_and_count(col.filterDate(start, start.advance(1, "month")), f"_{i}"))
    pixels = _compute_grid(ee.Image.cat(bands), bbox, step)  # one request for every month
    means = np.stack([_no_data_to_nan(pixels[f"mean_{i}"]) for i in range(len(months))])
    counts = np.stack([pixels[f"count_{i}"].astype(float) for i in range(len(months))])
    return means, counts


def main() -> None:
    project = os.environ.get("EE_PROJECT")
    if not project:
        sys.exit("Set EE_PROJECT to a Google Cloud project ID registered for Earth Engine.")
    ee.Initialize(project=project)

    region = ee.Geometry.Rectangle(list(BBOX))
    col = ee.ImageCollection(COLLECTION).select(BAND).filterDate(START, END).filterBounds(region)
    OUT_DIR.mkdir(exist_ok=True)

    # 1. Mean XCH4 map as an anomaly against the regional median, leaving out sparsely sampled cells
    mean, counts = fetch_grids(col, BBOX, GRID_STEP)
    threshold = retrieval_threshold(counts, MIN_RETRIEVAL_FRACTION)
    kept = mask_sparse(mean, counts, threshold)
    grid = anomaly(kept)
    plot_anomaly(grid, BBOX, OUT_DIR / "xch4_anomaly.png", PLACES)
    print(
        f"Left out {int((counts < threshold).sum())} of {counts.size} cells with fewer than "
        f"{threshold:.1f} valid retrievals ({MIN_RETRIEVAL_FRACTION:.0%} of the median cell, "
        f"{np.median(counts):.0f}).\nRegional median of the rest {np.nanmedian(kept):.1f} ppb; "
        f"anomaly {np.nanmin(grid):+.1f} to {np.nanmax(grid):+.1f} ppb."
    )

    # 2. Monthly regional mean time series over the same cells as the map
    months = month_starts(START, END)
    monthly_means, monthly_counts = fetch_monthly_grids(col, BBOX, GRID_STEP, months)
    df = monthly_series(months, monthly_means, monthly_counts, counts >= threshold)
    df.to_csv(OUT_DIR / "xch4_monthly.csv", index=False)
    plot_monthly(df, OUT_DIR / "xch4_monthly.png")
    print(annual_summary(df).to_string(index=False))


if __name__ == "__main__":
    main()
