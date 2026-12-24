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
Makes the figure of the error model of the documentation, docs/source/_static/error_model.svg:

    python docs/make_error_model_figures.py

It needs the package installed, as the figure is drawn from its code: the standard deviation that the default model of Gaia DR2
gives for the right ascension of a star (src/ananke/_default_error_model.py), which is the example of an error model, and the names of
the columns that the error step makes (src/ananke/ErrorModelDriver.py). The toy stars, their draws and the choice of five of them
are made by the generator of pseudo-random numbers of the figure of the stars (docs/make_stars_figures.py, whose styles it shares),
with a fixed seed, so that the figure is the same on any machine. A test (src/tests/test_error_model_figures.py) draws it again and
compares it with the file of the repository, and checks what it shows against the code, so that it cannot drift from it; when a
change of the code changes it this script has to be run again.

The figure is general: it is about the error model that the package expects and what the error step makes of it, and the model of
Gaia DR2, the one that the package has, is only the example that gives the curve. From left to right: the stars of a catalog before
the step, as a scatter of their positions; the three steps of the error step, one above the other (the standard deviation that the
model gives, the error drawn from it, and the position with its error), each joined to the column that it makes; and the columns.
The errors of the last step are enlarged, as the real ones are far smaller than the field.
"""
import importlib
import importlib.util
import pathlib
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "docs" / "source" / "_static"
NAME = "error_model.svg"


def load_module(name, path):
    """The module of a file, loaded from it."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# the styles, the helpers and the generator of the toy numbers of the figure of the stars
STARS = load_module("_stars_figures_of_the_error_model_figures", ROOT / "docs" / "make_stars_figures.py")
text, mtext, Generator = STARS.text, STARS.mtext, STARS.Generator
box = STARS.KERNELS.EXTINCTION.box
MUTED = STARS.KERNELS.EXTINCTION.MUTED
COLORS = STARS.COLORS                          # the colors of the five stars that the steps follow
SEED = 20273126

# the toy stars: this many, with a magnitude G in this range, of which this many are followed through the steps, as a, b, c, d, e
STARS_IN_CATALOG, G_RANGE, FOLLOWED = 20, (17.0, 20.5), 5
LETTERS = "abcde"
# the properties that the figure follows, the system whose model gives the standard deviation, and the number of milliarcseconds in
# a degree (the model gives the standard deviation of `ra` and `dec` in degrees)
PROPERTIES, SYSTEM, MAS_PER_DEG = ("ra", "dec"), "padova/GAIA__DR2", 3.6e6
# the geometry of the figure, in pixels: the top of the first row and the height of a row, the space between two rows, and the left
# edge and width of the three columns (the stars, the steps, and the dataset columns)
TOP, ROW, GAP = 36, 84, 8
COLUMNS = [(12, 170), (200, 240), (460, 208)]
# the first step: the range of the magnitudes of its axis, and the standard deviation up to where, in milliarcseconds
G_AXIS, SIGMA_AXIS = (16.0, 22.0), 2.0
# the second step: the width in pixels of the widest bell, and the height of a bell
WIDEST_BELL, BELL_HEIGHT = 24.0, 9.0
# the third step: the largest shift of a star, in pixels, and the radius of the dots of the stars that are not followed in it
SHIFT_PIXELS, SMALL_DOT = 20.0, 0.9


def load_code(error_model=None, driver=None):
    """What the figure is drawn from: the modules of the package given, or those that are installed (the tests give those of the
    tree that they test)."""
    error_model = importlib.import_module("ananke._default_error_model") if error_model is None else error_model
    driver = importlib.import_module("ananke.ErrorModelDriver") if driver is None else driver
    return SimpleNamespace(model=error_model.ph.available_photo_systems[SYSTEM].default_error_model, Driver=driver.ErrorModelDriver)


def sigma_of(code, magnitudes, prop="ra"):
    """The standard deviation of a property, in milliarcseconds, that the model gives to stars of these magnitudes G (nan outside
    the range where the model holds). The model reads the magnitudes G and G_RP, the effective temperature and the declination: the
    temperature and the color are given values that do not matter to the position, and the stars are on the celestial equator, where
    the cosine of the declination is one and the standard deviation of ra is that of dec."""
    magnitudes = np.asarray(magnitudes, dtype=float)
    frame = pd.DataFrame({"gaia__dr2_g": magnitudes, "gaia__dr2_grp": magnitudes - 0.9, "teff": np.full(magnitudes.shape, 5000.0),
                          "dec": np.zeros(magnitudes.shape)})
    return np.asarray(code.model(frame)[prop], dtype=float) * MAS_PER_DEG


def population(code):
    """The toy stars, as a dictionary: the stars of the catalog (a position in the field from 0 to 1 and a magnitude G), the indices
    of the five followed, as a, b, c, d and e, and for each of them the standard normal draws of its errors on ra and dec, its
    standard deviation and its errors in milliarcseconds; the same for the other stars, under the keys of the same names that
    begin with ``other_``, in the order of their indices."""
    generator = Generator(SEED)
    stars = [(generator.random(), generator.random(), G_RANGE[0] + (G_RANGE[1] - G_RANGE[0]) * generator.random())
             for _ in range(STARS_IN_CATALOG)]
    order = list(range(STARS_IN_CATALOG))
    for k in range(FOLLOWED):                          # (a partial shuffle: the first five are drawn without replacement)
        j = k + int(generator.random() * (STARS_IN_CATALOG - k))
        order[k], order[j] = order[j], order[k]
    followed = order[:FOLLOWED]
    others = [i for i in range(STARS_IN_CATALOG) if i not in followed]

    def draw_pairs(indices):
        out = []
        for _ in indices:
            pair = []
            for _ in PROPERTIES:
                u1, u2 = 1 - generator.random(), generator.random()
                pair.append(float(np.sqrt(-2 * np.log(u1)) * np.cos(2 * np.pi * u2)))
            out.append(tuple(pair))
        return out

    def errors_of(indices, pairs):
        sigmas = [float(sigma_of(code, [stars[i][2]])[0]) for i in indices]
        return sigmas, [(sigma * pair[0], sigma * pair[1]) for sigma, pair in zip(sigmas, pairs)]      # in milliarcseconds
    draws = draw_pairs(followed)                       # (the followed stars first, then the others)
    other_draws = draw_pairs(others)
    sigmas, errors = errors_of(followed, draws)
    other_sigmas, other_errors = errors_of(others, other_draws)
    return {"stars": stars, "followed": followed, "draws": draws, "sigmas": sigmas, "errors": errors, "others": others,
            "other_draws": other_draws, "other_sigmas": other_sigmas, "other_errors": other_errors}


def head(total, title, description):
    """The head of the figure: that of the figure of the stars, with the style of the stars that are not followed."""
    out = STARS.head(total, title, description)
    marker = "@media (prefers-color-scheme:dark){"
    assert out.count(marker) == 1
    return out.replace(marker, f".g{{fill:{MUTED[0]};stroke:none}}\n{marker}\n.g{{fill:{MUTED[1]};stroke:none}}", 1)


def arrow(x1, y1, x2, y2, classes="arr"):
    return f'<line class="{classes}" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>'


def row_top(index):
    return TOP + index * (ROW + GAP)


def step_frame(index, title):
    """The frame of a step, in the second column, with its title."""
    left, width = COLUMNS[1]
    return [f'<rect class="ghost" x="{left}" y="{row_top(index)}" width="{width}" height="{ROW}" rx="8" stroke-width="0.5"/>',
            mtext(left + 10, row_top(index) + 14, title, "ts")]


def catalog_panel(data):
    """The first column: the stars of the catalog before the step, as a scatter of their positions, with the five that the steps
    follow in color and with their letter."""
    left, width = COLUMNS[0]
    bottom = row_top(2) + ROW
    body = [f'<rect class="ghost" x="{left}" y="{TOP}" width="{width}" height="{bottom - TOP}" rx="8" stroke-width="0.5"/>']
    x0, x1, y0, y1 = left + 22, left + width - 14, bottom - 24, TOP + 30
    body.append(arrow(x0 - 8, y0 + 8, x1 + 6, y0 + 8, "axis"))
    body.append(arrow(x0 - 8, y0 + 8, x0 - 8, y1 - 8, "axis"))
    body.append(text(x1 + 2, y0 + 22, "ra", "ts", "end"))
    body.append(text(x0 - 4, y1 - 14, "dec", "ts"))
    for i, (u, v, _) in enumerate(data["stars"]):
        if i not in data["followed"]:
            body.append(f'<circle class="g" cx="{x0 + (x1 - x0) * u:.1f}" cy="{y0 - (y0 - y1) * v:.1f}" r="2.6"/>')
    for color, i, letter in zip(COLORS, data["followed"], LETTERS):
        u, v, _ = data["stars"][i]
        cx, cy = x0 + (x1 - x0) * u, y0 - (y0 - y1) * v
        body.append(f'<circle class="s{color}" cx="{cx:.1f}" cy="{cy:.1f}" r="5"/>')
        body.append(text(cx + 8, cy - 7, letter, "th ann"))
    return body


def sigma_step(code, data, index):
    """The first step: the standard deviation that the model gives, as a function of a column of the catalog, here G, with the
    followed stars on the curve and the range where the model does not hold."""
    left, width = COLUMNS[1]
    top = row_top(index)
    x_left, x_right, base, plot_top = left + 40, left + width - 20, top + ROW - 19, top + 27
    def x_of(g):
        return x_left + (x_right - x_left) * (g - G_AXIS[0]) / (G_AXIS[1] - G_AXIS[0])
    def y_of(sigma):
        return base - (base - plot_top) * sigma / SIGMA_AXIS
    body = step_frame(index, "the error model: $\\sigma$ of ra, in mas")
    grid = np.linspace(*G_AXIS, 241)
    sigma = sigma_of(code, grid)
    valid = np.isfinite(sigma)
    edge = float(grid[valid][-1])
    body.append(f'<rect class="out" x="{x_of(edge):.1f}" y="{plot_top - 6}" width="{x_right - x_of(edge):.1f}" height="{base - plot_top + 6}"/>')
    body.append(text((x_of(edge) + x_right) / 2, plot_top + 20, "nan", "ts", "middle"))
    body.append(arrow(x_left, base, x_right + 4, base, "axis"))
    body.append(arrow(x_left, base + 3, x_left, plot_top - 8, "axis"))
    for magnitude in (17, 19, 21):
        body.append(text(x_of(magnitude), base + 13, str(magnitude), "ts", "middle"))
    for value in (0, 1, 2):
        body.append(text(x_left - 5, y_of(value) + 4, str(value), "ts", "end"))
    body.append(mtext(x_right + 6, base + 4, "$G$", "ts"))
    points = " ".join(f"{x_of(m):.1f},{y_of(s):.1f}" for m, s in zip(grid[valid], sigma[valid]))
    body.append(f'<polyline class="fin b0" points="{points}"/>')
    for color, i, letter, value in zip(COLORS, data["followed"], LETTERS, data["sigmas"]):
        g = data["stars"][i][2]
        body.append(f'<line class="edge" x1="{x_of(g):.1f}" y1="{y_of(value):.1f}" x2="{x_of(g):.1f}" y2="{base}"/>')
        body.append(f'<circle class="s{color}" cx="{x_of(g):.1f}" cy="{y_of(value):.1f}" r="4"/>')
        body.append(text(x_of(g) - 6, y_of(value) - 6, letter, "th ann", "end"))
    return body, {"x_of": x_of, "y_of": y_of}


def bell(center, sigma_pixels, peak):
    """The polyline of a bell of that standard deviation and that height, in pixels, over three of its standard deviations and a
    little more, centered on ``center`` (x, base)."""
    xs = np.linspace(-3.2 * sigma_pixels, 3.2 * sigma_pixels, 161)
    ys = peak * np.exp(-0.5 * (xs / sigma_pixels) ** 2)
    return " ".join(f"{center[0] + x:.1f},{center[1] - y:.1f}" for x, y in zip(xs, ys))


def draw_step(data, index):
    """The second step: the error on ra of each followed star, drawn from a bell whose width is its standard deviation."""
    left, width = COLUMNS[1]
    top = row_top(index)
    middle = left + 40 + (width - 54) / 2
    body = step_frame(index, "the error of a star, here on ra")
    widest = max(data["sigmas"])
    per_mas = WIDEST_BELL / widest
    bases = [top + 29 + 12 * k for k in range(FOLLOWED)]
    body.append(f'<line class="axis" x1="{middle}" y1="{top + 20}" x2="{middle}" y2="{bases[-1] + 3}"/>')
    for color, base, sigma, error, letter in zip(COLORS, bases, data["sigmas"], data["errors"], LETTERS):
        body.append(text(left + 16, base, letter, "th ann", "middle"))
        body.append(f'<polyline class="fin b{color}" points="{bell((middle, base), sigma * per_mas, BELL_HEIGHT)}"/>')
        x = middle + error[0] * per_mas
        height = BELL_HEIGHT * np.exp(-0.5 * (error[0] / sigma) ** 2)
        body.append(f'<circle class="s{color}" cx="{x:.1f}" cy="{base - height:.1f}" r="3"/>')
    return body, {"middle": middle, "per_mas": per_mas, "bases": bases}


def value_step(data, index):
    """The third step: the position of each star with its error. The five followed stars are shown before the error (a hollow
    marker) and with it (a filled one), joined by an arrow; the other stars are shown only with their error, as small dots. The
    errors are enlarged."""
    left, width = COLUMNS[1]
    top = row_top(index)
    x0, x1, y0, y1 = left + 34, left + width - 24, top + ROW - 15, top + 33
    body = step_frame(index, "the position with its error, enlarged")
    body.append(arrow(x0 - 10, y0 + 8, x1 + 14, y0 + 8, "axis"))
    body.append(arrow(x0 - 10, y0 + 8, x0 - 10, y1 - 12, "axis"))
    body.append(text(x1 + 14, y0 + 3, "ra", "ts", "end"))
    body.append(text(x0 - 6, y1 - 6, "dec", "ts"))
    every = list(data["errors"]) + list(data["other_errors"])
    magnification = SHIFT_PIXELS / max(max(abs(e) for e in pair) for pair in every)         # pixels per milliarcsecond
    for i, error in zip(data["others"], data["other_errors"]):
        u, v, _ = data["stars"][i]
        cx, cy = x0 + (x1 - x0) * u, y0 - (y0 - y1) * v
        body.append(f'<circle class="g" cx="{cx + error[0] * magnification:.1f}" cy="{cy - error[1] * magnification:.1f}" r="{SMALL_DOT}"/>')
    for color, i, error in zip(COLORS, data["followed"], data["errors"]):
        u, v, _ = data["stars"][i]
        cx, cy = x0 + (x1 - x0) * u, y0 - (y0 - y1) * v
        nx, ny = cx + error[0] * magnification, cy - error[1] * magnification
        body.append(arrow(cx, cy, nx, ny))
        body.append(f'<circle class="o b{color}" cx="{cx:.1f}" cy="{cy:.1f}" r="3"/>')
        body.append(f'<circle class="s{color}" cx="{nx:.1f}" cy="{ny:.1f}" r="3"/>')
    return body, {"magnification": magnification, "x0": x0, "x1": x1, "y0": y0, "y1": y1}


def columns_panel(code):
    """The third column: the columns that the step makes, for the two properties, in three boxes, one beside each step."""
    left, width = COLUMNS[2]
    cx = left + width / 2
    driver = code.Driver
    body = []
    boxes = [("gray", "standard deviation", [driver._sigma_template(p) for p in PROPERTIES]),
             ("purple", "error drawn from it", [driver._error_template(p) for p in PROPERTIES]),
             ("gray", "value with its error", [f"{p} = {driver._clean_template(p)} + {driver._error_template(p)}" for p in PROPERTIES])]
    height = 58
    for i, (kind, title, lines) in enumerate(boxes):
        y = row_top(i) + (ROW - height) / 2
        body.append(box(kind, cx - 98, y, 196, height, [("th", title)] + [("ts m", line) for line in lines], first=16, step=14))
        if i:
            body.append(arrow(cx, y - (GAP + ROW - height) + 2, cx, y - 2))
    return body


def sketch(code=None):
    """The figure."""
    code = load_code() if code is None else code
    data = population(code)
    bottom = row_top(2) + ROW
    body = [text(COLUMNS[0][0] + COLUMNS[0][1] / 2, 28, "The stars", "th", "middle"),
            text(COLUMNS[1][0] + COLUMNS[1][1] / 2, 28, "The steps", "th", "middle"),
            text(COLUMNS[2][0] + COLUMNS[2][1] / 2, 28, "Dataset columns", "th", "middle")]
    body += catalog_panel(data)
    step1, _ = sigma_step(code, data, 0)
    step2, _ = draw_step(data, 1)
    step3, _ = value_step(data, 2)
    body += step1 + step2 + step3 + columns_panel(code)
    # each step gives the column that is beside it: a connector from the frame of the step to its box
    left, width = COLUMNS[1]
    for i in range(3):
        middle = row_top(i) + ROW / 2
        body.append(arrow(left + width + 2, middle, COLUMNS[2][0] + COLUMNS[2][1] / 2 - 98 - 2, middle, "dash"))
    total = bottom + 14
    return (head(total, "The error step: stars, the steps that give their errors, and the columns",
                 "Three columns. On the left, a catalog of twenty stars as a scatter of their positions in right ascension and "
                 "declination, five of them followed as a, b, c, d and e. In the middle, three steps, one above the other. The "
                 "error model gives a standard deviation to each star, here the standard deviation of the right ascension that the "
                 "model of Gaia DR2 gives as a function of the magnitude G, with nan beyond the range where the model holds. The "
                 "error of each star is drawn from a bell whose width is its standard deviation. The position of each star with "
                 "its error is the position without it plus the error, shown by an arrow from the first to the second, with the "
                 "errors enlarged. On the right, the columns that the three steps make: the standard deviation, the error drawn "
                 "from it, and the value with its error.")
            + "\n".join(body) + "\n</svg>\n")


def figures(code=None):
    """The figures, as a dictionary of file names and contents."""
    return {NAME: sketch(code)}


def main():
    for name, content in figures().items():
        (STATIC / name).write_text(content, encoding="utf-8")
        print(f"{STATIC / name}: {len(content)} bytes")


if __name__ == '__main__':
    main()
