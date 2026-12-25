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
Tests of the "Assumptions and limits" subsection of the README: its table has the rows that it should, each row points to a part that
exists, and each statement is what the Python package of Galaxia (`galaxia_ananke`) and its README say. Nothing here reads the C++ sources
or the data of the backend: the tests of what a backend does are the business of the backend.
"""
import inspect
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
GALAXIA = ROOT / "py-Galaxia-ananke"
ROWS = ["The whole sky", "Single, constant stars", "One initial mass function", "The nearest isochrone", "The edge of the grid",
        "One population for each particle"]


def subsection():
    return README.split("\n### Assumptions and limits\n")[1].split("\n## ")[0]


def rows():
    table = {}
    for line in subsection().splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 3 and cells[0] not in ("Assumption", "---"):
            table[cells[0]] = (cells[1], cells[2])
    return table


def python_source(module):
    """The source of a module of the Python package of Galaxia."""
    return inspect.getsource(pytest.importorskip(f"galaxia_ananke.{module}"))


def squeezed(text):
    return " ".join(text.split())


def template_names():
    """The names of the keys that a run of Galaxia reads (the annotations of the classes of its templates)."""
    templates = pytest.importorskip("galaxia_ananke._templates")
    names = set()
    for _, cls in inspect.getmembers(templates, inspect.isclass):
        if cls.__module__ == templates.__name__:
            names |= set(getattr(cls, "__annotations__", {}))
    assert "geometry_opt" in names                              # (the names are the ones that the run reads)
    return names


def test_the_subsection_closes_the_under_the_hood_section_and_has_one_row_for_each_assumption():
    assert README.index("### Errors") < README.index("### Assumptions and limits") < README.index("\n## Project genesis")
    assert list(rows()) == ROWS
    assert all(meaning.endswith(".") for meaning, _ in rows().values())


def test_each_row_says_where_it_is_described_and_the_place_exists():
    where = {name: place for name, (_, place) in rows().items()}
    assert where["The whole sky"] == '"Observer and frames", the shell'
    assert where["Single, constant stars"] == '"What comes next", below'
    assert "### Observer and frames" in README and "**The shell.**" in README
    assert "What comes next: stellar variability from pulsating stars and binaries" in README
    galaxia = (GALAXIA / "README.md")
    if galaxia.is_file():
        text = galaxia.read_text(encoding="utf-8")
        assert re.search(r"^#+ Stellar Population Synthesis$", text, flags=re.M)
        for step in ("**1. Pre-synthesis CMD filter.**", "**2. Population size.**", "**3. Mass sampling.**", "**4. Phase-space sampling.**"):
            assert step in text
    link = "[`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke#stellar-population-synthesis)"
    for name in ROWS[2:]:
        assert where[name].startswith(link)
    assert [where[name].removeprefix(link + ", ") for name in ROWS[2:]] == ["step 3", "step 1", "step 1", "steps 2 and 4"]


def test_the_survey_has_no_footprint_and_the_option_of_the_geometry_is_not_implemented():
    meaning = rows()["The whole sky"][0]
    assert meaning == "The survey has no footprint: the stars fill a shell of distances around the observer, in every direction."
    assert "The survey is of the whole sky, as the other footprints are not implemented yet" in README
    assert re.search(r"geometry_opt : int\s+Currently not implemented", python_source("Survey"))
    assert "FTTAGS.geometry_opt: 0" in python_source("_defaults")


def test_no_star_is_a_binary_and_none_varies_as_the_readme_says_it_comes_next_and_galaxia_has_no_option_for_either():
    assert rows()["Single, constant stars"][0] == "No star is a binary and none varies."
    assert not [name for name in template_names() if re.search(r"binar|variab|pulsat", name, flags=re.I)]


def test_the_initial_mass_function_is_that_of_kroupa_from_0_01_to_120_solar_masses_and_no_keyword_changes_it():
    meaning = rows()["One initial mass function"][0]
    assert "0.01 to 120 solar masses for every particle, and no keyword changes it." in meaning
    assert not [name for name in template_names() if "imf" in name.lower() or "mass_function" in name.lower()]
    assert "https://scixplorer.org/abs/2001MNRAS.322..231K" in meaning


def test_a_particle_takes_the_nearest_isochrone_of_the_grid_as_the_readme_of_galaxia_says():
    rows_ = rows()
    assert rows_["The nearest isochrone"][0] == ("A particle takes the isochrone of the grid point nearest to its age and `feh`, "
                                                 "and nothing is interpolated between isochrones.")
    assert rows_["The edge of the grid"][0].startswith("A particle outside of the grid takes the isochrone at its edge, with no warning.")
    galaxia = (GALAXIA / "README.md")
    if galaxia.is_file():
        assert "the grid point that is the nearest to its age and to its `feh`: nothing is interpolated between two of them" in squeezed(galaxia.read_text(encoding="utf-8"))


def test_the_readme_gives_the_grid_of_gaia_dr2_and_the_edge_of_it():
    sentence = rows()["The edge of the grid"][0]
    assert sentence == ("A particle outside of the grid takes the isochrone at its edge, with no warning. The grid of Gaia DR2 goes from 4 Myr "
                        "to 13.2 Gyr in age and from -2.18 to 0.30 in `feh`.")


def test_the_stars_of_a_particle_share_its_population_and_their_number_is_rounded_and_not_drawn():
    meaning = rows()["One population for each particle"][0]
    assert meaning == ("All the stars of a particle have its age, its metallicity and its abundances, and their number is rounded from "
                       "its mass, not drawn.")
    galaxia = (GALAXIA / "README.md")
    if not galaxia.is_file():
        pytest.skip("py-Galaxia-ananke is not in this checkout")
    text = squeezed(galaxia.read_text(encoding="utf-8"))
    assert "A star has the age, the metallicity and the abundances of the particle, with no spread." in text
    assert "is rounded to the nearest integer, and not drawn" in text
