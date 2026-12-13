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
particles: the validation of their configuration, and the bins of age that a configuration resolves into, from a number of
nodes, from explicit nodes, from a number of edges or from explicit edges (the weights that the ages have for the windows of
the bins are those of the tests of the windows). They need nothing but NumPy, and are written from what the documentation of
the driver says: a number of nodes is placed at quantiles, the edge between two bins is at the middle of their nodes, the node
of a bin that comes from edges is at its middle, and so on.
"""
import numpy as np
import pytest

from ..ananke.KernelsDriver import KernelsDriver

parse_age_window = KernelsDriver._parse_age_window
parse_structures = KernelsDriver._parse_structures
age_bins = KernelsDriver._KernelsDriver__age_bins
strip_boundary_edges = KernelsDriver._KernelsDriver__strip_boundary_edges


def place_nodes(ages, age_window):
    return age_bins(ages, age_window).nodes


def config(**age_window):
    return parse_age_window(age_window)


# -- the validation of the configuration -------------------------------------------------------------

def test_without_a_configuration_the_age_window_is_a_single_window_with_the_defaults():
    expected = {"nodes": 1, "kind": "piecewise_constant", "epsilon": 0.0, "width": 1.0, "reach": 1.0, "scale": "log"}
    assert parse_age_window(None) == expected and parse_age_window({}) == expected


def test_the_keys_that_are_given_are_kept_and_the_others_take_their_defaults():
    parsed = config(nodes=4, kind="hat", scale="linear")
    assert parsed == {"nodes": 4, "kind": "hat", "epsilon": 0.0, "width": 1.0, "reach": 1.0, "scale": "linear"}


def test_the_epsilon_the_width_and_the_reach_are_numbers_of_the_kind_float():
    parsed = config(epsilon=1, width=2, reach=1)
    assert parsed["epsilon"] == 1.0 and isinstance(parsed["epsilon"], float)
    assert parsed["width"] == 2.0 and isinstance(parsed["width"], float)
    assert parsed["reach"] == 1.0 and isinstance(parsed["reach"], float)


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
    ({"reach": 0.0}, ValueError, "reach'\\] must be > 0 and <= 1"),
    ({"reach": -0.5}, ValueError, "reach'\\] must be > 0 and <= 1"),
    ({"reach": 1.5}, ValueError, "reach'\\] must be > 0 and <= 1"),
    ({"reach": float("nan")}, ValueError, "reach'\\] must be > 0 and <= 1"),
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


# -- the bins ----------------------------------------------------------------------------------------------------------

def test_the_bins_of_edges_keep_the_edges_as_they_were_given_and_have_a_node_in_the_middle_of_each():
    bins = age_bins(AGES, config(edges=[1.0, 2.5, 3.0], scale="log"))
    assert bins.edges.tolist() == [1.0, 2.5, 3.0] and bins.nodes.tolist() == [0.25, 1.75, 2.75, 3.25]


def test_the_bins_of_edges_that_come_with_the_boundaries_of_the_domain_do_not_have_them_as_edges():
    bins = age_bins(AGES, config(edges=[-np.inf, 1.0, 2.0, 4.0, np.inf], scale="log"))
    assert bins.edges.tolist() == [1.0, 2.0, 4.0] and bins.size == 4


@pytest.mark.parametrize("spec", [[0.0, 1.0, 3.0, 4.0], 4, np.int64(4)])
def test_the_bins_of_nodes_have_their_edges_at_the_middle_of_the_nodes(spec):
    ages = np.array([0.0, 1.0, 3.0, 4.0])                    # (the nodes that a number of them gives, first to last)
    bins = age_bins(ages, config(nodes=spec))
    assert bins.size == 4 and bins.edges == pytest.approx(0.5 * (bins.nodes[:-1] + bins.nodes[1:]), abs=1e-12)


def test_a_single_node_is_a_single_bin_without_edges():
    bins = age_bins(AGES, config(nodes=1))
    assert bins.size == 1 and bins.edges.shape == (0,)


def test_a_number_of_edges_is_at_the_quantiles_of_the_ages_and_the_ones_that_collide_make_an_edge_once():
    ages = np.concatenate([np.zeros(50), np.linspace(1.0, 2.0, 50)])           # half of the ages are the same
    edges = age_bins(ages, config(edges=5, scale="log")).edges
    assert 2 <= len(edges) < 5 and (np.diff(edges) > 0).all() and edges[0] == 0.0


def test_a_number_of_edges_that_all_collide_leaves_too_few_edges_and_says_so():
    with pytest.raises(ValueError, match="at least 2 internal edges"):
        age_bins(np.full(100, 3.0), config(edges=4, scale="log"))


def test_the_nodes_of_a_number_of_edges_at_quantiles_of_random_ages_increase_and_are_each_in_its_bin():
    ages = np.random.default_rng(2).uniform(size=500)
    for edges in (3, 9, 25):
        bins = age_bins(ages, config(edges=edges, scale="log"))
        assert (np.diff(bins.nodes) > 0).all() and (bins.nodes[:-1] < bins.edges).all() and (bins.edges < bins.nodes[1:]).all()


def test_the_bins_of_edges_that_were_unlucky_for_the_relation_of_the_midpoints_are_the_bins_that_were_asked_for():
    bins = age_bins(AGES, config(edges=[1.0, 10.0, 11.0], scale="log"))
    assert bins.edges.tolist() == [1.0, 10.0, 11.0] and (np.diff(bins.nodes) > 0).all()
    assert bins.weights(np.array([0.5, 5.0, 10.5, 12.0]), "piecewise_constant").argmax(axis=1).tolist() == [0, 1, 2, 3]


# -- the documentation -------------------------------------------------------------------------------------------------

def test_the_documentation_says_what_the_field_is_and_does_not_name_a_catchall_that_is_not_there():
    documentation = KernelsDriver.__init__.__doc__
    assert "field : dict or None, optional" in documentation and "the catch-all" in documentation
    assert "smooth" not in documentation and "unstructured" not in documentation
    assert "catchall" not in documentation and "catchall" not in KernelsDriver._compute_kernels.__doc__


def test_the_documentation_gives_the_rule_of_the_windows_and_the_edge_that_belongs_to_the_bin_above():
    documentation = " ".join(KernelsDriver.__init__.__doc__.split())
    assert "scaled so that the profile is 1/2 at the two edges of the bin" in documentation
    assert "the node of each bin is the middle of its two edges" in documentation
    assert "The edge between two consecutive bins is at the middle of their two nodes" in documentation
    assert "0 as far beyond an edge as the narrower of the two bins at that edge is wide" in documentation
    assert "'reach' : float, default 1.0" in documentation


def test_the_example_of_the_age_windows_in_the_readme_is_what_the_driver_accepts_and_makes_the_bins_that_it_says():
    import pathlib
    import re
    from types import SimpleNamespace
    readme = (pathlib.Path(__file__).resolve().parents[2] / "README.md").read_text()
    section = readme.split("### Age windows")[1].split("\n### ")[0]
    code = re.search(r"```python\n(.*?)```", section, flags=re.S).group(1).replace("import ananke as an\n", "")
    called = {}
    namespace = {"an": SimpleNamespace(Ananke=lambda *args, **keywords: called.update(args=args, keywords=keywords)),
                 "particles": {}, "is_halo": np.arange(20) < 8, "survey_settings": {"sampling_factor": 1}}
    exec(code, namespace)                                                            # (the example, as a user would run it)
    assert called["args"] == ({}, "my_galaxy") and called["keywords"]["sampling_factor"] == 1
    k_params = called["keywords"]["k_params"]
    structures = parse_structures(k_params["structures"])                           # (what the driver makes of it)
    field = parse_age_window(k_params["field"])
    ages = np.linspace(8.0, 10.5, 40)
    halo_bins, field_bins = age_bins(ages, structures["halo"]["age_window"]), age_bins(ages, field)
    assert halo_bins.size == 3 and halo_bins.edges.tolist() == [9.5, 10.0]          # "three bins of age" for the halo
    assert field_bins.size == 4 and field_bins.edges.tolist() == [8.5, 9.5, 10.0]   # "four bins" for the rest
    assert field["kind"] == "hat" and structures["halo"]["age_window"]["kind"] == "piecewise_constant"


def test_the_figures_of_the_age_windows_are_all_in_the_notes_of_the_kernels_driver_and_in_no_other_part_of_its_docstring():
    import inspect
    import pathlib
    import re
    root = pathlib.Path(__file__).resolve().parents[2]
    parameters, notes = inspect.cleandoc(KernelsDriver.__init__.__doc__).split("\nNotes\n-----\n")
    shown = re.findall(r"^\.\. figure:: /_static/(age_windows_\w+\.svg)$", notes, flags=re.MULTILINE)
    figures = (root / "docs/source/_static").glob("age_windows_*.svg")
    assert sorted(shown) == sorted(path.name for path in figures)
    assert "figure::" not in parameters and not re.search(r"raw\.githubusercontent\.com", parameters)
    assert "The Notes show the windows that these keys make." in parameters


if __name__ == '__main__':
    pass
