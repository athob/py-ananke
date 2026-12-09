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
Tests of the figures of the age windows of the documentation (docs/source/_static/age_windows_*.svg): they are drawn again from
the code that makes the windows, by the script docs/make_age_window_figures.py, and have to be what is in the repository, so
that what the documentation shows is what the code does. When a change of the windows makes these tests fail, the script has
to be run again.
"""
import importlib.util
import pathlib
import re
import xml.etree.ElementTree

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
STATIC = ROOT / "docs" / "source" / "_static"


def load_generator():
    path = ROOT / "docs" / "make_age_window_figures.py"
    spec = importlib.util.spec_from_file_location("make_age_window_figures", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GENERATED = load_generator().figures()
NUMBER = r"-?\d+(?:\.\d+)?"


def test_the_figures_that_the_script_draws_are_the_figures_of_the_documentation():
    assert sorted(GENERATED) == sorted(path.name for path in STATIC.glob("age_windows_*.svg"))


@pytest.mark.parametrize("name", sorted(GENERATED))
def test_a_figure_of_the_repository_is_what_the_code_draws(name):
    committed = (STATIC / name).read_text(encoding="utf-8")
    drawn = GENERATED[name]
    # the same drawing to the rounding of the coordinates, that is one decimal
    again = f"{name} has to be drawn again: python docs/make_age_window_figures.py"
    assert re.sub(NUMBER, "#", committed) == re.sub(NUMBER, "#", drawn), again
    differences = [abs(float(a) - float(b)) for a, b in zip(re.findall(NUMBER, committed), re.findall(NUMBER, drawn))]
    assert max(differences) < 0.11, again


@pytest.mark.parametrize("name", sorted(GENERATED))
def test_a_figure_is_well_formed_and_says_what_it_shows(name):
    root = xml.etree.ElementTree.fromstring((STATIC / name).read_text(encoding="utf-8"))
    assert root.tag.endswith("svg") and root.get("role") == "img" and root.get("aria-labelledby") == "title desc"
    ids = {element.get("id"): "".join(element.itertext()) for element in root.iter() if element.get("id")}
    assert len(ids["title"]) > 20 and len(ids["desc"]) > 60


@pytest.mark.parametrize("name, windows, panels, soft_panels", [
    ("age_windows_edges.svg", 6, 3, 2), ("age_windows_uneven.svg", 5, 3, 3), ("age_windows_nodes.svg", 4, 2, 1)])
def test_a_figure_has_the_weight_of_every_window_in_every_panel_and_the_profile_of_the_soft_ones_dashed(name, windows, panels,
                                                                                                         soft_panels):
    svg = (STATIC / name).read_text(encoding="utf-8")
    assert len(re.findall(r'<polyline class="fin b\d"', svg)) == windows * panels
    assert len(re.findall(r'<polyline class="raw b\d"', svg)) == windows * soft_panels
    for k in range(windows):                                              # (each window has its own color in each panel)
        assert svg.count(f'<polyline class="fin b{k}"') == panels


def test_the_figure_of_the_wide_bin_has_one_half_at_every_edge_and_shows_a_reach_of_half_of_the_narrower_bin():
    svg = (STATIC / "age_windows_uneven.svg").read_text(encoding="utf-8")
    assert 'class="ts ann"' not in svg                                  # (a weight is written where it is not one half)
    assert svg.count(">Hat, with a reach of 0.5</text>") == 1


def test_the_peak_of_every_window_is_drawn_up_to_one():
    # (the line of a window that peaks at 1 reaches the top of the panel, whatever the simplification of its points)
    for name in ("age_windows_edges.svg", "age_windows_uneven.svg", "age_windows_nodes.svg"):
        svg = (STATIC / name).read_text(encoding="utf-8")
        for panel in re.split(r'<text class="th" x="60" y="\d+">', svg)[2:]:                  # (the first is the title)
            top = float(re.search(r'<text class="ts" x="52" y="([\d.]+)" text-anchor="end">1</text>', panel).group(1)) - 4.0
            for k, points in re.findall(r'<polyline class="raw b(\d)" points="([^"]+)"', panel):
                assert min(float(pair.split(",")[1]) for pair in points.split()) == pytest.approx(top, abs=0.11), (name, k)


if __name__ == '__main__':
    pass
