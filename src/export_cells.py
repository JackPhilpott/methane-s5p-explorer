"""Export the per-cell values behind the two anomaly maps, for the interactive map.

Usage:
    EE_PROJECT=<your-cloud-project-id> python src/export_cells.py

Writes outputs/xch4_cells.csv, one row per 0.05° cell: its centre, mean XCH4, the anomaly on the
full map and on the land-only map, the number of valid retrievals, the land fraction, and whether
each map keeps the cell. It uses the same query and retrieval-count mask as explore_xch4.py and the
same MODIS land/water mask as sensitivity_checks.py, and prints the numbers to check against them.
"""

import os
import sys

import ee
import numpy as np
import pandas as pd

import explore_xch4 as x
import sensitivity_checks as s


def cells_table(
    mean,
    counts,
    water,
    bbox: tuple,
    step: float,
    fraction: float = x.MIN_RETRIEVAL_FRACTION,
    min_land: float = s.MIN_LAND_FRACTION,
) -> pd.DataFrame:
    """One row per grid cell (north-west first, row by row) with the values the maps are drawn from.

    mean is the mean XCH4 (NaN where there is none), counts the number of valid retrievals and
    water the water fraction of each cell. A cell is kept on the full map if it has at least
    `fraction` of the median cell's retrievals, and on the land-only map if it is also at least
    `min_land` land. Each map's anomaly is relative to the median of the cells it keeps.
    """
    mean, counts, water = (np.asarray(a, dtype=float) for a in (mean, counts, water))
    kept = counts >= x.retrieval_threshold(counts, fraction)
    land = s.mostly_land(water, min_land)
    lon, lat = s.cell_centres(mean.shape, bbox, step)
    table = pd.DataFrame(
        {
            "lon": lon.ravel(),
            "lat": lat.ravel(),
            "xch4_ppb": mean.ravel(),
            "anomaly_ppb": x.anomaly(np.where(kept, mean, np.nan)).ravel(),
            "anomaly_land_ppb": x.anomaly(np.where(kept & land, mean, np.nan)).ravel(),
            "retrievals": counts.ravel().astype(int),
            "land_fraction": 1 - water.ravel(),
            "kept": kept.ravel(),
            "kept_land": (kept & land).ravel(),
        }
    )
    # Four decimals keep counts such as "cells above +20 ppb" the same as from the unrounded values
    decimals = {
        "lon": 3,
        "lat": 3,
        "xch4_ppb": 4,
        "anomaly_ppb": 4,
        "anomaly_land_ppb": 4,
        "land_fraction": 2,
    }
    return table.round(decimals)


def main() -> None:
    project = os.environ.get("EE_PROJECT")
    if not project:
        sys.exit("Set EE_PROJECT to a Google Cloud project ID registered for Earth Engine.")
    ee.Initialize(project=project)

    region = ee.Geometry.Rectangle(list(x.BBOX))
    col = ee.ImageCollection(x.COLLECTION).select(x.BAND).filterDate(x.START, x.END).filterBounds(region)
    mean, counts = x.fetch_grids(col, x.BBOX, x.GRID_STEP)
    water_fine = x.compute_grid(ee.Image(s.WATER).select("water_mask").unmask(0), x.BBOX, s.WATER_STEP)
    water = s.block_mean(water_fine["water_mask"], round(x.GRID_STEP / s.WATER_STEP))

    table = cells_table(mean, counts, water, x.BBOX, x.GRID_STEP)
    x.OUT_DIR.mkdir(exist_ok=True)
    table.to_csv(x.OUT_DIR / "xch4_cells.csv", index=False)

    for name, kept, anomaly in [
        ("full map", "kept", "anomaly_ppb"),
        ("land-only map", "kept_land", "anomaly_land_ppb"),
    ]:
        on_map = table[table[kept]]
        above = int((on_map[anomaly] > x.MAP_LIMIT).sum())
        print(
            f"{name}: {len(on_map)} of {len(table)} cells kept, regional median "
            f"{on_map['xch4_ppb'].median():.1f} ppb, anomaly {on_map[anomaly].min():+.1f} to "
            f"{on_map[anomaly].max():+.1f} ppb, cells above +{x.MAP_LIMIT} ppb: {above}"
        )


if __name__ == "__main__":
    main()
