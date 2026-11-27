"""Sensitivity checks on the anomaly map: sparse cells, elevation, and land-only cells.

Usage:
    EE_PROJECT=<your-cloud-project-id> python src/sensitivity_checks.py

Prints the checks quoted in the README, and writes outputs/xch4_anomaly_land_only.png: the anomaly
map recomputed over cells that are at least 90% land. It uses the same grid, collection and
retrieval-count mask as explore_xch4.py, plus SRTM elevation and the MODIS land/water mask.
"""

import os
import sys

import ee
import numpy as np
import pandas as pd

import explore_xch4 as x

ELEVATION = "USGS/SRTMGL1_003"  # SRTM, band "elevation" in metres
WATER = "MODIS/006/MOD44W/2015_01_01"  # MODIS land/water mask, band "water_mask" (1 = water)
WATER_STEP = 0.005  # degrees: sample the 250 m mask finely, then average it onto the map grid
MIN_LAND_FRACTION = 0.9  # a cell counts as land if at least this share of it is land
LOWLAND = 100  # metres: low cells near the coast are compared with low cells inland
COAST_KM = 50  # low cells within this distance of mostly-water cells count as coastal plain
STRIP = (54.6, 39.6, 55.2, 39.7)  # west, south, east, north: hatched strip north of Balkanabat


# --- Pure logic (no Earth Engine) -------------------------------------------------------


def block_mean(fine, factor: int) -> np.ndarray:
    """Average a fine grid onto a coarser one, with factor x factor fine cells per coarse cell."""
    fine = np.asarray(fine, dtype=float)
    rows, cols = fine.shape[0] // factor, fine.shape[1] // factor
    return fine.reshape(rows, factor, cols, factor).mean(axis=(1, 3))


def mostly_land(water_fraction, min_land: float = MIN_LAND_FRACTION) -> np.ndarray:
    """Cells that are at least min_land land.

    The land fraction is rounded first so that a cell that is exactly 90% land counts as land
    (1 - 0.9 is slightly less than 0.1 in floating point).
    """
    return np.round(1 - np.asarray(water_fraction, dtype=float), 9) >= min_land


def cell_centres(shape: tuple, bbox: tuple, step: float) -> tuple[np.ndarray, np.ndarray]:
    """Longitude and latitude grids of the cell centres of a north-up grid over bbox."""
    west, _, _, north = bbox
    lons = west + (np.arange(shape[1]) + 0.5) * step
    lats = north - (np.arange(shape[0]) + 0.5) * step
    return np.meshgrid(lons, lats)


def in_box(shape: tuple, bbox: tuple, step: float, box: tuple) -> np.ndarray:
    """Cells whose centre lies inside box (west, south, east, north)."""
    lon, lat = cell_centres(shape, bbox, step)
    west, south, east, north = box
    return (lon > west) & (lon < east) & (lat > south) & (lat < north)


def distance_to_water_km(water_fraction, bbox: tuple, step: float, min_water: float = 0.5) -> np.ndarray:
    """Approximate distance from each cell centre to the nearest mostly-water cell centre, in km.

    Uses a flat-earth approximation (111 km per degree, longitude scaled at the mean latitude),
    which is close enough over a 3° box. Returns inf everywhere if there is no water.
    """
    water_fraction = np.asarray(water_fraction, dtype=float)
    lon, lat = cell_centres(water_fraction.shape, bbox, step)
    wet = water_fraction > min_water
    if not wet.any():
        return np.full(water_fraction.shape, np.inf)
    km_lon = 111.0 * np.cos(np.radians(lat.mean()))
    dx = (lon.reshape(-1, 1) - lon[wet].reshape(1, -1)) * km_lon
    dy = (lat.reshape(-1, 1) - lat[wet].reshape(1, -1)) * 111.0
    return np.sqrt(dx**2 + dy**2).min(axis=1).reshape(water_fraction.shape)


def correlations(a, b) -> tuple[float, float, int]:
    """Pearson and Spearman correlation of two grids, over the cells where both are finite.

    Spearman's rho is the Pearson correlation of the ranks, so it needs no extra dependency.
    """
    a, b = np.ravel(np.asarray(a, dtype=float)), np.ravel(np.asarray(b, dtype=float))
    ok = np.isfinite(a) & np.isfinite(b)
    a, b = pd.Series(a[ok]), pd.Series(b[ok])
    return float(a.corr(b)), float(a.rank().corr(b.rank())), int(ok.sum())


# --- Earth Engine -----------------------------------------------------------------------


def main() -> None:
    project = os.environ.get("EE_PROJECT")
    if not project:
        sys.exit("Set EE_PROJECT to a Google Cloud project ID registered for Earth Engine.")
    ee.Initialize(project=project)

    region = ee.Geometry.Rectangle(list(x.BBOX))
    col = ee.ImageCollection(x.COLLECTION).select(x.BAND).filterDate(x.START, x.END).filterBounds(region)
    mean, counts = x.fetch_grids(col, x.BBOX, x.GRID_STEP)
    threshold = x.retrieval_threshold(counts, x.MIN_RETRIEVAL_FRACTION)
    kept = x.mask_sparse(mean, counts, threshold)
    grid = x.anomaly(kept)

    elevation = x.compute_grid(ee.Image(ELEVATION).unmask(0).toDouble(), x.BBOX, x.GRID_STEP)["elevation"]
    water_fine = x.compute_grid(ee.Image(WATER).select("water_mask").unmask(0), x.BBOX, WATER_STEP)
    water = block_mean(water_fine["water_mask"], round(x.GRID_STEP / WATER_STEP))
    land = mostly_land(water)
    mostly_water = water >= MIN_LAND_FRACTION
    sparse = counts < threshold
    lon, lat = cell_centres(grid.shape, x.BBOX, x.GRID_STEP)

    print("1. Sparse cells and water")
    print(
        f"   {int((sparse & mostly_water).sum())} of {int(sparse.sum())} left-out cells are at least 90% "
        f"water. Median valid retrievals per cell: {np.median(counts[mostly_water]):.0f} over water, "
        f"{np.median(counts[land]):.0f} over land."
    )

    print("2. Elevation (SRTM)")
    on_map = np.isfinite(grid)
    for name, sel in [("all kept cells", on_map), ("kept land cells", on_map & land)]:
        r, rho, n = correlations(grid[sel], elevation[sel])
        print(f"   anomaly vs elevation, {name} (n={n}): Pearson r = {r:.2f}, Spearman rho = {rho:.2f}")
    distance = distance_to_water_km(water, x.BBOX, x.GRID_STEP)
    low = on_map & land & (elevation < LOWLAND)
    for name, sel in [
        (f"coastal plain (within {COAST_KM} km of water)", low & (distance <= COAST_KM)),
        (f"inland (more than {COAST_KM} km from water)", low & (distance > COAST_KM)),
    ]:
        values = grid[sel]
        print(
            f"   land cells below {LOWLAND} m, {name}: {values.size} cells, median elevation "
            f"{np.median(elevation[sel]):.0f} m, anomaly median {np.median(values):+.1f} ppb, "
            f"IQR {np.percentile(values, 25):+.1f} to {np.percentile(values, 75):+.1f} ppb"
        )

    strip = in_box(grid.shape, x.BBOX, x.GRID_STEP, STRIP)
    print(f"3. Hatched strip {STRIP} (west, south, east, north)")
    print(
        f"   {int(strip.sum())} cells, {int((strip & sparse).sum())} left out. Elevation median "
        f"{np.median(elevation[strip]):.0f} m, max {elevation[strip].max():.0f} m. Valid retrievals per cell "
        f"median {np.median(counts[strip]):.0f}, against the threshold of {threshold:.1f}."
    )

    print("4. Land-only map (cells at least 90% land)")
    land_kept = np.where(land, kept, np.nan)
    land_grid = x.anomaly(land_kept)
    i, j = np.unravel_index(np.nanargmax(land_grid), land_grid.shape)
    k, m = np.unravel_index(np.nanargmax(grid), grid.shape)
    print(
        f"   {int(np.isfinite(land_grid).sum())} cells (all kept cells: {int(on_map.sum())}). "
        f"Regional median {np.nanmedian(land_kept):.1f} ppb (all kept cells: {np.nanmedian(kept):.1f})."
    )
    print(
        f"   Maximum {land_grid[i, j]:+.1f} ppb at {lon[i, j]:.3f}E {lat[i, j]:.3f}N "
        f"(all kept cells: {grid[k, m]:+.1f} ppb at {lon[k, m]:.3f}E {lat[k, m]:.3f}N). "
        f"Cells above +{x.MAP_LIMIT} ppb: {int((land_grid > x.MAP_LIMIT).sum())} "
        f"(all kept cells: {int((grid > x.MAP_LIMIT).sum())})."
    )
    x.OUT_DIR.mkdir(exist_ok=True)
    x.plot_anomaly(
        land_grid, x.BBOX, x.OUT_DIR / "xch4_anomaly_land_only.png", x.PLACES, hatched="sparse or <90% land"
    )


if __name__ == "__main__":
    main()
