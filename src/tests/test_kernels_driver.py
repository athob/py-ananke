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
Tests of KernelsDriver, which gives the kernels of the particles of an Ananke object: the ones that it has, those that it
makes from densities that it has (a deprecated way), or those that its estimator makes, for each structure and for the field,
with the age windows that the structure has. They run its code with an Ananke object made for the tests (see fakes.py) and an
estimator that records what it is asked and gives kernels that tell which call made them. The estimator of EnBiD is given
densities of the tests, and what it makes of them is checked against what a kernel is: the 6-dimensional volume that it makes,
with the density, contains the mass of the particle.
"""
import ast
import contextlib
import importlib
import inspect
import io
import pathlib
import re
from types import SimpleNamespace

import enbid_ananke
import numpy as np
import pytest

from ..ananke._constants import POS_TAG, VEL_TAG
from ..ananke.KernelsDriver import KernelsDriver
from .fakes import FakeAnanke

MODULE = importlib.import_module("..ananke.KernelsDriver", __package__)


# -- the data of the tests --------------------------------------------------------------------------------

class Estimator:
    """An estimator of kernels that keeps what it is asked, and gives for each call kernels that are the number of the call,
    and ten times it, so that a kernel tells which call made it."""
    def __init__(self):
        self.calls = []

    def __call__(self, positions, velocities, masses, ngb=None, **parameters):
        self.calls.append({"positions": positions.copy(), "velocities": velocities.copy(), "masses": masses.copy(), "ngb": ngb,
                           "parameters": parameters})
        n = len(positions)
        return np.column_stack([np.full(n, float(len(self.calls))), np.full(n, 10.0 * len(self.calls))])


def make_ananke(n=12, ages="none", masses=1.0, kernels=None, verbose=None, **particles):
    rng = np.random.default_rng(0)
    given = dict(particles)
    if kernels is not None:
        given["kernels"] = kernels
    return FakeAnanke(particles=given, particle_positions=rng.normal(size=(n, 3)), particle_velocities=rng.normal(size=(n, 3)),
                      particle_masses=np.full(n, masses), particle_ages=None if isinstance(ages, str) else np.asarray(ages),
                      name="fake", ngb=64, caching=False, verbose=verbose)


def make_driver(ananke=None, estimator=None, **parameters):
    estimator = estimator if estimator is not None else Estimator()
    return KernelsDriver(ananke if ananke is not None else make_ananke(), kernels_estimator=estimator, **parameters), estimator


# -- the particles and the parameters ------------------------------------------------------------------------

def test_the_driver_takes_what_it_needs_of_the_particles_from_its_ananke_object():
    ananke = make_ananke(ages=np.arange(12.0))
    driver, _ = make_driver(ananke, foo=1, bar="two")
    for name in ("particle_positions", "particle_velocities", "particle_masses", "particle_ages", "name", "ngb", "caching", "verbose"):
        assert getattr(driver, name) is getattr(ananke, name), name
    assert driver.ananke is ananke and driver.parameters == {"foo": 1, "bar": "two"}


def test_the_structures_and_the_field_are_those_that_are_given_normalized():
    mask = np.arange(12) < 4
    driver, _ = make_driver(structures={"bulge": {"mask": mask, "age_window": {"nodes": 3}}}, field={"kind": "hat"})
    assert set(driver.structures) == {"bulge"} and driver.structures["bulge"]["age_window"]["nodes"] == 3
    assert driver.structures["bulge"]["mask"].tolist() == mask.tolist()
    assert driver.field["kind"] == "hat" and driver.field["nodes"] == 1
    assert make_driver()[0].structures == {} and make_driver()[0].field == KernelsDriver._default_age_window


def test_the_estimator_that_is_given_is_the_one_that_is_used_and_by_default_it_is_that_of_enbid():
    driver, estimator = make_driver()
    assert driver._kernels_estimator is estimator
    by_default = KernelsDriver(make_ananke(kernels=np.ones((12, 2))))
    assert by_default._kernels_estimator == by_default._KernelsDriver__enbid_kernel_estimator


def test_the_kernels_that_the_particles_have_are_used_and_the_estimator_is_not_asked():
    kernels = np.arange(24.0).reshape(12, 2)
    driver, estimator = make_driver(make_ananke(kernels=kernels))
    assert driver.kernels is kernels and driver.particle_kernels is kernels and estimator.calls == []


def test_densities_that_the_particles_have_are_a_deprecated_way_to_give_kernels():
    rng = np.random.default_rng(1)
    rho_pos, rho_vel = rng.uniform(1.0, 5.0, 12), rng.uniform(1.0, 5.0, 12)
    with pytest.warns(DeprecationWarning, match="rho_pos"):
        both = make_driver(make_ananke(rho_pos=rho_pos, rho_vel=rho_vel))[0]
    assert both.kernels.shape == (12, 2)
    # (the radius of a ball that has that density, for a mass of 1)
    assert both.kernels[:, 0] == pytest.approx(1.0 / np.cbrt(4.0 / 3.0 * np.pi * rho_pos), rel=1e-12)
    assert both.kernels[:, 1] == pytest.approx(1.0 / np.cbrt(4.0 / 3.0 * np.pi * rho_vel), rel=1e-12)
    with pytest.warns(DeprecationWarning, match="rho_pos"):
        only_positions = make_driver(make_ananke(rho_pos=rho_pos))[0]
    assert only_positions.kernels.shape == (12, 1)


def test_without_kernels_the_estimator_is_asked_when_the_kernels_are_first_wanted_and_only_then():
    driver, estimator = make_driver()
    assert driver.particle_kernels is None and estimator.calls == []              # nothing is made when the driver is
    first = driver.kernels
    assert first.shape == (12, 2) and len(estimator.calls) == 1
    assert driver.kernels is first and len(estimator.calls) == 1                  # and it is made once


def test_the_kernels_can_be_set():
    driver, estimator = make_driver()
    given = np.ones((12, 2))
    driver.kernels = given
    assert driver.kernels is given and estimator.calls == []


# -- the estimator, for the structures and the field ---------------------------------------------------------

def test_the_estimator_is_given_the_particles_their_velocities_their_masses_the_number_of_neighbors_and_the_parameters():
    ananke = make_ananke(masses=3.0)
    driver, estimator = make_driver(ananke, foo=1, bar="two")
    driver._compute_kernels()
    (call,) = estimator.calls
    assert call["positions"].tolist() == ananke.particle_positions.tolist()
    assert call["velocities"].tolist() == ananke.particle_velocities.tolist()
    assert call["masses"].tolist() == [3.0] * 12 and call["ngb"] == 64 and call["parameters"] == {"foo": 1, "bar": "two"}


def test_the_kernels_are_what_the_estimator_gives_for_all_the_particles_when_there_are_no_structures():
    driver, estimator = make_driver()
    kernels = driver._compute_kernels()
    assert kernels.tolist() == [[1.0, 10.0]] * 12 and driver.kernels is kernels


def test_without_age_windows_each_structure_and_the_field_are_one_run_of_the_estimator_on_their_own_particles():
    ananke = make_ananke()
    first, second = np.arange(12) < 4, (np.arange(12) >= 4) & (np.arange(12) < 7)
    driver, estimator = make_driver(ananke, structures={"first": {"mask": first}, "second": {"mask": second}})
    kernels = driver._compute_kernels()
    assert len(estimator.calls) == 3                                               # the structures in order, then the field
    positions = ananke.particle_positions
    for call, group in zip(estimator.calls, (first, second, ~(first | second))):
        assert call["positions"].tolist() == positions[group].tolist()
    assert kernels[first, 0].tolist() == [1.0] * 4 and kernels[second, 0].tolist() == [2.0] * 3
    assert kernels[~(first | second), 0].tolist() == [3.0] * 5 and kernels[:, 1].tolist() == (10.0 * kernels[:, 0]).tolist()


def test_a_structure_that_has_no_particle_is_not_asked_and_when_the_structures_cover_everything_the_field_is_not_either():
    first, nobody = np.arange(12) < 6, np.zeros(12, dtype=bool)
    structures = {"nobody": {"mask": nobody}, "first": {"mask": first}, "second": {"mask": ~first}}
    driver, estimator = make_driver(structures=structures)
    kernels = driver._compute_kernels()
    assert len(estimator.calls) == 2 and kernels[first, 0].tolist() == [1.0] * 6 and kernels[~first, 0].tolist() == [2.0] * 6


def test_masks_that_overlap_are_refused():
    first, second = np.arange(12) < 6, np.arange(12) >= 5                         # the particle 5 is in both
    driver, _ = make_driver(structures={"first": {"mask": first}, "second": {"mask": second}})
    with pytest.raises(ValueError, match=r"structures\['second'\]\['mask'\] overlaps with an earlier structure's mask"):
        driver._compute_kernels()


def test_a_mask_that_does_not_have_the_shape_of_the_particles_is_refused():
    driver, _ = make_driver(structures={"short": {"mask": np.ones(7, dtype=bool)}})
    with pytest.raises(ValueError, match=r"structures\['short'\]\['mask'\] has shape \(7,\), expected \(12,\)"):
        driver._compute_kernels()


def test_the_masks_are_only_looked_at_when_the_kernels_are_made_and_not_when_the_driver_is():
    make_driver(structures={"short": {"mask": np.ones(7, dtype=bool)}})


def test_an_estimator_that_gives_nan_makes_the_computation_fail():
    driver, _ = make_driver(estimator=lambda positions, velocities, masses, **keywords: np.full((len(positions), 2), np.nan))
    with pytest.raises(RuntimeError, match="no kernel estimate"):
        driver._compute_kernels()


# -- the age windows applied to the particles --------------------------------------------------------------

AGES = np.array([0.0, 0.25, 0.5, 0.75, 1.0])
HAT = {"nodes": [0.0, 1.0], "kind": "hat"}


def test_a_particle_has_the_average_weighted_by_the_windows_of_the_kernels_that_they_give_it():
    # a hat between the nodes at 0 and 1: the weights of the particles are 1 - age and age; the first run gives the kernel 1,
    # the second 2, so that the kernel of a particle is (1 - age) 1 + age 2
    ananke = make_ananke(n=5, ages=AGES, masses=2.0)
    driver, estimator = make_driver(ananke, field=HAT)
    kernels = driver._compute_kernels()
    assert len(estimator.calls) == 2
    assert kernels[:, 0] == pytest.approx(1.0 + AGES, abs=1e-12)
    assert kernels[:, 1] == pytest.approx(10.0 * (1.0 + AGES), abs=1e-12)


def test_the_estimator_is_given_the_masses_times_the_weights_of_the_window_and_only_the_particles_that_it_covers():
    ananke = make_ananke(n=5, ages=AGES, masses=2.0)
    driver, estimator = make_driver(ananke, field=HAT)
    driver._compute_kernels()
    first, second = estimator.calls
    # (the weights of the first node, which is not 0 for all but the last particle)
    assert first["masses"] == pytest.approx(2.0 * (1.0 - AGES[:4]), abs=1e-12)
    assert second["masses"] == pytest.approx(2.0 * AGES[1:], abs=1e-12)
    assert first["positions"].tolist() == ananke.particle_positions[:4].tolist()
    assert second["positions"].tolist() == ananke.particle_positions[1:].tolist()


def test_a_window_is_not_run_for_the_particles_that_it_weighs_epsilon_or_less_and_the_others_are_renormalized():
    ananke = make_ananke(n=5, ages=AGES)
    driver, estimator = make_driver(ananke, field={**HAT, "epsilon": 0.3})
    kernels = driver._compute_kernels()
    first, second = estimator.calls
    # (the weights 1, 0.75 and 0.5 of the first node, and 0.5, 0.75 and 1 of the second)
    assert first["positions"].tolist() == ananke.particle_positions[:3].tolist()
    assert second["positions"].tolist() == ananke.particle_positions[2:].tolist()
    # (with one window, its kernel; with two, their mean)
    assert kernels[:, 0] == pytest.approx([1.0, 1.0, 1.5, 2.0, 2.0], abs=1e-12)


@pytest.mark.parametrize("kind, epsilon", [("hat", 0.6), ("piecewise_constant", 1.0)])
def test_a_particle_always_has_a_kernel_whatever_the_epsilon(kind, epsilon):
    ananke = make_ananke(n=5, ages=AGES)
    driver, _ = make_driver(ananke, field={"nodes": [0.0, 1.0], "kind": kind, "epsilon": epsilon})
    assert (driver._compute_kernels() > 0.0).all()


# ages between the nodes 0 and 1 whose largest window is not a tie: the weights are 1 - age and age
UNTIED_AGES = np.array([0.0, 0.4, 0.45, 0.6, 1.0])


@pytest.mark.parametrize("epsilon", [0.7, 0.99, 1.0, 5.0, 1e6])
def test_a_particle_whose_windows_all_weigh_epsilon_or_less_has_the_kernel_of_its_largest_window(epsilon):
    # the run of the first window gives the kernel 1, and of the second 2: the particles at 0.4 and 0.45 have the first as
    # their largest window, and the one at 0.6 the second, whereas the others are at their nodes
    ananke = make_ananke(n=5, ages=UNTIED_AGES)
    driver, estimator = make_driver(ananke, field={"nodes": [0.0, 1.0], "kind": "hat", "epsilon": epsilon})
    kernels = driver._compute_kernels()
    assert kernels[:, 0] == pytest.approx([1.0, 1.0, 1.0, 2.0, 2.0], abs=1e-12)
    assert kernels[:, 1] == pytest.approx([10.0, 10.0, 10.0, 20.0, 20.0], abs=1e-12)
    assert len(estimator.calls) == 2


@pytest.mark.parametrize("epsilon, expected", [
    (0.3, [1.0, 1.4, 1.45, 1.6, 2.0]),             # all the weights that are not 0 are above it: the mean of the kernels
    (0.42, [1.0, 1.0, 1.45, 2.0, 2.0]),            # the weights 0.4 are dropped, not the 0.45, nor the 0.55 and the 0.6
    (0.5, [1.0, 1.0, 1.0, 2.0, 2.0]),              # the weights 0.4 and 0.45 are dropped: the windows that are left are alone
], ids=["below all", "between 0.4 and 0.45", "between 0.45 and 0.55"])
def test_the_windows_of_a_particle_that_weigh_epsilon_or_less_are_dropped_unless_they_are_all_it_has(epsilon, expected):
    ananke = make_ananke(n=5, ages=UNTIED_AGES)
    driver, _ = make_driver(ananke, field={"nodes": [0.0, 1.0], "kind": "hat", "epsilon": epsilon})
    assert driver._compute_kernels()[:, 0] == pytest.approx(expected, abs=1e-12)


@pytest.mark.parametrize("epsilon", [0.3, 0.5, 1.0, 2.0, 1e6])
def test_the_piecewise_constant_windows_ignore_epsilon_as_the_documentation_says(epsilon):
    ananke = make_ananke(n=5, ages=UNTIED_AGES)
    reference = make_driver(ananke, field={"nodes": [0.0, 1.0], "kind": "piecewise_constant"})[0]._compute_kernels()
    driver, _ = make_driver(ananke, field={"nodes": [0.0, 1.0], "kind": "piecewise_constant", "epsilon": epsilon})
    assert driver._compute_kernels().tolist() == reference.tolist()


def test_one_window_for_all_the_particles_is_kept_whatever_the_epsilon():
    ananke = make_ananke(n=5, ages=UNTIED_AGES)                              # (the default age window is one window)
    kernels = make_driver(ananke, field={"epsilon": 5.0})[0]._compute_kernels()
    assert kernels[:, 0] == pytest.approx(np.ones(5), abs=1e-12)


def test_the_nodes_are_in_years_on_the_linear_scale_and_the_ages_are_those_that_are_stored_otherwise():
    # the ages that are stored are decimal logarithms of years, as those of Galaxia: 1, 2 and 3 Gyr
    ananke = make_ananke(n=3, ages=np.log10([1e9, 2e9, 3e9]))
    linear = make_driver(ananke, field={"nodes": [1e9, 3e9], "kind": "hat", "scale": "linear"})[0]._compute_kernels()
    # (the age of 2 Gyr is in the middle of the nodes of 1 and 3 Gyr)
    assert linear[:, 0] == pytest.approx([1.0, 1.5, 2.0], abs=1e-12)
    # on the scale that is stored, nodes are decimal logarithms, where the age of 2 Gyr is not in the middle of the nodes
    in_log = make_driver(ananke, field={"nodes": [9.0, np.log10(3e9)], "kind": "hat", "scale": "log"})[0]._compute_kernels()
    assert in_log[1, 0] > 1.5 and in_log[1, 0] == pytest.approx(1 + (np.log10(2e9) - 9.0) / (np.log10(3e9) - 9.0), abs=1e-12)
    assert not np.allclose(in_log[:, 0], linear[:, 0])


def test_the_edges_are_in_years_on_the_linear_scale_whatever_the_ages_that_are_stored():
    # the ages of 0.5, 2, 5 and 12 Gyr, and the edges at 1 and 10 Gyr: three bins of years (the natural exponential of the
    # stored ages would give 6e3 to 2.4e4 years, all below the first edge, so that all the ages would be in the first bin)
    ananke = make_ananke(n=4, ages=np.log10([0.5e9, 2e9, 5e9, 12e9]))
    kernels = make_driver(ananke, field={"edges": [1e9, 10e9], "scale": "linear"})[0]._compute_kernels()
    assert kernels[:, 0].tolist() == [1.0, 2.0, 2.0, 3.0]


def test_the_ages_that_are_stored_are_not_taken_for_natural_logarithms():
    # (a stored age of 9.3 is 2 Gyr: as a natural logarithm it would be 11 kyr, and as the exponent of 10 it is 2 Gyr)
    ananke = make_ananke(n=2, ages=np.array([9.0, 9.3]))
    kernels = make_driver(ananke, field={"edges": [1.5e9, 3e9], "scale": "linear"})[0]._compute_kernels()
    assert kernels[:, 0].tolist() == [1.0, 2.0]                          # 1 Gyr is below the edge and 2 Gyr is above


def test_the_age_window_of_a_structure_is_its_own_and_the_field_has_its_own():
    ananke = make_ananke(n=6, ages=np.array([0.0, 0.5, 1.0, 0.0, 0.5, 1.0]))
    structure = np.arange(6) < 3
    # (the field has the default age window, which is one window)
    driver, estimator = make_driver(ananke, structures={"structure": {"mask": structure, "age_window": HAT}})
    kernels = driver._compute_kernels()
    assert len(estimator.calls) == 3                                      # two windows for the structure, one for the field
    assert kernels[structure, 0] == pytest.approx([1.0, 1.5, 2.0], abs=1e-12) and kernels[~structure, 0].tolist() == [3.0] * 3


def test_a_number_of_nodes_is_placed_at_quantiles_of_the_ages_of_the_group_that_it_is_for_and_its_weights_are_of_those_ages():
    # the structure is not the first particles, and its ages are far from those of the field, so that nodes or weights that
    # came from the ages of all the particles, or from the first of them, would give other kernels
    ananke = make_ananke(n=6, ages=np.array([10.0, 10.5, 11.0, 0.0, 0.5, 1.0]))
    structure = np.arange(6) >= 3
    driver, estimator = make_driver(ananke, structures={"structure": {"mask": structure,
                                                                      "age_window": {"nodes": 2, "kind": "hat"}}})
    kernels = driver._compute_kernels()
    assert len(estimator.calls) == 3                                      # two windows for the structure, one for the field
    assert kernels[structure, 0] == pytest.approx([1.0, 1.5, 2.0], abs=1e-12)        # (the nodes are at 0 and 1)


def test_a_number_of_edges_makes_the_bins_of_the_ages_of_the_group_that_it_is_for():
    ages = np.array([10.0, 10.5, 11.0, 0.0, 1.0, 2.0, 3.0, 4.0])
    structure = np.arange(8) >= 3
    driver, estimator = make_driver(make_ananke(n=8, ages=ages), structures={"structure": {
        "mask": structure, "age_window": {"edges": 2, "kind": "piecewise_constant", "scale": "log"}}})
    kernels = driver._compute_kernels()
    # 5 ages, with edges at 1/3 and 2/3 of them: 1.333 and 2.667, so the bins are [0, 1], [2] and [3, 4]
    assert kernels[structure, 0].tolist() == [1.0, 1.0, 2.0, 3.0, 3.0] and len(estimator.calls) == 4


def test_the_width_of_the_window_is_the_one_that_is_asked_for():
    # a hat between the nodes at 0 and 1 with a width of 2 has the weights (2 - age) / 3 and (1 + age) / 3, of kernels 1 and 2
    ananke = make_ananke(n=5, ages=AGES)
    kernels = make_driver(ananke, field={"nodes": [0.0, 1.0], "kind": "hat", "width": 2.0})[0]._compute_kernels()
    assert kernels[:, 0] == pytest.approx((4.0 + AGES) / 3.0, abs=1e-12)
    narrow = make_driver(ananke, field={"nodes": [0.0, 1.0], "kind": "hat", "width": 0.2})[0]._compute_kernels()
    assert not np.allclose(narrow[:, 0], kernels[:, 0])


def test_the_reach_of_the_windows_is_the_one_that_is_asked_for_and_is_the_narrower_bin_by_default():
    # a hat between the edges 0, 1, 4 and 5: bins of 1, 3 and 1, and two open. At 1.25 and 0.5 only two windows are there, the
    # narrow bin [0, 1] (kernel 1, the first run) and the wide one [1, 4] (kernel 2, the second); the narrow bin is 1 wide, so
    # that at 1.25 the wide window has 3/4 and the narrow one 1/4, and with half of that reach the wide one has all of it
    ananke = make_ananke(n=2, ages=np.array([1.25, 0.5]))
    field = {"edges": [0.0, 1.0, 4.0, 5.0], "kind": "hat"}
    assert make_driver(ananke, field=field)[0]._compute_kernels()[:, 0] == pytest.approx([1.75, 1.0], abs=1e-12)
    half = make_driver(ananke, field={**field, "reach": 0.5})[0]._compute_kernels()
    assert half[:, 0] == pytest.approx([2.0, 1.0], abs=1e-12)


def test_without_ages_the_estimator_runs_once_for_each_group_whatever_the_age_windows():
    ananke = make_ananke(n=5, ages="none")
    driver, estimator = make_driver(ananke, field={"nodes": 7, "kind": "hat"})
    driver._compute_kernels()
    assert len(estimator.calls) == 1 and estimator.calls[0]["masses"].tolist() == [1.0] * 5


# -- the estimator of EnBiD -----------------------------------------------------------------------------

def fake_enbid(monkeypatch, rho_pos, rho_vel, rho_6d):
    """Replace the estimator of densities of EnBiD by one that gives these: of the positions, of the velocities, and of
    both."""
    calls = []
    def enbid(data, velocities=None, mass=None, name=None, caching=None, **keywords):
        calls.append({"data": data, "velocities": velocities, "mass": mass, "name": name, "caching": caching,
                      "keywords": keywords})
        if velocities is not None:
            return rho_6d
        return rho_pos if len(calls) == 1 else rho_vel
    monkeypatch.setattr(MODULE.EnBiD, "enbid", enbid)
    return calls


def test_the_estimator_of_enbid_asks_for_the_density_of_the_positions_of_the_velocities_and_of_both(monkeypatch):
    rng = np.random.default_rng(2)
    rho_pos, rho_vel, rho_6d = (rng.uniform(1.0, 5.0, 12) for _ in range(3))
    calls = fake_enbid(monkeypatch, rho_pos, rho_vel, rho_6d)
    ananke = make_ananke(kernels=None, masses=2.0)
    driver = KernelsDriver(ananke, foo=1)
    driver._compute_kernels()
    assert len(calls) == 3
    positions, velocities = ananke.particle_positions, ananke.particle_velocities
    assert calls[0]["data"].tolist() == positions.tolist() and calls[0]["velocities"] is None
    assert calls[1]["data"].tolist() == velocities.tolist() and calls[1]["velocities"] is None
    assert calls[2]["data"].tolist() == positions.tolist() and calls[2]["velocities"].tolist() == velocities.tolist()
    assert [c["name"] for c in calls] == [pathlib.Path("fake") / tag for tag in (POS_TAG, VEL_TAG, POS_TAG + VEL_TAG)]
    for call in calls:
        assert call["mass"].tolist() == [2.0] * 12 and call["caching"] is False
        assert call["keywords"] == {"ngb": 64, "foo": 1}


def test_the_kernels_of_enbid_are_the_balls_of_the_positions_and_velocities_scaled_to_the_density_of_both(monkeypatch):
    rng = np.random.default_rng(3)
    masses = rng.uniform(1.0, 3.0, 12)
    rho_pos, rho_vel, rho_6d = (rng.uniform(1.0, 5.0, 12) for _ in range(3))
    fake_enbid(monkeypatch, rho_pos, rho_vel, rho_6d)
    ananke = make_ananke()
    ananke.particle_masses = masses
    kernels = KernelsDriver(ananke)._compute_kernels()
    assert kernels.shape == (12, 2) and (kernels > 0.0).all()
    h_position, h_velocity = kernels[:, 0], kernels[:, 1]
    # the 6-dimensional volume of the kernel, that has these radii in its three position and its three velocity dimensions,
    # holds the mass of the particle at the 6-dimensional density
    volume = np.pi ** 3 / 6.0 * h_position ** 3 * h_velocity ** 3
    assert rho_6d * volume == pytest.approx(masses, rel=1e-10)
    # and the two radii are in the ratio of the balls that hold the mass at the densities of the positions and of the
    # velocities
    ratio = np.cbrt(masses / (4.0 / 3.0 * np.pi * rho_pos)) / np.cbrt(masses / (4.0 / 3.0 * np.pi * rho_vel))
    assert h_position / h_velocity == pytest.approx(ratio, rel=1e-10)


@pytest.mark.parametrize("verbose", [True, False])
def test_the_estimator_of_enbid_is_given_the_verbose_of_the_ananke_object_and_the_one_of_the_parameters_wins(monkeypatch, verbose):
    rng = np.random.default_rng(3)
    rho_pos, rho_vel, rho_6d = (rng.uniform(1.0, 5.0, 12) for _ in range(3))
    calls = fake_enbid(monkeypatch, rho_pos, rho_vel, rho_6d)
    KernelsDriver(make_ananke(kernels=None, verbose=verbose), foo=1)._compute_kernels()
    assert [call["keywords"] for call in calls] == 3 * [{"ngb": 64, "foo": 1, "verbose": verbose}]
    calls.clear()
    KernelsDriver(make_ananke(kernels=None, verbose=verbose), verbose=not verbose)._compute_kernels()
    assert [call["keywords"] for call in calls] == 3 * [{"ngb": 64, "verbose": not verbose}]


def test_the_estimator_of_enbid_is_given_no_verbose_when_the_ananke_object_has_none_and_the_parameters_have_none(monkeypatch):
    rng = np.random.default_rng(3)
    rho_pos, rho_vel, rho_6d = (rng.uniform(1.0, 5.0, 12) for _ in range(3))
    calls = fake_enbid(monkeypatch, rho_pos, rho_vel, rho_6d)
    KernelsDriver(make_ananke(kernels=None), foo=1)._compute_kernels()
    assert [call["keywords"] for call in calls] == 3 * [{"ngb": 64, "foo": 1}]


def test_an_estimator_that_is_given_is_not_given_the_verbose_of_the_ananke_object():
    driver, estimator = make_driver(make_ananke(kernels=None, verbose=False), foo=1)
    driver._compute_kernels()
    assert estimator.calls[0]["parameters"] == {"foo": 1}


def test_the_documentation_of_enbid_is_printed():
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        KernelsDriver.display_EnBiD_docs()
    assert printed.getvalue() == f"{enbid_ananke.run_enbid.__doc__}\n"


if __name__ == '__main__':
    pass


# -- the README ----------------------------------------------------------------------------------------------

def test_the_examples_of_the_kernels_in_the_readme_are_what_the_driver_accepts_and_makes():
    root = pathlib.Path(__file__).resolve().parents[2]
    section = (root / "README.md").read_text().split("### Kernels")[1].split("\n### ")[0]
    code = re.search(r"```python\n(.*?)```", section, flags=re.S).group(1).replace("import ananke as an\n", "")
    called = []
    namespace = {"an": SimpleNamespace(Ananke=lambda *args, **keywords: called.append((args, keywords))),
                 "particles": {}, "particles_without_kernels": {}, "sizes_in_position": np.full(12, 0.5),
                 "sizes_in_velocity": np.full(12, 5.0), "survey_settings": {"sampling_factor": 1}}
    exec(code, namespace)                                                            # (the examples, as a user would run them)
    (_, own_kernels), (_, own_estimator) = called
    assert own_kernels == {"sampling_factor": 1} and set(own_estimator) == {"k_params", "sampling_factor"}
    # the kernels that the particles are given are an array of shape (N, 2): the two sizes of each particle, used as they are
    given = namespace["particles"]["kernels"]
    assert given.shape == (12, 2) and given.tolist() == [[0.5, 5.0]] * 12
    driver, estimator = make_driver(make_ananke(kernels=given))
    assert driver.kernels is given and estimator.calls == []
    # the estimator of the example is what the driver calls, and it gives an array of shape (M, 2)
    kernels = KernelsDriver(make_ananke(), **own_estimator["k_params"]).kernels
    assert kernels.shape == (12, 2) and kernels.tolist() == [[0.1, 10.0]] * 12
    # the README says that 64 neighbors are the default of the run, and that the run has the keyword k_factor
    source = (root / "src" / "ananke" / "Ananke.py").read_text()
    ananke = importlib.import_module("..ananke.Ananke", __package__).Ananke
    assert inspect.signature(ananke.__init__).parameters["ngb"].default == 64 and "64 by default" in section
    assert "k_factor : float" in source
    # and the docstring of `ngb` says the same, and that Galaxia records it and does not use it
    entry = next(" ".join(node.body[0].value.value.split()) for node in ast.walk(ast.parse(source))
                 if isinstance(node, ast.FunctionDef) and node.name == "__init__" and ast.get_docstring(node))
    assert "ngb : int Number of neighbours to use in kernel density estimation. Default to {_def_ngb}." in entry
    assert ananke._def_ngb == 64
    assert "It is also given to Galaxia, which records it as a fact of the kernels and does not use it." in entry
    assert "supports" not in entry and "8, 32, 64" not in entry, "Galaxia accepts any positive number of neighbours"
