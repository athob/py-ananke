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
Tests of the age windows of KernelsDriver, which make the kernels of a structure or of the field depend on the ages of the
particles: the validation of their configuration, the placement of their nodes (from a number of nodes, from explicit nodes, or
from the edges between them), and the partition of unity that gives each particle a weight for each node. They need nothing but
NumPy, and are written from what the documentation of the driver says: a number of nodes is placed at quantiles, the edges are
the midpoints of consecutive nodes, the weights of a particle are positive and sum to 1, a hat window covers at most two
nodes, and so on.
"""
import numpy as np
import pytest

from ..ananke.KernelsDriver import KernelsDriver

parse_age_window = KernelsDriver._parse_age_window
parse_structures = KernelsDriver._parse_structures
place_nodes = KernelsDriver._KernelsDriver__place_age_nodes
place_nodes_from_edges = KernelsDriver._KernelsDriver__place_age_nodes_from_edges
strip_boundary_edges = KernelsDriver._KernelsDriver__strip_boundary_edges
edges_to_nodes = KernelsDriver._KernelsDriver__edges_to_nodes
partition_of_unity = KernelsDriver._KernelsDriver__age_partition_of_unity
window_profile = KernelsDriver._KernelsDriver__age_window_profile

KINDS = ("piecewise_constant", "hat", "gaussian")


def config(**age_window):
    return parse_age_window(age_window)


# -- the validation of the configuration -------------------------------------------------------------

def test_without_a_configuration_the_age_window_is_a_single_window_with_the_defaults():
    expected = {"nodes": 1, "kind": "piecewise_constant", "epsilon": 0.0, "width": 1.0, "scale": "log"}
    assert parse_age_window(None) == expected and parse_age_window({}) == expected


def test_the_keys_that_are_given_are_kept_and_the_others_take_their_defaults():
    parsed = config(nodes=4, kind="hat", scale="linear")
    assert parsed == {"nodes": 4, "kind": "hat", "epsilon": 0.0, "width": 1.0, "scale": "linear"}


def test_the_epsilon_and_the_width_are_numbers_of_the_kind_float():
    parsed = config(epsilon=1, width=2)
    assert parsed["epsilon"] == 1.0 and isinstance(parsed["epsilon"], float)
    assert parsed["width"] == 2.0 and isinstance(parsed["width"], float)


def test_the_edges_are_kept_as_they_are_given_and_resolved_when_the_ages_are_known():
    edges = [1.0, 2.0, 3.0]
    assert config(edges=edges)["edges"] is edges
    assert "edges" not in config(nodes=3)


def test_a_kind_can_be_a_function_of_the_profile():
    profile = lambda t: np.maximum(0.0, 1.0 - np.abs(t))
    assert config(kind=profile)["kind"] is profile


@pytest.mark.parametrize("age_window, error, message", [
    ("hat", TypeError, "age_window must be a dict or None, got str"),
    ({"bogus": 1}, KeyError, "unknown key.*bogus"),
    ({"nodes": 3, "edges": 2}, ValueError, "cannot specify both 'nodes' and 'edges'"),
    ({"kind": "triangle"}, ValueError, "'triangle'; expected one of .*or a callable"),
    ({"scale": "ln"}, ValueError, r"expected one of \('log', 'linear'\)"),
    ({"epsilon": -0.1}, ValueError, "epsilon'\\] must be >= 0"),
    ({"width": 0.0}, ValueError, "width'\\] must be > 0"),
    ({"width": -1.0}, ValueError, "width'\\] must be > 0"),
])
def test_a_configuration_that_is_not_valid_is_refused(age_window, error, message):
    with pytest.raises(error, match=message):
        parse_age_window(age_window)


def test_the_structures_are_none_or_a_dictionary_of_dictionaries_that_have_a_mask():
    assert parse_structures(None) == {}
    mask = [1, 0, 1]                                                             # (zeros and ones are taken as a mask)
    disk = {"mask": np.array([False, True, False]), "age_window": {"nodes": 3}}
    parsed = parse_structures({"bulge": {"mask": mask}, "disk": disk})
    assert set(parsed) == {"bulge", "disk"}
    assert parsed["bulge"]["mask"].dtype == bool and parsed["bulge"]["mask"].tolist() == [True, False, True]
    assert parsed["bulge"]["age_window"] == parse_age_window(None)               # no age window is the default one
    assert parsed["disk"]["age_window"]["nodes"] == 3


@pytest.mark.parametrize("structures, error, message", [
    ([("bulge", {"mask": [True]})], TypeError, "structures must be a dict or None, got list"),
    ({"bulge": [True]}, TypeError, r"structures\['bulge'\] must be a dict, got list"),
    ({"bulge": {"age_window": None}}, KeyError, r"structures\['bulge'\] is missing required key 'mask'"),
    ({"bulge": {"mask": [True], "age_window": {"width": 0.0}}}, ValueError, "width'\\] must be > 0"),
])
def test_structures_that_are_not_valid_are_refused(structures, error, message):
    with pytest.raises(error, match=message):
        parse_structures(structures)


# -- the nodes ------------------------------------------------------------------------------------------

AGES = np.linspace(0.0, 10.0, 1001)


def test_one_node_is_the_median_of_the_ages():
    assert place_nodes(np.array([1.0, 2.0, 9.0]), config(nodes=1)).tolist() == [2.0]
    assert place_nodes(AGES, config(nodes=1)) == pytest.approx([5.0], abs=1e-12)


def test_a_number_of_nodes_is_placed_at_equally_spaced_quantiles_of_the_ages_from_the_first_to_the_last():
    assert place_nodes(AGES, config(nodes=3)) == pytest.approx([0.0, 5.0, 10.0], abs=1e-12)
    assert place_nodes(AGES, config(nodes=5)) == pytest.approx([0.0, 2.5, 5.0, 7.5, 10.0], abs=1e-12)
    assert place_nodes(AGES, config(nodes=np.int64(2))) == pytest.approx([0.0, 10.0], abs=1e-12)


def test_the_quantiles_that_collide_make_a_node_only_once():
    ages = np.concatenate([np.zeros(90), np.linspace(1.0, 2.0, 10)])           # most of the ages are the same
    nodes = place_nodes(ages, config(nodes=5))
    assert len(nodes) < 5 and len(nodes) == len(np.unique(nodes)) and (np.diff(nodes) > 0).all()


def test_explicit_nodes_are_used_sorted_and_without_duplicates():
    assert place_nodes(AGES, config(nodes=[3.0, 1.0, 2.0, 3.0])).tolist() == [1.0, 2.0, 3.0]
    assert place_nodes(AGES, config(nodes=np.array([7.5]))).tolist() == [7.5]


@pytest.mark.parametrize("nodes, error, message", [
    (0, ValueError, "nodes'\\] must be >= 1"),
    (-3, ValueError, "nodes'\\] must be >= 1"),
    (2.5, TypeError, "got a float; pass an int"),
    (np.float64(3.0), TypeError, "got a float; pass an int"),
    ([[1.0, 2.0], [3.0, 4.0]], ValueError, "array must be 1-D, got shape \\(2, 2\\)"),
    ([], ValueError, "array is empty"),
    ([1.0, np.nan], ValueError, "contains non-finite values"),
    ([1.0, np.inf], ValueError, "contains non-finite values"),
])
def test_nodes_that_are_not_valid_are_refused(nodes, error, message):
    with pytest.raises(error, match=message):
        place_nodes(AGES, config(nodes=nodes))


# -- the nodes from the edges -------------------------------------------------------------------------

def test_edges_that_are_given_are_resolved_into_nodes_that_are_one_more_than_them():
    nodes = place_nodes(AGES, config(edges=[1.0, 2.0, 3.0], scale="log"))
    assert nodes == pytest.approx([0.5, 1.5, 2.5, 3.5], abs=1e-12)


def test_a_number_of_edges_makes_equal_count_bins_of_which_the_nodes_are_the_centers():
    # K edges at the quantiles 1/(K+1) to K/(K+1) of uniform ages are uniform, so that the nodes are the middles of the bins
    ages = np.linspace(0.0, 1.0, 3001)
    assert place_nodes(ages, config(edges=2)) == pytest.approx([1 / 6, 1 / 2, 5 / 6], abs=1e-12)
    assert place_nodes(ages, config(edges=3)) == pytest.approx([1 / 8, 3 / 8, 5 / 8, 7 / 8], abs=1e-12)


def test_the_edges_of_a_linear_scale_may_start_at_zero():
    with_zero = place_nodes(AGES, config(edges=[0.0, 1.0, 2.0, 3.0], scale="linear"))
    without = place_nodes(AGES, config(edges=[1.0, 2.0, 3.0], scale="linear"))
    assert with_zero.tolist() == without.tolist() == [0.5, 1.5, 2.5, 3.5]


@pytest.mark.parametrize("scale, edges", [("log", [-np.inf, -1.0, 0.0, 1.0, np.inf]), ("log", [-1.0, 0.0, 1.0, np.inf]),
                                          ("log", [-np.inf, -1.0, 0.0, 1.0]),
                                          ("linear", [1.0, 2.0, 3.0, np.inf]), ("linear", [0.0, 1.0, 2.0, 3.0, np.inf])])
def test_the_edges_may_be_given_with_the_boundaries_of_the_domain(scale, edges):
    finite = [e for e in edges if np.isfinite(e) and not (scale == "linear" and e == 0.0)]
    with_boundaries = place_nodes(AGES, config(edges=edges, scale=scale))
    assert with_boundaries.tolist() == place_nodes(AGES, config(edges=finite, scale=scale)).tolist()


@pytest.mark.parametrize("scale, edges", [
    ("log", [1.0, np.inf, 2.0, 3.0]),             # infinite, and not at an end
    ("log", [np.inf, 1.0, 2.0, 3.0]),             # the upper boundary at the lower end
    ("log", [1.0, 2.0, 3.0, -np.inf]),            # the lower boundary at the upper end
    ("linear", [-np.inf, 1.0, 2.0, 3.0]),         # the boundary of the log scale, that the linear scale does not have
    ("linear", [-1.0, 1.0, 2.0, np.nan]),
    ("log", [np.nan, 1.0, 2.0, 3.0]),
], ids=["in the middle", "upper at the lower end", "lower at the upper end", "-inf in linear", "nan at the end",
        "nan at the start"])
def test_the_edges_that_are_not_finite_are_refused_unless_they_are_the_boundaries_at_their_ends(scale, edges):
    with pytest.raises(ValueError, match="contains non-finite values other than the domain boundaries"):
        place_nodes(AGES, config(edges=edges, scale=scale))


@pytest.mark.parametrize("scale, edges", [("log", [1.0, np.inf]), ("log", [-np.inf, 1.0, np.inf]),
                                          ("linear", [0.0, np.inf]), ("linear", [2.0, np.inf])])
def test_the_edges_that_are_left_when_the_boundaries_are_taken_out_must_be_two_at_least(scale, edges):
    with pytest.raises(ValueError, match="at least 2 internal edges"):
        place_nodes(AGES, config(edges=edges, scale=scale))


@pytest.mark.parametrize("scale", ["log", "linear"])
def test_the_edges_that_are_given_with_the_boundaries_must_still_increase(scale):
    with pytest.raises(ValueError, match="must be strictly increasing"):
        place_nodes(AGES, config(edges=[1.0, 3.0, 2.0, np.inf], scale=scale))


@pytest.mark.parametrize("edges, error, message", [
    (1, ValueError, "as an int must be >= 2"),
    (0, ValueError, "as an int must be >= 2"),
    (2.5, TypeError, "got a float; pass an int \\(edge count\\)"),
    ([[1.0, 2.0], [3.0, 4.0]], ValueError, "array must be 1-D, got shape \\(2, 2\\)"),
    ([], ValueError, "array is empty"),
    ([1.0, np.nan, 3.0], ValueError, "contains non-finite values"),
    ([1.0, 3.0, 2.0], ValueError, "must be strictly increasing"),
    ([1.0, 1.0, 2.0], ValueError, "must be strictly increasing"),
    ([1.0], ValueError, "at least 2 internal edges"),
])
def test_edges_that_are_not_valid_are_refused(edges, error, message):
    with pytest.raises(error, match=message):
        place_nodes(AGES, config(edges=edges, scale="log"))


def test_a_single_edge_that_is_left_after_the_boundary_is_taken_out_is_not_enough():
    with pytest.raises(ValueError, match="at least 2 internal edges"):
        place_nodes(AGES, config(edges=[0.0, 5.0], scale="linear"))


@pytest.mark.parametrize("scale, edges, expected", [
    ("log", [-np.inf, 1.0, 2.0, np.inf], [1.0, 2.0]),
    ("log", [-np.inf, 1.0, 2.0], [1.0, 2.0]),
    ("log", [1.0, 2.0, np.inf], [1.0, 2.0]),
    ("log", [0.0, 1.0, 2.0], [0.0, 1.0, 2.0]),                                  # zero is a boundary of a linear scale only
    ("linear", [0.0, 1.0, 2.0, np.inf], [1.0, 2.0]),
    ("linear", [-np.inf, 1.0, 2.0], [-np.inf, 1.0, 2.0]),                       # nor is minus infinity
    ("linear", [1.0, 2.0], [1.0, 2.0]),
    ("linear", [0.0, np.inf], []),
    ("anything else", [0.0, 1.0, np.inf], [0.0, 1.0, np.inf]),
])
def test_the_edges_that_are_the_boundaries_of_the_domain_of_the_scale_are_taken_out(scale, edges, expected):
    assert strip_boundary_edges(np.array(edges), scale).tolist() == expected


def test_each_edge_is_the_midpoint_of_the_two_nodes_that_it_is_between():
    edges = np.array([1.0, 2.5, 3.0, 4.5, 6.0, 6.5])
    nodes = edges_to_nodes(edges)
    assert nodes.shape == (7,)
    assert (nodes[:-1] + nodes[1:]) / 2 == pytest.approx(edges, abs=1e-12)


def test_the_first_node_is_one_half_spacing_before_the_first_edge():
    edges = np.array([4.0, 5.0, 9.0])
    assert edges_to_nodes(edges)[0] == 4.0 - 0.5 * (5.0 - 4.0)


@pytest.mark.parametrize("spacing", [0.5, 1.0, 3.0])
def test_uniform_edges_have_nodes_that_are_the_middles_between_them_and_beyond_the_ends(spacing):
    edges = 2.0 + spacing * np.arange(6)
    nodes = edges_to_nodes(edges)
    assert nodes == pytest.approx(2.0 - spacing / 2 + spacing * np.arange(7), abs=1e-12)
    assert (np.diff(nodes) > 0).all()


@pytest.mark.xfail(raises=AssertionError, reason=(
    "the edges give nodes that are in no order that the midpoints decide: the first node is closed as one half spacing "
    "before the first edge, and the others follow by n[k+1] = 2 e[k] - n[k], that alternates and grows with every edge that "
    "is not as far from the last as the one before: the nodes are not increasing, where __place_age_nodes says that it gives "
    "sorted nodes, and the partition of unity assumes it"))
def test_the_nodes_that_the_edges_give_are_increasing():
    nodes = edges_to_nodes(np.array([1.0, 10.0, 11.0]))
    assert (np.diff(nodes) > 0).all(), nodes


@pytest.mark.xfail(raises=AssertionError, reason=(
    "the same, for the edges at quantiles of ages that are not exactly uniform, from 6 or so edges up: with 9, about one in "
    "four of the samples of uniform ages gives nodes that are not increasing"))
def test_the_nodes_of_a_number_of_edges_at_quantiles_of_random_ages_are_increasing():
    ages = np.random.default_rng(2).uniform(size=500)
    nodes = place_nodes(ages, config(edges=9, scale="log"))
    assert (np.diff(nodes) > 0).all(), nodes


# -- the partition of unity ------------------------------------------------------------------------------

NODES = np.array([0.0, 1.0, 3.0, 4.0])                                           # not equally spaced
AGES_TO_WEIGHT = np.array([-1.0, 0.0, 0.25, 0.5, 1.0, 2.0, 2.9, 3.5, 4.0, 5.5])


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("width", [0.6, 1.0, 2.0])
def test_the_weights_of_a_particle_are_not_negative_and_sum_to_one_whatever_the_kind_and_the_width(kind, width):
    weights = partition_of_unity(AGES_TO_WEIGHT, NODES, config(kind=kind, width=width))
    assert weights.shape == (len(AGES_TO_WEIGHT), len(NODES))
    assert (weights >= 0.0).all() and weights.sum(axis=1) == pytest.approx(np.ones(len(AGES_TO_WEIGHT)), abs=1e-12)


@pytest.mark.parametrize("kind", KINDS)
def test_a_single_node_has_all_the_weight(kind):
    weights = partition_of_unity(AGES_TO_WEIGHT, np.array([2.0]), config(kind=kind))
    assert weights.shape == (len(AGES_TO_WEIGHT), 1) and (weights == 1.0).all()


def test_the_weights_of_a_hat_are_linear_between_two_nodes_whatever_their_spacing():
    ages = np.array([1.0, 1.5, 2.0, 2.5, 3.0])                                   # from the node at 1 to the node at 3
    weights = partition_of_unity(ages, NODES, config(kind="hat"))
    assert weights[:, 1] == pytest.approx([1.0, 0.75, 0.5, 0.25, 0.0], abs=1e-12)
    assert weights[:, 2] == pytest.approx([0.0, 0.25, 0.5, 0.75, 1.0], abs=1e-12)
    assert weights[:, [0, 3]].tolist() == [[0.0, 0.0]] * 5


def test_a_particle_is_covered_by_at_most_two_windows_of_a_hat_one_of_a_piecewise_constant_and_all_of_a_gaussian():
    ages = np.linspace(-1.0, 5.0, 61)
    hat = partition_of_unity(ages, NODES, config(kind="hat"))
    constant = partition_of_unity(ages, NODES, config(kind="piecewise_constant"))
    gaussian = partition_of_unity(ages, NODES, config(kind="gaussian"))
    assert ((hat > 0.0).sum(axis=1) <= 2).all() and ((hat > 0.0).sum(axis=1) == 2).any()
    assert ((constant > 0.0).sum(axis=1) == 1).all()
    assert (gaussian > 0.0).all()


def test_the_windows_of_a_piecewise_constant_are_the_cells_of_the_nodes_with_their_edges_at_the_middle_of_their_spacings():
    ages = np.array([-3.0, 0.2, 0.7, 1.4, 2.6, 3.7, 9.0])                        # the edges are at 0.5, 2 and 3.5
    weights = partition_of_unity(ages, NODES, config(kind="piecewise_constant"))
    assert weights.argmax(axis=1).tolist() == [0, 0, 1, 1, 2, 3, 3]


def test_a_particle_at_the_middle_of_two_nodes_is_given_to_the_nearest_and_the_first_of_two_that_are_as_near():
    weights = partition_of_unity(np.array([2.0]), NODES, config(kind="piecewise_constant"))      # as far from 1 as from 3
    assert weights[0].tolist() == [0.0, 1.0, 0.0, 0.0]


def test_a_gaussian_has_a_full_width_at_half_maximum_of_the_spacing_and_a_hat_is_zero_at_the_next_node():
    t = np.array([0.0, 0.5, -0.5, 1.0])
    _, gaussian = window_profile("gaussian", 1.0)
    _, hat = window_profile("hat", 1.0)
    _, constant = window_profile("piecewise_constant", 1.0)
    assert gaussian(t) == pytest.approx([1.0, 0.5, 0.5, 2.0 ** -4], abs=1e-12)
    assert hat(t) == pytest.approx([1.0, 0.5, 0.5, 0.0], abs=1e-12)
    assert constant(t).tolist() == [1.0, 0.0, 0.0, 0.0]                              # (the edge at 0.5 is in neither cell)


def test_a_wider_window_covers_more_nodes():
    ages = np.linspace(0.0, 4.0, 81)
    counts = [(partition_of_unity(ages, NODES, config(kind="hat", width=width)) > 1e-12).sum(axis=1).max()
              for width in (0.5, 1.0, 2.0, 4.0)]
    assert counts == sorted(counts) and counts[0] < counts[-1]


@pytest.mark.parametrize("kind", ["hat", "piecewise_constant"])
def test_particles_that_no_window_covers_are_given_to_the_nearest_node(kind):
    # beyond the nodes, and between the windows that are narrower than the spacing, the compact windows have no weight
    ages = np.array([-50.0, 2.0, 80.0]) if kind == "hat" else np.array([-50.0, 80.0])
    narrow = partition_of_unity(ages, NODES, config(kind=kind, width=0.2))
    expected = {"hat": [0, 1, 3], "piecewise_constant": [0, 3]}[kind]
    assert narrow.argmax(axis=1).tolist() == expected and narrow.max(axis=1).tolist() == [1.0] * len(ages)


def test_the_scale_of_a_node_is_the_distance_to_its_neighbor_on_the_side_of_the_age_and_a_boundary_node_reuses_its_only_one():
    # The spacings at the two ends are not the same here (1 and 3), and a gaussian has weight for the particles beyond them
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
    assert partition_of_unity(ages, nodes, config(kind="gaussian", width=width)) == pytest.approx(expected, abs=1e-12)


def test_the_weights_follow_the_order_of_the_ages_that_need_not_be_sorted():
    ages = np.array([3.5, 0.2, 2.0, -1.0])
    unsorted = partition_of_unity(ages, NODES, config(kind="gaussian"))
    for i, age in enumerate(ages):
        alone = partition_of_unity(np.array([age]), NODES, config(kind="gaussian"))
        assert unsorted[i] == pytest.approx(alone[0], abs=1e-12)


def test_a_kind_that_is_a_function_is_the_profile_of_the_window_and_its_rows_are_normalized():
    hat = lambda t: np.maximum(0.0, 1.0 - np.abs(t))
    assert partition_of_unity(AGES_TO_WEIGHT, NODES, config(kind=hat)) == pytest.approx(
        partition_of_unity(AGES_TO_WEIGHT, NODES, config(kind="hat")), abs=1e-12)
    # (the scale of the weights does not matter)
    doubled = partition_of_unity(AGES_TO_WEIGHT, NODES, config(kind=lambda t: 5.0 * hat(t)))
    assert doubled == pytest.approx(partition_of_unity(AGES_TO_WEIGHT, NODES, config(kind="hat")), abs=1e-12)


def test_the_profile_of_a_function_is_returned_as_it_is_with_the_width():
    profile = lambda t: t
    assert window_profile(profile, 1.5) == (1.5, profile)


def test_a_kind_of_window_that_is_not_known_is_refused():
    with pytest.raises(ValueError, match="Unknown age_window\\['kind'\\] = 'triangle'"):
        window_profile("triangle", 1.0)


if __name__ == '__main__':
    pass
