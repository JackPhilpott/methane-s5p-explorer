"""Tests for the pure logic in sensitivity_checks. None of these call Earth Engine."""

import numpy as np
import pytest

from sensitivity_checks import (
    block_mean,
    cell_centres,
    correlations,
    distance_to_water_km,
    in_box,
    mostly_land,
)

BBOX = (52.5, 37.5, 55.5, 40.5)


def test_block_mean_averages_each_block():
    fine = np.array([[1, 1, 0, 0], [1, 1, 0, 1], [0, 0, 1, 1], [0, 0, 1, 1]])
    np.testing.assert_allclose(block_mean(fine, 2), [[1.0, 0.25], [0.0, 1.0]])


def test_mostly_land_counts_a_cell_that_is_exactly_90_percent_land():
    water = block_mean(np.array([[1] * 10 + [0] * 90]).reshape(10, 10), 10)  # 10 of 100 samples are water
    assert water[0, 0] == 0.1 and 1 - 0.9 < 0.1  # the floating-point trap the rounding avoids
    assert mostly_land(water, 0.9)[0, 0]
    assert not mostly_land([[0.11]], 0.9)[0, 0]
    assert mostly_land([[0.0]], 0.9)[0, 0]


def test_cell_centres_run_east_and_south_from_the_north_west_corner():
    lon, lat = cell_centres((60, 60), BBOX, 0.05)
    assert lon[0, 0] == pytest.approx(52.525)
    assert lat[0, 0] == pytest.approx(40.475)
    assert lon[-1, -1] == pytest.approx(55.475)
    assert lat[-1, -1] == pytest.approx(37.525)


def test_in_box_selects_cells_by_their_centre():
    # 1-degree cells over the 3-degree box; only the middle cell's centre (54.0E, 39.0N) is inside
    selected = in_box((3, 3), BBOX, 1.0, (53.6, 38.6, 54.4, 39.4))
    assert selected.sum() == 1
    assert selected[1, 1]


def test_distance_to_water_is_zero_on_water_and_grows_away_from_it():
    water = np.zeros((3, 3))
    water[1, 0] = 1.0  # one water cell on the west edge
    distance = distance_to_water_km(water, BBOX, 1.0)
    assert distance[1, 0] == 0
    # One cell east, along the same latitude: 1 degree of longitude at the mean latitude
    assert distance[1, 1] == pytest.approx(111.0 * np.cos(np.radians(39.0)))
    assert distance[1, 2] == pytest.approx(2 * distance[1, 1])


def test_distance_to_water_is_infinite_without_water():
    assert np.isinf(distance_to_water_km(np.zeros((2, 2)), BBOX, 1.5)).all()


def test_correlations_ignore_gaps():
    a = np.array([1.0, 2.0, np.nan, 4.0, 5.0])
    b = np.array([10.0, 20.0, 30.0, 40.0, np.nan])
    pearson, spearman, n = correlations(a, b)
    assert n == 3
    assert pearson == pytest.approx(1.0)
    assert spearman == pytest.approx(1.0)


def test_correlations_spearman_uses_ranks():
    a = np.array([1.0, 2.0, 3.0, 4.0])
    b = np.array([1.0, 10.0, 100.0, 1000.0])  # monotonic but not linear
    pearson, spearman, _ = correlations(a, b)
    assert spearman == pytest.approx(1.0)
    assert pearson < 1.0
