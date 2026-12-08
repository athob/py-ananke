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
Tests of Observer and Universe, which store the position and velocity of the observer and the range of distances from it of
the particles that are used. What they are not given, or are given as nan, is what the parameter file of Galaxia has by
default. They need nothing but NumPy, and the defaults that they are checked against are read from where the code reads them.
"""
import re

import numpy as np
import pytest
from galaxia_ananke._defaults import DEFAULTS_FOR_PARFILE

from ..ananke.Observer import Observer
from ..ananke.Universe import Universe

ANANKE = object()                                                 # (they only keep the object that they are made for)
DEFAULT_POSITION = np.array([DEFAULTS_FOR_PARFILE[k] for k in ("rSun0", "rSun1", "rSun2")])
DEFAULT_VELOCITY = np.array([DEFAULTS_FOR_PARFILE[k] for k in ("vSun0", "vSun1", "vSun2")])
DEFAULT_SHELL = np.array([DEFAULTS_FOR_PARFILE[k] for k in ("r_min", "r_max")])


# -- the observer ----------------------------------------------------------------------------------------

def test_an_observer_that_is_given_nothing_is_where_and_as_fast_as_galaxia_has_it_by_default():
    observer = Observer(ANANKE)
    assert observer.position.tolist() == DEFAULT_POSITION.tolist()
    assert observer.velocity.tolist() == DEFAULT_VELOCITY.tolist()


def test_the_position_and_the_velocity_that_are_given_are_used():
    observer = Observer(ANANKE, pos3=[1.0, 2.0, 3.0], vel3=[4.0, 5.0, 6.0])
    assert observer.position.tolist() == [1.0, 2.0, 3.0] and observer.velocity.tolist() == [4.0, 5.0, 6.0]


def test_a_position_given_without_a_velocity_has_the_default_velocity_and_the_other_way_round():
    only_position = Observer(ANANKE, pos3=[1.0, 2.0, 3.0])
    assert only_position.position.tolist() == [1.0, 2.0, 3.0] and only_position.velocity.tolist() == DEFAULT_VELOCITY.tolist()
    only_velocity = Observer(ANANKE, vel3=[4.0, 5.0, 6.0])
    assert only_velocity.position.tolist() == DEFAULT_POSITION.tolist() and only_velocity.velocity.tolist() == [4.0, 5.0, 6.0]


def test_each_coordinate_that_is_nan_is_the_default_one_and_the_others_are_kept():
    observer = Observer(ANANKE, pos3=[np.nan, 2.0, np.nan], vel3=[4.0, np.nan, 6.0])
    assert observer.position.tolist() == [DEFAULT_POSITION[0], 2.0, DEFAULT_POSITION[2]]
    assert observer.velocity.tolist() == [4.0, DEFAULT_VELOCITY[1], 6.0]


def test_what_is_given_is_not_changed_when_its_nans_are_replaced():
    position, velocity = np.array([np.nan, 2.0, 3.0]), np.array([4.0, np.nan, 6.0])
    observer = Observer(ANANKE, pos3=position, vel3=velocity)
    assert np.isnan(position[0]) and np.isnan(velocity[1])
    observer.position[1] = -1.0                                                # nor does the observer share it with the caller
    assert position[1] == 2.0


def test_the_phase_space_of_the_observer_is_its_position_and_then_its_velocity():
    observer = Observer(ANANKE, pos3=[1.0, 2.0, 3.0], vel3=[4.0, 5.0, 6.0])
    assert observer.phase_space.tolist() == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]


def test_the_observer_is_given_to_galaxia_by_the_names_of_the_parameter_file():
    observer = Observer(ANANKE, pos3=[1.0, 2.0, 3.0], vel3=[4.0, 5.0, 6.0])
    assert observer.to_galaxia_kwargs == {"rSun0": 1.0, "rSun1": 2.0, "rSun2": 3.0, "vSun0": 4.0, "vSun1": 5.0, "vSun2": 6.0}
    assert list(observer.to_galaxia_kwargs) == ["rSun0", "rSun1", "rSun2", "vSun0", "vSun1", "vSun2"]


def test_the_observer_keeps_the_object_that_it_is_made_for_and_the_other_parameters():
    observer = Observer(ANANKE, foo=1, bar="two")
    assert observer.ananke is ANANKE and observer.parameters == {"foo": 1, "bar": "two"}
    assert Observer(ANANKE).parameters == {}


@pytest.mark.parametrize("coordinates, shape", [([1.0, 2.0], "(2,)"), ([1.0, 2.0, 3.0, 4.0], "(4,)"), (1.0, "()"),
                                                 ([[1.0], [2.0], [3.0]], "(3, 1)"), ([[1.0, 2.0, 3.0]], "(1, 3)")],
                         ids=["two", "four", "one number", "a column", "a row"])
def test_a_position_or_a_velocity_that_does_not_have_three_coordinates_is_refused_and_says_what_it_got(coordinates, shape):
    said = rf"of the observer must be an array-like of shape \(3,\), got shape {re.escape(shape)}"
    with pytest.raises(ValueError, match=rf"The position {said}"):
        Observer(ANANKE, pos3=coordinates)
    with pytest.raises(ValueError, match=rf"The velocity {said}"):
        Observer(ANANKE, vel3=coordinates)


def test_a_position_or_a_velocity_of_the_right_shape_is_not_refused_and_the_array_given_is_not_changed():
    given = np.array([1.0, np.nan, 3.0])
    observer = Observer(ANANKE, pos3=given, vel3=[4, 5, 6])
    assert observer.position.tolist() == [1.0, DEFAULT_POSITION[1], 3.0] and observer.velocity.tolist() == [4, 5, 6]
    assert np.isnan(given[1])


# -- the universe ----------------------------------------------------------------------------------------------

def test_a_shell_that_is_nan_is_the_default_one():
    universe = Universe(ANANKE, [np.nan, np.nan])
    assert universe.rshell.tolist() == DEFAULT_SHELL.tolist()


def test_the_shell_that_is_given_is_used_and_each_limit_that_is_nan_is_the_default_one():
    assert Universe(ANANKE, [10.0, 400.0]).rshell.tolist() == [10.0, 400.0]
    assert Universe(ANANKE, [np.nan, 400.0]).rshell.tolist() == [DEFAULT_SHELL[0], 400.0]
    assert Universe(ANANKE, [10.0, np.nan]).rshell.tolist() == [10.0, DEFAULT_SHELL[1]]


def test_a_shell_can_be_given_as_a_tuple_or_an_array_of_numbers_of_any_kind():
    assert Universe(ANANKE, (0, 400)).rshell.tolist() == [0, 400]
    assert Universe(ANANKE, np.array([1.5, 2.5])).rshell.tolist() == [1.5, 2.5]


def test_the_shell_that_is_given_is_not_changed_when_its_nans_are_replaced():
    shell = np.array([np.nan, 7.0])
    universe = Universe(ANANKE, shell)
    assert np.isnan(shell[0])
    universe.rshell[1] = -1.0
    assert shell[1] == 7.0


def test_the_universe_is_given_to_galaxia_by_the_names_of_the_parameter_file():
    universe = Universe(ANANKE, [10.0, 400.0])
    assert universe.to_galaxia_kwargs == {"r_min": 10.0, "r_max": 400.0}
    assert list(universe.to_galaxia_kwargs) == ["r_min", "r_max"]


def test_the_universe_keeps_the_object_that_it_is_made_for_and_the_other_parameters():
    universe = Universe(ANANKE, [0, 1], foo=1, bar="two")
    assert universe.ananke is ANANKE and universe.parameters == {"foo": 1, "bar": "two"}
    assert Universe(ANANKE, [0, 1]).parameters == {}


@pytest.mark.parametrize("shell, shape", [([1.0], "(1,)"), ([1.0, 2.0, 3.0], "(3,)"), (1.0, "()"), ([[1.0, 2.0]], "(1, 2)"),
                                          ([[1.0], [2.0]], "(2, 1)")],
                         ids=["one", "three", "one number", "a row", "a column"])
def test_a_shell_that_does_not_have_two_limits_is_refused_and_says_what_it_got(shell, shape):
    with pytest.raises(ValueError, match=rf"rshell must be an array-like of shape \(2,\), got shape {re.escape(shape)}"):
        Universe(ANANKE, shell)


def test_a_shell_of_two_limits_is_not_refused_and_the_array_given_is_not_changed():
    given = np.array([np.nan, 300.0])
    universe = Universe(ANANKE, given)
    assert universe.rshell.tolist() == [DEFAULT_SHELL[0], 300.0] and np.isnan(given[0])


def test_the_shell_is_not_optional():
    with pytest.raises(TypeError):
        Universe(ANANKE)


if __name__ == '__main__':
    pass
