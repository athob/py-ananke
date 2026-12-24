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
Tests of the figure of the anatomy of a magnitude of the documentation (docs/source/_static/magnitude_*.svg), and of what the
README and the docstring of ``Ananke.run`` say of the columns of a magnitude: the figure is drawn again from the post-processing
steps that it shows, by the script docs/make_magnitude_figures.py, and has to be what is in the repository, so that what the
documentation shows is what the code does. When a change of the code makes these tests fail, the script has to be run again.
"""
import ast
import importlib
import importlib.util
import inspect
import pathlib
import re
import xml.etree.ElementTree
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
STATIC = ROOT / "docs" / "source" / "_static"
NUMBER = r"-?\d+(?:\.\d+)?"


def load_generator():
    path = ROOT / "docs" / "make_magnitude_figures.py"
    spec = importlib.util.spec_from_file_location("make_magnitude_figures", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# what the script draws from, which is that of the package that is installed when the script is run, and here that of the tests
ANANKE = importlib.import_module("..ananke.Ananke", __package__)
EXTINCTION = importlib.import_module("..ananke.ExtinctionDriver", __package__)
ERRORS = importlib.import_module("..ananke.ErrorModelDriver", __package__)
GENERATOR = load_generator()
CODE = GENERATOR.load_code(ANANKE, EXTINCTION, ERRORS)
GENERATED = GENERATOR.figures(CODE)
BAND = GENERATOR.BAND


def committed(name):
    return (STATIC / name).read_text(encoding="utf-8")


def sentences(svg):
    """The texts of the figure, as they read: what is a subscript or a superscript of a formula follows ``_`` or ``^``."""
    def read(element):
        classes = (element.get("class") or "").split()
        mark = "_" if "sub" in classes else "^" if "sup" in classes else ""
        return mark + (element.text or "") + "".join(read(child) + (child.tail or "") for child in element)
    return ["".join(read(text)) for text in xml.etree.ElementTree.fromstring(svg).iter() if text.tag.endswith("}text")]


def test_the_figures_that_the_script_draws_are_the_figures_of_the_documentation():
    assert sorted(GENERATED) == sorted(path.name for path in STATIC.glob("magnitude_*.svg"))


@pytest.mark.parametrize("name", sorted(GENERATED))
def test_a_figure_of_the_repository_is_what_the_code_draws(name):
    drawn = GENERATED[name]
    # the same drawing to the rounding of the coordinates, that is one decimal
    again = f"{name} has to be drawn again: python docs/make_magnitude_figures.py"
    assert re.sub(NUMBER, "#", committed(name)) == re.sub(NUMBER, "#", drawn), again
    differences = [abs(float(a) - float(b)) for a, b in zip(re.findall(NUMBER, committed(name)), re.findall(NUMBER, drawn))]
    assert max(differences) < 0.11, again


@pytest.mark.parametrize("name", sorted(GENERATED))
def test_a_figure_is_well_formed_and_says_what_it_shows(name):
    root = xml.etree.ElementTree.fromstring(committed(name))
    assert root.tag.endswith("svg") and root.get("role") == "img" and root.get("aria-labelledby") == "title desc"
    assert root.get("width") is None and root.get("height") is None          # (it takes the width of what it is shown in)
    ids = {element.get("id"): "".join(element.itertext()) for element in root.iter() if element.get("id")}
    assert len(ids["title"]) > 20 and len(ids["desc"]) > 100


# -- the numbers of the toy star, as the steps make them ----------------------------------------------------------

def test_the_steps_make_the_magnitude_of_the_toy_star_from_the_four_numbers_that_the_figure_gives():
    star = CODE.star()
    absolute, dmod, extinction_0 = GENERATOR.ABSOLUTE, GENERATOR.DISTANCE_MODULUS, GENERATOR.EXTINCTION_0
    extinction, error = GENERATOR.COEFFICIENT * extinction_0, GENERATOR.SIGMA * GENERATOR.DRAW
    assert star.after == pytest.approx({"absolute": absolute, "apparent": absolute + dmod,
                                        "dust": absolute + dmod + extinction, "errors": absolute + dmod + extinction + error})
    columns = star.columns
    assert (columns["intrinsic"], columns["dmod"], columns["extinction"], columns["error"]) == pytest.approx(
        (absolute, dmod, extinction, error))
    assert (columns["extinction_0"], columns["sigma"]) == pytest.approx((extinction_0, GENERATOR.SIGMA))
    # and the magnitude is the sum of the four columns that the catalog keeps
    assert columns["band"] == pytest.approx(columns["intrinsic"] + columns["dmod"] + columns["extinction"] + columns["error"])


def test_the_figure_writes_the_numbers_of_the_stages_and_of_the_terms():
    star, written = CODE.star(), sentences(committed("magnitude_anatomy.svg"))
    for sentence in (f"M = {star.after['absolute']:.2f}", f"M + μ = {star.after['apparent']:.2f}",
                     f"M + μ + A = {star.after['dust']:.2f}", f"m = {star.after['errors']:.2f}",
                     f"μ = {star.columns['dmod']:.2f}", f"A = {GENERATOR.COEFFICIENT:.2f} × A_0 = {star.columns['extinction']:.2f}",
                     f"with A_0 = {star.columns['extinction_0']:.2f}", f"ε = {star.columns['error']:.2f}, drawn from",
                     f"a gaussian of σ = {star.columns['sigma']:.2f}", "In symbols, m = M + μ + A + ε."):
        assert any(sentence in line for line in written), sentence


def test_the_figure_names_the_columns_that_the_code_makes_for_the_band():
    written = sentences(committed("magnitude_anatomy.svg"))
    names = CODE.names
    assert names.intrinsic == f"{BAND}_Intrinsic" and names.extinction == f"A_{BAND}" and names.error == f"{BAND}_Err"
    assert names.sigma == f"{BAND}_Sig" and names.extinction_0 == "A_0"
    equation = f"{BAND} = {names.intrinsic} + {names.dmod} + {names.extinction} + {names.error}"
    assert equation in written
    for column in (names.dmod, names.extinction, names.error):
        assert column in written


def source_of(module):
    return pathlib.Path(inspect.getsourcefile(module)).read_text()


def test_the_figure_names_the_steps_as_the_code_does_and_in_the_order_that_a_run_goes_through_them():
    steps = [step for step in sentences(committed("magnitude_anatomy.svg")) if re.match(r"\d\. ", step)]
    assert [step[3:] for step in steps] == ["observed_magnitudes", "extinctions", "error_modeling"]
    # (the names that the steps print when they run, which are in the source of the methods that run them)
    source = source_of(ANANKE)
    assert re.findall(r'pipeline_name = "(\w+)"', source) == [step[3:] for step in steps]
    # and a run goes through them in that order
    run = source[source.index("    def run(self"):]
    run = run[:run.index("    utils.format_docstring(run")]
    calls = re.findall(r"description=\"ananke_pp_(\w+)\"", run)
    assert calls == ["observed_mags", "extinctions", "errors"]


# -- what the README and the docstring say of the steps -------------------------------------------------------

def make_catalogue(**properties):
    return pd.DataFrame({BAND: [GENERATOR.ABSOLUTE], "dmod": [GENERATOR.DISTANCE_MODULUS], "px": [1.0], "py": [0.0], "pz": [0.0],
                         **properties})


def run_the_steps(df, model, draw=GENERATOR.DRAW):
    """The three steps on a catalogue, as the figure runs them, with the error model that is given."""
    Ananke, ExtinctionDriver, ErrorModelDriver = ANANKE.Ananke, EXTINCTION.ExtinctionDriver, ERRORS.ErrorModelDriver
    constants = importlib.import_module(f"{ANANKE.__package__}._constants")
    names = CODE.names
    density = GENERATOR.EXTINCTION_0 / constants.TOTAL_TO_SELECTIVE * constants.Q_DUST
    mag_names = [BAND]

    def steps():
        Ananke._Ananke__pp_observed_mags(df, mag_names, names.dmod)
        ExtinctionDriver._ExtinctionDriver__pp_pipeline(
            df, lambda positions: np.full(len(positions), density), constants.Q_DUST, constants.TOTAL_TO_SELECTIVE,
            {names.extinction}, [{BAND: GENERATOR.COEFFICIENT}], names.dmod, Ananke._intrinsic_mag_template)
        with mock.patch.object(np.random, "randn", lambda n: np.full(n, draw)):
            ErrorModelDriver._ErrorModelDriver__pp_pipeline(
                df, {names.error}, [model], names.dmod, Ananke._intrinsic_mag_template, ExtinctionDriver._extinction_template)
    return steps


def test_a_step_does_not_redo_what_it_finds_done_so_that_a_step_that_stopped_part_of_the_way_can_be_run_again():
    names, Ananke = CODE.names, ANANKE.Ananke
    density = GENERATOR.EXTINCTION_0 / 3.1 * 2.5e22
    constants = importlib.import_module(f"{ANANKE.__package__}._constants")
    assert (constants.TOTAL_TO_SELECTIVE, constants.Q_DUST) == (3.1, 2.5e22)      # (those that the density above is made with)
    df = make_catalogue(dec=[10.0])
    steps = [lambda: Ananke._Ananke__pp_observed_mags(df, [BAND], names.dmod),
             lambda: EXTINCTION.ExtinctionDriver._ExtinctionDriver__pp_pipeline(
                 df, lambda positions: np.full(len(positions), density), constants.Q_DUST, constants.TOTAL_TO_SELECTIVE,
                 {names.extinction}, [{BAND: GENERATOR.COEFFICIENT}], names.dmod, Ananke._intrinsic_mag_template),
             lambda: ERRORS.ErrorModelDriver._ErrorModelDriver__pp_pipeline(
                 df, {names.error}, [{BAND: GENERATOR.SIGMA, "dec": 0.1}], names.dmod, Ananke._intrinsic_mag_template,
                 EXTINCTION.ExtinctionDriver._extinction_template)]
    with mock.patch.object(np.random, "randn", lambda n: np.full(n, GENERATOR.DRAW)):
        for step in steps:
            step()
            once = df.copy()
            step()                                  # (a second time, as when it stopped part of the way and runs again)
            pd.testing.assert_frame_equal(df, once)
    assert df[BAND].iloc[0] == pytest.approx(GENERATOR.ABSOLUTE + GENERATOR.DISTANCE_MODULUS
                                              + GENERATOR.COEFFICIENT * GENERATOR.EXTINCTION_0 + GENERATOR.SIGMA * GENERATOR.DRAW)


def test_the_error_model_covers_the_astrometry_with_the_same_columns_and_a_property_is_its_clean_value_plus_its_error():
    df = make_catalogue(dec=[10.0])
    run_the_steps(df, {BAND: GENERATOR.SIGMA, "dec": 0.1})()
    errors = ERRORS.ErrorModelDriver
    for template, name in ((errors._sigma_template, "dec_Sig"), (errors._error_template, "dec_Err"),
                           (errors._clean_template, "dec_Clean")):
        assert template("dec") == name and name in df.columns
    assert df["dec_Clean"].iloc[0] == pytest.approx(10.0) and df["dec_Err"].iloc[0] == pytest.approx(0.1 * GENERATOR.DRAW)
    assert df["dec"].iloc[0] == pytest.approx(df["dec_Clean"].iloc[0] + df["dec_Err"].iloc[0])
    # a magnitude has no clean column: its value without the error is the sum of the three columns that the steps make
    assert errors._clean_template(BAND) not in df.columns
    assert df[BAND].iloc[0] - df[errors._error_template(BAND)].iloc[0] == pytest.approx(
        df[f"{BAND}_Intrinsic"].iloc[0] + df["dmod"].iloc[0] + df[f"A_{BAND}"].iloc[0])


def fake_ananke(particles=None, mw_model=None, ignore=False):
    """An object with what the steps of the post-processing read of an Ananke object, that keeps whether they ran."""
    ran = []
    extinction = SimpleNamespace(_col_density=EXTINCTION.ExtinctionDriver._col_density, mw_model=mw_model)
    fake = SimpleNamespace(particles=particles or {}, _extinctiondriver_proxy=extinction,
                           _errormodeldriver_proxy=SimpleNamespace(ignore=ignore), ran=ran)
    return fake, ran


def run_a_step(step, fake, ran, what):
    """Runs a step of the post-processing, with its property that does the work (``extinctions`` or ``errors``) recorded."""
    cls = type("Recorded", (), {what: property(lambda self: ran.append(what))})
    recorded = cls()
    recorded.__dict__.update(vars(fake))
    step(recorded)


def test_the_extinction_step_runs_if_the_particles_have_a_column_density_or_the_driver_has_a_model_and_not_otherwise():
    column = EXTINCTION.ExtinctionDriver._col_density
    assert column == "log10_NH"                                                  # (the key that the README gives)
    for particles, mw_model, runs in (({}, None, False), ({column: [20.0]}, None, True), ({}, "Marshall2006", True)):
        fake, ran = fake_ananke(particles, mw_model)
        run_a_step(ANANKE.Ananke._pp_extinctions, fake, ran, "extinctions")
        assert bool(ran) is runs, (particles, mw_model)


def test_the_error_step_runs_unless_the_driver_is_told_to_ignore_the_error_model():
    for ignore, runs in ((False, True), (True, False)):
        fake, ran = fake_ananke(ignore=ignore)
        run_a_step(ANANKE.Ananke._pp_errors, fake, ran, "errors")
        assert bool(ran) is runs


def test_a_run_goes_through_the_three_steps_in_order_and_not_at_all_without_post_processing():
    for no_post_processing in (False, True):
        output = mock.MagicMock()
        fake = SimpleNamespace(_refuse_removed_keywords=mock.MagicMock(), _run_galaxia=mock.MagicMock(return_value=output),
                               _pp_observed_mags=mock.MagicMock(), _pp_extinctions=mock.MagicMock(), _pp_errors=mock.MagicMock())
        assert ANANKE.Ananke.run(fake, no_post_processing=no_post_processing) is output
        described = [call.kwargs["description"] for call in output.check_state_before_running.call_args_list]
        assert described == ([] if no_post_processing else ["ananke_pp_observed_mags", "ananke_pp_extinctions", "ananke_pp_errors"])


def anatomy_of_the_readme():
    readme = (ROOT / "README.md").read_text()
    return readme.split("### Anatomy of a magnitude")[1].split("\n### ")[0]


def test_the_anatomy_is_the_first_subsection_of_the_part_on_the_hood_and_the_errors_follow_the_extinction_and_the_assumptions_and_limits_close_the_part():
    headings = re.findall(r"^### (.*)$", (ROOT / "README.md").read_text().split("## What's under the hood")[1].split("\n## ")[0],
                          flags=re.M)
    assert headings == ["Anatomy of a magnitude", "Kernels", "Age windows", "Stars", "Observer and frames", "Extinction", "Errors", "Assumptions and limits"]


def test_the_readme_names_the_columns_of_the_band_as_the_code_makes_them_and_the_keywords_that_the_code_has():
    section, names = anatomy_of_the_readme(), CODE.names
    for column in (names.intrinsic, names.dmod, names.extinction, names.extinction_0, names.error, names.sigma, BAND):
        assert f"`{column}`" in section, column
    # the keywords of the steps are those of the code
    assert "`log10_NH`" in section and EXTINCTION.ExtinctionDriver._col_density == "log10_NH"
    # (the column density that the catalog keeps is not the one of the particles, and it is not a logarithm)
    assert "the column density `col_NH`" in section and EXTINCTION.ExtinctionDriver._interp_col_dens == "col_NH"
    assert "column density `log10_NH` (see Extinction)" not in section
    assert "`E(B-V)`" in section and EXTINCTION.ExtinctionDriver._reddening == "E(B-V)"
    assert "`run(no_post_processing=True)`" in section
    assert "no_post_processing" in inspect.signature(ANANKE.Ananke.run).parameters
    assert "`'ignore': True`" in section and "ignore" in source_of(ERRORS) and "mw_model" in source_of(EXTINCTION)
    assert "`observed_magnitudes`" in section and "`extinctions`" in section and "`error_modeling`" in section


def test_the_readme_gives_the_figure_of_the_anatomy_and_the_formulas_of_the_terms():
    section = anatomy_of_the_readme()
    assert "magnitude_anatomy.svg" in section and (STATIC / "magnitude_anatomy.svg").exists()
    assert "$m = M + \\mu + A + \\epsilon$" in section
    for symbol in ("$M$", "$\\mu$", "$A$", "$\\epsilon$", "$\\sigma$"):
        assert symbol in section, symbol
    # the toy star of the caption is the one of the figure
    assert f"{GENERATOR.EXTINCTION_0}" in section and f"{GENERATOR.DRAW}" in section and "1 kpc" in section


def test_the_docstring_of_run_gives_the_steps_in_their_order_and_the_same_sum_with_the_figure_in_its_notes():
    # (as it is written in the source, where the placeholders are not filled in yet)
    source = (ROOT / "src" / "ananke" / "Ananke.py").read_text(encoding="utf-8")
    run = next(node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef) and node.name == "run")
    docstring = ast.get_docstring(run, clean=False)
    doc = " ".join(docstring.split())
    assert doc.index("* The observed magnitudes") < doc.index("* The extinction,") < doc.index("* The error model,")
    assert "the magnitude of a band is the sum of four of the columns above: $m = M + μ + A + ε$" in doc
    assert docstring.count(".. figure:: /_static/magnitude_anatomy.svg") == 1
    # and what comes after the figure is not more columns: the figure ends the notes
    assert docstring.rstrip().endswith("its own column.")
