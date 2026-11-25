"""Tests for the pure logic in explore_xch4. None of these call Earth Engine."""

import numpy as np
import pandas as pd
import pytest

from explore_xch4 import (
    annual_summary,
    anomaly,
    mask_sparse,
    month_starts,
    monthly_series,
    plot_anomaly,
    plot_monthly,
    retrieval_threshold,
)


def frame(rows):
    """A monthly dataframe like the one monthly_series returns: (month, xch4_ppb, obs_per_pixel)."""
    return pd.DataFrame(rows, columns=["month", "xch4_ppb", "obs_per_pixel"])


# --- month_starts -----------------------------------------------------------------------


def test_month_starts_covers_three_years():
    months = month_starts("2023-01-01", "2026-01-01")
    assert len(months) == 36
    assert months[0] == "2023-01-01"
    assert months[-1] == "2025-12-01"


def test_month_starts_rolls_over_the_year():
    assert month_starts("2023-11-01", "2024-03-01") == [
        "2023-11-01",
        "2023-12-01",
        "2024-01-01",
        "2024-02-01",
    ]


def test_month_starts_skips_a_partial_first_month():
    assert month_starts("2023-01-15", "2023-04-01") == ["2023-02-01", "2023-03-01"]


@pytest.mark.parametrize("start, end", [("2023-01-01", "2023-01-01"), ("2024-01-01", "2023-01-01")])
def test_month_starts_is_empty_when_end_is_not_after_start(start, end):
    assert month_starts(start, end) == []


# --- anomaly ----------------------------------------------------------------------------


def test_anomaly_is_relative_to_the_median():
    np.testing.assert_allclose(anomaly([1890, 1900, 1910, 1950]), [-15, -5, 5, 45])


def test_anomaly_ignores_gaps():
    result = anomaly([1900, np.nan, 1910])
    np.testing.assert_allclose(result, [-5, np.nan, 5])


def test_anomaly_works_on_a_2d_grid():
    grid = np.array([[1880.0, 1900.0], [np.nan, 1920.0]])
    expected = np.array([[-20.0, 0.0], [np.nan, 20.0]])
    np.testing.assert_allclose(anomaly(grid), expected)


def test_anomaly_median_is_robust_to_one_extreme_pixel():
    # A single plume-like outlier should not shift the reference value
    values = [1900, 1901, 1899, 1900, 2400]
    assert anomaly(values)[0] == 0


# --- retrieval_threshold and mask_sparse ------------------------------------------------


def test_retrieval_threshold_is_a_share_of_the_median_count():
    # Median of [0, 10, 400, 400, 420] is 400
    assert retrieval_threshold([0, 10, 400, 400, 420], 0.25) == 100


def test_mask_sparse_drops_cells_below_the_threshold():
    values = np.array([[1900.0, 1910.0], [1920.0, 1930.0]])
    counts = np.array([[400, 99], [100, 0]])
    result = mask_sparse(values, counts, 100)
    np.testing.assert_allclose(result, [[1900.0, np.nan], [1920.0, np.nan]])


def test_mask_sparse_leaves_the_input_unchanged():
    values = np.array([1900.0, 1910.0])
    mask_sparse(values, [0, 400], 100)
    assert np.isfinite(values).all()


def test_masked_cells_do_not_shift_the_regional_median():
    # Two sparse, artefact-like cells would pull the median down if they were kept
    values = np.array([1940.0, 1950.0, 1960.0, 1800.0, 1810.0])
    counts = np.array([400, 400, 400, 10, 12])
    kept = mask_sparse(values, counts, retrieval_threshold(counts, 0.25))
    np.testing.assert_allclose(anomaly(kept), [-10.0, 0.0, 10.0, np.nan, np.nan])


# --- monthly_series -------------------------------------------------------------------

KEEP = np.array([[True, True], [False, True]])  # the bottom-left cell is too sparse to use


def test_monthly_series_averages_only_the_kept_cells():
    means = [[[1900.0, 1910.0], [1700.0, np.nan]]]  # the 1700 artefact sits in the dropped cell
    counts = [[[10, 12], [1, 0]]]
    df = monthly_series(["2023-01-01"], means, counts, KEEP)
    assert list(df.columns) == ["month", "xch4_ppb", "obs_per_pixel"]
    assert df.loc[0, "month"] == "2023-01"
    assert df.loc[0, "xch4_ppb"] == 1905.0
    assert df.loc[0, "obs_per_pixel"] == round((10 + 12 + 0) / 3, 2)


def test_monthly_series_keeps_months_without_data_as_gaps():
    means = [[[1920.0, 1920.0], [1920.0, 1920.0]], [[np.nan, np.nan], [1800.0, np.nan]]]
    counts = [[[5, 5], [5, 5]], [[0, 0], [2, 0]]]  # month 2 is cloudy except in the dropped cell
    df = monthly_series(["2023-01-01", "2023-02-01"], means, counts, KEEP)
    assert df["month"].tolist() == ["2023-01", "2023-02"]
    assert pd.isna(df.loc[1, "xch4_ppb"])
    assert df.loc[1, "obs_per_pixel"] == 0


def test_monthly_series_rounds_values():
    means = [[[1920.123456, 1920.123456], [0.0, 1920.123456]]]
    counts = [[[10, 11], [0, 12]]]
    df = monthly_series(["2023-01-01"], means, counts, KEEP)
    assert df.loc[0, "xch4_ppb"] == 1920.12
    assert df.loc[0, "obs_per_pixel"] == 11.0


def test_monthly_series_needs_one_grid_per_month():
    with pytest.raises(ValueError):
        monthly_series(["2023-01-01", "2023-02-01"], [[[1.0]]], [[[1]]], np.array([[True]]))


# --- annual_summary ---------------------------------------------------------------------


def test_annual_summary_counts_the_months_behind_each_mean():
    df = frame(
        [
            ("2023-11", 1920.0, 10),
            ("2023-12", 1930.0, 10),
            ("2024-01", 1940.0, 10),
            ("2024-02", np.nan, 0),  # no data: not counted, not averaged
        ]
    )
    summary = annual_summary(df)
    assert summary["year"].tolist() == ["2023", "2024"]
    assert summary["xch4_ppb"].tolist() == [1925.0, 1940.0]
    assert summary["months"].tolist() == [2, 1]


# --- plots ------------------------------------------------------------------------------


def test_plot_monthly_writes_a_png(tmp_path):
    df = frame([("2023-01", 1920.0, 10), ("2023-02", np.nan, 0), ("2023-03", 1925.0, 12)])
    path = tmp_path / "monthly.png"
    plot_monthly(df, path)
    assert path.read_bytes().startswith(b"\x89PNG")


def test_plot_anomaly_writes_a_png(tmp_path):
    grid = anomaly(np.array([[1900.0, 1910.0], [np.nan, 1930.0]]))
    path = tmp_path / "anomaly.png"
    plot_anomaly(grid, (52.5, 37.5, 55.5, 40.5), path, {"A town": (53.0, 39.0)})
    assert path.read_bytes().startswith(b"\x89PNG")
