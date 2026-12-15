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
Contains the KernelsDriver class definition

Please note that this module is private. The KernelsDriver class is
available in the main ``ananke`` namespace - use that instead.
"""
from __future__ import annotations
from typing import TYPE_CHECKING, Any, Optional, Sequence, Dict, Callable
from numpy.typing import ArrayLike, NDArray
from warnings import warn
import pathlib
import numpy as np
import enbid_ananke as EnBiD

from . import utils
from ._age_windows import AgeBins
from ._constants import *

if TYPE_CHECKING:
    from .Ananke import Ananke

__all__ = ['KernelsDriver']


class KernelsDriver:
    """
        Store the particle kernel characteristics and compute them if necessary.
    """
    _age_window_nodes_tag   = "nodes"
    _age_window_edges_tag   = "edges"
    _age_window_kind_tag    = "kind"
    _age_window_epsilon_tag = "epsilon"
    _age_window_width_tag   = "width"
    _age_window_reach_tag   = "reach"
    _age_window_scale_tag   = "scale"
    _default_age_window = {
        _age_window_nodes_tag:   1,
        _age_window_kind_tag:    "piecewise_constant",
        _age_window_epsilon_tag: 0.0,
        _age_window_width_tag:   1.0,
        _age_window_reach_tag:   1.0,
        _age_window_scale_tag:   "log",
    }
    # `edges` has no default: it is mutually exclusive with `nodes` and
    # only participates when explicitly given by the user.
    _valid_age_window_keys = set(_default_age_window) | {_age_window_edges_tag}
    _valid_age_window_kinds = ("hat", "gaussian", "piecewise_constant")
    _valid_age_window_scales = ("log", "linear")
    _kernels = 'kernels'
    def __init__(self, ananke: Ananke, kernels_estimator: Optional[Callable] = None,
                 structures: Optional[Dict[str, Dict[str, Any]]] = None, field: Optional[Dict[str, Any]] = None,
                 **kwargs: Any,
    ) -> None:
        """
            Parameters
            ----------
            ananke : Ananke object
                The Ananke object that utilizes this KernelsDriver object.

            kernels_estimator : callable or None, optional
                Function that estimates the kernel sizes of a set of particles, called as
                ``kernels_estimator(positions, velocities, masses, ngb=ngb, **kwargs)`` with the positions (shape (M, 3)),
                the velocities (shape (M, 3)) and the masses (shape (M,)) of the particles to process, the ``ngb`` of the
                Ananke object, and the keyword arguments that this class is given. It returns the kernel sizes of the
                particles in position and in velocity, as an array of shape (M, 2). It is called once for each structure and
                for the field that have no age window (or whose particles have no ages), and once for each window of the age
                windows, with the masses of the particles multiplied by the weights of the window. Default to None, which
                uses the EnBiD estimator.

            structures : dict or None, optional
                Mapping from a structure name to its configuration. Each value
                is a dict with the following keys:

                'mask' : array_like of bool, shape (N,)
                    Boolean array selecting the particles belonging to this
                    structure. Masks of different structures must be disjoint;
                    an overlap raises a ValueError at kernel-computation time.

                'age_window' : dict or None, optional
                    Age-window configuration applied to this structure's
                    particles. If None, the structure is processed in a
                    single estimator run (no age conditioning). If a
                    dict, the ages of the particles are split in bins, each
                    bin has a window that gives every particle a weight
                    (the weights of a particle sum to 1), and the kernels of
                    the particles are estimated once for each window, from
                    the masses of the particles multiplied by their weights,
                    a particle getting the average of its kernels weighted
                    the same way. The bins are given by their edges or by
                    their nodes, the points where their windows peak. The
                    following keys are recognised; any missing key takes its
                    default:

                    'nodes' : int or 1-D sequence of float, default 1
                        The nodes of the bins: either their number, placed
                        at quantiles of the structure's age distribution
                        from its first to its last age (1 is the median),
                        or an explicit sequence of positions. The edge
                        between two consecutive bins is at the middle of
                        their two nodes. This is a way of its own to give
                        the windows, not the reverse of 'edges': the node
                        that 'edges' gives a bin is at the middle of its
                        two edges, and the middles between those nodes
                        are the edges that were given only when the bins
                        have equal widths. To choose the bins, give
                        'edges'. The number of distinct nodes equals the
                        number of estimator runs on this structure.
                        Mutually exclusive with 'edges'.

                    'edges' : int or 1-D sequence of float, optional
                        The edges between the bins, the most direct way to
                        ask for the bins that are wanted. An int K places K
                        edges at equal-count quantiles, partitioning the
                        population into K+1 bins (quantiles that collide
                        make an edge once). A sequence gives explicit,
                        strictly increasing edge positions; boundary values
                        (0 / +inf in 'linear', -inf / +inf in 'log') are
                        treated as implicit domain boundaries and may be
                        omitted or supplied indifferently, and at least 2
                        edges must remain. With N edges there are N+1 bins:
                        the first is up to the first edge and the last from
                        the last edge, and the node of each bin is the
                        middle of its two edges (the first and the last bin
                        take the width of the bin next to them). Mutually
                        exclusive with 'nodes'.

                    'kind' : str or callable, default 'piecewise_constant'
                        Shape of the windows. The window of a bin is the
                        profile of its kind placed on the node of the bin
                        and scaled so that the profile is 1/2 at the two
                        edges of the bin: the edges are where two windows
                        hand over to each other. One of
                        'piecewise_constant' (hard binning: 1 on the whole
                        bin and 0 outside, each particle in exactly 1
                        window), 'hat' (linear: 1 at the node, 1/2 at the
                        edges, and 0 as far beyond an edge as the narrower
                        of the two bins at that edge is wide, so that, with
                        the default 'width' of 1, each particle is covered
                        by at most 2 windows, see 'reach'), or
                        'gaussian' (normalized Gaussian whose full width at
                        half maximum is the bin, each particle covered by
                        all windows). Alternatively, a callable
                        ``profile(t)`` mapping a dimensionless coordinate t
                        (0 at a node, ±0.5 at the edges of its bin under
                        ``width=1``) to an unnormalized weight, which
                        should be 1/2 at ±0.5 for the edges to be where
                        windows hand over; rows are normalized by the
                        driver. Because the weights of a particle are
                        normalized, the two windows that meet at an edge
                        are equal there, and each is 1/2 where no other
                        window reaches the edge, which is always the case
                        for a hat with the default 'width' of 1, and a
                        little less for a gaussian, whose tails are never 0.

                    'epsilon' : float, default 0.0
                        Weight threshold below which a window is
                        dropped without an estimator call, unless it is
                        the largest of a particle whose windows all weigh
                        less. Ignored by 'piecewise_constant'.

                    'reach' : float, default 1.0
                        How far a window reaches across an edge, as a
                        fraction, above 0 and at most 1, of the width of
                        the narrower of the two bins that meet at that edge
                        (twice the distance from the node to the edge, for
                        a bin whose node is not at its middle). The two
                        windows hand over to each other over that stretch
                        of ages, which is centered on the edge, and a
                        window that is wider than that is flat, at 1, where
                        its profile would have peaked: with 1 a wide bin no
                        longer reaches far into its narrow neighbors and
                        takes their weight, and bins of equal widths have
                        the windows that they would have with no such rule.
                        Below 1 the windows are flatter and the handing
                        over quicker. Ignored by 'piecewise_constant'.

                    'width' : float, default 1.0
                        Width of the windows as a multiple of that of their
                        bins: with 1 the profile is 1/2 at the edges, as
                        described for 'kind'; below 1 the windows are
                        narrower (a particle that no window reaches goes
                        to the window of the nearest node), and above 1
                        they are wider and overlap more.

                    'scale' : {'log', 'linear'}, default 'log'
                        Coordinate system in which 'nodes' / 'edges'
                        are expressed and in which bins and window widths
                        are measured. 'log' uses the particle ages as
                        stored, which are decimal logarithms of the age
                        in years; 'linear' converts them to the age in
                        years, as 10 to their power, before placement and
                        windowing.

                    The Notes show the windows that these keys make.

                If None, no structures are defined and every particle is
                handled by ``field``.

            field : dict or None, optional
                Age-window configuration applied to every particle that no
                structure selects with its mask: the catch-all, whatever
                these particles are. Accepts the same keys as a structure's
                'age_window' entry (see above). If None, the default config
                is used, which is a single estimator run with no age
                conditioning. When ``structures`` is None, no particle is
                selected, so ``KernelsDriver(..., field=<cfg>)`` applies
                ``<cfg>`` to the whole population.

            **kwargs
                Additional parameters to be used by the kernels estimator. In
                the current implementation, these include all the configurable
                parameters of EnBiD accessible through the class method
                display_EnBiD_docs (except `name` and `ngb`).

            Notes
            -----
            The kernel of a particle is made of two sizes, $k_x$ in position and $k_v$ in velocity, in the units of the
            positions and of the velocities of the particles. Where the particles of the Ananke object have a key 'kernels',
            an array of shape (N, 2), those are the kernels and no estimator runs. Otherwise the estimator runs when the
            kernels are first needed, which is when the survey is made, and not when this object is. The default estimator
            runs EnBiD three times, on the positions, on the velocities and on both, with the present-day masses $m$ of the
            particles (not their initial masses). The first two give $r_x$ and $r_v$, the radii of the balls that hold the
            mass $m$ of the particle at the density of its positions and at that of its velocities. The third gives the
            density in phase space $ρ_{xv}$, and the two radii are multiplied by one same factor $f$, so that the volume of
            the kernel, $π^3 k_x^3 k_v^3 / 6$ (that of the ellipsoid with $k_x$ for its three semi-axes of position and $k_v$
            for its three of velocity), holds the mass of the particle at that density: $π^3 k_x^3 k_v^3 / 6 = m / ρ_{xv}$.

            .. figure:: /_static/kernels_estimation.svg
               :alt: How the kernel of a particle is made from three densities, with the numbers of a toy particle
               :target: https://raw.githubusercontent.com/athob/py-ananke/main/docs/source/_static/kernels_estimation.svg
               :width: 100%
               :class: dark-light

               How the kernel of a particle is made, with the numbers of a toy particle: the density of the positions
               gives a ball of radius $r_x$, that of the velocities a ball of radius $r_v$, and the density of both
               scales the two radii by one factor into the sizes $k_x$ and $k_v$ of the kernel.

            The figures below show the windows that an 'age_window' makes from its bins, and what some of its keys do. In
            each, a solid line is the weight of a window, which sums to 1 with the weights of the other windows at every age,
            and a dashed line is its profile before the weights of an age are made to sum to 1.

            With 'edges' the bins lie between consecutive edges, and the node of a bin, where its window peaks, is at its
            middle. 'kind' gives the shape of the windows. Whatever the kind, the edges are where two windows hand over to
            each other: the profile of a window is 1/2 at the two edges of its bin, so that with 'piecewise_constant' a
            window is exactly its bin.

            .. figure:: /_static/age_windows_edges.svg
               :alt: Six bins from five edges, and their piecewise constant, hat and gaussian windows
               :target: https://raw.githubusercontent.com/athob/py-ananke/main/docs/source/_static/age_windows_edges.svg
               :width: 100%
               :class: dark-light

               Five edges make six bins. The piecewise constant windows are the bins.

            Where two bins are of very different widths, 'reach' sets how far a window reaches across an edge, as a fraction
            of the width of the narrower of the two bins that meet there. A bin that is wider than its neighbors then reaches
            no further across its edges than they do, and a hat is flat at 1 where its profile would have peaked. With a
            'reach' below 1 the handing over at each edge is shorter. A gaussian still gives a little weight to all the other
            windows.

            .. figure:: /_static/age_windows_uneven.svg
               :alt: Hat windows with a reach of 1 and 0.5, and gaussian windows, for a bin wider than its neighbors
               :target: https://raw.githubusercontent.com/athob/py-ananke/main/docs/source/_static/age_windows_uneven.svg
               :width: 100%
               :class: dark-light

               A bin three times wider than its neighbors, with hat windows whose 'reach' is 1 and 0.5, and with gaussian
               windows.

            With 'nodes' the windows peak where the nodes are, and the edges are the middles between consecutive nodes. This
            is not the reverse of 'edges': the node that 'edges' gives a bin is at the middle of its two edges, and the
            middles between those nodes are the edges that were given only when the bins have equal widths.

            .. figure:: /_static/age_windows_nodes.svg
               :alt: Four bins from the nodes 0, 1, 3 and 4, and their piecewise constant and hat windows
               :target: https://raw.githubusercontent.com/athob/py-ananke/main/docs/source/_static/age_windows_nodes.svg
               :width: 100%
               :class: dark-light

               Four nodes make four bins: the edges, 0.5, 2 and 3.5, are the middles between the nodes 0, 1, 3 and 4, and
               each window peaks on its node.
        """
        self.__ananke: Ananke = ananke
        self.__kernels_estimator: Optional[Callable] = kernels_estimator
        self.__structures = self._parse_structures(structures)
        self.__field = self._parse_age_window(field)
        self.__parameters: Dict[str, Any] = kwargs
        self.kernels = self.particle_kernels

    @classmethod
    def _parse_structures(cls, structures: Optional[Dict[str, Dict[str, Any]]]) -> Dict[str, Dict[str, Any]]:
        """
        Validate and normalize the ``structures`` dict.

        Each value must be a dict with a required 'mask' (bool array of
        shape (N,), validated on access) and an optional 'age_window'
        (passed to ``_parse_age_window``; None yields the default
        single-run config).

        Parameters
        ----------
        structures : dict or None
            Mapping from a structure name to its configuration, as given to the constructor.

        Returns
        -------
        structures : dict
            Mapping from a structure name to a dict of its 'mask' as an array of bool and its normalized 'age_window'; empty if
            ``structures`` is None.

        Raises
        ------
        TypeError
            If ``structures``, or one of its values, is not a dict, or if the age window of a structure is not a dict or None.
        KeyError
            If a structure has no 'mask', or if its age window has an unknown key.
        ValueError
            If the age window of a structure has an invalid value.
        """
        if structures is None:
            return {}
        if not isinstance(structures, dict):
            raise TypeError(
                f"structures must be a dict or None, got "
                f"{type(structures).__name__}"
            )
        out: Dict[str, Dict[str, Any]] = {}
        for name, spec in structures.items():
            if not isinstance(spec, dict):
                raise TypeError(
                    f"structures[{name!r}] must be a dict, got "
                    f"{type(spec).__name__}"
                )
            if "mask" not in spec:
                raise KeyError(
                    f"structures[{name!r}] is missing required key 'mask'"
                )
            out[name] = {
                "mask":       np.asarray(spec["mask"], dtype=bool),
                "age_window": cls._parse_age_window(spec.get("age_window")),
            }
        return out

    @classmethod
    def _parse_age_window(cls, age_window: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Validate and normalize an ``age_window`` configuration. Missing
        keys take values from ``_default_age_window``; passing None
        yields the default config, which is a single piecewise-constant
        window — i.e. a single estimator run with no age conditioning.

        ``nodes`` and ``edges`` are alternative specifications of the
        same quantity and may not both be given. If ``edges`` is
        provided it is stored as-is and resolved into node positions at
        kernel-computation time, where the ages are available.

        Parameters
        ----------
        age_window : dict or None
            Age-window configuration, with any of the keys 'nodes', 'edges', 'kind', 'epsilon', 'width', 'reach' and 'scale' as
            described for the constructor.

        Returns
        -------
        config : dict
            The configuration with its missing keys set to their default and its numbers converted to float; its 'edges' key,
            if it has one, is kept as it is given.

        Raises
        ------
        TypeError
            If ``age_window`` is not a dict or None.
        KeyError
            If ``age_window`` has a key that is not recognised.
        ValueError
            If ``age_window`` has both 'nodes' and 'edges', or a 'kind' or a 'scale' that is not recognised, or an 'epsilon'
            that is negative, a 'width' that is not above 0, or a 'reach' that is not above 0 and at most 1.
        """
        if age_window is None:
            age_window = {}
        if not isinstance(age_window, dict):
            raise TypeError(
                f"age_window must be a dict or None, got "
                f"{type(age_window).__name__}"
            )
        unknown = set(age_window) - cls._valid_age_window_keys
        if unknown:
            raise KeyError(
                f"age_window has unknown key(s): {sorted(unknown)}; "
                f"valid keys are {sorted(cls._valid_age_window_keys)}"
            )
        has_nodes = cls._age_window_nodes_tag in age_window
        has_edges = cls._age_window_edges_tag in age_window
        if has_nodes and has_edges:
            raise ValueError(
                f"age_window cannot specify both "
                f"'{cls._age_window_nodes_tag}' and "
                f"'{cls._age_window_edges_tag}'."
            )
        cfg = {
            **cls._default_age_window,
            **{k: v for k, v in age_window.items()
               if k in cls._default_age_window},
        }
        if has_edges:
            cfg[cls._age_window_edges_tag] = age_window[cls._age_window_edges_tag]
        kind = cfg[cls._age_window_kind_tag]
        if not callable(kind) and kind not in cls._valid_age_window_kinds:
            raise ValueError(
                f"age_window['{cls._age_window_kind_tag}'] = {kind!r}; expected one of "
                f"{cls._valid_age_window_kinds}, or a callable "
                f"profile(t)."
            )
        scale = cfg[cls._age_window_scale_tag]
        if scale not in cls._valid_age_window_scales:
            raise ValueError(
                f"age_window['{cls._age_window_scale_tag}'] = {scale!r}; expected one of "
                f"{cls._valid_age_window_scales}."
            )
        cfg[cls._age_window_epsilon_tag] = float(cfg[cls._age_window_epsilon_tag])
        if cfg[cls._age_window_epsilon_tag] < 0.0:
            raise ValueError(f"age_window['{cls._age_window_epsilon_tag}'] must be >= 0")
        cfg[cls._age_window_width_tag] = float(cfg[cls._age_window_width_tag])
        if cfg[cls._age_window_width_tag] <= 0.0:
            raise ValueError(f"age_window['{cls._age_window_width_tag}'] must be > 0")
        cfg[cls._age_window_reach_tag] = float(cfg[cls._age_window_reach_tag])
        if not 0.0 < cfg[cls._age_window_reach_tag] <= 1.0:
            raise ValueError(f"age_window['{cls._age_window_reach_tag}'] must be > 0 and <= 1")
        return cfg

    @classmethod
    def _check_kernels_format(self, kernels: Optional[NDArray]) -> None:
        """
        Check the format of kernels that are given. Nothing is checked yet: whatever is given is accepted.

        Parameters
        ----------
        kernels : ndarray or None
            Kernel sizes of the particles, of shape (N, 2).
        """
        if kernels is not None:
            pass  # TODO
            # if isinstance(kernels, NDArray):
            #     utils.compare_given_and_required(kernels.keys(), optional={POS_TAG, VEL_TAG}, error_message="Given kernels dictionary has wrong set of keys")
            #     utils.confirm_equal_length_arrays_in_dict(kernels, error_message_dict_name="kernels")
            # else:
            #     raise ValueError("Kernels should be either None or an array-like")

    def _compute_kernels(self) -> NDArray:
        """
        Generate via the estimator given at class construction the array
        of kernel-size estimates needed to generate the survey.

        Each entry in ``self.structures`` is processed independently with
        its own age-window config. Particles not covered by any structure
        are processed with ``self.field``. Masks must be
        disjoint.

        The kernels that come out are also kept, as the ``kernels`` of this object.

        Returns
        -------
        kernels : ndarray, shape (N, 2)
            Kernel-size estimates in position and in velocity for the pipeline
            particles.

        Raises
        ------
        ValueError
            If the mask of a structure does not have shape (N,), or overlaps the mask of an earlier structure.
        RuntimeError
            If some particles received no estimate.
        """
        N = self.particle_positions.shape[0]
        kernels = np.full((N, 2), np.nan, dtype=float)
        covered = np.zeros(N, dtype=bool)

        for name, struct in self.structures.items():
            mask = struct["mask"]
            if mask.shape != (N,):
                raise ValueError(
                    f"structures[{name!r}]['mask'] has shape {mask.shape}, "
                    f"expected ({N},)"
                )
            if np.any(covered & mask):
                raise ValueError(
                    f"structures[{name!r}]['mask'] overlaps with an "
                    f"earlier structure's mask; masks must be disjoint."
                )
            if mask.any():
                kernels[mask] = self.__compute_group_kernels(
                    mask, struct["age_window"]
                )
            covered |= mask

        remainder = ~covered
        if remainder.any():
            kernels[remainder] = self.__compute_group_kernels(
                remainder, self.field
            )

        if np.isnan(kernels).any():
            raise RuntimeError(
                "Some particles received no kernel estimate; this "
                "indicates a coverage bug."
            )

        self.kernels = kernels
        return self.kernels

    def __compute_group_kernels(self, mask: NDArray, age_window_config: Dict[str, Any]) -> NDArray:
        """
        Compute kernels for the subset selected by ``mask`` using the
        given (already parsed) age-window config. If the config resolves
        to a single window (nodes=1), this reduces to one estimator call.

        Parameters
        ----------
        mask : ndarray of bool, shape (N,)
            Selects the particles of the group.
        age_window_config : dict
            Normalized age-window configuration of the group, as produced by ``_parse_age_window``.

        Returns
        -------
        kernels : ndarray, shape (M, 2)
            Kernel-size estimates for the M particles that ``mask`` selects, in their order: with several windows, the average
            of the estimates of the windows weighted by the weights of the particle.
        """
        ages = self.particle_ages
        if ages is None:
            # No ages available: single estimator run regardless of config.
            return self.__call_kernel_estimator(mask)

        # Resolve the working coordinate system. ``particle_ages`` are
        # decimal logarithms of the age in years, as Galaxia has them;
        # for scale='linear' we map them to the age in years before any
        # spacing or quantile computation. User-provided nodes/edges are
        # interpreted in the same working scale.
        scale = age_window_config[self._age_window_scale_tag]
        ages = np.asarray(ages)
        ages_work = 10.0**ages if scale == "linear" else ages

        idx = np.flatnonzero(mask)
        ages_in = ages_work[idx]

        bins = self.__age_bins(ages_in, age_window_config)
        K = bins.size

        W = bins.weights(ages_in,
                         kind=age_window_config[self._age_window_kind_tag],
                         width=age_window_config[self._age_window_width_tag],
                         reach=age_window_config[self._age_window_reach_tag])

        kernel_acc = np.zeros((idx.size, 2), dtype=float)
        weight_acc = np.zeros(idx.size, dtype=float)

        epsilon = age_window_config[self._age_window_epsilon_tag]

        # the windows that are kept are those that weigh more than epsilon, and the largest of each particle (which is one of
        # those, unless they all weigh epsilon or less), so that no particle is left without a kernel
        kept = W > epsilon
        kept[np.arange(W.shape[0]), np.argmax(W, axis=1)] = True

        for k in range(K):
            w_k = W[:, k]
            active = kept[:, k]
            if not active.any():
                continue

            sub_mask = np.zeros_like(mask)
            sub_mask[idx[active]] = True

            h_k = self.__call_kernel_estimator(
                sub_mask, mass_weights=w_k[active]
            )
            kernel_acc[active] += w_k[active, None] * h_k
            weight_acc[active] += w_k[active]

        weight_acc = np.where(weight_acc > 0.0, weight_acc, 1.0)
        return kernel_acc / weight_acc[:, None]

    def __call_kernel_estimator(self, mask: NDArray, mass_weights: Optional[NDArray] = None) -> NDArray:
        """
        Run the black-box estimator on the subset selected by ``mask``.
        If ``mass_weights`` is given (shape == mask.sum()), the masses
        passed to the estimator are multiplied elementwise — this is
        how the soft-window weighting is injected.

        Parameters
        ----------
        mask : ndarray of bool, shape (N,)
            Selects the particles to give to the estimator.
        mass_weights : ndarray or None, shape (M,)
            Default to None. Weights, for the M particles that ``mask`` selects, that the masses of the particles are
            multiplied by.

        Returns
        -------
        kernels : ndarray, shape (M, 2)
            What the estimator returns for those particles.
        """
        pos = self.particle_positions[mask]
        vel = self.particle_velocities[mask]
        m = self.particle_masses[mask]
        if mass_weights is not None:
            m = m * mass_weights
        return self._kernels_estimator(
            pos, vel, m,
            ngb=self.ngb,
            **self.parameters,
        )

    @classmethod
    def __age_bins(cls, ages_in: NDArray, config: Dict[str, Any]) -> AgeBins:
        """
        Resolve an age-window specification into the bins of age and their windows, which the kernels are computed from.

        The bins are built from the ``edges`` entry of ``config`` if it has one (see ``__age_edges``), and from its ``nodes``
        entry otherwise (see ``__age_nodes``): the bins are what a user means, and the nodes of the windows are derived from
        their edges, or their edges from their nodes.

        Parameters
        ----------
        ages_in : array_like, shape (M,)
            Ages of the particles in the group being processed, in the scale selected by ``config['scale']``.
        config : dict
            A normalized age-window configuration, as produced by ``_parse_age_window``.

        Returns
        -------
        bins : AgeBins
            The edges and the nodes of the bins, in the working scale.
        """
        if cls._age_window_edges_tag in config:
            return AgeBins.from_edges(cls.__age_edges(ages_in, config))
        return AgeBins.from_nodes(cls.__age_nodes(ages_in, config))

    @classmethod
    def __age_nodes(cls, ages_in: NDArray, config: Dict[str, Any]) -> NDArray:
        """
        Resolve the ``nodes`` entry of an age-window configuration into a sorted, duplicate-free array of node locations.

        Parameters
        ----------
        ages_in : array_like, shape (M,)
            Ages of the particles in the group being processed, in the scale selected by ``config['scale']``.
        config : dict
            A normalized age-window configuration, as produced by ``_parse_age_window``, whose 'nodes' entry is either an int
            or an array_like of float. An int is the number of nodes K, placed at quantiles of ``ages_in`` (K=1 is the median).
            An array_like gives the explicit node locations, used as they are after sorting and removing duplicates.

        Returns
        -------
        nodes : ndarray, shape (K',)
            Strictly increasing node locations; K' is lower than K or than the length of the array when some collide.

        Raises
        ------
        TypeError
            If the 'nodes' entry is a float.
        ValueError
            If it is an int below 1, or an array that is empty, that is not 1-D, or that has values that are not finite.
        """
        spec = config[cls._age_window_nodes_tag]
        if isinstance(spec, (int, np.integer)):
            K = int(spec)
            if K < 1:
                raise ValueError(f"age_window['{cls._age_window_nodes_tag}'] must be >= 1")
            if K == 1:
                nodes = np.array([np.median(ages_in)], dtype=float)
            else:
                qs = np.linspace(0.0, 1.0, K)
                nodes = np.quantile(ages_in, qs)
            # Quantiles can collide at the tails (e.g. many identical
            # ages); unique() collapses duplicates so the downstream
            # partition stays well-defined.
            return np.unique(nodes)
        if isinstance(spec, (float, np.floating)):
            raise TypeError(
                f"age_window['{cls._age_window_nodes_tag}'] got a float; pass an int (node count) "
                "or an explicit sequence of node locations."
            )
        nodes = np.asarray(spec, dtype=float)
        if nodes.ndim != 1:
            raise ValueError(
                f"age_window['{cls._age_window_nodes_tag}'] array must be 1-D, got shape {nodes.shape}"
            )
        if nodes.size == 0:
            raise ValueError(f"age_window['{cls._age_window_nodes_tag}'] array is empty")
        if not np.all(np.isfinite(nodes)):
            raise ValueError(f"age_window['{cls._age_window_nodes_tag}'] contains non-finite values")
        return np.unique(nodes)

    @classmethod
    def __age_edges(cls, ages_in: NDArray, config: Dict[str, Any]) -> NDArray:
        """
        Resolve the ``edges`` entry of an age-window configuration into the strictly increasing edges between the bins.

        ``edges`` accepts either:

        - an int K: K edges are placed at quantiles of ``ages_in``, partitioning the population into K+1 equal-count bins
          (quantiles that collide make an edge once); or
        - a 1-D sequence of floats: explicit edge positions, in the scale selected by ``config['scale']``.

        If the first or last value matches the domain boundary for the selected scale (0 or +inf in 'linear', -inf or +inf in
        'log'), it is treated as an implicit boundary edge and stripped. At least 2 edges must remain: the two bins that are
        open each take the width of the bin next to them, and a single edge leaves them no width to take.

        Parameters
        ----------
        ages_in : array_like, shape (M,)
            Ages of the particles in the group being processed, in the scale selected by ``config['scale']``.
        config : dict
            A normalized age-window configuration, as produced by ``_parse_age_window``, whose 'edges' entry is an int or an
            array_like of float.

        Returns
        -------
        edges : ndarray, shape (K,)
            Strictly increasing internal edges, at least 2, without the domain boundaries.

        Raises
        ------
        TypeError
            If the 'edges' entry is a float.
        ValueError
            If it is an int below 2, or an array that is empty, that is not 1-D, that has values that are not finite (but the
            domain boundaries) or that are not strictly increasing, or if fewer than 2 edges remain once the boundaries are
            stripped.
        """
        edges_spec = config[cls._age_window_edges_tag]
        scale = config[cls._age_window_scale_tag]

        if isinstance(edges_spec, (int, np.integer)):
            K = int(edges_spec)
            if K < 2:
                raise ValueError(
                    f"age_window['{cls._age_window_edges_tag}'] as an int must be "
                    ">= 2; a single edge does not define node positions "
                    "uniquely."
                )
            # K edges partition the population into K+1 equal-count
            # bins; interior quantiles 1/(K+1), ..., K/(K+1).
            qs = np.linspace(0.0, 1.0, K + 2)[1:-1]
            edges = np.unique(np.quantile(ages_in, qs))
        elif isinstance(edges_spec, (float, np.floating)):
            raise TypeError(
                f"age_window['{cls._age_window_edges_tag}'] got a float; pass an "
                "int (edge count) or an explicit sequence of edge positions."
            )
        else:
            edges = np.asarray(edges_spec, dtype=float)
            if edges.ndim != 1:
                raise ValueError(
                    f"age_window['{cls._age_window_edges_tag}'] array must be 1-D, "
                    f"got shape {edges.shape}"
                )
            if edges.size == 0:
                raise ValueError(
                    f"age_window['{cls._age_window_edges_tag}'] array is empty"
                )
            # (the domain boundaries, that may be given, are not asked to be finite)
            if not np.all(np.isfinite(cls.__strip_boundary_edges(edges, scale))):
                raise ValueError(
                    f"age_window['{cls._age_window_edges_tag}'] contains non-finite "
                    "values other than the domain boundaries."
                )
            if edges.size > 1 and not np.all(np.diff(edges) > 0):
                raise ValueError(
                    f"age_window['{cls._age_window_edges_tag}'] must be strictly "
                    "increasing."
                )

        edges = cls.__strip_boundary_edges(edges, scale)
        if edges.size < 2:
            raise ValueError(
                f"age_window['{cls._age_window_edges_tag}'] must contain at least "
                "2 internal edges to define node positions."
            )
        return edges

    @staticmethod
    def __strip_boundary_edges(edges: ArrayLike, scale: str) -> NDArray:
        """
        Drop the first and/or last edge if they coincide with the domain
        boundary for the selected scale. Boundaries are 0 and +inf in
        'linear', and -inf and +inf in 'log'. A stripped boundary is
        implicit: the first and the last bin are open by construction,
        and no further action is needed.

        Parameters
        ----------
        edges : array_like of float
            Edges between the bins.
        scale : str
            Scale of the edges, 'linear' or 'log'; with any other, the edges are returned as they are.

        Returns
        -------
        edges : ndarray
            The edges without the domain boundaries that were first or last.
        """
        edges = np.asarray(edges, dtype=float)
        if scale == "linear":
            lower, upper = 0.0, np.inf
        elif scale == "log":
            lower, upper = -np.inf, np.inf
        else:
            return edges
        if edges.size and edges[0] == lower:
            edges = edges[1:]
        if edges.size and edges[-1] == upper:
            edges = edges[:-1]
        return edges

    def __enbid_kernel_estimator(self, positions: NDArray, velocities: NDArray, masses: NDArray, **kwargs: Any) -> NDArray:
        """
        Estimate the kernel sizes of particles with EnBiD, the estimator used when none is given.

        Parameters
        ----------
        positions : ndarray, shape (M, 3)
            Positions of the particles.
        velocities : ndarray, shape (M, 3)
            Velocities of the particles.
        masses : ndarray, shape (M,)
            Masses of the particles.
        **kwargs
            Parameters of EnBiD, which include ``ngb`` (see ``display_EnBiD_docs``). The ``verbose`` of the Ananke object is
            given too, unless these have one.

        Returns
        -------
        kernels : ndarray, shape (M, 2)
            Kernel sizes of the particles in position and in velocity.

        Notes
        -----
        EnBiD is run three times, for the density of the positions, for that of the velocities and for that of the phase space,
        each with its own name under the name of the Ananke object (and cached if it caches). The sizes of the balls that
        hold the mass of a particle at the density of the positions and at that of the velocities are rescaled by one same
        factor, so that the phase-space volume that they define is the mass over the phase-space density.
        """
        path = pathlib.Path(self.name)
        if self.verbose is not None:  kwargs = {'verbose': self.verbose, **kwargs}  # the one of k_params wins
        rho_pos = EnBiD.enbid(positions, mass=masses, name=path / POS_TAG, caching=self.caching, **kwargs)
        rho_vel = EnBiD.enbid(velocities, mass=masses, name=path / VEL_TAG, caching=self.caching, **kwargs)
        rho = EnBiD.enbid(positions, velocities=velocities, mass=masses, name=path / (POS_TAG+VEL_TAG), caching=self.caching, **kwargs)
        kernels_from_3d = np.cbrt(masses/(np.vstack([rho_pos, rho_vel])*4/3*np.pi)).T
        normalization_factors = ((masses/rho)/(np.pi**3/6*np.prod(kernels_from_3d**3, axis=1)))[:,None]**(1/6)
        kernels = normalization_factors*kernels_from_3d
        return kernels

    @property
    def _kernels_estimator(self) -> Callable:
        """The function that estimates the kernel sizes: the one given at construction, or else the EnBiD one."""
        if self.__kernels_estimator is None:
            return self.__enbid_kernel_estimator
        else:
            return self.__kernels_estimator

    @property
    def structures(self) -> Dict[str, Dict[str, Any]]:
        """The normalized structures dict (read-only view)."""
        return self.__structures

    @property
    def field(self) -> Dict[str, Any]:
        """The normalized age-window config applied to the particles that no structure selects (the catch-all)."""
        return self.__field

    @property
    def ananke(self) -> Ananke:
        """The Ananke object that utilizes this KernelsDriver object."""
        return self.__ananke
    
    @property
    def particle_positions(self) -> NDArray:
        """The positions of the particles, of shape (N, 3), as the Ananke object has them."""
        return self.ananke.particle_positions
    
    @property
    def particle_velocities(self) -> NDArray:
        """The velocities of the particles, of shape (N, 3), as the Ananke object has them."""
        return self.ananke.particle_velocities

    @property
    def particle_masses(self) -> NDArray:
        """The masses of the particles, of shape (N,), as the Ananke object has them."""
        return self.ananke.particle_masses

    @property
    def particle_ages(self) -> Optional[NDArray]:
        """The ages of the particles as the Ananke object has them, decimal logarithms of the age in years (or None)."""
        return self.ananke.particle_ages

    @property
    def particle_kernels(self) -> Optional[NDArray]:
        """
        The kernel sizes that the particles are given, of shape (N, 2), or None if they are not given any.

        They are the 'kernels' of the particles of the Ananke object or, with a deprecation warning, they are made from
        its 'rho_pos' (and 'rho_vel') density estimates as the radius of a ball of unit mass at that density.
        """
        if self._kernels in self.ananke.particles:
            return self.ananke.particles[self._kernels]
        elif 'rho_pos' in self.ananke.particles:
            warn("The use of 'rho_pos' and 'rho_vel' keys to provide density estimates that inform kernels sizes will be removed in a future update in favour of the currently supported key 'kernels' to directly provides those kernel sizes", DeprecationWarning, stacklevel=2)
            particle_densities_stack = [self.ananke.particles['rho_pos']]
            if 'rho_vel' in self.ananke.particles:
                particle_densities_stack.append(self.ananke.particles['rho_vel'])
            return 1/np.cbrt(4/3*np.pi*np.vstack(particle_densities_stack).T)
        return None
    
    @property
    def name(self) -> str:
        """The name of the Ananke object."""
        return self.ananke.name

    @property
    def ngb(self) -> int:
        """The number of neighbours that the Ananke object uses for the kernels."""
        return self.ananke.ngb

    @property
    def caching(self) -> bool:
        """Whether the Ananke object caches the estimates of EnBiD."""
        return self.ananke.caching

    @property
    def verbose(self) -> Optional[bool]:
        """Whether the Ananke object has EnBiD print what it does, or None if it is left to EnBiD (which prints)."""
        return self.ananke.verbose

    @property
    def parameters(self) -> Dict[str, Any]:
        """The keyword arguments that the kernels estimator is given, those of the constructor."""
        return self.__parameters
    
    @property
    def kernels(self) -> NDArray:
        """The kernel sizes of the particles in position and in velocity, of shape (N, 2): stored, or else computed."""
        if self.__kernels is not None:
            return self.__kernels
        else:
            return self._compute_kernels()
    
    @kernels.setter
    def kernels(self, kernels: Optional[NDArray]) -> None:
        self._check_kernels_format(kernels)
        self.__kernels: Optional[NDArray] = kernels
    
    @classmethod
    def display_EnBiD_docs(cls) -> None:
        """
            Print the EnBiD.run_enbid docstring
        """
        print(EnBiD.run_enbid.__doc__)


if __name__ == '__main__':
    raise NotImplementedError()
