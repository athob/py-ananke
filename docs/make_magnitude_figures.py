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
Makes the figure of the magnitudes of the documentation, docs/source/_static/magnitude_anatomy.svg:

    python docs/make_magnitude_figures.py

It needs the package installed, as the numbers that the figure draws are what the three post-processing steps of a run make
of one toy star, run on a catalogue of that star: the steps that add the distance modulus (src/ananke/Ananke.py), the
extinction (src/ananke/ExtinctionDriver.py) and the drawn error (src/ananke/ErrorModelDriver.py), with the names of the columns
that they make. The extinction is given the column density of hydrogen that makes the extinction A_0 of the toy star, and the
error is drawn with the draw of the toy star instead of a random one. A test (src/tests/test_magnitude_figures.py) draws the
figure again and compares it with the file of the repository, so that it cannot drift from the code, and when a change of the
steps changes it this script has to be run again.
"""
import importlib
import importlib.util
import pathlib
import sys
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "docs" / "source" / "_static"


def load_module(name, path):
    """The module of a file, loaded from it."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# the helpers of the figures of the kernels, that these figures share: the styles, the formulas, the signs between the boxes
KERNELS = load_module("_kernel_figures_of_the_magnitude_figures", ROOT / "docs" / "make_kernel_figures.py")
text, mtext = KERNELS.text, KERNELS.mtext
# the colors of the boxes, as those of the pipeline of docs/source/_static/pipeline.svg
TEAL = ("#E1F5EE", "#0F6E56", "#085041"), ("#085041", "#5DCAA5", "#9FE1CB")      # fill, line, text; light mode, then dark

# the toy star, in the G band of Gaia DR2: its absolute magnitude, the distance modulus of a star at 1 kpc, the extinction A_0
# that its dust makes and the coefficient of the band, the standard deviation of the error of the model and the draw of the
# gaussian (in standard deviations) that gives its error
BAND = "gaia__dr2_g"
ABSOLUTE, DISTANCE_MODULUS, EXTINCTION_0, COEFFICIENT, SIGMA, DRAW = 4.5, 10.0, 0.75, 0.8, 0.05, 0.8


def css():
    """The colors of the teal box, which the figures of the extinction do not have."""
    def rules(mode):
        fill, line, ink = TEAL[mode]
        return [f".teal rect{{fill:{fill};stroke:{line}}}", f".teal .th{{fill:{ink}}}", f".teal .ts{{fill:{line}}}",
                f".sw-teal{{fill:{fill};stroke:{line}}}"]
    return "\n".join(rules(0) + ["@media (prefers-color-scheme:dark){"] + rules(1) + ["}"]) + "\n"


def head(total, title, description):
    return KERNELS.head(total, title, description).replace("</style>", css() + "</style>", 1)


def load_code(ananke=None, extinction=None, errors=None):
    """What the figure is drawn from, in the modules of the package that is installed (or those that are given, which are those
    of the tests): the steps of the post-processing of a run, which make the numbers of the star, and the names of the columns
    that they make."""
    ananke = importlib.import_module("ananke.Ananke") if ananke is None else ananke
    extinction = importlib.import_module("ananke.ExtinctionDriver") if extinction is None else extinction
    errors = importlib.import_module("ananke.ErrorModelDriver") if errors is None else errors
    constants = importlib.import_module(f"{ananke.__package__}._constants")
    Ananke, ExtinctionDriver, ErrorModelDriver = ananke.Ananke, extinction.ExtinctionDriver, errors.ErrorModelDriver
    dmod = ananke.Galaxia.Output._dmod
    names = SimpleNamespace(
        band=BAND, intrinsic=Ananke._intrinsic_mag_template(BAND), dmod=dmod,
        extinction=ExtinctionDriver._extinction_template(BAND), extinction_0=ExtinctionDriver._extinction_0,
        sigma=ErrorModelDriver._sigma_template(BAND), error=ErrorModelDriver._error_template(BAND))

    def star():
        """The toy star, as the values of its columns after each of the steps."""
        # the column density of hydrogen that gives the star the extinction A_0, through the two ratios of the extinction
        column_density = EXTINCTION_0 / constants.TOTAL_TO_SELECTIVE * constants.Q_DUST
        df = pd.DataFrame({BAND: [ABSOLUTE], dmod: [DISTANCE_MODULUS], "px": [1.0], "py": [0.0], "pz": [0.0]})
        after = {"absolute": float(df[BAND].iloc[0])}
        Ananke._Ananke__pp_observed_mags(df, [BAND], dmod)
        after["apparent"] = float(df[BAND].iloc[0])
        ExtinctionDriver._ExtinctionDriver__pp_pipeline(
            df, lambda positions: np.full(len(positions), column_density), constants.Q_DUST, constants.TOTAL_TO_SELECTIVE,
            {names.extinction}, [{BAND: COEFFICIENT}], dmod, Ananke._intrinsic_mag_template)
        after["dust"] = float(df[BAND].iloc[0])
        with mock.patch.object(np.random, "randn", lambda n: np.full(n, DRAW)):
            ErrorModelDriver._ErrorModelDriver__pp_pipeline(
                df, {names.error}, [{BAND: SIGMA}], dmod, Ananke._intrinsic_mag_template,
                ExtinctionDriver._extinction_template)
        after["errors"] = float(df[BAND].iloc[0])
        columns = {key: float(df[name].iloc[0]) for key, name in vars(names).items() if name in df.columns}
        return SimpleNamespace(after=after, columns=columns)
    return SimpleNamespace(names=names, star=star)


def box(kind, x, y, width, height, lines, first=21, step=17):
    """A box, with its lines of text (formulas between dollars), from its top."""
    body = [f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="8" stroke-width="0.5"/>']
    body += [mtext(x + width / 2, y + first + step * i, content, classes, "middle")
             for i, (classes, content) in enumerate(lines)]
    return f'<g class="{kind}">' + "".join(body) + "</g>"


def number(value):
    return f"{value:.2f}"


def anatomy(code):
    """The figure of the anatomy of a magnitude: the four stages of the magnitude of a star, and what each step adds to it."""
    star, names = code.star(), code.names
    after, columns = star.after, star.columns
    absolute, dmod, extinction, error = (columns["intrinsic"], columns["dmod"], columns["extinction"], columns["error"])
    width, gap, top, height = 128, 46, 12, 64
    xs = [15 + (width + gap) * i for i in range(4)]
    middle = [x + width + gap / 2 for x in xs[:3]]                           # (the middle of the space between two stages)
    body = []
    stages = [("teal", "Absolute", f"$M$ = {number(after['absolute'])}"),
              ("purple", "Apparent", f"$M + \\mu$ = {number(after['apparent'])}"),
              ("purple", "With dust", f"$M + \\mu + A$ = {number(after['dust'])}"),
              ("purple", "With errors", f"$m$ = {number(after['errors'])}")]
    for x, (kind, title, value) in zip(xs, stages):
        body.append(box(kind, x, top, width, height, [("th", title), ("ts m", names.band), ("ts", value)], 21, 17))
    cy = top + height / 2
    for x, sign in zip(middle, ["+"] * 3):
        body.append(f'<text class="ts sign mt" x="{x:.1f}" y="{cy + KERNELS.SIGN_DROP}" text-anchor="middle">{sign}</text>')
    # what each step adds, under the sign of the stages that it is between, and the step that adds it
    ingredients = [
        ("teal", [("th", "Distance modulus"), ("ts m", names.dmod), ("ts", f"$\\mu$ = {number(dmod)}"),
                  ("ts", "a star at 1 kpc")], "1. observed_magnitudes"),
        ("purple", [("th", "Extinction"), ("ts m", names.extinction),
                    ("ts", f"$A$ = {COEFFICIENT:.2f} $\\times$ $A_0$ = {number(extinction)}"),
                    ("ts", f"with $A_0$ = {number(columns['extinction_0'])}")], "2. extinctions"),
        ("purple", [("th", "Drawn error"), ("ts m", names.error), ("ts", f"$\\epsilon$ = {number(error)}, drawn from"),
                    ("ts", f"a gaussian of $\\sigma$ = {number(columns['sigma'])}")], "3. error_modeling")]
    box_y, box_h, box_w = 104, 72, 158
    for x, (kind, lines, step) in zip(middle, ingredients):
        body.append(box(kind, x - box_w / 2, box_y, box_w, box_h, lines, 20, 16))
        body.append(f'<line class="dash" x1="{x:.1f}" y1="{box_y - 2}" x2="{x:.1f}" y2="{cy + 22}"/>')
        body.append(text(x, box_y + box_h + 18, step, "ts m", "middle"))
    # the sum, in symbols and in the columns of the catalog
    body.append(mtext(340, 222, "In symbols, $m = M + \\mu + A + \\epsilon$. In the columns of the catalog:", "ts", "middle"))
    body.append(text(340, 242, f"{names.band} = {names.intrinsic} + {names.dmod} + {names.extinction} + {names.error}",
                     "ts m", "middle"))
    legend_y = 274
    body += [f'<rect class="sw-teal" x="15" y="{legend_y - 10}" width="14" height="14" rx="3" stroke-width="0.5"/>',
             text(37, legend_y + 2, "from Galaxia"),
             f'<rect class="sw-purple" x="150" y="{legend_y - 10}" width="14" height="14" rx="3" stroke-width="0.5"/>',
             text(172, legend_y + 2, "made by py-ananke, in the order of its post-processing steps")]
    total = legend_y + 20
    return (head(total, "The anatomy of a magnitude",
                 "The magnitude of a star in one band, in four stages from left to right: the absolute magnitude that Galaxia "
                 "gives, the apparent magnitude after the distance modulus is added, the magnitude with dust after the "
                 "extinction of the band is added, and the final magnitude after an error drawn from a gaussian is added. "
                 "Under each plus sign, a box says what is added, the column that holds it and the post-processing step that "
                 "adds it. At the bottom, the final magnitude is the sum of four columns of the catalog.")
            + "\n".join(body) + "\n</svg>\n")


def figures(code=None):
    """The figures, as a dictionary of file names and contents, drawn from ``code`` (by default, that of the package that is
    installed)."""
    code = load_code() if code is None else code
    return {"magnitude_anatomy.svg": anatomy(code)}


def main():
    for name, content in figures().items():
        (STATIC / name).write_text(content, encoding="utf-8")
        print(f"{STATIC / name}: {len(content)} bytes")


if __name__ == '__main__':
    main()
