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
Makes the figure of the observer and the frames of the documentation, docs/source/_static/observer_frames.svg:

    python docs/make_observer_figures.py

It needs the package installed, as the figure is drawn from its code: the default position and velocity of the observer
(src/ananke/Observer.py) and the names of the columns of the catalogue (the class Output of the package that this one wraps,
galaxia_ananke). The toy particles and stars are made by the generator of pseudo-random numbers of the figure of the stars
(docs/make_stars_figures.py, whose styles it shares), with a fixed seed, so that the figure is the same on any machine. A test
(src/tests/test_observer_figures.py) draws it again and compares it with the file of the repository, and checks what it shows
against the code, so that it cannot drift from it; when a change of the code changes it this script has to be run again.

The figure is one large frame, in two columns and two rows: the input frame, with the particles, and the output frame, which is
the input frame shifted so that the observer is the origin, with the stars of the catalogue. The rows are the two situations of an
observer, inside the simulated galaxy (the default one) and far from it. A last panel gives the columns of the catalogue.
"""
import importlib
import importlib.util
import pathlib
import sys
from types import SimpleNamespace

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "docs" / "source" / "_static"
NAME = "observer_frames.svg"


def load_module(name, path):
    """The module of a file, loaded from it."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# the styles, the helpers and the generator of the toy numbers of the figure of the stars
STARS = load_module("_stars_figures_of_the_observer_figures", ROOT / "docs" / "make_stars_figures.py")
text, mtext, head, Generator = STARS.text, STARS.mtext, STARS.head, STARS.Generator
box = STARS.KERNELS.EXTINCTION.box
SIGN, SIGN_DROP = STARS.SIGN, STARS.SIGN_DROP
PARTICLE_COLOR, STAR_COLOR = STARS.COLORS[0], STARS.COLORS[1]
# the radius of a star of the catalog in the views, and in the legend, in pixels
STAR_RADIUS, STAR_LEGEND_RADIUS = 0.4, 1.0
SEED = 20261217

# the toy particles: this many, in a disc of this radius in kpc around the center of the simulated galaxy; each makes this many
# stars, within this distance of it in kpc (the size of its kernel)
PARTICLES, DISC, STARS_OF_EACH, KERNEL = 64, 13.0, 10, 1.4
# the geometry of the figure, in pixels: the views of a frame are this wide and this high, the input ones start at the first
# abscissa, the output ones at the second, and the rows start at these ordinates
VIEW_WIDTH, VIEW_HEIGHT = 200, 84
INPUT_X, OUTPUT_X = 12, 268
ROW_Y = (50, 144)
# the arrow of the velocity of the observer, in pixels per km/s
PIXELS_PER_KMS = 0.1
# the two situations of the observer. In the first it is where the package puts it by default, inside the galaxy; in the second it
# is far from the galaxy. Each has its own scale in pixels per kpc, its toy shell of distances in kpc from the observer (the
# default one, 0 to 500 kpc, would not fit), and where the origins of its input and output views are in them
SITUATIONS = [
    {"observer": None, "shell": (4.0, 11.0), "scale": 3.0, "input_origin": (118, 42), "output_origin": (100, 42), "radius": 1.8,
     "label": "inside the galaxy"},
    {"observer": (-38.0, 6.0), "shell": (28.0, 46.0), "scale": 1.5, "input_origin": (140, 42), "output_origin": (45, 42),
     "radius": 1.4, "label": "far from the galaxy"},
]


def load_code(ananke=None, observer=None, universe=None):
    """What the figure is drawn from: the modules of the package given, or those that are installed (the tests give those of the
    tree that they test)."""
    ananke = importlib.import_module("ananke.Ananke") if ananke is None else ananke
    observer = importlib.import_module("ananke.Observer") if observer is None else observer
    universe = importlib.import_module("ananke.Universe") if universe is None else universe
    return SimpleNamespace(Observer=observer.Observer, Universe=universe.Universe, Output=ananke.Galaxia.Output)


def observer_position(code, situation):
    """The position of the observer of a situation, in kpc, in the plane x, y of the input frame."""
    if situation["observer"] is None:
        return tuple(float(c) for c in code.Observer._default_position[:2])
    return situation["observer"]


def population():
    """The toy particles, in kpc from the center of the simulated galaxy in the plane x, y (a disc whose density falls from the
    center), and their stars, in the same frame: each particle makes a few, within the size of its kernel. A situation keeps those
    of the stars that are in its shell."""
    generator = Generator(SEED)
    particles, stars = [], []
    for _ in range(PARTICLES):
        radius = DISC * generator.random() ** 0.8
        angle = 2 * np.pi * generator.random()
        particle = (float(radius * np.cos(angle)), float(radius * np.sin(angle)))
        particles.append(particle)
        for _ in range(STARS_OF_EACH):
            r, a = KERNEL * np.sqrt(generator.random()), 2 * np.pi * generator.random()
            stars.append((float(particle[0] + r * np.cos(a)), float(particle[1] + r * np.sin(a))))
    return {"particles": particles, "stars": stars}


def in_shell(star, observer, shell):
    """Whether a star is in the shell of distances around the observer."""
    distance = np.hypot(star[0] - observer[0], star[1] - observer[1])
    return bool(shell[0] <= distance <= shell[1])


def arrow(x1, y1, x2, y2, classes="arr"):
    return f'<line class="{classes}" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>'


def view(code, situation, row, output, data, index):
    """One view of a frame: the input one (the particles, the origin of the input frame, the observer and its velocity) or the
    output one (the stars of the catalogue, with the observer at the origin), in the shell of the situation."""
    x0, y0 = (OUTPUT_X if output else INPUT_X), ROW_Y[row]
    ox, oy = situation["output_origin" if output else "input_origin"]
    origin = (x0 + ox, y0 + oy)
    scale = situation["scale"]
    observer = observer_position(code, situation)
    shell = situation["shell"]
    clip = f"view{index}"
    body = [f'<rect class="ghost" x="{x0}" y="{y0}" width="{VIEW_WIDTH}" height="{VIEW_HEIGHT}" rx="8" stroke-width="0.5"/>',
            f'<clipPath id="{clip}"><rect x="{x0}" y="{y0}" width="{VIEW_WIDTH}" height="{VIEW_HEIGHT}" rx="8"/></clipPath>']
    # the axes of the frame, through its origin
    body.append(arrow(x0 + 6, origin[1], x0 + VIEW_WIDTH - 6, origin[1], "axis"))
    body.append(arrow(origin[0], y0 + VIEW_HEIGHT - 6, origin[0], y0 + 6, "axis"))
    body.append(mtext(x0 + VIEW_WIDTH - 8, origin[1] - 5, "$p_x$" if output else "$x$", "ts ann", "end"))
    body.append(mtext(origin[0] + 5, y0 + 14, "$p_y$" if output else "$y$", "ts ann"))
    # the observer, in this frame, and the shell around it
    if output:
        center = origin
    else:
        center = (origin[0] + scale * observer[0], origin[1] - scale * observer[1])
    body.append(f'<g clip-path="url(#{clip})">')
    for r in shell:
        body.append(f'<circle class="ring" cx="{center[0]:.1f}" cy="{center[1]:.1f}" r="{scale * r:.1f}"/>')
    body.append("</g>")
    if output:
        for star in data["stars"]:
            if in_shell(star, observer, shell):
                x = origin[0] + scale * (star[0] - observer[0])
                y = origin[1] - scale * (star[1] - observer[1])
                body.append(f'<circle class="s{STAR_COLOR}" cx="{x:.1f}" cy="{y:.1f}" r="{STAR_RADIUS}"/>')
    else:
        for particle in data["particles"]:
            body.append(f'<circle class="s{PARTICLE_COLOR}" cx="{origin[0] + scale * particle[0]:.1f}" '
                        f'cy="{origin[1] - scale * particle[1]:.1f}" r="{situation["radius"]}"/>')
        body.append(f'<line class="query" x1="{origin[0] - 4}" y1="{origin[1] - 4}" x2="{origin[0] + 4}" y2="{origin[1] + 4}"/>')
        body.append(f'<line class="query" x1="{origin[0] - 4}" y1="{origin[1] + 4}" x2="{origin[0] + 4}" y2="{origin[1] - 4}"/>')
        velocity = code.Observer._default_velocity[:2]
        length = np.hypot(*velocity) * PIXELS_PER_KMS
        direction = velocity / np.hypot(*velocity)
        body.append(arrow(center[0], center[1], center[0] + direction[0] * length, center[1] - direction[1] * length))
        body.append(text(x0 + VIEW_WIDTH - 8, y0 + VIEW_HEIGHT - 9, situation["label"], "ts ann", "end"))
    body.append(f'<circle class="observer" cx="{center[0]:.1f}" cy="{center[1]:.1f}" r="4.6"/>')
    return body


def columns_panel(code, cx, top, bottom):
    """The panel of the columns of the catalogue, from the Cartesian ones to the sky coordinates, in three boxes."""
    out = code.Output
    boxes = [("gray", "relative to the observer", [" ".join(out._pos), " ".join(out._vel)]),
             ("purple", "Galactic", [" ".join(out._gal) + " " + out._rad + " " + out._pi, " ".join(out._mugal) + " " + out._vr]),
             ("gray", "equatorial (ICRS)", [" ".join(out._cel), " ".join(out._mu)])]
    height, gap = 44, 12
    start = top + (bottom - top - 3 * height - 2 * gap) / 2
    body = [f'<rect class="ghost" x="{cx - 95}" y="{top}" width="190" height="{bottom - top}" rx="8" stroke-width="0.5"/>']
    for i, (kind, title, lines) in enumerate(boxes):
        y = start + i * (height + gap)
        body.append(box(kind, cx - 85, y, 170, height, [("th", title)] + [("ts m", line) for line in lines], first=15, step=13))
        if i:
            body.append(arrow(cx, y - gap + 2, cx, y - 2))
    return body


def sketch(code=None):
    """The figure: the input frame and the output frame, for an observer inside the galaxy and far from it, and the columns."""
    code = load_code() if code is None else code
    data = population()
    top, bottom = ROW_Y[0], ROW_Y[1] + VIEW_HEIGHT
    body = [text(INPUT_X + VIEW_WIDTH / 2, 28, "Your input frame", "th", "middle"),
            text(OUTPUT_X + VIEW_WIDTH / 2, 28, "The output frame", "th", "middle"),
            text(575, 28, "The catalogue columns", "th", "middle")]
    for row, situation in enumerate(SITUATIONS):
        body += view(code, situation, row, False, data, 2 * row)
        body += view(code, situation, row, True, data, 2 * row + 1)
        middle = ROW_Y[row] + VIEW_HEIGHT / 2
        # between the two views, in the middle of the space between them: the shift by the position of the observer
        body.append(f'<text class="ts sign mt" x="{(INPUT_X + VIEW_WIDTH + OUTPUT_X) / 2:.1f}" y="{middle + SIGN_DROP:.1f}" '
                    f'text-anchor="middle">{SIGN}</text>')
        body.append(text((INPUT_X + VIEW_WIDTH + OUTPUT_X) / 2, middle + 21, "minus", "ts", "middle"))
        body.append(text((INPUT_X + VIEW_WIDTH + OUTPUT_X) / 2, middle + 34, "observer", "ts", "middle"))
    body += columns_panel(code, 575, top, bottom)
    legend_y = bottom + 26
    body += [f'<circle class="s{PARTICLE_COLOR}" cx="22" cy="{legend_y - 4}" r="4"/>', text(34, legend_y, "a particle"),
             f'<circle class="s{STAR_COLOR}" cx="150" cy="{legend_y - 4}" r="{STAR_LEGEND_RADIUS}"/>', text(162, legend_y, "a star of the catalogue"),
             f'<circle class="observer" cx="352" cy="{legend_y - 4}" r="4.6"/>', text(364, legend_y, "the observer"),
             f'<line class="query" x1="478" y1="{legend_y - 8}" x2="486" y2="{legend_y}"/>',
             f'<line class="query" x1="478" y1="{legend_y}" x2="486" y2="{legend_y - 8}"/>',
             text(494, legend_y, "the origin of the input frame"),
             f'<circle class="ring" cx="30" cy="{legend_y + 22}" r="6"/>', text(46, legend_y + 26, "the shell of distances"),
             arrow(190, legend_y + 22, 218, legend_y + 22), text(226, legend_y + 26, "the velocity of the observer")]
    total = legend_y + 34
    return (head(total, "The observer and the frames of a py-ananke run",
                 "A large frame in two columns and two rows. The input frame, left, holds the particles of the simulation, the "
                 "origin of the frame, the observer with its velocity, and the shell of distances around it. The output frame, "
                 "right, is the input frame shifted so that the observer is the origin, and holds the stars of the catalogue that "
                 "are in the shell. The top row has the observer inside the simulated galaxy, where it is by default, and the "
                 "bottom row far from it. A last panel lists the columns of the catalogue, from the Cartesian ones relative to "
                 "the observer to the Galactic ones and the equatorial ones.")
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
