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
Contains the age windows of the kernels: the bins in which the ages of the particles of a structure, or of the field, are
split, and the weight that a particle has in the window of each of them.

Please note that this module is private.
"""
from dataclasses import dataclass
from typing import Callable, Tuple, Union

import numpy as np
from numpy.typing import ArrayLike, NDArray


__all__ = ['AgeBins', 'window_profile']


def window_profile(kind: Union[str, Callable], width: float) -> Tuple[float, Callable]:
    """
    Return ``(scale_multiplier, profile)`` for the requested kind of window.

    ``profile(t)`` maps a dimensionless coordinate t to a weight, elementwise. The coordinate is 0 at the node of a window
    (and all along its plateau, when a ``reach`` below 1 or a narrower neighbor makes one, see ``AgeBins.profiles``) and ±0.5
    at the edges of its bin under ``width=1``, where every named kind is 1/2 (a piecewise constant window is 1 inside
    ``-0.5 <= t < 0.5``, which is its bin up to its upper edge, and 0 outside). ``scale_multiplier`` rescales the window about
    its node before ``t`` is formed, so that a single profile can be used at different widths.

    ``kind`` may be one of the named profiles below, or a user-supplied callable ``profile(t)`` taking the same dimensionless
    argument. To add a new named kind, add an entry here: nothing else has to change.

    Parameters
    ----------
    kind : str or callable
        Kind of window: 'piecewise_constant', 'hat' or 'gaussian', or a callable ``profile(t)`` that maps the dimensionless
        coordinate to the weight, elementwise.
    width : float
        Width of the window, as a multiplier of its scale: 1 gives the window that is 1/2 at the edges of its bin, and a
        value that is smaller or larger makes it narrower or wider about its node.

    Returns
    -------
    scale_multiplier : float
        Multiplier of the scale of the window about its node, applied before the dimensionless coordinate is formed.
    profile : callable
        Function that maps the dimensionless coordinate, elementwise, to a weight.

    Raises
    ------
    ValueError
        If ``kind`` is a string that is not the name of a kind of window.
    """
    if callable(kind):
        return width, kind
    if kind == "piecewise_constant":
        return width, lambda t: ((t >= -0.5) & (t < 0.5)).astype(float)
    if kind == "hat":
        return width, lambda t: np.maximum(0.0, 1.0 - np.abs(t))
    if kind == "gaussian":
        return width, lambda t: 2**(-4 * t * t)  # = np.exp(-4*np.ln(2) * t * t)
    raise ValueError(
        f"Unknown age_window['kind'] = {kind!r}; expected one of "
        f"'piecewise_constant', 'hat', 'gaussian', or a callable."
    )


@dataclass(frozen=True, eq=False)
class AgeBins:
    """
    K bins of age, and the K windows that give each age a weight for each of them.

    The bins are what is given: ``edges`` are the K-1 edges between them, strictly increasing, and the first and the last bin
    are open (they go to minus and to plus infinity). ``nodes`` are the K positions where the windows peak, one strictly inside
    each bin. A window is the profile of a kind of window (see ``window_profile``) placed on its node and scaled on each side
    so that the profile is 1/2 at the edge of the bin on that side: the edges are the half-maximum points of the windows, which
    for a piecewise constant window means that it is 1 on the whole of its bin, and 0 outside. A bin that is open has no edge
    on its open side: its window is symmetric, with on that side the scale that it has on the other.

    The reach of the windows across an edge is the same for the two that meet there, and at most that of the narrower of the
    two: at an edge, the profiles of the two windows fall from 1 to 0 (or rise from 0 to 1) over a stretch of ages that is
    centered on the edge, and that is ``reach`` times the smaller of the scales of the two windows on that side (the scale of
    a window on a side is twice the distance from its node to the edge: the width of its bin when the node is at the middle
    of it). A window is then flat, at 1, between the stretches of its two edges: it has a plateau where it would have had a
    peak, when its bin is wider than its neighbor. Without it a wide bin would reach far into its narrow neighbors, whose
    weights would be small even at their nodes. With a ``reach`` of 1 the bins of equal widths have the windows that they
    would have with no such rule, and the profiles of a hat sum to 1 at every age.

    The weights of an age are the profiles of all the windows at that age, divided by their sum so that they sum to 1. Where
    the window of no other bin reaches an edge the two windows that meet there are 1/2 each; where one does (a gaussian does a
    little, as its tails are never 0) they are still equal to each other, and each is 1/2 of what is left.

    Bins are made from the edges (``from_edges``: the node of a bin is the middle of its two edges) or from the nodes
    (``from_nodes``: an edge is the middle of two consecutive nodes, which is what the windows of nodes always were).

    Attributes
    ----------
    edges : ndarray, shape (K-1,)
        Edges between the bins, strictly increasing (read-only copy of the array given).
    nodes : ndarray, shape (K,)
        Position of the node of each bin, strictly inside its bin (read-only copy of the array given).
    """
    edges: NDArray
    nodes: NDArray

    def __post_init__(self) -> None:
        """
        Check the edges and the nodes, and keep them as read-only arrays of floats.

        Raises
        ------
        ValueError
            If the edges or the nodes are not 1-D, if there are not exactly one more node than edges (and at least one node),
            if any is not finite, or if a node is not strictly inside its bin.
        """
        edges, nodes = np.array(self.edges, dtype=float), np.array(self.nodes, dtype=float)
        if edges.ndim != 1 or nodes.ndim != 1:
            raise ValueError(f"the edges and the nodes of the bins must be 1-D, got shapes {edges.shape} and {nodes.shape}")
        if nodes.size < 1 or nodes.size != edges.size + 1:
            raise ValueError(f"{nodes.size} nodes are the nodes of {nodes.size - 1} edges, not of {edges.size}")
        if not (np.all(np.isfinite(edges)) and np.all(np.isfinite(nodes))):
            raise ValueError("the edges and the nodes of the bins must be finite")
        bounds = np.concatenate(([-np.inf], edges, [np.inf]))
        if not np.all((bounds[:-1] < nodes) & (nodes < bounds[1:])):
            raise ValueError("the edges must increase and each node must be strictly inside its bin, between the edges "
                             "around it (nodes that are too close, to the precision of the numbers, cannot be told apart)")
        edges.flags.writeable = nodes.flags.writeable = False
        object.__setattr__(self, 'edges', edges)
        object.__setattr__(self, 'nodes', nodes)

    @classmethod
    def from_edges(cls, edges: ArrayLike) -> 'AgeBins':
        """
        The bins between consecutive ``edges`` (at least 2, strictly increasing), with the node of each bin at its middle. The
        two bins that are open take the width of the bin next to them, to have a node: this is why one edge is not enough.

        Parameters
        ----------
        edges : array_like, shape (K-1,)
            Edges between the bins, strictly increasing, with at least 2 of them.

        Returns
        -------
        bins : AgeBins
            The K bins, with a node at the middle of each.

        Raises
        ------
        ValueError
            If the edges are not 1-D, if there are fewer than 2, or if they are not finite and strictly increasing.
        """
        edges = np.asarray(edges, dtype=float)
        if edges.ndim != 1 or edges.size < 2:
            raise ValueError("at least 2 edges are needed to give the nodes of the bins: the two that are open have no width "
                             "of their own")
        nodes = np.concatenate(([edges[0] - 0.5 * (edges[1] - edges[0])],
                                0.5 * (edges[:-1] + edges[1:]),
                                [edges[-1] + 0.5 * (edges[-1] - edges[-2])]))
        return cls(edges, nodes)

    @classmethod
    def from_nodes(cls, nodes: ArrayLike) -> 'AgeBins':
        """
        The bins of the ``nodes`` (at least 1, strictly increasing), with the edge between two bins at the middle of their
        nodes.

        Parameters
        ----------
        nodes : array_like, shape (K,)
            Positions of the nodes of the bins, strictly increasing, with at least 1 of them.

        Returns
        -------
        bins : AgeBins
            The K bins, with an edge at the middle of each two consecutive nodes.

        Raises
        ------
        ValueError
            If the nodes are not 1-D, if there are none, or if they are not finite and strictly increasing.
        """
        nodes = np.asarray(nodes, dtype=float)
        if nodes.ndim != 1 or nodes.size < 1:
            raise ValueError("at least 1 node is needed to give the bins")
        return cls(0.5 * (nodes[:-1] + nodes[1:]), nodes)

    @property
    def size(self) -> int:
        """The number of bins, and of windows."""
        return self.nodes.size

    def profiles(self, ages: ArrayLike, kind: Union[str, Callable] = "piecewise_constant", width: float = 1.0,
                 reach: float = 1.0) -> NDArray:
        """
        The profile of the window of each bin at each age, before the profiles of an age are made to sum to 1: a
        ``(len(ages), size)`` array. ``kind`` and ``width`` are those of ``window_profile``. With a ``width`` of 1 the profile
        of a window is 1/2 at the two edges of its bin, whatever the kind (but the piecewise constant one, that is 1 on its
        bin and 0 outside), and a width that is smaller or larger makes the windows narrower or wider about their nodes. The
        window of an open bin only reaches as far as its scale on its open side, which is what ``weights`` completes: the
        ages that no profile reaches are given to the window of the nearest node.

        ``reach`` (above 0 and at most 1) is the fraction of the smaller of the two scales at an edge, over which the two
        windows that meet there hand over to each other (see the class): at 1 it is that scale itself, so that a window never
        reaches further across an edge than the narrower of the bins that the edge is between, and below 1 the windows are
        flatter and the handing over quicker. A window is 1 on its plateau, which is between the stretches of its two edges,
        and its profile is placed on the end of the plateau: the coordinate of the profile is 0 all along the plateau, and
        ±0.5 at the edges. A piecewise constant window is its bin whatever the reach.

        Parameters
        ----------
        ages : array_like, shape (N,)
            Ages at which to evaluate the profiles.
        kind : str or callable
            Default to 'piecewise_constant'. Kind of window, as in ``window_profile``.
        width : float
            Default to 1.0. Width of the windows, as in ``window_profile``.
        reach : float
            Default to 1.0. Fraction of the smaller of the two scales at an edge over which the two windows that meet there
            hand over to each other, above 0 and at most 1.

        Returns
        -------
        profiles : ndarray, shape (N, K)
            Profile of the window of each bin (second axis) at each age (first axis).
        """
        ages = np.asarray(ages, dtype=float)
        if self.size == 1:
            return np.ones((ages.size, 1), dtype=float)

        scale_multiplier, profile = window_profile(kind, width)

        # the distance from each node to the edge of its bin on its right and on its left, that the open bins have of their
        # only side on both
        to_right = np.append(self.edges - self.nodes[:-1], self.nodes[-1] - self.edges[-1])
        to_left = np.insert(self.nodes[1:] - self.edges, 0, self.edges[0] - self.nodes[0])

        # the profile is at 1/2 at half of the scale: the scale of a side is twice the distance to its edge
        up, down = 2.0 * to_right, 2.0 * to_left
        if kind != "piecewise_constant":
            # the two windows that meet at an edge have the same scale there, that of the narrower, times the reach; an open
            # bin takes on its open side the scale that it has on the other
            shared = reach * np.minimum(up[:-1], down[1:])
            up, down = np.append(shared, shared[-1]), np.insert(shared, 0, shared[0])
        # the plateau of a side is what is left of the distance to its edge when half of the scale is at its edge
        plateau_up, plateau_down = to_right - 0.5 * up, to_left - 0.5 * down

        diff = ages[:, None] - self.nodes[None, :]
        below = diff < 0.0
        scale = np.where(below, down[None, :], up[None, :])
        plateau = np.where(below, plateau_down[None, :], plateau_up[None, :])
        t = np.sign(diff) * np.maximum(np.abs(diff) - plateau, 0.0) / (scale_multiplier * scale)
        return np.array(profile(t), dtype=float)

    def weights(self, ages: ArrayLike, kind: Union[str, Callable] = "piecewise_constant", width: float = 1.0,
                reach: float = 1.0) -> NDArray:
        """
        The weight of each age for the window of each bin, a ``(len(ages), size)`` array of weights that are not negative and
        sum to 1 for an age: the profiles of ``profiles`` (``reach`` is theirs), divided by their sum for the age. The ages
        need not be sorted. An age that no window reaches (the windows that are not wide enough, or whose profile has a
        compact support, may leave some) has all its weight in the window of the nearest node.

        Parameters
        ----------
        ages : array_like, shape (N,)
            Ages to weigh.
        kind : str or callable
            Default to 'piecewise_constant'. Kind of window, as in ``window_profile``.
        width : float
            Default to 1.0. Width of the windows, as in ``window_profile``.
        reach : float
            Default to 1.0. Reach of the windows, as in ``profiles``.

        Returns
        -------
        weights : ndarray, shape (N, K)
            Weight of each age (first axis) for the window of each bin (second axis); each row sums to 1.
        """
        ages = np.asarray(ages, dtype=float)
        W = self.profiles(ages, kind, width, reach)
        if self.size == 1:
            return W

        row_sum = W.sum(axis=1, keepdims=True)
        nonzero = row_sum[:, 0] > 0.0
        W[nonzero] /= row_sum[nonzero]

        empty = ~nonzero
        if empty.any():
            idx = np.flatnonzero(empty)
            nearest = np.argmin(np.abs(ages[idx, None] - self.nodes[None, :]), axis=1)
            W[idx] = 0.0
            W[idx, nearest] = 1.0

        return W


if __name__ == '__main__':
    raise NotImplementedError()
