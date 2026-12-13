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
Tests of the figure of the stars of the documentation (docs/source/_static/stars_galaxia.svg), which sketches what Galaxia does
with a particle. It is drawn from no code of the package, as the step that it shows is Galaxia's: the script
docs/make_stars_figures.py draws it again from toy numbers, and it has to be what is in the repository, and to show what the
sketch is made of (the stars that it draws, the kernel of the figure of the kernels, the shell that the observer has). When a
change of the script makes these tests fail, the script has to be run again.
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
NAME = "stars_galaxia.svg"


def load_generator(name):
    path = ROOT / "docs" / f"make_{name}_figures.py"
    spec = importlib.util.spec_from_file_location(f"make_{name}_figures_of_the_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GENERATOR = load_generator("stars")
KERNELS = load_generator("kernel")
GENERATED = GENERATOR.figures()


def committed(name=NAME):
    return (STATIC / name).read_text(encoding="utf-8")


def elements(svg, tag, classes):
    return [element for element in xml.etree.ElementTree.fromstring(svg).iter() if element.tag.endswith(tag)
            and element.get("class") == classes]


def sentences(svg):
    return ["".join(text.itertext()) for text in xml.etree.ElementTree.fromstring(svg).iter() if text.tag.endswith("}text")]


def position(circle):
    return float(circle.get("cx")), float(circle.get("cy"))


def test_the_script_draws_the_figure_of_the_stars_and_it_is_what_the_repository_has():
    assert sorted(GENERATED) == [NAME]
    again = f"{NAME} has to be drawn again: python docs/make_stars_figures.py"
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


# -- the toy stars -------------------------------------------------------------------------------------------------

POPULATION = GENERATOR.population()
EVERY_STAR = POPULATION["one"] + [star for particle in POPULATION["particles"] for star in particle]


def test_the_generator_of_the_toy_numbers_is_the_same_on_any_machine_and_makes_uniform_numbers():
    # SplitMix64 from the seed 0: the first outputs are the 64 bit numbers that its reference gives, over 2^64 (to the 53 bits that a
    # float has)
    generator = GENERATOR.Generator(0)
    reference = [0xE220A8397B1DCDAF, 0x6E789E6AA1B965F4, 0x06C45D188009454F]
    assert [generator.random() for _ in reference] == pytest.approx([r / 2 ** 64 for r in reference], abs=2 ** -52)
    draws = np.array([GENERATOR.Generator(5).random() for _ in range(3)])
    assert np.all(draws == draws[0])                                   # the same seed, the same number
    generator = GENERATOR.Generator(GENERATOR.SEED)
    numbers = np.array([generator.random() for _ in range(4000)])
    assert numbers.min() >= 0 and numbers.max() < 1 and abs(numbers.mean() - 0.5) < 0.02
    assert np.all(np.histogram(numbers, bins=10, range=(0, 1))[0] > 300)


def test_the_masses_of_the_stars_of_a_particle_are_the_quantiles_of_a_power_law_of_the_slope_of_the_initial_mass_function():
    low, high = GENERATOR.MASS_RANGE
    a = 1 - GENERATOR.SLOPE
    for count in (GENERATOR.STARS_OF_ONE, GENERATOR.STARS_OF_EACH):
        drawn = GENERATOR.masses(count, GENERATOR.Generator(1))
        assert len(drawn) == count and low < min(drawn) and max(drawn) < high
        # the fraction of the stars that are lighter than a mass is that of the power law, at the middle of each of the equal steps
        cumulative = (low ** a - np.sort(drawn) ** a) / (low ** a - high ** a)
        assert cumulative == pytest.approx((np.arange(count) + 0.5) / count)
        # (so that there are many more light stars than heavy ones, as in an initial mass function)
        assert np.sum(np.array(drawn) < 1.0) > 2 * np.sum(np.array(drawn) >= 1.0)
        # and the first is the star of the center, whose mass is that of its quantile
        assert drawn[0] == pytest.approx(np.sort(drawn)[int(GENERATOR.CENTER_QUANTILE * count)])


def test_the_radius_of_a_star_grows_with_its_mass_from_the_smallest_radius_to_the_largest():
    low, high = GENERATOR.MASS_RANGE
    small, large = GENERATOR.RADIUS_RANGE
    assert GENERATOR.radius(low) == pytest.approx(small) and GENERATOR.radius(high) == pytest.approx(large)
    assert np.all(np.diff([GENERATOR.radius(m) for m in np.linspace(low, high, 20)]) > 0)


def test_the_stars_are_the_numbers_that_the_script_says_and_each_particle_has_a_star_at_the_center_of_its_kernel():
    assert len(POPULATION["one"]) == GENERATOR.STARS_OF_ONE
    assert [len(particle) for particle in POPULATION["particles"]] == [GENERATOR.STARS_OF_EACH] * len(GENERATOR.PARTICLES)
    assert len(GENERATOR.PARTICLES) == len(GENERATOR.SKY) == len(GENERATOR.COLORS) >= 4
    assert sum(star["center"] for star in POPULATION["one"]) == 1 and POPULATION["one"][0]["phase"] == (0.0, 0.0)
    for particle, (px, py, _), (sx, sy, _) in zip(POPULATION["particles"], GENERATOR.PARTICLES, GENERATOR.SKY):
        assert sum(star["center"] for star in particle) == 1
        assert particle[0]["phase"] == pytest.approx((px, py)) and particle[0]["sky"] == pytest.approx((sx, sy))


def test_the_positions_of_the_stars_follow_the_kernel_in_six_dimensions_seen_in_a_plane():
    # the distance to the center, in the size of the kernel, of the stars that are drawn: its square is distributed as the
    # density (1 - w)^3, whose mean is 1/5, and every star is inside of the kernel
    generator = GENERATOR.Generator(GENERATOR.SEED)
    points = np.array(GENERATOR.spread(20000, generator))
    r2 = np.sum(points ** 2, axis=1)
    assert r2.max() < 1 and r2[0] == 0
    assert r2.mean() == pytest.approx(0.2, abs=0.01)
    assert np.mean(r2 < 0.1) == pytest.approx(1 - 0.9 ** 4, abs=0.01)           # (the cumulative of that density)
    angle = np.arctan2(points[1:, 1], points[1:, 0])
    assert np.histogram(angle, bins=8, range=(-np.pi, np.pi))[0].min() > 0.11 * 20000       # (and all around)


def test_the_stars_are_inside_of_the_kernels_and_the_survey_keeps_those_that_are_not_too_faint_and_in_the_shell():
    for star in POPULATION["one"]:
        dx, dy = star["phase"]
        assert (dx / GENERATOR.KERNEL_X) ** 2 + (dy / GENERATOR.KERNEL_V) ** 2 <= 1
    for particle, (px, py, fraction) in zip(POPULATION["particles"], GENERATOR.PARTICLES):
        for star in particle:
            dx, dy = star["phase"][0] - px, star["phase"][1] - py
            assert (dx / (fraction * GENERATOR.KERNEL_X)) ** 2 + (dy / (fraction * GENERATOR.KERNEL_V)) ** 2 <= 1
    ox, oy = GENERATOR.OBSERVER
    shell = GENERATOR.SHELL
    for star in EVERY_STAR[len(POPULATION["one"]):]:
        distance = np.hypot(star["sky"][0] - ox, star["sky"][1] - oy)
        assert star["kept"] == (star["mass"] >= GENERATOR.FAINT_LIMIT and shell[0] <= distance <= shell[1])
    # (the sketch shows each kind: kept, too faint, in the hole of the shell and beyond it)
    stars = EVERY_STAR[len(POPULATION["one"]):]
    distances = np.array([np.hypot(star["sky"][0] - ox, star["sky"][1] - oy) for star in stars])
    assert any(star["kept"] for star in stars) and any(star["mass"] < GENERATOR.FAINT_LIMIT for star in stars)
    assert np.any(distances < shell[0]) and np.any(distances > shell[1])


def test_the_kernels_of_the_second_panel_overlap_a_lot_for_some_particles_and_not_at_all_for_others():
    near = [[j for j, b in enumerate(GENERATOR.PARTICLES) if j != i and
             np.hypot(a[0] - b[0], a[1] - b[1]) < 0.6 * (a[2] + b[2]) * GENERATOR.KERNEL_X]
            for i, a in enumerate(GENERATOR.PARTICLES)]
    assert sum(1 for others in near if len(others) >= 2) >= 3                  # (three that overlap each other)
    assert sum(1 for others in near if not others) >= 2                        # (and two that are apart)
    # their stars mix: stars that are in the kernel of another particle than their own
    mixed = 0
    for i, particle in enumerate(POPULATION["particles"]):
        for star in particle:
            for j, (px, py, fraction) in enumerate(GENERATOR.PARTICLES):
                inside = ((star["phase"][0] - px) / (fraction * GENERATOR.KERNEL_X)) ** 2 + \
                         ((star["phase"][1] - py) / (fraction * GENERATOR.KERNEL_V)) ** 2 < 1
                mixed += bool(j != i and inside)
    assert mixed >= 20


def test_the_stars_of_the_particles_mix_in_the_plane_of_the_sky_for_some_particles_and_not_for_others():
    sky = GENERATOR.SKY
    mixed = [0] * len(sky)
    for i, particle in enumerate(POPULATION["particles"]):
        for star in particle:
            mixed[i] += any(j != i and np.hypot(star["sky"][0] - cx, star["sky"][1] - cy) < size
                            for j, (cx, cy, size) in enumerate(sky))
    assert sum(count >= 5 for count in mixed) >= 3 and sum(count <= 1 for count in mixed) >= 1


# -- what the figure draws -------------------------------------------------------------------------------------

def test_the_kernel_has_the_shape_and_the_color_of_the_figure_of_the_kernels():
    ellipses = elements(committed(), "ellipse", "fin b0")
    assert len(ellipses) == 1 + len(GENERATOR.PARTICLES)                       # (the one of the first panel, and one for each particle)
    (kernel,) = elements(committed("kernels_estimation.svg"), "ellipse", "fin b0")
    shape = float(kernel.get("rx")) / float(kernel.get("ry"))
    for ellipse in ellipses:
        assert float(ellipse.get("rx")) / float(ellipse.get("ry")) == pytest.approx(shape, abs=0.02)
    assert float(ellipses[0].get("rx")) == pytest.approx(GENERATOR.SCALE * float(kernel.get("rx")), abs=0.06)
    assert GENERATOR.KERNEL_X == pytest.approx(GENERATOR.SCALE * KERNELS.FACTOR * KERNELS.BALL_POSITION * KERNELS.PIXELS_PER_KPC)
    assert GENERATOR.KERNEL_V == pytest.approx(GENERATOR.SCALE * KERNELS.FACTOR * KERNELS.BALL_VELOCITY * KERNELS.PIXELS_PER_KMS)


def stars_of(svg):
    """The circles that are stars, as (panel, color, filled, radius, center), and the three that are not stars (the legend's)."""
    out = []
    for circle in xml.etree.ElementTree.fromstring(svg).iter():
        classes = (circle.get("class") or "").split()
        if not circle.tag.endswith("}circle") or not (classes[0].startswith("s") or classes[0] == "o") or classes == ["ring"]:
            continue
        x, y = float(circle.get("cx")), float(circle.get("cy"))
        if y > 226:
            continue                                                         # (the legend)
        color = int(classes[0][1:]) if classes[0].startswith("s") else int(classes[1][1:])
        out.append((0 if x < 230 else 1 if x < 455 else 2, color, classes[0].startswith("s"), float(circle.get("r")), (x, y)))
    return out


def test_the_figure_draws_every_star_with_the_color_of_its_particle_and_no_dot_for_the_center_of_a_particle():
    svg = committed()
    drawn = stars_of(svg)
    assert not [e for e in elements(svg, "circle", "s0")]                      # (no dot: the star at the center is what is there)
    first = [d for d in drawn if d[0] == 0]
    assert len(first) == GENERATOR.STARS_OF_ONE and {d[1] for d in first} == {GENERATOR.COLORS[0]}
    # (the first panel shows the stars that the survey would leave out, the too faint ones, hollow; the second does not)
    faint = sum(star["mass"] < GENERATOR.FAINT_LIMIT for star in POPULATION["one"])
    assert 0 < faint < GENERATOR.STARS_OF_ONE and sum(not d[2] for d in first) == faint
    assert all(d[2] for d in drawn if d[0] == 1)
    for panel in (1, 2):
        here = [d for d in drawn if d[0] == panel]
        assert len(here) == len(GENERATOR.PARTICLES) * GENERATOR.STARS_OF_EACH
        for color, count in zip(GENERATOR.COLORS, [GENERATOR.STARS_OF_EACH] * len(GENERATOR.PARTICLES)):
            assert sum(d[1] == color for d in here) == count, (panel, color)
    assert len(set(GENERATOR.COLORS)) == len(GENERATOR.COLORS) and 0 not in GENERATOR.COLORS      # (the color 0 is the kernels')


def test_the_stars_are_drawn_where_and_as_large_as_the_population_says_and_the_one_at_the_center_is_on_top():
    svg = committed()
    centers = {0: (115, 141), 1: (340, 141), 2: (565, 141)}
    drawn = stars_of(svg)
    # the first panel
    first = [d for d in drawn if d[0] == 0]
    expected = sorted((round(115 + s["phase"][0], 1), round(141 + s["phase"][1], 1), round(s["radius"], 1)) for s in POPULATION["one"])
    assert np.array(sorted((d[4][0], d[4][1], d[3]) for d in first)) == pytest.approx(np.array(expected), abs=0.06)
    # the third: the filled ones are those that the survey keeps
    third = [d for d in drawn if d[0] == 2]
    assert sum(d[2] for d in third) == sum(s["kept"] for particle in POPULATION["particles"] for s in particle)
    # (the order of the drawing: the star of the center of a particle is the last that its particle has)
    circles = [c for c in xml.etree.ElementTree.fromstring(svg).iter() if c.tag.endswith("}circle") and
               (c.get("class") or "").split()[0] in ("s1", "s2", "s3", "s4", "s5", "o") and float(c.get("cy")) < 226]
    last = circles[GENERATOR.STARS_OF_ONE - 1]
    assert (float(last.get("cx")), float(last.get("cy"))) == pytest.approx(centers[0], abs=0.06)
    second = circles[GENERATOR.STARS_OF_ONE:GENERATOR.STARS_OF_ONE + len(GENERATOR.PARTICLES) * GENERATOR.STARS_OF_EACH]
    for k, (px, py, _) in enumerate(GENERATOR.PARTICLES):
        mine = second[k * GENERATOR.STARS_OF_EACH:(k + 1) * GENERATOR.STARS_OF_EACH]
        assert (float(mine[-1].get("cx")), float(mine[-1].get("cy"))) == pytest.approx((340 + px, 141 + py), abs=0.06)


def test_the_stars_that_the_figure_fills_in_the_third_panel_are_in_the_shell_that_it_draws_around_the_observer():
    svg = committed()
    (observer,) = elements(svg, "circle", "observer")
    rings = sorted(float(circle.get("r")) for circle in elements(svg, "circle", "ring"))
    assert rings == list(GENERATOR.SHELL)
    ox, oy = position(observer)
    assert (ox - 565, oy - 141) == pytest.approx(GENERATOR.OBSERVER, abs=0.06)
    for panel, color, filled, radius, (x, y) in stars_of(svg):
        if panel == 2 and filled:
            assert rings[0] <= np.hypot(x - ox, y - oy) <= rings[1]
    # (and it leaves out the stars that are in the shell but too faint: the least massive stars are all hollow there)
    smallest = GENERATOR.radius(GENERATOR.FAINT_LIMIT) - 0.06
    assert all(not filled for panel, color, filled, radius, _ in stars_of(svg) if panel == 2 and radius < smallest)


def test_the_axes_of_the_phase_space_are_the_whole_position_space_and_the_whole_velocity_space_and_are_not_labeled_with_a_component():
    written = sentences(committed())
    assert written.count("p") == 2 and written.count("v") == 2                 # (in the two panels that are of the phase space)
    assert not any(label in written for label in ("x", "vx", "px", "p_x", "v_x"))
    kernels = sentences(committed("kernels_estimation.svg"))
    assert "px" in kernels and "vx" in kernels                                 # (where one position and one velocity are drawn: their components)


def test_the_panels_are_joined_by_double_arrows_in_the_middle_of_the_space_between_them():
    svg = committed()
    root = xml.etree.ElementTree.fromstring(svg)
    signs = [text for text in root.iter() if text.tag.endswith("}text") and "sign" in (text.get("class") or "").split()]
    assert [sign.text for sign in signs] == ["\u21d2", "\u21d2"]
    panels = sorted((float(rect.get("x")), float(rect.get("x")) + float(rect.get("width"))) for rect in elements(svg, "rect", "ghost"))
    assert len(panels) == 3
    for sign, (_, edge), (next_edge, _) in zip(signs, panels, panels[1:]):
        assert sign.get("text-anchor") == "middle"
        assert float(sign.get("x")) == pytest.approx((edge + next_edge) / 2, abs=0.06)
        assert float(sign.get("y")) - GENERATOR.SIGN_DROP == pytest.approx(141, abs=0.06)


def test_the_figure_says_what_galaxia_does_in_the_order_that_it_does_it_and_never_the_mass_of_the_particle():
    written = " ".join(sentences(committed()))
    steps = [step for step in sentences(committed()) if re.match(r"\d\. ", step)]
    assert steps == ["1. The stars of a particle", "2. All the particles", "3. The survey"]
    assert "its observer and its shell" in written
    assert written.index("initial mass function") < written.index("isochrones") < written.index("shell of distances")
    assert "present-day" not in written and "present-day" not in committed()           # (Galaxia does not use it)
    assert "mass of the particle" not in written


# -- the README ------------------------------------------------------------------------------------------------

def stars_of_the_readme():
    readme = (ROOT / "README.md").read_text()
    return readme.split("\n### Stars\n")[1].split("\n### ")[0]


def test_the_readme_has_the_stars_between_the_age_windows_and_the_extinction_and_shows_the_figure_with_a_caption():
    readme = (ROOT / "README.md").read_text()
    assert readme.index("\n### Age windows\n") < readme.index("\n### Stars\n") < readme.index("\n### Extinction\n")
    section = stars_of_the_readme()
    assert re.search(r"!\[[^\]]+\]\(https://raw\.githubusercontent\.com/athob/py-ananke/main/docs/source/_static/stars_galaxia\.svg\)\n\n\*[^\n]+\*\n",
                     section)
    assert section.count("\n\n") <= 6, "the subsection is a superficial one: a paragraph, the figure with its caption, and a sentence"


def test_the_readme_sends_to_the_under_the_hood_section_of_the_readme_of_galaxia_for_the_details():
    section = stars_of_the_readme()
    links = re.findall(r"\]\((https://github\.com/athob/py-Galaxia-ananke[^)]*)\)", section)
    assert links == ["https://github.com/athob/py-Galaxia-ananke#stellar-population-synthesis",
                     "https://github.com/athob/py-Galaxia-ananke#output-catalogue"]
    assert "This step is Galaxia's, and not `py-ananke`'s." in section


def test_what_the_readme_says_of_the_stars_is_what_the_figure_shows():
    section = " ".join(stars_of_the_readme().split())
    for statement in ("spreads stars over its kernel", "draws their masses from an initial mass function",
                      "reads their magnitudes from isochrones at the age and metallicity of the particle",
                      "from the observer that you give", "the shell of distances", "color-magnitude limits",
                      "come from the isochrone of the first photometric system that you give",
                      "the other systems add magnitudes only"):
        assert statement in section, statement
    # and it is what the step of the list of the steps says of it, from which the part on the hood goes
    readme = (ROOT / "README.md").read_text()
    step = " ".join(readme.split("2. **Stars.**")[1].split("\n3. ")[0].split())
    for statement in ("place stars around each particle", "initial mass function", "isochrones at the age and metallicity of the particle",
                      "within the shell of distances", "color-magnitude limits"):
        assert statement in step, statement
