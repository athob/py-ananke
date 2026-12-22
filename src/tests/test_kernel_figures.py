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
Tests of the figure of the kernels of the documentation (docs/source/_static/kernels_*.svg): it is drawn again from the code that
it shows, by the script docs/make_kernel_figures.py, and has to be what is in the repository, so that what the documentation
shows is what the code does. When a change of the code makes these tests fail, the script has to be run again.
"""
import importlib.util
import pathlib
import re
import xml.etree.ElementTree

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
STATIC = ROOT / "docs" / "source" / "_static"
NUMBER = r"-?\d+(?:\.\d+)?"


def load_generator():
    path = ROOT / "docs" / "make_kernel_figures.py"
    spec = importlib.util.spec_from_file_location("make_kernel_figures", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# what the script draws from, which is that of the package that is installed when the script is run, and here that of the tests
MODULE = importlib.import_module("..ananke.KernelsDriver", __package__)
GENERATOR = load_generator()
CODE = GENERATOR.load_code(MODULE)
GENERATED = GENERATOR.figures(CODE)


def committed(name):
    return (STATIC / name).read_text(encoding="utf-8")


def test_the_figures_that_the_script_draws_are_the_figures_of_the_documentation():
    assert sorted(GENERATED) == sorted(path.name for path in STATIC.glob("kernels_*.svg"))


@pytest.mark.parametrize("name", sorted(GENERATED))
def test_a_figure_of_the_repository_is_what_the_code_draws(name):
    drawn = GENERATED[name]
    # the same drawing to the rounding of the coordinates, that is one decimal
    again = f"{name} has to be drawn again: python docs/make_kernel_figures.py"
    assert re.sub(NUMBER, "#", committed(name)) == re.sub(NUMBER, "#", drawn), again
    differences = [abs(float(a) - float(b)) for a, b in zip(re.findall(NUMBER, committed(name)), re.findall(NUMBER, drawn))]
    assert max(differences) < 0.11, again


@pytest.mark.parametrize("name", sorted(GENERATED))
def test_a_figure_is_well_formed_and_says_what_it_shows(name):
    root = xml.etree.ElementTree.fromstring(committed(name))
    assert root.tag.endswith("svg") and root.get("role") == "img" and root.get("aria-labelledby") == "title desc"
    assert root.get("width") is None and root.get("height") is None          # (it takes the width of what it is shown in)
    ids = {element.get("id"): "".join(element.itertext()) for element in root.iter() if element.get("id")}
    assert len(ids["title"]) > 20 and len(ids["desc"]) > 100


# -- what the toy particle is given and what the kernel is ---------------------------------------------------

def toy_kernel():
    return CODE.kernel(*GENERATOR.toy_densities())


def test_the_toy_densities_are_those_of_the_balls_and_the_factor_of_the_figure():
    rho_position, rho_velocity, rho_both = GENERATOR.toy_densities()
    mass = GENERATOR.MASS
    assert 4 / 3 * np.pi * GENERATOR.BALL_POSITION ** 3 * rho_position == pytest.approx(mass)
    assert 4 / 3 * np.pi * GENERATOR.BALL_VELOCITY ** 3 * rho_velocity == pytest.approx(mass)
    assert (np.pi ** 3 / 6 * (GENERATOR.FACTOR * GENERATOR.BALL_POSITION) ** 3
            * (GENERATOR.FACTOR * GENERATOR.BALL_VELOCITY) ** 3 * rho_both) == pytest.approx(mass)


def test_the_estimator_makes_of_the_toy_densities_the_two_balls_scaled_by_one_factor():
    k_position, k_velocity = toy_kernel()
    assert k_position == pytest.approx(GENERATOR.FACTOR * GENERATOR.BALL_POSITION)
    assert k_velocity == pytest.approx(GENERATOR.FACTOR * GENERATOR.BALL_VELOCITY)


def test_the_volume_of_the_kernel_of_the_toy_particle_holds_its_mass_at_the_density_of_both():
    k_position, k_velocity = toy_kernel()
    _, _, rho_both = GENERATOR.toy_densities()
    assert rho_both * np.pi ** 3 / 6 * k_position ** 3 * k_velocity ** 3 == pytest.approx(GENERATOR.MASS)


def test_the_toy_densities_make_the_kernel_smaller_than_the_balls_so_that_the_figure_draws_it_inside_of_them():
    k_position, k_velocity = toy_kernel()
    assert k_position < GENERATOR.BALL_POSITION and k_velocity < GENERATOR.BALL_VELOCITY


# -- what the figure draws --------------------------------------------------------------------------------------

def shapes(svg, tag, classes):
    return [element for element in xml.etree.ElementTree.fromstring(svg).iter() if element.tag.endswith(tag)
            and element.get("class") == classes]


def sentences(svg):
    """The texts of the figure, as they read: what is a subscript or a superscript of a formula follows ``_`` or ``^``."""
    def read(element):
        classes = (element.get("class") or "").split()
        mark = "_" if "sub" in classes else "^" if "sup" in classes else ""
        return mark + (element.text or "") + "".join(read(child) + (child.tail or "") for child in element)
    return ["".join(read(text)) for text in xml.etree.ElementTree.fromstring(svg).iter() if text.tag.endswith("}text")]


def test_the_figure_writes_the_sizes_that_the_estimator_makes_and_the_radii_of_the_balls():
    k_position, k_velocity = toy_kernel()
    factor = k_position / GENERATOR.BALL_POSITION
    written = sentences(committed("kernels_estimation.svg"))
    for sentence in (f"k_x = {k_position:.1f} kpc", f"k_v = {k_velocity:.1f} km/s", f"the two radii times one factor f = {factor:.1f},",
                     f"r_x = {GENERATOR.BALL_POSITION:.1f} kpc", f"r_v = {GENERATOR.BALL_VELOCITY:.1f} km/s",
                     "^3/6 k_x^3 k_v^3, holds m at the"):
        assert any(sentence in line for line in written), sentence


def test_the_axes_of_the_third_panel_are_a_position_and_a_velocity_labeled_with_the_same_letter_as_their_components():
    written = sentences(committed("kernels_estimation.svg"))
    assert "p_x" in written and "v_x" in written and "x" not in written


def test_the_figure_gives_the_formulas_as_formulas_and_the_mass_as_the_present_day_mass_of_the_particle():
    svg = committed("kernels_estimation.svg")
    assert "$" not in svg and svg.count('class="mt"') >= 10
    present_day = [line for line in sentences(svg) if "mass" in line]
    assert len(present_day) == 2 and all("present-day mass m of the particle" in line for line in present_day)
    # (a formula is in italics where it is a letter, and a subscript is a smaller letter that is lower than the line)
    assert re.search(r'<tspan class="mi">k</tspan><tspan dy="3" class="mi sub" font-size="75%">x</tspan>', svg)


def test_the_panels_are_joined_by_a_circled_plus_for_the_mix_of_the_two_spaces_and_by_a_double_arrow_for_the_process():
    svg = committed("kernels_estimation.svg")
    assert not shapes(svg, "line", "arr")                        # (the lines with the arrow head of the other figures)
    root = xml.etree.ElementTree.fromstring(svg)
    signs = [text for text in root.iter() if text.tag.endswith("}text") and "sign" in (text.get("class") or "").split()]
    assert [sign.text for sign in signs] == ["\u2295", "\u21d2"] == list(GENERATOR.SIGNS)
    panels = sorted((float(rect.get("x")), float(rect.get("x")) + float(rect.get("width"))) for rect in shapes(svg, "rect", "ghost"))
    assert len(panels) == 3
    for sign, (_, edge), (next_edge, _) in zip(signs, panels, panels[1:]):
        # in the middle of the space between the two panels that it is between, and of the height of their middle
        assert sign.get("text-anchor") == "middle"
        assert float(sign.get("x")) == pytest.approx((edge + next_edge) / 2, abs=0.06)
        assert float(sign.get("y")) - GENERATOR.SIGN_DROP == pytest.approx(141, abs=0.06)
    # (and that middle is that of the panels: they are as high as the plus and the arrow are centered on)
    assert all(float(rect.get("y")) + float(rect.get("height")) / 2 == pytest.approx(141, abs=0.06)
               for rect in shapes(svg, "rect", "ghost"))


def test_the_figure_draws_the_balls_and_the_kernel_to_the_scales_of_its_panels():
    svg = committed("kernels_estimation.svg")
    k_position, k_velocity = toy_kernel()
    x, v = GENERATOR.PIXELS_PER_KPC, GENERATOR.PIXELS_PER_KMS
    circles = sorted(float(circle.get("r")) for circle in shapes(svg, "circle", "ring"))
    assert circles == pytest.approx(sorted([GENERATOR.BALL_POSITION * x, GENERATOR.BALL_VELOCITY * v]), abs=0.06)
    (ball,), (kernel,) = shapes(svg, "ellipse", "ring"), shapes(svg, "ellipse", "fin b0")
    assert (float(ball.get("rx")), float(ball.get("ry"))) == pytest.approx((GENERATOR.BALL_POSITION * x, GENERATOR.BALL_VELOCITY * v), abs=0.06)
    assert (float(kernel.get("rx")), float(kernel.get("ry"))) == pytest.approx((k_position * x, k_velocity * v), abs=0.06)
    # the kernel is inside of the ball that it is the scaling of, and has its shape
    assert float(kernel.get("rx")) < float(ball.get("rx")) and float(kernel.get("ry")) < float(ball.get("ry"))
    assert float(kernel.get("rx")) / float(ball.get("rx")) == pytest.approx(float(kernel.get("ry")) / float(ball.get("ry")), abs=0.01)


def test_the_figure_draws_the_neighbors_of_the_particle_in_the_two_spaces_and_the_particle_in_the_three_panels():
    svg = committed("kernels_estimation.svg")
    assert len(shapes(svg, "circle", "dot")) == 2 * 13
    assert len(shapes(svg, "circle", "s0")) == 3


# -- the README ------------------------------------------------------------------------------------------------------------------------

def kernels_of_the_readme():
    return (ROOT / "README.md").read_text(encoding="utf-8").split("\n### Kernels\n")[1].split("\n### ")[0]


def github_anchor(heading):
    """The anchor that GitHub makes of a heading: lower case, the punctuation dropped, the spaces as hyphens."""
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", heading.lower()))


def test_the_kernels_subsection_sends_to_the_under_the_hood_section_of_the_readme_of_enbid_once_and_in_the_paragraph_of_the_three_runs():
    section = kernels_of_the_readme()
    links = re.findall(r"\[([^\]]+)\]\((https://github\.com/athob/py-EnBiD-ananke[^)]*)\)", section)
    assert links == [("What's under the hood", "https://github.com/athob/py-EnBiD-ananke#" + github_anchor("What's under the hood"))]
    assert links[0][1].endswith("#whats-under-the-hood")
    paragraph = section.split("\n\n")[0]
    assert paragraph.count("`py-EnBiD-ananke`") == 1 and "(64 by default). How EnBiD turns those neighbors into a density is told in the [" in paragraph
    assert paragraph.index("is told in the [") < paragraph.index("The first run, on the positions")          # (before the three runs are told)
    assert "section of the `py-EnBiD-ananke` README." in paragraph and section.count("py-EnBiD-ananke") == 2          # (the name in the sentence and in the link)


def test_the_section_that_the_link_names_is_the_one_of_enbid_if_the_submodule_has_it():
    readme = ROOT / "py-EnBiD-ananke" / "README.md"
    if not readme.is_file() or "\n## What's under the hood\n" not in readme.read_text(encoding="utf-8"):
        pytest.skip("the py-EnBiD-ananke of this checkout is at a commit before its section (it comes with the next release of EnBiD)")
    assert "\n## What's under the hood\n" in readme.read_text(encoding="utf-8")

