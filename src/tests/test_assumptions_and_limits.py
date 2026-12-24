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
exists, and each statement is what the code or the data of Galaxia, the backend that the submodule `py-Galaxia-ananke` brings, does.
What lives in the C++ sources and the isochrone files of the submodule is read from the files of the checkout (a test skips when a file
is not there, as in an sdist, which holds no submodule).
"""
import inspect
import math
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
GALAXIA = ROOT / "py-Galaxia-ananke"
BACKEND = GALAXIA / "Galaxia-ananke"
GAIA_DR2 = BACKEND / "GalaxiaData" / "Isochrones" / "padova" / "GAIA__DR2"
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


def source(relative):
    path = GALAXIA / relative
    if not path.is_file():
        pytest.skip(f"{relative} is not in this checkout of py-Galaxia-ananke")
    return path.read_text(encoding="utf-8")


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
    assert re.search(r"geometry_opt : int\s+Currently not implemented", source("src/galaxia_ananke/Survey.py"))
    assert "FTTAGS.geometry_opt: 0" in source("src/galaxia_ananke/_defaults.py")


def test_no_star_is_a_binary_and_none_varies_as_the_readme_says_it_comes_next_and_galaxia_has_no_option_for_either():
    assert rows()["Single, constant stars"][0] == "No star is a binary and none varies."
    assert not [name for name in template_names() if re.search(r"binar|variab|pulsat", name, flags=re.I)]


def test_the_initial_mass_function_is_that_of_kroupa_from_0_01_to_120_solar_masses_and_no_keyword_changes_it():
    meaning = rows()["One initial mass function"][0]
    assert "0.01 to 120 solar masses for every particle, and no keyword changes it." in meaning
    assert "Sampler imf(10000, 0.01, 120.0, Kroupa_imf, 1);" in source("Galaxia-ananke/src/Galaxia.cpp")
    assert not [name for name in template_names() if "imf" in name.lower() or "mass_function" in name.lower()]
    assert "https://scixplorer.org/abs/2001MNRAS.322..231K" in meaning


def test_a_particle_takes_the_nearest_isochrone_of_the_grid_and_the_one_at_the_edge_when_it_is_outside_of_it():
    rows_ = rows()
    assert rows_["The nearest isochrone"][0] == ("A particle takes the isochrone of the grid point nearest to its age and `feh`, "
                                                 "and nothing is interpolated between isochrones.")
    assert rows_["The edge of the grid"][0].startswith("A particle outside of the grid takes the isochrone at its edge, with no warning.")
    locate = squeezed(source("Galaxia-ananke/src/Interp.h"))
    assert "if(x1<=x.front()) return 0; if(x1>=x.back()) return int(x.size()-1);" in locate      # (the edge, with no warning)
    database = source("Galaxia-ananke/src/IsochroneDB.cpp")
    assert "locate_nearest(Age," in database and "locate_nearest(FeH," in database and "warn" not in database.lower()   # (the age and the `feh`)
    galaxia = (GALAXIA / "README.md")
    if galaxia.is_file():
        assert "the grid point that is the nearest to its age and to its `feh`: nothing is interpolated between two of them" in squeezed(galaxia.read_text(encoding="utf-8"))


def test_the_grid_of_gaia_dr2_goes_from_4_myr_to_13_2_gyr_in_age_and_from_minus_2_18_to_0_30_in_feh():
    sentence = rows()["The edge of the grid"][0]
    assert "The grid of Gaia DR2 goes from 4 Myr to 13.2 Gyr in age and from -2.18 to 0.30 in `feh`." in sentence
    if not GAIA_DR2.is_dir():
        pytest.skip("the isochrones of Gaia DR2 are not in this checkout of py-Galaxia-ananke")
    files = sorted(GAIA_DR2.glob("output_*.dat"))
    assert len(files) == 34
    # the metallicity: feh = log10(Z / Zsun), with the Zsun of the system, which is 0.0152 but for four older systems
    solar = source("Galaxia-ananke/src/IsochroneBase.cpp")
    function = re.search(r"static double solarMetallicity\(.*?\n\}", solar, flags=re.S).group(0)
    assert function.count("return 0.0152;") == 2 and function.count("return 0.019;") == 1 and "GAIA__DR2" not in function
    z = [float(path.stem.removeprefix("output_")) for path in files]
    assert (round(math.log10(min(z) / 0.0152), 2), round(math.log10(max(z) / 0.0152), 2)) == (-2.18, 0.30)
    # the age: the lowest and the highest of the metallicities (the 34 files have the same 177 ages, which I checked once for the README)
    ages = []
    for path in (files[0], files[-1]):
        with open(path, encoding="utf-8") as handle:
            ages.append({float(line.split()[2]) for line in handle if line.strip() and not line.startswith("#")})
    assert ages[0] == ages[1] and len(ages[0]) == 177
    assert (round(10 ** min(ages[0]) / 1e6), round(10 ** max(ages[0]) / 1e9, 1)) == (4, 13.2)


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
