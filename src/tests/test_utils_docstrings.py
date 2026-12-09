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
Tests of extract_parameters_from_docstring and extract_notes_from_docstring, the two helpers that take the description of the
parameters, or the notes, out of a docstring in the numpy style, so that Ananke can build its documentation out of that of
Galaxia, of format_docstring, the helper of Galaxia that fills the placeholders of a docstring with them (and that does
nothing where Python has removed the docstrings), and of the documentation that they build.

What they give is the work of docstring_parser, and what is asked of it here is what the helpers promise: the parameters that
are asked for and no other, in the order of the docstring, whole with the lines of their description, without the header of
their section, and one after the other with a blank line between them.
"""
import re
import subprocess
import sys
import textwrap

import docstring_parser
import pytest
from galaxia_ananke import Output as GalaxiaOutput

from ..ananke import utils
from ..ananke.Ananke import Ananke

DOCSTRING = """
Summary line of the function.

Parameters
----------
alpha : int
    The first one.
beta : str, optional
    The second one,
    over two lines.
gamma, delta : float
    The third and the fourth ones, that are given together.
epsilon : bool
    The fifth one.

Returns
-------
result : int
    What the function gives.

Notes
-----
First line of the notes.

Second paragraph of the notes, with its own sentence.
"""

NO_NOTES = """
Summary line of the function.

Parameters
----------
alpha : int
    The first one.
"""

TEXTS = {"alpha": "The first one.", "beta": "The second one,", "gamma, delta": "The third and the fourth ones",
         "epsilon": "The fifth one."}


def parameters(**keywords):
    return utils.extract_parameters_from_docstring(DOCSTRING, **keywords)


def has(result, name):
    """Whether the parameter is in what was extracted, by its line, and by the first words of its description."""
    return re.search(rf"^{re.escape(name)} : ", result, flags=re.M) is not None and TEXTS[name] in result


# -- the parameters ---------------------------------------------------------------------------------------

def test_without_a_selection_all_the_parameters_are_given_with_the_lines_of_their_descriptions():
    result = parameters()
    assert all(has(result, name) for name in TEXTS)
    assert "over two lines." in result and "that are given together." in result


def test_what_is_not_a_parameter_is_not_given():
    result = parameters()
    for text in ("Summary line", "What the function gives", "First line of the notes", "Second paragraph"):
        assert text not in result


def test_the_header_of_the_section_is_not_given():
    result = parameters()
    assert "Parameters" not in result and not any(set(line) == {"-"} for line in result.splitlines() if line)


def test_only_the_parameters_that_are_asked_for_are_given():
    result = parameters(parameters=["alpha", "epsilon"])
    assert has(result, "alpha") and has(result, "epsilon")
    assert not has(result, "beta") and "The second one" not in result and "gamma" not in result


def test_the_parameters_that_are_ignored_are_not_given_and_the_others_are():
    result = parameters(ignore=["beta", "epsilon"])
    assert has(result, "alpha") and has(result, "gamma, delta")
    assert "The second one" not in result and "The fifth one" not in result


def test_a_parameter_that_is_asked_for_and_ignored_is_not_given():
    result = parameters(parameters=["alpha", "beta"], ignore=["beta"])
    assert has(result, "alpha") and "The second one" not in result


def test_the_parameters_that_are_given_together_are_asked_for_and_ignored_by_their_names_together():
    assert has(parameters(parameters=["gamma, delta"]), "gamma, delta")
    # (gamma alone is not the name of a parameter: it asks for nothing, and alpha is there for the selection not to be empty)
    assert "The third and the fourth" not in parameters(parameters=["alpha", "gamma"])
    assert "The third and the fourth" not in parameters(ignore=["gamma, delta"])
    assert "The third and the fourth" in parameters(ignore=["gamma"])


def test_a_name_that_is_not_a_parameter_is_asked_for_in_vain_and_ignored_without_harm():
    result = parameters(parameters=["alpha", "nothing"])
    assert has(result, "alpha") and not has(result, "beta")
    assert all(has(parameters(ignore=["nothing"]), name) for name in TEXTS)


def test_the_parameters_keep_the_order_of_the_docstring_whatever_the_order_that_they_are_asked_in():
    asked = parameters(parameters=["epsilon", "alpha", "beta"])
    assert asked.index("alpha : ") < asked.index("beta : ") < asked.index("epsilon : ")


def test_each_parameter_starts_after_a_blank_line():
    lines = parameters().splitlines()
    for position, line in enumerate(lines):
        if re.match(r"^(alpha|beta|gamma, delta|epsilon) : ", line):
            assert position == 0 or lines[position - 1].strip() == "", (position, line)


def test_the_lines_of_a_description_are_indented_under_their_parameter():
    lines = parameters(parameters=["beta"]).splitlines()
    position = next(i for i, line in enumerate(lines) if line.startswith("beta : "))
    assert lines[position + 1].startswith(" ") and "The second one," in lines[position + 1]
    assert lines[position + 2].startswith(" ") and "over two lines." in lines[position + 2]


EVERY_PARAMETER = ["alpha", "beta", "gamma, delta", "epsilon"]


@pytest.mark.parametrize("keywords", [dict(parameters=["nothing"]), dict(parameters=[]), dict(ignore=EVERY_PARAMETER),
                                      dict(parameters=["alpha"], ignore=["alpha"])],
                         ids=["a name that is not a parameter", "no name", "all of them ignored", "asked for and ignored"])
def test_a_selection_that_leaves_no_parameter_gives_nothing_and_does_not_fail(keywords):
    assert parameters(**keywords) == ""


def test_a_docstring_that_has_no_parameter_gives_nothing_and_does_not_fail():
    assert utils.extract_parameters_from_docstring("Summary line of the function.\n\nNotes\n-----\nA note.\n") == ""


# -- the notes --------------------------------------------------------------------------------------------

def test_the_notes_are_given_with_all_their_paragraphs_and_nothing_else():
    result = utils.extract_notes_from_docstring(DOCSTRING)
    assert "First line of the notes." in result and "Second paragraph of the notes, with its own sentence." in result
    for text in ("Summary line", "alpha", "The first one", "What the function gives"):
        assert text not in result


def test_the_header_of_the_notes_is_not_given():
    result = utils.extract_notes_from_docstring(DOCSTRING)
    assert "Notes" not in result and not any(set(line) == {"-"} for line in result.splitlines() if line)


def test_a_docstring_without_notes_gives_no_notes_and_does_not_fail():
    assert utils.extract_notes_from_docstring(NO_NOTES) == ""


# -- where Python removes the docstrings -------------------------------------------------------------------

def test_a_docstring_that_is_missing_gives_nothing_to_extract():
    # python -OO removes every docstring, those of Galaxia that the documentation of Ananke is built from too
    assert utils.extract_parameters_from_docstring(None) == ""
    assert utils.extract_parameters_from_docstring(None, parameters=["alpha"], ignore=["beta"]) == ""
    assert utils.extract_notes_from_docstring(None) == ""


def test_the_placeholders_of_a_docstring_are_filled_with_the_values():
    def function():
        """The default is {default}, and the name {name}."""
    utils.format_docstring(function, default=3, name='sim')
    assert function.__doc__ == "The default is 3, and the name sim."


def test_the_docstring_of_a_method_is_filled_through_its_function():
    class Example:
        @classmethod
        def made(cls):
            """Made with {default}."""
        def called(self):
            """Called with {default}."""
    utils.format_docstring(Example.made, default=1)
    utils.format_docstring(Example.called, default=2)
    assert Example.made.__doc__ == "Made with 1." and Example.called.__doc__ == "Called with 2."


def test_a_function_that_has_no_docstring_is_left_without_it():
    def function():
        pass
    function.__doc__ = None
    utils.format_docstring(function, anything=1)
    assert function.__doc__ is None


def test_python_that_removes_the_docstrings_can_fill_them():
    # python -OO removes every docstring, so the package is imported where each is None: the helper does nothing there, and
    # does not raise as `function.__doc__.format(...)` does. It is loaded from its file, in a process of its own.
    helper_file = sys.modules[utils.format_docstring.__module__].__file__
    code = textwrap.dedent("""
        import importlib.util, sys
        spec = importlib.util.spec_from_file_location("helper_under_OO", sys.argv[1])
        module = importlib.util.module_from_spec(spec)
        sys.modules["helper_under_OO"] = module
        spec.loader.exec_module(module)
        def function():
            \"\"\"The default is {default}.\"\"\"
        if function.__doc__ is not None:
            raise SystemExit("the docstrings were not removed: this is not python -OO")
        module.format_docstring(function, default=1)
        print("left without docstring" if function.__doc__ is None else "made a docstring")
    """)
    result = subprocess.run([sys.executable, '-OO', '-c', code, helper_file], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "left without docstring"


# -- the documentation that is built with them -----------------------------------------------------------------

def documentation_of(thing):
    return thing.__doc__


@pytest.mark.parametrize("thing", [Ananke.__init__, Ananke._run_galaxia, Ananke.run],
                         ids=["__init__", "_run_galaxia", "run"])
def test_what_the_documentation_of_ananke_takes_from_galaxia_is_in_it_and_nothing_is_left_to_be_filled(thing):
    documentation = documentation_of(thing)
    assert documentation and "{parameters_from" not in documentation and "{notes_from" not in documentation


def test_the_documentation_of_the_constructor_has_the_parameters_that_it_takes_from_the_survey_of_galaxia():
    documentation = documentation_of(Ananke.__init__)
    assert "sampling_factor" in documentation and "app_mag_lim_lo" in documentation


def test_the_documentation_of_a_run_has_the_notes_of_the_output_of_galaxia():
    notes = [meta for meta in docstring_parser.parse(GalaxiaOutput.__init__.__doc__).meta if "notes" in meta.args]
    assert notes, "the catalogue of Galaxia has no notes in its documentation"
    first_line = next(line.strip() for line in notes[0].description.splitlines() if line.strip())
    assert first_line[:40] in documentation_of(Ananke._run_galaxia)


def test_the_documentation_of_a_run_does_not_have_the_parameters_that_ananke_makes_itself():
    documentation = documentation_of(Ananke._run_galaxia)
    for name in ("sampling_factor", "cmd_magnames", "parfile"):
        assert not re.search(rf"^\s*{name} : ", documentation, flags=re.M), name


if __name__ == '__main__':
    pass
