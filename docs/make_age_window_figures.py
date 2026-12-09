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
Makes the figures of the age windows of the documentation, docs/source/_static/age_windows_*.svg:

    python docs/make_age_window_figures.py

Every curve is drawn from the code that makes the windows of the kernels (src/ananke/_age_windows.py, loaded from its file, as
it needs nothing but NumPy): a solid line is the weight of a window after the weights of every age are made to sum to 1, and a
dashed line is its profile before that. A test (src/tests/test_age_window_figures.py) draws the figures again and compares them
with the files of the repository, so that they cannot drift from the code, and when a change of the windows changes them this
script has to be run again.
"""
import importlib.util
import pathlib
import re
import sys
from xml.sax.saxutils import escape

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "docs" / "source" / "_static"

LEFT, RIGHT = 60, 640                                                 # the horizontal extent of the axes, of 680
# the colors of the windows, in the light mode and in the dark one
PALETTE = [("#257de0", "#338ced"), ("#f47230", "#e76624"), ("#00b894", "#00a888"),
           ("#f2a600", "#d28e05"), ("#ee7fac", "#e24d8b"), ("#6a4ce2", "#9887ef")]
INK, MUTED, RULE = ("#1a1a1a", "#efefef"), ("#666666", "#9c9c9c"), ("#c2c2c2", "#474747")
SURFACE, BORDER = ("#ffffff", "#0d1117"), ("#d3d1c7", "#30363d")


def load_age_windows():
    """The module of the age windows, loaded from its file."""
    path = ROOT / "src" / "ananke" / "_age_windows.py"
    spec = importlib.util.spec_from_file_location("_age_windows_of_the_figures", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module                                   # (a dataclass looks its module up)
    spec.loader.exec_module(module)
    return module


def style():
    """The CSS of a figure: what does not depend on the color mode, then the colors of the light mode and of the dark one."""
    def colors(mode):
        rules = [f".bg{{fill:{SURFACE[mode]};stroke:{BORDER[mode]}}}",
                 f".th{{fill:{INK[mode]}}}", f".ts{{fill:{MUTED[mode]}}}",
                 f".axis{{stroke:{RULE[mode]}}}", f".edge{{stroke:{MUTED[mode]}}}",
                 f".dot{{fill:{SURFACE[mode]};stroke:{INK[mode]}}}",
                 f".ann{{stroke:{SURFACE[mode]}}}"]
        rules += [f".b{k}{{stroke:{colors_k[mode]}}}" for k, colors_k in enumerate(PALETTE)]
        rules += [f".s{k}{{fill:{colors_k[mode]};stroke:{colors_k[mode]}}}" for k, colors_k in enumerate(PALETTE)]
        return rules
    fixed = ['text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}',
             ".th{font-size:14px;font-weight:500}", ".ts{font-size:12px}",
             ".ann{paint-order:stroke;stroke-width:3px;stroke-linejoin:round}", ".axis{stroke-width:0.5}", ".edge{stroke-width:0.5;stroke-dasharray:3 3}", ".dot{stroke-width:1}",
             ".fin{fill:none;stroke-width:2.2;stroke-linejoin:round;stroke-linecap:round}",
             ".raw{fill:none;stroke-width:1.4;stroke-dasharray:5 3;stroke-linecap:round}"]
    return "\n".join(fixed + colors(0) + ["@media (prefers-color-scheme:dark){"] + colors(1) + ["}"])


def simplify(points, tolerance=0.25):
    """The points of a curve without those that a straight line gets within ``tolerance`` of (Ramer-Douglas-Peucker)."""
    points = np.asarray(points, dtype=float)
    if len(points) < 3:
        return points
    start, end = points[0], points[-1]
    chord = end - start
    length = np.hypot(*chord)
    if length:
        distance = np.abs(chord[0] * (points[:, 1] - start[1]) - chord[1] * (points[:, 0] - start[0])) / length
    else:
        distance = np.hypot(*(points - start).T)
    i = int(np.argmax(distance))
    if distance[i] > tolerance:
        return np.vstack([simplify(points[:i + 1], tolerance)[:-1], simplify(points[i:], tolerance)])
    return np.vstack([start, end])


def polyline(points, classes):
    text = " ".join(f"{x:.1f},{y:.1f}" for x, y in simplify(points))
    return f'<polyline class="{classes}" points="{text}"/>'


def figure(bins, x_range, title, description, panels, annotate=False):
    """
    The SVG of ``bins`` (an ``AgeBins``) over ``x_range``, with a panel for each ``(kind, name)`` or ``(kind, name, reach)`` of
    ``panels``: the strip of the bins with their nodes and edges, the windows of each kind, and a legend. ``annotate`` writes the weight of the two
    windows that meet at each edge, when it is not one half.
    """
    x0, x1 = x_range
    sx = lambda x: LEFT + (x - x0) * (RIGHT - LEFT) / (x1 - x0)
    K, edges = bins.size, bins.edges
    # (the edges are in the grid, with the ages just below them, so that the steps of a piecewise constant window are vertical,
    # and so are the nodes, so that the peaks of the windows are drawn up to 1 and not to a point that the simplification kept)
    grid = np.unique(np.concatenate([np.linspace(x0, x1, 171), edges, edges - 1e-9, bins.nodes]))
    body = []

    strip_y, strip_h = 56, 22
    for k in range(K):
        lower = x0 if k == 0 else edges[k - 1]
        upper = x1 if k == K - 1 else edges[k]
        body.append(f'<rect class="s{k}" x="{sx(lower):.1f}" y="{strip_y}" width="{sx(upper) - sx(lower):.1f}" '
                    f'height="{strip_h}" fill-opacity="0.2" stroke-width="0.5"/>')
        body.append(f'<text class="ts" x="{(sx(lower) + sx(upper)) / 2:.1f}" y="{strip_y + strip_h + 16}" '
                    f'text-anchor="middle">bin {k + 1}</text>')
        body.append(f'<circle class="s{k}" cx="{sx(bins.nodes[k]):.1f}" cy="{strip_y + strip_h / 2}" r="4"/>')
        body.append(f'<text class="ts" x="{sx(bins.nodes[k]):.1f}" y="{strip_y - 8}" text-anchor="middle">n{k + 1}</text>')
    edge_labels = []
    for i, edge in enumerate(edges):
        edge_labels.append(f'<text class="ts" x="{sx(edge) + 4:.1f}" y="{strip_y - 8}">e{i + 1}</text>')

    top = strip_y + strip_h + 44
    height = 56
    gap = 30
    bottom = top + len(panels) * (height + gap) - gap + 10
    verticals = [f'<line class="edge" x1="{sx(e):.1f}" y1="{strip_y - 2}" x2="{sx(e):.1f}" y2="{bottom}"/>' for e in edges]

    for p, (kind, name, *rest) in enumerate(panels):
        reach = rest[0] if rest else 1.0
        y0 = top + p * (height + gap)
        base = y0 + height
        yy = lambda v: base - v * height
        body.append(f'<text class="th" x="{LEFT}" y="{y0 - 12}">{escape(name)}</text>')
        body.append(f'<line class="axis" x1="{LEFT}" y1="{base}" x2="{RIGHT}" y2="{base}"/>')
        if kind != "piecewise_constant":
            body.append(f'<line class="axis" x1="{LEFT}" y1="{yy(0.5):.1f}" x2="{RIGHT}" y2="{yy(0.5):.1f}" '
                        f'stroke-dasharray="2 3"/>')
        for value, label in ((1.0, "1"), (0.5, "0.5"), (0.0, "0")):
            body.append(f'<text class="ts" x="{LEFT - 8}" y="{yy(value) + 4:.1f}" text-anchor="end">{label}</text>')
        weights, profiles = bins.weights(grid, kind, reach=reach), bins.profiles(grid, kind, reach=reach)
        for k in range(K):
            if kind != "piecewise_constant":
                body.append(polyline([(sx(x), yy(v)) for x, v in zip(grid, profiles[:, k])], f"raw b{k}"))
        for k in range(K):
            body.append(polyline([(sx(x), yy(v)) for x, v in zip(grid, weights[:, k])], f"fin b{k}"))
        if kind != "piecewise_constant":
            at_edges = bins.weights(edges, kind, reach=reach)
            for i, edge in enumerate(edges):
                value = at_edges[i, i]
                body.append(f'<circle class="dot" cx="{sx(edge):.1f}" cy="{yy(value):.1f}" r="3.5"/>')
                if annotate and abs(value - 0.5) > 0.005:
                    right = i < len(edges) / 2
                    body.append(f'<text class="ts ann" x="{sx(edge) + (8 if right else -8):.1f}" y="{yy(value) + 16:.1f}" '
                                f'text-anchor="{"start" if right else "end"}">{value:.2f}</text>')

    axis_y = bottom + 18
    for tick in range(int(np.ceil(x0)), int(np.floor(x1)) + 1):
        body.append(f'<line class="axis" x1="{sx(tick):.1f}" y1="{bottom + 4}" x2="{sx(tick):.1f}" y2="{bottom + 8}"/>')
        body.append(f'<text class="ts" x="{sx(tick):.1f}" y="{axis_y + 6}" text-anchor="middle">{tick}</text>')
    body.append(f'<text class="ts" x="{RIGHT}" y="{axis_y + 24}" text-anchor="end">age</text>')
    legend_y = axis_y + 40
    body.append(f'<line class="fin b0" x1="{LEFT}" y1="{legend_y - 4}" x2="{LEFT + 28}" y2="{legend_y - 4}"/>')
    body.append(f'<text class="ts" x="{LEFT + 36}" y="{legend_y}">weight: the window, after the weights of an age are made '
                f'to sum to 1</text>')
    body.append(f'<line class="raw b0" x1="{LEFT}" y1="{legend_y + 18}" x2="{LEFT + 28}" y2="{legend_y + 18}"/>')
    body.append(f'<text class="ts" x="{LEFT + 36}" y="{legend_y + 22}">profile: before that, 1/2 at the two edges of '
                f'the bin</text>')
    total = legend_y + 34

    # (no width and no height, only the viewBox: the figure takes the width of what it is shown in, instead of its own 680)
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 680 {total}" role="img" '
            f'aria-labelledby="title desc">\n<title id="title">{escape(title)}</title>\n'
            f'<desc id="desc">{escape(description)}</desc>\n'
            f'<style>\n{style()}\n</style>\n<rect class="bg" x="0.5" y="0.5" width="679" height="{total - 1}" rx="6"/>\n'
            f'<text class="th" x="{LEFT}" y="28">{escape(title)}</text>\n')
    return head + "\n".join(verticals + edge_labels + body) + "\n</svg>\n"


def figures():
    """The figures, as a dictionary of file names and contents."""
    windows = load_age_windows()
    return {
        "age_windows_edges.svg": figure(
            windows.AgeBins.from_edges([2.0, 3.0, 4.8, 6.2, 7.2]), (0.5, 9.0),
            "Five edges make six bins, and the windows of their ages",
            "Six bins from five edges, with a node at the middle of each. The piecewise constant, hat and gaussian windows of "
            "each bin are 1/2 at the two edges of the bin, and the two windows that meet at an edge are equal there.",
            [("piecewise_constant", "Piecewise constant"), ("hat", "Hat"), ("gaussian", "Gaussian")]),
        "age_windows_uneven.svg": figure(
            windows.AgeBins.from_edges([0.0, 1.0, 4.0, 5.0]), (-1.5, 6.5),
            "A bin three times wider than its neighbors reaches no further than they do",
            "Hat and gaussian windows of the bins between the edges 0, 1, 4 and 5. The windows are 1/2 at the edges, and at an "
            "edge they hand over to each other over the width of the narrower of the two bins, so that the wide window is "
            "flat, at 1, between its two edges. With half that reach the handing over is quicker.",
            [("hat", "Hat"), ("hat", "Hat, with a reach of 0.5", 0.5), ("gaussian", "Gaussian")], annotate=True),
        "age_windows_nodes.svg": figure(
            windows.AgeBins.from_nodes([0.0, 1.0, 3.0, 4.0]), (-1.5, 5.5),
            "Four nodes make four bins: the edges are the middles between the nodes",
            "Piecewise constant and hat windows of the bins of the nodes 0, 1, 3 and 4, with their edges at 0.5, 2 and 3.5.",
            [("piecewise_constant", "Piecewise constant"), ("hat", "Hat")]),
    }


def main():
    for name, content in figures().items():
        (STATIC / name).write_text(content, encoding="utf-8")
        print(f"{STATIC / name}: {len(content)} bytes")


if __name__ == '__main__':
    main()
