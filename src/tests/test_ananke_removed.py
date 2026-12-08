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
Tests of what Ananke no longer accepts: the keywords r_min, r_max, rSun0, rSun1, rSun2, vSun0, vSun1 and vSun2, which are
Galaxia's own for the shell and for the observer, and the keys pos and vel of the dictionary of the observer. Galaxia takes the
keywords by itself, so that they would win in Galaxia over the shell and the observer of the Ananke object, which would then
know others than those of the survey: they are refused, with what replaces them (the keywords rshell and observer).
"""
import warnings

import pytest

from ..ananke.Ananke import Ananke


def make_ananke(**keywords):
    particles = Ananke.make_dummy_particles_input(40, with_kernels=True)
    return Ananke(particles, "sim", **keywords)


def warnings_of(function):
    """What a call warns, as (category, message) pairs, and its result."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = function()
    return [(warning.category, str(warning.message)) for warning in caught], result


def deprecations(caught):
    """The messages of the warnings that say that something will be deprecated."""
    return [message for category, message in caught if category is DeprecationWarning and "will be deprecated" in message]


# -- the keywords of Galaxia for the shell and for the observer ----------------------------------------------

@pytest.mark.parametrize("name", ["r_min", "r_max"])
def test_the_keywords_r_min_and_r_max_are_refused_and_the_keyword_rshell_is_what_replaces_them(name):
    with pytest.raises(TypeError, match=rf"{name} is no longer accepted.*keyword rshell"):
        make_ananke(**{name: 10.0})


@pytest.mark.parametrize("name", ["rSun0", "rSun1", "rSun2"])
def test_the_keywords_of_the_observer_position_are_refused_and_the_keyword_observer_is_what_replaces_them(name):
    with pytest.raises(TypeError, match=rf"{name} is no longer accepted.*position of the observer.*keyword observer"):
        make_ananke(**{name: 1.0})


@pytest.mark.parametrize("name", ["vSun0", "vSun1", "vSun2"])
def test_the_keywords_of_the_observer_velocity_are_refused_and_the_keyword_observer_is_what_replaces_them(name):
    pattern = rf"{name} is no longer accepted.*velocity of the observer.*keyword observer"
    with pytest.raises(TypeError, match=pattern) as raised:
        make_ananke(**{name: 1.0})
    assert f"'{Ananke._pos}'" in str(raised.value) and f"'{Ananke._vel}'" in str(raised.value)   # (the keys of the dictionary)


@pytest.mark.parametrize("keywords", [
    dict(rshell=[0, 400], r_max=999.0),
    dict(rshell=[0, 400], r_min=1.0),
    dict(observer=[1.0, 2.0, 3.0], rSun0=5.0),
    dict(observer={Ananke._pos: [1.0, 2.0, 3.0], Ananke._vel: [4.0, 5.0, 6.0]}, vSun0=5.0),
], ids=["r_max with rshell", "r_min with rshell", "rSun0 with observer", "vSun0 with observer"])
def test_the_keywords_are_refused_also_when_what_replaces_them_is_given(keywords):
    with pytest.raises(TypeError, match="no longer accepted"):
        make_ananke(**keywords)


def test_keywords_that_are_refused_together_are_all_said_in_one_error():
    with pytest.raises(TypeError) as raised:
        make_ananke(r_min=1.0, rSun0=1.0, rSun2=1.0, vSun1=1.0)
    sentences = str(raised.value).splitlines()
    assert len(sentences) == 3
    assert sentences[0].startswith("The keyword r_min is no longer accepted") and "keyword rshell" in sentences[0]
    assert sentences[1].startswith("The keywords rSun0, rSun2 are no longer accepted")
    assert "position of the observer" in sentences[1]
    assert sentences[2].startswith("The keyword vSun1 is no longer accepted") and "velocity of the observer" in sentences[2]
    assert not any("by run" in sentence or "when the Ananke object is made" in sentence for sentence in sentences)


def test_the_other_keywords_of_galaxia_are_still_given_to_it():
    ananke = make_ananke(rshell=[0, 400], sampling_factor=0.01)
    assert ananke.parameters == {"sampling_factor": 0.01}


def test_nothing_is_announced_as_deprecated_to_a_user_who_does_not_use_what_was():
    caught, _ = warnings_of(lambda: make_ananke())
    assert deprecations(caught) == [], caught


def test_the_shell_is_the_default_one_when_none_is_given():
    _, ananke = warnings_of(lambda: make_ananke())
    assert ananke.universe_rshell.tolist() == Ananke._def_uni_rshell.tolist()


def test_the_documentation_of_the_constructor_says_that_the_keywords_are_not_accepted():
    documentation = Ananke.__init__.__doc__
    for name in ("r_min", "r_max", "rSun0", "rSun1", "rSun2", "vSun0", "vSun1", "vSun2"):
        assert name in documentation, name
    assert "not accepted" in documentation


# -- the same keywords given to the run -------------------------------------------------------------------------

REFUSED = ["r_min", "r_max", "rSun0", "rSun1", "rSun2", "vSun0", "vSun1", "vSun2"]


@pytest.fixture
def galaxia_runs(monkeypatch):
    """Replace what a run does with Galaxia by what says that it was done."""
    runs = []
    monkeypatch.setattr(Ananke, "_run_galaxia", lambda self, **keywords: runs.append(keywords))
    return runs


@pytest.mark.parametrize("name", REFUSED)
def test_the_keywords_are_refused_by_the_run_too_before_anything_is_done(name, galaxia_runs):
    ananke = make_ananke(rshell=[0, 400])
    with pytest.raises(TypeError, match=rf"{name} is not accepted by run.*when the Ananke object is made"):
        ananke.run(**{name: 1.0})
    assert galaxia_runs == []


def test_a_run_that_is_refused_changes_nothing_of_the_object(galaxia_runs):
    ananke = make_ananke(rshell=[0, 400])
    with pytest.raises(TypeError):
        ananke.run(caching=True, append_hash=True, r_max=999.0)
    assert ananke.caching is False and ananke.append_hash is None and galaxia_runs == []


def test_the_run_says_all_the_keywords_that_it_refuses_with_where_they_are_given(galaxia_runs):
    ananke = make_ananke(rshell=[0, 400])
    with pytest.raises(TypeError) as raised:
        ananke.run(r_min=1.0, vSun0=1.0)
    sentences = str(raised.value).splitlines()
    assert len(sentences) == 2
    assert sentences[0].startswith("The keyword r_min is not accepted by run") and "keyword rshell" in sentences[0]
    assert sentences[1].startswith("The keyword vSun0 is not accepted by run") and "velocity of the observer" in sentences[1]
    assert all(sentence.endswith("when the Ananke object is made") for sentence in sentences)


def test_the_documentation_of_the_run_says_that_the_keywords_are_not_accepted():
    documentation = Ananke.run.__doc__
    assert all(name in documentation for name in REFUSED) and "not accepted by this" in documentation


# -- the keys pos and vel of the dictionary of the observer -----------------------------------------------------

@pytest.mark.parametrize("keys, said", [
    (["pos"], ["'pos' (use '{pos}' instead)"]),
    (["vel"], ["'vel' (use '{vel}' instead)"]),
    (["pos", "vel"], ["'pos' (use '{pos}' instead)", "'vel' (use '{vel}' instead)"]),
], ids=["pos", "vel", "pos and vel"])
def test_the_keys_pos_and_vel_of_the_observer_are_refused_with_the_keys_that_replace_them(keys, said):
    with pytest.raises(ValueError, match="of the observer dictionary") as raised:
        make_ananke(observer={key: [1.0, 2.0, 3.0] for key in keys})
    for text in said:
        assert text.format(pos=Ananke._pos, vel=Ananke._vel) in str(raised.value)


def test_the_new_keys_of_the_observer_are_accepted_without_a_warning_and_the_dictionary_is_not_changed():
    observer = {Ananke._pos: [1.0, 2.0, 3.0], Ananke._vel: [4.0, 5.0, 6.0]}
    caught, ananke = warnings_of(lambda: make_ananke(observer=observer))
    assert deprecations(caught) == []
    assert list(observer) == [Ananke._pos, Ananke._vel] and observer[Ananke._pos] == [1.0, 2.0, 3.0]
    assert ananke.observer_position.tolist() == [1.0, 2.0, 3.0] and ananke.observer_velocity.tolist() == [4.0, 5.0, 6.0]


# -- the property galaxia_isochrones -----------------------------------------------------------------------------

def test_the_property_galaxia_isochrones_is_gone_and_galaxia_photosystems_is_what_replaces_it():
    ananke = make_ananke(rshell=[0, 400])
    with pytest.raises(AttributeError, match="galaxia_isochrones"):
        ananke.galaxia_isochrones
    assert not hasattr(Ananke, "galaxia_isochrones") and len(ananke.galaxia_photosystems) >= 1


if __name__ == '__main__':
    pass
