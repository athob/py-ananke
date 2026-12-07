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
Tests of what Ananke deprecates: the keywords r_min and r_max for the shell, the keywords rSun0, rSun1 and rSun2 for the
position of the observer, the keys pos and vel of the dictionary of the observer, and the properties galaxia_isochrones and
_output. They are in a file of their own so that what is removed takes its tests with it, by removing the part of this file
that is about it.
"""
import warnings

import numpy as np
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


# -- the keywords r_min and r_max, for the shell -----------------------------------------------------------

def test_the_keywords_r_min_and_r_max_are_the_shell_and_are_announced_as_deprecated():
    caught, ananke = warnings_of(lambda: make_ananke(r_min=1.0, r_max=300.0))
    assert any("r_min & r_max will be deprecated" in message for message in deprecations(caught))
    assert ananke.universe_rshell.tolist() == [1.0, 300.0]


def test_one_of_the_keywords_r_min_and_r_max_has_the_default_for_the_other():
    _, only_maximum = warnings_of(lambda: make_ananke(r_max=300.0))
    assert only_maximum.universe_rshell.tolist() == [Ananke._def_uni_rshell[0], 300.0]
    _, only_minimum = warnings_of(lambda: make_ananke(r_min=2.0))
    assert only_minimum.universe_rshell.tolist() == [2.0, Ananke._def_uni_rshell[1]]


def test_the_shell_is_the_default_one_when_none_is_given():
    _, ananke = warnings_of(lambda: make_ananke())
    assert ananke.universe_rshell.tolist() == Ananke._def_uni_rshell.tolist()


@pytest.mark.xfail(raises=AssertionError, reason=(
    "the deprecation of r_min and r_max is announced whenever rshell is not given, also when neither is, so that a user who "
    "gives none of the three, or who has never heard of them, is told that something that they did not use will be "
    "deprecated"))
def test_nothing_is_announced_as_deprecated_to_a_user_who_does_not_use_what_is_deprecated():
    caught, _ = warnings_of(lambda: make_ananke())
    assert deprecations(caught) == [], caught


@pytest.mark.xfail(raises=AssertionError, reason=(
    "the message about r_min and r_max says to use instead the keyword observer, when it is rshell that replaces them"))
def test_what_replaces_the_keywords_r_min_and_r_max_is_said_to_be_the_keyword_rshell():
    caught, _ = warnings_of(lambda: make_ananke(r_min=1.0, r_max=300.0))
    messages = [message for message in deprecations(caught) if "r_min" in message]
    assert messages and all("kwarg rshell" in message for message in messages), messages


# -- the keywords rSun0, rSun1 and rSun2, for the position of the observer ------------------------------------

@pytest.mark.xfail(raises=AssertionError, reason=(
    "the keywords are looked for with re.match(',rSun[012],', ',,'.join(keys)), which looks for them at the start of a string "
    "that never starts with a comma: they are never found, and what the code does to announce them and to make the observer "
    "of them never happens"))
def test_the_keywords_rSun0_rSun1_and_rSun2_are_announced_as_deprecated():
    caught, _ = warnings_of(lambda: make_ananke(rshell=[0, 400], rSun0=1.0, rSun1=2.0, rSun2=3.0))
    assert any("rSun" in message for message in deprecations(caught)), caught


@pytest.mark.xfail(raises=AssertionError, reason=(
    "the keywords are not taken for the observer, whose position stays the default, while they stay in the parameters, that "
    "go to Galaxia: the survey is made around the position that the user gave, and the extinctions and the observed "
    "distances of the object are made around the default one"))
def test_the_keywords_rSun0_rSun1_and_rSun2_are_the_position_of_the_observer():
    _, ananke = warnings_of(lambda: make_ananke(rshell=[0, 400], rSun0=1.0, rSun1=2.0, rSun2=3.0))
    assert ananke.observer_position.tolist() == [1.0, 2.0, 3.0]
    assert [ananke._galaxia_kwargs[f"rSun{i}"] for i in range(3)] == ananke.observer_position.tolist()


# -- the keys pos and vel of the dictionary of the observer -------------------------------------------------

def test_the_keys_pos_and_vel_of_the_observer_are_announced_as_deprecated_and_are_those_of_the_new_keys():
    caught, ananke = warnings_of(lambda: make_ananke(rshell=[0, 400],
                                                     observer={"pos": [1.0, 2.0, 3.0], "vel": [4.0, 5.0, 6.0]}))
    messages = deprecations(caught)
    assert any("key 'pos'" in message and f"key '{Ananke._pos}'" in message for message in messages)
    assert any("key 'vel'" in message and f"key '{Ananke._vel}'" in message for message in messages)
    assert ananke.observer_position.tolist() == [1.0, 2.0, 3.0] and ananke.observer_velocity.tolist() == [4.0, 5.0, 6.0]
    assert ananke.observer.parameters == {}                       # the old keys are renamed, and not kept besides the new


def test_one_of_the_old_keys_is_enough_to_be_announced():
    caught, ananke = warnings_of(lambda: make_ananke(rshell=[0, 400], observer={"pos": [1.0, 2.0, 3.0]}))
    assert len(deprecations(caught)) == 1 and "key 'pos'" in deprecations(caught)[0]
    assert ananke.observer_position.tolist() == [1.0, 2.0, 3.0]


def test_the_new_keys_of_the_observer_are_not_announced():
    caught, _ = warnings_of(lambda: make_ananke(rshell=[0, 400],
                                                observer={Ananke._pos: [1.0, 2.0, 3.0], Ananke._vel: [4.0, 5.0, 6.0]}))
    assert deprecations(caught) == []


# -- the properties galaxia_isochrones and _output -----------------------------------------------------------

def test_the_isochrones_of_galaxia_are_its_photometric_systems_and_the_property_is_announced_as_deprecated():
    ananke = make_ananke(rshell=[0, 400])
    caught, isochrones = warnings_of(lambda: ananke.galaxia_isochrones)
    assert len(deprecations(caught)) == 1 and "galaxia_photosystems" in deprecations(caught)[0]
    assert [system.key for system in isochrones] == [system.key for system in ananke.galaxia_photosystems]


def test_the_output_is_the_output_of_galaxia_and_the_property_is_announced_as_deprecated():
    ananke = make_ananke(rshell=[0, 400])
    output = object()
    ananke._Ananke__galaxia_output = output
    caught, result = warnings_of(lambda: ananke._output)
    assert len(deprecations(caught)) == 1 and "_galaxia_output" in deprecations(caught)[0]
    assert result is output


if __name__ == '__main__':
    pass
