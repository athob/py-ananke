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
Tests of the figure of the error model of the documentation (docs/source/_static/error_model.svg): the script
docs/make_error_model_figures.py draws it again from the code of the package (the standard deviation of the position that the
default model of Gaia DR2 gives, as the example of a model, and the names of the columns that the error step makes), and it has to
be what is in the repository and to show what the code does. What the README says of the error step is tested with the driver, in
test_error_model_driver.py. When a change of the code makes these tests fail, the script has to be run again.
"""
import importlib
import importlib.util
import pathlib
import re
import xml.etree.ElementTree

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
STATIC = ROOT / "docs" / "source" / "_static"
NUMBER = r"-?\d+(?:\.\d+)?"
NAME = "error_model.svg"
INTEGRAL = getattr(np, "trapezoid", None) or np.trapz          # (the name of the trapezoid rule of numpy)


def load_generator():
    path = ROOT / "docs" / "make_error_model_figures.py"
    spec = importlib.util.spec_from_file_location("make_error_model_figures_of_the_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# what the script draws from, which is the package that is installed when the script is run, and here the tree that is tested
MODEL = importlib.import_module("..ananke._default_error_model", __package__)
DRIVER = importlib.import_module("..ananke.ErrorModelDriver", __package__)
GENERATOR = load_generator()
CODE = GENERATOR.load_code(MODEL, DRIVER)
GENERATED = GENERATOR.figures(CODE)
DATA = GENERATOR.population(CODE)
STAR_COLORS = [f"s{color}" for color in GENERATOR.COLORS]


def committed():
    return (STATIC / NAME).read_text(encoding="utf-8")


def elements(tag, classes):
    return [element for element in xml.etree.ElementTree.fromstring(committed()).iter() if element.tag.endswith(tag)
            and element.get("class") == classes]


def sentences():
    return ["".join(text.itertext()) for text in xml.etree.ElementTree.fromstring(committed()).iter() if text.tag.endswith("}text")]


def points(polyline):
    return np.array([[float(v) for v in pair.split(",")] for pair in polyline.get("points").split()])


def center(circle):
    return float(circle.get("cx")), float(circle.get("cy"))


def in_row(circle, index):
    left, width = GENERATOR.COLUMNS[1]
    x, y = center(circle)
    return left < x < left + width and GENERATOR.row_top(index) < y < GENERATOR.row_top(index) + GENERATOR.ROW


def followed():
    """The five followed stars, as (letter, color class, star), in the order of the letters."""
    return [(letter, color, DATA["stars"][i]) for letter, color, i in zip(GENERATOR.LETTERS, STAR_COLORS, DATA["followed"])]


def test_the_script_draws_the_figure_of_the_error_model_and_it_is_what_the_repository_has():
    assert sorted(GENERATED) == [NAME]
    again = f"{NAME} has to be drawn again: python docs/make_error_model_figures.py"
    drawn = GENERATED[NAME]
    assert re.sub(NUMBER, "#", committed()) == re.sub(NUMBER, "#", drawn), again
    differences = [abs(float(a) - float(b)) for a, b in zip(re.findall(NUMBER, committed()), re.findall(NUMBER, drawn))]
    assert max(differences) < 0.11, again


def test_the_figure_is_well_formed_and_has_the_three_columns_that_it_says_and_no_numbers_on_its_titles():
    root = xml.etree.ElementTree.fromstring(committed())
    assert root.tag.endswith("svg") and root.get("role") == "img" and root.get("aria-labelledby") == "title desc"
    assert root.get("width") is None and root.get("height") is None
    ids = {element.get("id"): "".join(element.itertext()) for element in root.iter() if element.get("id")}
    assert len(ids["title"]) > 20 and len(ids["desc"]) > 100
    assert "$" not in committed()
    written = sentences()
    assert [w for w in written if w in ("The stars", "The steps", "Dataset columns")] == ["The stars", "The steps", "Dataset columns"]
    assert not any(re.match(r"\d\. ", w) for w in written)
    assert len(elements("rect", "ghost")) == 1 + 3          # (the column of the stars, and the three steps)
    # the figure is compact: under 330 pixels high (it was 378)
    assert float(root.get("viewBox").split()[3]) < 330
    # the figure has a style for the stars that are not followed, in the two color modes
    css = re.search(r"<style>(.*?)</style>", committed(), flags=re.S).group(1)
    light, _, dark = css.partition("@media")
    assert ".g{" in light and ".g{" in dark


# -- the stars ---------------------------------------------------------------------------------------------------------------

def test_there_are_twenty_stars_and_five_of_them_are_chosen_at_random_and_followed_as_a_b_c_d_and_e():
    assert len(DATA["stars"]) == GENERATOR.STARS_IN_CATALOG == 20 and len(DATA["followed"]) == 5 == len(GENERATOR.LETTERS)
    assert len(set(DATA["followed"])) == 5 and all(0 <= i < 20 for i in DATA["followed"])
    assert DATA["followed"] != sorted(DATA["followed"]) or DATA["followed"] != list(range(5))          # (they are not the first five)
    low, high = GENERATOR.G_RANGE
    assert all(low <= g <= high for _, _, g in DATA["stars"]) and all(0 <= u <= 1 and 0 <= v <= 1 for u, v, _ in DATA["stars"])
    assert GENERATOR.population(CODE) == DATA                                         # (the same on any machine: a fixed seed)
    # the followed stars are not all alike: their magnitudes, and so their standard deviations, are spread
    sigmas = np.array(DATA["sigmas"])
    assert sigmas.max() / sigmas.min() > 8 and np.isfinite(sigmas).all()


def test_the_first_column_draws_the_twenty_stars_by_their_position_and_colors_and_names_the_five_that_are_followed():
    left, width = GENERATOR.COLUMNS[0]
    plain = [center(c) for c in elements("circle", "g") if center(c)[0] < left + width]
    colored = {color: [center(c) for c in elements("circle", color) if center(c)[0] < left + width] for color in STAR_COLORS}
    assert len(plain) == 15 and all(len(positions) == 1 for positions in colored.values())
    everything = np.array(plain + [colored[color][0] for color in STAR_COLORS])
    order = [i for i in range(20) if i not in DATA["followed"]] + DATA["followed"]
    unit = np.array([DATA["stars"][i][:2] for i in order])
    for axis, sign in ((0, 1), (1, -1)):                     # (the abscissa grows with the first coordinate, the ordinate falls with the second)
        slope, offset = np.polyfit(unit[:, axis], everything[:, axis], 1)
        assert np.sign(slope) == sign and everything[:, axis] == pytest.approx(slope * unit[:, axis] + offset, abs=0.06)
    letters = [w for w in sentences() if w in GENERATOR.LETTERS]
    # a letter on the stars, on the first step and on the second, and none on the third, which is dense
    assert all(letters.count(letter) == 3 for letter in GENERATOR.LETTERS) and len(letters) == 15
    third = [t for t in xml.etree.ElementTree.fromstring(committed()).iter() if t.tag.endswith("}text") and "".join(t.itertext()) in GENERATOR.LETTERS
             and GENERATOR.row_top(2) < float(t.get("y")) < GENERATOR.row_top(2) + GENERATOR.ROW and float(t.get("x")) > GENERATOR.COLUMNS[1][0]]
    assert third == []
    assert sentences().count("ra") >= 2 and sentences().count("dec") >= 2


# -- the three steps --------------------------------------------------------------------------------------------------------

def test_the_first_step_is_the_standard_deviation_that_the_default_model_gives_as_a_function_of_the_magnitude_with_nan_beyond_its_range():
    (curve,) = elements("polyline", "fin b0")
    drawn = points(curve)
    # the mapping of the step, from the curve itself: the magnitude G and the standard deviation in milliarcseconds
    grid = np.linspace(*GENERATOR.G_AXIS, 241)
    sigma = GENERATOR.sigma_of(CODE, grid)
    valid = np.isfinite(sigma)
    assert valid.sum() == len(drawn) and np.isfinite(sigma[valid]).all()
    gx, gy = np.polyfit(grid[valid], drawn[:, 0], 1), np.polyfit(sigma[valid], drawn[:, 1], 1)
    assert drawn[:, 0] == pytest.approx(np.polyval(gx, grid[valid]), abs=0.06)
    assert drawn[:, 1] == pytest.approx(np.polyval(gy, sigma[valid]), abs=0.06)
    assert gx[0] > 0 > gy[0] and np.all(np.diff(drawn[:, 1]) <= 0)          # (a fainter star has a larger standard deviation)
    assert grid[valid][-1] == pytest.approx(21.0, abs=0.03)                  # (the model stops at G = 21)
    # the nan band starts where it stops and ends at the end of the axis
    (band,) = elements("rect", "out")
    assert float(band.get("x")) == pytest.approx(np.polyval(gx, grid[valid][-1]), abs=0.06)
    assert np.isnan(GENERATOR.sigma_of(CODE, [grid[valid][-1] + 0.5])).all() and sentences().count("nan") == 1
    # each followed star is on the curve, at its magnitude and its standard deviation
    for (letter, color, star), sigma_star in zip(followed(), DATA["sigmas"]):
        (dot,) = [c for c in elements("circle", color) if in_row(c, 0)]
        assert center(dot) == pytest.approx((np.polyval(gx, star[2]), np.polyval(gy, sigma_star)), abs=0.1)
        assert sigma_star == pytest.approx(float(GENERATOR.sigma_of(CODE, [star[2]])[0]))
    # the standard deviation of ra and dec is the one of the model, in milliarcseconds
    both = GENERATOR.sigma_of(CODE, [19.0], "ra"), GENERATOR.sigma_of(CODE, [19.0], "dec")
    position = CODE.model(pd.DataFrame({"gaia__dr2_g": [19.0], "gaia__dr2_grp": [18.1], "teff": [5000.0], "dec": [0.0]}))["dec"] * GENERATOR.MAS_PER_DEG
    assert both[0] == pytest.approx(both[1]) and both[0] == pytest.approx(position)       # (in milliarcseconds)


def test_the_second_step_draws_the_error_of_each_star_from_a_bell_of_its_standard_deviation():
    bells = {color: points(p) for color in STAR_COLORS for p in elements("polyline", f"fin b{color[1:]}") if len(points(p)) > 100}
    assert len(bells) == 5
    per_mas = GENERATOR.WIDEST_BELL / max(DATA["sigmas"])
    for (letter, color, star), sigma, error, normal in zip(followed(), DATA["sigmas"], DATA["errors"], DATA["draws"]):
        bell = bells[color]
        middle, height = (bell[:, 0].min() + bell[:, 0].max()) / 2, bell[:, 1].max() - bell[:, 1]
        base = bell[:, 1].max()
        above = bell[:, 0][height >= height.max() / 2]
        assert (above.max() - above.min()) == pytest.approx(2.3548 * sigma * per_mas, rel=0.1, abs=0.2)     # (the width is the standard deviation)
        assert height.max() == pytest.approx(GENERATOR.BELL_HEIGHT, abs=0.15)
        (dot,) = [c for c in elements("circle", color) if in_row(c, 1)]
        assert center(dot)[0] - middle == pytest.approx(error[0] * per_mas, abs=0.12)          # (the error is the draw times the standard deviation)
        assert error[0] == pytest.approx(normal[0] * sigma) and error[1] == pytest.approx(normal[1] * sigma)
        assert base - center(dot)[1] == pytest.approx(GENERATOR.BELL_HEIGHT * np.exp(-0.5 * normal[0] ** 2), abs=0.15)      # (and its dot is on its bell)
    # the draws are standard normal draws, the same on any machine, and visible in the figure
    assert all(0.4 < abs(x) < 1.9 for pair in DATA["draws"] for x in pair)
    written = sentences()
    assert "the error of a star, here on ra" in written and not any("\u03b5" in w for w in written)


def test_the_third_step_shows_the_five_followed_stars_before_and_with_their_error_and_the_others_only_with_theirs():
    hollow = [c for color in STAR_COLORS for c in elements("circle", f"o b{color[1:]}") if in_row(c, 2)]
    filled = {color: [c for c in elements("circle", color) if in_row(c, 2)] for color in STAR_COLORS}
    small = [c for c in elements("circle", "g") if in_row(c, 2)]
    assert len(hollow) == 5 and all(len(circles) == 1 for circles in filled.values()) and len(small) == 15
    arrows = [a for a in elements("line", "arr") if GENERATOR.COLUMNS[1][0] < float(a.get("x1")) < GENERATOR.COLUMNS[2][0]
              and GENERATOR.row_top(2) < float(a.get("y1")) < GENERATOR.row_top(2) + GENERATOR.ROW]
    assert len(arrows) == 5                                  # (an arrow for the followed stars only: the others are only the result)
    before = np.array([center(next(h for h in hollow if h.get("class") == f"o b{color[1:]}")) for color in STAR_COLORS])
    after = np.array([center(filled[color][0]) for color in STAR_COLORS])
    # the positions before the error are the positions of the stars, in the frame of the step
    unit = np.array([star[:2] for _, _, star in followed()])
    fits = []
    for axis in (0, 1):
        slope, offset = np.polyfit(unit[:, axis], before[:, axis], 1)
        assert before[:, axis] == pytest.approx(slope * unit[:, axis] + offset, abs=0.06)
        fits.append((slope, offset))
    # the shift is the error on ra and on dec, enlarged by one number for all the stars (and the ordinate falls as dec grows)
    errors = np.array(DATA["errors"])
    magnification = np.full(5, (after - before)[:, 0] @ errors[:, 0] / (errors[:, 0] @ errors[:, 0]))          # (the best fit of one number)
    assert magnification[0] > 0 and (after - before)[:, 0] == pytest.approx(magnification[0] * errors[:, 0], abs=0.12)
    assert (after - before)[:, 1] == pytest.approx(-magnification[0] * errors[:, 1], abs=0.12)
    # the other stars are at their position with their error, enlarged by the same number, and their dots are smaller than on the first step
    others = np.array([[DATA["stars"][i][0], DATA["stars"][i][1]] for i in DATA["others"]])
    other_errors = np.array(DATA["other_errors"])
    expected = np.column_stack([np.polyval(fits[0], others[:, 0]) + magnification[0] * other_errors[:, 0],
                                np.polyval(fits[1], others[:, 1]) - magnification[0] * other_errors[:, 1]])
    drawn = np.array(sorted(map(center, small)))
    assert drawn == pytest.approx(expected[np.argsort(expected[:, 0])], abs=0.12)
    left_dots = [c for c in elements("circle", "g") if center(c)[0] < GENERATOR.COLUMNS[0][0] + GENERATOR.COLUMNS[0][1]]
    assert float(small[0].get("r")) == GENERATOR.SMALL_DOT and GENERATOR.SMALL_DOT <= float(left_dots[0].get("r")) / 2.5
    # the largest shift of any star is the one number that the script says, so that every star stays in its frame
    every = np.abs(np.vstack([errors, other_errors])) * magnification[0]
    assert every.max() == pytest.approx(GENERATOR.SHIFT_PIXELS, abs=0.1)
    for arrow, start, end in zip(sorted(arrows, key=lambda a: float(a.get("x1"))), before[np.argsort(before[:, 0])], after[np.argsort(before[:, 0])]):
        assert (float(arrow.get("x1")), float(arrow.get("y1"))) == pytest.approx(tuple(start), abs=0.06)
        assert (float(arrow.get("x2")), float(arrow.get("y2"))) == pytest.approx(tuple(end), abs=0.06)
    assert "the position with its error, enlarged" in sentences()
    assert len(DATA["other_draws"]) == len(DATA["others"]) == 15 and np.isfinite(DATA["other_sigmas"]).all()


# -- the columns ----------------------------------------------------------------------------------------------------------

def test_the_columns_are_those_that_the_error_step_makes_for_ra_and_dec_each_beside_the_step_that_makes_it():
    driver = DRIVER.ErrorModelDriver
    lines = ["".join(text.itertext()) for text in xml.etree.ElementTree.fromstring(committed()).iter()
             if text.tag.endswith("}text") and text.get("class") == "ts m"]
    assert GENERATOR.PROPERTIES == ("ra", "dec")
    expected = [driver._sigma_template(p) for p in GENERATOR.PROPERTIES] + [driver._error_template(p) for p in GENERATOR.PROPERTIES] + \
               [f"{p} = {driver._clean_template(p)} + {driver._error_template(p)}" for p in GENERATOR.PROPERTIES]
    assert lines == expected
    boxes = sorted((float(r.get("y")), float(r.get("height"))) for r in xml.etree.ElementTree.fromstring(committed()).iter()
                   if r.tag.endswith("}rect") and r.get("rx") == "8" and r.get("width") == "196")
    assert len(boxes) == 3
    # each box is centered on the row of its step, and a dashed arrow leads from the step to it
    connectors = sorted(elements("line", "dash"), key=lambda a: float(a.get("y1")))
    assert len(connectors) == 3
    for index, ((top, height), connector) in enumerate(zip(boxes, connectors)):
        middle = GENERATOR.row_top(index) + GENERATOR.ROW / 2
        assert top + height / 2 == pytest.approx(middle, abs=0.06) and float(connector.get("y1")) == pytest.approx(middle, abs=0.06)
        assert float(connector.get("x1")) > GENERATOR.COLUMNS[1][0] + GENERATOR.COLUMNS[1][1] and float(connector.get("x2")) < GENERATOR.COLUMNS[2][0] + 20
    arrows = [a for a in elements("line", "arr") if float(a.get("x1")) > GENERATOR.COLUMNS[2][0]]
    assert len(arrows) == 2 and all(float(a.get("y2")) > float(a.get("y1")) for a in arrows)
