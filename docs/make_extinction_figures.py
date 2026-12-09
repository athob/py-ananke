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
Makes the figures of the extinction of the documentation, docs/source/_static/extinction_*.svg:

    python docs/make_extinction_figures.py

It needs the package installed, as the curves are drawn from its code: the defaults of the dust (src/ananke/_constants.py), the
interpolator of the maps of sightlines (src/ananke/utils.py) and the universal law of extinction
(src/ananke/_default_extinction_coeff.py). The meshes of triangles are those of scipy.spatial.Delaunay, that the interpolators
of the package make. A test (src/tests/test_extinction_figures.py) draws the figures again and compares them with the files of
the repository, so that they cannot drift from the code, and when a change of the code changes them this script has to be run
again.
"""
import importlib.util
import pathlib
import sys
from types import SimpleNamespace
from xml.sax.saxutils import escape

import numpy as np
from scipy import spatial

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "docs" / "source" / "_static"


def load_module(name, path):
    """The module of a file, loaded from it."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# the colors and the curves of the figures of the age windows, that these figures share
SHARED = load_module("_age_window_figures_of_the_extinction_figures", ROOT / "docs" / "make_age_window_figures.py")
PALETTE, INK, MUTED, RULE, SURFACE, BORDER = (SHARED.PALETTE, SHARED.INK, SHARED.MUTED, SHARED.RULE, SHARED.SURFACE,
                                              SHARED.BORDER)
polyline = SHARED.polyline
# the colors of the boxes of the schematic, as those of the pipeline of docs/source/_static/pipeline.svg
GRAY = ("#F1EFE8", "#5F5E5A", "#444441"), ("#444441", "#B4B2A9", "#D3D1C7")      # fill, line, text; light mode, then dark
PURPLE = ("#EEEDFE", "#534AB7", "#3C3489"), ("#3C3489", "#AFA9EC", "#CECBF6")
SCHEMATIC_MUTED = ("#5F5E5A", "#B4B2A9")


def load_code():
    """What the figures are drawn from, in the package that is installed."""
    from ananke import _constants, _default_extinction_coeff, utils
    return SimpleNamespace(
        Q_DUST=_constants.Q_DUST, TOTAL_TO_SELECTIVE=_constants.TOTAL_TO_SELECTIVE,
        universal_extinction_law=_default_extinction_coeff.universal_extinction_law,
        LinearLOSGridInterpolatorExtrapolator=utils.LinearLOSGridInterpolatorExtrapolator)


def style():
    """The CSS of a figure: what does not depend on the color mode, then the colors of the light mode and of the dark one."""
    def colors(mode):
        rules = [f".bg{{fill:{SURFACE[mode]};stroke:{BORDER[mode]}}}",
                 f".th{{fill:{INK[mode]}}}", f".ts{{fill:{MUTED[mode]}}}", f".ann{{stroke:{SURFACE[mode]}}}",
                 f".axis{{stroke:{RULE[mode]}}}", f".edge{{stroke:{MUTED[mode]}}}",
                 f".gray rect{{fill:{GRAY[mode][0]};stroke:{GRAY[mode][1]}}}", f".gray .th{{fill:{GRAY[mode][2]}}}",
                 f".gray .ts{{fill:{GRAY[mode][1]}}}",
                 f".purple rect{{fill:{PURPLE[mode][0]};stroke:{PURPLE[mode][1]}}}", f".purple .th{{fill:{PURPLE[mode][2]}}}",
                 f".purple .ts{{fill:{PURPLE[mode][1]}}}",
                 f".knob rect{{fill:{SURFACE[mode]};stroke:{SCHEMATIC_MUTED[mode]}}}", f".knob .th{{fill:{INK[mode]}}}",
                 f".knob .ts{{fill:{MUTED[mode]}}}",
                 f".arr{{stroke:{SCHEMATIC_MUTED[mode]}}}", f".dash{{stroke:{SCHEMATIC_MUTED[mode]}}}",
                 f"#arrow path{{stroke:{SCHEMATIC_MUTED[mode]}}}",
                 f".sw-gray{{fill:{GRAY[mode][0]};stroke:{GRAY[mode][1]}}}",
                 f".sw-purple{{fill:{PURPLE[mode][0]};stroke:{PURPLE[mode][1]}}}",
                 f".sw-knob{{fill:{SURFACE[mode]};stroke:{SCHEMATIC_MUTED[mode]}}}",
                 f".out{{fill:{MUTED[mode]};stroke:none}}", f".hull{{fill:{MUTED[mode]};stroke:none}}",
                 f".dot{{fill:{SURFACE[mode]};stroke:{INK[mode]}}}", f".query{{stroke:{INK[mode]}}}",
                 f".tri{{stroke:{MUTED[mode]}}}", f".ring{{stroke:{MUTED[mode]}}}", f".ray{{stroke:{INK[mode]}}}",
                 f".ghost{{fill:none;stroke:{MUTED[mode]}}}", f".observer{{fill:{INK[mode]};stroke:{SURFACE[mode]}}}"]
        rules += [f".b{k}{{stroke:{colors_k[mode]}}}" for k, colors_k in enumerate(PALETTE)]
        rules += [f".s{k}{{fill:{colors_k[mode]};stroke:{colors_k[mode]}}}" for k, colors_k in enumerate(PALETTE)]
        return rules
    fixed = ['text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}',
             ".th{font-size:14px;font-weight:500}", ".ts{font-size:12px}",
             ".ann{paint-order:stroke;stroke-width:3px;stroke-linejoin:round}",
             '.m{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace}',
             ".axis{stroke-width:0.5}", ".edge{stroke-width:0.5;stroke-dasharray:3 3}", ".dot{stroke-width:1}",
             ".arr{stroke-width:1.5;fill:none;marker-end:url(#arrow)}",
             ".dash{stroke-width:1;stroke-dasharray:4 3;fill:none;marker-end:url(#arrow)}",
             ".knob rect{stroke-dasharray:4 3}", ".sw-knob{stroke-dasharray:4 3}",
             ".out{fill-opacity:0.12}", ".hull{fill-opacity:0.08}",
             ".tri{stroke-width:0.8;fill:none}", ".ring{stroke-width:0.8;stroke-dasharray:4 3;fill:none}",
             ".ray{stroke-width:1.2;stroke-dasharray:5 3;fill:none}", ".ghost{stroke-width:1}", ".observer{stroke-width:1}",
             ".fin{fill:none;stroke-width:2.2;stroke-linejoin:round;stroke-linecap:round}",
             ".thin{fill:none;stroke-width:1.2;stroke-linejoin:round}",
             ".query{fill:none;stroke-width:2.6;stroke-linejoin:round;stroke-linecap:round}"]
    return "\n".join(fixed + colors(0) + ["@media (prefers-color-scheme:dark){"] + colors(1) + ["}"])


def head(total, title, description):
    # (no width and no height, only the viewBox: the figure takes the width of what it is shown in, instead of its own 680)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 680 {total}" role="img" aria-labelledby="title desc">\n'
            f'<title id="title">{escape(title)}</title>\n<desc id="desc">{escape(description)}</desc>\n'
            f'<style>\n{style()}\n</style>\n'
            f'<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
            f'<path d="M2 1L8 5L2 9" fill="none" stroke="#5F5E5A" stroke-width="1.5" stroke-linecap="round" '
            f'stroke-linejoin="round"/></marker></defs>\n'
            f'<rect class="bg" x="0.5" y="0.5" width="679" height="{total - 1}" rx="10"/>\n')


def text(x, y, content, classes="ts", anchor="start"):
    x = f"{x:.1f}" if isinstance(x, float) else x
    y = f"{y:.1f}" if isinstance(y, float) else y
    return f'<text class="{classes}" x="{x}" y="{y}" text-anchor="{anchor}">{escape(content)}</text>'


def box(kind, x, y, width, height, lines, first=22, step=17):
    """A box of a schematic: ``lines`` are ``(classes, content)``, from its top, the first being its title."""
    body = [f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="8" stroke-width="0.5"/>']
    for i, (classes, content) in enumerate(lines):
        body.append(text(x + width / 2, y + first + step * i, content, classes, "middle"))
    return f'<g class="{kind}">' + "".join(body) + "</g>"


# -- the steps from a column density to a magnitude ----------------------------------------------------------

def chain(code):
    """The schematic of what the extinction makes of a column density: the steps, the parameters that set them, their defaults."""
    q_dust, r_v = repr(code.Q_DUST), repr(code.TOTAL_TO_SELECTIVE)
    width, step_x, top, height = 122, 132, 104, 66
    xs = [15 + step_x * i for i in range(5)]
    body = [box("gray", 15, 14, 210, 54, [("th", "Your particles"), ("ts m", "log10_NH"), ("ts", "decimal log of N_H, in cm^-2")], 20, 16),
            box("gray", 243, 14, 210, 54, [("th", "A dust map of the Milky Way"), ("ts m", "mw_model"),
                                           ("ts", "for example 'Marshall2006'")], 20, 16),
            f'<line class="arr" x1="60" y1="70" x2="60" y2="{top - 2}"/>',
            f'<path class="arr" d="M348 70V88H108V{top - 2}"/>']
    stages = [
        [("th m", "col_NH"), ("ts", "N_H of the star,"), ("ts", "in cm^-2")],
        [("th m", "E(B-V)"), ("ts", "reddening:"), ("ts", "col_NH / q_dust")],
        [("th m", "A_0"), ("ts", "extinction:"), ("ts", "x total_to_selective")],
        [("th m", "A_<band>"), ("ts", "extinction per band:"), ("ts", "x its coefficient")],
        [("th", "Magnitudes"), ("ts", "intrinsic + distance"), ("ts", "modulus + A_<band>")]]
    for i, (x, lines) in enumerate(zip(xs, stages)):
        body.append(box("purple", x, top, width, height, lines))
        if i:
            body.append(f'<line class="arr" x1="{x - 8}" y1="{top + height / 2}" x2="{x - 1}" y2="{top + height / 2}"/>')
    knob_y, knob_h = top + height + 40, 58
    knobs = [  # (stage, x, width, x of the connector, lines)
        (0, 15, 170, 76, [("ts m", "spherical_interpolation"), ("ts m", "no_extrapolation"), ("ts", "how it is interpolated")]),
        (1, 195, 110, 240, [("ts m", "q_dust"), ("ts", "N_H / E(B-V)"), ("ts", f"default {q_dust}")]),
        (2, 315, 150, 360, [("ts m", "total_to_selective"), ("ts", "A_V / E(B-V)"), ("ts", f"default {r_v}")]),
        (3, 475, 170, 500, [("ts m", "extinction_coeff"), ("ts", "default: the law of the"), ("ts", "photometric system")])]
    for _, x, w, connector, lines in knobs:
        body.append(box("knob", x, knob_y, w, knob_h, lines, 18, 16))
        body.append(f'<line class="dash" x1="{connector}" y1="{knob_y - 2}" x2="{connector}" y2="{top + height + 2}"/>')
    legend_y = knob_y + knob_h + 26
    body += [f'<rect class="sw-gray" x="15" y="{legend_y - 10}" width="14" height="14" rx="3" stroke-width="0.5"/>',
             text(37, legend_y + 2, "what you give"),
             f'<rect class="sw-purple" x="150" y="{legend_y - 10}" width="14" height="14" rx="3" stroke-width="0.5"/>',
             text(172, legend_y + 2, "what py-ananke makes"),
             f'<rect class="sw-knob" x="330" y="{legend_y - 10}" width="14" height="14" rx="3" stroke-width="0.5"/>',
             text(352, legend_y + 2, "a parameter, set with e_params")]
    total = legend_y + 20
    return (head(total, "What the extinction makes of a column density",
                 "Left to right: the column density of hydrogen at each star, from the column densities of the particles or from "
                 "a dust map, is divided by q_dust to give the reddening E(B-V), multiplied by total_to_selective to give the "
                 "reference extinction A_0, multiplied by the coefficient of each band to give its extinction, which is added to "
                 "its magnitude. The parameters that set each step are below it.")
            + "\n".join(body) + "\n</svg>\n")


# -- the mesh of the column densities of the particles --------------------------------------------------------

# the two cases of the figure: the observer among the particles, as in a survey of the inside of a galaxy, and far from them, as
# in a survey of a galaxy nearby; and, for each, where the star that is beyond the particles is (a distance, in kpc, and a
# direction, in radians) and the distances, from the observer, between which the center of the triangle of the star inside is
PARTICLE_CASES = {"inside": SimpleNamespace(beyond=(2.9, -0.55), center_range=(1.3, 2.0)),
                  "distant": SimpleNamespace(beyond=(5.3, 0.14), center_range=(2.0, 9.0))}


def toy_particles(case):
    """The toy particles of a case, in the plane: a position in kpc, as an array of shape (N, 2), and their column density, in
    1e22 cm^-2, that grows with the distance and with a direction. The observer is at the origin. In the case ``"inside"`` the
    particles are around the observer, in the other they are in a cloud that is far from it. They are given by formulas, for
    the figure to be the same on any machine."""
    if case == "inside":
        k = np.arange(26)
        radius = np.sqrt(0.9 ** 2 + ((k * 0.7548776662466927) % 1.0) * (2.2 ** 2 - 0.9 ** 2))
        angle = 0.3 + k * 2.399963229728653
        positions = np.stack([radius * np.cos(angle), radius * np.sin(angle)], axis=1)
    else:
        k = np.arange(22)
        radius = 1.5 * np.sqrt(((k + 0.5) * 0.6180339887498949) % 1.0)
        angle = 0.7 + k * 2.399963229728653
        positions = np.array([3.4, 0.3]) + np.stack([radius * np.cos(angle), 0.75 * radius * np.sin(angle)], axis=1)
    radius, angle = np.hypot(*positions.T), np.arctan2(positions[:, 1], positions[:, 0])
    values = 0.3 * radius * (1.0 + 0.4 * np.cos(angle - 0.9))
    return np.round(positions, 2), np.round(values, 2)


def particles_mesh(case):
    """What the figure of the particles draws for a case: the particles and the observer, with no dust, their Delaunay
    triangulation, a star inside of a triangle and a star beyond them."""
    positions, values = toy_particles(case)
    points = np.vstack([[0.0, 0.0], positions])
    corner_values = np.concatenate([[0.0], values])
    triangulation = spatial.Delaunay(points)
    # the star inside: in the best of the triangles of three particles (not touching the observer) whose center is in the
    # range of distances of the case, the best being the largest, weighted by how close it is to an equilateral triangle
    candidates = [i for i, triangle in enumerate(triangulation.simplices) if 0 not in triangle]
    corner_points = points[triangulation.simplices[candidates]]
    centers = np.linalg.norm(corner_points.mean(axis=1), axis=1)
    u, v = corner_points[:, 1] - corner_points[:, 0], corner_points[:, 2] - corner_points[:, 0]
    areas = 0.5 * np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0])
    squares = (u ** 2).sum(axis=1) + (v ** 2).sum(axis=1) + ((v - u) ** 2).sum(axis=1)
    areas = areas * (4 * np.sqrt(3) * areas / squares) ** 2      # (the quality 4 sqrt(3) area / squares is 1 for an equilateral triangle)
    low, high = PARTICLE_CASES[case].center_range
    areas[(centers < low) | (centers > high)] = 0.0
    corners = triangulation.simplices[candidates[int(np.argmax(areas))]]
    weights = np.array([0.5, 0.3, 0.2])
    inside = weights @ points[corners]
    # the star beyond: where its line of sight leaves the hull of the points, and the value that it takes there
    distance, angle = PARTICLE_CASES[case].beyond
    direction = np.array([np.cos(angle), np.sin(angle)])
    beyond = distance * direction
    exit_alpha, exit_value = None, None
    for a, b in triangulation.convex_hull:                  # (the edges of the hull)
        edge = points[b] - points[a]
        alpha, s = np.linalg.solve(np.array([direction, -edge]).T, points[a])     # alpha * direction = a + s * (b - a)
        if alpha > 1e-9 and 0.0 <= s <= 1.0:                # (the edges that the observer is a corner of give alpha = 0)
            exit_alpha, exit_value = alpha, (1.0 - s) * corner_values[a] + s * corner_values[b]
    return SimpleNamespace(positions=positions, values=values, points=points, corner_values=corner_values,
                           triangulation=triangulation, corners=corners, weights=weights, inside=inside,
                           inside_value=float(weights @ corner_values[corners]), beyond=beyond,
                           exit_point=exit_alpha * direction, exit_value=exit_value)


def particles(code):
    """The mesh of the column densities of particles, in two dimensions, in two cases: the triangles that the particles make, a
    star in one of them, and a star beyond them."""
    scale, cy = 38.0, 160.0
    body = []
    for case, cx, title, title_x in (("inside", 102.0, "Observer in the galaxy", 15),
                                     ("distant", 232.0, "Observer far from it", 228)):
        mesh = particles_mesh(case)
        sx, sy = (lambda x, cx=cx: cx + scale * x), (lambda y: cy - scale * y)
        body.append(text(title_x, 28, title, "th"))
        edges = set()
        for simplex in mesh.triangulation.simplices:
            for i in range(3):
                edges.add(tuple(sorted((int(simplex[i]), int(simplex[(i + 1) % 3])))))
        for a, b in sorted(edges):
            body.append(f'<line class="tri" x1="{sx(mesh.points[a][0]):.1f}" y1="{sy(mesh.points[a][1]):.1f}" '
                        f'x2="{sx(mesh.points[b][0]):.1f}" y2="{sy(mesh.points[b][1]):.1f}"/>')
        corners = " ".join(f"{sx(mesh.points[c][0]):.1f},{sy(mesh.points[c][1]):.1f}" for c in mesh.corners)
        body.append(f'<polygon class="s0" points="{corners}" fill-opacity="0.2" stroke-width="1.2"/>')
        for x, y in mesh.positions:
            body.append(f'<circle class="s0" cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="3"/>')
        body.append(f'<line class="ray" x1="{cx}" y1="{cy}" x2="{sx(mesh.beyond[0]):.1f}" y2="{sy(mesh.beyond[1]):.1f}"/>')
        body.append(f'<polygon class="observer" points="{cx},{cy - 6} {cx + 6},{cy} {cx},{cy + 6} {cx - 6},{cy}"/>')
        body.append(text(cx - 9, cy + 18, "0", "ts ann", "middle"))
        body.append(f'<circle class="dot" cx="{sx(mesh.exit_point[0]):.1f}" cy="{sy(mesh.exit_point[1]):.1f}" r="3.5"/>')
        body.append(f'<circle class="s1" cx="{sx(mesh.inside[0]):.1f}" cy="{sy(mesh.inside[1]):.1f}" r="5.5"/>')
        body.append(f'<circle class="s1" cx="{sx(mesh.beyond[0]):.1f}" cy="{sy(mesh.beyond[1]):.1f}" r="5.5"/>')
    # the key, on the right
    kx, ky = 450, 44
    entries = [
        ("dot s0", ["a particle: a corner of the", "triangles of a Delaunay mesh"]),
        ("observer", ["the observer, a corner too,", "with no dust (0)"]),
        ("tri", ["the triangles fill the space", "between the corners"]),
        ("star", ["a star: inside of a triangle its N_H", "is the average of the three corners,", "weighted by how close it is to each"]),
        ("exit", ["a star beyond the particles: the value", "where its line of sight leaves the", "mesh (nan with no_extrapolation)"])]
    y = ky
    for kind, lines in entries:
        if kind == "dot s0":
            body.append(f'<circle class="s0" cx="{kx}" cy="{y - 4}" r="3"/>')
        elif kind == "observer":
            body.append(f'<polygon class="observer" points="{kx},{y - 10} {kx + 6},{y - 4} {kx},{y + 2} {kx - 6},{y - 4}"/>')
        elif kind == "tri":
            body.append(f'<polygon class="s0" points="{kx - 6},{y + 1} {kx + 6},{y + 1} {kx},{y - 10}" fill-opacity="0.2" stroke-width="1.2"/>')
        elif kind == "star":
            body.append(f'<circle class="s1" cx="{kx}" cy="{y - 4}" r="5.5"/>')
        else:
            body.append(f'<circle class="dot" cx="{kx}" cy="{y - 4}" r="3.5"/>')
        for i, line in enumerate(lines):
            body.append(text(kx + 16, y + 16 * i, line))
        y += 16 * len(lines) + 10
    total = 290
    return (head(total, "The mesh of triangles of the column densities of the particles",
                 "In two dimensions, two cases of particles joined with the observer by a Delaunay mesh of triangles. In the "
                 "first, the observer is among the particles, as in a survey of the inside of a galaxy. In the second, the "
                 "observer is far from the particles, as in a survey of a galaxy nearby. The observer has no dust, a column "
                 "density of 0. A star inside of a triangle has the average of the column densities of its three corners, "
                 "weighted by its position in the triangle. A star beyond the particles takes the value where its line of "
                 "sight, from the observer, leaves the mesh.")
            + "\n".join(body) + "\n</svg>\n")


# -- the mesh of the column densities of a map of sightlines ---------------------------------------------------

# a toy map: the (longitude, latitude), in degrees, of each of its sightlines, and the distance, in kpc, of the last bin and
# the column density, in 1e22 cm^-2, that the sightline tends to
TOY_SIGHTLINES = [((0.4, -1.9), 2.5, 1.0), ((3.6, -2.4), 2.0, 1.3), ((7.4, -2.0), 2.5, 1.1), ((10.4, -0.6), 3.0, 0.9),
                  ((1.2, 0.8), 2.0, 1.2), ((4.5, 0.2), 2.5, 1.5), ((8.1, 0.1), 1.5, 1.0), ((2.6, 2.6), 2.5, 1.2),
                  ((6.0, 2.3), 2.0, 0.8), ((9.6, 2.5), 2.5, 1.0)]
TOY_STARS = {"inside": (6.1, 1.0), "outside": (12.6, 1.4)}       # (longitude, latitude) of the stars, in degrees
TOY_STAR_DISTANCE = 1.25                                         # the distance of the star inside for which the profiles are read
TOY_DISTANCES = np.linspace(0.0, 3.0, 121)


def toy_bins(sightline):
    """The bins of a sightline of the toy map, as (distance in kpc, column density in 1e22 cm^-2)."""
    _, last, tends_to = TOY_SIGHTLINES[sightline]
    distances = np.arange(0.5, last + 1e-9, 0.5)
    return distances, np.round(tends_to * (1.0 - np.exp(-distances / 1.3)), 3)


def cartesian(longitude, latitude, distances):
    lon, lat = np.radians(longitude), np.radians(latitude)
    return np.stack([distances * np.cos(lat) * np.cos(lon), distances * np.sin(lon) * np.cos(lat),
                     distances * np.sin(lat)], axis=-1)


def toy_interpolator(code, no_extrapolation):
    """The interpolator that the driver makes of the toy map, for its column densities in 1e22 cm^-2."""
    rows = [(i, lon, lat, d, n) for i, ((lon, lat), _, _) in enumerate(TOY_SIGHTLINES) for d, n in zip(*toy_bins(i))]
    ids, lons, lats, dists, values = (np.array(column) for column in zip(*rows))
    return code.LinearLOSGridInterpolatorExtrapolator(lons, lats, dists, values, sightlines=ids,
                                                      extrapolator=not no_extrapolation)


def toy_profiles(code, no_extrapolation):
    """The column density of each star of the toy map along its line of sight, at the distances of TOY_DISTANCES."""
    interpolator = toy_interpolator(code, no_extrapolation)
    return {name: interpolator(cartesian(lon, lat, TOY_DISTANCES)) for name, (lon, lat) in TOY_STARS.items()}


def toy_triangle():
    """The triangle of sightlines that holds the star inside, as the numbers of its sightlines and the weights of the star in it,
    in the triangulation of the sightlines in longitude and latitude."""
    lonlat = np.array([position for position, _, _ in TOY_SIGHTLINES])
    triangulation = spatial.Delaunay(lonlat)
    simplex = int(triangulation.find_simplex(TOY_STARS["inside"]))
    transform = triangulation.transform[simplex]
    weights = transform[:2] @ (np.array(TOY_STARS["inside"]) - transform[2])
    return triangulation, simplex, triangulation.simplices[simplex], np.append(weights, 1.0 - weights.sum())


def sightlines(code):
    """The mesh of a map of sightlines: their triangles on the sky, a star in one, and the profiles that its column density is
    the average of; a star outside of the map; and what is there beyond the last bins."""
    triangulation, _, corners, _ = toy_triangle()
    lonlat = triangulation.points
    lon0, lon1, lat0, lat1 = -0.5, 13.5, -3.4, 3.6
    sky_left, sky_right, sky_top = 40.0, 320.0, 40.0
    sx = lambda lon: sky_left + (lon - lon0) * (sky_right - sky_left) / (lon1 - lon0)
    scale = (sky_right - sky_left) / (lon1 - lon0)
    sy = lambda lat: sky_top + (lat1 - lat) * scale
    sky_bottom = sy(lat0)
    body = [text(sky_left, sky_top - 16, "The sky, with the sightlines of a map", "th")]
    hull = " ".join(f"{sx(lonlat[i][0]):.1f},{sy(lonlat[i][1]):.1f}" for i in spatial.ConvexHull(lonlat).vertices)
    body.append(f'<polygon class="hull" points="{hull}"/>')
    edges = set()
    for simplex in triangulation.simplices:
        for i in range(3):
            edges.add(tuple(sorted((int(simplex[i]), int(simplex[(i + 1) % 3])))))
    for a, b in sorted(edges):
        body.append(f'<line class="tri" x1="{sx(lonlat[a][0]):.1f}" y1="{sy(lonlat[a][1]):.1f}" '
                    f'x2="{sx(lonlat[b][0]):.1f}" y2="{sy(lonlat[b][1]):.1f}"/>')
    triangle = " ".join(f"{sx(lonlat[c][0]):.1f},{sy(lonlat[c][1]):.1f}" for c in corners)
    body.append(f'<polygon class="s5" points="{triangle}" fill-opacity="0.12" stroke-width="0"/>')
    colors = {int(c): k for k, c in enumerate(corners)}
    for i, (lon, lat) in enumerate(lonlat):
        if i in colors:
            body.append(f'<circle class="s{colors[i]}" cx="{sx(lon):.1f}" cy="{sy(lat):.1f}" r="4"/>')
        else:
            body.append(f'<circle class="ghost" cx="{sx(lon):.1f}" cy="{sy(lat):.1f}" r="3"/>')
    star, outside = TOY_STARS["inside"], TOY_STARS["outside"]
    body.append(f'<circle class="query" cx="{sx(star[0]):.1f}" cy="{sy(star[1]):.1f}" r="5" fill="none" stroke-width="2"/>')
    body.append(f'<circle class="s3" cx="{sx(outside[0]):.1f}" cy="{sy(outside[1]):.1f}" r="5"/>')
    body.append(f'<line class="axis" x1="{sky_left}" y1="{sky_bottom + 6:.1f}" x2="{sky_right}" y2="{sky_bottom + 6:.1f}"/>')
    for tick in (0, 5, 10):
        body.append(f'<line class="axis" x1="{sx(tick):.1f}" y1="{sky_bottom + 6:.1f}" x2="{sx(tick):.1f}" y2="{sky_bottom + 10:.1f}"/>')
        body.append(text(sx(tick), sky_bottom + 24, f"{tick}", anchor="middle"))
    body.append(text(sky_right, sky_bottom + 40, "longitude (across) and latitude (up), in degrees", anchor="end"))
    # the profiles
    left, right, top, height = 400.0, 650.0, 40.0, sky_bottom - 40.0
    x0, x1, y1 = 0.0, 3.0, 1.1
    px = lambda d: left + (d - x0) * (right - left) / (x1 - x0)
    py = lambda n: top + height - n * height / y1
    body.append(text(left, top - 16, "The column density along each line of sight", "th"))
    body.append(f'<line class="axis" x1="{left}" y1="{py(0):.1f}" x2="{right}" y2="{py(0):.1f}"/>')
    for value in (0.0, 0.5, 1.0):
        body.append(text(left - 8, py(value) + 4, f"{value:g}", anchor="end"))
    for tick in range(0, 4):
        body.append(f'<line class="axis" x1="{px(tick):.1f}" y1="{py(0):.1f}" x2="{px(tick):.1f}" y2="{py(0) + 4:.1f}"/>')
        body.append(text(px(tick), py(0) + 18, f"{tick}", anchor="middle"))
    body.append(text(right, py(0) + 34, "distance from the observer, in kpc", anchor="end"))
    for c, k in colors.items():
        distances, values = toy_bins(c)
        body.append(polyline([(px(d), py(n)) for d, n in zip(np.append(0.0, distances), np.append(0.0, values))], f"thin b{k}"))
        for d, n in zip(distances, values):
            body.append(f'<circle class="s{k}" cx="{px(d):.1f}" cy="{py(n):.1f}" r="2.6"/>')
    profiles = toy_profiles(code, False)
    ends = toy_profiles(code, True)
    body.append(polyline([(px(d), py(v)) for d, v in zip(TOY_DISTANCES, profiles["inside"])], "query"))
    body.append(polyline([(px(d), py(v)) for d, v in zip(TOY_DISTANCES, profiles["outside"])], "query b3"))
    last = TOY_DISTANCES[np.isfinite(ends["inside"])].max()
    body.append(f'<circle class="dot" cx="{px(last):.1f}" cy="{py(ends["inside"][np.isfinite(ends["inside"])][-1]):.1f}" r="3.5"/>')
    body.append(text(px(2.9), py(0) - 8, "outside of the map: no dust", anchor="end"))
    # the key
    key_y = sky_bottom + 62
    body.append(f'<circle class="s0" cx="{sky_left + 4}" cy="{key_y - 4}" r="4"/>'
                f'<circle class="s1" cx="{sky_left + 18}" cy="{key_y - 4}" r="4"/><circle class="s2" cx="{sky_left + 32}" cy="{key_y - 4}" r="4"/>')
    body.append(text(sky_left + 46, key_y, "the three sightlines around a star: the corners of its triangle"))
    body.append(f'<circle class="query" cx="{sky_left + 4}" cy="{key_y + 14}" r="5" fill="none" stroke-width="2"/>')
    body.append(text(sky_left + 46, key_y + 18, "a star inside of the triangle: the thick line is the average of theirs"))
    body.append(f'<circle class="s3" cx="{sky_left + 4}" cy="{key_y + 32}" r="5"/>')
    body.append(text(sky_left + 46, key_y + 36, "a star outside of the map: no dust, or nan with no_extrapolation"))
    body.append(f'<circle class="ghost" cx="{sky_left + 4}" cy="{key_y + 50}" r="3"/>')
    body.append(text(sky_left + 46, key_y + 54, "another sightline of the map; beyond its last bin the column density is held"))
    body.append(f'<circle class="dot" cx="{sky_left + 4}" cy="{key_y + 68}" r="3.5"/>')
    body.append(text(sky_left + 46, key_y + 72, "where the thick line ends with no_extrapolation: nan beyond the nearest last bin"))
    total = int(key_y + 88)
    return (head(total, "The mesh of triangles of the sightlines of a dust map",
                 "On the left, the sky in longitude and latitude, with the sightlines of a toy map joined by a Delaunay mesh of "
                 "triangles, a star inside of one of them and a star outside of the map. On the right, the column density "
                 "against distance along the three sightlines of the triangle of the star, and along the line of sight of the "
                 "star, which is their average, weighted by the position of the star in the triangle, held beyond the last "
                 "bins, and nan beyond the nearest of them with no_extrapolation. A star outside of the map has no dust.")
            + "\n".join(body) + "\n</svg>\n")


# -- the universal law of extinction -------------------------------------------------------------------------

def universal_law(code):
    """The universal law of extinction against wavelength, the optical law and the near-infrared law, and where it says nothing."""
    top, height = 52, 133
    base = top + height
    left, right = 64.0, 640.0
    lo, hi = 0.2, 5.0
    sx = lambda w: left + (np.log10(w) - np.log10(lo)) * (right - left) / (np.log10(hi) - np.log10(lo))
    y_top = 2.0
    yy = lambda v: base - v * height / y_top
    body = [text(left, 28, "The universal law of extinction, A_lambda / A_V", "th")]
    body.append(f'<rect class="out" x="{left}" y="{top}" width="{sx(0.3) - left:.1f}" height="{height}"/>')
    body.append(f'<rect class="out" x="{sx(3.33):.1f}" y="{top}" width="{right - sx(3.33):.1f}" height="{height}"/>')
    body.append(f'<line class="axis" x1="{left}" y1="{base}" x2="{right}" y2="{base}"/>')
    for value in (0.0, 0.5, 1.0, 1.5, 2.0):
        body.append(text(left - 8, yy(value) + 4, f"{value:g}", anchor="end"))
        if value:
            body.append(f'<line class="axis" x1="{left}" y1="{yy(value):.1f}" x2="{right}" y2="{yy(value):.1f}" stroke-dasharray="2 3"/>')
    for tick, label in ((0.3, "0.3"), (0.5, "0.5"), (1, "1"), (2, "2"), (3.33, "3.33")):
        body.append(f'<line class="axis" x1="{sx(tick):.1f}" y1="{base}" x2="{sx(tick):.1f}" y2="{base + 4}"/>')
        body.append(text(sx(tick), base + 18, label, anchor="middle"))
    body.append(text(right, base + 36, "effective wavelength of the band, in micron", anchor="end"))
    optical, infrared = np.geomspace(0.3, 1.0, 60), np.geomspace(1.0, 3.33, 60)
    body.append(polyline([(sx(w), yy(v)) for w, v in zip(optical, code.universal_extinction_law(optical))], "fin b0"))
    body.append(polyline([(sx(w), yy(v)) for w, v in zip(infrared, code.universal_extinction_law(infrared))], "fin b2"))
    body.append(f'<line class="edge" x1="{sx(1):.1f}" y1="{top}" x2="{sx(1):.1f}" y2="{base}"/>')
    v_band = float(code.universal_extinction_law(np.array([0.55]))[0])
    body.append(f'<circle class="dot" cx="{sx(0.55):.1f}" cy="{yy(v_band):.1f}" r="3.5"/>')
    body.append(text(sx(0.55) + 8, yy(v_band) - 8, "the V band, 0.55 micron", "ts ann"))
    body.append(text(sx(0.3) - 6, top + 18, "nan", anchor="end"))
    body.append(text(sx(3.33) + 6, top + 18, "nan"))
    legend_y = base + 62
    body.append(f'<line class="fin b0" x1="{left}" y1="{legend_y - 4}" x2="{left + 28}" y2="{legend_y - 4}"/>')
    body.append(text(left + 36, legend_y, "from 0.3 to 1 micron, the optical law: a polynomial in 1/wavelength (Wang and Chen 2019, Equation 9)"))
    body.append(f'<line class="fin b2" x1="{left}" y1="{legend_y + 14}" x2="{left + 28}" y2="{legend_y + 14}"/>')
    body.append(text(left + 36, legend_y + 18, "from 1 to 3.33 micron, the near-infrared law: a power law of the wavelength (Equation 10)"))
    body.append(f'<rect class="out" x="{left}" y="{legend_y + 24}" width="28" height="12"/>')
    body.append(text(left + 36, legend_y + 34, "outside of 0.3 to 3.33 micron the law has no value: the extinction is nan, with a warning"))
    total = legend_y + 50
    return (head(total, "The universal law of extinction",
                 "The extinction A_lambda over A_V against the effective wavelength of a band, from 0.3 to 3.33 micron, as the "
                 "universal law of Wang and Chen (2019) gives it: an optical law up to 1 micron, where a near-infrared power law "
                 "takes over, and nan outside of that range.")
            + "\n".join(body) + "\n</svg>\n")


def figures(code=None):
    """The figures, as a dictionary of file names and contents, drawn from ``code`` (by default, that of the package that is
    installed)."""
    code = load_code() if code is None else code
    return {"extinction_chain.svg": chain(code), "extinction_particles.svg": particles(code),
            "extinction_sightlines.svg": sightlines(code), "extinction_universal_law.svg": universal_law(code)}


def main():
    for name, content in figures().items():
        (STATIC / name).write_text(content, encoding="utf-8")
        print(f"{STATIC / name}: {len(content)} bytes")


if __name__ == '__main__':
    main()
