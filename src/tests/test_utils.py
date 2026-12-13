#!/usr/bin/env python
#
# Author: Adrien CR Thob
# Copyright (C) 2026  Adrien CR Thob
#
# This file is part of the py-ananke project,
# <https://github.com/athob/py-ananke>, which is licensed
# under the GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later).
#
# The full copyright notice, including terms governing use, modification,
# and redistribution, is contained in the files LICENSE and COPYRIGHT,
# which can be found at the root of the source code distribution tree:
# - LICENSE <https://github.com/athob/py-ananke/blob/main/LICENSE>
# - COPYRIGHT <https://github.com/athob/py-ananke/blob/main/COPYRIGHT>
#
"""
Tests of the small utilities that need nothing but NumPy, SciPy and pandas: RecordingDataFrame (py-Galaxia-ananke's, which
the drivers make to find out which columns of a catalogue a function reads), clipped_arccos, and
LinearNDInterpolatorNNExtrapolator.
"""
import os
import warnings
from unittest import mock

import numpy as np
import pytest
from galaxia_ananke.utils import RecordingDataFrame as GalaxiaRecordingDataFrame
from scipy import interpolate

from ..ananke.utils import LinearNDInterpolatorNNExtrapolator, RecordingDataFrame, clipped_arccos, warnings_only_in_process


# -- RecordingDataFrame ---------------------------------------------------------------
# The class is py-Galaxia-ananke's, which tests it: what is tested here is what this package relies on.

def test_the_recording_frame_is_the_one_of_galaxia():
    assert RecordingDataFrame is GalaxiaRecordingDataFrame


def test_a_recording_frame_is_made_without_a_warning():
    # pandas warns when a frame gets an attribute that it takes for a column that someone forgot to make: the copy of the
    # class that this package had did, three times in every run, as the drivers make three frames
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        RecordingDataFrame({"age": [1, 2]})


def test_a_function_of_the_user_on_an_empty_frame_shows_which_columns_it_reads():
    # How the drivers use it: the function is run on an empty frame that has all the columns, to learn which ones it needs
    frame = RecordingDataFrame([], columns=["px", "py", "pz"], dtype=float)
    def function(df):
        df["radius"] = df["px"] + df["py"]
    function(frame)
    assert frame.record_of_all_used_keys == {"px", "py"}


# -- clipped_arccos -------------------------------------------------------------------

def test_the_cosine_of_a_few_ulps_above_one_gives_an_angle_of_zero_where_arccos_gives_nan():
    # What it is for: the dot product of two unit vectors, which rounding can leave a few ulps beyond 1
    above, below = np.nextafter(1.0, 2.0), np.nextafter(-1.0, -2.0)
    with np.errstate(invalid="ignore"):
        assert np.isnan(np.arccos(above)) and np.isnan(np.arccos(below))
    assert clipped_arccos(above) == 0.0
    assert clipped_arccos(below) == pytest.approx(np.pi)


def test_inside_its_range_it_is_arccos():
    cosines = np.linspace(-1.0, 1.0, 11)
    assert np.array_equal(clipped_arccos(cosines), np.arccos(cosines))


def test_an_array_keeps_its_shape_and_has_no_nan_whatever_it_holds():
    cosines = np.array([[-3.0, -1.0, 0.0], [0.5, 1.0, 7.0]])
    angles = clipped_arccos(cosines)
    assert angles.shape == cosines.shape and not np.isnan(angles).any()
    assert angles[0, 0] == pytest.approx(np.pi) and angles[1, 2] == 0.0


def test_a_number_gives_a_number():
    assert isinstance(clipped_arccos(0.5), float)


# -- LinearNDInterpolatorNNExtrapolator -----------------------------------------------

def plane(points):
    """A linear field, which the interpolation over the hull reproduces exactly."""
    points = np.asarray(points)
    return 2 * points[..., 0] + 3 * points[..., 1] + 1


@pytest.fixture
def grid():
    axis = np.linspace(0.0, 4.0, 5)
    x, y = np.meshgrid(axis, axis)
    return np.column_stack([x.ravel(), y.ravel()])


def nearest_values(grid, queries):
    """The value of plane at the point of the grid that is the nearest to each query."""
    distances = np.linalg.norm(grid[None, :, :] - queries[:, None, :], axis=2)
    return plane(grid[np.argmin(distances, axis=1)])


def test_inside_the_hull_it_interpolates_linearly(grid):
    interpolate = LinearNDInterpolatorNNExtrapolator(grid, plane(grid))
    queries = np.random.uniform(0.1, 3.9, size=(20, 2))
    assert interpolate(queries[:, 0], queries[:, 1]) == pytest.approx(plane(queries))


def test_outside_the_hull_it_takes_the_value_of_the_nearest_point(grid):
    interpolate = LinearNDInterpolatorNNExtrapolator(grid, plane(grid))
    queries = np.array([[10.0, 10.0], [-5.0, 2.1], [2.2, 9.0], [-1.0, -1.0]])
    result = interpolate(queries[:, 0], queries[:, 1])
    assert not np.isnan(result).any()
    assert result == pytest.approx(nearest_values(grid, queries))


def test_points_inside_and_outside_the_hull_can_be_given_in_one_call(grid):
    interpolate = LinearNDInterpolatorNNExtrapolator(grid, plane(grid))
    queries = np.array([[1.3, 2.2], [10.0, 10.0], [0.5, 0.5], [-5.0, 2.1]])
    result = interpolate(queries[:, 0], queries[:, 1])
    assert result.shape == (4,)
    assert result[[0, 2]] == pytest.approx(plane(queries[[0, 2]]))
    assert result[[1, 3]] == pytest.approx(nearest_values(grid, queries[[1, 3]]))


def test_the_points_can_be_given_as_one_array(grid):
    interpolate = LinearNDInterpolatorNNExtrapolator(grid, plane(grid))
    queries = np.array([[1.3, 2.2], [10.0, 10.0]])
    assert interpolate(queries) == pytest.approx([plane(queries[0]), nearest_values(grid, queries[1:])[0]])


def test_a_point_given_as_two_numbers_gives_its_value(grid):
    interpolate = LinearNDInterpolatorNNExtrapolator(grid, plane(grid))
    assert float(interpolate(1.3, 2.2)) == pytest.approx(plane([1.3, 2.2]))


def test_at_a_point_of_the_data_it_gives_the_value_of_the_data(grid):
    values = np.random.uniform(size=len(grid))
    interpolate = LinearNDInterpolatorNNExtrapolator(grid, values)
    assert interpolate(grid[:, 0], grid[:, 1]) == pytest.approx(values)


def test_values_with_several_columns_are_interpolated_column_by_column(grid):
    interpolate = LinearNDInterpolatorNNExtrapolator(grid, np.column_stack([plane(grid), -plane(grid)]))
    queries = np.array([[1.3, 2.2], [10.0, 10.0]])
    result = interpolate(queries[:, 0], queries[:, 1])
    assert result.shape == (2, 2)
    expected = np.array([plane(queries[0]), nearest_values(grid, queries[1:])[0]])
    assert result[:, 0] == pytest.approx(expected) and result[:, 1] == pytest.approx(-expected)


def test_a_keyword_that_scipy_knows_changes_nothing_for_a_field_that_is_linear(grid):
    queries = np.array([[1.3, 2.2], [10.0, 10.0]])
    plain = LinearNDInterpolatorNNExtrapolator(grid, plane(grid))(queries[:, 0], queries[:, 1])
    rescaled = LinearNDInterpolatorNNExtrapolator(grid, plane(grid), rescale=True)(queries[:, 0], queries[:, 1])
    assert rescaled == pytest.approx(plain)
    with pytest.raises(TypeError):
        LinearNDInterpolatorNNExtrapolator(grid, plane(grid), not_a_keyword=True)


def test_the_keywords_are_given_to_the_linear_and_to_the_nearest_neighbor_interpolators(grid):
    with mock.patch.object(interpolate, "LinearNDInterpolator") as linear, \
            mock.patch.object(interpolate, "NearestNDInterpolator") as nearest:
        LinearNDInterpolatorNNExtrapolator(grid, plane(grid), rescale=True)
    assert linear.call_args.kwargs == {"rescale": True} and nearest.call_args.kwargs == {"rescale": True}
    for made in (linear, nearest):
        assert made.call_args.args[0] is grid and np.array_equal(made.call_args.args[1], plane(grid))


if __name__ == '__main__':
    pass


# -- the warnings that only one process gives -----------------------------------------------------------------

def warn_in_context(pid, times=1):
    for _ in range(times):
        with warnings_only_in_process(pid):
            warnings.warn("a warning", UserWarning, stacklevel=1)                    # (always from the same line)


def test_the_process_that_is_asked_gives_its_warnings_once_for_each_line_as_any_other_does_and_the_others_give_none():
    with warnings.catch_warnings(record=True) as given:
        warnings.simplefilter("default")
        warn_in_context(os.getpid(), times=3)
    assert len(given) == 1                                                            # (the filters are not changed by the context)
    with warnings.catch_warnings(record=True) as given:
        warnings.simplefilter("always")
        warn_in_context(os.getpid() + 1, times=3)
    assert not given
    with warnings.catch_warnings(record=True) as given:
        warnings.simplefilter("always")
        warn_in_context(os.getpid(), times=3)
    assert len(given) == 3                                                            # (and it leaves the filters as they were)
