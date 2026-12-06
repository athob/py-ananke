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
Tests of LinearLOSGridInterpolatorExtrapolator, the interpolation of a map given as sightlines times distances (the dust maps
that the extinction is made from), and of _LinearLOSProfiles, the profiles along the sightlines that it is made of. They need
nothing but NumPy and SciPy, and are written from what the docstrings of the classes say they do.

The maps of the tests have a value of distance times a plane in longitude and latitude: the interpolation, which is linear
along a sightline and barycentric between three sightlines, has to give exactly that value anywhere inside the footprint.
"""
import numpy as np
import pytest

from ..ananke.utils import LinearLOSGridInterpolatorExtrapolator, _LinearLOSProfiles

Interpolator = LinearLOSGridInterpolatorExtrapolator


def plane(longitude, latitude):
    return 1.0 + 0.01 * np.asarray(longitude) + 0.02 * np.asarray(latitude)


def sky_map(longitudes, latitudes, distances, field=plane, offset=0.0):
    """The points of a map with a sightline at each (longitude, latitude) of a grid: their coordinates and the value
    offset + field(longitude, latitude) * distance."""
    lon, lat, dist = (a.ravel() for a in np.meshgrid(longitudes, latitudes, distances, indexing="ij"))
    return lon, lat, dist, offset + field(lon, lat) * dist


def cartesian(longitude, latitude, distance):
    """The cartesian coordinates of a direction in degrees and a distance, as the interpolator takes them."""
    lon, lat = np.radians(longitude), np.radians(latitude)
    distance = np.asarray(distance, dtype=float)
    return np.stack(np.broadcast_arrays(distance * np.cos(lat) * np.cos(lon), distance * np.cos(lat) * np.sin(lon),
                                        distance * np.sin(lat)), axis=-1)


LONGITUDES, LATITUDES, DISTANCES = np.arange(0.0, 41.0, 10.0), np.arange(-20.0, 21.0, 10.0), np.arange(1.0, 6.0)


@pytest.fixture
def points():
    return sky_map(LONGITUDES, LATITUDES, DISTANCES)


@pytest.fixture
def interpolate(points):
    return Interpolator(*points)


def interior_queries(n=200):
    """Directions strictly inside the footprint of the map above, and distances within the range of its points."""
    lon, lat = np.random.uniform(2.0, 38.0, n), np.random.uniform(-18.0, 18.0, n)
    distance = np.random.uniform(0.1, 5.0, n)
    return lon, lat, distance


# -- what it gives inside the footprint ------------------------------------------------

def test_at_the_points_of_the_map_it_gives_the_values_of_the_map(points, interpolate):
    lon, lat, dist, values = points
    assert interpolate(cartesian(lon, lat, dist)) == pytest.approx(values, rel=1e-9)


def test_between_three_sightlines_it_gives_a_plane_exactly_whatever_the_distance(interpolate):
    lon, lat, distance = interior_queries()
    assert interpolate(cartesian(lon, lat, distance)) == pytest.approx(distance * plane(lon, lat), rel=1e-9)


def test_the_value_at_the_center_is_where_every_sightline_starts():
    interpolate = Interpolator(*sky_map(LONGITUDES, LATITUDES, DISTANCES, offset=2.0), value_at_center=2.0)
    lon, lat, distance = interior_queries()
    assert interpolate(cartesian(lon, lat, distance)) == pytest.approx(2.0 + distance * plane(lon, lat), rel=1e-9)
    assert interpolate(np.zeros(3)) == pytest.approx(2.0)


def test_a_query_at_the_center_gives_the_value_at_the_center_and_nothing_else(interpolate):
    assert interpolate(0.0, 0.0, 0.0) == 0.0
    assert interpolate(np.zeros((2, 3))).tolist() == [0.0, 0.0]


def test_a_point_of_a_sightline_at_the_center_supersedes_the_value_at_the_center():
    lon, lat, dist, values = sky_map(LONGITUDES, LATITUDES, np.array([0.0, 1.0, 2.0]), offset=5.0)
    interpolate = Interpolator(lon, lat, dist, values, value_at_center=-100.0)       # 5 at the center, at every sightline
    assert interpolate(cartesian(20.0, 0.0, 0.0001)) == pytest.approx(5.0, abs=1e-3)


def test_the_values_along_a_direction_are_linear_between_the_points_of_the_sightlines():
    # a sightline of 10, 30 at the distances 1, 3: 20 at the distance 2, wherever the direction is
    rng = np.random.default_rng(1)
    lon, lat = np.meshgrid(LONGITUDES, LATITUDES, indexing="ij")
    levels = rng.uniform(1.0, 2.0, lon.size)
    lon, lat = np.repeat(lon.ravel(), 2), np.repeat(lat.ravel(), 2)
    interpolate = Interpolator(lon, lat, np.tile([1.0, 3.0], levels.size), np.stack([levels, 3 * levels], axis=1).ravel())
    here = interpolate(cartesian(LONGITUDES[1], LATITUDES[2], np.array([1.0, 2.0, 3.0])))
    assert here[1] == pytest.approx((here[0] + here[2]) / 2) and here[2] == pytest.approx(3 * here[0])


def test_values_that_increase_along_every_sightline_increase_along_every_direction():
    # What it keeps, as column densities do: the values do not decrease with the distance
    rng = np.random.default_rng(2)
    lon, lat, dist, _ = sky_map(LONGITUDES, LATITUDES, DISTANCES)
    n = len(LONGITUDES) * len(LATITUDES)
    values = np.concatenate([np.cumsum(rng.uniform(0.0, 1.0, DISTANCES.size)) for _ in range(n)])
    interpolate = Interpolator(lon, lat, dist, values)
    directions_lon, directions_lat, _ = interior_queries(30)
    along = np.linspace(0.05, 8.0, 80)
    for l, b in zip(directions_lon, directions_lat):
        assert (np.diff(interpolate(cartesian(l, b, along))) >= -1e-12).all()


def test_the_points_can_be_given_in_any_order(points, interpolate):
    shuffled = np.random.permutation(len(points[0]))
    other = Interpolator(*(a[shuffled] for a in points))
    lon, lat, distance = interior_queries()
    queries = cartesian(lon, lat, distance)
    assert other(queries) == pytest.approx(interpolate(queries), rel=1e-12)


def test_sightlines_given_by_identifiers_are_those_that_their_positions_identify(points, interpolate):
    lon, lat, dist, values = points
    identifiers = np.array([f"{a}/{b}" for a, b in zip(lon, lat)])
    named = Interpolator(lon, lat, dist, values, sightlines=identifiers)
    lons, lats, distance = interior_queries()
    queries = cartesian(lons, lats, distance)
    assert named(queries) == pytest.approx(interpolate(queries), rel=1e-12)


def test_the_triangulation_does_not_depend_on_the_identifiers_given_to_the_sightlines(points):
    # Four neighboring sightlines of a regular grid are on a circle, so that two triangulations are as good, and the same one
    # has to be made whatever the identifiers are. A map whose values are not a plane tells which one was made
    lon, lat, dist, _ = points
    n = len(LONGITUDES) * len(LATITUDES)
    rng = np.random.default_rng(3)
    values = np.concatenate([np.cumsum(rng.uniform(0.1, 1.0, DISTANCES.size)) for _ in range(n)])
    lons, lats, distance = interior_queries()
    queries = cartesian(lons, lats, distance)
    expected = Interpolator(lon, lat, dist, values)(queries)
    for seed in range(3):
        identifiers = np.random.default_rng(seed).permutation(n)[np.repeat(np.arange(n), DISTANCES.size)]
        scrambled = Interpolator(lon, lat, dist, values, sightlines=identifiers)
        assert scrambled(queries) == pytest.approx(expected, rel=1e-12), seed


def test_a_few_queries_at_a_time_give_what_all_at_once_give(monkeypatch, interpolate):
    lon, lat, distance = interior_queries(60)
    queries = cartesian(lon, lat, distance)
    all_at_once = interpolate(queries)
    monkeypatch.setattr(Interpolator, "_QUERY_CHUNK_SIZE", 7)
    assert interpolate(queries) == pytest.approx(all_at_once, rel=1e-14)


# -- beyond the points of a sightline, and outside the footprint ----------------------------

def test_beyond_the_last_point_of_a_sightline_the_value_of_that_point_is_held(interpolate):
    lon, lat, _ = interior_queries(30)
    last = 5.0 * plane(lon, lat)
    assert interpolate(cartesian(lon, lat, 7.0)) == pytest.approx(last, rel=1e-9)
    assert interpolate(cartesian(lon, lat, 500.0)) == pytest.approx(last, rel=1e-9)


def test_without_the_extrapolation_beyond_the_last_point_is_nan_and_inside_it_is_not(points):
    interpolate = Interpolator(*points, extrapolator=False)
    lon, lat, _ = interior_queries(30)
    assert np.isnan(interpolate(cartesian(lon, lat, 7.0))).all()
    assert interpolate(cartesian(lon, lat, 3.0)) == pytest.approx(3.0 * plane(lon, lat), rel=1e-9)


@pytest.mark.parametrize("longitude, latitude", [(60.0, 0.0), (20.0, 40.0), (-30.0, -5.0), (170.0, 0.0)])
def test_a_direction_outside_every_triangle_takes_the_value_at_the_center(interpolate, longitude, latitude):
    assert interpolate(cartesian(longitude, latitude, 3.0)) == 0.0


def test_a_direction_outside_every_triangle_takes_the_miss_value_if_there_is_one(points):
    lon, lat, dist, values = points
    queries = cartesian(np.array([60.0, 20.0]), np.array([0.0, 0.0]), 3.0)
    inside = pytest.approx(3.0 * plane(20.0, 0.0))
    assert Interpolator(lon, lat, dist, values, value_at_center=1.5)(queries).tolist() == [1.5, inside]
    assert Interpolator(lon, lat, dist, values, miss_value=-1.0)(queries).tolist() == [-1.0, inside]


def test_without_the_extrapolation_a_direction_outside_every_triangle_is_nan(points):
    interpolate = Interpolator(*points, extrapolator=False)
    assert np.isnan(interpolate(cartesian(60.0, 0.0, 3.0)))


def test_a_footprint_that_has_a_hole_is_the_convex_hull_unless_the_longest_edge_is_limited():
    lon, lat = np.meshgrid(LONGITUDES, LATITUDES, indexing="ij")
    keep = ~((lon.ravel() == 20.0) & (lat.ravel() == 0.0))              # the sightline at the middle of the map is missing
    points = [a[np.repeat(keep, DISTANCES.size)] for a in sky_map(LONGITUDES, LATITUDES, DISTANCES)]
    in_the_hole, elsewhere = cartesian(20.0, 0.0, 3.0), cartesian(5.0, 5.0, 3.0)
    covered = Interpolator(*points)
    assert covered(in_the_hole) == pytest.approx(3.0 * plane(20.0, 0.0), rel=1e-9)
    limited = Interpolator(*points, max_edge_in_spacings=1.5)
    assert limited(in_the_hole) == 0.0                                         # the triangles that span the hole are left out
    assert limited(elsewhere) == pytest.approx(3.0 * plane(5.0, 5.0), rel=1e-9)


# -- the ways of asking ----------------------------------------------------------------

def test_the_points_can_be_given_as_one_array_or_one_array_per_coordinate(interpolate):
    lon, lat, distance = interior_queries(10)
    queries = cartesian(lon, lat, distance)
    as_one_array = interpolate(queries)
    assert as_one_array.shape == (10,)
    assert interpolate(queries[:, 0], queries[:, 1], queries[:, 2]) == pytest.approx(as_one_array, rel=1e-14)


def test_the_result_has_the_shape_of_the_queries_without_the_coordinates(interpolate):
    lon, lat, distance = interior_queries(24)
    queries = cartesian(lon, lat, distance).reshape(2, 3, 4, 3)
    result = interpolate(queries)
    assert result.shape == (2, 3, 4)
    assert result.ravel() == pytest.approx(interpolate(queries.reshape(-1, 3)), rel=1e-14)


def test_a_point_given_as_three_numbers_gives_a_zero_dimensional_array(interpolate):
    x, y, z = cartesian(20.0, 0.0, 2.0)
    result = interpolate(float(x), float(y), float(z))
    assert isinstance(result, np.ndarray) and result.ndim == 0
    assert float(result) == pytest.approx(2.0 * plane(20.0, 0.0))


def test_a_flat_array_of_coordinates_is_taken_as_rows_of_three_coordinates(interpolate):
    one, two = cartesian(20.0, 0.0, 2.0), cartesian(10.0, 10.0, 3.0)
    assert interpolate(one).shape == (1,)                          # one point
    flat = np.concatenate([one, two])                              # six numbers: two points
    assert flat.shape == (6,) and interpolate(flat) == pytest.approx(interpolate(np.stack([one, two])), rel=1e-14)


@pytest.mark.parametrize("query", [[np.nan, 0.0, 1.0], [np.inf, 0.0, 1.0], [0.0, -np.inf, 1.0], [0.0, 0.0, np.nan]])
def test_a_query_that_has_a_coordinate_that_is_not_finite_gives_nan(interpolate, query):
    assert np.isnan(interpolate(np.array([query])).item())


# -- the longitude seam ------------------------------------------------------------------

def test_sightlines_on_both_sides_of_the_seam_are_interpolated_across_it():
    # the map is between the longitudes 150 and 210 (-150), with a gap elsewhere: the seam, at 180, is moved into that gap
    longitudes = np.arange(150.0, 211.0, 10.0)
    # (the plane is a function of the longitude as it is given)
    interpolate = Interpolator(*sky_map(longitudes, LATITUDES, DISTANCES))
    lon, lat = np.random.uniform(152.0, 208.0, 60), np.random.uniform(-18.0, 18.0, 60)
    assert interpolate(cartesian(lon, lat, 2.5)) == pytest.approx(2.5 * plane(lon, lat), rel=1e-9)
    across = np.array([179.9, 180.1])
    assert interpolate(cartesian(across, 0.0, 2.5)) == pytest.approx(2.5 * plane(across, 0.0), rel=1e-9)


def test_the_longitudes_are_taken_modulo_a_turn():
    first = sky_map(LONGITUDES, LATITUDES, DISTANCES)
    shifted = (first[0] + 720.0, *first[1:])
    queries = cartesian(*(np.array([a]) for a in (12.0, 3.0, 2.0)))
    assert Interpolator(*shifted)(queries) == pytest.approx(Interpolator(*first)(queries), rel=1e-12)


def test_a_map_of_the_whole_sky_is_interpolated_all_around_the_seam():
    # sightlines every 10 degrees all around: no gap at the seam, so the sightlines near it are copied on its other side.
    # The map has a value that only depends on the latitude, so that it is the same wherever it is read, on either side of
    # the seam
    longitudes, latitudes = np.arange(0.0, 360.0, 10.0), np.arange(-60.0, 61.0, 20.0)
    field = lambda lon, lat: 1.0 + 0.02 * lat
    interpolate = Interpolator(*sky_map(longitudes, latitudes, np.arange(1.0, 4.0), field=field))
    lon = np.arange(0.0, 360.0, 3.7)
    for lat in (-47.0, -13.0, 0.5, 22.0, 51.0):
        assert interpolate(cartesian(lon, lat, 2.0)) == pytest.approx(2.0 * field(lon, lat), rel=1e-9), lat


# -- what it refuses ----------------------------------------------------------------------

def test_arrays_of_different_lengths_are_refused(points):
    lon, lat, dist, values = points
    with pytest.raises(ValueError, match="same length"):
        Interpolator(lon, lat, dist[:-1], values)
    with pytest.raises(ValueError, match="same length"):
        Interpolator(lon.reshape(-1, 1), lat, dist, values)


@pytest.mark.parametrize("change, message", [
    (lambda lon, lat, dist, values: (lon, np.where(lat == 20.0, 91.0, lat), dist, values), "latitudes within"),
    (lambda lon, lat, dist, values: (np.where(lon == 10.0, np.nan, lon), lat, dist, values), "longitudes must be finite"),
    (lambda lon, lat, dist, values: (lon, lat, np.where(dist == 2.0, -1.0, dist), values), "non-negative"),
    (lambda lon, lat, dist, values: (lon, lat, dist, np.where(dist == 2.0, np.nan, values)), "values finite"),
])
def test_data_that_are_not_valid_are_refused(points, change, message):
    with pytest.raises(ValueError, match=message):
        Interpolator(*change(*points))


def test_a_sightline_that_has_points_in_two_directions_is_refused(points):
    lon, lat, dist, values = points
    sightlines = np.repeat(np.arange(len(LONGITUDES) * len(LATITUDES)), DISTANCES.size)
    sightlines[-1] = 0                                          # the last point is in the direction of the first sightline
    with pytest.raises(ValueError, match="same longitude and latitude"):
        Interpolator(lon, lat, dist, values, sightlines=sightlines)


@pytest.mark.parametrize("longitudes, latitudes", [
    ([0.0, 10.0], [0.0, 0.0]),                 # two sightlines
    ([0.0, 10.0, 20.0], [5.0, 5.0, 5.0]),      # three, aligned
])
def test_fewer_than_three_sightlines_or_sightlines_that_are_aligned_are_refused(longitudes, latitudes):
    n = len(longitudes)
    with pytest.raises(ValueError, match="at least 3 not all aligned"):
        Interpolator(longitudes, latitudes, np.ones(n), np.ones(n))


@pytest.mark.parametrize("edge", [0.0, -1.0])
def test_a_longest_edge_that_is_not_positive_is_refused(points, edge):
    with pytest.raises(ValueError, match="must be positive"):
        Interpolator(*points, max_edge_in_spacings=edge)


# -- the profiles along the sightlines ----------------------------------------------------------

def test_a_profile_goes_linearly_from_the_center_through_its_points_and_holds_the_last_value():
    profiles = _LinearLOSProfiles([0, 0], [1.0, 3.0], [10.0, 30.0])
    result = profiles(np.zeros(6, dtype=int), np.array([0.0, 0.5, 1.0, 2.0, 3.0, 9.0]))
    assert result.tolist() == pytest.approx([0.0, 5.0, 10.0, 20.0, 30.0, 30.0])


def test_a_profile_is_nan_beyond_its_last_point_if_it_does_not_extrapolate():
    profiles = _LinearLOSProfiles([0, 0], [1.0, 3.0], [10.0, 30.0], extrapolate=False)
    result = profiles(np.zeros(3, dtype=int), np.array([2.0, 3.0, 3.5]))
    assert result[:2].tolist() == pytest.approx([20.0, 30.0]) and np.isnan(result[2])


def test_a_profile_starts_from_the_value_at_the_center_that_it_is_given():
    profiles = _LinearLOSProfiles([0], [2.0], [10.0], value_at_center=4.0)
    assert profiles(np.zeros(3, dtype=int), np.array([0.0, 1.0, 2.0])).tolist() == pytest.approx([4.0, 7.0, 10.0])


def test_a_point_at_the_center_supersedes_the_value_at_the_center():
    profiles = _LinearLOSProfiles([0, 0], [0.0, 2.0], [7.0, 11.0], value_at_center=100.0)
    assert profiles(np.zeros(3, dtype=int), np.array([0.0, 1.0, 2.0])).tolist() == pytest.approx([7.0, 9.0, 11.0])


def test_two_points_at_the_same_distance_make_a_step_there_from_the_lower_value_to_the_higher_one():
    profiles = _LinearLOSProfiles([0, 0], [1.0, 1.0], [6.0, 4.0])          # given in the wrong order, to see them sorted
    below, at, above = profiles(np.zeros(3, dtype=int), np.array([1.0 - 1e-6, 1.0, 1.0 + 1e-6]))
    assert below == pytest.approx(4.0, abs=1e-4) and above == pytest.approx(6.0)
    assert at in (4.0, 6.0)


def test_each_sightline_has_its_own_profile_and_the_numbers_follow_the_order_of_the_identifiers():
    profiles = _LinearLOSProfiles(["b", "b", "a", "a"], [1.0, 2.0, 1.0, 2.0], [1.0, 2.0, 10.0, 20.0])
    assert profiles.sightline_ids.tolist() == ["a", "b"]
    result = profiles(np.array([0, 1, 0, 1]), np.array([1.5, 1.5, 0.5, 0.5]))
    assert result.tolist() == pytest.approx([15.0, 1.5, 5.0, 0.5])


def test_a_profile_with_a_single_point_is_a_straight_line_from_the_center_that_holds_its_value():
    profiles = _LinearLOSProfiles([3], [4.0], [8.0])
    assert profiles(np.zeros(3, dtype=int), np.array([2.0, 4.0, 40.0])).tolist() == pytest.approx([4.0, 8.0, 8.0])


@pytest.mark.parametrize("sightlines, distances, values", [
    ([0, 0], [1.0, -1.0], [1.0, 2.0]),
    ([0, 0], [1.0, np.inf], [1.0, 2.0]),
    ([0, 0], [1.0, 2.0], [1.0, np.nan]),
    ([0], [1.0, 2.0], [1.0, 2.0]),
])
def test_profiles_of_data_that_are_not_valid_are_refused(sightlines, distances, values):
    with pytest.raises(ValueError):
        _LinearLOSProfiles(sightlines, distances, values)


if __name__ == '__main__':
    pass
