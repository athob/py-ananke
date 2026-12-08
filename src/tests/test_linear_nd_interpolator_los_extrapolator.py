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
Tests of LinearNDInterpolatorLOSExtrapolator, the linear interpolation over the convex hull of scattered points, with an
extrapolation along the lines of sight (the lines from the center) beyond it, that the extinction is made from. They are
written from what the docstrings of the class and of its helpers say they do.

The interpolation is checked on fields that it has to reproduce exactly, and the extrapolation on the value that a line of
sight has where it leaves the hull: a linear field on points that are all on the hull has, there, a value that is known, and a
map whose values only depend on the distance, or on the distance and an angle, is the same where it is held beyond its last
layer. Where a result depends on rounding (a query exactly on the edge of a footprint) no test relies on it.
"""
import itertools
import warnings

import numpy as np
import pytest
from scipy import interpolate, spatial

from ..ananke.utils import LinearNDInterpolatorLOSExtrapolator as Interpolator


# -- the data of the tests --------------------------------------------------------------

def cartesian(longitude, latitude, distance):
    """The cartesian coordinates of a direction in degrees and a distance."""
    lon, lat = np.radians(longitude), np.radians(latitude)
    distance = np.asarray(distance, dtype=float)
    return np.stack(np.broadcast_arrays(distance * np.cos(lat) * np.cos(lon), distance * np.cos(lat) * np.sin(lon),
                                        distance * np.sin(lat)), axis=-1)


def sky_grid(longitudes, latitudes, distances):
    """The coordinates of the points of a grid of sightlines times distances, as flat arrays."""
    return tuple(a.ravel() for a in np.meshgrid(longitudes, latitudes, distances, indexing="ij"))


def directions(n, rng):
    """Unit vectors in any direction."""
    vectors = rng.normal(size=(n, 3))
    return vectors / np.linalg.norm(vectors, axis=1)[:, None]


FIELD = np.array([0.7, -1.3, 0.4])                    # a linear field is a . x + c


@pytest.fixture
def ball():
    """Points that are all on a sphere, so that all are vertices of the hull, which has the center inside."""
    return directions(60, np.random.default_rng(0))


def exit_distance(hull, direction):
    """Where the line of sight from the origin in that direction leaves a hull that has the origin inside, from the equations
    of its faces: the nearest plane that it moves out through."""
    normals, offsets = hull.equations[:, :3], hull.equations[:, 3]
    dots = normals @ direction
    out = dots > 1e-12
    return np.min(-offsets[out] / dots[out])


# -- the cartesian interpolation, on points that are all on the hull --------------------------

def test_at_the_points_of_the_data_it_gives_the_values_of_the_data(ball):
    interpolate_ = Interpolator(ball, ball @ FIELD)
    assert interpolate_(ball) == pytest.approx(ball @ FIELD, abs=1e-12)


def test_inside_the_hull_it_gives_a_linear_field_exactly():
    points = directions(60, np.random.default_rng(0))
    rng = np.random.default_rng(1)
    queries = directions(200, rng) * rng.uniform(0.05, 0.5, 200)[:, None]
    assert Interpolator(points, points @ FIELD)(queries) == pytest.approx(queries @ FIELD, abs=1e-12)


def test_the_value_at_the_center_is_added_to_the_data_and_a_query_at_the_center_gives_it(ball):
    c = 0.5
    interpolate_ = Interpolator(ball, ball @ FIELD + c, value_at_center=c)
    queries = directions(50, np.random.default_rng(2)) * np.random.default_rng(3).uniform(0.05, 0.5, 50)[:, None]
    assert interpolate_(queries) == pytest.approx(queries @ FIELD + c, abs=1e-12)
    assert interpolate_(np.zeros(3)) == pytest.approx(c)


def test_beyond_the_hull_a_query_takes_the_value_where_its_line_of_sight_leaves_it(ball):
    # A linear field is a.x on the hull, which is the value at the point where the line of sight leaves it, at alpha times the
    # direction, whatever the distance that the query is at beyond it
    interpolate_ = Interpolator(ball, ball @ FIELD + 0.5, value_at_center=0.5)
    hull = spatial.ConvexHull(np.vstack([np.zeros(3), ball]))
    along = directions(50, np.random.default_rng(4))
    alpha = np.array([exit_distance(hull, u) for u in along])
    for beyond in (1.5, 4.0, 100.0):
        queries = along * (alpha * beyond)[:, None]
        assert interpolate_(queries) == pytest.approx(alpha * (along @ FIELD) + 0.5, abs=1e-12), beyond


def test_the_value_of_the_last_data_point_along_a_line_of_sight_is_carried_out_to_the_hull():
    # What the docstring says it is for: a query beyond the data takes the value of the last data point on its line of sight,
    # and not a value interpolated across the large faces of the hull. The face of this octahedron that the line of sight
    # leaves through is at 5.77, and the last data point on the line is at 3
    along = np.ones(3) / np.sqrt(3.0)
    octahedron = np.vstack([np.eye(3), -np.eye(3)]) * 10.0
    nearby = np.array([[1.0, 0.9, 1.1], [1.9, 2.2, 2.0]]) / np.sqrt(3.0)      # a little off the line of sight, and closer in
    line = np.array([1.0, 2.0, 3.0])[:, None] * along
    points = np.vstack([octahedron, nearby, line])
    values = np.concatenate([np.full(6, 100.0), [50.0, 60.0], [1.0, 2.0, 3.0]])
    interpolate_ = Interpolator(points, values)
    assert interpolate_(3.0 * along) == pytest.approx(3.0)
    for beyond in (6.5, 8.0, 100.0):
        assert interpolate_(beyond * along) == pytest.approx(3.0), beyond


def test_a_line_of_sight_that_does_not_reach_the_hull_takes_the_miss_value():
    rng = np.random.default_rng(6)
    cloud = rng.uniform(0.5, 2.0, (60, 3))                           # all in one octant: the center is a vertex of the hull
    interpolate_ = Interpolator(cloud, np.full(60, 3.0), value_at_center=3.0, miss_value=-5.0)
    toward = np.array([[0.3, 0.3, 0.3], [1.0, 1.0, 1.0], [9.0, 9.0, 9.0]])
    away = np.array([[-1.0, -1.0, -1.0], [-9.0, -9.0, -9.0], [1.0, -1.0, 0.0]])
    assert interpolate_(toward) == pytest.approx([3.0, 3.0, 3.0], abs=1e-12)
    assert interpolate_(away).tolist() == [-5.0, -5.0, -5.0]


def test_a_hull_with_flat_faces_gives_a_linear_field_exactly_beyond_it_along_its_faces_edges_and_corners():
    # The 8 vertices of a cube, whose faces are flat and whose points are on a sphere: the line of sight leaves it through a
    # face, on an edge between two faces, or at a corner, and the value is that of the field there, a . x
    cube = np.array(list(itertools.product([-1.0, 1.0], repeat=3)))
    interpolate_ = Interpolator(cube, cube @ FIELD)
    for direction in [(1, 0, 0), (0, 0, -1), (1, 1, 0), (1, 0, 1), (0, 1, 1),
                      (1, -1, 0), (1, 1, 1), (-1, 1, -1), (2, 1, 0), (1, 2, 3)]:
        u = np.array(direction, dtype=float) / np.linalg.norm(direction)
        alpha = 1.0 / np.abs(u).max()                                    # where it leaves the cube
        for beyond in (1.5, 5.0):
            assert interpolate_(u * alpha * beyond) == pytest.approx(alpha * (u @ FIELD), abs=1e-12), (direction, beyond)


def test_a_query_at_the_center_does_not_change_the_result_of_the_other_queries(ball):
    interpolate_ = Interpolator(ball, ball @ FIELD, miss_value=-99.0)
    # in about the same direction as the center, which counts as longitude 0 and latitude 0: the same group of lines of sight
    others = np.array([[0.30, 0.10, 0.05], [0.20, 0.08, 0.02], [0.45, 0.05, 0.10], [3.0, 0.6, 0.3], [9.0, 1.5, 0.9]])
    with_the_center = interpolate_(np.vstack([np.zeros(3), others]))
    assert with_the_center[1:] == pytest.approx(interpolate_(others), abs=1e-12)
    assert (with_the_center[1:3] != -99.0).all()                                 # (those inside the data are not misses)


def test_the_queries_at_the_center_among_others_anywhere_in_the_array_do_not_change_the_others(ball):
    interpolate_ = Interpolator(ball, ball @ FIELD, miss_value=-99.0)
    rng = np.random.default_rng(21)
    others = directions(60, rng) * rng.uniform(0.05, 4.0, 60)[:, None]
    expected = interpolate_(others)
    for positions in ([0], [30], [60], [0, 7, 7, 31, 60]):                      # the center, once or often, anywhere
        queries = np.insert(others, positions, 0.0, axis=0)
        result = interpolate_(queries)
        is_center = np.all(queries == 0.0, axis=1)
        assert result[~is_center] == pytest.approx(expected, abs=1e-12), positions
        assert result[is_center] == pytest.approx(np.zeros(is_center.sum()), abs=1e-9), positions   # (0 at the center)


def test_a_query_at_the_center_does_not_warn(ball):
    interpolate_ = Interpolator(ball, ball @ FIELD, value_at_center=2.0)
    with warnings.catch_warnings():
        warnings.simplefilter("error")                                           # (no division by the distance of the center)
        result = interpolate_(np.array([[0.0, 0.0, 0.0], [0.3, 0.1, 0.05]]))
    assert result[0] == pytest.approx(2.0, abs=1e-12)                            # (the value at the center)


def test_queries_that_are_all_at_the_center_all_have_the_value_there_without_a_warning():
    cloud = np.random.default_rng(22).uniform(0.5, 2.0, (60, 3))
    interpolate_ = Interpolator(cloud, np.full(60, 3.0), value_at_center=1.0)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert interpolate_(np.zeros((4, 3))).tolist() == [1.0] * 4


def test_the_miss_value_is_the_value_at_the_center_unless_it_is_given():
    cloud = np.random.default_rng(6).uniform(0.5, 2.0, (60, 3))
    interpolate_ = Interpolator(cloud, np.full(60, 3.0), value_at_center=1.0)
    assert interpolate_(np.array([[-1.0, -1.0, -1.0]])).tolist() == [1.0]


def test_a_data_point_at_the_center_supersedes_the_value_at_the_center(ball):
    points = np.vstack([ball, np.zeros(3)])
    interpolate_ = Interpolator(points, np.append(ball @ FIELD, 10.0), value_at_center=-1.0)
    assert interpolate_(np.zeros(3)) == pytest.approx(10.0)


def test_the_points_can_be_given_in_any_order(ball):
    values = np.random.default_rng(7).uniform(size=len(ball))        # not a field that any triangulation gives alike
    queries = directions(100, np.random.default_rng(8)) * np.random.default_rng(9).uniform(0.05, 1.8, 100)[:, None]
    expected = Interpolator(ball, values)(queries)
    shuffled = np.random.default_rng(10).permutation(len(ball))
    assert Interpolator(ball[shuffled], values[shuffled])(queries) == pytest.approx(expected, abs=1e-12)


def test_a_few_lines_of_sight_at_a_time_give_what_all_at_once_give(monkeypatch, ball):
    interpolate_ = Interpolator(ball, np.random.default_rng(7).uniform(size=len(ball)))
    queries = directions(120, np.random.default_rng(8)) * np.random.default_rng(9).uniform(0.05, 4.0, 120)[:, None]
    expected = interpolate_(queries)
    monkeypatch.setattr(Interpolator, "_LOS_GROUPING_CELL_SIZE", 5.0)       # many more groups of lines of sight...
    monkeypatch.setattr(Interpolator, "_LOS_CHUNK_MAX_ELEMENTS", 1)         # ... each of them in chunks of a single query
    assert interpolate_(queries) == pytest.approx(expected, abs=1e-12)


# -- without the extrapolation ---------------------------------------------------------------

def test_without_the_extrapolation_it_is_the_linear_interpolation_of_scipy_over_the_data_and_the_center():
    rng = np.random.default_rng(11)
    cloud, values = rng.uniform(0.5, 2.0, (60, 3)), rng.uniform(size=60)
    ours = Interpolator(cloud, values, value_at_center=0.25, extrapolator=False)
    scipys = interpolate.LinearNDInterpolator(np.vstack([np.zeros(3), cloud]), np.append(0.25, values))
    weights = rng.dirichlet(np.ones(4), size=100)                     # queries inside the hull: between data points
    queries = np.einsum("qk,qkd->qd", weights, cloud[rng.integers(0, 60, (100, 4))])
    assert ours(queries) == pytest.approx(scipys(queries), abs=1e-12)


def test_without_the_extrapolation_a_query_outside_the_hull_is_nan_or_the_fill_value():
    cloud = np.random.default_rng(11).uniform(0.5, 2.0, (60, 3))
    outside = np.array([[-1.0, -1.0, -1.0], [9.0, 9.0, 9.0]])
    assert np.isnan(Interpolator(cloud, np.ones(60), extrapolator=False)(outside)).all()
    assert Interpolator(cloud, np.ones(60), extrapolator=False, fill_value=-9.0)(outside).tolist() == [-9.0, -9.0]


def test_without_the_extrapolation_and_in_cartesian_coordinates_any_number_of_coordinates_is_accepted():
    rng = np.random.default_rng(12)
    points, values = rng.uniform(1.0, 2.0, (30, 2)), rng.uniform(size=30)
    ours = Interpolator(points, values, extrapolator=False)
    scipys = interpolate.LinearNDInterpolator(np.vstack([np.zeros(2), points]), np.append(0.0, values))
    queries = np.einsum("qk,qkd->qd", rng.dirichlet(np.ones(3), size=40), points[rng.integers(0, 30, (40, 3))])
    assert ours(queries) == pytest.approx(scipys(queries), abs=1e-12)


def test_the_keywords_are_given_to_scipy_when_it_does_not_extrapolate(ball):
    queries = directions(20, np.random.default_rng(13)) * 0.3
    plain = Interpolator(ball, ball @ FIELD, extrapolator=False)(queries)
    assert Interpolator(ball, ball @ FIELD, extrapolator=False, rescale=True)(queries) == pytest.approx(plain, abs=1e-12)


# -- the ways of asking ----------------------------------------------------------------------

def test_the_points_can_be_given_as_one_array_or_one_array_per_coordinate(ball):
    interpolate_ = Interpolator(ball, ball @ FIELD)
    queries = directions(10, np.random.default_rng(14)) * 0.3
    assert interpolate_(queries).shape == (10,)
    assert interpolate_(queries[:, 0], queries[:, 1], queries[:, 2]) == pytest.approx(interpolate_(queries), abs=1e-14)


def test_the_result_has_the_shape_of_the_queries_without_the_coordinates(ball):
    interpolate_ = Interpolator(ball, ball @ FIELD)
    queries = (directions(24, np.random.default_rng(14)) * 0.3).reshape(2, 3, 4, 3)
    assert interpolate_(queries).shape == (2, 3, 4)
    assert interpolate_(queries).ravel() == pytest.approx(interpolate_(queries.reshape(-1, 3)), abs=1e-14)


def test_a_point_given_as_three_numbers_gives_a_zero_dimensional_array(ball):
    result = Interpolator(ball, ball @ FIELD)(0.1, 0.2, 0.3)
    assert isinstance(result, np.ndarray) and result.ndim == 0
    assert float(result) == pytest.approx(np.array([0.1, 0.2, 0.3]) @ FIELD)


def test_a_flat_array_of_coordinates_is_taken_as_rows_of_three(ball):
    interpolate_ = Interpolator(ball, ball @ FIELD)
    one, two = np.array([0.1, 0.2, 0.3]), np.array([-0.2, 0.1, 0.0])
    assert interpolate_(one).shape == (1,)
    assert interpolate_(np.concatenate([one, two])) == pytest.approx(interpolate_(np.stack([one, two])), abs=1e-14)


def test_a_query_that_has_a_coordinate_that_is_not_finite_gives_nan_and_the_others_are_not_affected(ball):
    interpolate_ = Interpolator(ball, ball @ FIELD)
    queries = np.array([[0.1, 0.2, 0.3], [np.nan, 0.0, 1.0], [0.0, np.inf, 0.0], [-0.2, 0.1, 0.0]])
    result = interpolate_(queries)
    assert np.isnan(result[[1, 2]]).all()
    assert result[[0, 3]] == pytest.approx(queries[[0, 3]] @ FIELD, abs=1e-12)
    assert np.isnan(interpolate_(np.array([[np.nan, 0.0, 0.0]]))).all()                  # and nothing but non-finite queries


# -- what it refuses ---------------------------------------------------------------------------------

@pytest.mark.parametrize("keywords, message", [
    ({"rescale": True}, "rescale=True is not supported"),
    ({"fill_value": 0.0}, "fill_value must be nan"),
])
def test_what_the_extrapolation_does_not_support_is_refused(ball, keywords, message):
    with pytest.raises(ValueError, match=message):
        Interpolator(ball, ball @ FIELD, **keywords)


def test_the_fill_value_nan_is_accepted_with_the_extrapolation(ball):
    Interpolator(ball, ball @ FIELD, fill_value=np.nan)


def test_an_angular_scale_is_refused_unless_the_coordinates_are_spherical(ball):
    with pytest.raises(ValueError, match="angular_scale only applies"):
        Interpolator(ball, ball @ FIELD, angular_scale=1.0)


@pytest.mark.parametrize("make, message", [
    (lambda p: (p.ravel(), np.ones(p.size)), "must be a 2-D array"),
    (lambda p: (p, np.ones(len(p) - 1)), "values must have shape"),
    (lambda p: (p, np.where(np.arange(len(p)) == 3, np.nan, 1.0)), "values must be finite"),
    (lambda p: (p[:, :2], np.ones(len(p))), "points must have 3 coordinates"),
])
def test_data_that_are_not_valid_are_refused(ball, make, message):
    points, values = make(ball)
    with pytest.raises(ValueError, match=message):
        Interpolator(points, values)


def test_the_values_may_be_nan_when_the_interpolation_does_not_extrapolate(ball):
    Interpolator(ball, np.where(np.arange(len(ball)) == 3, np.nan, 1.0), extrapolator=False)


def test_spherical_coordinates_need_three_coordinates_and_an_angular_scale_that_is_positive(ball):
    with pytest.raises(ValueError, match="points must have 3 coordinates"):
        Interpolator(ball[:, :2], np.ones(len(ball)), spherical=True, extrapolator=False)
    with pytest.raises(ValueError, match="angular_scale must be positive"):
        Interpolator(ball, ball @ FIELD, spherical=True, angular_scale=0.0)


# -- the interpolation in spherical coordinates (distance, longitude, latitude) ----------------------

LONGITUDES, LATITUDES = np.arange(0.0, 41.0, 10.0), np.arange(-20.0, 21.0, 10.0)
LAYERS = np.arange(1.0, 5.0)


def affine(longitude, latitude, distance):
    return 2.0 + 0.5 * np.asarray(distance) + 0.03 * np.asarray(longitude) - 0.02 * np.asarray(latitude)


@pytest.fixture
def sky():
    """A grid of sightlines times four layers of distance, with a value that is an affine function of the three coordinates."""
    lon, lat, dist = sky_grid(LONGITUDES, LATITUDES, LAYERS)
    return lon, lat, dist, Interpolator(cartesian(lon, lat, dist), affine(lon, lat, dist), spherical=True)


def interior_queries(n, distances, rng):
    """Directions at least two degrees inside the footprint of the sky above, at the given distances."""
    return rng.uniform(2.0, 38.0, n), rng.uniform(-18.0, 18.0, n), distances


def test_in_spherical_coordinates_an_affine_field_is_given_exactly_between_the_layers(sky):
    rng = np.random.default_rng(20)
    lon, lat, dist = interior_queries(200, rng.uniform(1.05, 3.95, 200), rng)
    assert sky[3](cartesian(lon, lat, dist)) == pytest.approx(affine(lon, lat, dist), abs=1e-12)


def test_in_spherical_coordinates_a_radial_field_is_given_exactly_down_to_the_center():
    lon, lat, dist = sky_grid(LONGITUDES, LATITUDES, LAYERS)
    interpolate_ = Interpolator(cartesian(lon, lat, dist), 3.0 + 0.5 * dist, value_at_center=3.0, spherical=True)
    rng = np.random.default_rng(21)
    qlon, qlat, qdist = interior_queries(200, rng.uniform(0.05, 3.95, 200), rng)
    assert interpolate_(cartesian(qlon, qlat, qdist)) == pytest.approx(3.0 + 0.5 * qdist, abs=1e-12)


def test_in_spherical_coordinates_the_data_that_are_not_on_the_edge_of_the_footprint_are_given_back(sky):
    lon, lat, dist, interpolate_ = sky
    inside = (lon > 0) & (lon < 40) & (lat > -20) & (lat < 20)
    assert interpolate_(cartesian(lon, lat, dist)[inside]) == pytest.approx(affine(lon, lat, dist)[inside], abs=1e-12)


@pytest.mark.parametrize("beyond", [5.0, 9.0, 50.0])
def test_in_spherical_coordinates_beyond_the_last_layer_the_value_of_that_layer_is_held(sky, beyond):
    rng = np.random.default_rng(22)
    lon, lat, _ = interior_queries(200, None, rng)
    assert sky[3](cartesian(lon, lat, beyond)) == pytest.approx(affine(lon, lat, 4.0), abs=1e-12)


def test_in_spherical_coordinates_a_line_of_sight_outside_the_footprint_takes_the_miss_value(sky):
    lon, lat, dist, _ = sky
    points, values = cartesian(lon, lat, dist), affine(lon, lat, dist)
    outside_lon, outside_lat = np.array([60.0, 20.0, -30.0, 25.0]), np.array([0.0, 40.0, 0.0, -50.0])
    queries = np.concatenate([cartesian(outside_lon, outside_lat, 2.5), cartesian(outside_lon, outside_lat, 9.0)])
    assert Interpolator(points, values, spherical=True)(queries).tolist() == [0.0] * 8
    assert Interpolator(points, values, spherical=True, value_at_center=1.5)(queries).tolist() == [1.5] * 8
    assert Interpolator(points, values, spherical=True, miss_value=-7.0)(queries).tolist() == [-7.0] * 8


def test_in_spherical_coordinates_without_the_extrapolation_the_outside_of_the_hull_is_nan_and_the_inside_is_not(sky):
    lon, lat, dist, _ = sky
    interpolate_ = Interpolator(cartesian(lon, lat, dist), affine(lon, lat, dist), spherical=True, extrapolator=False)
    rng = np.random.default_rng(23)
    qlon, qlat, qdist = interior_queries(100, rng.uniform(1.05, 3.95, 100), rng)
    assert interpolate_(cartesian(qlon, qlat, qdist)) == pytest.approx(affine(qlon, qlat, qdist), abs=1e-12)
    assert np.isnan(interpolate_(cartesian(qlon, qlat, 9.0))).all()                       # beyond the last layer
    assert np.isnan(interpolate_(cartesian(np.array([60.0]), np.array([0.0]), 2.5))).all()    # outside the footprint


def test_the_angular_scale_only_changes_the_triangulation_and_an_affine_field_does_not_care(sky):
    lon, lat, dist, default = sky
    scaled = Interpolator(cartesian(lon, lat, dist), affine(lon, lat, dist), spherical=True, angular_scale=0.2)
    rng = np.random.default_rng(24)
    qlon, qlat, qdist = interior_queries(100, rng.uniform(1.05, 3.95, 100), rng)
    queries = cartesian(qlon, qlat, qdist)
    assert scaled(queries) == pytest.approx(default(queries), abs=1e-12)


def test_in_spherical_coordinates_the_points_can_be_given_in_any_order(sky):
    lon, lat, dist, default = sky
    values = np.random.default_rng(25).uniform(size=lon.size)               # not a field that any triangulation gives alike
    queries = cartesian(*interior_queries(100, np.random.default_rng(26).uniform(1.05, 3.95, 100), np.random.default_rng(27)))
    expected = Interpolator(cartesian(lon, lat, dist), values, spherical=True)(queries)
    shuffled = np.random.default_rng(28).permutation(lon.size)
    shuffled_interpolator = Interpolator(cartesian(lon, lat, dist)[shuffled], values[shuffled], spherical=True)
    assert shuffled_interpolator(queries) == pytest.approx(expected, abs=1e-12)


def test_sightlines_on_both_sides_of_the_seam_are_joined_across_it():
    # a map between the longitudes 150 and 210 (-150), with a gap elsewhere: the seam, at 180, is moved into that gap
    lon, lat, dist = sky_grid(np.arange(150.0, 211.0, 10.0), LATITUDES, LAYERS)
    # (the field is affine in the longitude as it is given)
    interpolate_ = Interpolator(cartesian(lon, lat, dist), affine(lon, lat, dist), spherical=True)
    rng = np.random.default_rng(29)
    qlon, qlat = rng.uniform(152.0, 208.0, 100), rng.uniform(-18.0, 18.0, 100)
    qdist = rng.uniform(1.05, 3.95, 100)
    assert interpolate_(cartesian(qlon, qlat, qdist)) == pytest.approx(affine(qlon, qlat, qdist), abs=1e-12)
    across = np.array([179.9, 180.1])
    assert interpolate_(cartesian(across, 0.0, 2.5)) == pytest.approx(affine(across, 0.0, 2.5), abs=1e-12)


def test_a_map_of_the_whole_sky_is_joined_all_around_the_seam():
    # sightlines every ten degrees all around: no gap at the seam, so the data near it are duplicated on its other side.
    # The map has no longitude in its value, so that it is the same wherever it is read on either side of the seam
    lon, lat, dist = sky_grid(np.arange(0.0, 360.0, 10.0), np.arange(-60.0, 61.0, 20.0), np.arange(1.0, 4.0))
    field = lambda lon, lat, dist: 2.0 + 0.5 * dist - 0.02 * lat
    interpolate_ = Interpolator(cartesian(lon, lat, dist), field(lon, lat, dist), spherical=True)
    around = np.arange(0.0, 360.0, 3.7)
    for latitude in (-47.0, -13.0, 0.5, 22.0, 51.0):
        for distance in (1.3, 2.4, 9.0):                                   # between the layers, and beyond the last one
            held = min(distance, 3.0)
            result = interpolate_(cartesian(around, latitude, distance))
            assert result == pytest.approx(field(around, latitude, held), abs=1e-12), (latitude, distance)


# -- the helpers, against known answers --------------------------------------------------------------

def test_the_circumcones_and_circumcircles_of_the_faces_of_the_hull_are_those_of_their_vertices(ball, sky):
    interpolate_ = Interpolator(ball, ball @ FIELD)
    axes, angles = Interpolator._get_circumcone_axes_and_angles_of_simplices(interpolate_._hull_vertices)
    assert interpolate_._hull_circumcone_axes.shape == (len(interpolate_._hull_vertices), 3)
    assert interpolate_._hull_circumcone_axes.tolist() == axes.tolist()
    assert interpolate_._hull_circumcone_angles.tolist() == angles.tolist()
    spherical = sky[3]
    centers, radii = Interpolator._get_circumcircle_center_and_radii_of_simplices(spherical._hull_vertices[..., 1:])
    assert spherical._hull_circumcircle_centers.shape == (len(spherical._hull_vertices), 2)
    assert np.allclose(spherical._hull_circumcircle_centers, centers, equal_nan=True)     # (vertical faces have no circle)
    assert np.allclose(spherical._hull_circumcircle_radii, radii, equal_nan=True)


def test_data_that_are_all_at_the_center_have_no_outer_value_to_carry_out(ball):
    points, values = np.zeros((4, 3)), np.ones(4)
    carried, carried_values, faces = Interpolator(ball, ball @ FIELD)._add_outer_values_on_hull(points, values)
    assert np.array_equal(carried, points) and np.array_equal(carried_values, values) and faces.size == 0


def test_data_on_a_single_sightline_are_not_duplicated_across_the_seam():
    points, values = np.array([[1.0, 10.0, 5.0], [2.0, 10.0, 5.0], [3.0, 10.0, 5.0]]), np.array([1.0, 2.0, 3.0])
    more, more_values = Interpolator._duplicate_across_longitude_seam(points, values)
    assert np.array_equal(more, points) and np.array_equal(more_values, values)


def test_the_seam_moves_to_the_middle_of_the_largest_gap_between_longitudes():
    assert Interpolator._longitude_offset_to_largest_gap(np.array([-10.0, 0.0, 10.0, 20.0])) == pytest.approx(5.0)
    longitudes = np.random.default_rng(30).uniform(-60.0, 100.0, 40)       # a gap of about 200 degrees, from 100 round to -60
    offset = Interpolator._longitude_offset_to_largest_gap(longitudes)
    rotated = (longitudes - offset + 180.0) % 360.0 - 180.0
    assert rotated.min() + 180.0 == pytest.approx(180.0 - rotated.max())   # the same distance from the seam on both sides
    assert (rotated.min() + 360.0) - rotated.max() == pytest.approx(360.0 - np.ptp(longitudes))


def test_the_longitudes_of_spherical_coordinates_are_rotated_and_wrapped_into_the_half_open_turn():
    points = np.array([[1.0, -170.0, 5.0], [2.0, 175.0, -5.0], [3.0, 0.0, 0.0]])
    rotated = Interpolator._rotate_longitudes(points, 20.0)
    assert rotated[:, 1].tolist() == pytest.approx([170.0, 155.0, -20.0])
    assert rotated[:, [0, 2]].tolist() == points[:, [0, 2]].tolist() and rotated is not points
    assert Interpolator._rotate_longitudes(np.array([[1.0, 180.0, 0.0]]), 0.0)[0, 1] == -180.0


def test_cartesian_points_are_converted_to_spherical_coordinates_in_degrees():
    converted = Interpolator._convert_cartesian_points_to_spherical(
        np.array([[1.0, 0, 0], [0, 1.0, 0], [-1.0, 0, 0], [0, -1.0, 0], [0, 0, 2.0], [0, 0, -2.0], [1.0, 1.0, 1.0]]))
    expected = [[1.0, 0.0, 0.0], [1.0, 90.0, 0.0], [1.0, -180.0, 0.0], [1.0, -90.0, 0.0], [2.0, 0.0, 90.0], [2.0, 0.0, -90.0],
                [np.sqrt(3.0), 45.0, np.degrees(np.arcsin(1.0 / np.sqrt(3.0)))]]
    assert converted == pytest.approx(np.array(expected), abs=1e-10)


def test_spherical_coordinates_go_back_to_the_directions_that_they_came_from():
    rng = np.random.default_rng(31)
    lon, lat, dist = rng.uniform(-179.0, 179.0, 100), rng.uniform(-89.0, 89.0, 100), rng.uniform(0.1, 9.0, 100)
    converted = Interpolator._convert_cartesian_points_to_spherical(cartesian(lon, lat, dist))
    assert converted == pytest.approx(np.column_stack([dist, lon, lat]), abs=1e-9)


def test_the_circumcircles_of_triangles_have_their_centers_and_radii():
    triangles = np.array([[[0.0, 0.0], [2.0, 0.0], [0.0, 2.0]],           # right angle at the origin: center on the hypotenuse
                          [[0.0, 0.0], [2.0, 0.0], [1.0, np.sqrt(3.0)]]])   # equilateral
    centers, radii = Interpolator._get_circumcircle_center_and_radii_of_simplices(triangles)
    assert centers == pytest.approx(np.array([[1.0, 1.0], [1.0, 1.0 / np.sqrt(3.0)]]))
    assert radii.tolist() == pytest.approx([np.sqrt(2.0), 2.0 / np.sqrt(3.0)])


def test_the_circumcone_of_a_face_has_its_axis_towards_the_face_and_the_half_angle_that_reaches_its_vertices():
    colatitude = np.radians(30.0)
    azimuths = np.radians([0.0, 120.0, 240.0])
    above = np.stack([np.sin(colatitude) * np.cos(azimuths), np.sin(colatitude) * np.sin(azimuths),
                      np.full(3, np.cos(colatitude))], axis=1)
    faces = np.stack([above * 5.0, -above * 2.0])                  # the second one is pointing the other way, and nearer
    axes, angles = Interpolator._get_circumcone_axes_and_angles_of_simplices(faces)
    assert axes == pytest.approx(np.array([[0.0, 0.0, 1.0], [0.0, 0.0, -1.0]]), abs=1e-12)
    assert angles.tolist() == pytest.approx([colatitude, colatitude])


def test_the_cone_that_contains_directions_has_their_mean_for_axis_and_reaches_the_farthest_of_them():
    tilt = np.radians(10.0)
    azimuths = np.radians([0.0, 90.0, 180.0, 270.0])
    around_z = np.stack([np.sin(tilt) * np.cos(azimuths), np.sin(tilt) * np.sin(azimuths), np.full(4, np.cos(tilt))], axis=1)
    different_lengths = around_z * [[1], [3], [0.5], [20]]                                 # which do not matter
    axis, angle = Interpolator._determine_cone_containing_points(different_lengths)
    assert axis.tolist() == pytest.approx([0.0, 0.0, 1.0], abs=1e-12) and angle == pytest.approx(tilt)


def test_the_points_at_the_origin_have_no_direction_and_are_left_out_of_the_cone():
    tilt = np.radians(10.0)
    azimuths = np.radians([0.0, 90.0, 180.0, 270.0])
    around_z = np.stack([np.sin(tilt) * np.cos(azimuths), np.sin(tilt) * np.sin(azimuths), np.full(4, np.cos(tilt))],
                        axis=1)
    with warnings.catch_warnings():
        warnings.simplefilter("error")                                        # (a division of the origin by its distance)
        axis, angle = Interpolator._determine_cone_containing_points(np.vstack([np.zeros(3), around_z, np.zeros(3)]))
    assert axis.tolist() == pytest.approx([0.0, 0.0, 1.0], abs=1e-12) and angle == pytest.approx(tilt)


def test_points_that_are_all_at_the_origin_have_the_whole_sky_for_cone():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        axis, angle = Interpolator._determine_cone_containing_points(np.zeros((3, 3)))
    assert axis.tolist() == [1.0, 0.0, 0.0] and angle == pytest.approx(np.pi)


def test_directions_that_average_out_have_the_whole_sky_for_cone():
    opposite = np.array([[1.0, 0.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 2.0, 0.0], [0.0, -2.0, 0.0]])
    axis, angle = Interpolator._determine_cone_containing_points(opposite)
    assert axis.tolist() == [1.0, 0.0, 0.0] and angle == pytest.approx(np.pi)


def test_the_smallest_circle_that_encloses_points_is_found():
    angles = np.linspace(0.0, 2.0 * np.pi, 7)[:-1]
    on_a_circle = np.c_[3.0 + 2.0 * np.cos(angles), -1.0 + 2.0 * np.sin(angles)]
    inside = [[3.0, -1.0], [3.5, -1.2]]
    center, radius = Interpolator._determine_smallest_circle_enclosing_points(np.vstack([on_a_circle, inside]))
    # (OpenCV makes the radius larger by 1e-4, so that the circle does not leave out the points that are on it)
    assert center.tolist() == pytest.approx([3.0, -1.0], abs=1e-5) and radius == pytest.approx(2.0, abs=2e-4)


def test_the_circle_that_encloses_points_contains_them_within_the_margin_that_the_prefilter_allows():
    # The prefilter of the hull faces allows 1e-9 for rounding, and OpenCV is given the points in float32, whose rounding is
    # about 1e-7 of a coordinate: it is the padding of 1e-4 that OpenCV puts on the radius that makes the circle contain its
    # points. A coordinate of the size of the ones here is the degrees times the angular scale of a map in kpc
    points = np.array([[15.1, -7.3], [15.15, -7.28], [14.9, -7.1]])
    center, radius = Interpolator._determine_smallest_circle_enclosing_points(points)
    assert np.linalg.norm(points - center, axis=1).max() <= radius + Interpolator._PREFILTER_MARGIN


def test_the_circle_that_encloses_points_contains_them_when_the_coordinates_are_large():
    # The degrees times the angular scale of a map with distances of tens of thousands: float32 spaces numbers by about
    # 0.008 here
    points = np.array([[7.0e4 + 0.1, -3.0e4 + 0.3]])
    center, radius = Interpolator._determine_smallest_circle_enclosing_points(points)
    assert np.linalg.norm(points - center, axis=1).max() <= radius + Interpolator._PREFILTER_MARGIN


def exact_smallest_circle(points):
    """The smallest circle that encloses 2D points, by the incremental algorithm, in float64: the center and the radius."""
    points = [tuple(point) for point in points]
    np.random.default_rng(0).shuffle(points)
    distance = lambda a, b: np.hypot(a[0] - b[0], a[1] - b[1])
    def around(a, b):
        return ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0), distance(a, b) / 2.0
    def through(a, b, c):
        sa, sb, sc = (p[0] ** 2 + p[1] ** 2 for p in (a, b, c))
        d = 2.0 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
        ux = (sa * (b[1] - c[1]) + sb * (c[1] - a[1]) + sc * (a[1] - b[1])) / d
        uy = (sa * (c[0] - b[0]) + sb * (a[0] - c[0]) + sc * (b[0] - a[0])) / d
        return (ux, uy), distance(a, (ux, uy))
    center, radius = points[0], 0.0
    outside = lambda point: distance(point, center) > radius * (1 + 1e-12)
    for i, p in enumerate(points):
        if outside(p):
            center, radius = p, 0.0
            for j, q in enumerate(points[:i]):
                if outside(q):
                    center, radius = around(p, q)
                    for r in points[:j]:
                        if outside(r):
                            center, radius = through(p, q, r)
    return np.array(center), radius


@pytest.mark.parametrize("scale", [1.0, 1e2, 1e4, 1e6])
@pytest.mark.parametrize("offset", [0.0, 2.0e4, -7.0e5], ids=["at the origin", "at 2e4", "at -7e5"])
def test_the_circle_contains_its_points_whatever_the_size_and_the_position_of_the_cloud(scale, offset):
    points = offset + scale * np.random.default_rng(31).uniform(-1.0, 1.0, (60, 2))
    center, radius = Interpolator._determine_smallest_circle_enclosing_points(points)
    assert np.linalg.norm(points - center, axis=1).max() <= radius + Interpolator._PREFILTER_MARGIN


@pytest.mark.parametrize("scale", [1.0, 1e2, 1e4, 1e6])
@pytest.mark.parametrize("offset", [0.0, 2.0e4, -7.0e5], ids=["at the origin", "at 2e4", "at -7e5"])
def test_the_circle_is_still_the_smallest_one_whatever_the_size_and_the_position_of_the_cloud(scale, offset):
    points = offset + scale * np.random.default_rng(32).normal(size=(40, 2))
    center, radius = Interpolator._determine_smallest_circle_enclosing_points(points)
    expected_center, expected_radius = exact_smallest_circle(points)
    assert radius == pytest.approx(expected_radius, rel=1e-5)
    assert np.linalg.norm(center - expected_center) <= 1e-5 * expected_radius


def test_the_circle_of_one_point_or_of_points_that_are_the_same_is_that_point_with_no_radius():
    for points in (np.array([[7.0e4 + 0.1, -3.0e4 + 0.3]]), np.full((5, 2), 123456.789)):
        center, radius = Interpolator._determine_smallest_circle_enclosing_points(points)
        assert center.tolist() == pytest.approx(points[0].tolist(), abs=1e-9) and radius == pytest.approx(0.0, abs=1e-9)


def test_the_circle_of_points_on_a_line_has_their_extent_for_diameter():
    along = np.linspace(-3.0, 5.0, 9)
    for scale in (1.0, 1e4):
        points = scale * np.c_[along, 0.5 * along + 1.0]
        center, radius = Interpolator._determine_smallest_circle_enclosing_points(points)
        assert radius == pytest.approx(0.5 * np.linalg.norm(points[-1] - points[0]), rel=1e-6)
        assert center.tolist() == pytest.approx(points.mean(axis=0).tolist(), rel=1e-6)


def corners_map(unit):
    """A map of lines of sight over 40 by 40 degrees, in layers up to the distance 4 of the given unit, with a linear field."""
    lon, lat, r = (a.ravel() for a in np.meshgrid(np.arange(0.0, 41.0, 10.0), np.arange(-20.0, 21.0, 10.0),
                                                  np.array([1.0, 2.0, 3.0, 4.0]) * unit, indexing="ij"))
    field = lambda lon, lat, r: 2.0 + 0.5 * r / unit + 0.03 * lon - 0.02 * lat
    return Interpolator(cartesian(lon, lat, r), field(lon, lat, r), spherical=True), field


# The corners themselves are not asked for: a line of sight exactly at one lies in the plane of a side face of the hull, and
# what it gives there depends on rounding. A hundred times what rounding changes, 1e-7 degrees, is inside or outside.
INSIDE = 1e-7
CORNERS = [((0.0, -20.0), (1, 1)), ((0.0, 20.0), (1, -1)), ((40.0, -20.0), (-1, 1)), ((40.0, 20.0), (-1, -1))]


@pytest.mark.parametrize("unit", [1.0, 1e3, 1e4, 1e5], ids=["kpc", "pc", "ten times more", "a hundred times more"])
def test_the_lines_of_sight_just_inside_the_corners_of_the_footprint_are_not_misses_whatever_the_unit_of_the_distances(unit):
    # the footprint, in degrees times the angular scale, has coordinates that grow with the distances that the map is in
    interpolate_, field = corners_map(unit)
    for (lon, lat), (towards_lon, towards_lat) in CORNERS:
        lon_in, lat_in = lon + towards_lon * INSIDE, lat + towards_lat * INSIDE
        query = cartesian(np.array([lon_in]), np.array([lat_in]), np.array([4.0 * unit]))
        assert interpolate_(query)[0] == pytest.approx(field(lon_in, lat_in, 4.0 * unit), abs=1e-6), (lon, lat)


@pytest.mark.parametrize("unit", [1.0, 1e3, 1e4, 1e5], ids=["kpc", "pc", "ten times more", "a hundred times more"])
def test_the_lines_of_sight_just_outside_the_corners_of_the_footprint_are_still_misses_whatever_the_unit(unit):
    interpolate_, _ = corners_map(unit)
    for (lon, lat), (towards_lon, towards_lat) in CORNERS:
        outside = (np.array([lon - towards_lon * INSIDE]), np.array([lat - towards_lat * INSIDE]))
        query = cartesian(*outside, np.array([4.0 * unit]))
        assert interpolate_(query)[0] == 0.0, (lon, lat)                      # (the miss value, the value at the center)


def test_the_center_is_added_to_the_data_in_cartesian_coordinates_unless_the_data_have_it():
    points, values = np.array([[1.0, 0, 0], [0, 1.0, 0]]), np.array([5.0, 6.0])
    added, added_values = Interpolator._complete_points_values_with_center(points, values, 2.0, False)
    assert added.tolist() == [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]] and added_values.tolist() == [2.0, 5.0, 6.0]
    data_with_center = np.vstack([points, np.zeros(3)])
    with_center, with_center_values = Interpolator._complete_points_values_with_center(
        data_with_center, np.append(values, 9.0), 2.0, False)
    assert with_center.shape == (3, 3) and with_center_values.tolist() == [5.0, 6.0, 9.0]


def test_the_center_is_a_floor_below_the_footprint_of_the_data_in_spherical_coordinates():
    # The data are wider at the top than at the bottom (a frustum): the floor is below the vertices of all the faces that look
    # down, the sides included, and so it is below the whole footprint, and not only below the bottom or the top
    bottom = np.array([[1.0, lon, lat] for lon in (10.0, 30.0) for lat in (-10.0, 10.0)])
    top = np.array([[4.0, lon, lat] for lon in (0.0, 40.0) for lat in (-20.0, 20.0)])
    points = np.vstack([bottom, top])
    values = np.arange(len(points), dtype=float)
    completed, completed_values = Interpolator._complete_points_values_with_center(points, values, 2.0, True)
    floor = completed[: len(completed) - len(points)]
    assert (floor[:, 0] == 0.0).all() and (completed_values[: len(floor)] == 2.0).all()
    assert np.array_equal(completed[len(floor):], points) and np.array_equal(completed_values[len(floor):], values)
    hull = spatial.ConvexHull(points)
    # (the rule of the docstring: below the vertices of the faces that look down)
    looking_down = np.unique(points[np.unique(hull.simplices[hull.equations[:, 0] < 0])][:, 1:], axis=0)
    below = {tuple(corner) for corner in floor[:, 1:]}
    assert below == {tuple(corner) for corner in looking_down}
    assert {(0.0, -20.0), (0.0, 20.0), (40.0, -20.0), (40.0, 20.0)} <= below                              # the whole footprint


def test_the_data_at_the_center_of_spherical_coordinates_are_kept_and_supersede_the_floor():
    lon, lat, dist = sky_grid(LONGITUDES, LATITUDES, np.arange(0.0, 4.0))              # a layer at r = 0 below every sightline
    points = np.c_[dist, lon, lat]
    values = affine(lon, lat, dist)
    completed, completed_values = Interpolator._complete_points_values_with_center(points, values, -100.0, True)
    # no floor is added where there are data
    assert np.array_equal(completed, points) and np.array_equal(completed_values, values)


def test_the_data_near_the_seam_are_duplicated_across_it_if_there_is_no_gap_there():
    lon, lat = np.meshgrid(np.arange(-180.0, 180.0, 10.0), np.arange(-20.0, 21.0, 10.0))
    points = np.c_[np.full(lon.size, 2.0), lon.ravel(), lat.ravel()]
    values = np.arange(len(points), dtype=float)
    more, more_values = Interpolator._duplicate_across_longitude_seam(points, values)
    copies = more[len(points):]
    assert len(copies) > 0 and len(more_values) == len(more)
    assert ((copies[:, 1] >= 180.0) | (copies[:, 1] < -180.0)).all()                                 # all on the other side
    east, west = points[:, 1] >= 180.0 - 30.0, points[:, 1] < -180.0 + 30.0                      # (three spacings of ten)
    assert np.array_equal(more_values[len(points):], np.concatenate([values[east], values[west]]))


def test_the_data_are_left_as_they_are_if_there_is_a_gap_at_the_seam():
    lon, lat = np.meshgrid(np.arange(-60.0, 61.0, 10.0), np.arange(-20.0, 21.0, 10.0))
    points = np.c_[np.full(lon.size, 2.0), lon.ravel(), lat.ravel()]
    more, more_values = Interpolator._duplicate_across_longitude_seam(points, np.arange(len(points), dtype=float))
    assert np.array_equal(more, points) and len(more_values) == len(points)


if __name__ == '__main__':
    pass
