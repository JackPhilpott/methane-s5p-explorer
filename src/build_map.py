"""Build docs/map.html, a self-contained interactive map of the anomaly grid and the monthly series.

Usage:
    python src/build_map.py

No Earth Engine needed: it reads outputs/xch4_cells.csv (from export_cells.py) and
outputs/xch4_monthly.csv (from explore_xch4.py). The first run downloads Leaflet and two Natural
Earth layers into cache/ and checks them against the hashes below. Everything is then inlined into
one HTML file that makes no network requests, so it works offline, opened as a file, or embedded
in an iframe.
"""

import hashlib
import json
import re
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.colors import Normalize, to_hex

import explore_xch4 as x
import sensitivity_checks as s

CACHE = Path("cache")
TEMPLATE = Path(__file__).with_name("map_template.html")
CELLS_CSV = x.OUT_DIR / "xch4_cells.csv"
MONTHLY_CSV = x.OUT_DIR / "xch4_monthly.csv"
PAGE = Path("docs") / "map.html"

# Pinned downloads and their SHA-256 hashes
LEAFLET_URL = "https://unpkg.com/leaflet@1.9.4/"
NATURAL_EARTH_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/"
DOWNLOADS = {
    "leaflet.js": (
        LEAFLET_URL + "dist/leaflet.js",
        "db49d009c841f5ca34a888c96511ae936fd9f5533e90d8b2c4d57596f4e5641a",
    ),
    "leaflet.css": (
        LEAFLET_URL + "dist/leaflet.css",
        "a7837102824184820dfa198d1ebcd109ff6d0ff9a2672a074b9a1b4d147d04c6",
    ),
    "LEAFLET_LICENSE": (
        LEAFLET_URL + "LICENSE",
        "53e8dc25862014e4324741ca18fbe3611e11d42ef69f59f86ea8c5389647d4cb",
    ),
    # The Caspian shore is a closed ring in the coastline layer (it is not in the lakes layer)
    "ne_10m_coastline.geojson": (
        NATURAL_EARTH_URL + "ne_10m_coastline.geojson",
        "6f75ae0e0de157b14946e2255eb1f5486d9a13819032e26d4610852d296788f6",
    ),
    "ne_10m_admin_0_boundary_lines_land.geojson": (
        NATURAL_EARTH_URL + "ne_10m_admin_0_boundary_lines_land.geojson",
        "74d9c16229c095fde65943a9919e337682f044bcebccb120764f38edf3b70f4a",
    ),
}

VIEW = (49.5, 35.0, 58.5, 43.0)  # west, south, east, north: basemap features are kept where they meet this
BASEMAP_DECIMALS = 3  # about 100 m, finer than the map ever shows
LABELS = {"Caspian Sea": (51.95, 39.2), "IRAN": (56.0, 37.7), "TURKMENISTAN": (56.05, 40.2)}


# --- Pure logic -------------------------------------------------------------------------


def colour_hex(values, limit: float = x.MAP_LIMIT) -> list[str | None]:
    """Hex colour of each anomaly on the map's diverging scale, None for NaN.

    Uses the same colour map and limits as the static map, so values beyond ±limit take the end
    colours, as the arrows on its colour bar show.
    """
    norm = Normalize(vmin=-limit, vmax=limit)
    values = np.asarray(values, dtype=float)
    rgba = x.DIVERGING(norm(np.nan_to_num(values)))
    return [None if np.isnan(v) else to_hex(c) for v, c in zip(values, rgba, strict=True)]


def gradient_stops(n: int = 9) -> list[list]:
    """n evenly spaced (position from 0 to 1, hex colour) stops of the colour scale, for the legend."""
    return [[round(p, 4), to_hex(x.DIVERGING(p))] for p in np.linspace(0, 1, n)]


def _none_if_nan(value, decimals: int):
    return None if pd.isna(value) else round(float(value), decimals)


def cells_to_geojson(cells: pd.DataFrame, step: float = x.GRID_STEP, limit: float = x.MAP_LIMIT) -> dict:
    """A GeoJSON FeatureCollection with one square polygon per cell of the export table.

    Values are rounded to what the page shows, and each cell carries its colour on both maps, or
    None where that map leaves it out.
    """
    colour = colour_hex(cells["anomaly_ppb"].where(cells["kept"]), limit)
    colour_land = colour_hex(cells["anomaly_land_ppb"].where(cells["kept_land"]), limit)
    half = step / 2
    features = []
    for i, cell in enumerate(cells.itertuples(index=False)):
        west, east = round(cell.lon - half, 3), round(cell.lon + half, 3)
        south, north = round(cell.lat - half, 3), round(cell.lat + half, 3)
        ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {
                    "xch4": _none_if_nan(cell.xch4_ppb, 1),
                    "anomaly": _none_if_nan(cell.anomaly_ppb, 1),
                    "anomaly_land": _none_if_nan(cell.anomaly_land_ppb, 1),
                    "retrievals": int(cell.retrievals),
                    "land_pct": int(round(cell.land_fraction * 100)),
                    "kept": bool(cell.kept),
                    "kept_land": bool(cell.kept_land),
                    "colour": colour[i],
                    "colour_land": colour_land[i],
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def _flatten(coords) -> list:
    """Points of any GeoJSON geometry's coordinates, however deeply nested."""
    if isinstance(coords[0], (int, float)):
        return [coords]
    return [p for part in coords for p in _flatten(part)]


def _inside(point, box: tuple) -> bool:
    west, south, east, north = box
    return west <= point[0] <= east and south <= point[1] <= north


def has_point_in(coords, box: tuple) -> bool:
    """Whether any point of a geometry's coordinates lies in box (west, south, east, north).

    Testing points rather than bounding boxes also skips features that wrap round the globe,
    whose bounding box covers every longitude.
    """
    return any(_inside(p, box) for p in _flatten(coords))


def clip_line(coords: list, box: tuple) -> list[list]:
    """Parts of a line with points inside box, each with one extra point at either end.

    The extra points keep the segments that cross the edge of the box. A segment with both ends
    outside the box is dropped, which is fine for Natural Earth's short 10 m segments.
    """
    inside = [_inside(p, box) for p in coords]
    n = len(coords)
    keep = [inside[i] or (i > 0 and inside[i - 1]) or (i + 1 < n and inside[i + 1]) for i in range(n)]
    parts, current = [], []
    for point, kept in zip(coords, keep, strict=True):
        if kept:
            current.append(point)
        elif current:
            parts.append(current)
            current = []
    if current:
        parts.append(current)
    return [part for part in parts if len(part) >= 2]


def _round_coords(coords, decimals: int):
    if isinstance(coords[0], (int, float)):
        return [round(c, decimals) for c in coords[:2]]
    return [_round_coords(c, decimals) for c in coords]


def _lines(geojson: dict) -> list[list]:
    """Every line of a layer's LineString and MultiLineString features."""
    lines = []
    for feature in geojson["features"]:
        geometry = feature["geometry"] or {}
        if geometry.get("type") == "LineString":
            lines.append(geometry["coordinates"])
        elif geometry.get("type") == "MultiLineString":
            lines.extend(geometry["coordinates"])
    return lines


def border_lines(geojson: dict, box: tuple = VIEW, decimals: int = BASEMAP_DECIMALS) -> dict:
    """The lines of a layer clipped to box, rounded, as one MultiLineString feature."""
    parts = [part for line in _lines(geojson) for part in clip_line(line, box)]
    geometry = {"type": "MultiLineString", "coordinates": _round_coords(parts, decimals)} if parts else None
    return {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "geometry": geometry, "properties": {}}],
    }


def water_polygon(coastline: dict, box: tuple = VIEW, decimals: int = BASEMAP_DECIMALS) -> dict:
    """The closed coastline rings with a point in box, as one polygon to fill with the even-odd rule.

    Inside the Caspian shore ring, island rings then stay unfilled. Rings are kept whole so the fill
    stays closed, largest first so the outer ring comes first, as GeoJSON expects.
    """
    rings = [line for line in _lines(coastline) if line[0] == line[-1] and has_point_in(line, box)]
    rings.sort(key=len, reverse=True)
    geometry = {"type": "Polygon", "coordinates": _round_coords(rings, decimals)} if rings else None
    return {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "geometry": geometry, "properties": {}}],
    }


def monthly_data(df: pd.DataFrame) -> dict:
    """The monthly series for the chart, with the median label formatted as on the static chart."""
    xch4 = df["xch4_ppb"]
    return {
        "months": df["month"].tolist(),
        "xch4": [_none_if_nan(v, 1) for v in xch4],
        "obs": [_none_if_nan(v, 1) for v in df["obs_per_cell"]],
        "median": round(float(np.nanmedian(xch4)), 2),
        "median_label": f"median of monthly means, {np.nanmedian(xch4):.0f} ppb",
    }


def script_json(data) -> str:
    """JSON that is safe inside a <script> element (no "</" that could end it early)."""
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")


def render(template: str, values: dict[str, str]) -> str:
    """Replace each {{NAME}} in template with values[NAME], in one pass.

    Inserted text is not searched again, so a "{{" inside Leaflet or the data can't be replaced.
    """
    missing = set(re.findall(r"\{\{(\w+)\}\}", template)) - set(values)
    if missing:
        raise KeyError(f"no value for {sorted(missing)}")
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], template)


# --- Files and downloads ----------------------------------------------------------------


def fetch(name: str) -> bytes:
    """A pinned download from cache/, downloading it first if needed, checked against its hash."""
    url, expected = DOWNLOADS[name]
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(exist_ok=True)
        print(f"Downloading {url}")
        with urllib.request.urlopen(url, timeout=120) as response:  # fixed, pinned https URLs
            path.write_bytes(response.read())
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected:
        raise ValueError(f"{name}: SHA-256 {digest} does not match the pinned {expected}")
    return data


def page_data(cells: pd.DataFrame, monthly: pd.DataFrame, water: dict, borders: dict) -> dict:
    """Everything the page script needs, as one JSON-ready dict."""
    kept, kept_land = cells[cells["kept"]], cells[cells["kept_land"]]
    threshold = x.retrieval_threshold(cells["retrievals"], x.MIN_RETRIEVAL_FRACTION)
    last_month = x.month_starts(x.START, x.END)[-1]
    return {
        "cells": cells_to_geojson(cells),
        "water": water,
        "borders": borders,
        "monthly": monthly_data(monthly),
        "bbox": list(x.BBOX),
        "limit": x.MAP_LIMIT,
        "gradient": gradient_stops(),
        "threshold": f"{threshold:.1f}",
        "min_land_pct": round(s.MIN_LAND_FRACTION * 100),
        "median": {
            "full": f"{kept['xch4_ppb'].median():.1f}",
            "land": f"{kept_land['xch4_ppb'].median():.1f}",
        },
        "max": {
            "full": f"{kept['anomaly_ppb'].max():+.1f}",
            "land": f"{kept_land['anomaly_land_ppb'].max():+.1f}",
        },
        "period": f"{pd.Timestamp(x.START):%B %Y} to {pd.Timestamp(last_month):%B %Y}",
        "places": [{"name": k, "lon": v[0], "lat": v[1]} for k, v in x.PLACES.items()],
        "labels": [{"name": k, "lon": v[0], "lat": v[1]} for k, v in LABELS.items()],
    }


def main() -> None:
    cells = pd.read_csv(CELLS_CSV)
    monthly = pd.read_csv(MONTHLY_CSV)
    water = water_polygon(json.loads(fetch("ne_10m_coastline.geojson")))
    borders = border_lines(json.loads(fetch("ne_10m_admin_0_boundary_lines_land.geojson")))
    licence = fetch("LEAFLET_LICENSE").decode("utf-8").replace("--", "- -")  # inside an HTML comment
    page = render(
        TEMPLATE.read_text(encoding="utf-8"),
        {
            "LEAFLET_LICENSE": licence.strip(),
            "LEAFLET_CSS": fetch("leaflet.css").decode("utf-8"),
            "LEAFLET_JS": fetch("leaflet.js").decode("utf-8"),
            "DATA": script_json(page_data(cells, monthly, water, borders)),
        },
    )
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(page, encoding="utf-8", newline="\n")
    print(f"Wrote {PAGE} ({PAGE.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
