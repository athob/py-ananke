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
Tests of the age windows of the kernels, which are made of bins of age: how bins are made from their edges or from their nodes,
and the weights that the ages have for the windows of the bins. They need nothing but NumPy, and are written from the rule that
the documentation of the driver gives: the window of a bin is the profile of its kind placed on its node and scaled so that the
profile is 1/2 at the two edges of the bin, which makes the edges the places where two windows hand over to each other, and the
weights of a particle are positive and sum to 1.
"""
import numpy as np
import pytest

from ..ananke._age_windows import AgeBins, window_profile

KINDS = ("piecewise_constant", "hat", "gaussian")
EDGES_FOR_FIGURES = np.array([2.0, 3.0, 4.8, 6.2, 7.2])         # bins of similar widths: no window reaches past the next edge


def random_edges(rng, size=None):
    return np.sort(rng.uniform(0.0, 14.0, size or rng.integers(2, 30)))


# -- the bins ---------------------------------------------------------------------------------------------------

def test_bins_are_made_of_edges_and_of_a_node_in_each_bin_and_they_are_read_only():
    bins = AgeBins(edges=[1.0, 2.0], nodes=[0.5, 1.5, 2.5])
    assert bins.edges.tolist() == [1.0, 2.0] and bins.nodes.tolist() == [0.5, 1.5, 2.5] and bins.size == 3
    with pytest.raises(ValueError, match="read-only"):
        bins.nodes[0] = 0.0
    with pytest.raises(AttributeError):
        bins.edges = np.array([5.0])


def test_a_single_bin_has_no_edge():
    bins = AgeBins(edges=[], nodes=[3.0])
    assert bins.size == 1 and bins.edges.shape == (0,)


def test_the_arrays_that_are_given_are_copied_and_the_ones_of_the_caller_are_left_as_they_are():
    edges, nodes = np.array([1.0, 2.0]), np.array([0.5, 1.5, 2.5])
    bins = AgeBins(edges, nodes)
    edges[0], nodes[0] = 99.0, 99.0
    assert bins.edges.tolist() == [1.0, 2.0] and bins.nodes.tolist() == [0.5, 1.5, 2.5]
    assert edges.flags.writeable and nodes.flags.writeable


@pytest.mark.parametrize("edges, nodes, message", [
    ([[1.0, 2.0]], [0.5, 1.5, 2.5], "must be 1-D"),
    ([1.0, 2.0], [[0.5, 1.5, 2.5]], "must be 1-D"),
    ([1.0, 2.0], [0.5, 1.5], "2 nodes are the nodes of 1 edges, not of 2"),
    ([], [], "0 nodes are the nodes of -1 edges, not of 0"),
    ([1.0, np.nan], [0.5, 1.5, 2.5], "must be finite"),
    ([1.0, 2.0], [0.5, np.inf, 2.5], "must be finite"),
    ([2.0, 1.0], [0.5, 1.5, 2.5], "each node must be strictly inside its bin"),
    ([1.0, 1.0], [0.5, 1.0, 2.5], "each node must be strictly inside its bin"),
    ([1.0, 2.0], [1.0, 1.5, 2.5], "each node must be strictly inside its bin"),         # a node on an edge
    ([1.0, 2.0], [0.5, 2.5, 1.5], "each node must be strictly inside its bin"),         # in no order
])
def test_bins_that_are_not_valid_are_refused(edges, nodes, message):
    with pytest.raises(ValueError, match=message):
        AgeBins(edges, nodes)


def test_nodes_too_close_to_be_told_apart_are_refused_and_not_given_a_scale_of_zero():
    with pytest.raises(ValueError, match="cannot be told apart"):
        AgeBins.from_nodes([1.0, np.nextafter(1.0, 2.0)])


# -- the bins from the edges -------------------------------------------------------------------------------------

def test_the_node_of_a_bin_is_the_middle_of_its_edges_and_an_open_bin_takes_the_width_of_its_neighbor():
    edges = np.array([1.0, 2.5, 3.0, 4.5])
    bins = AgeBins.from_edges(edges)
    assert bins.edges.tolist() == edges.tolist()
    assert bins.nodes.tolist() == [1.0 - 0.75, 1.75, 2.75, 3.75, 4.5 + 0.75]
    assert bins.size == len(edges) + 1


@pytest.mark.parametrize("spacing", [0.5, 1.0, 3.0])
def test_uniform_edges_have_nodes_that_are_the_middles_between_them_and_beyond_the_ends(spacing):
    edges = 2.0 + spacing * np.arange(6)
    assert AgeBins.from_edges(edges).nodes == pytest.approx(2.0 - spacing / 2 + spacing * np.arange(7), abs=1e-12)


@pytest.mark.parametrize("edges", [[1.0, 10.0, 11.0], [0.0, 1.0, 11.0, 12.0], [1.0, 2.0, 12.0, 13.0, 14.0],
                                   [1.0, 1.5, 2.0, 8.0], [0.0, 1e-9, 1.0, 1e9]])
def test_the_nodes_of_any_edges_increase_and_are_each_inside_its_bin(edges):
    # (the relation that made each edge the midpoint of two nodes had no nodes that increase for these, or the first three,
    # or an unlucky random sample from 6 edges up)
    bins = AgeBins.from_edges(edges)
    assert (np.diff(bins.nodes) > 0).all()
    assert (bins.nodes[:-1] < bins.edges).all() and (bins.edges < bins.nodes[1:]).all()


def test_the_nodes_of_edges_at_quantiles_of_random_ages_increase():
    rng = np.random.default_rng(2)
    for edges_count in (3, 9, 15, 25, 50):
        edges = np.unique(np.quantile(rng.uniform(size=500), np.linspace(0, 1, edges_count + 2)[1:-1]))
        assert (np.diff(AgeBins.from_edges(edges).nodes) > 0).all()


@pytest.mark.parametrize("edges", [[], [1.0], [[1.0, 2.0]]])
def test_at_least_two_edges_are_needed_to_give_the_nodes_of_the_bins(edges):
    with pytest.raises(ValueError, match="at least 2 edges are needed"):
        AgeBins.from_edges(edges)


# -- the bins from the nodes -----------------------------------------------------------------------------------------

def test_an_edge_is_the_middle_of_the_two_nodes_that_it_is_between():
    nodes = np.array([0.0, 1.0, 3.0, 4.0])
    bins = AgeBins.from_nodes(nodes)
    assert bins.nodes.tolist() == nodes.tolist() and bins.edges.tolist() == [0.5, 2.0, 3.5]


def test_a_single_node_is_a_single_bin_and_nodes_that_do_not_increase_are_refused():
    assert AgeBins.from_nodes([2.0]).size == 1
    with pytest.raises(ValueError, match="each node must be strictly inside its bin"):
        AgeBins.from_nodes([2.0, 1.0])
    with pytest.raises(ValueError, match="at least 1 node is needed"):
        AgeBins.from_nodes([])


# -- the weights: the rule ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("width", [0.6, 1.0, 2.0])
def test_the_weights_of_a_particle_are_not_negative_and_sum_to_one_whatever_the_kind_and_the_width(kind, width):
    bins = AgeBins.from_nodes([0.0, 1.0, 3.0, 4.0])                                 # not equally spaced
    ages = np.array([-1.0, 0.0, 0.25, 0.5, 1.0, 2.0, 2.9, 3.5, 4.0, 5.5])
    weights = bins.weights(ages, kind, width)
    assert weights.shape == (len(ages), 4)
    assert (weights >= 0.0).all() and weights.sum(axis=1) == pytest.approx(np.ones(len(ages)), abs=1e-12)


@pytest.mark.parametrize("reach", [1.0, 0.5])
def test_the_hat_windows_sum_to_one_on_their_own_and_cover_an_age_twice_at_most_only_with_a_width_of_one(reach):
    # what the README and the documentation of the driver say of the hat windows, which is for the default width of 1 only
    bins = AgeBins.from_edges([0.0, 1.0, 4.0, 5.0])
    ages = np.linspace(0.0, 5.0, 2001)
    sums = {width: bins.profiles(ages, "hat", width, reach=reach).sum(axis=1) for width in (0.5, 1.0, 2.0)}
    covers = {width: (bins.profiles(ages, "hat", width, reach=reach) > 0.0).sum(axis=1) for width in (0.5, 1.0, 2.0)}
    assert sums[1.0] == pytest.approx(np.ones(len(ages)), abs=1e-12) and covers[1.0].max() == 2
    assert sums[2.0].max() > 1.0 + 1e-6 and covers[2.0].max() >= 3                # wider windows overlap more
    assert sums[0.5].min() < 1.0 - 1e-6 and sums[0.5].max() <= 1.0 + 1e-12        # narrower ones leave ages short of 1


@pytest.mark.parametrize("kind", KINDS)
def test_a_single_bin_has_all_the_weight(kind):
    weights = AgeBins.from_nodes([2.0]).weights(np.array([-3.0, 2.0, 80.0]), kind)
    assert weights.shape == (3, 1) and (weights == 1.0).all()


@pytest.mark.parametrize("width", [1.0, 0.7, 1.6])
def test_the_coordinate_that_a_profile_is_given_is_half_of_the_width_at_the_edges_of_the_bin_of_each_window(width):
    # so that the profile of every named kind, that is one half there under a width of 1, is one half at the edges
    rng = np.random.default_rng(5)
    for _ in range(20):
        edges = random_edges(rng)
        seen = []
        AgeBins.from_edges(edges).weights(edges, lambda t: seen.append(np.array(t)) or np.maximum(0.0, 1.0 - np.abs(t)), width)
        t, i = seen[0], np.arange(len(edges))                                        # (the edges, the nodes)
        assert t[i, i] == pytest.approx(np.full(len(edges), 0.5 / width), abs=1e-12)        # the right edge of bin i
        assert t[i, i + 1] == pytest.approx(np.full(len(edges), -0.5 / width), abs=1e-12)   # the left edge of bin i + 1


@pytest.mark.parametrize("kind", ["hat", "gaussian"])
def test_the_profile_of_a_kind_is_one_half_where_the_coordinate_is_that_of_an_edge(kind):
    _, profile = window_profile(kind, 1.0)
    assert profile(np.array([-0.5, 0.5])) == pytest.approx([0.5, 0.5], abs=1e-12)


def test_a_window_of_an_open_bin_is_symmetric_with_the_scale_that_it_has_on_the_side_of_its_edge():
    # bins that are made by hand and are not symmetric: the first node is close to its edge, the last one is far from its edge
    bins = AgeBins(edges=[1.0, 2.0], nodes=[0.9, 1.5, 3.0])
    seen = []
    bins.weights(np.array([0.5, 0.95, 4.0, 3.5]), lambda t: seen.append(np.array(t)) or np.maximum(0.0, 1.0 - np.abs(t)))
    t = seen[0]
    assert t[0, 0] == pytest.approx(-0.4 / (2 * 0.1), abs=1e-12)      # left of the first node: the scale of its right side
    assert t[1, 0] == pytest.approx(0.05 / (2 * 0.1), abs=1e-12)
    # right of the last node: the scale of its left side, which is that of the narrower window at the edge (1, of the middle
    # one, and not 2), with a plateau of 0.5 beyond its node, where its left side has 1/2 at its edge (1 from the node)
    assert t[2, 2] == pytest.approx((1.0 - 0.5) / 1.0, abs=1e-12)
    assert t[3, 2] == 0.0


@pytest.mark.parametrize("reach", [1.0, 0.5, 0.1])
@pytest.mark.parametrize("kind", ["hat", "gaussian"])
def test_the_profile_of_the_window_of_each_bin_is_one_half_at_its_two_edges_and_one_at_its_node(kind, reach):
    rng = np.random.default_rng(8)
    for _ in range(30):
        edges = random_edges(rng)
        bins = AgeBins.from_edges(edges)
        profiles = bins.profiles(np.concatenate([edges, bins.nodes]), kind, reach=reach)
        i = np.arange(len(edges))
        assert profiles[i, i] == pytest.approx(np.full(len(edges), 0.5), abs=1e-12)            # the upper edge of bin i
        assert profiles[i, i + 1] == pytest.approx(np.full(len(edges), 0.5), abs=1e-12)        # the lower edge of bin i + 1
        j = np.arange(bins.size)
        assert profiles[len(edges) + j, j] == pytest.approx(np.ones(bins.size), abs=1e-12)     # the node


def test_the_profiles_of_a_piecewise_constant_are_one_on_its_bin_and_zero_outside():
    # (the ages are within the reach of the windows of the bins that are open: 0 to 1, with a node at 0.5, and 4 to 6, with one
    # at 5, that have the width of their neighbors; the ages that are beyond them are given to them by the weights)
    ages = np.array([0.2, 1.0, 1.5, 2.0, 3.9, 4.0, 5.5])
    profiles = AgeBins.from_edges([1.0, 2.0, 4.0]).profiles(ages, "piecewise_constant")
    assert profiles.argmax(axis=1).tolist() == [0, 1, 1, 2, 2, 3, 3] and set(np.unique(profiles)) == {0.0, 1.0}
    assert profiles.sum(axis=1).tolist() == [1.0] * 7
    beyond = AgeBins.from_edges([1.0, 2.0, 4.0]).profiles(np.array([-1.0, 9.0]), "piecewise_constant")
    assert (beyond == 0.0).all()


def test_the_weights_complete_the_windows_of_the_open_bins_with_the_ages_beyond_their_reach():
    weights = AgeBins.from_edges([1.0, 2.0, 4.0]).weights(np.array([-1.0, 9.0]), "piecewise_constant")
    assert weights.argmax(axis=1).tolist() == [0, 3] and weights.max(axis=1).tolist() == [1.0, 1.0]


@pytest.mark.parametrize("kind", KINDS)
def test_the_weights_are_the_profiles_made_to_sum_to_one(kind):
    bins, ages = AgeBins.from_edges([1.0, 2.0, 4.0]), np.linspace(0.5, 4.5, 41)
    profiles = bins.profiles(ages, kind)
    assert bins.weights(ages, kind) == pytest.approx(profiles / profiles.sum(axis=1, keepdims=True), abs=1e-12)


def test_the_profiles_of_a_single_bin_are_one_and_the_ones_of_a_function_are_made_a_float_array():
    assert (AgeBins.from_nodes([2.0]).profiles(np.array([1.0, 5.0])) == 1.0).all()
    assert AgeBins.from_nodes(NODES).profiles(np.array([1.0, 2.0]), lambda t: (np.abs(t) < 1).astype(int)).dtype == float


@pytest.mark.parametrize("kind", KINDS[1:])
def test_the_two_windows_that_meet_at_an_edge_are_equal_there_whatever_the_edges(kind):
    rng = np.random.default_rng(11)
    for _ in range(40):
        edges = random_edges(rng)
        weights = AgeBins.from_edges(edges).weights(edges, kind)
        i = np.arange(len(edges))
        assert weights[i, i] == pytest.approx(weights[i, i + 1], abs=1e-12)


def test_two_windows_that_meet_at_an_edge_are_one_half_each_where_no_third_window_reaches_it():
    edges = EDGES_FOR_FIGURES
    hat = AgeBins.from_edges(edges).weights(edges, "hat")
    i = np.arange(len(edges))
    assert hat[i, i] == pytest.approx(np.full(len(edges), 0.5), abs=1e-12)
    assert hat[i, i + 1] == pytest.approx(np.full(len(edges), 0.5), abs=1e-12)
    assert np.count_nonzero(hat > 1e-12) == 2 * len(edges)


def test_a_bin_wider_than_twice_its_neighbor_does_not_reach_the_edge_after_it_and_takes_none_of_its_weight():
    edges = np.array([0.0, 1.0, 4.0, 5.0])                                      # bins of 1, 3 and 1, and two open
    bins = AgeBins.from_edges(edges)
    weights = bins.weights(edges, "hat")
    i = np.arange(len(edges))
    assert weights[i, i] == pytest.approx(np.full(4, 0.5), abs=1e-12) and weights[i, i + 1] == pytest.approx(np.full(4, 0.5), abs=1e-12)
    assert np.count_nonzero(weights > 1e-12) == 2 * len(edges)
    # the narrow bins have their whole weight at their nodes, that they had 3/4 of when the wide one reached them
    assert bins.weights(bins.nodes[[1, 3]], "hat")[[0, 1], [1, 3]] == pytest.approx([1.0, 1.0], abs=1e-12)


def test_a_wide_bin_is_flat_at_one_between_the_stretches_over_which_it_hands_over_to_its_neighbors():
    bins = AgeBins.from_edges([0.0, 1.0, 4.0, 5.0])                              # nodes at 0.5, 2.5 and 4.5, and two more
    # the stretch of an edge is centered on it, and as wide as the narrower bin: 0.5 to 1.5 and 3.5 to 4.5
    profiles = bins.profiles(np.array([0.5, 1.0, 1.5, 2.5, 3.5, 4.0, 4.5]), "hat")[:, 2]
    assert profiles == pytest.approx([0.0, 0.5, 1.0, 1.0, 1.0, 0.5, 0.0], abs=1e-12)


@pytest.mark.parametrize("make", [AgeBins.from_edges, AgeBins.from_nodes])
def test_the_hat_windows_sum_to_one_between_the_first_and_the_last_node_and_cover_an_age_with_two_at_the_most(make):
    rng = np.random.default_rng(21)
    for _ in range(40):
        bins = make(random_edges(rng))
        profiles = bins.profiles(rng.uniform(bins.nodes[0], bins.nodes[-1], 200), "hat")
        assert profiles.sum(axis=1) == pytest.approx(np.ones(200), abs=1e-12)
        assert (np.count_nonzero(profiles > 1e-12, axis=1) <= 2).all()


def test_a_reach_below_one_makes_the_handing_over_quicker_and_the_windows_flatter():
    bins = AgeBins.from_edges([0.0, 1.0, 4.0, 5.0])
    ages = np.array([0.7, 0.75, 1.0, 1.25, 1.3])
    assert bins.profiles(ages, "hat")[:, 2] == pytest.approx([0.2, 0.25, 0.5, 0.75, 0.8], abs=1e-12)
    assert bins.profiles(ages, "hat", reach=0.5)[:, 2] == pytest.approx([0.0, 0.0, 0.5, 1.0, 1.0], abs=1e-12)
    assert bins.weights(ages, "hat", reach=0.5)[:, 2] == pytest.approx([0.0, 0.0, 0.5, 1.0, 1.0], abs=1e-12)


def test_bins_of_equal_widths_have_the_windows_that_they_have_with_no_rule_on_the_reach():
    bins, ages = AgeBins.from_edges([0.0, 1.0, 2.0, 3.0]), np.linspace(-0.4, 3.4, 41)
    hats = np.maximum(0.0, 1.0 - np.abs(ages[:, None] - bins.nodes[None, :]))        # as wide as the bin on each side
    assert bins.profiles(ages, "hat") == pytest.approx(hats, abs=1e-12)
    assert not np.allclose(bins.profiles(ages, "hat", reach=0.5), hats)


def test_the_reach_changes_nothing_to_a_piecewise_constant_window():
    bins, ages = AgeBins.from_edges([0.0, 1.0, 4.0, 5.0]), np.linspace(-1.0, 6.0, 71)
    assert (bins.profiles(ages, "piecewise_constant", reach=0.3) == bins.profiles(ages, "piecewise_constant")).all()


def test_the_profile_of_a_function_is_given_zero_all_along_the_plateau():
    seen = []
    AgeBins.from_edges([0.0, 1.0, 4.0, 5.0]).profiles(np.array([1.5, 2.5, 3.5]),
                                                      lambda t: seen.append(np.array(t)) or np.maximum(0.0, 1.0 - np.abs(t)))
    assert seen[0][:, 2].tolist() == [0.0, 0.0, 0.0]                                # (the plateau of the wide window)


def test_a_gaussian_is_a_little_below_one_half_at_an_edge_because_of_its_tails():
    edges = np.arange(1.0, 8.0)
    weights = AgeBins.from_edges(edges).weights(edges[3:4], "gaussian")[0]
    assert 0.49 < weights[3] == weights[4] < 0.5


# -- the weights: piecewise constant windows are the bins --------------------------------------------------------------

@pytest.mark.parametrize("edges", [[1.0, 10.0, 11.0], [0.0, 1.0, 11.0, 12.0], [2.0, 3.0, 4.8, 6.2, 7.2]])
def test_the_windows_of_a_piecewise_constant_are_exactly_the_bins_of_the_edges_that_were_given(edges):
    edges = np.array(edges)
    ages = np.concatenate([np.linspace(edges[0] - 5.0, edges[-1] + 5.0, 400), edges, edges - 1e-9, edges + 1e-9])
    weights = AgeBins.from_edges(edges).weights(ages, "piecewise_constant")
    assert set(np.unique(weights)) == {0.0, 1.0}
    assert weights.argmax(axis=1).tolist() == np.digitize(ages, edges).tolist()


def test_the_windows_of_a_piecewise_constant_are_the_bins_of_any_random_edges():
    rng = np.random.default_rng(3)
    for _ in range(100):
        edges = random_edges(rng)
        ages = rng.uniform(-1.0, 15.0, 300)
        weights = AgeBins.from_edges(edges).weights(ages, "piecewise_constant")
        assert (weights.argmax(axis=1) == np.digitize(ages, edges)).all()


def test_an_age_on_an_edge_is_in_the_bin_above_it():
    edges = np.array([1.0, 2.0, 4.0])
    weights = AgeBins.from_edges(edges).weights(edges, "piecewise_constant")
    assert weights.argmax(axis=1).tolist() == [1, 2, 3] and np.count_nonzero(weights) == 3        # [e(i), e(i+1))


def test_the_first_and_the_last_bin_are_open():
    weights = AgeBins.from_edges([1.0, 2.0, 4.0]).weights(np.array([-1e9, 1e9]), "piecewise_constant")
    assert weights.argmax(axis=1).tolist() == [0, 3]


def test_a_narrower_piecewise_constant_leaves_ages_to_the_nearest_node_and_a_wider_one_overlaps():
    bins = AgeBins.from_edges([1.0, 2.0, 4.0, 5.0])                                  # nodes at 0.5, 1.5, 3, 4.5, 5.5
    gap = bins.weights(np.array([1.9, 2.1]), "piecewise_constant", 0.5)               # in no window of half a bin
    assert gap.argmax(axis=1).tolist() == [1, 1] and gap.max(axis=1).tolist() == [1.0, 1.0]      # (the nearest node is 1.5)
    overlap = bins.weights(np.array([3.9]), "piecewise_constant", 3.0)
    assert (overlap[0] > 0).sum() >= 2 and overlap[0].sum() == pytest.approx(1.0, abs=1e-12)


# -- the weights: the other properties of the windows ---------------------------------------------------------------

NODES = np.array([0.0, 1.0, 3.0, 4.0])                                              # not equally spaced
AGES_TO_WEIGHT = np.array([-1.0, 0.0, 0.25, 0.5, 1.0, 2.0, 2.9, 3.5, 4.0, 5.5])


def test_the_weights_of_a_hat_are_linear_between_two_nodes_whatever_their_spacing():
    ages = np.array([1.0, 1.5, 2.0, 2.5, 3.0])                                       # from the node at 1 to the node at 3
    weights = AgeBins.from_nodes(NODES).weights(ages, "hat")
    assert weights[:, 1] == pytest.approx([1.0, 0.75, 0.5, 0.25, 0.0], abs=1e-12)
    assert weights[:, 2] == pytest.approx([0.0, 0.25, 0.5, 0.75, 1.0], abs=1e-12)
    assert weights[:, [0, 3]].tolist() == [[0.0, 0.0]] * 5


def test_a_particle_is_covered_by_at_most_two_windows_of_a_hat_one_of_a_piecewise_constant_and_all_of_a_gaussian():
    bins = AgeBins.from_nodes(NODES)
    ages = np.linspace(-1.0, 5.0, 61)
    constant, hat, gaussian = (bins.weights(ages, kind) for kind in KINDS)
    assert ((hat > 0.0).sum(axis=1) <= 2).all() and ((hat > 0.0).sum(axis=1) == 2).any()
    assert ((constant > 0.0).sum(axis=1) == 1).all()
    assert (gaussian > 0.0).all()


def test_a_gaussian_is_half_maximum_at_the_edges_and_a_hat_is_zero_as_far_beyond_them_as_they_are_from_the_node():
    t = np.array([0.0, 0.5, -0.5, 1.0])
    _, gaussian = window_profile("gaussian", 1.0)
    _, hat = window_profile("hat", 1.0)
    _, constant = window_profile("piecewise_constant", 1.0)
    assert gaussian(t) == pytest.approx([1.0, 0.5, 0.5, 2.0 ** -4], abs=1e-12)
    assert hat(t) == pytest.approx([1.0, 0.5, 0.5, 0.0], abs=1e-12)
    assert constant(t).tolist() == [1.0, 0.0, 1.0, 0.0]                         # (the bin is [-0.5, 0.5))


def test_a_wider_window_covers_more_bins():
    ages = np.linspace(0.0, 4.0, 81)
    bins = AgeBins.from_nodes(NODES)
    counts = [(bins.weights(ages, "hat", width) > 1e-12).sum(axis=1).max() for width in (0.5, 1.0, 2.0, 4.0)]
    assert counts == sorted(counts) and counts[0] < counts[-1]


@pytest.mark.parametrize("kind", ["hat", "piecewise_constant"])
def test_particles_that_no_window_covers_are_given_to_the_nearest_node(kind):
    # beyond the nodes, and between the windows that are narrower than their bins, the compact windows have no weight
    ages = np.array([-50.0, 2.0, 80.0]) if kind == "hat" else np.array([-50.0, 80.0])
    narrow = AgeBins.from_nodes(NODES).weights(ages, kind, 0.2)
    expected = {"hat": [0, 1, 3], "piecewise_constant": [0, 3]}[kind]
    assert narrow.argmax(axis=1).tolist() == expected and narrow.max(axis=1).tolist() == [1.0] * len(ages)


def test_a_particle_exactly_at_the_middle_of_two_nodes_is_in_the_bin_above_the_edge_there():
    weights = AgeBins.from_nodes(NODES).weights(np.array([2.0]), "piecewise_constant")      # as far from 1 as from 3
    assert weights[0].tolist() == [0.0, 0.0, 1.0, 0.0]


def test_the_scale_of_a_window_is_twice_the_distance_to_the_edge_on_the_side_of_the_age_and_an_open_bin_reuses_its_only_one():
    # With nodes the edges are at their middles, so that the scale of a window on a side is the spacing to the next node on
    # that side, and the spacings at the two ends are not the same here (1 and 3); a gaussian has weight beyond them
    nodes, width = np.array([0.0, 1.0, 4.0]), 1.5
    ages = np.array([-1.0, 5.5, 0.4, 2.0, 4.0])
    expected = np.zeros((len(ages), len(nodes)))
    for i, age in enumerate(ages):
        for k, node in enumerate(nodes):
            if age < node:                                                       # the neighbor on the left, or the only one
                spacing = nodes[k] - nodes[k - 1] if k > 0 else nodes[1] - nodes[0]
            else:                                                                # the neighbor on the right, or the only one
                spacing = nodes[k + 1] - nodes[k] if k < len(nodes) - 1 else nodes[-1] - nodes[-2]
            t = (age - node) / (width * spacing)
            expected[i, k] = 2.0 ** (-4.0 * t * t)
    expected /= expected.sum(axis=1, keepdims=True)
    assert AgeBins.from_nodes(nodes).weights(ages, "gaussian", width) == pytest.approx(expected, abs=1e-12)


def test_the_nodes_that_edges_give_make_the_same_edges_back_only_for_bins_of_equal_widths():
    # the edges give the middle of each bin as its node; the nodes give the middles between them as the edges: the two are not
    # the reverse of each other, and the README and the documentation of the kernels say so
    equal = AgeBins.from_edges([0.0, 1.0, 2.0, 3.0])
    assert AgeBins.from_nodes(equal.nodes).edges == pytest.approx(equal.edges)
    unequal = AgeBins.from_edges([0.0, 1.0, 3.0])
    assert unequal.nodes == pytest.approx([-0.5, 0.5, 2.0, 4.0])
    assert AgeBins.from_nodes(unequal.nodes).edges == pytest.approx([0.0, 1.25, 3.0])
    # and edges that make the nodes of the unequal bins are not found for nodes that are not those of any edges
    assert AgeBins.from_nodes([0.0, 1.0, 3.0, 4.0]).edges == pytest.approx([0.5, 2.0, 3.5])
    assert AgeBins.from_edges([0.5, 2.0, 3.5]).nodes == pytest.approx([-0.25, 1.25, 2.75, 4.25])


def test_the_weights_follow_the_order_of_the_ages_that_need_not_be_sorted():
    bins = AgeBins.from_nodes(NODES)
    ages = np.array([3.5, 0.2, 2.0, -1.0])
    unsorted = bins.weights(ages, "gaussian")
    for i, age in enumerate(ages):
        assert unsorted[i] == pytest.approx(bins.weights(np.array([age]), "gaussian")[0], abs=1e-12)


def test_a_kind_that_is_a_function_is_the_profile_of_the_window_and_its_rows_are_normalized():
    bins = AgeBins.from_nodes(NODES)
    hat = lambda t: np.maximum(0.0, 1.0 - np.abs(t))
    assert bins.weights(AGES_TO_WEIGHT, hat) == pytest.approx(bins.weights(AGES_TO_WEIGHT, "hat"), abs=1e-12)
    # (the scale of the weights does not matter)
    scaled = bins.weights(AGES_TO_WEIGHT, lambda t: 5.0 * hat(t))
    assert scaled == pytest.approx(bins.weights(AGES_TO_WEIGHT, "hat"), abs=1e-12)


def test_the_profile_of_a_function_is_returned_as_it_is_with_the_width():
    profile = lambda t: t
    assert window_profile(profile, 1.5) == (1.5, profile)


def test_a_kind_of_window_that_is_not_known_is_refused():
    with pytest.raises(ValueError, match="Unknown age_window\\['kind'\\] = 'triangle'"):
        window_profile("triangle", 1.0)
    with pytest.raises(ValueError, match="Unknown age_window"):
        AgeBins.from_nodes(NODES).weights(AGES_TO_WEIGHT, "triangle")


if __name__ == '__main__':
    pass
