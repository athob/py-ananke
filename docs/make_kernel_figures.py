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
Makes the figure of the kernels of the documentation, docs/source/_static/kernels_estimation.svg:

    python docs/make_kernel_figures.py

It needs the package installed, as the kernel that the figure draws is what the estimator of EnBiD of the package makes of the
densities that it is given (src/ananke/KernelsDriver.py): the figure gives the estimator the densities of a toy particle, that
are those that make balls of 1 kpc and of 30 km/s, and a 6-dimensional density that is a little higher than the two balls would
make, and draws what comes out. EnBiD itself is not run. A test (src/tests/test_kernel_figures.py) draws the figure again and
compares it with the file of the repository, so that it cannot drift from the code, and when a change of the estimator changes
it this script has to be run again.
"""
import importlib.util
import pathlib
import sys
from types import SimpleNamespace
from unittest import mock
from xml.sax.saxutils import escape

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "docs" / "source" / "_static"


def load_module(name, path):
    """The module of a file, loaded from it."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# the styles and the helpers of the figures of the extinction, that these figures share
EXTINCTION = load_module("_extinction_figures_of_the_kernel_figures", ROOT / "docs" / "make_extinction_figures.py")
text = EXTINCTION.text

# the symbols of the formulas are drawn as formulas: in italics and in a serif font, with subscripts and superscripts. What is
# written between dollars in the text of a figure is a formula, as it is in the README and in the docstrings.
SIGNS = ("\u2295", "\u21d2")        # a circled plus, and a rightwards double arrow
# their size, and how far under the middle of the panels their baseline is: these glyphs are centered on the axis of the
# formulas of a font, about a quarter of its size over the baseline (a baseline is the one thing that all the renderers of
# SVG agree on, where they do not agree on ``dominant-baseline``)
SIGN_SIZE, SIGN_DROP = 30, 7.5
MATH_CSS = (".mt{font-family:\"STIX Two Math\",\"Cambria Math\",\"Latin Modern Math\",\"Times New Roman\",Times,serif}\n"
            ".mi{font-style:italic}\n"
            f".sign{{font-size:{SIGN_SIZE}px}}\n")
SYMBOLS = {"\\pi": "\u03c0", "\\rho": "\u03c1", "\\times": "\u00d7", "\\mu": "\u03bc", "\\epsilon": "\u03b5",
           "\\sigma": "\u03c3"}
# the shifts, in pixels, of a subscript and of a superscript, and the size of both, a fraction of the text
SUB, SUP = 3, -5
SCRIPT_SIZE = "75%"


def head(total, title, description):
    """The head of the figure: that of the figures of the extinction, with what the formulas and the signs between the panels
    need."""
    return EXTINCTION.head(total, title, description).replace("</style>", MATH_CSS + "</style>", 1)


def formula(content):
    """The tspans of a formula, and how far from the line the end of it leaves the text: a letter is in italics, a digit and a
    sign are not, ``_`` and ``^`` give a subscript and a superscript (of one character, or of what is between braces), and
    ``\\pi``, ``\\rho`` and ``\\times`` are what they say."""
    tokens, i = [], 0
    while i < len(content):
        if content[i] in "_^":
            kind = "sub" if content[i] == "_" else "sup"
            if content[i + 1] == "{":
                end = content.index("}", i)
                script, i = content[i + 2:end], end + 1
            else:
                script, i = content[i + 1], i + 2
            tokens.append((kind, script))
        elif content[i] == "\\":
            name = next(symbol for symbol in SYMBOLS if content.startswith(symbol, i))
            tokens.append(("mi", SYMBOLS[name]))
            i += len(name)
        else:
            tokens.append(("mi" if content[i].isalpha() else "mn", content[i]))
            i += 1
    out, shift = [], 0
    for kind, value in tokens:
        want = {"sub": SUB, "sup": SUP}.get(kind, 0)
        shift_by, shift = want - shift, want       # (a script moves the text off the line, and what follows brings it back)
        attrs = f' dy="{shift_by}"' if shift_by else ""
        if kind in ("sub", "sup"):
            attrs += f' class="mi {kind}" font-size="{SCRIPT_SIZE}"'
        else:
            attrs += f' class="{kind}"'
        out.append(f"<tspan{attrs}>{escape(value)}</tspan>")
    return "".join(out), shift


def mtext(x, y, content, classes="ts", anchor="start"):
    """A text of the figure, in which what is between dollars is a formula."""
    x = f"{x:.1f}" if isinstance(x, float) else x
    y = f"{y:.1f}" if isinstance(y, float) else y
    parts, left = [], 0
    for k, piece in enumerate(content.split("$")):
        if k % 2:
            markup, left = formula(piece)
            parts.append(f'<tspan class="mt">{markup}</tspan>')
        elif piece:
            # (what follows a formula that ends in a script is brought back to the line by its first tspan)
            parts.append(f'<tspan dy="{-left}">{escape(piece)}</tspan>' if left else escape(piece))
            left = 0
    return f'<text class="{classes}" x="{x}" y="{y}" text-anchor="{anchor}" xml:space="preserve">{"".join(parts)}</text>'


# the toy particle: its present-day mass, the radii in kpc and in km/s of the balls that hold that mass at the density of the
# positions and at that of the velocities, and the factor by which the density of both makes them smaller
MASS, BALL_POSITION, BALL_VELOCITY, FACTOR = 1.0, 1.0, 30.0, 0.8
# the scales of the panels, in pixels: for a kpc, and for a km/s
PIXELS_PER_KPC, PIXELS_PER_KMS = 60.0, 1.5


def toy_densities():
    """The densities of the toy particle, of its positions, of its velocities and of both, that make the balls and the factor
    above: the mass over the volume of a ball (4/3 pi r^3), and the mass over the volume of the kernel (pi^3/6 times the cube
    of its radius in position and the cube of its radius in velocity)."""
    rho_position = MASS / (4 / 3 * np.pi * BALL_POSITION ** 3)
    rho_velocity = MASS / (4 / 3 * np.pi * BALL_VELOCITY ** 3)
    rho_both = MASS / (np.pi ** 3 / 6 * (FACTOR * BALL_POSITION) ** 3 * (FACTOR * BALL_VELOCITY) ** 3)
    return rho_position, rho_velocity, rho_both


def load_code(module=None):
    """What the figure is drawn from, in the module of the driver of the package that is installed (or ``module``, which is the
    one of the tests): the estimator of kernels of EnBiD, that is given the densities of a toy particle instead of those of
    EnBiD."""
    if module is None:
        module = importlib.import_module("ananke.KernelsDriver")       # (``from ananke import KernelsDriver`` is the class)

    def kernel(rho_position, rho_velocity, rho_both):
        calls = []

        def enbid(data, velocities=None, mass=None, name=None, caching=None, **keywords):
            calls.append(velocities is not None)
            if velocities is not None:
                return np.array([rho_both])
            return np.array([rho_position if len(calls) == 1 else rho_velocity])

        # (the estimator is the method of the class that its objects call, and it reads of its object a name, the caching and
        # the verbose)
        estimator = module.KernelsDriver._KernelsDriver__enbid_kernel_estimator
        with mock.patch.object(module.EnBiD, "enbid", enbid):
            kernels = estimator(SimpleNamespace(name="toy", caching=False, verbose=None), np.zeros((1, 3)), np.zeros((1, 3)),
                                np.array([MASS]), ngb=64)
        return kernels[0]
    return SimpleNamespace(kernel=kernel)


def neighbors(count, reach, turn):
    """Toy neighbors around a point, at the angles that the golden angle gives and at distances that grow with their number, as
    an array of shape (count, 2), so that the figure is the same on any machine."""
    k = np.arange(count)
    radius = reach * np.sqrt((k + 0.5) / count) * (0.75 + 0.25 * ((k * 0.7548776662466927) % 1.0))
    angle = turn + k * 2.399963229728653
    return np.stack([radius * np.cos(angle), radius * np.sin(angle)], axis=1)


def label(value, unit):
    return f"{value:.1f} {unit}"


def estimation(code):
    """The figure of how the kernel of a particle is made: the ball that holds its mass at the density of its positions, the
    one that holds it at the density of its velocities, and the kernel that the density of both scales them to."""
    kernel = code.kernel(*toy_densities())
    k_position, k_velocity = float(kernel[0]), float(kernel[1])
    # (the balls that the code scales are those of the densities: the radius of a ball of the mass at the density)
    rho_position, rho_velocity, _ = toy_densities()
    ball_position = float(np.cbrt(MASS / (4 / 3 * np.pi * rho_position)))
    ball_velocity = float(np.cbrt(MASS / (4 / 3 * np.pi * rho_velocity)))
    factor = k_position / ball_position
    top, bottom = 56, 226
    centers = [(115, 141), (340, 141), (565, 141)]
    body = []
    titles = [("1. EnBiD on the positions", "ball of radius $r_x$"), ("2. EnBiD on the velocities", "ball of radius $r_v$"),
              ("3. EnBiD on the phase space", "kernel of sizes $k_x$ and $k_v$")]
    for (cx, cy), (title, sub) in zip(centers, titles):
        body.append(f'<rect class="ghost" x="{cx - 95}" y="{top}" width="190" height="{bottom - top}" rx="8" '
                    f'stroke-width="0.5"/>')
        body.append(text(cx, 22, title, "th", "middle"))
        body.append(mtext(cx, 40, sub, "ts", "middle"))
    # between the panels, in the middle of the space between their edges: a circled plus for the two spaces that the third run
    # takes together, and a double arrow for the process that gives the kernel from the balls
    cy = centers[0][1]
    for (left, _), (right, _), sign in zip(centers, centers[1:], SIGNS):
        body.append(f'<text class="ts sign mt" x="{(left + right) / 2:.1f}" y="{cy + SIGN_DROP}" '
                    f'text-anchor="middle">{sign}</text>')
    # the neighbors, in the space of the positions and in that of the velocities
    for (cx, cy), turn, reach in [(centers[0], 0.4, 88), (centers[1], 1.9, 88)]:
        for dx, dy in neighbors(13, reach, turn):
            body.append(f'<circle class="dot" cx="{cx + dx:.1f}" cy="{cy + dy:.1f}" r="2.5"/>')
    # the balls, drawn with the radius of the ball in the scale of their panel
    r_x, r_v = ball_position * PIXELS_PER_KPC, ball_velocity * PIXELS_PER_KMS
    k_x, k_v = k_position * PIXELS_PER_KPC, k_velocity * PIXELS_PER_KMS
    for (cx, cy), radius, name, value in [(centers[0], r_x, "r_x", label(ball_position, "kpc")),
                                          (centers[1], r_v, "r_v", label(ball_velocity, "km/s"))]:
        body.append(f'<circle class="ring" cx="{cx}" cy="{cy}" r="{radius:.1f}"/>')
        body.append(f'<line class="edge" x1="{cx}" y1="{cy}" x2="{cx + radius:.1f}" y2="{cy}"/>')
        body.append(f'<circle class="s0" cx="{cx}" cy="{cy}" r="4.5"/>')
        body.append(mtext(cx + radius / 2, cy - 6, f"${name}$ = {value}", "ts ann", "middle"))
    # the kernel, in the plane of a position and a velocity, with the balls that it comes from
    cx, cy = centers[2]
    body.append(f'<line class="axis" x1="{cx - 92}" y1="{cy}" x2="{cx + 92}" y2="{cy}"/>')
    body.append(f'<line class="axis" x1="{cx}" y1="{cy - 78}" x2="{cx}" y2="{cy + 78}"/>')
    body.append(mtext(cx + 90, cy - 6, "$p_x$", "ts", "end"))
    body.append(mtext(cx + 6, cy - 66, "$v_x$"))
    body.append(f'<ellipse class="ring" cx="{cx}" cy="{cy}" rx="{r_x:.1f}" ry="{r_v:.1f}"/>')
    body.append(f'<ellipse class="fin b0" cx="{cx}" cy="{cy}" rx="{k_x:.1f}" ry="{k_v:.1f}"/>')
    body.append(f'<circle class="s0" cx="{cx}" cy="{cy}" r="4.5"/>')
    body.append(mtext(cx - k_x - 6, cy + k_v + 22, f"$k_x$ = {label(k_position, 'kpc')}", "ts ann"))
    body.append(mtext(cx - k_x - 6, cy + k_v + 38, f"$k_v$ = {label(k_velocity, 'km/s')}", "ts ann"))
    # what each panel says
    ball = ["the radius of the ball that holds the", "present-day mass $m$ of the particle at"]
    notes = [ball + ["the density of its positions"], ball + ["the density of its velocities"],
             [f"the two radii times one factor $f$ = {factor:.1f},", "so that the volume of the kernel,",
              "$\\pi^3$/6 $k_x^3 k_v^3$, holds $m$ at the", "density of both (6D)"]]
    for (cx, _), lines in zip(centers, notes):
        for j, line in enumerate(lines):
            body.append(mtext(cx, bottom + 22 + 16 * j, line, "ts", "middle"))
    legend_y = bottom + 22 + 16 * 4 + 22
    body += [f'<line class="ring" x1="15" y1="{legend_y - 4}" x2="43" y2="{legend_y - 4}"/>',
             text(51, legend_y, "a ball, at the density of the positions or of the velocities"),
             f'<line class="fin b0" x1="400" y1="{legend_y - 4}" x2="428" y2="{legend_y - 4}"/>',
             text(436, legend_y, "the kernel, which is what Galaxia is given")]
    total = legend_y + 20
    return (head(total, "How the kernel of a particle is made",
                 "Three steps, left to right, in which EnBiD gives the density of the positions of a particle, that of its "
                 "velocities and that of both. The first two give the radius of a ball that holds the present-day mass of the "
                 "particle, one in kpc and one in km/s. The third, on both together, rescales both radii by one factor, so "
                 "that the volume of the kernel in the phase space holds the mass at the density of both. The sizes of the "
                 "kernel are the two scaled radii.")
            + "\n".join(body) + "\n</svg>\n")


def figures(code=None):
    """The figures, as a dictionary of file names and contents, drawn from ``code`` (by default, that of the package that is
    installed)."""
    code = load_code() if code is None else code
    return {"kernels_estimation.svg": estimation(code)}


def main():
    for name, content in figures().items():
        (STATIC / name).write_text(content, encoding="utf-8")
        print(f"{STATIC / name}: {len(content)} bytes")


if __name__ == '__main__':
    main()
