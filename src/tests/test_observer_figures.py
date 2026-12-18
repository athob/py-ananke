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
Tests of the figure of the observer and the frames of the documentation (docs/source/_static/observer_frames.svg), and of what the
subsection "Observer and frames" of the README says of the observer, the shell of distances, the frames of the coordinates and the
random numbers. The figure is drawn again by the script docs/make_observer_figures.py from the code of the package (the default
observer and shell, the names of the columns of the catalogue, the conversion to Galactic coordinates), and it has to be what is in
the repository, and to show what the code says; the README is held to the same code. When a change of the code makes these tests
fail, the script has to be run again.
"""
import importlib
import importlib.util
import pathlib
import re
import xml.etree.ElementTree

import numpy as np
import pytest
from scipy.optimize import linear_sum_assignment

ROOT = pathlib.Path(__file__).resolve().parents[2]
STATIC = ROOT / "docs" / "source" / "_static"
NUMBER = r"-?\d+(?:\.\d+)?"
NAME = "observer_frames.svg"


def load_generator():
    path = ROOT / "docs" / "make_observer_figures.py"
    spec = importlib.util.spec_from_file_location("make_observer_figures_of_the_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# what the script draws from, which is the package that is installed when the script is run, and here the tree that is tested
ANANKE = importlib.import_module("..ananke.Ananke", __package__)
OBSERVER = importlib.import_module("..ananke.Observer", __package__)
UNIVERSE = importlib.import_module("..ananke.Universe", __package__)
GENERATOR = load_generator()
CODE = GENERATOR.load_code(ANANKE, OBSERVER, UNIVERSE)
GENERATED = GENERATOR.figures(CODE)


BOTTOM = GENERATOR.ROW_Y[1] + GENERATOR.VIEW_HEIGHT          # (the ordinate under which the legend is)


def committed():
    return (STATIC / NAME).read_text(encoding="utf-8")


def elements(svg, tag, classes):
    return [element for element in xml.etree.ElementTree.fromstring(svg).iter() if element.tag.endswith(tag)
            and element.get("class") == classes]


def sentences(svg):
    return ["".join(text.itertext()) for text in xml.etree.ElementTree.fromstring(svg).iter() if text.tag.endswith("}text")]


def center(circle):
    return float(circle.get("cx")), float(circle.get("cy"))


def in_first_panel(circle):
    x, y = center(circle)
    return 20 < x < 210 and 56 < y < 226


def test_the_script_draws_the_figure_of_the_observer_and_it_is_what_the_repository_has():
    assert sorted(GENERATED) == [NAME]
    again = f"{NAME} has to be drawn again: python docs/make_observer_figures.py"
    drawn = GENERATED[NAME]
    assert re.sub(NUMBER, "#", committed()) == re.sub(NUMBER, "#", drawn), again
    differences = [abs(float(a) - float(b)) for a, b in zip(re.findall(NUMBER, committed()), re.findall(NUMBER, drawn))]
    assert max(differences) < 0.11, again


def test_the_figure_is_well_formed_and_says_what_it_shows():
    root = xml.etree.ElementTree.fromstring(committed())
    assert root.tag.endswith("svg") and root.get("role") == "img" and root.get("aria-labelledby") == "title desc"
    assert root.get("width") is None and root.get("height") is None          # (it takes the width of what it is shown in)
    ids = {element.get("id"): "".join(element.itertext()) for element in root.iter() if element.get("id")}
    assert len(ids["title"]) > 20 and len(ids["desc"]) > 100
    assert "$" not in committed()
    written = sentences(committed())
    # the panels are not numbered, and are the input frame, the output frame and the columns
    assert [w for w in written if w.startswith(("Your", "The output", "The catalogue"))] == ["Your input frame", "The output frame", "The catalogue columns"]
    assert not any(re.match(r"\d\. ", w) for w in written)
    assert "inside the galaxy" in written and "far from the galaxy" in written


# -- the two frames, for the two situations of the observer ----------------------------------------------------------------

DATA = GENERATOR.population()


def view(situation, output):
    """The origin of a view in the figure, its scale, and the observer of its situation."""
    row = GENERATOR.SITUATIONS.index(situation)
    x0, y0 = (GENERATOR.OUTPUT_X if output else GENERATOR.INPUT_X), GENERATOR.ROW_Y[row]
    ox, oy = situation["output_origin" if output else "input_origin"]
    return (x0 + ox, y0 + oy), situation["scale"], GENERATOR.observer_position(CODE, situation)


def inside(circle, situation, output):
    row = GENERATOR.SITUATIONS.index(situation)
    x0, y0 = (GENERATOR.OUTPUT_X if output else GENERATOR.INPUT_X), GENERATOR.ROW_Y[row]
    x, y = center(circle)
    return x0 < x < x0 + GENERATOR.VIEW_WIDTH and y0 < y < y0 + GENERATOR.VIEW_HEIGHT


def circles(classes, situation, output):
    return [circle for circle in elements(committed(), "circle", classes) if inside(circle, situation, output)]


def same_points(drawn, expected, tolerance):
    """Whether two lists of points are the same points, to the tolerance, in any order, each matched once."""
    drawn, expected = np.array(drawn, dtype=float), np.array(expected, dtype=float)
    if drawn.shape != expected.shape:
        return False
    distances = np.hypot(*(drawn[:, None, :] - expected[None, :, :]).transpose(2, 0, 1))
    rows, columns = linear_sum_assignment(distances)          # (the best way to match each drawn point to one expected point)
    return bool(distances[rows, columns].max() <= tolerance)


def test_the_figure_is_a_frame_of_two_columns_and_two_rows_and_the_panel_of_the_columns():
    rects = [(float(r.get("x")), float(r.get("y")), float(r.get("width"))) for r in elements(committed(), "rect", "ghost")]
    views = sorted(r for r in rects if r[2] == GENERATOR.VIEW_WIDTH)
    assert views == sorted((x, y, GENERATOR.VIEW_WIDTH) for x in (GENERATOR.INPUT_X, GENERATOR.OUTPUT_X) for y in GENERATOR.ROW_Y)
    assert len(rects) == 5
    signs = [t for t in xml.etree.ElementTree.fromstring(committed()).iter() if t.tag.endswith("}text") and "sign" in (t.get("class") or "").split()]
    assert [sign.text for sign in signs] == ["\u21d2", "\u21d2"]                  # (the shift from the input to the output: a double arrow)
    middle = (GENERATOR.INPUT_X + GENERATOR.VIEW_WIDTH + GENERATOR.OUTPUT_X) / 2
    assert all(float(sign.get("x")) == pytest.approx(middle, abs=0.06) for sign in signs)


def test_the_observer_is_where_the_package_puts_it_by_default_in_the_first_situation_and_far_in_the_second():
    default = CODE.Observer._default_position
    assert default[0] < 0 and abs(default[1]) < 1e-6, "the default observer is on the negative x axis"
    first, second = GENERATOR.SITUATIONS
    assert GENERATOR.observer_position(CODE, first) == pytest.approx(tuple(default[:2]))
    for situation in GENERATOR.SITUATIONS:
        origin, scale, observer = view(situation, False)
        (circle,) = circles("observer", situation, False)
        assert center(circle) == pytest.approx((origin[0] + scale * observer[0], origin[1] - scale * observer[1]), abs=0.06)
        # in the output frame the observer is the origin of the view
        origin, scale, _ = view(situation, True)
        (circle,) = circles("observer", situation, True)
        assert center(circle) == pytest.approx(origin, abs=0.06)
    # the second is far from the galaxy, whose particles are a disc: at more than two radii of it, and its shell is around the galaxy
    far = np.hypot(*GENERATOR.observer_position(CODE, second))
    assert far > 2 * GENERATOR.DISC and second["shell"][0] < far < second["shell"][1]
    assert np.hypot(*GENERATOR.observer_position(CODE, first)) < GENERATOR.DISC


def test_the_velocity_of_the_observer_is_the_arrow_that_leaves_it_in_the_input_views_only():
    svg = committed()
    arrows = [line for line in elements(svg, "line", "arr") if float(line.get("x1")) < GENERATOR.INPUT_X + GENERATOR.VIEW_WIDTH and float(line.get("y1")) < BOTTOM]
    assert len(arrows) == 2
    velocity = CODE.Observer._default_velocity
    for arrow, situation in zip(sorted(arrows, key=lambda a: float(a.get("y1"))), GENERATOR.SITUATIONS):
        (circle,) = circles("observer", situation, False)
        assert (float(arrow.get("x1")), float(arrow.get("y1"))) == pytest.approx(center(circle), abs=0.06)
        dx, dy = float(arrow.get("x2")) - float(arrow.get("x1")), float(arrow.get("y1")) - float(arrow.get("y2"))
        assert (dx, dy) == pytest.approx(tuple(velocity[:2] * GENERATOR.PIXELS_PER_KMS), abs=0.06)


def test_the_shell_is_two_rings_around_the_observer_in_both_frames():
    for situation in GENERATOR.SITUATIONS:
        for output in (False, True):
            origin, scale, observer = view(situation, output)
            (observer_circle,) = circles("observer", situation, output)
            rings = [ring for ring in elements(committed(), "circle", "ring") if inside(ring, situation, output)]
            assert sorted(float(ring.get("r")) / scale for ring in rings) == pytest.approx(list(situation["shell"]), abs=0.02)
            assert all(center(ring) == pytest.approx(center(observer_circle), abs=0.06) for ring in rings)


def test_the_input_frame_has_the_particles_and_the_origin_of_the_frame():
    assert len(DATA["particles"]) == GENERATOR.PARTICLES
    for situation in GENERATOR.SITUATIONS:
        origin, scale, _ = view(situation, False)
        drawn = [((x - origin[0]) / scale, (origin[1] - y) / scale) for x, y in map(center, circles(f"s{GENERATOR.PARTICLE_COLOR}", situation, False))]
        assert len(drawn) == GENERATOR.PARTICLES
        assert same_points(drawn, DATA["particles"], 0.08 / scale * 5)
    # (the origin is a cross: two lines in each input view)
    crosses = [line for line in elements(committed(), "line", "query") if float(line.get("x1")) < GENERATOR.INPUT_X + GENERATOR.VIEW_WIDTH and float(line.get("y1")) < BOTTOM]
    assert len(crosses) == 4


def test_the_output_frame_has_the_stars_of_the_shell_as_they_are_in_the_input_frame_shifted_by_the_observer():
    for situation in GENERATOR.SITUATIONS:
        origin, scale, observer = view(situation, True)
        low, high = situation["shell"]
        drawn = [((x - origin[0]) / scale, (origin[1] - y) / scale) for x, y in map(center, circles(f"s{GENERATOR.STAR_COLOR}", situation, True))]
        expected = [(star[0] - observer[0], star[1] - observer[1]) for star in DATA["stars"]
                    if low <= np.hypot(star[0] - observer[0], star[1] - observer[1]) <= high]
        assert drawn and same_points(drawn, expected, 0.08 / scale * 5)
        assert len(drawn) < len(DATA["stars"])                     # (the shell leaves stars out)
        assert all(low - 0.12 <= np.hypot(*star) <= high + 0.12 for star in drawn)
    # the stars come from the particles and are not drawn in the input frame, where only particles are
    assert len(DATA["stars"]) == GENERATOR.PARTICLES * GENERATOR.STARS_OF_EACH
    assert all(not circles(f"s{GENERATOR.STAR_COLOR}", situation, False) for situation in GENERATOR.SITUATIONS)
    assert all(not circles(f"s{GENERATOR.PARTICLE_COLOR}", situation, True) for situation in GENERATOR.SITUATIONS)
    for index, star in enumerate(DATA["stars"]):                    # (each star is within the size of the kernel of its particle)
        particle = DATA["particles"][index // GENERATOR.STARS_OF_EACH]
        assert np.hypot(star[0] - particle[0], star[1] - particle[1]) <= GENERATOR.KERNEL + 1e-9


def test_the_axes_of_the_input_frame_are_x_and_y_and_those_of_the_output_frame_are_the_columns_px_and_py():
    root = xml.etree.ElementTree.fromstring(committed())
    labels = {}
    for text in root.iter():
        if text.tag.endswith("}text") and "ts ann" == text.get("class"):
            labels.setdefault("".join(text.itertext()), []).append(text)
    assert len(labels["x"]) == len(labels["y"]) == len(labels["px"]) == len(labels["py"]) == len(GENERATOR.SITUATIONS)
    # (p_x and p_y are formulas, with a subscript, as the p_x of the figure of the kernels)
    assert all(any("sub" in (tspan.get("class") or "") for tspan in label.iter()) for label in labels["px"] + labels["py"])
    # and the axes of an output view are labeled in the output half of the figure
    assert all(float(label.get("x")) > GENERATOR.OUTPUT_X for label in labels["px"] + labels["py"])
    assert all(float(label.get("x")) < GENERATOR.INPUT_X + GENERATOR.VIEW_WIDTH for label in labels["x"] + labels["y"])
    assert CODE.Output._pos[:2] == ("px", "py")


def test_the_stars_are_much_smaller_than_the_particles_and_the_legend_shows_them_a_little_larger():
    particle = float(next(iter(circles(f"s{GENERATOR.PARTICLE_COLOR}", GENERATOR.SITUATIONS[0], False))).get("r"))
    star = float(next(iter(circles(f"s{GENERATOR.STAR_COLOR}", GENERATOR.SITUATIONS[0], True))).get("r"))
    assert star == GENERATOR.STAR_RADIUS < particle / 3
    legend = [circle for circle in elements(committed(), "circle", f"s{GENERATOR.STAR_COLOR}") if center(circle)[1] > BOTTOM]
    assert float(legend[0].get("r")) == GENERATOR.STAR_LEGEND_RADIUS


def test_the_layout_is_compact():
    viewbox = [float(v) for v in xml.etree.ElementTree.fromstring(committed()).get("viewBox").split()]
    assert viewbox[3] < 320 and GENERATOR.VIEW_HEIGHT < GENERATOR.VIEW_WIDTH / 2


def test_the_legend_shows_the_markers_that_the_views_use():
    written = sentences(committed())
    for label in ("a particle", "a star of the catalogue", "the observer", "the origin of the input frame",
                  "the shell of distances", "the velocity of the observer"):
        assert label in written, label
    legend = [circle for circle in elements(committed(), "circle", f"s{GENERATOR.STAR_COLOR}") if center(circle)[1] > BOTTOM]
    assert len(legend) == 1


# -- the panel of the columns --------------------------------------------------------------------------------------------

def test_the_columns_of_the_figure_are_those_that_the_catalogue_has_in_the_order_that_it_makes_them():
    out = CODE.Output
    lines = ["".join(text.itertext()) for text in xml.etree.ElementTree.fromstring(committed()).iter()
             if text.tag.endswith("}text") and text.get("class") == "ts m"]
    assert lines == [" ".join(out._pos), " ".join(out._vel), " ".join(out._gal) + " " + out._rad + " " + out._pi,
                     " ".join(out._mugal) + " " + out._vr, " ".join(out._cel), " ".join(out._mu)]
    # the three boxes, one under the other, with an arrow from each to the next
    svg = committed()
    boxes = [rect for rect in xml.etree.ElementTree.fromstring(svg).iter() if rect.tag.endswith("}rect") and rect.get("rx") == "8" and rect.get("width") == "170"]
    assert len(boxes) == 3
    tops = [float(rect.get("y")) for rect in boxes]
    assert tops == sorted(tops) and all(a + float(boxes[0].get("height")) < b for a, b in zip(tops, tops[1:]))
    arrows = [line for line in elements(svg, "line", "arr") if float(line.get("x1")) > 500]
    assert len(arrows) == 2
    assert all(float(line.get("y2")) > float(line.get("y1")) for line in arrows)


# -- the README ------------------------------------------------------------------------------------------------------

def observer_of_the_readme():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    return readme.split("\n### Observer and frames\n")[1].split("\n### ")[0]


def test_the_readme_has_the_observer_between_the_stars_and_the_extinction_and_shows_the_figure_with_a_caption():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.index("\n### Stars\n") < readme.index("\n### Observer and frames\n") < readme.index("\n### Extinction\n")
    section = observer_of_the_readme()
    assert re.search(r"!\[[^\]]+\]\(https://raw\.githubusercontent\.com/athob/py-ananke/main/docs/source/_static/observer_frames\.svg\)\n\n\*[^\n]+\*\n", section)
    # (the caption says the toy shells of the figure and the default one, as they are)
    (low, high), (far_low, far_high) = (situation["shell"] for situation in GENERATOR.SITUATIONS)
    default_low, default_high = CODE.Universe._default_rshell
    caption = " ".join(section.split())
    assert f"(top, with a shell of {low:g} to {high:g} kpc)" in caption and f"(bottom, {far_low:g} to {far_high:g} kpc)" in caption
    assert f"the default shell is {default_low:g} to {default_high:g} kpc" in caption


def test_what_the_readme_says_of_the_observer_and_the_shell_is_what_the_code_has():
    section = " ".join(observer_of_the_readme().split())
    position, velocity = CODE.Observer._default_position, CODE.Observer._default_velocity
    stated = re.search(rf"at about \(({NUMBER}), ({NUMBER}), ({NUMBER})\) kpc, and moving at \(({NUMBER}), ({NUMBER}), ({NUMBER})\) km/s", section)
    assert tuple(map(float, stated.group(1, 2, 3))) == pytest.approx(tuple(position), abs=6e-4)
    assert tuple(map(float, stated.group(4, 5, 6))) == pytest.approx(tuple(velocity), abs=6e-3)
    assert "on the negative x axis" in section and position[0] < 0
    # the keyword, the keys of its dictionary and what is not given
    assert f"`{ANANKE.Ananke._pos}`" in section and f"`{ANANKE.Ananke._vel}`" in section and "`observer`" in section
    assert (ANANKE.Ananke._pos, ANANKE.Ananke._vel) == ("pos3", "vel3")
    observer = CODE.Observer(None, pos3=[np.nan, 1.0, 2.0], vel3=[7.0, np.nan, np.nan])
    assert observer.position.tolist() == [position[0], 1.0, 2.0] and observer.velocity.tolist() == [7.0, velocity[1], velocity[2]]
    assert "A coordinate that you leave out, or give as nan, keeps its default." in section
    # the shell
    assert "`rshell=[r_min, r_max]`" in section and f"{CODE.Universe._default_rshell[0]:g} and {CODE.Universe._default_rshell[1]:g} by default" in section
    assert "The survey is of the whole sky" in section


def test_what_the_readme_says_of_the_frame_of_the_catalog_is_what_the_code_makes_of_it():
    section = observer_of_the_readme()
    out = CODE.Output
    for column in (*out._pos, *out._vel, *out._gal, out._rad, *out._mugal, out._vr, *out._cel, *out._mu, out._pi):
        assert f"`{column}`" in section, column
    plain = " ".join(section.split())
    assert "x towards the Milky Way galactic center (the longitude 0), y towards the longitude 90 degrees and z towards the north Galactic pole" in plain
    assert "**The frame of your input particles.**" in section and "**The frame of the output catalog.**" in section and "so this subsection" not in section
    assert "the parallax `pi` is `1 / rad`, in milliarcseconds for a distance in kpc" in plain
    # the order of the steps: the Galactic columns, then the equatorial ones
    assert plain.index("`glon`") < plain.index("`ra`")


def test_what_the_readme_says_of_the_seed_is_the_default_of_galaxia_and_the_generator_of_the_dummy_particles():
    section = " ".join(observer_of_the_readme().split())
    defaults = importlib.import_module("galaxia_ananke._defaults")
    assert f"`rand_seed` of Galaxia, {defaults.DEFAULTS_FOR_PARFILE['rand_seed']} by default" in section
    assert "np.random.seed(seed)" in section and "`max_pp_workers`" in section
    # the dummy particles are drawn from the global generator of numpy: seeded, they are the same
    np.random.seed(7)
    first = ANANKE.Ananke.make_dummy_particles_input(5)
    np.random.seed(7)
    again = ANANKE.Ananke.make_dummy_particles_input(5)
    np.random.seed(8)
    other = ANANKE.Ananke.make_dummy_particles_input(5)
    key = next(iter(first))
    assert np.array_equal(first[key], again[key]) and not np.array_equal(first[key], other[key])
