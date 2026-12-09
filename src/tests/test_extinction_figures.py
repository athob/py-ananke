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
Tests of the figures of the extinction of the documentation (docs/source/_static/extinction_*.svg): they are drawn again from the
code that they show, by the script docs/make_extinction_figures.py, and have to be what is in the repository, so that what the
documentation shows is what the code does. When a change of the code makes these tests fail, the script has to be run again.
"""
import importlib.util
import pathlib
import re
import warnings
import xml.etree.ElementTree
from types import SimpleNamespace

import numpy as np
import pytest
from scipy import spatial

from ..ananke import _constants, _default_extinction_coeff, utils
from ..ananke.ExtinctionDriver import ExtinctionDriver

ROOT = pathlib.Path(__file__).resolve().parents[2]
STATIC = ROOT / "docs" / "source" / "_static"
NUMBER = r"-?\d+(?:\.\d+)?"

# what the script draws from, which is that of the package that is installed when the script is run, and here that of the tests
CODE = SimpleNamespace(
    Q_DUST=_constants.Q_DUST, TOTAL_TO_SELECTIVE=_constants.TOTAL_TO_SELECTIVE,
    universal_extinction_law=_default_extinction_coeff.universal_extinction_law,
    LinearLOSGridInterpolatorExtrapolator=utils.LinearLOSGridInterpolatorExtrapolator)


def load_generator():
    path = ROOT / "docs" / "make_extinction_figures.py"
    spec = importlib.util.spec_from_file_location("make_extinction_figures", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GENERATOR = load_generator()
GENERATED = GENERATOR.figures(CODE)


def committed(name):
    return (STATIC / name).read_text(encoding="utf-8")


def test_the_figures_that_the_script_draws_are_the_figures_of_the_documentation():
    assert sorted(GENERATED) == sorted(path.name for path in STATIC.glob("extinction_*.svg"))


@pytest.mark.parametrize("name", sorted(GENERATED))
def test_a_figure_of_the_repository_is_what_the_code_draws(name):
    drawn = GENERATED[name]
    # the same drawing to the rounding of the coordinates, that is one decimal
    again = f"{name} has to be drawn again: python docs/make_extinction_figures.py"
    assert re.sub(NUMBER, "#", committed(name)) == re.sub(NUMBER, "#", drawn), again
    differences = [abs(float(a) - float(b)) for a, b in zip(re.findall(NUMBER, committed(name)), re.findall(NUMBER, drawn))]
    assert max(differences) < 0.11, again


@pytest.mark.parametrize("name", sorted(GENERATED))
def test_a_figure_is_well_formed_and_says_what_it_shows(name):
    root = xml.etree.ElementTree.fromstring(committed(name))
    assert root.tag.endswith("svg") and root.get("role") == "img" and root.get("aria-labelledby") == "title desc"
    ids = {element.get("id"): "".join(element.itertext()) for element in root.iter() if element.get("id")}
    assert len(ids["title"]) > 20 and len(ids["desc"]) > 100


# -- the schematic ------------------------------------------------------------------------------------------

def test_the_schematic_gives_the_defaults_of_the_ratios_and_names_the_columns_that_the_driver_makes():
    svg = committed("extinction_chain.svg")
    assert f"default {_constants.Q_DUST!r}" in svg and f"default {_constants.TOTAL_TO_SELECTIVE!r}" in svg
    for column in (ExtinctionDriver._interp_col_dens, ExtinctionDriver._reddening, ExtinctionDriver._extinction_0,
                   ExtinctionDriver._extinction_template("<band>").replace("<", "&lt;").replace(">", "&gt;")):
        assert f">{column}</text>" in svg, column


def test_the_schematic_names_every_parameter_of_the_driver_but_the_server_of_the_map():
    words = set(re.findall(r"\w+", committed("extinction_chain.svg")))
    driver_parameters = set(re.findall(r"^\s+(\w+) : ", ExtinctionDriver.__init__.__doc__, flags=re.M)) - {"ananke"}
    assert len(driver_parameters) == 7
    assert driver_parameters - {"vizier_server"} <= words, driver_parameters - words
    assert "VizieR" not in committed("extinction_chain.svg")                  # (where the map comes from is not its business)


def nd_interpolator(points, values):
    """The interpolator of the package for particles, on points in the plane, which it takes when it does not extrapolate."""
    return utils.LinearNDInterpolatorLOSExtrapolator(points, values, extrapolator=False)


# -- the mesh of the particles ----------------------------------------------------------------------------

CASES = sorted(GENERATOR.PARTICLE_CASES)


@pytest.mark.parametrize("case", CASES)
def test_the_observer_is_a_corner_of_the_mesh_with_no_dust_and_the_star_inside_is_in_a_triangle_of_particles(case):
    mesh = GENERATOR.particles_mesh(case)
    assert (mesh.points[0] == 0).all() and mesh.corner_values[0] == 0.0
    assert 0 not in mesh.corners
    assert mesh.triangulation.find_simplex(mesh.inside) >= 0
    simplex = mesh.triangulation.simplices[mesh.triangulation.find_simplex(mesh.inside)]
    assert set(simplex) == set(mesh.corners)
    assert mesh.weights.sum() == pytest.approx(1.0) and mesh.inside == pytest.approx(mesh.weights @ mesh.points[mesh.corners])


def test_the_observer_is_among_the_particles_in_one_case_and_far_from_them_in_the_other():
    among = spatial.Delaunay(GENERATOR.toy_particles("inside")[0])
    far = spatial.Delaunay(GENERATOR.toy_particles("distant")[0])
    assert among.find_simplex([0.0, 0.0]) >= 0                              # (the observer is in the hull of the particles)
    assert far.find_simplex([0.0, 0.0]) == -1
    nearest = np.linalg.norm(GENERATOR.toy_particles("distant")[0], axis=1).min()
    spread = np.ptp(GENERATOR.toy_particles("distant")[0], axis=0).max()
    assert nearest > spread / 2                                             # (and farther from them than their own size)


@pytest.mark.parametrize("case", CASES)
def test_the_value_of_the_star_inside_is_that_of_the_interpolator_of_the_particles(case):
    mesh = GENERATOR.particles_mesh(case)
    # the interpolator of the package, on the points of the plane (which it takes without its extrapolation)
    interpolator = nd_interpolator(mesh.points, mesh.corner_values)
    assert interpolator(mesh.inside) == pytest.approx(mesh.inside_value, abs=1e-9)


@pytest.mark.parametrize("case", CASES)
def test_the_star_beyond_the_particles_takes_the_value_where_its_line_of_sight_leaves_the_mesh(case):
    mesh = GENERATOR.particles_mesh(case)
    assert mesh.triangulation.find_simplex(mesh.beyond) == -1
    direction = mesh.beyond / np.linalg.norm(mesh.beyond)
    assert mesh.exit_point == pytest.approx(np.linalg.norm(mesh.exit_point) * direction)
    assert 0 < np.linalg.norm(mesh.exit_point) < np.linalg.norm(mesh.beyond)
    just_inside = 0.999 * mesh.exit_point
    assert mesh.triangulation.find_simplex(just_inside) >= 0
    assert mesh.triangulation.find_simplex(1.001 * mesh.exit_point) == -1
    # the interpolation at the exit is that of the mesh just inside of it
    inside = nd_interpolator(mesh.points, mesh.corner_values)(just_inside)
    assert mesh.exit_value == pytest.approx(inside, abs=0.01 * max(mesh.corner_values))


def test_the_figure_of_the_particles_draws_every_edge_of_the_mesh_once_and_every_particle_of_the_two_cases():
    svg = committed("extinction_particles.svg")
    meshes = [GENERATOR.particles_mesh(case) for case in CASES]
    edges = sum(len({tuple(sorted((int(s[i]), int(s[(i + 1) % 3])))) for s in mesh.triangulation.simplices for i in range(3)})
                for mesh in meshes)
    assert len(re.findall(r'<line class="tri"', svg)) == edges
    particles = sum(len(mesh.positions) for mesh in meshes)
    assert len(re.findall(r'<circle class="s0" cx="[\d.]+" cy="[\d.]+" r="3"/>', svg)) == particles + 1   # (and the key)
    assert len(re.findall(r'<polygon class="observer"', svg)) == len(meshes) + 1                            # (and the key)
    assert len(re.findall(r'<circle class="dot"', svg)) == len(meshes) + 1                                  # (the exits, and the key)
    assert len(re.findall(r'<circle class="s1"', svg)) == 2 * len(meshes) + 1                               # (the stars, and the key)


def test_the_figure_of_the_particles_writes_no_value_of_the_mesh_but_the_zero_of_the_observer():
    svg = committed("extinction_particles.svg")
    labels = re.findall(r'<text class="ts ann"[^>]*>([^<]*)</text>', svg)
    assert labels == ["0"] * len(CASES)
    assert 'class="ghost"' not in svg and 'class="ring"' not in svg                     # (no shell, no particle left out)


# -- the mesh of the sightlines of a map -------------------------------------------------------------------

def test_the_star_inside_of_the_triangulation_of_the_sightlines_is_inside_and_the_other_is_not():
    triangulation, simplex, corners, weights = GENERATOR.toy_triangle()
    assert simplex >= 0 and weights.sum() == pytest.approx(1.0) and (weights > 0).all()
    assert triangulation.find_simplex(GENERATOR.TOY_STARS["outside"]) == -1


def last_bins(corners):
    return [(GENERATOR.toy_bins(c)[0][-1], GENERATOR.toy_bins(c)[1][-1]) for c in corners]


def test_the_star_inside_has_the_average_of_the_three_sightlines_of_its_triangle_weighted_by_its_position():
    _, _, corners, weights = GENERATOR.toy_triangle()
    profile = GENERATOR.toy_profiles(CODE, no_extrapolation=False)["inside"]
    for d in (0.3, GENERATOR.TOY_STAR_DISTANCE, 1.4):
        along = [np.interp(d, np.append(0.0, GENERATOR.toy_bins(c)[0]), np.append(0.0, GENERATOR.toy_bins(c)[1])) for c in corners]
        at = int(np.argmin(np.abs(GENERATOR.TOY_DISTANCES - d)))
        assert GENERATOR.TOY_DISTANCES[at] == pytest.approx(d)
        assert profile[at] == pytest.approx(weights @ along, abs=1e-9)
    assert profile[0] == 0.0                                                         # (no dust at the observer)


def test_by_default_a_star_inside_keeps_the_average_of_the_last_values_beyond_the_last_bins():
    _, _, corners, weights = GENERATOR.toy_triangle()
    profile = GENERATOR.toy_profiles(CODE, no_extrapolation=False)["inside"]
    distances, values = zip(*last_bins(corners))
    beyond = GENERATOR.TOY_DISTANCES > max(distances)
    assert beyond.any() and profile[beyond] == pytest.approx(weights @ np.array(values), abs=1e-9)


def test_by_default_a_star_outside_of_the_map_has_no_dust():
    assert (GENERATOR.toy_profiles(CODE, no_extrapolation=False)["outside"] == 0.0).all()


def test_with_no_extrapolation_a_star_inside_has_nan_beyond_the_nearest_last_bin_and_a_star_outside_has_nan():
    _, _, corners, _ = GENERATOR.toy_triangle()
    profiles = GENERATOR.toy_profiles(CODE, no_extrapolation=True)
    nearest = min(d for d, _ in last_bins(corners))
    finite = np.isfinite(profiles["inside"])
    step = GENERATOR.TOY_DISTANCES[1]
    # (a star at exactly the last bin can be a rounding beyond it, so that the last distance with a value is that or the one before)
    assert nearest - step - 1e-9 <= GENERATOR.TOY_DISTANCES[finite].max() <= nearest + 1e-9
    assert finite[GENERATOR.TOY_DISTANCES < nearest - 1e-6].all() and not finite[GENERATOR.TOY_DISTANCES > nearest + 1e-6].any()
    assert np.isnan(profiles["outside"][1:]).all() and profiles["outside"][0] == 0.0       # (there is no dust at the observer)
    default = GENERATOR.toy_profiles(CODE, no_extrapolation=False)["inside"]
    assert profiles["inside"][finite] == pytest.approx(default[finite], abs=1e-12)    # (where it has values, those of the default)


def test_the_sightlines_of_the_toy_map_do_not_all_stop_at_the_same_distance_so_that_the_figure_shows_what_it_says():
    _, _, corners, _ = GENERATOR.toy_triangle()
    assert len({d for d, _ in last_bins(corners)}) == 3


def test_the_figure_of_the_sightlines_draws_the_three_profiles_and_the_two_stars():
    svg = committed("extinction_sightlines.svg")
    assert len(re.findall(r'<polyline class="thin b\d"', svg)) == 3
    assert len(re.findall(r'<polyline class="query"', svg)) == 1 and len(re.findall(r'<polyline class="query b3"', svg)) == 1
    triangulation, _, _, _ = GENERATOR.toy_triangle()
    assert len(re.findall(r'<line class="tri"', svg)) == len(
        {tuple(sorted((int(s[i]), int(s[(i + 1) % 3])))) for s in triangulation.simplices for i in range(3)})


# -- the universal law --------------------------------------------------------------------------------------

def test_the_figure_of_the_universal_law_has_the_two_laws_and_the_two_ranges_of_nan():
    svg = committed("extinction_universal_law.svg")
    assert len(re.findall(r'<polyline class="fin b\d"', svg)) == 2                    # (the optical and near-infrared laws)
    assert svg.count('<rect class="out"') == 3                                         # (the two ranges of nan, and the key)


def test_the_universal_law_that_the_figure_draws_is_known_from_0_3_to_3_33_micron_and_not_outside():
    wavelengths = np.array([0.3, 1.0, 3.33])
    assert np.isfinite(CODE.universal_extinction_law(wavelengths)).all()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        assert np.isnan(CODE.universal_extinction_law(np.array([0.29, 3.34]))).all()


if __name__ == '__main__':
    pass
