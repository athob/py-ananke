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
Tests of IntegratedLightDriver, the experimental proxy that integrates the light of the stars that a survey does not draw, to
find the residual photometry of each parent particle. They run its code on an Ananke object made for the tests (see fakes.py),
on tables of isochrones and a catalogue that are replaced by small stand-ins (below), and on functions with a known integral:
what astropy and vaex do is not tested, and the stand-ins of the catalogue say what the driver is assumed to ask of vaex.

The number of windows of the number distribution is tested with even numbers: with an odd number the windows do not cover
all the masses, and the estimate holds fewer stars than it is given. One part of the driver is not tested, on purpose: the
range of the masses that the survey reaches (`particle_output_mass_ranges`), whose code looks wrong in two places (the branch
for a track that ends below the limit gives the magnitude of its last point where a mass is meant, and the bracket of a track
starts from the row -1 when its first point is already above the limit). The driver is experimental, and what that code should
do is for when it is reworked. Two private properties that nothing used (`__particle_integrated_photometry` and
`__particle_residual_photometry`) are commented out in the module, and so are not tested either.
"""
import importlib
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from scipy import integrate, interpolate

from ..ananke.IntegratedLightDriver import IntegratedLightDriver, make_truncated_kroupa_imf
from .fakes import FakeAnanke

MODULE = importlib.import_module("..ananke.IntegratedLightDriver", __package__)      # (the class has the name of the module)
DEFAULT_RANGE = (0.01, 120)
BREAKS = (0.08, 0.5)


def total(imf, lower, upper):
    """The integral of a function between two bounds, that the kinks of the Kroupa function are given to."""
    points = [b for b in BREAKS if lower < b < upper]
    return integrate.quad(imf, lower, upper, points=points or None, limit=200, epsabs=0, epsrel=1e-12)[0]


# -- the stand-ins ----------------------------------------------------------------------------------

class Column(np.ndarray):
    """A column of a table of astropy: it has a value, it gives itself in the unit that it is asked for (the values are
    already in it), and its physical values are those of a magnitude."""
    def __new__(cls, values):
        return np.asarray(values).view(cls)

    @property
    def value(self):
        return np.asarray(self)

    def to(self, unit):
        return self

    @property
    def physical(self):
        return Column(10 ** (-0.4 * np.asarray(self)))


class Table:
    """A table of astropy, as far as the driver uses it: the columns by their names, a table of some of the columns by a list
    of names, and a table of some of the rows by an array of indices."""
    def __init__(self, columns):
        self.columns = {name: Column(values) for name, values in dict(columns).items()}

    def __getitem__(self, key):
        if isinstance(key, str):
            return self.columns[key]
        if isinstance(key, list) and all(isinstance(name, str) for name in key):
            return Table({name: self.columns[name] for name in key})
        return Table({name: column[key] for name, column in self.columns.items()})

    def items(self):
        return self.columns.items()


def vstack(tables):
    return Table({name: np.concatenate([table[name] for table in tables]) for name in tables[0].columns})


def hstack(tables):
    return Table({name: column for table in tables for name, column in table.items()})


TABLE = SimpleNamespace(QTable=Table, vstack=vstack, hstack=hstack)
UNITS = SimpleNamespace(Msun="Msun")


@pytest.fixture
def stand_ins(monkeypatch):
    """The driver with the table and the units of astropy replaced by the stand-ins."""
    monkeypatch.setattr(MODULE, "table", TABLE)
    monkeypatch.setattr(MODULE, "units", UNITS)


class System:
    """A photometric system: its zero points, the names of its magnitudes and of the keys that they are exported under, and
    the isochrone tracks of its nearest points, that it gives for the ages and the metallicities of the particles."""
    def __init__(self, mag_names, export_keys, zeropoints, tracks=None):
        self.mag_names = list(mag_names)
        self.mag_names_to_export_keys_mapping = dict(zip(mag_names, export_keys))
        self.zeropoints = zeropoints
        self.tracks = tracks
        self.asked = []

    def get_nearest_isochrone_track_for_age_and_metallicity(self, ages, metallicities):
        self.asked.append((ages, metallicities))
        return self.tracks


def make_driver(**attributes):
    """A driver for an Ananke object that has the given attributes, and that ananke object."""
    ananke = FakeAnanke(**attributes)
    return IntegratedLightDriver(ananke), ananke


def masses_between(n, lower, upper, seed=0):
    """n masses drawn from a power law of slope -2.3 between the bounds, as a survey draws them above 0.5."""
    exponent = 1 - 2.3
    u = np.random.default_rng(seed).uniform(size=n)
    return (lower ** exponent + u * (upper ** exponent - lower ** exponent)) ** (1 / exponent)


# -- what the documentation says --------------------------------------------------------------------

def test_the_documentation_says_that_the_driver_is_experimental_and_leaves_no_placeholder():
    documented = {"the class": IntegratedLightDriver.__doc__, "its constructor": IntegratedLightDriver.__init__.__doc__,
                  "its module": MODULE.__doc__}
    for where, documentation in documented.items():
        assert "TODO" not in documentation, where
    assert "experimental" in IntegratedLightDriver.__doc__.lower()
    assert "experimental" in IntegratedLightDriver.__init__.__doc__.lower()      # (what display_integratedlight_docs prints)
    assert "experimental" in MODULE.__doc__.lower()


def test_the_module_does_not_say_that_the_driver_is_in_the_main_namespace_where_it_is_not():
    assert "available in the main" not in " ".join(MODULE.__doc__.split())


# -- the truncated IMF of Kroupa -----------------------------------------------------------------

@pytest.mark.parametrize("m_min, m_max", [DEFAULT_RANGE, (0.05, 10), (0.001, 1), (0.0799, 0.5001)])
def test_the_imf_integrates_to_one_and_its_average_is_the_mean_mass(m_min, m_max):
    imf, average, low, high = make_truncated_kroupa_imf(m_min, m_max)
    assert (low, high) == (m_min, m_max)
    assert total(imf, m_min, m_max) == pytest.approx(1, rel=1e-9)
    assert total(lambda m: m * imf(m), m_min, m_max) == pytest.approx(average, rel=1e-9)


def test_the_default_imf_is_the_one_from_0_01_to_120_solar_masses():
    imf, average, m_min, m_max = make_truncated_kroupa_imf()
    assert (m_min, m_max) == DEFAULT_RANGE
    assert IntegratedLightDriver._default_imf_m_min == 0.01 and IntegratedLightDriver._default_imf_m_max == 120
    assert IntegratedLightDriver._default_imf_average == pytest.approx(average, rel=1e-12)
    grid = np.array([0.02, 0.07, 0.1, 0.4, 0.5, 1, 30])
    np.testing.assert_allclose(IntegratedLightDriver._default_imf(grid), imf(grid), rtol=1e-12)


@pytest.mark.parametrize("low, high, slope", [(0.02, 0.04, -0.3), (0.1, 0.2, -1.3), (1.0, 2.0, -2.3), (5.0, 50.0, -2.3)])
def test_the_imf_has_the_slope_of_each_of_its_three_ranges(low, high, slope):
    imf = make_truncated_kroupa_imf()[0]
    assert imf(high) / imf(low) == pytest.approx((high / low) ** slope, rel=1e-12)


@pytest.mark.parametrize("m_break", BREAKS)
def test_the_imf_is_continuous_where_its_slope_changes(m_break):
    imf = make_truncated_kroupa_imf()[0]
    assert imf(np.nextafter(m_break, 0)) == pytest.approx(imf(m_break), rel=1e-9)
    assert imf(np.nextafter(m_break, 1)) == pytest.approx(imf(m_break), rel=1e-9)


def test_the_imf_is_zero_beyond_its_range_and_not_at_its_bounds():
    imf = make_truncated_kroupa_imf(0.05, 10)[0]
    assert imf(0.05) > 0 and imf(10.0) > 0
    assert imf(np.nextafter(0.05, 0)) == 0 and imf(np.nextafter(10.0, 100)) == 0
    np.testing.assert_array_equal(imf(np.array([0.0, 0.01, 11.0, 500.0])), 0)


def test_the_imf_gives_a_number_for_a_number_and_an_array_for_an_array():
    imf = make_truncated_kroupa_imf()[0]
    assert np.ndim(imf(1.0)) == 0
    values = imf(np.array([[0.3, 1.0, 2.0], [4.0, 8.0, 16.0]]))
    assert values.shape == (2, 3) and np.all(values > 0)
    assert values[0, 1] == imf(1.0)


@pytest.mark.parametrize("m_min, m_max", [(0.08, 120), (0.1, 120), (0.01, 0.5), (0.01, 0.3), (0.5, 0.08)])
def test_a_range_that_does_not_cross_0_08_and_0_5_is_refused(m_min, m_max):
    with pytest.raises(ValueError, match="Mass range"):
        make_truncated_kroupa_imf(m_min, m_max)


def test_the_zero_imf_is_zero_with_the_shape_of_its_input():
    zeros = IntegratedLightDriver._zero_imf(np.array([[1.0, 2.0], [3.0, 4.0]]))
    assert zeros.shape == (2, 2) and not zeros.any()
    assert IntegratedLightDriver._zero_imf(5.0) == 0


# -- the integral of a flux over the IMF --------------------------------------------------------------

def test_the_integral_of_the_flux_over_the_imf_is_that_of_their_product_over_the_masses_of_the_interpolator():
    imf = lambda m: 2 * m
    constant = interpolate.interp1d([0.0, 1.0], [1.0, 1.0])
    linear = interpolate.interp1d([0.0, 1.0], [0.0, 1.0])
    assert IntegratedLightDriver.integrate_flux_interpolator(constant, imf) == pytest.approx(1, rel=1e-9)
    assert IntegratedLightDriver.integrate_flux_interpolator(linear, imf) == pytest.approx(2 / 3, rel=1e-9)


def test_the_flux_is_integrated_between_the_first_and_the_last_mass_of_the_interpolator_and_not_beyond():
    flat = interpolate.interp1d([0.2, 0.6], [1.0, 1.0])
    assert IntegratedLightDriver.integrate_flux_interpolator(flat, lambda m: 1.0) == pytest.approx(0.4, rel=1e-9)
    assert isinstance(IntegratedLightDriver.integrate_flux_interpolator(flat, lambda m: 1.0), float)


def test_a_flux_interpolator_that_gives_an_array_of_one_number_integrates_as_one_that_gives_a_number():
    # the driver gives y of shape (1, N) to its interpolators, so that they answer with an array of one number
    imf = lambda m: 2 * m
    x, y = np.array([0.0, 0.3, 1.0]), np.array([1.0, 0.5, 2.0])
    shaped = interpolate.interp1d(x, y[np.newaxis])
    assert shaped(0.5).shape == (1,)
    expected = integrate.quad(lambda m: imf(m) * np.interp(m, x, y), 0, 1, points=[0.3], epsabs=0, epsrel=1e-12)[0]
    result = IntegratedLightDriver.integrate_flux_interpolator(shaped, imf)
    assert result == pytest.approx(expected, rel=1e-9)
    assert result == pytest.approx(IntegratedLightDriver.integrate_flux_interpolator(interpolate.interp1d(x, y), imf), rel=1e-12)


def test_the_interpolators_made_from_a_track_can_be_integrated(stand_ins):
    masses, magnitudes = np.array([0.1, 0.5, 1.0]), np.array([10.0, 5.0, 0.0])
    track = Table({IntegratedLightDriver._mini: masses, "g_mag": magnitudes})
    interpolator = IntegratedLightDriver.make_dimensionless_flux_interpolators_from_qtable(
        track, System(["g_mag"], ["G"], [1.0]))["G"]
    fluxes = 10 ** (-0.4 * magnitudes)
    imf = lambda m: 2 * m
    expected = integrate.quad(lambda m: imf(m) * np.interp(m, masses, fluxes), 0.1, 1.0, points=[0.5],
                              epsabs=0, epsrel=1e-12)[0]
    assert IntegratedLightDriver.integrate_flux_interpolator(interpolator, imf) == pytest.approx(expected, rel=1e-9)


def test_a_flux_of_one_over_the_whole_range_integrates_the_normalized_imf_to_one():
    flat = interpolate.interp1d(DEFAULT_RANGE, [1.0, 1.0])
    assert IntegratedLightDriver.integrate_flux_interpolator(flat, IntegratedLightDriver._default_imf) == \
        pytest.approx(1, rel=1e-4)


# -- the number distribution of the stars that a survey draws -------------------------------------

def number_imf_of(n_stars):
    imf = IntegratedLightDriver._default_imf
    return lambda m: n_stars * imf(m)


def estimate(masses, mass_range=(0.8, 3.0), n_stars=50000, **keywords):
    return IntegratedLightDriver.estimate_number_distribution_function(masses, mass_range, number_imf_of(n_stars),
                                                                       DEFAULT_RANGE, **keywords)


@pytest.mark.parametrize("n", [1, 5, 37, 200, 2000])
def test_the_estimate_of_the_distribution_holds_as_many_stars_as_there_are_masses(n):
    estimated = estimate(masses_between(n, 0.8, 3.0))
    assert integrate.trapezoid(estimated.y, estimated.x) == pytest.approx(n, rel=1e-9)


@pytest.mark.parametrize("n_windows", [2, 10, 20, 50])
def test_the_number_of_windows_does_not_change_how_many_stars_it_holds(n_windows):
    estimated = estimate(masses_between(300, 0.8, 3.0), n_windows=n_windows)
    assert integrate.trapezoid(estimated.y, estimated.x) == pytest.approx(300, rel=1e-9)


def test_the_estimate_is_not_negative_and_zero_at_the_ends_of_the_range_of_the_imf():
    estimated = estimate(masses_between(200, 0.8, 3.0))
    assert np.all(estimated.y >= 0)
    assert estimated(DEFAULT_RANGE[0]) == 0 and estimated(DEFAULT_RANGE[1]) == 0
    assert (estimated.x[0], estimated.x[-1]) == DEFAULT_RANGE


def test_the_estimate_is_zero_outside_the_masses_and_positive_among_them():
    masses = masses_between(200, 0.8, 3.0)
    estimated = estimate(masses)
    assert estimated(0.5) == 0 and estimated(5.0) == 0
    assert estimated(np.median(masses)) > 0


def test_a_sample_denser_than_the_number_imf_still_holds_all_its_stars_and_is_not_negative():
    masses = np.random.default_rng(3).uniform(1.0, 1.1, 200)             # 200 stars where the IMF of 300 has about 4
    estimated = estimate(masses, mass_range=(1.0, 1.1), n_stars=300)
    assert np.all(estimated.y >= 0)
    assert integrate.trapezoid(estimated.y, estimated.x) == pytest.approx(200, rel=1e-9)


def test_the_estimate_is_below_the_number_imf_where_the_sample_is_a_small_part_of_it():
    estimated = estimate(masses_between(200, 0.8, 3.0), n_stars=50000)
    assert np.all(estimated.y <= number_imf_of(50000)(estimated.x) * (1 + 1e-9))


def test_masses_beyond_the_given_range_widen_it():
    masses = masses_between(200, 0.9, 2.5)
    estimated = estimate(masses, mass_range=(1.0, 2.0))
    assert estimated(0.8) == 0 and estimated(2.6) == 0
    assert estimated(masses.min() * 1.001) > 0 and estimated(masses.max() * 0.999) > 0
    assert integrate.trapezoid(estimated.y, estimated.x) == pytest.approx(200, rel=1e-9)


class NumpyThatSorts:
    """numpy, but that sorts with one kind of sort whatever it is asked (what the driver sees of it, not what scipy sees)."""
    def __init__(self, kind):
        self._kind = kind

    def argsort(self, a, *args, **keywords):
        return np.argsort(a, kind=self._kind)

    def __getattr__(self, name):
        return getattr(np, name)


@pytest.mark.parametrize("kind", ["stable", "heapsort", "quicksort"])
@pytest.mark.parametrize("seed", range(6))
def test_how_a_sort_orders_masses_that_are_equal_does_not_change_the_estimate(monkeypatch, kind, seed):
    # a mass range widened to just beyond the masses makes points of the same mass at its ends (an edge, a centroid and a
    # mass, a unit in the last place apart): numpy 1.26 on Python 3.9 ordered them in a way that held 215 stars for 200
    masses = masses_between(200, 0.9, 2.5, seed=seed)
    reference = estimate(masses, mass_range=(1.0, 2.0))
    monkeypatch.setattr(MODULE, "np", NumpyThatSorts(kind))     # (in the driver only: scipy sorts with the stable sort it asks for)
    estimated = estimate(masses, mass_range=(1.0, 2.0))
    assert integrate.trapezoid(estimated.y, estimated.x) == pytest.approx(200, rel=1e-9)
    np.testing.assert_array_equal(estimated.x, reference.x)
    np.testing.assert_allclose(estimated.y, reference.y, rtol=1e-12)


def test_neither_the_order_of_the_masses_nor_that_of_the_range_matters():
    masses = masses_between(150, 0.8, 3.0)
    reference = estimate(masses)
    for other in (estimate(masses[::-1]), estimate(np.random.default_rng(1).permutation(masses)),
                  estimate(masses, mass_range=(3.0, 0.8))):
        np.testing.assert_allclose(other.x, reference.x, rtol=0, atol=0)
        np.testing.assert_allclose(other.y, reference.y, rtol=1e-12)


def test_the_given_masses_are_left_as_they_are():
    masses = masses_between(50, 0.8, 3.0)[::-1].copy()
    before = masses.copy()
    mass_range = (3.0, 0.8)
    estimate(masses, mass_range=mass_range)
    np.testing.assert_array_equal(masses, before)
    assert mass_range == (3.0, 0.8)


# -- what the driver takes from its Ananke object ----------------------------------------------

def test_the_driver_gives_its_ananke_object_its_output_and_the_parameters_that_it_was_given():
    output = SimpleNamespace()
    ananke = FakeAnanke(galaxia_output=output)
    driver = IntegratedLightDriver(ananke, bar=2, baz="x")
    assert driver.ananke is ananke and driver.galaxia_output is output
    assert driver.parameters == {"bar": 2, "baz": "x"}
    assert IntegratedLightDriver(ananke).parameters == {}


def test_a_particle_stands_for_its_mass_in_the_average_mass_of_a_star():
    driver, _ = make_driver(particle_masses=np.array([1e3, 2e3, 5e3]))
    expected = np.array([1e3, 2e3, 5e3]) / IntegratedLightDriver._default_imf_average
    np.testing.assert_allclose(driver.particle_mass_factors, expected, rtol=1e-12)
    assert driver.particle_mass_factors is driver.particle_mass_factors


def test_the_stars_that_a_particle_stands_for_are_those_of_the_sampling_factor_rounded_to_integers(monkeypatch):
    monkeypatch.setattr(IntegratedLightDriver, "_default_imf_utils", (lambda m: m, 0.5, 0.0, 1.0))
    output = SimpleNamespace(survey=SimpleNamespace(sampling_factor=0.3))
    driver, _ = make_driver(particle_masses=np.array([1.0, 2.0, 4.0, 10.0]), galaxia_output=output)
    numbers = driver.particle_total_star_numbers
    np.testing.assert_array_equal(numbers, [1, 1, 2, 6])          # 0.3 times 2, 4, 8 and 20, rounded
    assert numbers.dtype.kind == "i"


def test_each_photometric_system_gives_the_nearest_isochrone_tracks_for_the_ages_and_metallicities_of_the_particles():
    tracks_a, tracks_b = ["a1", "a2"], ["b1", "b2"]
    systems = [System(["g"], ["G"], [1.0], tracks_a), System(["j"], ["J"], [1.0], tracks_b)]
    ages, metallicities = np.array([9.0, 10.0]), np.array([-0.5, 0.0])
    driver, _ = make_driver(galaxia_photosystems=systems, particle_ages=ages, particle_metallicities=metallicities)
    assert driver.particle_nearest_isochrone_tracks == [tracks_a, tracks_b]
    for system in systems:
        assert len(system.asked) == 1
        assert system.asked[0][0] is ages and system.asked[0][1] is metallicities


def test_the_mass_range_of_a_track_is_its_first_and_its_last_initial_mass(stand_ins):
    mini = IntegratedLightDriver._mini
    first = Table({mini: [0.1, 0.5, 1.0, 2.0]})
    second = Table({mini: [0.2, 3.0]})
    systems = [System(["g"], ["G"], [1.0], [first, second]), System(["j"], ["J"], [1.0], [second, first])]
    driver, _ = make_driver(galaxia_photosystems=systems, particle_ages=np.zeros(2), particle_metallicities=np.zeros(2))
    ranges = driver.particle_nearest_isochrone_mass_ranges
    assert [[tuple(map(float, r)) for r in rs] for rs in ranges] == [[(0.1, 2.0), (0.2, 3.0)], [(0.2, 3.0), (0.1, 2.0)]]


# -- the flux interpolators of the tracks -----------------------------------------------------

def test_a_track_gives_one_interpolator_of_the_dimensionless_flux_for_each_magnitude_of_its_system(stand_ins):
    mini = IntegratedLightDriver._mini
    masses, magnitudes = np.array([0.1, 0.5, 1.0]), np.array([10.0, 5.0, 0.0])
    track = Table({mini: masses, "g_mag": magnitudes, "r_mag": magnitudes + 2.5, "other": [1.0, 2.0, 3.0]})
    system = System(["g_mag", "r_mag"], ["G", "R"], [1.0, 1.0])
    interpolators = IntegratedLightDriver.make_dimensionless_flux_interpolators_from_qtable(track, system)
    assert list(interpolators) == ["G", "R"]
    for key, offset in (("G", 0.0), ("R", 2.5)):
        np.testing.assert_allclose(interpolators[key].x, masses)
        np.testing.assert_allclose(interpolators[key](masses).ravel(), 10 ** (-0.4 * (magnitudes + offset)), rtol=1e-12)
        np.testing.assert_allclose(interpolators[key](0.3).ravel(), np.interp(0.3, masses, 10 ** (-0.4 * (magnitudes + offset))),
                                   rtol=1e-12)


def flux(level):
    """A flux that is the same at every mass of 0 to 1."""
    return interpolate.interp1d([0.0, 1.0], [level, level])


def tracks_and_systems(monkeypatch, groups):
    """Tracks, the same object for the particles that share a track, in as many systems as groups of particles, with the
    interpolators that each track would give recorded, and a driver for these tracks. groups lists, for each system, the name
    of the track of each particle; each track gives a flux that is the number in its name."""
    built = []

    def make(cls, qtable, photo_sys):
        built.append((qtable, photo_sys))
        level = float(qtable["name"][0])
        return {photo_sys.mag_names_to_export_keys_mapping["mag"]: flux(level)}

    monkeypatch.setattr(IntegratedLightDriver, "make_dimensionless_flux_interpolators_from_qtable", classmethod(make))
    systems, tracks_of_systems = [], []
    for i, names in enumerate(groups):
        by_name = {name: Table({"name": [float(name)]}) for name in set(names)}
        tracks = [by_name[name] for name in names]
        systems.append(System(["mag"], [f"M{i}"], [1.0], tracks))
        tracks_of_systems.append(tracks)
    driver, ananke = make_driver(galaxia_photosystems=systems, particle_ages=np.zeros(len(groups[0])),
                                 particle_metallicities=np.zeros(len(groups[0])))
    return driver, built, tracks_of_systems, systems


def test_the_flux_interpolators_are_made_once_for_each_track_and_given_to_each_particle_that_has_it(monkeypatch):
    driver, built, tracks, systems = tracks_and_systems(monkeypatch, [["1", "2", "1", "1"], ["3", "3", "4", "5"]])
    frame = driver.particle_dimensionless_flux_interpolators_of_nearest_isochrone_tracks
    assert len(built) == 2 + 3                                      # two different tracks in the first system, three in the second
    assert isinstance(frame, pd.DataFrame) and frame.shape == (4, 2) and list(frame.columns) == ["M0", "M1"]
    assert list(frame.index) == [0, 1, 2, 3]
    levels = [[float(interp(0.5)) for interp in frame[key]] for key in ("M0", "M1")]
    assert levels == [[1.0, 2.0, 1.0, 1.0], [3.0, 3.0, 4.0, 5.0]]
    assert frame["M0"][0] is frame["M0"][2] is frame["M0"][3]       # the one interpolator that the track gave


# -- the integrated light of the stars ---------------------------------------------------------

def test_the_integrated_light_of_a_track_is_its_zero_point_times_the_integral_of_the_flux_over_the_imf(stand_ins, monkeypatch):
    unit_imf = lambda m: 2 * m                                       # normalized on 0 to 1
    interpolators = {"G": interpolate.interp1d([0.0, 1.0], [0.0, 1.0]), "R": flux(3.0)}
    monkeypatch.setattr(IntegratedLightDriver, "make_dimensionless_flux_interpolators_from_qtable",
                        classmethod(lambda cls, qtable, photo_sys: interpolators))
    system = System(["g", "r"], ["G", "R"], [np.array(10.0), np.array(100.0)])
    result = IntegratedLightDriver.integrate_qtable("track", system, unit_imf)
    assert list(dict(result.items())) == ["G", "R"]
    np.testing.assert_allclose(result["G"], [10 * 2 / 3], rtol=1e-9)
    np.testing.assert_allclose(result["R"], [100 * 3.0], rtol=1e-9)


def test_the_integrated_light_of_the_particles_is_their_mass_factor_times_that_of_their_track(stand_ins, monkeypatch):
    # an IMF that is 2m on 0 to 1 has the average mass 2/3, and a track with a flux of the number in its name gives the
    # number as the integral
    monkeypatch.setattr(IntegratedLightDriver, "_default_imf_utils", (lambda m: 2 * m, 2 / 3, 0.0, 1.0))
    groups = [["1", "2", "1", "3"], ["4", "4", "5", "4"]]
    monkeypatch.setattr(IntegratedLightDriver, "make_dimensionless_flux_interpolators_from_qtable",
                        classmethod(lambda cls, qtable, photo_sys:
                                    {photo_sys.mag_names_to_export_keys_mapping["mag"]: flux(float(qtable["name"][0]))}))
    systems, by_name = [], {}
    for i, names in enumerate(groups):
        tracks = [by_name.setdefault((i, name), Table({"name": [float(name)]})) for name in names]
        systems.append(System(["mag"], [f"M{i}"], [np.array(10.0 ** (i + 1))], tracks))
    masses = np.array([1.0, 2.0, 3.0, 4.0])
    driver, _ = make_driver(galaxia_photosystems=systems, particle_ages=np.zeros(4), particle_metallicities=np.zeros(4),
                            particle_masses=masses)
    result = driver.particle_integrated_photometry
    factors = masses / (2 / 3)
    np.testing.assert_allclose(result["M0"], factors * 10.0 * np.array([1, 2, 1, 3]), rtol=1e-9)
    np.testing.assert_allclose(result["M1"], factors * 100.0 * np.array([4, 4, 5, 4]), rtol=1e-9)


def residual_driver(monkeypatch, residuals, masses, zeropoints, levels):
    """A driver whose particles have the given residual distributions, that a flux of the given level of each particle is
    integrated over, in a system with the given zero point."""
    monkeypatch.setattr(IntegratedLightDriver, "_default_imf_utils", (lambda m: 2 * m, 2 / 3, 0.0, 1.0))
    driver, _ = make_driver(particle_masses=np.asarray(masses), galaxia_photosystems=[], photosystems_zeropoints=zeropoints)
    driver.__dict__["particle_dimensionless_flux_interpolators_of_nearest_isochrone_tracks"] = pd.DataFrame(
        {"G": [flux(level) for level in levels]})
    driver.__dict__["particle_residual_distribution_functions"] = residuals
    return driver


def test_the_residual_light_of_a_particle_integrates_its_flux_over_its_own_residual_distribution(stand_ins, monkeypatch):
    residuals = [lambda m: 1.0 + 0 * m, lambda m: 2 * m, lambda m: 0 * m]          # integrate to 1, 1 and 0 over 0 to 1
    driver = residual_driver(monkeypatch, residuals, [3.0, 6.0, 9.0], [np.float64(10.0)], [5.0, 7.0, 11.0])
    result = driver.particle_residual_photometry
    factors = np.array([3.0, 6.0, 9.0]) / (2 / 3)
    np.testing.assert_allclose(result["G"], factors * 10.0 * np.array([5.0 * 1, 7.0 * 1, 0.0]), rtol=1e-9, atol=1e-12)


# -- the distribution of what the survey did not draw --------------------------------------------

class Frame:
    """What the driver asks of a table of vaex: a selection by an expression or by a mask, some of its columns, the groups
    of the rows that have the same value of a column (as tuples, of the values of the columns that are grouped by), and the
    rows of a group. It is a guess of what vaex does, that a probe of vaex is to confirm."""
    def __init__(self, frame):
        self.frame = frame

    def __getitem__(self, key):
        if isinstance(key, str):
            return self.frame[key] if key in self.frame else self.frame.eval(key)
        if isinstance(key, list):
            return Frame(self.frame[key])
        return Frame(self.frame[key])

    def groupby(self, column):
        return Groups(self.frame, column)


class Groups:
    def __init__(self, frame, column):
        self.frame, self.column = frame, column
        self.groups = {(value,): rows.index.to_list() for value, rows in frame.groupby(column)}

    def get_group(self, value):
        return Frame(self.frame[self.frame[self.column] == (value[0] if isinstance(value, tuple) else value)])


class Output:
    """The catalogue of Galaxia with the names of the columns that its class has. The mass of the stars is under
    `_minit`, and Galaxia has no `_mini`."""
    _parentid = "parentid"
    _minit = "minit"

    def __init__(self, frame, **names):
        self.frame = Frame(frame)
        self.__dict__.update(names)

    def __getitem__(self, key):
        return self.frame[key]


# four parent particles, 0 to 3; the stars of the catalogue that they own, and stars that the survey made and lost (nan)
CATALOGUE = pd.DataFrame({
    "parentid": [0, 0, 0, 1, 1, 3, 3, 3, 3, 0],
    "minit": [1.0, 1.5, 2.0, 0.9, 1.1, 0.8, 0.9, 1.0, 2.5, 7.0],
    "g": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, np.nan],
    "r": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, np.nan, 8.0, 9.0, 1.0],
})


def residual_functions(output, parentids=(0, 1, 2, 3), numbers=(3000, 5000, 4000, 8000), ranges=None):
    driver, _ = make_driver(galaxia_output=output, galaxia_catalogue_mag_names=("g", "r"), particle_parentids=list(parentids))
    driver.__dict__["particle_total_star_numbers"] = np.array(numbers)
    driver.__dict__["particle_output_mass_ranges"] = ranges or [(0.8, 3.0)] * len(parentids)
    return driver.particle_residual_distribution_functions


def expected_residual(masses, n_stars, mass_range, m):
    """The IMF less the number distribution of the stars that the catalogue has, per star that the particle stands for."""
    imf = IntegratedLightDriver._default_imf
    estimated = IntegratedLightDriver.estimate_number_distribution_function(
        np.asarray(masses), mass_range, lambda x: n_stars * imf(x), DEFAULT_RANGE)
    return np.clip(imf(m) - estimated(m) / n_stars, 0, np.inf)


# the stars of the catalogue that each parent particle owns, and its number of stars
STARS_OF = {0: ([1.0, 1.5, 2.0], 3000), 1: ([0.9, 1.1], 5000), 3: ([0.8, 1.0, 2.5], 8000)}      # (the nan ones are not in it)
M = np.linspace(0.05, 20, 400)


def test_a_particle_that_has_no_star_in_the_catalogue_leaves_the_whole_imf_as_its_residual():
    [function] = residual_functions(Output(CATALOGUE), parentids=(2,), numbers=(4000,))
    m = np.array([0.02, 0.3, 1.0, 10.0])
    np.testing.assert_allclose(function(m), IntegratedLightDriver._default_imf(m), rtol=1e-12)


@pytest.mark.parametrize("particle", sorted(STARS_OF))
def test_the_stars_of_a_particle_that_are_in_the_catalogue_are_taken_off_its_imf(particle):
    masses, n_stars = STARS_OF[particle]
    [function] = residual_functions(Output(CATALOGUE), parentids=(particle,), numbers=(n_stars,))
    np.testing.assert_allclose(function(M), expected_residual(masses, n_stars, (0.8, 3.0), M), rtol=1e-9, atol=1e-15)
    assert np.all(function(M) >= 0) and np.all(function(M) <= IntegratedLightDriver._default_imf(M) * (1 + 1e-12))


def test_the_stars_that_are_not_in_the_catalogue_are_not_taken_off_the_imf():
    # the star of the particle 0 with a nan magnitude has a mass of 7, where the others have 1 to 2
    [function] = residual_functions(Output(CATALOGUE), parentids=(0,), numbers=(3000,))
    assert function(7.0) == pytest.approx(float(IntegratedLightDriver._default_imf(7.0)), rel=1e-12)


def test_the_driver_reads_the_initial_masses_of_the_output_where_galaxia_has_them():
    # the output has the key of the initial masses as _minit, and has no _mini
    assert not hasattr(Output, "_mini")
    [function] = residual_functions(Output(CATALOGUE), parentids=(0,), numbers=(3000,))
    np.testing.assert_allclose(function(M), expected_residual(*STARS_OF[0], (0.8, 3.0), M), rtol=1e-9, atol=1e-15)


def test_each_particle_has_the_residual_distribution_of_its_own_stars():
    functions = residual_functions(Output(CATALOGUE))
    for particle, (masses, n_stars) in STARS_OF.items():
        np.testing.assert_allclose(functions[particle](M), expected_residual(masses, n_stars, (0.8, 3.0), M), rtol=1e-9, atol=1e-15)
