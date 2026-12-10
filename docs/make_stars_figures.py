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
Makes the figure of the stars of the documentation, docs/source/_static/stars_galaxia.svg:

    python docs/make_stars_figures.py

Unlike the other figures, this one is drawn from no code of the package, as the step that it shows is not done by it: it is
done by Galaxia, whose package this one wraps. It is a sketch of what that step does, in the style of the figure of the kernels
(docs/make_kernel_figures.py, whose helpers it shares, and whose toy kernel it draws a little larger), with toy numbers that are
made by a generator of pseudo-random numbers of a few lines, with a fixed seed, so that it is the same on any machine. A test
(src/tests/test_stars_figures.py) draws it again and compares it with the file of the repository, and checks what it shows against
what the sketch is made of.
"""
import importlib.util
import pathlib
import sys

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


# the styles, the formulas, the signs between the panels and the toy kernel of the figure of the kernels
KERNELS = load_module("_kernel_figures_of_the_stars_figures", ROOT / "docs" / "make_kernel_figures.py")
text, mtext = KERNELS.text, KERNELS.mtext
SIGN_DROP = KERNELS.SIGN_DROP
SIGN = KERNELS.SIGNS[1]              # a rightwards double arrow: both signs between the panels are processes
# what the hollow stars need on top of the styles of the figures: no fill, in the color of their particle
HOLLOW_CSS = ".o{fill:none;stroke-width:1.2}\n"


def head(total, title, description):
    """The head of the figure: that of the figure of the kernels, with the style of the stars that the survey leaves out."""
    return KERNELS.head(total, title, description).replace("</style>", HOLLOW_CSS + "</style>", 1)


# the toy kernel of the first panel: that of the figure of the kernels (0.8 kpc by 24 km/s at the scales of its panels), larger,
# since it holds the stars of a particle
SCALE = 1.5
KERNEL_X = SCALE * KERNELS.FACTOR * KERNELS.BALL_POSITION * KERNELS.PIXELS_PER_KPC
KERNEL_V = SCALE * KERNELS.FACTOR * KERNELS.BALL_VELOCITY * KERNELS.PIXELS_PER_KMS
# the stars of the particle of the first panel, and of each of the particles of the other two; the range of their initial masses in
# solar masses, and the slope of the initial mass function that their masses are the quantiles of (Salpeter's, 2.35)
STARS_OF_ONE, STARS_OF_EACH, MASS_RANGE, SLOPE = 40, 22, (0.1, 10.0), 2.35
# the radius that a star is drawn with, in pixels, for the smallest mass and for the largest
RADIUS_RANGE = (1.7, 4.6)
# the mass under which a star is too faint for the survey of the sketch
FAINT_LIMIT = 0.2
# the star that is at the center of its kernel: its mass is that of this quantile of the masses of its particle
CENTER_QUANTILE = 0.7
# the particles of the second panel, from the middle of the panel: the center of the kernel, in pixels, and its size as a
# fraction of the kernel of the first panel (three of them overlap a lot, so that their stars mix, and two are apart)
PARTICLES = [(-40, -22, 0.6), (-14, -4, 0.6), (-28, 16, 0.55), (48, -34, 0.55), (46, 40, 0.5)]
# the same particles in the third panel, in the plane of the sky: from the middle of the panel, the center of the particle and the
# radius that its stars are spread over (the kernel, in position); the stars of the first three mix, those of the last two are apart
SKY = [(10, -30, 34), (36, -8, 32), (22, 22, 30), (66, -14, 26), (-32, -22, 26)]
# the observer of the third panel, from the middle of the panel, and its shell of distances
OBSERVER, SHELL = (-78, 0), (55, 150)
# the colors of the particles: the palette of the figures, without its first color, that is the one of the kernels
COLORS = [1, 2, 3, 4, 5]
SEED = 20261210


class Generator:
    """A generator of pseudo-random numbers in [0, 1) that is the same on any machine (SplitMix64), as the figure has to be."""

    def __init__(self, seed):
        self.state = seed

    def random(self):
        mask = (1 << 64) - 1
        self.state = (self.state + 0x9E3779B97F4A7C15) & mask
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & mask
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
        return ((z ^ (z >> 31)) >> 11) / (1 << 53)


def masses(count, generator):
    """The toy initial masses of the stars of a particle, in solar masses: the quantiles of a power law of the slope above, in a
    random order, except the first, that is the mass of the star at the center of the kernel."""
    low, high = MASS_RANGE
    a = 1 - SLOPE
    ordered = list((low ** a + (np.arange(count) + 0.5) / count * (high ** a - low ** a)) ** (1 / a))
    first = ordered.pop(int(CENTER_QUANTILE * count))
    for i in range(len(ordered) - 1, 0, -1):                 # (a shuffle)
        j = int(generator.random() * (i + 1))
        ordered[i], ordered[j] = ordered[j], ordered[i]
    return [float(first)] + [float(m) for m in ordered]


def radius(mass):
    """The radius that a star of ``mass`` is drawn with: it grows with the decimal logarithm of the mass."""
    low, high = MASS_RANGE
    small, large = RADIUS_RANGE
    return float(small + (large - small) * np.log10(mass / low) / np.log10(high / low))


def spread(count, generator):
    """The toy positions of the stars of a kernel, in units of its size, as a list of ``count`` pairs: the first is at the center,
    where Galaxia always places one star, and the others are drawn from the distribution of its kernel, in 6 dimensions, seen
    in a plane (a plane of two of the dimensions): the density of what is drawn goes as (1 - r^2)^3 in the plane, where r is the
    distance to the center in the size of the kernel, which is that of the Epanechnikov kernel, whose density in 6 dimensions
    is 1 - r^2 and that is the shape of the kernel of Galaxia."""
    out = [(0.0, 0.0)]
    for _ in range(count - 1):
        w = 1 - (1 - generator.random()) ** 0.25            # (r^2, whose density is that of (1 - r^2)^3 times r: its inverse)
        angle = 2 * np.pi * generator.random()
        out.append((float(np.sqrt(w) * np.cos(angle)), float(np.sqrt(w) * np.sin(angle))))
    return out


def in_shell(dx, dy):
    """Whether a point, given from the middle of the third panel, is in the shell around the observer."""
    distance = np.hypot(dx - OBSERVER[0], dy - OBSERVER[1])
    return bool(SHELL[0] <= distance <= SHELL[1])


def kept(mass, dx, dy):
    """Whether the survey of the sketch keeps a star of that mass at that place of the third panel: it keeps the stars that are
    not too faint and that are in the shell."""
    return bool(mass >= FAINT_LIMIT and in_shell(dx, dy))


def population():
    """The stars of the sketch, as a dictionary of what the first panel has (a list of stars) and of what the others have (a list
    of particles, each a list of stars). A star is a dictionary of its mass in solar masses, its radius, its position in the plane
    of the phase space (a pixel from the center of the panel), in the plane of the sky of the third panel, and whether the survey
    keeps it."""
    generator = Generator(SEED)

    def stars(count, size_phase, size_sky, center_phase, center_sky):
        m, offsets = masses(count, generator), spread(count, generator)
        sky_offsets = spread(count, generator)
        out = []
        for k in range(count):
            phase = (center_phase[0] + size_phase[0] * offsets[k][0], center_phase[1] + size_phase[1] * offsets[k][1])
            sky = (center_sky[0] + size_sky * sky_offsets[k][0], center_sky[1] + size_sky * sky_offsets[k][1])
            out.append({"mass": m[k], "radius": radius(m[k]), "phase": phase, "sky": sky, "kept": kept(m[k], *sky), "faint": bool(m[k] < FAINT_LIMIT), "center": k == 0})
        return out
    one = stars(STARS_OF_ONE, (KERNEL_X, KERNEL_V), 0, (0, 0), (0, 0))
    particles = []
    for (px, py, fraction), (sx, sy, size) in zip(PARTICLES, SKY):
        particles.append(stars(STARS_OF_EACH, (fraction * KERNEL_X, fraction * KERNEL_V), size, (px, py), (sx, sy)))
    return {"one": one, "particles": particles}


def star(cx, cy, dx, dy, radius, color, filled=True):
    """A star of the figure: filled, or hollow if the survey leaves it out (or would, for the first panel, where it is too faint), in
    the color of its particle."""
    classes = f"s{color}" if filled else f"o b{color}"
    return f'<circle class="{classes}" cx="{cx + dx:.1f}" cy="{cy + dy:.1f}" r="{radius:.1f}"/>'


def sketch():
    """The figure of what Galaxia does with the particles: its stars in the kernel of a particle, in the kernels of all the particles,
    and those that a survey keeps."""
    top, bottom = 56, 226
    centers = [(115, 141), (340, 141), (565, 141)]
    body = []
    titles = [("1. The stars of a particle", "spread over its kernel"), ("2. All the particles", "each with its own stars"),
              ("3. The survey", "its observer and its shell")]
    for (cx, cy), (title, sub) in zip(centers, titles):
        body.append(f'<rect class="ghost" x="{cx - 95}" y="{top}" width="190" height="{bottom - top}" rx="8" '
                    f'stroke-width="0.5"/>')
        body.append(text(cx, 22, title, "th", "middle"))
        body.append(mtext(cx, 40, sub, "ts", "middle"))
    # between the panels, in the middle of the space between their edges: a double arrow, as these are processes
    cy = centers[0][1]
    for (left, _), (right, _) in zip(centers, centers[1:]):
        body.append(f'<text class="ts sign mt" x="{(left + right) / 2:.1f}" y="{cy + SIGN_DROP}" '
                    f'text-anchor="middle">{SIGN}</text>')
    stars = population()
    # the first two panels: a position and a velocity (the axes: the whole of the position space and that of the velocity space)
    for cx, cy in centers[:2]:
        body.append(f'<line class="axis" x1="{cx - 92}" y1="{cy}" x2="{cx + 92}" y2="{cy}"/>')
        body.append(f'<line class="axis" x1="{cx}" y1="{cy - 78}" x2="{cx}" y2="{cy + 78}"/>')
        body.append(mtext(cx + 90, cy - 6, "$p$", "ts", "end"))
        body.append(mtext(cx + 6, cy - 66, "$v$"))
    # the first panel: one kernel, and its stars, the one at the center last, since it is over the others
    cx, cy = centers[0]
    body.append(f'<ellipse class="fin b0" cx="{cx}" cy="{cy}" rx="{KERNEL_X:.1f}" ry="{KERNEL_V:.1f}"/>')
    for s in sorted(stars["one"], key=lambda s: (s["center"], -s["radius"])):
        body.append(star(cx, cy, *s["phase"], s["radius"], COLORS[0], not s["faint"]))
    # the second: the kernels of the particles, which can overlap, each with its stars
    cx, cy = centers[1]
    for (px, py, fraction) in PARTICLES:
        body.append(f'<ellipse class="fin b0" cx="{cx + px}" cy="{cy + py}" rx="{fraction * KERNEL_X:.1f}" ry="{fraction * KERNEL_V:.1f}"/>')
    for particle, color in zip(stars["particles"], COLORS):
        for s in sorted(particle, key=lambda s: (s["center"], -s["radius"])):
            body.append(star(cx, cy, *s["phase"], s["radius"], color))
    # the third: the plane of the sky around the observer, which the panel cuts, with its shell of distances, and the stars of all
    # the particles in it
    cx, cy = centers[2]
    ox, oy = cx + OBSERVER[0], cy + OBSERVER[1]
    body.append(f'<clipPath id="panel3"><rect x="{cx - 95}" y="{top}" width="190" height="{bottom - top}" rx="8"/></clipPath>')
    body.append('<g clip-path="url(#panel3)">')
    for r in SHELL:
        body.append(f'<circle class="ring" cx="{ox}" cy="{oy}" r="{r}"/>')
    body.append("</g>")
    body.append(f'<circle class="observer" cx="{ox}" cy="{oy}" r="5"/>')
    body.append(text(ox + 8, oy + 18, "observer", "ts ann"))
    for particle, color in zip(stars["particles"], COLORS):
        for s in sorted(particle, key=lambda s: (s["center"], -s["radius"])):
            body.append(star(cx, cy, *s["sky"], s["radius"], color, s["kept"]))
    body.append(mtext(cx + 52, top + 16, "shell", "ts ann", "middle"))
    # what each panel says
    notes = [["the stars of a particle, one at the", "center of its kernel and the others", "spread over it, with initial masses", "from an initial mass function"],
             ["each particle of the simulation has", "its kernel and its stars, which are", "here colored by particle, and which get", "their magnitudes from isochrones"],
             ["the stars seen from the observer: those", "in the shell of distances and inside the", "color-magnitude limits are kept"]]
    for (cx, _), lines in zip(centers, notes):
        for j, line in enumerate(lines):
            body.append(mtext(cx, bottom + 22 + 16 * j, line, "ts", "middle"))
    legend_y = bottom + 22 + 16 * 4 + 22
    body += [f'<circle class="s{COLORS[0]}" cx="22" cy="{legend_y - 4}" r="4"/>',
             text(34, legend_y, "a star, larger when more massive"),
             f'<circle class="o b{COLORS[0]}" cx="252" cy="{legend_y - 4}" r="4"/>',
             text(264, legend_y, "a star that the survey leaves out"),
             f'<line class="fin b0" x1="470" y1="{legend_y - 4}" x2="498" y2="{legend_y - 4}"/>',
             text(506, legend_y, "the kernel of a particle")]
    total = legend_y + 20
    return (head(total, "What Galaxia does with the star particles",
                 "Three panels, left to right. The stars of one particle: one at the center of its kernel and the others spread over "
                 "it, with initial masses drawn from an initial mass function, the larger dots being the more massive stars. All "
                 "the particles of a simulation, each with its kernel and its own stars, in its own color. The stars seen from an "
                 "observer: those that are in a shell of distances and in the color-magnitude limits of the survey are kept, the others "
                 "left out.")
            + "\n".join(body) + "\n</svg>\n")


def figures():
    """The figures, as a dictionary of file names and contents."""
    return {"stars_galaxia.svg": sketch()}


def main():
    for name, content in figures().items():
        (STATIC / name).write_text(content, encoding="utf-8")
        print(f"{STATIC / name}: {len(content)} bytes")


if __name__ == '__main__':
    main()
