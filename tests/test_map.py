"""Tests for the interactive map: the cell export table and the page builder's pure logic."""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import build_map as b
import explore_xch4 as x
from export_cells import cells_table

TEMPLATE = Path(__file__).resolve().parents[1] / "src" / "map_template.html"
BOX = (0.0, 0.0, 10.0, 10.0)


# --- Cell export ------------------------------------------------------------------------


def test_cells_table_flags_and_anomalies():
    mean = [[1900.0, 1910.0], [1920.0, np.nan]]
    counts = [[100, 100], [100, 0]]  # median 100, threshold 25: the last cell is left out
    water = [[0.0, 0.1], [0.5, 1.0]]  # exactly 90% land still counts as land
    t = cells_table(mean, counts, water, bbox=(0, 0, 2, 2), step=1.0, fraction=0.25, min_land=0.9)
    assert list(t["lon"]) == [0.5, 1.5, 0.5, 1.5]  # north-west first, row by row
    assert list(t["lat"]) == [1.5, 1.5, 0.5, 0.5]
    assert list(t["kept"]) == [True, True, True, False]
    assert list(t["kept_land"]) == [True, True, False, False]
    assert list(t["anomaly_ppb"][:3]) == [-10.0, 0.0, 10.0]  # median of the three kept cells is 1910
    assert list(t["anomaly_land_ppb"][:2]) == [-5.0, 5.0]  # median of the two land cells is 1905
    assert t["anomaly_land_ppb"][2:].isna().all()
    assert list(t["land_fraction"]) == [1.0, 0.9, 0.5, 0.0]


# --- Colours ----------------------------------------------------------------------------


def test_colour_hex_uses_the_static_map_scale_and_clips():
    low, high = b.colour_hex([-20, 20], limit=20)
    assert (low, high) == ("#2a78d6", "#e34948")
    assert b.colour_hex([-55, 52.2], limit=20) == [low, high]  # beyond the limits: the end colours


def test_colour_hex_centre_is_neutral_and_nan_is_none():
    centre, missing = b.colour_hex([0, np.nan], limit=20)
    assert missing is None
    assert all(int(centre[i : i + 2], 16) > 0xE0 for i in (1, 3, 5))  # light grey, close to #f0efec


def test_gradient_stops_span_the_scale():
    stops = b.gradient_stops(5)
    assert [p for p, _ in stops] == [0, 0.25, 0.5, 0.75, 1]
    assert (stops[0][1], stops[-1][1]) == ("#2a78d6", "#e34948")


# --- Grid to GeoJSON --------------------------------------------------------------------


def cells(**overrides):
    table = pd.DataFrame(
        {
            "lon": [52.525, 52.575],
            "lat": [40.475, 40.475],
            "xch4_ppb": [1950.1234, np.nan],
            "anomaly_ppb": [11.8234, np.nan],
            "anomaly_land_ppb": [13.04, np.nan],
            "retrievals": [369, 0],
            "land_fraction": [0.9, 0.0],
            "kept": [True, False],
            "kept_land": [False, False],
        }
    )
    return table.assign(**overrides)


def test_cells_to_geojson_squares_and_properties():
    fc = b.cells_to_geojson(cells(), step=0.05, limit=20)
    assert fc["type"] == "FeatureCollection" and len(fc["features"]) == 2
    first, second = fc["features"]
    ring = first["geometry"]["coordinates"][0]
    assert ring == [[52.5, 40.45], [52.55, 40.45], [52.55, 40.5], [52.5, 40.5], [52.5, 40.45]]
    p = first["properties"]
    assert (p["xch4"], p["anomaly"], p["retrievals"], p["land_pct"]) == (1950.1, 11.8, 369, 90)
    assert p["colour"] == b.colour_hex([11.8234])[0]
    assert p["colour_land"] is None  # kept on the full map only
    q = second["properties"]
    assert (q["xch4"], q["anomaly"], q["colour"], q["kept"]) == (None, None, None, False)
    json.dumps(fc, allow_nan=False)  # no NaN left, so the page gets valid JSON


def test_cells_to_geojson_leaves_out_unkept_cells_even_with_a_value():
    fc = b.cells_to_geojson(cells(kept=[False, False]), step=0.05)
    assert fc["features"][0]["properties"]["colour"] is None


# --- Basemap ----------------------------------------------------------------------------


def test_has_point_in():
    assert b.has_point_in([[5, 5], [20, 20]], BOX)
    assert not b.has_point_in([[[-180, -1], [180, -1], [180, -5], [-180, -5]]], BOX)  # wraps the globe


def test_clip_line_keeps_crossing_segments():
    line = [[-2, 5], [-1, 5], [1, 5], [2, 5], [11, 5], [12, 5]]
    assert b.clip_line(line, BOX) == [[[-1, 5], [1, 5], [2, 5], [11, 5]]]
    assert b.clip_line([[-5, -5], [-4, -4]], BOX) == []


def test_clip_line_splits_a_line_that_leaves_and_returns():
    line = [[1, 1], [2, 2], [20, 20], [30, 30], [20, 20], [3, 3], [4, 4]]
    assert b.clip_line(line, BOX) == [[[1, 1], [2, 2], [20, 20]], [[20, 20], [3, 3], [4, 4]]]


def layer(*lines):
    return {
        "type": "FeatureCollection",
        "features": [{"geometry": {"type": "LineString", "coordinates": c}} for c in lines],
    }


def test_water_polygon_uses_closed_rings_in_view_largest_first():
    island = [[2, 2], [3, 2], [3, 3], [2, 2]]
    shore = [[1, 1], [9, 1], [9, 9], [1, 9], [1, 1]]
    far = [[50, 50], [51, 50], [51, 51], [50, 50]]
    open_line = [[1, 1], [2, 2], [3, 1]]
    fc = b.water_polygon(layer(island, shore, far, open_line), BOX)
    geometry = fc["features"][0]["geometry"]
    assert geometry["type"] == "Polygon"
    assert geometry["coordinates"] == [shore, island]


def test_border_lines_clips_and_rounds():
    fc = b.border_lines(layer([[1.23456, 1.0], [2.0, 2.98765]], [[50, 50], [51, 51]]), BOX, decimals=2)
    geometry = fc["features"][0]["geometry"]
    assert geometry == {"type": "MultiLineString", "coordinates": [[[1.23, 1.0], [2.0, 2.99]]]}


# --- Monthly series and page ------------------------------------------------------------


def test_monthly_data_matches_the_static_chart_label():
    df = pd.DataFrame({"month": ["2023-01", "2023-02", "2023-03"], "xch4_ppb": [1920.25, np.nan, 1946.0]})
    df["obs_per_cell"] = [5.31, 0.0, 9.0]
    m = b.monthly_data(df)
    assert m["xch4"] == [1920.2, None, 1946.0]
    assert m["median_label"] == "median of monthly means, 1933 ppb"


def test_page_data_formats_numbers_as_the_readme_does():
    table = cells(retrievals=[369, 0], kept=[True, False], kept_land=[True, False])
    monthly = pd.DataFrame({"month": ["2023-01"], "xch4_ppb": [1920.0], "obs_per_cell": [5.0]})
    empty = {"type": "FeatureCollection", "features": []}
    d = b.page_data(table, monthly, empty, empty)
    assert d["threshold"] == "46.1"  # a quarter of the median of 369 and 0
    assert d["median"] == {"full": "1950.1", "land": "1950.1"}
    assert d["max"]["full"] == "+11.8"
    assert d["period"] == f"January {x.START[:4]} to December {int(x.END[:4]) - 1}"


def test_script_json_cannot_close_the_script_element():
    assert "</script>" not in b.script_json({"text": "</script><b>"})
    assert json.loads(b.script_json({"text": "</script>"})) == {"text": "</script>"}


def test_render_replaces_in_one_pass_and_needs_every_value():
    assert b.render("a {{X}} b {{Y}}", {"X": "{{Y}}", "Y": "2"}) == "a {{Y}} b 2"
    with pytest.raises(KeyError):
        b.render("{{X}} {{Z}}", {"X": "1"})


def test_template_loads_nothing_from_outside():
    template = TEMPLATE.read_text(encoding="utf-8")
    # Only data: URIs (the empty favicon) may appear where a browser would fetch something
    assert not re.search(r"<(script|link|img|iframe|source)\b[^>]*\b(src|href)=(?![\"']?data:)", template)
    assert re.search(r'<link rel="icon" href="data:,">', template)  # so no /favicon.ico request
    assert not re.search(r"@import|url\(\s*['\"]?https?:", template)
    assert set(re.findall(r"\{\{(\w+)\}\}", template)) == {
        "LEAFLET_LICENSE",
        "LEAFLET_CSS",
        "LEAFLET_JS",
        "DATA",
    }
