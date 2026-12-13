#!/usr/bin/env python
#
# Author: Adrien CR Thob
# Copyright (C) 2022  Adrien CR Thob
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
Module miscellaneous utilities
"""
from typing import Any, Dict, Iterator, Optional, Tuple, List, Union, cast
from numpy.typing import NDArray
from functools import cached_property
import contextlib
import os
import re
import warnings
import docstring_parser as DS_parser
import numpy as np
from scipy import interpolate, spatial
from astropy import units, coordinates
import pandas as pd
import vaex
import cv2

from galaxia_ananke import utils as Gutils

__all__ = ['classproperty', 'format_docstring', 'compare_given_and_required', 'confirm_equal_length_arrays_in_dict', 'PDOrVaexDF', 'RecordingDataFrame', 'extract_parameters_from_docstring', 'extract_notes_from_docstring', 'LinearNDInterpolatorLOSExtrapolator', 'LinearLOSGridInterpolatorExtrapolator']

classproperty = Gutils.classproperty

format_docstring = Gutils.format_docstring

compare_given_and_required = Gutils.compare_given_and_required

confirm_equal_length_arrays_in_dict = Gutils.confirm_equal_length_arrays_in_dict

RecordingDataFrame = Gutils.RecordingDataFrame

PDOrVaexDF = Union[pd.DataFrame, vaex.DataFrame]


def _remove_header(composed: str) -> str:
    """
    Take the header of its section off a docstring that ``docstring_parser`` composed.

    Parameters
    ----------
    composed : str
        The composed docstring, which starts with the header of its section: its title and a line of dashes. A docstring that
        has nothing in it (no parameter that was asked for, no notes) is composed as an empty string, which has no header.

    Returns
    -------
    text : str
        What follows the header, or an empty string where there is none.
    """
    split = re.split("\n-*\n", composed, maxsplit=1)
    return split[1] if len(split) > 1 else ''


def extract_parameters_from_docstring(docstring: Optional[str], parameters: Optional[List[str]] = None, ignore: Optional[List[str]] = None) -> str:
    """
    Take the description of some of the parameters out of a docstring in the numpy style.

    This is how the documentation of ``Ananke`` is made of that of Galaxia: the text that is taken fills a placeholder of a
    docstring (see ``format_docstring``), under a header of its own.

    Parameters
    ----------
    docstring : str or None
        The docstring to read. Where it is None, as when Python runs with ``-OO`` and removes the docstrings, there is nothing
        to take.
    parameters : list of str, optional
        The parameters to take, by the name that stands on their line of the docstring (``'a, b'`` for two that are documented
        together, as one entry). A name that is not a parameter of the docstring asks for nothing. Default to None, which takes
        all of them.
    ignore : list of str, optional
        The parameters to leave out, named in the same way, even those that ``parameters`` asks for. Default to None, which
        leaves none out.

    Returns
    -------
    text : str
        The parameters that were kept, with the lines of their descriptions and in the order of the docstring whatever the
        order of ``parameters``, one after the other with a blank line between them and without the header of their section.
        An empty string where none was kept.
    """
    if docstring is None:  # (Python removes the docstrings when it runs with -OO: there is nothing to extract)
        return ''
    input_DS = DS_parser.parse(docstring)
    output_DS = DS_parser.Docstring()
    output_DS.style = input_DS.style
    output_DS.meta = [param
                      for param in input_DS.params
                      if (True if parameters is None else param.arg_name in parameters) and (True if ignore is None else param.arg_name not in ignore)]
    temp_docstring = _remove_header(DS_parser.compose(output_DS))
    return '\n'.join([line if line[:1] in ['', ' '] else f"\n{line}" for line in temp_docstring.split('\n')])


def extract_notes_from_docstring(docstring: Optional[str]) -> str:
    """
    Take the notes out of a docstring in the numpy style.

    This is how the documentation of ``Ananke`` is made of that of Galaxia, like ``extract_parameters_from_docstring``: the text
    that is taken fills a placeholder of a docstring (see ``format_docstring``), under a header of its own.

    Parameters
    ----------
    docstring : str or None
        The docstring to read. Where it is None, as when Python runs with ``-OO`` and removes the docstrings, there is nothing
        to take.

    Returns
    -------
    text : str
        The notes, with all their paragraphs and without the header of their section. An empty string where the docstring has
        no notes.
    """
    if docstring is None:  # (Python removes the docstrings when it runs with -OO: there is nothing to extract)
        return ''
    input_DS = DS_parser.parse(docstring)
    output_DS = DS_parser.Docstring()
    output_DS.style = input_DS.style
    output_DS.meta = [meta for meta in input_DS.meta if 'notes' in meta.args]
    return _remove_header(DS_parser.compose(output_DS))


class LinearNDInterpolatorNNExtrapolator:
    """
    Interpolator of values given at points, linear over the convex hull of the points and of the nearest neighbor outside it.

    It is called like ``scipy.interpolate.LinearNDInterpolator``. The package does not use it: the extinction is interpolated
    along lines of sight (see ``LinearNDInterpolatorLOSExtrapolator``).
    """
    def __init__(self, points: NDArray, values: NDArray, **kwargs: Any) -> None:
        """
        Use ND-linear interpolation over the convex hull of points, and nearest neighbor outside (for
        extrapolation)

        Parameters
        ----------
        points : array_like, shape (N, ndim)
            Coordinates of the data points.
        values : array_like, shape (N,)
            Data values at the points.
        **kwargs
            Passed to both ``scipy.interpolate.LinearNDInterpolator`` and ``scipy.interpolate.NearestNDInterpolator``.

        Notes
        -----
        Idea taken from https://stackoverflow.com/questions/20516762/extrapolate-with-linearndinterpolator
        Adapted from https://stackoverflow.com/a/75327466
        """
        self.linear_interpolator = interpolate.LinearNDInterpolator(points, values, **kwargs)
        self.nearest_neighbor_interpolator = interpolate.NearestNDInterpolator(points, values, **kwargs)
        self._calibrating_center = np.mean(points,axis=0)
        self.linear_interpolator(self._calibrating_center)
        from_calibrating_center = points - self._calibrating_center
        self._calibrating_outer = self._calibrating_center + 2*from_calibrating_center[
            np.argmax(np.linalg.norm(from_calibrating_center)
                      if points.ndim == 2
                      else np.abs(from_calibrating_center))
                      ]
        self.nearest_neighbor_interpolator(self._calibrating_outer)

    def __call__(self, *args: Any) -> Union[float, NDArray]:
        """
        Interpolate at query points: linearly inside the convex hull of the data points, and with the value of the
        nearest data point outside of it.

        Parameters
        ----------
        *args
            The query points, as ``scipy.interpolate.LinearNDInterpolator`` takes them: one array of points, or one array
            per coordinate.

        Returns
        -------
        values : float or np.ndarray
            The interpolated values, one per query point.
        """
        t = self.linear_interpolator(*args)
        t[np.isnan(t)] = self.nearest_neighbor_interpolator(*args)[np.isnan(t)]  # TODO reduce unnecessary interpolation use?
        # if t.size == 1:
        #     return t.item(0)
        return t

@contextlib.contextmanager
def warnings_only_in_process(pid: int) -> Iterator[None]:
    """
    Context in which the warnings are given only by the process of a given identifier, and are ignored in any other.

    The functions that the post-processing pipelines send to the workers of a pool warn each time they are applied, and
    each worker is a process with its own record of the warnings that it has given: a warning that the process that made the
    function gave once would be given again by every worker. A function that warns in this context, with the identifier
    of the process that made it, warns once, there.

    Parameters
    ----------
    pid : int
        The identifier of the process whose warnings are given, from ``os.getpid``.

    Yields
    ------
    None
        Nothing: the context only decides whether the warnings that are made in it are given.
    """
    if os.getpid() == pid:
        yield   # (the filters are left as they are: changing them makes the process give again the warnings that it gave)
    else:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            yield


def clipped_arccos(x: Union[float,NDArray]) -> Union[float,NDArray]:
    """
    Computes numpy.arccos after clipping its argument to [-1, 1].

    Cosines obtained from dot products of unit vectors can exceed 1 in
    absolute value by a few ulps due to rounding, for which numpy.arccos
    would return nan instead of the angle.

    Parameters
    ----------
    x : float or np.ndarray
        The cosine value(s).

    Returns
    -------
    float or np.ndarray
        The corresponding angle(s) in radians.
    """
    return np.arccos(np.clip(x, -1., 1.))


class LinearNDInterpolatorLOSExtrapolator:
    """
    Interpolator of values given at points, linear over the convex hull of the points and extrapolated outside it along
    the lines of sight that start from a center.

    The extinction driver uses it for the column density of the particles, whose positions are relative to the observer,
    which is the center: a query outside the hull takes the value where its line of sight exits the hull. It is called like
    ``scipy.interpolate.LinearNDInterpolator``, and ``__init__`` describes how it is made.
    """
    # margin added to the prefilter overlap tests: lines of sight exactly through a hull vertex lie exactly on the
    # circumcone (or circumcircle) of each adjacent face, which rounding could otherwise exclude altogether
    _PREFILTER_MARGIN: float = 1e-9
    # margin below which a point counts as inside a triangle of a hull plane, in barycentric coordinates
    _BARYCENTRIC_TOLERANCE: float = 1e-9
    # distance from a hull face plane, relative to the extent of the hull, below which a point is considered on it
    _HULL_PLANE_RELATIVE_TOLERANCE: float = 1e-12
    # lines of sight are clipped against the hull in groups within cells of longitude and latitude of this size
    # (degrees), each with its own candidate hull faces...
    _LOS_GROUPING_CELL_SIZE: float = 20.
    # ... and in chunks of at most this many (lines of sight) x (candidate hull faces) intermediate array elements
    _LOS_CHUNK_MAX_ELEMENTS: int = 2**22
    # in spherical coordinates, width of the margin within which points are duplicated across the longitude seam
    # (for data without a gap in longitude), in units of the typical spacing between neighboring data points
    _SEAM_MARGIN_IN_SPACINGS: float = 3.
    # number of nearest neighbors in direction among which a data point must be the farthest from the center to count
    # as an outer point, whose value is carried out to the hull...
    _OUTER_POINT_NEIGHBORS: int = 4
    # ... and minimum depth below the hull along its line of sight, relative to the distance of the hull there
    _OUTER_POINT_MIN_RELATIVE_DEPTH: float = 0.01

    def __init__(self, points: NDArray, values: NDArray, value_at_center: float = 0., spherical: bool = False, extrapolator: bool = True, miss_value: Optional[float] = None, angular_scale: Optional[float] = None, **kwargs: Any) -> None:
        """
        Linear interpolation over the convex hull of the points, with line-of-sight extrapolation
        outside of it: a query outside the hull takes the interpolated value where its line of sight,
        coming from the center, exits the hull. So that this is the value of the last data point along
        the line of sight, the values of the outer data points (the farthest from the center among their
        neighbors in direction) are carried out to the hull along their own lines of sight.

        The center, where lines of sight start, is the origin in cartesian coordinates. With
        spherical=True, points and queries are converted to spherical coordinates [r, lon, lat] (in
        degrees), lines of sight run along r at fixed longitude and latitude, and the center is the
        r=0 plane below the footprint of the data in longitude and latitude. Points of value
        value_at_center are added at the center (unless the data already has points there, whose
        values then supersede it), so that values along lines of sight go from value_at_center to the
        data. Lines of sight that do not reach the hull at all (in spherical coordinates, those outside
        the footprint of the data) take miss_value.

        Parameters
        ----------
        points : array_like, shape (N, 3)
            Cartesian coordinates of the data points (any number of coordinates is accepted if
            extrapolator=False and spherical=False).
        values : array_like, shape (N,)
            Data values at the points, which must be finite if extrapolator=True.
        value_at_center : float, optional
            Value at the center, where lines of sight start. Default is 0.
        spherical : bool, optional
            Whether to interpolate in spherical coordinates [r, lon, lat] rather than in cartesian
            ones. Default is False.
        extrapolator : bool, optional
            Whether to extrapolate outside the hull. If False, queries outside of it return nan, as
            with scipy.interpolate.LinearNDInterpolator. Default is True.
        miss_value : float, optional
            Value of queries whose line of sight does not reach the hull. Default is value_at_center.
        angular_scale : float, optional
            With spherical=True, distance that one degree of longitude or latitude counts for in the triangulation,
            so that it weighs angles and distances alike. Default is the arc length of one degree at the median
            distance of the data points (1 counts degrees as distance units).
        **kwargs
            Passed to scipy.interpolate.LinearNDInterpolator, except for rescale=True and a fill_value
            other than nan, which extrapolation does not support.

        Notes
        -----
        Instances are called like scipy.interpolate.LinearNDInterpolator: with an array of query
        points of shape (..., 3), or with one array per coordinate, returning an array of shape (...).
        Scalar coordinates return a 0-d array, and queries with non-finite coordinates return nan.

        Idea adapted from
        - https://stackoverflow.com/questions/20516762/extrapolate-with-linearndinterpolator
        - https://stackoverflow.com/a/75327466
        - https://stackoverflow.com/a/30654855
        """
        if extrapolator:
            # extrapolation relies on the linear interpolator returning nan outside the hull,
            # and on its triangulation being expressed in the original (unscaled) coordinates
            if kwargs.get('rescale', False):
                raise ValueError("rescale=True is not supported when extrapolator=True")
            if not np.isnan(kwargs.get('fill_value', np.nan)):
                raise ValueError("fill_value must be nan (the default) when extrapolator=True")
        self._spherical: bool = spherical
        if angular_scale is not None and not spherical:
            raise ValueError("angular_scale only applies with spherical=True")
        self._extrapolator: bool = extrapolator
        # value returned when a line-of-sight does not reach the hull (defaults to the value at the center)
        self._miss_value: float = value_at_center if miss_value is None else miss_value
        points = np.asarray(points)
        values = np.asarray(values)
        if points.ndim != 2:
            raise ValueError(f"points must be a 2-D array of shape (N, ndim), got shape {points.shape}")
        if (extrapolator or spherical) and points.shape[1] != 3:
            raise ValueError(f"points must have 3 coordinates when extrapolator=True or spherical=True, got {points.shape[1]}")
        if values.shape != (points.shape[0],):
            raise ValueError(f"values must have shape ({points.shape[0]},) to match points, got shape {values.shape}")
        if extrapolator and not np.all(np.isfinite(values)):
            # (a nan value would make nearby queries look outside the hull, and get extrapolated values instead)
            raise ValueError("values must be finite when extrapolator=True")
        if self._spherical:  # if spherical, transform points coordinates to [radius, lon, lat]
            points = self._convert_cartesian_points_to_spherical(points)
            # rotate longitudes so that the seam at lon=+-180 falls in the largest gap between data longitudes,
            # where it cannot separate data lying on both sides of it
            self._longitude_offset = self._longitude_offset_to_largest_gap(points[:,1])
            points = self._rotate_longitudes(points, self._longitude_offset)
            # if the data has no such gap (e.g. all-sky data), join both sides of the seam across it
            points, values = self._duplicate_across_longitude_seam(points, values)
            # express longitudes and latitudes in distance units (queries are scaled the same way)
            self._angular_scale = np.radians(1.) * np.median(points[:,0]) if angular_scale is None else angular_scale
            if not self._angular_scale > 0:
                raise ValueError("angular_scale must be positive")
            points = points * [1., self._angular_scale, self._angular_scale]
        points, values = self._complete_points_values_with_center(points, values, value_at_center, self._spherical)
        # sort the points in a fixed order (by coordinates), so that the triangulations do not depend on the order in which
        # they are given, which decides between equally valid triangulations (e.g. of the cells of a regular grid)
        order = np.lexsort(points.T[::-1])
        points, values = points[order], values[order]
        # (with option Qc, Qhull also records the points lying on its faces without being vertices, see below)
        self._convex_hull = spatial.ConvexHull(points, qhull_options="Qc")
        # distance below which a point is considered on a hull face plane, given the rounding of the hull equations
        self._hull_plane_tolerance = self._HULL_PLANE_RELATIVE_TOLERANCE * np.max(np.abs(self._convex_hull.points))
        # flag hull faces touching the center: if cartesian, those whose plane passes through the origin (which
        # includes those having it as vertex), if spherical, those having a vertex at r=0...
        hull_face_touches_center = (np.abs(self._convex_hull.equations[:,-1]) <= self._hull_plane_tolerance
                                    if not self._spherical else
                                    np.any(self._convex_hull.points[:,0][self._convex_hull.simplices] == 0, axis=1))
        # ... and keep only the hull faces that do not
        self._mask_hull_faces = ~hull_face_touches_center
        if not self._spherical:
            # place exactly through the origin the face planes passing through it up to rounding, so that a line of
            # sight leaving the hull right at the center consistently exits at alpha 0 (a miss)
            self._convex_hull.equations[hull_face_touches_center, -1] = 0.
        self._hull_vertices = self._convex_hull.points[self._convex_hull.simplices[self._mask_hull_faces]]
        # carry the values of the outer data points out to the hull, so that lines of sight beyond the data take the
        # value of their last data point, rather than values interpolated across large hull faces
        added_faces = np.empty(0, dtype=int)
        if extrapolator:
            points, values, added_faces = self._add_outer_values_on_hull(points, values)
        self.linear_interpolator: interpolate.LinearNDInterpolator = interpolate.LinearNDInterpolator(points, values, **kwargs)
        # a first call makes scipy compute and cache the barycentric transforms of the triangulation now, rather
        # than during the first actual query (which can take seconds for large data)
        self.linear_interpolator(np.mean(points, axis=0))
        # origin and size of the cells in which queries are sorted before scipy locates them in the triangulation (about
        # the typical spacing between its points), so that consecutive queries are close and its search walks only a
        # few simplices from one to the next
        triangulated = self.linear_interpolator.tri.points
        self._query_cells_origin = triangulated.min(axis=0)
        self._query_cells_size = (np.prod(np.ptp(triangulated, axis=0)) / triangulated.shape[0]) ** (1. / triangulated.shape[1])
        # values on the hull are interpolated within each plane of its faces (coplanar faces sharing the same equation),
        # from the points lying in that plane: the vertices of the hull and the points Qhull found on its faces (a flat
        # face with many points on it may only have some of them on the boundary of the triangulation), as well as the
        # points added on the hull (which rounding can leave just inside it)
        self._hull_planes, self._hull_face_planes = np.unique(self._convex_hull.equations, axis=0, return_inverse=True)
        self._hull_face_planes = self._hull_face_planes.ravel()
        boundary_points = np.unique(np.concatenate([self._convex_hull.vertices, self._convex_hull.coplanar[:,0],
                                                    self.linear_interpolator.tri.convex_hull.ravel()]))
        members, member_planes = self._find_points_in_planes(self.linear_interpolator.tri.points[boundary_points], self._hull_planes)
        added_points = np.arange(points.shape[0] - added_faces.size, points.shape[0])
        members, member_planes = np.unique(np.c_[np.append(boundary_points[members], added_points),
                                                 np.append(member_planes, self._hull_face_planes[added_faces])], axis=0).T
        order = np.argsort(member_planes, kind='stable')
        self._hull_plane_points = members[order]
        self._hull_plane_starts = np.searchsorted(member_planes[order], np.arange(self._hull_planes.shape[0]+1))
        self._hull_plane_interpolators: Dict[int, Tuple[Optional[interpolate.LinearNDInterpolator], NDArray, NDArray]] = {}

    @cached_property
    def __hull_circumcone(self) -> Tuple[NDArray,NDArray]:
        """
        The axes and the half-angles of the cones, with their apex at the center, that circumscribe the faces of the hull
        that do not touch the center (see ``_get_circumcone_axes_and_angles_of_simplices``), computed when first needed.
        """
        return self._get_circumcone_axes_and_angles_of_simplices(self._hull_vertices)
    
    @property
    def _hull_circumcone_axes(self) -> NDArray:
        """The unit vectors of the axes of the circumcones of the hull faces that do not touch the center, shape (F, 3)."""
        return self.__hull_circumcone[0]
    
    @property
    def _hull_circumcone_angles(self) -> NDArray:
        """The half-angles, in radians, of the circumcones of the hull faces that do not touch the center, shape (F,)."""
        return self.__hull_circumcone[1]

    @cached_property
    def __hull_circumcircle(self) -> Tuple[NDArray,NDArray]:
        """
        The centers and the radii of the circles, in longitude and latitude, that circumscribe the faces of the hull that do
        not touch the center (see ``_get_circumcircle_center_and_radii_of_simplices``), computed when first needed. Only
        the interpolation in spherical coordinates uses them.
        """
        return self._get_circumcircle_center_and_radii_of_simplices(self._hull_vertices[...,1:])

    @property
    def _hull_circumcircle_centers(self) -> NDArray:
        """
        The centers, in longitude and latitude, of the circumcircles of the hull faces that do not touch the center, shape
        (F, 2).
        """
        return self.__hull_circumcircle[0]

    @property
    def _hull_circumcircle_radii(self) -> NDArray:
        """
        The radii, in the units of the scaled longitude and latitude, of the circumcircles of the hull faces that do not touch
        the center, shape (F,).
        """
        return self.__hull_circumcircle[1]

    def __call__(self, *args: Any) -> NDArray:
        """
        Interpolate at query points: linearly inside the convex hull of the data points and, if the interpolator
        extrapolates, with the value where the line of sight of the query exits the hull outside of it.

        Parameters
        ----------
        *args
            The query points, as ``scipy.interpolate.LinearNDInterpolator`` takes them: one array of points of shape
            (..., 3), or one array per coordinate.

        Returns
        -------
        values : np.ndarray
            The interpolated values, shape (...). A query whose coordinates are not finite gives nan, and so does one
            outside the hull if the interpolator does not extrapolate; a query whose line of sight does not reach the hull
            gives the value of a miss.
        """
        xi = self._query_points_from_args(args, self.linear_interpolator.points.shape[1])
        # work on a flat list of query points, giving their original shape back to the result at the end
        # (so that a query given as scalar coordinates returns a 0-d array, like scipy interpolators do)
        query_shape = xi.shape[:-1]
        xi = xi.reshape(-1, xi.shape[-1])
        if self._spherical:  # if spherical, transform xi coordinates to [radius, lon, lat], with longitudes rotated as the data
            xi = self._rotate_longitudes(self._convert_cartesian_points_to_spherical(xi), self._longitude_offset)
            xi = xi * [1., self._angular_scale, self._angular_scale]
        if not self._extrapolator:
            return self._interpolate_in_spatial_order(xi).reshape(query_shape)
        # queries with non-finite coordinates are left as nan
        t = np.full(xi.shape[0], np.nan)
        finite = np.flatnonzero(np.all(np.isfinite(xi), axis=-1))
        if finite.size == 0:
            return t.reshape(query_shape)
        queries = xi[finite]
        # LOS of the queries, starting from the center (r=0 at same lon/lat if spherical), with unit directions, and
        # distances of the queries along them
        if self._spherical:
            origins, distances = queries * [0., 1., 1.], queries[:,0]
            directions = np.broadcast_to([1., 0., 0.], queries.shape)
        else:
            origins, distances = None, np.linalg.norm(queries, axis=1)
            directions = queries / np.where(distances > 0, distances, 1.)[:,np.newaxis]
        # find where each LOS exits the hull, and whether it reaches the hull at all
        alphas, reaches_hull, exit_faces = self._clip_lines_of_sight_by_groups(queries, origins, directions)
        # queries up to where their LOS exits the hull are inside of it, and interpolated linearly (those exactly on
        # the boundary may still fall outside by rounding, and are then treated as beyond it)
        values = np.full(queries.shape[0], self._miss_value, dtype=float)
        inside = (distances == 0) | (reaches_hull & (distances <= alphas))
        values[inside] = self._interpolate_in_spatial_order(queries[inside])
        inside[inside] = ~np.isnan(values[inside])
        # queries beyond it take the value where their LOS exits it (those whose LOS do not reach it keep miss_value)
        beyond = reaches_hull & ~inside
        if beyond.any():
            exits = alphas[beyond,np.newaxis] * directions[beyond] + (0. if origins is None else origins[beyond])
            values[beyond] = self._interpolate_on_hull_planes(exits, exit_faces[beyond])
        t[finite] = values
        return t.reshape(query_shape)
    
    def _interpolate_in_spatial_order(self, points: NDArray) -> NDArray:
        """
        Interpolates linearly at the given points, passing them to scipy sorted by cells of about the typical
        spacing of the triangulation: its search for the simplex containing each point starts from the one found for
        the previous point, so that it is much faster for points close to each other.

        Parameters
        ----------
        points : np.ndarray
            Points, shape (N, ndim).

        Returns
        -------
        np.ndarray
            Interpolated values, shape (N,).
        """
        cells = np.nan_to_num(np.floor((points - self._query_cells_origin) / self._query_cells_size), nan=0., posinf=0., neginf=0.)
        order = np.lexsort(cells.T[::-1])
        values = np.empty(points.shape[0])
        values[order] = self.linear_interpolator(points[order]).reshape(points.shape[0])
        return values

    @staticmethod
    def _query_points_from_args(args: tuple, ndim: int) -> NDArray:
        """
        Gathers the query points given to __call__ into an array, accepting them the same ways as
        scipy.interpolate.LinearNDInterpolator: as one array of points (a flat one being reshaped to
        rows of ndim coordinates), or as one array per coordinate, broadcast together and stacked
        along a last axis.

        Parameters
        ----------
        args : tuple
            Positional arguments given to __call__.
        ndim : int
            Number of coordinates of a point.

        Returns
        -------
        np.ndarray
            Query points, shape (..., ndim).
        """
        points = args[0] if len(args) == 1 else args
        if isinstance(points, tuple):  # one array per coordinate
            return np.stack(np.broadcast_arrays(*points), axis=-1).astype(float)
        points = np.asanyarray(points)
        return points.reshape(-1, ndim) if points.ndim == 1 else points

    def _group_lines_of_sight(self, queries: NDArray, directions: NDArray) -> List[NDArray]:
        """
        Groups the lines of sight of the given queries by cells of longitude and latitude.

        Parameters
        ----------
        queries : np.ndarray
            Query points, shape (N, 3).
        directions : np.ndarray
            Directions of their lines of sight, shape (N, 3).

        Returns
        -------
        list of np.ndarray
            Indices of the queries in each group.
        """
        # longitudes and latitudes of the lines of sight, in degrees
        lonlat = (queries[:,1:] / self._angular_scale
                  if self._spherical else
                  np.degrees(np.c_[np.arctan2(directions[:,1], directions[:,0]), np.arcsin(np.clip(directions[:,2], -1, 1))]))
        # sort lines of sight by cell, and split them in groups of identical cells
        cells = np.floor((lonlat + [180., 90.]) / self._LOS_GROUPING_CELL_SIZE).astype(np.int64)
        cell_keys = cells[:,0] * (int(180. / self._LOS_GROUPING_CELL_SIZE) + 1) + cells[:,1]
        order = np.argsort(cell_keys, kind='stable')
        return np.split(order, np.flatnonzero(np.diff(cell_keys[order])) + 1)

    def _add_outer_values_on_hull(self, points: NDArray, values: NDArray) -> Tuple[NDArray,NDArray,NDArray]:
        """
        Adds points on the hull carrying the values of the outer data points, most of which lie below the hull:
        each of them is moved out along its line of sight to where that line of sight exits the hull. A data
        point counts as outer if it is the farthest from the center among its nearest neighbors in direction,
        which for data along lines of sight is the last point of each line of sight. Where several outer
        points land on the same spot, the value of the farthest one is kept, and spots already holding a data
        point are left as they are, as are the points just below the hull, already well represented there.

        Parameters
        ----------
        points : np.ndarray
            Data points completed with the center points, shape (N, 3).
        values : np.ndarray
            Corresponding values, shape (N,).

        Returns
        -------
        np.ndarray
            Points completed with those on the hull, shape (M, 3).
        np.ndarray
            Corresponding values, shape (M,).
        np.ndarray
            Hull faces on which the added points lie, shape (M-N,).
        """
        # distances from the center and unit directions of the lines of sight through the points
        if self._spherical:
            distances = points[:,0]
            lon, lat = np.radians(points[:,1] / self._angular_scale), np.radians(points[:,2] / self._angular_scale)
            directions = np.stack([np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon), np.sin(lat)], axis=-1)
        else:
            distances = np.linalg.norm(points, axis=1)
            directions = points / np.where(distances > 0, distances, 1.)[:,np.newaxis]
        # outer points, among the data (leaving out the center points)
        data = np.flatnonzero(distances > 0)
        if data.size == 0:
            return points, values, np.empty(0, dtype=int)
        neighbors = spatial.cKDTree(directions[data]).query(directions[data], k=min(self._OUTER_POINT_NEIGHBORS, data.size))[1]
        outer = data[distances[data] >= distances[data][neighbors.reshape(data.size, -1)].max(axis=1)]
        # where their lines of sight exit the hull
        origins = points[outer] * [0., 1., 1.] if self._spherical else None
        los_directions = np.broadcast_to([1., 0., 0.], (outer.size, 3)) if self._spherical else directions[outer]
        alphas, reaches_hull, exit_faces = self._clip_lines_of_sight_by_groups(points[outer], origins, los_directions)
        # (only for points hidden well below the hull: those just below it are already well represented there)
        hidden = reaches_hull & (alphas - distances[outer] > self._OUTER_POINT_MIN_RELATIVE_DEPTH * alphas)
        exits = (alphas[:,np.newaxis] * los_directions + (0. if origins is None else origins))[hidden]
        exit_values, exit_distances, exit_faces = values[outer][hidden], distances[outer][hidden], exit_faces[hidden]
        # keep the farthest outer point where several land on the same spot (up to rounding)...
        order = np.argsort(-exit_distances, kind='stable')
        _, first = np.unique(np.round(exits[order] / self._hull_plane_tolerance), axis=0, return_index=True)
        exits, exit_values, exit_faces = exits[order[first]], exit_values[order[first]], exit_faces[order[first]]
        # ... and leave out spots already holding a data point
        new = spatial.cKDTree(points).query(exits)[0] > self._hull_plane_tolerance
        return np.vstack([points, exits[new]]), np.hstack([values, exit_values[new]]), exit_faces[new]

    def _find_points_in_planes(self, points: NDArray, planes: NDArray) -> Tuple[NDArray,NDArray]:
        """
        Finds the planes among the given ones that each point lies in (within the hull plane tolerance), a point on
        an edge or a corner of the hull lying in several of them, processing the points in chunks.

        Parameters
        ----------
        points : np.ndarray
            Points, shape (M, 3).
        planes : np.ndarray
            Plane equations [normal, offset], shape (P, 4).

        Returns
        -------
        np.ndarray
            Index of the point of each (point, plane) pair found, shape (K,).
        np.ndarray
            Index of the plane of each pair, shape (K,).
        """
        found_points, found_planes = [], []
        chunk_size = max(1, self._LOS_CHUNK_MAX_ELEMENTS // planes.shape[0])
        for start in range(0, points.shape[0], chunk_size):
            in_plane = np.abs(points[start:start+chunk_size] @ planes[:,:-1].T + planes[:,-1]) <= self._hull_plane_tolerance
            point_indices, plane_indices = np.nonzero(in_plane)
            found_points.append(start + point_indices)
            found_planes.append(plane_indices)
        return np.concatenate(found_points), np.concatenate(found_planes)

    def _hull_plane_interpolator(self, plane: int) -> Tuple[Optional[interpolate.LinearNDInterpolator],NDArray,NDArray]:
        """
        Returns the linear interpolator within a plane of hull faces, over the points of the triangulation boundary
        lying in it, set in 2D coordinates of that plane (built on first use, and kept for later ones).

        Parameters
        ----------
        plane : int
            Index of the plane.

        Returns
        -------
        scipy.interpolate.LinearNDInterpolator or None
            Interpolator in plane coordinates (None if the points
            of the plane cannot be triangulated).
        np.ndarray
            Origin of the plane coordinates, shape (3,).
        np.ndarray
            Unit vectors of the plane coordinates, shape (2, 3).
        """
        if plane not in self._hull_plane_interpolators:
            indices = self._hull_plane_points[self._hull_plane_starts[plane]:self._hull_plane_starts[plane+1]]
            in_plane = self.linear_interpolator.tri.points[indices]
            normal = self._hull_planes[plane,:-1]
            first_axis = np.cross(normal, np.eye(3)[np.argmin(np.abs(normal))])
            first_axis /= np.linalg.norm(first_axis)
            axes = np.array([first_axis, np.cross(normal, first_axis)])
            try:
                interpolator = interpolate.LinearNDInterpolator((in_plane - in_plane[0]) @ axes.T,
                                                                self.linear_interpolator.values.ravel()[indices])
            except (spatial.QhullError, ValueError):
                interpolator = None
            self._hull_plane_interpolators[plane] = interpolator, in_plane[0], axes
        return self._hull_plane_interpolators[plane]

    def _interpolate_on_hull_planes(self, exits: NDArray, exit_faces: NDArray) -> NDArray:
        """
        Interpolates at points on the hull within the plane of the hull face each lies on: the value the linear
        interpolator gives there, without locating the points in the whole triangulation, which is slow next to
        its boundary. Points within rounding of a triangle of their plane, e.g. on an edge between two planes,
        count as inside it.

        Parameters
        ----------
        exits : np.ndarray
            Points on the hull, shape (N, 3).
        exit_faces : np.ndarray
            Indices of the hull faces they are on, shape (N,).

        Returns
        -------
        np.ndarray
            Interpolated values, nan where a point is outside of the triangles of its plane, shape (N,).
        """
        values = np.full(exits.shape[0], np.nan)
        planes = self._hull_face_planes[exit_faces]
        order = np.argsort(planes, kind='stable')
        for group in np.split(order, np.flatnonzero(np.diff(planes[order])) + 1):
            if group.size == 0:
                continue
            interpolator, origin, axes = self._hull_plane_interpolator(planes[group[0]])
            if interpolator is None:
                continue
            coordinates = (exits[group] - origin) @ axes.T
            group_values = interpolator(coordinates)
            # the few points that rounding leaves just outside of the triangles of their plane (e.g. exactly on an edge
            # between two planes) are located again with a tolerance, and interpolated with their barycentric weights
            missed = np.flatnonzero(np.isnan(group_values))
            if missed.size:
                triangles = interpolator.tri.find_simplex(coordinates[missed], tol=self._BARYCENTRIC_TOLERANCE)
                missed, triangles = missed[triangles >= 0], triangles[triangles >= 0]
                transforms = interpolator.tri.transform[triangles]
                weights = np.einsum('mij,mj->mi', transforms[:,:2], coordinates[missed] - transforms[:,2])
                weights = np.c_[weights, 1. - weights.sum(axis=1)]
                group_values[missed] = np.einsum('mi,mi->m', weights, interpolator.values.ravel()[interpolator.tri.simplices[triangles]])
            values[group] = group_values
        return values

    def _clip_lines_of_sight_by_groups(self, queries: NDArray, origins: Optional[NDArray], directions: NDArray) -> Tuple[NDArray, NDArray, NDArray]:
        """
        Clips the lines of sight of the given queries against the convex hull, grouping them by cells of
        longitude and latitude so that the prefilter retains only the few hull faces each group of
        neighboring lines of sight is likely to cross, and processing each group in chunks that bound
        the size of the intermediate arrays.

        Parameters
        ----------
        queries : np.ndarray
            Query points, shape (N, 3).
        origins : np.ndarray or None
            Starting points of their lines of sight, shape (N, 3), or None if all
            start at the origin of coordinates.
        directions : np.ndarray
            Directions of their lines of sight, shape (N, 3).

        Returns
        -------
        np.ndarray
            Alpha at which each line of sight exits the hull, shape (N,).
        np.ndarray
            Whether each line of sight reaches the hull at all, shape (N,).
        np.ndarray
            Index of the hull face through which each line of sight exits, shape (N,).
        """
        alpha_exit = np.empty(queries.shape[0])
        reaches_hull = np.empty(queries.shape[0], dtype=bool)
        exit_face = np.empty(queries.shape[0], dtype=int)
        for group in self._group_lines_of_sight(queries, directions):
            # candidate hull faces: those touching the center, which bound any LOS starting there, and
            # among the others, those likely to be crossed by the LOS of the group (in first approximation)
            candidate_faces = ~self._mask_hull_faces
            candidate_faces[self._mask_hull_faces] = self._mask_hull_faces_likely_to_interest(queries[group])
            chunk_size = max(1, self._LOS_CHUNK_MAX_ELEMENTS // max(1, int(np.count_nonzero(candidate_faces))))
            for chunk in np.split(group, np.arange(chunk_size, group.size, chunk_size)):
                alpha_exit[chunk], reaches_hull[chunk], exit_face[chunk] = self._clip_lines_of_sight_to_hull(
                    None if origins is None else origins[chunk], directions[chunk], candidate_faces)
        return alpha_exit, reaches_hull, exit_face

    def _clip_lines_of_sight_to_hull(self, origins: Optional[NDArray], directions: NDArray, faces: NDArray) -> Tuple[NDArray, NDArray, NDArray]:
        """
        Clips lines of sight origins + alpha*directions (alpha >= 0) against the convex hull,
        following the Cyrus-Beck algorithm: the hull is the intersection of the half-spaces
        n.x + d <= 0 of its faces, so each face either bounds alpha from above (if n.directions > 0,
        the line of sight exits through its plane) or from below (if n.directions < 0, it enters).
        Only a subset of faces may be used, as long as it includes the faces through which lines of
        sight enter and exit the hull, as well as those touching their origins.

        Parameters
        ----------
        origins : np.ndarray or None
            Starting points of the lines of sight, shape (N, 3), or None if all start
            at the origin of coordinates.
        directions : np.ndarray
            Directions of the lines of sight, shape (N, 3).
        faces : np.ndarray
            Boolean mask of the hull faces to use, shape (F,).

        Returns
        -------
        np.ndarray
            Alpha at which each line of sight exits the hull, shape (N,).
        np.ndarray
            Whether each line of sight reaches the hull at all, shape (N,).
        np.ndarray
            Index of the hull face through which each line of sight exits, shape (N,).
        """
        equations = self._convex_hull.equations[faces]
        normals, offsets = equations[:,:-1], equations[:,-1]
        # positive if origin is inside the face half-space (a single row shared by all if they start at the origin)
        numerators = -offsets[np.newaxis] if origins is None else -(origins @ normals.T + offsets)
        denominators = directions @ normals.T
        with np.errstate(divide='ignore', invalid='ignore'):
            alphas = numerators / denominators
        # (initial values make an empty set of faces yield no exit, hence a miss, instead of an error)
        exit_alphas = np.where(denominators > 0, alphas, np.inf)
        alpha_exit = np.min(exit_alphas, axis=1, initial=np.inf)
        exit_face = np.flatnonzero(faces)[np.argmin(exit_alphas, axis=1)] if exit_alphas.shape[1] else np.full(alpha_exit.shape, -1)
        # faces whose half-space strictly contains the origin of a line of sight bound its alpha from below by a
        # negative value at most, which can never prevent a hit: only the other faces need to be considered
        faces_not_containing = np.any(numerators <= 0, axis=0)
        bounds_below = (denominators[:,faces_not_containing] < 0) & (numerators[:,faces_not_containing] <= 0)
        alpha_enter = np.max(np.where(bounds_below, alphas[:,faces_not_containing], -np.inf), axis=1, initial=-np.inf)
        # lines of sight parallel to a face plane, while on its outer side, never enter the hull
        faces_outside = np.any(numerators < 0, axis=0)
        parallel_outside = np.any((denominators[:,faces_outside] == 0) & (numerators[:,faces_outside] < 0), axis=1)
        reaches_hull = (alpha_enter <= alpha_exit) & (alpha_exit > 0) & np.isfinite(alpha_exit) & ~parallel_outside
        return alpha_exit, reaches_hull, exit_face

    def _mask_hull_faces_likely_to_interest(self, data_vectors: NDArray) -> NDArray:
        """
        Flags, among the hull faces that do not touch the center, those that the lines of sight of the given queries are
        likely to cross (see ``_likely_to_interest``).

        Parameters
        ----------
        data_vectors : np.ndarray
            The queries, shape (N, 3), in the coordinates of the interpolation.

        Returns
        -------
        np.ndarray
            One flag per hull face that does not touch the center, shape (F,).
        """
        return self._likely_to_interest(data_vectors, *(self.__hull_circumcone if not self._spherical else self.__hull_circumcircle))

    def _likely_to_interest(self, data_vectors: NDArray, centers: NDArray, radii: NDArray) -> NDArray:
        """
        Flags the triangles whose circumcones (axes and half-angles, if cartesian) or circumcircles in longitude
        and latitude (centers and radii, if spherical) overlap with those enclosing the given points.

        Parameters
        ----------
        data_vectors : np.ndarray
            The points, shape (N, 3).
        centers : np.ndarray
            The axes of the circumcones, shape (F, 3), or the centers of the circumcircles, shape (F, 2).
        radii : np.ndarray
            The half-angles of the circumcones in radians, or the radii of the circumcircles, shape (F,).

        Returns
        -------
        np.ndarray
            One flag per triangle, shape (F,).
        """
        if not self._spherical:
            data_cone_axis, data_cone_angle = self._determine_cone_containing_points(data_vectors)
            return clipped_arccos(np.dot(centers, data_cone_axis)) < radii + data_cone_angle + self._PREFILTER_MARGIN
        else:
            data_circle_center, data_circle_radius = self._determine_smallest_circle_enclosing_points(data_vectors[:,1:])
            return np.linalg.norm(centers - data_circle_center, axis=1) < radii + data_circle_radius + self._PREFILTER_MARGIN


    @staticmethod
    def _complete_points_values_with_center(points: NDArray, values: NDArray,
                                            value_at_center: float,
                                            spherical: bool) -> Tuple[NDArray,NDArray]:
        """
        Adds to the data the points standing for the center, where lines of sight start, with value
        value_at_center: the origin if cartesian, or a floor at r=0 if spherical. The floor points lie
        right below the vertices of the downward-facing hull faces of the data, so that they cover
        exactly its footprint in longitude and latitude, and lines of sight outside of it miss the hull.
        Data points already at the center are kept, their values superseding value_at_center there.

        Parameters
        ----------
        points : np.ndarray
            Data points, shape (N, 3), as [r, lon, lat] if spherical.
        values : np.ndarray
            Data values, shape (N,).
        value_at_center : float
            Value of the added center points.
        spherical : bool
            Whether points are spherical coordinates [r, lon, lat] rather than cartesian.

        Returns
        -------
        np.ndarray
            Completed points, the added center points first, shape (M, 3).
        np.ndarray
            Corresponding values, shape (M,).
        """
        if not spherical:
            # add the center (origin), unless the data already has it, in which case its value supersedes value_at_center
            if not np.any(np.all(points == 0, axis=1)):
                points = np.vstack([np.zeros(points.shape[1]), points])
                values = np.hstack([value_at_center, values])
        else:
            # the center being the r=0 plane, add a floor of points there with value_at_center, directly below the
            # vertices of the downward-facing hull faces (normal pointing towards r<0): it covers exactly the footprint
            # of the data in longitude and latitude, and each LOS goes from the floor to the data right above it
            convex_hull = spatial.ConvexHull(points)
            lower_vertices = np.unique(convex_hull.simplices[convex_hull.equations[:,0] < 0])
            floor = np.unique(points[lower_vertices] * [0, 1, 1], axis=0)
            # data points already at r=0 are kept as such, their values superseding value_at_center there
            lonlat_at_r_zero = {tuple(lonlat) for lonlat in points[points[:,0] == 0, 1:]}
            floor = floor[[tuple(lonlat) not in lonlat_at_r_zero for lonlat in floor[:,1:]]].reshape(-1, 3)
            points = np.vstack([floor, points])
            values = np.hstack([value_at_center*np.ones(floor.shape[0]), values])
        return points, values

    @staticmethod
    def _longitude_offset_to_largest_gap(longitudes: NDArray) -> float:
        """
        Determines the longitude offset that moves the seam at lon=+-180 to the middle of the largest gap
        between the given longitudes, going around the full circle.

        Parameters
        ----------
        longitudes : np.ndarray
            Longitudes in degrees within [-180, 180), shape (N,).

        Returns
        -------
        float
            Longitude offset in degrees, to be subtracted from longitudes.
        """
        longitudes = np.unique(longitudes)
        gaps = np.diff(np.append(longitudes, longitudes[0] + 360.))
        largest = np.argmax(gaps)
        return longitudes[largest] + gaps[largest]/2 - 180.

    @classmethod
    def _duplicate_across_longitude_seam(cls, points: NDArray, values: NDArray) -> Tuple[NDArray,NDArray]:
        """
        If the data has no significant gap in longitude at the seam (lon=+-180), as is the case of all-sky
        data, duplicates the points within a margin of the seam on its other side (lon -/+ 360), so that
        the interpolation joins both sides. The margin is a few times the typical spacing between
        neighboring data points in longitude and latitude, and a gap counts as significant if wider.

        Parameters
        ----------
        points : np.ndarray
            Spherical coordinates [r, lon, lat] of the data, the seam being in the
            largest gap between their longitudes, shape (N, 3).
        values : np.ndarray
            Data values, shape (N,).

        Returns
        -------
        np.ndarray
            Points completed with their duplicates, shape (M, 3).
        np.ndarray
            Corresponding values, shape (M,).
        """
        lonlat = np.unique(points[:,1:], axis=0)  # (several points may share a line of sight)
        if lonlat.shape[0] < 2:
            return points, values
        spacing = np.median(spatial.cKDTree(lonlat).query(lonlat, k=2)[0][:,1])
        margin = cls._SEAM_MARGIN_IN_SPACINGS * spacing
        if 360. + lonlat[:,0].min() - lonlat[:,0].max() >= margin:  # gap at the seam
            return points, values
        near_east, near_west = points[:,1] >= 180. - margin, points[:,1] < -180. + margin
        return (np.vstack([points, points[near_east] - [0., 360., 0.], points[near_west] + [0., 360., 0.]]),
                np.hstack([values, values[near_east], values[near_west]]))

    @staticmethod
    def _rotate_longitudes(points: NDArray, offset: float) -> NDArray:
        """
        Subtracts an offset from the longitudes of spherical coordinates [r, lon, lat], wrapping the
        result back into [-180, 180) degrees.

        Parameters
        ----------
        points : np.ndarray
            Spherical coordinates [r, lon, lat], shape (N, 3).
        offset : float
            Longitude offset in degrees.

        Returns
        -------
        np.ndarray
            Spherical coordinates with rotated longitudes, shape (N, 3).
        """
        rotated = points.copy()
        rotated[:,1] = (points[:,1] - offset + 180.) % 360. - 180.
        return rotated

    @staticmethod
    def _convert_cartesian_points_to_spherical(points: NDArray) -> NDArray:
        """
        Converts cartesian points to spherical coordinates [r, lon, lat], with longitude in [-180, 180)
        and latitude in [-90, 90] degrees.

        Parameters
        ----------
        points : np.ndarray
            Cartesian points, shape (N, 3).

        Returns
        -------
        np.ndarray
            Spherical coordinates [r, lon, lat] of the points, shape (N, 3).
        """
        r,lat,lon = coordinates.cartesian_to_spherical(*tuple(points.T))
        return np.array([
            r,
            (lon.to(units.deg)+180*units.deg)%(360*units.deg)-180*units.deg,
            lat.to(units.deg)
            ]).T
    
    @staticmethod
    def _get_circumcone_axes_and_angles_of_simplices(simplices: NDArray) -> Tuple[NDArray,NDArray]:
        """
        Finds the cones with their apex at the origin that circumscribe triangles: each one has the three vertices of
        its triangle on its surface.

        Parameters
        ----------
        simplices : np.ndarray
            The vertices of the triangles, shape (F, 3, 3).

        Returns
        -------
        np.ndarray
            The unit vectors of the axes of the cones, oriented towards the triangles, shape (F, 3).
        np.ndarray
            The half-angles of the cones in radians, shape (F,).
        """
        # convert simplices vectors to unit vectors (uvec1, uvec2, uvec3)
        unit_temp = simplices / np.linalg.norm(simplices, axis=2)[..., np.newaxis]
        # determine potential cone axis as cross product of uvec2-uvec1 and uvec3-uvec2
        cone_axes = np.cross(*tuple(np.diff(unit_temp, axis=1).swapaxes(0,1)))
        # normalize and orient cone axes towards the hull faces
        cone_axes *= np.sign(cone_axes[:,np.newaxis] @ simplices[:,0][...,np.newaxis])[..., 0] / np.linalg.norm(cone_axes, axis=1)[..., np.newaxis]
        # find cone angle as the largest possible angle among all 3 angles between uveci and cone axes (should all be equal anyway)
        # (an array, as the minimum is taken over an axis: clipped_arccos only gives a float for a float)
        cone_angles = cast(NDArray, clipped_arccos(np.min((cone_axes[:,np.newaxis,np.newaxis] @ unit_temp[...,np.newaxis])[...,0,0], axis=1)))
        return cone_axes, cone_angles

    @staticmethod    
    def _determine_cone_containing_points(points: NDArray) -> Tuple[NDArray,float]:
        """
        Determines a cone (axis and half-angle) containing the directions of the given points, using
        their mean direction as axis. For grouped directions, this is close to the smallest such cone,
        at a fraction of the cost of optimizing the axis. Falls back to the whole sky (half-angle pi)
        when the directions average out to no particular one, or when none of the points has one: a
        point at the origin has no direction, and is left out.

        Parameters
        ----------
        points : np.ndarray
            Points whose directions from the origin the cone must contain, shape (N, 3).

        Returns
        -------
        np.ndarray
            Unit vector of the cone axis, shape (3,).
        float
            Half-angle of the cone in radians.
        """
        norms = np.linalg.norm(points, axis=1)
        has_direction = norms > 0.
        if not has_direction.any():
            return np.array([1., 0., 0.]), np.pi
        unit_vectors = points[has_direction] / norms[has_direction, np.newaxis]
        cone_axis = np.mean(unit_vectors, axis=0)
        norm = np.linalg.norm(cone_axis)
        if norm < 1e-12:
            return np.array([1., 0., 0.]), np.pi
        cone_axis /= norm
        return cone_axis, np.max(clipped_arccos(unit_vectors @ cone_axis))

    @staticmethod
    def _get_circumcircle_center_and_radii_of_simplices(triangles: NDArray) -> Tuple[NDArray,NDArray]:
        """
        Finds the circles that circumscribe triangles of a plane.

        Parameters
        ----------
        triangles : np.ndarray
            The vertices of the triangles, shape (F, 3, 2).

        Returns
        -------
        np.ndarray
            The centers of the circles, shape (F, 2).
        np.ndarray
            The radii of the circles, shape (F,).
        """
        # https://en.wikipedia.org/wiki/Circumcircle#Circumcenter_vector
        # determine triangle opposite vertices lengths squared (a^2,b^2,c^2)
        triangle_sides_squared = np.sum(np.diff(triangles[:,[1,2,0,1]], axis=1)**2, axis=2)
        # derive from these the resulting barycentric coordinates of the circumcenter
        center_barycentric = triangle_sides_squared*np.sum([[[-1,1,1],[1,-1,1],[1,1,-1]]]*triangle_sides_squared[:,np.newaxis],axis=2)
        # and eventually the cartesian coordinates of the vector pointing to the circumcenter
        circumcenters = np.sum((center_barycentric/np.sum(center_barycentric, axis=1)[..., np.newaxis])[...,np.newaxis]*triangles, axis=1)
        # find the circumradii as the maximal possible one (all should be equal anyway)
        circumradii = np.max(np.linalg.norm(triangles - circumcenters[:,np.newaxis],axis=2), axis=1)
        return circumcenters, circumradii
    
    @staticmethod
    def _determine_smallest_circle_enclosing_points(points: NDArray) -> Tuple[NDArray,float]:
        """
        Determines a circle that contains the given points of a plane: the smallest one, which OpenCV finds, with its radius
        taken as the distance from its center to the farthest point, so that rounding leaves no point out of it.

        Parameters
        ----------
        points : np.ndarray
            The points, shape (N, 2).

        Returns
        -------
        np.ndarray
            The center of the circle, shape (2,).
        float
            The radius of the circle.
        """
        # OpenCV works in float32, whose rounding is relative to the numbers that it is given, while the padding that it puts
        # on the radius, so that the circle contains its points, is a fixed 1e-4: for the large coordinates of a map of large
        # distances the circle did not contain its own points. It is given the points around their mean, where the numbers are
        # as small as the cloud is, and its circle is taken back to where the points are, with for radius the distance to the
        # farthest point from its center, in float64, so that no point is left out of the circle by rounding
        points = np.asarray(points, dtype=float)
        shift = points.mean(axis=0)
        center, _ = cv2.minEnclosingCircle((points - shift).astype('float32'))
        center = shift + np.array(center, dtype=float)
        return center, float(np.linalg.norm(points - center, axis=1).max())


class _LinearLOSProfiles:
    """
    Piecewise linear profiles of values along a set of lines of sight (sightlines), each defined by values at
    given distances from the center, and evaluated at many (sightline, distance) pairs at once.

    Along each sightline, the profile goes linearly from value_at_center at the center to the value of its first
    point (unless that point is at the center itself, its value then superseding value_at_center), through all
    of its points in order of distance (in order of value for points at the same distance, making a step there),
    and holds the value of its last point beyond it (or is nan beyond it if extrapolate is False).
    """
    def __init__(self, sightlines: NDArray, distances: NDArray, values: NDArray,
                 value_at_center: float = 0., extrapolate: bool = True) -> None:
        """
        Parameters
        ----------
        sightlines : array_like
            Identifier of the sightline of each point, shape (N,). Identifiers can be of
            any sortable type, and are numbered by sorted order (see sightline_ids).
        distances : array_like
            Distances of the points from the center, shape (N,).
        values : array_like
            Values at the points, shape (N,).
        value_at_center : float, optional
            Value at the center of every sightline. Default is 0.
        extrapolate : bool, optional
            Whether profiles hold their last value beyond their last point, rather
            than being nan there. Default is True.
        """
        sightlines, distances, values = np.asarray(sightlines), np.asarray(distances, dtype=float), np.asarray(values, dtype=float)
        if not sightlines.shape == distances.shape == values.shape or sightlines.ndim != 1:
            raise ValueError("sightlines, distances and values must be 1-D arrays of the same length")
        if not (np.all(np.isfinite(distances)) and np.all(distances >= 0) and np.all(np.isfinite(values))):
            raise ValueError("distances must be finite and non-negative, and values finite")
        self.sightline_ids, numbers = np.unique(sightlines, return_inverse=True)
        numbers = numbers.ravel()
        self._extrapolate = extrapolate
        # start every sightline at the center, unless it already has a point there
        starts_at_center = np.zeros(self.sightline_ids.size, dtype=bool)
        starts_at_center[numbers[distances == 0]] = True
        missing_center = np.flatnonzero(~starts_at_center)
        numbers = np.append(numbers, missing_center)
        distances = np.append(distances, np.zeros(missing_center.size))
        values = np.append(values, np.full(missing_center.size, value_at_center, dtype=float))
        # all points sorted by sightline, then distance (then value, for points at the same distance)
        order = np.lexsort((values, distances, numbers))
        self._numbers, self._distances, self._values = numbers[order], distances[order], values[order]
        self._starts = np.searchsorted(self._numbers, np.arange(self.sightline_ids.size + 1))
        # a single sorted key over all sightlines: distances shifted by a span larger than any distance per sightline
        self._span = 2. * self._distances.max() + 1.
        self._keys = self._numbers * self._span + self._distances

    def __call__(self, sightline_numbers: NDArray, distances: NDArray) -> NDArray:
        """
        Evaluates the profiles of the given sightlines at the given distances.

        Parameters
        ----------
        sightline_numbers : array_like
            Numbers of the sightlines, i.e. indices into sightline_ids, shape (M,).
        distances : array_like
            Non-negative distances at which to evaluate them, shape (M,).

        Returns
        -------
        np.ndarray
            Values of the profiles, shape (M,).
        """
        sightline_numbers, distances = np.asarray(sightline_numbers), np.asarray(distances, dtype=float)
        first, last = self._starts[sightline_numbers], self._starts[sightline_numbers+1] - 1
        # index of the first point of the sightline beyond the distance, at most its last point
        upper = np.clip(np.searchsorted(self._keys, sightline_numbers * self._span + distances, side='right'), first + 1, last)
        lower = np.maximum(upper - 1, first)  # (a sightline with its center point only has a single point)
        upper = np.maximum(upper, lower)
        with np.errstate(divide='ignore', invalid='ignore'):
            weights = np.clip((distances - self._distances[lower]) / (self._distances[upper] - self._distances[lower]), 0., 1.)
        weights[~np.isfinite(weights)] = 1.  # (points at the same distance, or a single point)
        result = (1. - weights) * self._values[lower] + weights * self._values[upper]
        # beyond the last point: hold its value, or nan
        beyond = distances > self._distances[last]
        result[beyond] = self._values[last[beyond]] if self._extrapolate else np.nan
        return result


class LinearLOSGridInterpolatorExtrapolator:
    """
    Interpolator of values given along lines of sight (sightlines) from a center, as in dust maps made of sky pixels and
    distance bins, with extrapolation beyond the data along the sightlines.

    The extinction driver uses it for the column density of a map of the Milky Way (``Marshall2006``). It is called like
    ``scipy.interpolate.LinearNDInterpolator``, with queries relative to the center, and ``__init__`` describes how it is made.
    """
    # number of queries processed at once, bounding the size of the intermediate arrays
    _QUERY_CHUNK_SIZE: int = 2**17
    # margin below which a barycentric weight counts as 0
    _BARYCENTRIC_TOLERANCE: float = 1e-9
    # width of the margin within which sightlines are copied across the longitude seam (for sightlines without a gap
    # in longitude), in units of the typical spacing between neighboring sightlines
    _SEAM_MARGIN_IN_SPACINGS: float = 3.

    def __init__(self, longitudes: NDArray, latitudes: NDArray, distances: NDArray, values: NDArray,
                 sightlines: Optional[NDArray] = None, value_at_center: float = 0., extrapolator: bool = True,
                 miss_value: Optional[float] = None, max_edge_in_spacings: Optional[float] = None) -> None:
        """
        Linear interpolation of data organized along lines of sight (sightlines) from the center, as in dust
        maps given as sky pixels times distance bins, with line-of-sight extrapolation beyond the data.

        Each sightline is a point in (longitude, latitude), and these points are triangulated (Delaunay) in that
        plane, with longitudes rotated so that the seam at lon=+-180 falls in the largest gap between those of the
        sightlines, or with sightlines copied across it if they have no gap there (e.g. all-sky maps). Along each sightline, values go linearly from value_at_center at the center through the points of
        the sightline, and hold the value of its last point beyond it. A query at a given distance and direction
        takes the values of the three sightlines of the triangle containing its (longitude, latitude) at that
        distance, averaged with its barycentric weights in that triangle. The interpolation is therefore exact
        along the sightlines, continuous, and keeps values that increase along every sightline increasing (e.g.
        column densities). Queries whose (longitude, latitude) is outside every triangle take miss_value.

        By default, the footprint of the data is the convex hull of the sightlines in (longitude, latitude): holes
        and concave parts of the footprint are covered by the triangles spanning them. With max_edge_in_spacings,
        triangles with an edge longer than that many times the spacing between the sightlines at their vertices
        (each to its nearest other sightline) are instead left out of the footprint.

        Parameters
        ----------
        longitudes : array_like, shape (N,)
            Longitudes of the data points in degrees, where the longitude of cartesian coordinates (x, y, z) is
            the angle from the x axis towards the y axis (taken within [-180, 180)).
        latitudes : array_like, shape (N,)
            Latitudes of the data points in degrees, towards the z axis.
        distances : array_like, shape (N,)
            Distances of the data points from the center.
        values : array_like, shape (N,)
            Data values at the points, which must be finite.
        sightlines : array_like, shape (N,), optional
            Identifier of the sightline of each point. Default is to identify sightlines by identical longitudes
            and latitudes.
        value_at_center : float, optional
            Value at the center, where sightlines start (superseded on a sightline by any of its points at
            distance 0). Default is 0.
        extrapolator : bool, optional
            Whether to extrapolate beyond the last point of each sightline. If False, queries beyond it and those
            outside every triangle return nan. Default is True.
        miss_value : float, optional
            Value of queries whose (longitude, latitude) is outside every triangle. Default is value_at_center.
        max_edge_in_spacings : float, optional
            Longest edge of the triangles included in the footprint, in units of the spacing between the
            sightlines at their vertices (e.g. 3 to leave out holes and concave parts of the footprint wider than
            about 3 sightline spacings). Default is to include all triangles (the footprint being the convex hull
            of the sightlines).

        Notes
        -----
        Instances are called like scipy.interpolate.LinearNDInterpolator, with cartesian query points relative
        to the center: an array of points of shape (..., 3), or one array per coordinate, returning an array of
        shape (...). Scalar coordinates return a 0-d array, queries with non-finite coordinates return nan, and
        a query at the center returns value_at_center.
        """
        longitudes, latitudes = np.asarray(longitudes, dtype=float), np.asarray(latitudes, dtype=float)
        if not longitudes.shape == latitudes.shape == np.shape(distances) == np.shape(values) or longitudes.ndim != 1:
            raise ValueError("longitudes, latitudes, distances and values must be 1-D arrays of the same length")
        if not (np.all(np.isfinite(longitudes)) and np.all(np.abs(latitudes) <= 90)):
            raise ValueError("longitudes must be finite, and latitudes within [-90, 90] degrees")
        longitudes = (longitudes + 180.) % 360. - 180.
        if sightlines is None:
            sightlines = np.unique(np.c_[longitudes, latitudes], axis=0, return_inverse=True)[1].ravel()
        self._value_at_center = value_at_center
        self._miss_value = (value_at_center if miss_value is None else miss_value) if extrapolator else np.nan
        self._profiles = _LinearLOSProfiles(sightlines, distances, values, value_at_center, extrapolate=extrapolator)
        # (longitude, latitude) of each sightline (numbered as in the profiles)
        _, first_points, numbers = np.unique(sightlines, return_index=True, return_inverse=True)
        lonlat = np.c_[longitudes, latitudes]
        if np.any(lonlat != lonlat[first_points][numbers.ravel()]):
            raise ValueError("all points of a sightline must have the same longitude and latitude")
        lonlat = lonlat[first_points]
        # spacing of each sightline to its nearest other one in (longitude, latitude), and typical spacing
        spacings = spatial.cKDTree(lonlat).query(lonlat, k=2)[0][:,1]
        spacing = np.median(spacings)
        # rotate longitudes so that the seam at lon=+-180 falls in the largest gap between sightline longitudes, where
        # it cannot separate sightlines lying on both sides of it (queries are rotated the same way)...
        self._longitude_offset = LinearNDInterpolatorLOSExtrapolator._longitude_offset_to_largest_gap(lonlat[:,0])
        lonlat[:,0] = self._rotate_longitudes(lonlat[:,0], self._longitude_offset)
        # ... and if no significant gap remains (e.g. all-sky maps), copy the sightlines near the seam to its other
        # side (lon -/+ 360), so that triangles join both sides across it
        vertices, vertex_sightlines = self._copy_across_longitude_seam(lonlat, self._SEAM_MARGIN_IN_SPACINGS * spacing)
        # Delaunay triangulation of the sightlines in (longitude, latitude) (made in an order independent of the
        # sightline identifiers, for ties between equivalent triangulations, e.g. of the four corners of a regular
        # grid cell, to be broken the same way whatever these are)
        order = np.lexsort(vertices.T)
        try:
            self._triangulation = spatial.Delaunay(vertices[order])
        except spatial.QhullError as error:
            raise ValueError("sightlines must include at least 3 not all aligned in (longitude, latitude)") from error
        self._triangle_sightlines = vertex_sightlines[order][self._triangulation.simplices]
        # triangles left out of the footprint, if their longest edge exceeds max_edge_in_spacings times the spacing of
        # the sightlines at their vertices
        self._outside_footprint = np.zeros(self._triangle_sightlines.shape[0], dtype=bool)
        if max_edge_in_spacings is not None:
            if not max_edge_in_spacings > 0:
                raise ValueError("max_edge_in_spacings must be positive")
            corners = self._triangulation.points[self._triangulation.simplices]
            longest_edges = np.max(np.linalg.norm(corners - np.roll(corners, 1, axis=1), axis=2), axis=1)
            self._outside_footprint = longest_edges > max_edge_in_spacings * spacings[self._triangle_sightlines].max(axis=1)
        # width of the strips of longitude in which queries are sorted before locating them in the triangulation, so
        # that consecutive queries are close and scipy's search walks only a few triangles from one to the next
        self._strip_width = spacing

    def __call__(self, *args: Any) -> NDArray:
        """
        Interpolate at query points, relative to the center, from the profiles of the three sightlines of the triangle that
        contains the direction of each, weighed by its barycentric coordinates there.

        Parameters
        ----------
        *args
            The query points, as ``scipy.interpolate.LinearNDInterpolator`` takes them: one array of points of shape
            (..., 3), or one array per coordinate.

        Returns
        -------
        values : np.ndarray
            The interpolated values, shape (...). A query at the center gives the value at the center, one whose
            coordinates are not finite gives nan, and one whose direction is outside every triangle gives the value of
            a miss.
        """
        xi = LinearNDInterpolatorLOSExtrapolator._query_points_from_args(args, 3)
        query_shape = xi.shape[:-1]
        xi = xi.reshape(-1, 3).astype(float)
        result = np.full(xi.shape[0], np.nan)
        distances = np.linalg.norm(xi, axis=1)
        result[distances == 0] = self._value_at_center
        queries = np.flatnonzero(np.isfinite(distances) & (distances > 0))
        for chunk in np.split(queries, np.arange(self._QUERY_CHUNK_SIZE, queries.size, self._QUERY_CHUNK_SIZE)):
            lonlat = np.c_[self._rotate_longitudes(np.degrees(np.arctan2(xi[chunk,1], xi[chunk,0])), self._longitude_offset),
                           np.degrees(np.arcsin(np.clip(xi[chunk,2] / distances[chunk], -1., 1.)))]
            triangles, weights, found = self._locate(lonlat)
            # (weights within rounding of 0, e.g. of the other vertices for a query along a sightline, are set to
            # exactly 0, for those sightlines not to matter at all, even where their profile is nan)
            weights = np.where(found[:,np.newaxis] & (weights > self._BARYCENTRIC_TOLERANCE), weights, 0.)
            weights[found] /= weights[found].sum(axis=1, keepdims=True)  # (queries outside every triangle keep weights 0)
            values = sum(np.where(weights[:,i] > 0, weights[:,i] * self._profiles(triangles[:,i], distances[chunk]), 0.)
                         for i in range(3))
            result[chunk] = np.where(found, values, self._miss_value)
        return result.reshape(query_shape)

    @staticmethod
    def _rotate_longitudes(longitudes: NDArray, offset: float) -> NDArray:
        """
        Subtracts an offset from longitudes in degrees, wrapping the result back into [-180, 180).

        Parameters
        ----------
        longitudes : np.ndarray
            Longitudes in degrees.
        offset : float
            Longitude offset in degrees.

        Returns
        -------
        np.ndarray
            The longitudes with the offset subtracted, within [-180, 180) degrees, with the shape that was given.
        """
        return (longitudes - offset + 180.) % 360. - 180.

    @staticmethod
    def _copy_across_longitude_seam(lonlat: NDArray, margin: float) -> Tuple[NDArray,NDArray]:
        """
        If the sightlines have no gap in longitude at the seam (lon=+-180) at least as wide as the given margin, as
        is the case of all-sky maps, copies the sightlines within that margin of the seam on its other side
        (lon -/+ 360).

        Parameters
        ----------
        lonlat : np.ndarray
            Longitudes within [-180, 180) and latitudes of the sightlines in degrees, the seam
            being in the largest gap between their longitudes, shape (N, 2).
        margin : float
            Width of the margin in degrees.

        Returns
        -------
        np.ndarray
            Longitudes and latitudes of the sightlines followed by those of their copies, shape (M, 2).
        np.ndarray
            Number of the sightline of each of these, shape (M,).
        """
        sightlines = np.arange(lonlat.shape[0])
        if 360. + lonlat[:,0].min() - lonlat[:,0].max() >= margin:  # gap at the seam
            return lonlat, sightlines
        near_east, near_west = lonlat[:,0] >= 180. - margin, lonlat[:,0] < -180. + margin
        return (np.vstack([lonlat, lonlat[near_east] - [360., 0.], lonlat[near_west] + [360., 0.]]),
                np.concatenate([sightlines, sightlines[near_east], sightlines[near_west]]))

    def _locate(self, lonlat: NDArray) -> Tuple[NDArray,NDArray,NDArray]:
        """
        Locates points of (longitude, latitude) in the triangulation of the sightlines.

        Parameters
        ----------
        lonlat : np.ndarray
            Longitudes and latitudes in degrees, shape (M, 2).

        Returns
        -------
        np.ndarray
            Sightline numbers of the vertices of the triangle containing each point, shape (M, 3).
        np.ndarray
            Barycentric weights of each point in that triangle, shape (M, 3).
        np.ndarray
            Whether each point is inside a triangle of the footprint, shape (M,).
        """
        order = np.lexsort((lonlat[:,1], np.floor(lonlat[:,0] / self._strip_width)))
        triangles = np.empty(lonlat.shape[0], dtype=int)
        # (a point within rounding of a triangle, e.g. exactly at a sightline on the edge of the triangulation, counts in it)
        triangles[order] = self._triangulation.find_simplex(lonlat[order], tol=self._BARYCENTRIC_TOLERANCE)
        found = triangles >= 0
        found[found] = ~self._outside_footprint[triangles[found]]
        transforms = self._triangulation.transform[triangles]
        weights = np.einsum('mij,mj->mi', transforms[:,:2], lonlat - transforms[:,2])
        weights = np.c_[weights, 1. - weights.sum(axis=1)]
        weights[~found] = np.nan
        return self._triangle_sightlines[triangles], weights, found

if __name__ == '__main__':
    raise NotImplementedError()
