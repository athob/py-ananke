#!/usr/bin/env python
#
# Author: Adrien CR Thob
# Copyright (C) 2022  Adrien CR Thob
#
# This file is part of the py-ananke project,
# <https://github.com/athob/py-ananke>, which is licensed
# under the GNU Affero General Public License v3.0 (AGPL-3.0).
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
from typing import Optional, Tuple, List, Union
from numpy.typing import NDArray
from functools import cached_property
import re
import docstring_parser as DS_parser
import numpy as np
from scipy import interpolate, spatial
from astropy import units, coordinates
import pandas as pd
import vaex
import cv2

from galaxia_ananke import utils as Gutils

__all__ = ['classproperty', 'compare_given_and_required', 'confirm_equal_length_arrays_in_dict', 'PDOrVaexDF', 'RecordingDataFrame', 'extract_parameters_from_docstring', 'extract_notes_from_docstring', 'LinearNDInterpolatorLOSExtrapolator']

classproperty = Gutils.classproperty

compare_given_and_required = Gutils.compare_given_and_required

confirm_equal_length_arrays_in_dict = Gutils.confirm_equal_length_arrays_in_dict

PDOrVaexDF = Union[pd.DataFrame, vaex.DataFrame]

class RecordingDataFrame(pd.DataFrame):
    """
    Pandas DataFrame that records all its used keys from getitem
    """
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._record_of_all_used_keys = set()
    def _add_to_record_of_all_used_keys(self, keys):
        if isinstance(keys, str):
            keys = [keys]
        for key in keys:
            self._record_of_all_used_keys.add(key)
    def __getitem__(self, key):
        self._add_to_record_of_all_used_keys(key)
        return super().__getitem__(key)
    # def __setitem__(self, key, value):
    #     self._add_to_record_of_all_used_keys(key)
    #     super().__setitem__(key, value)
    # def __delitem__(self, key):
    #     self._add_to_record_of_all_used_keys(key)
    #     super().__delitem__(key)
    @property
    def record_of_all_used_keys(self):
        return self._record_of_all_used_keys


def extract_parameters_from_docstring(docstring: str, parameters: Optional[List[str]] = None, ignore: Optional[List[str]] = None) -> str:
    input_DS = DS_parser.parse(docstring)
    output_DS = DS_parser.Docstring()
    output_DS.style = input_DS.style
    output_DS.meta = [param
                      for param in input_DS.params
                      if (True if parameters is None else param.arg_name in parameters) and (True if ignore is None else param.arg_name not in ignore)]
    temp_docstring = re.split("\n-*\n",DS_parser.compose(output_DS),maxsplit=1)[1]
    return '\n'.join([line if line[:1] in ['', ' '] else f"\n{line}" for line in temp_docstring.split('\n')])


def extract_notes_from_docstring(docstring: str) -> str:
    input_DS = DS_parser.parse(docstring)
    output_DS = DS_parser.Docstring()
    output_DS.style = input_DS.style
    output_DS.meta = [meta for meta in input_DS.meta if 'notes' in meta.args]
    return re.split("\n-*\n",DS_parser.compose(output_DS),maxsplit=1)[1]


class LinearNDInterpolatorNNExtrapolator:
    def __init__(self, points: NDArray, values: NDArray, **kwargs):
        """
        Use ND-linear interpolation over the convex hull of points, and nearest neighbor outside (for
        extrapolation)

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

    def __call__(self, *args) -> Union[float, NDArray]:
        t = self.linear_interpolator(*args)
        t[np.isnan(t)] = self.nearest_neighbor_interpolator(*args)[np.isnan(t)]  # TODO reduce unnecessary interpolation use?
        # if t.size == 1:
        #     return t.item(0)
        return t

def clipped_arccos(x: Union[float,NDArray]) -> Union[float,NDArray]:
    """
    Computes numpy.arccos after clipping its argument to [-1, 1].

    Cosines obtained from dot products of unit vectors can exceed 1 in
    absolute value by a few ulps due to rounding, for which numpy.arccos
    would return nan instead of the angle.

    Args:
        x (float or np.ndarray): The cosine value(s).

    Returns:
        float or np.ndarray: The corresponding angle(s) in radians.
    """
    return np.arccos(np.clip(x, -1., 1.))


class LinearNDInterpolatorLOSExtrapolator:
    # margin added to the prefilter overlap tests: lines of sight exactly through a hull vertex lie exactly on the
    # circumcone (or circumcircle) of each adjacent face, which rounding could otherwise exclude altogether
    _PREFILTER_MARGIN: float = 1e-9
    # distance from a hull face plane, relative to the extent of the hull, below which a point is considered on it
    _HULL_PLANE_RELATIVE_TOLERANCE: float = 1e-12
    # lines of sight are clipped against the hull in groups within cells of longitude and latitude of this size
    # (degrees), each with its own candidate hull faces...
    _LOS_GROUPING_CELL_SIZE: float = 20.
    # ... and in chunks of at most this many (lines of sight) x (candidate hull faces) intermediate array elements
    _LOS_CHUNK_MAX_ELEMENTS: int = 2**22

    def __init__(self, points: NDArray, values: NDArray, value_at_center: float = 0., spherical: bool = False, extrapolator: bool = True, miss_value: Optional[float] = None, **kwargs):
        """
        Use ND-linear interpolation over the convex hull of points, and line-of-sight last neighbor
        outside (for extrapolation)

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
        self._extrapolator: bool = extrapolator
        # value returned when a line-of-sight does not reach the hull (defaults to the value at the center)
        self._miss_value: float = value_at_center if miss_value is None else miss_value
        points = np.asarray(points)
        values = np.asarray(values)
        points, values = self._complete_points_values_with_center(points, values, value_at_center, self._spherical)
        self.linear_interpolator: interpolate.LinearNDInterpolator = interpolate.LinearNDInterpolator(points, values, **kwargs)
        self._calibrating_center = np.mean(points,axis=0)
        self.linear_interpolator(self._calibrating_center)
        self._convex_hull = spatial.ConvexHull(self.linear_interpolator.tri.points[np.unique(self.linear_interpolator.tri.convex_hull)])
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
        # self._hull_circumcone_axes, self._hull_circumcone_angles = self._get_circumcone_axes_and_angles_of_simplices(self._convex_hull.points[self._convex_hull.simplices[self._mask_hull_faces]])
        # self._hull_circumcircle_centers, self._hull_circumcircle_radii = self._get_circumcircle_center_and_radii_of_simplices(self._convex_hull.points[self._convex_hull.simplices[self._mask_hull_faces],1:])
        self._hull_equations = self._convex_hull.equations[self._mask_hull_faces].T
        self._hull_normals, self._hull_offsets = self._hull_equations[:-1], self._hull_equations[-1]

    @cached_property
    def __hull_circumcone(self) -> Tuple[NDArray,NDArray]:
        return self._get_circumcone_axes_and_angles_of_simplices(self._hull_vertices)
    
    @property
    def _hull_circumcone_axes(self) -> NDArray:
        return self.__hull_circumcone[0]
    
    @property
    def _hull_circumcone_angles(self) -> NDArray:
        return self.__hull_circumcone[1]

    @cached_property
    def __hull_circumcircle(self) -> Tuple[NDArray,NDArray]:
        return self._get_circumcircle_center_and_radii_of_simplices(self._hull_vertices[...,1:])

    @property
    def _hull_circumcircle_centers(self) -> NDArray:
        return self.__hull_circumcircle[0]

    @property
    def _hull_circumcircle_radii(self) -> NDArray:
        return self.__hull_circumcircle[1]

    def __call__(self, *args) -> Union[float, NDArray]:
        xi = interpolate._interpolate._ndim_coords_from_arrays(args, ndim=self.linear_interpolator.points.shape[1])
        if self._spherical:  # if spherical, transform xi coordinates to [radius, lon, lat]
            xi = self._convert_cartesian_points_to_spherical(xi)
        # first run linear interpolator
        t = self.linear_interpolator(xi)
        if self._extrapolator:
            # assess if any value is nan and requires extrapolation (queries with non-finite coordinates are left as nan)
            t_is_nan = np.isnan(t) & np.all(np.isfinite(xi), axis=-1)
            if t_is_nan.any():
                # convert args to xi
                xi_where_nan_t = xi[t_is_nan].T
                # determine corresponding unitary LOS vectors, starting from the center (r=0 at same lon/lat if spherical)
                u_xi_where_nan_t = (xi_where_nan_t / np.linalg.norm(xi_where_nan_t, axis=0)
                                    if not self._spherical else
                                    np.array(xi_where_nan_t.shape[1]*[[1,0,0]]).T)
                shift = (np.zeros_like(u_xi_where_nan_t)
                         if not self._spherical else
                         ([0,1,1]*xi_where_nan_t.T).T)
                # find where each LOS exits the hull, and whether it reaches the hull at all
                alphas_on_hull, los_reaches_hull = self._clip_lines_of_sight_by_groups(
                    xi_where_nan_t.T, shift.T if self._spherical else None, u_xi_where_nan_t.T)
                los_misses_hull = ~los_reaches_hull
                alphas_on_hull[los_misses_hull] = 0.  # placeholder, misses are given miss_value below
                intersection = (alphas_on_hull*u_xi_where_nan_t+shift).T
                # run linear interpolator on the points where LOS exit the hull
                extrap_t = self.linear_interpolator(intersection)
                extrap_t[los_misses_hull] = self._miss_value
                # some exit points fall just outside the hull due to machine precision: step those back along
                # their LOS to the first representable point where the linear interpolator returns a value
                exit_is_nan = np.isnan(extrap_t) & los_reaches_hull
                if exit_is_nan.any():
                    alphas_on_hull[exit_is_nan], extrap_t[exit_is_nan] = self._step_back_inside_hull(
                        alphas_on_hull[exit_is_nan], u_xi_where_nan_t.T[exit_is_nan], shift.T[exit_is_nan])
                # fill the nan that required extrapolation
                t[t_is_nan] = extrap_t
        return t
    
    def _clip_lines_of_sight_by_groups(self, queries: NDArray, origins: Optional[NDArray], directions: NDArray) -> Tuple[NDArray, NDArray]:
        """
        Clips the lines of sight of the given queries against the convex hull, grouping them by cells of
        longitude and latitude so that the prefilter retains only the few hull faces each group of
        neighboring lines of sight is likely to cross, and processing each group in chunks that bound
        the size of the intermediate arrays.

        Args:
            queries (np.ndarray): Query points, shape (N, 3).
            origins (np.ndarray or None): Starting points of their lines of sight, shape (N, 3), or None if all
                                          start at the origin of coordinates.
            directions (np.ndarray): Directions of their lines of sight, shape (N, 3).

        Returns:
            np.ndarray: Alpha at which each line of sight exits the hull, shape (N,).
            np.ndarray: Whether each line of sight reaches the hull at all, shape (N,).
        """
        # longitudes and latitudes of the lines of sight, in degrees
        lonlat = (queries[:,1:]
                  if self._spherical else
                  np.degrees(np.c_[np.arctan2(directions[:,1], directions[:,0]), np.arcsin(np.clip(directions[:,2], -1, 1))]))
        # sort lines of sight by cell, and split them in groups of identical cells
        cells = np.floor((lonlat + [180., 90.]) / self._LOS_GROUPING_CELL_SIZE).astype(np.int64)
        cell_keys = cells[:,0] * (int(180. / self._LOS_GROUPING_CELL_SIZE) + 1) + cells[:,1]
        order = np.argsort(cell_keys, kind='stable')
        groups = np.split(order, np.flatnonzero(np.diff(cell_keys[order])) + 1)
        alpha_exit = np.empty(queries.shape[0])
        reaches_hull = np.empty(queries.shape[0], dtype=bool)
        for group in groups:
            # candidate hull faces: those touching the center, which bound any LOS starting there, and
            # among the others, those likely to be crossed by the LOS of the group (in first approximation)
            candidate_faces = ~self._mask_hull_faces
            candidate_faces[self._mask_hull_faces] = self._mask_hull_faces_likely_to_interest(queries[group])
            chunk_size = max(1, self._LOS_CHUNK_MAX_ELEMENTS // max(1, np.count_nonzero(candidate_faces)))
            for chunk in np.split(group, np.arange(chunk_size, group.size, chunk_size)):
                alpha_exit[chunk], reaches_hull[chunk] = self._clip_lines_of_sight_to_hull(
                    None if origins is None else origins[chunk], directions[chunk], candidate_faces)
        return alpha_exit, reaches_hull

    def _clip_lines_of_sight_to_hull(self, origins: Optional[NDArray], directions: NDArray, faces: NDArray) -> Tuple[NDArray, NDArray]:
        """
        Clips lines of sight origins + alpha*directions (alpha >= 0) against the convex hull,
        following the Cyrus-Beck algorithm: the hull is the intersection of the half-spaces
        n.x + d <= 0 of its faces, so each face either bounds alpha from above (if n.directions > 0,
        the line of sight exits through its plane) or from below (if n.directions < 0, it enters).
        Only a subset of faces may be used, as long as it includes the faces through which lines of
        sight enter and exit the hull, as well as those touching their origins.

        Args:
            origins (np.ndarray or None): Starting points of the lines of sight, shape (N, 3), or None if all start
                                          at the origin of coordinates.
            directions (np.ndarray): Directions of the lines of sight, shape (N, 3).
            faces (np.ndarray): Boolean mask of the hull faces to use, shape (F,).

        Returns:
            np.ndarray: Alpha at which each line of sight exits the hull, shape (N,).
            np.ndarray: Whether each line of sight reaches the hull at all, shape (N,).
        """
        equations = self._convex_hull.equations[faces]
        normals, offsets = equations[:,:-1], equations[:,-1]
        # positive if origin is inside the face half-space (a single row shared by all if they start at the origin)
        numerators = -offsets[np.newaxis] if origins is None else -(origins @ normals.T + offsets)
        denominators = directions @ normals.T
        with np.errstate(divide='ignore', invalid='ignore'):
            alphas = numerators / denominators
        # (initial values make an empty set of faces yield no exit, hence a miss, instead of an error)
        alpha_exit = np.min(np.where(denominators > 0, alphas, np.inf), axis=1, initial=np.inf)
        # faces whose half-space strictly contains the origin of a line of sight bound its alpha from below by a
        # negative value at most, which can never prevent a hit: only the other faces need to be considered
        faces_not_containing = np.any(numerators <= 0, axis=0)
        bounds_below = (denominators[:,faces_not_containing] < 0) & (numerators[:,faces_not_containing] <= 0)
        alpha_enter = np.max(np.where(bounds_below, alphas[:,faces_not_containing], -np.inf), axis=1, initial=-np.inf)
        # lines of sight parallel to a face plane, while on its outer side, never enter the hull
        faces_outside = np.any(numerators < 0, axis=0)
        parallel_outside = np.any((denominators[:,faces_outside] == 0) & (numerators[:,faces_outside] < 0), axis=1)
        reaches_hull = (alpha_enter <= alpha_exit) & (alpha_exit > 0) & np.isfinite(alpha_exit) & ~parallel_outside
        return alpha_exit, reaches_hull

    def _step_back_inside_hull(self, alphas: NDArray, directions: NDArray, origins: NDArray) -> Tuple[NDArray, NDArray]:
        """
        Steps exit points origins + alphas*directions, found just outside the hull due to machine
        precision, back along their lines of sight to the largest representable alphas for which the
        linear interpolator returns a value. As consecutive positive floats have consecutive integer
        representations, this searches the number of steps (ulps) to move back: exponentially to
        bracket it, then by bisection, which only takes a few interpolator calls.

        Args:
            alphas (np.ndarray): Positive alphas of the exit points, shape (N,).
            directions (np.ndarray): Directions of the lines of sight, shape (N, 3).
            origins (np.ndarray): Starting points of the lines of sight, shape (N, 3).

        Returns:
            np.ndarray: Stepped back alphas, shape (N,).
            np.ndarray: Linear interpolator values at the corresponding points, shape (N,).
        """
        alphas_as_int = np.ascontiguousarray(alphas, dtype=np.float64).view(np.int64)
        def interpolate_stepped_back(ulps: NDArray, mask: NDArray) -> NDArray:
            stepped_alphas = np.maximum(alphas_as_int[mask] - ulps, 0).view(np.float64)
            return self.linear_interpolator(stepped_alphas[:,np.newaxis]*directions[mask] + origins[mask])
        # bracket the number of ulps between one still outside (lower) and one inside (upper) the hull,
        # doubling the upper one until inside, or until alpha reaches 0 (upper == alphas_as_int)
        lower = np.zeros_like(alphas_as_int)
        upper = np.ones_like(alphas_as_int)
        values = interpolate_stepped_back(upper, np.ones(alphas.shape, dtype=bool))
        while (doubling := np.isnan(values) & (upper < alphas_as_int)).any():  # at most 63 iterations
            lower[doubling] = upper[doubling]
            upper[doubling] += np.minimum(upper[doubling], alphas_as_int[doubling] - upper[doubling])
            values[doubling] = interpolate_stepped_back(upper[doubling], doubling)
        # narrow the bracket down to consecutive floats by bisection
        while (bisecting := ~np.isnan(values) & (upper - lower > 1)).any():  # at most 63 iterations
            middle = (lower[bisecting] + upper[bisecting]) // 2
            middle_values = interpolate_stepped_back(middle, bisecting)
            middle_is_inside = ~np.isnan(middle_values)
            indices = np.flatnonzero(bisecting)
            upper[indices[middle_is_inside]] = middle[middle_is_inside]
            values[indices[middle_is_inside]] = middle_values[middle_is_inside]
            lower[indices[~middle_is_inside]] = middle[~middle_is_inside]
        return np.maximum(alphas_as_int - upper, 0).view(np.float64), values

    def _mask_hull_faces_likely_to_interest(self, data_vectors: NDArray) -> NDArray:
        if not self._spherical:
            data_cone_axis, data_cone_angle = self._determine_cone_containing_points(data_vectors)
            return clipped_arccos(np.dot(self._hull_circumcone_axes, data_cone_axis)) < self._hull_circumcone_angles + data_cone_angle + self._PREFILTER_MARGIN
        else:
            data_circle_center, data_circle_radius = self._determine_smallest_circle_enclosing_points(data_vectors[:,1:])
            return np.linalg.norm(self._hull_circumcircle_centers - data_circle_center, axis=1) < self._hull_circumcircle_radii + data_circle_radius + self._PREFILTER_MARGIN

    @classmethod
    def _complete_points_values_with_center(cls, points: NDArray, values: NDArray,
                                                 value_at_center: float,
                                                 spherical: bool) -> Tuple[NDArray,NDArray]:
        if not spherical:
            # add the center (origin), unless the data already has it, in which case its value supersedes value_at_center
            if not np.any(np.all(points == 0, axis=1)):
                points = np.vstack([np.zeros(points.shape[1]), points])
                values = np.hstack([value_at_center, values])
        else:
            # if spherical, transform points coordinates to [radius, lon, lat]
            points = cls._convert_cartesian_points_to_spherical(points)
            convex_hull = spatial.ConvexHull(points)
            # find hull faces that are almost parallel & nearest r=0 plane
            nearzero_faces = (np.abs(convex_hull.equations.T[0]) > np.linalg.norm(convex_hull.equations.T[[1,2]],axis=0)) & (convex_hull.equations.T[0] < 0)
            # find corresponding faces centroids
            nearzero_centroids = np.average(convex_hull.points[convex_hull.simplices[nearzero_faces]],axis=1)
            nearzero_centroids = nearzero_centroids[nearzero_centroids[:,0]!=0]
            # project them on r=0 plane
            nearzero_centroids[:,0] = 0.
            zero_convex_hull = spatial.ConvexHull(nearzero_centroids[:,1:])
            # mask border edges that are near parallel to actual -+180,-+90 box
            left_edges = (np.abs(zero_convex_hull.equations.T[0]) > np.abs(zero_convex_hull.equations.T[1])) & (zero_convex_hull.equations.T[0] < 0)
            right_edges = (np.abs(zero_convex_hull.equations.T[0]) > np.abs(zero_convex_hull.equations.T[1])) & (zero_convex_hull.equations.T[0] > 0)
            bottom_edges = (np.abs(zero_convex_hull.equations.T[0]) < np.abs(zero_convex_hull.equations.T[1])) & (zero_convex_hull.equations.T[1] < 0)
            top_edges = (np.abs(zero_convex_hull.equations.T[0]) < np.abs(zero_convex_hull.equations.T[1])) & (zero_convex_hull.equations.T[1] > 0)
            # find corresponding edge centroids
            left_edge_centroids = np.average(zero_convex_hull.points[zero_convex_hull.simplices[left_edges]],axis=1)
            right_edge_centroids = np.average(zero_convex_hull.points[zero_convex_hull.simplices[right_edges]],axis=1)
            bottom_edge_centroids = np.average(zero_convex_hull.points[zero_convex_hull.simplices[bottom_edges]],axis=1)
            top_edge_centroids = np.average(zero_convex_hull.points[zero_convex_hull.simplices[top_edges]],axis=1)
            # define ideal box (not necessarily -+180,-+90)
            box_limits = np.percentile(points[:,1:], [0,100], axis=0)
            # cut centroids already on box
            left_edge_centroids = left_edge_centroids[left_edge_centroids[:,0]!=box_limits[0,0]]
            right_edge_centroids = right_edge_centroids[right_edge_centroids[:,0]!=box_limits[1,0]]
            bottom_edge_centroids = bottom_edge_centroids[bottom_edge_centroids[:,1]!=box_limits[0,1]]
            top_edge_centroids = top_edge_centroids[top_edge_centroids[:,1]!=box_limits[1,1]]
            # project them onto corresponding box edge
            left_edge_centroids[:,0] = box_limits[0,0]
            right_edge_centroids[:,0] = box_limits[1,0]
            bottom_edge_centroids[:,1] = box_limits[0,1]
            top_edge_centroids[:,1] = box_limits[1,1]
            # make sure no latitude is duplicated on -+180 longitude edge
            if (box_limits[0,0] == -180)&(box_limits[1,0] == 180):
                left_edge_centroids = left_edge_centroids[~np.isin(left_edge_centroids[:,1], right_edge_centroids[:,1])]
                right_edge_centroids = right_edge_centroids[~np.isin(right_edge_centroids[:,1], left_edge_centroids[:,1])]
            # establish new corresponding border points
            border_centroids = np.vstack([left_edge_centroids, bottom_edge_centroids, top_edge_centroids, right_edge_centroids])
            border_centroids = np.hstack([np.zeros(border_centroids.shape[0])[:,np.newaxis], border_centroids])
            # establish complete set of points on r=0 plane, and append points and values accordingly
            zeros_centroids = np.vstack([nearzero_centroids, border_centroids])
            points = np.vstack([zeros_centroids, points])
            values = np.hstack([value_at_center*np.ones(zeros_centroids.shape[0]), values])
            # # extend & duplicate points beyond -+180 towards -+360 in longitude
            # points_left_mask = points[:,1] <= 0
            # points_right_mask = points[:,1] >= 0
            # points = np.vstack([points[points_right_mask]-[0,360,0], points, points[points_left_mask]+[0,360,0]])
            # values = np.hstack([values[points_right_mask], values, values[points_left_mask]])
            # add corner points if those are missing
            temp = points.tolist()
            corners = np.array([foo for l in box_limits[:,0] for b in box_limits[:,1] if not (foo:=[0.,l,b]) in temp]).reshape(-1, 3)  # keeps 2D shape when no corner is missing
            points = np.vstack([corners, points])
            values = np.hstack([value_at_center*np.ones(corners.shape[0]), values])
        return points, values

    @staticmethod
    def _convert_cartesian_points_to_spherical(points: NDArray) -> NDArray:
        r,lat,lon = coordinates.cartesian_to_spherical(*tuple(points.T))
        return np.array([
            r,
            (lon.to(units.deg)+180*units.deg)%(360*units.deg)-180*units.deg,
            lat.to(units.deg)
            ]).T
    
    @staticmethod
    def _get_circumcone_axes_and_angles_of_simplices(simplices: NDArray) -> Tuple[NDArray,NDArray]:
        # convert simplices vectors to unit vectors (uvec1, uvec2, uvec3)
        unit_temp = simplices / np.linalg.norm(simplices, axis=2)[..., np.newaxis]
        # determine potential cone axis as cross product of uvec2-uvec1 and uvec3-uvec2
        cone_axes = np.cross(*tuple(np.diff(unit_temp, axis=1).swapaxes(0,1)))
        # normalize and orient cone axes towards the hull faces
        cone_axes *= np.sign(cone_axes[:,np.newaxis] @ simplices[:,0][...,np.newaxis])[..., 0] / np.linalg.norm(cone_axes, axis=1)[..., np.newaxis]
        # find cone angle as the largest possible angle among all 3 angles between uveci and cone axes (should all be equal anyway)
        cone_angles = clipped_arccos(np.min((cone_axes[:,np.newaxis,np.newaxis] @ unit_temp[...,np.newaxis])[...,0,0], axis=1))
        return cone_axes, cone_angles

    @staticmethod    
    def _determine_cone_containing_points(points: NDArray) -> Tuple[NDArray,float]:
        """
        Determines a cone (axis and half-angle) containing the directions of the given points, using
        their mean direction as axis. For grouped directions, this is close to the smallest such cone,
        at a fraction of the cost of optimizing the axis. Falls back to the whole sky (half-angle pi)
        when the directions average out to no particular one.

        Args:
            points (np.ndarray): Points whose directions from the origin the cone must contain, shape (N, 3).

        Returns:
            np.ndarray: Unit vector of the cone axis, shape (3,).
            float: Half-angle of the cone in radians.
        """
        unit_vectors = points / np.linalg.norm(points, axis=1)[:, np.newaxis]
        cone_axis = np.mean(unit_vectors, axis=0)
        norm = np.linalg.norm(cone_axis)
        if norm < 1e-12:
            return np.array([1., 0., 0.]), np.pi
        cone_axis /= norm
        return cone_axis, np.max(clipped_arccos(unit_vectors @ cone_axis))

    @staticmethod
    def _get_circumcircle_center_and_radii_of_simplices(triangles: NDArray) -> Tuple[NDArray,NDArray]:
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
        center, radius = cv2.minEnclosingCircle(points.astype('float32'))
        return np.array(center), radius


if __name__ == '__main__':
    raise NotImplementedError()
