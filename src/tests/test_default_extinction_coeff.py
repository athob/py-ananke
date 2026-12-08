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
Tests of the parts of _default_extinction_coeff that need nothing but NumPy, pandas and the astropy units: the two laws of Wang
and Chen (2019) that make the universal extinction law, which gives A_lambda / A_V at an effective wavelength, and the
coefficients of the Gaia DR2 photometric system, from Babusiaux et al. (2018). What has to be requested from VizieR for the map
of Marshall et al. (2006) is not tested here.

The expected values are the coefficients of the papers, summed by hand, and properties that the laws have: where they are 1,
how they scale, and that they join where one takes over from the other.
"""
import warnings

import numpy as np
import pandas as pd
import pytest
from astropy import units
from galaxia_ananke import photometry as ph

from ..ananke import _default_extinction_coeff as extinction
from ..ananke._default_extinction_coeff import universal_extinction_law


# -- the two laws of Wang and Chen (2019) ------------------------------------------------------------

def test_the_optical_law_is_one_where_the_variable_of_the_polynomial_is_zero():
    # Equation 9 is a polynomial in Y = 1 / lambda - 1.82 (lambda in micron) of which the first coefficient is 1
    assert extinction._wang_and_chen_2019_eq_9(np.array([1.0 / 1.82])) == pytest.approx([1.0], abs=1e-12)


def test_the_optical_law_is_the_polynomial_of_the_paper():
    wavelengths = np.array([0.35, 0.45, 0.55, 0.65, 0.9])
    coefficients = [1.0, 0.7499, -0.1086, -0.08909, 0.02905, 0.01069, 0.001707, -0.001002]
    expected = np.polynomial.polynomial.polyval(1.0 / wavelengths - 1.82, coefficients)
    assert extinction._wang_and_chen_2019_eq_9(wavelengths) == pytest.approx(expected, abs=1e-12)
    assert expected[2] == pytest.approx(1.0, abs=2e-3)                      # about 1 at 0.55 micron, which is the V band


def test_the_infrared_law_is_a_power_law_of_the_paper():
    assert extinction._wang_and_chen_2019_eq_10(np.array([1.0])) == pytest.approx([0.3722], abs=1e-12)
    wavelengths = np.array([1.2, 1.5, 2.2, 3.0])
    ratios = extinction._wang_and_chen_2019_eq_10(2.0 * wavelengths) / extinction._wang_and_chen_2019_eq_10(wavelengths)
    # doubling the wavelength scales the coefficient by 2 to the exponent
    assert ratios == pytest.approx(np.full(4, 2.0 ** -2.070), abs=1e-12)


def test_the_two_laws_join_at_one_micron():
    one = np.array([1.0])
    assert extinction._wang_and_chen_2019_eq_9(one) == pytest.approx(extinction._wang_and_chen_2019_eq_10(one), abs=2e-3)


@pytest.mark.parametrize("law", [extinction._wang_and_chen_2019_eq_9, extinction._wang_and_chen_2019_eq_10])
def test_a_law_takes_wavelengths_in_micron_or_quantities_in_any_unit_of_length(law):
    in_micron = law(np.array([0.55, 0.8]))
    assert law(units.Quantity([550.0, 800.0], unit="nm")) == pytest.approx(in_micron, abs=1e-12)
    assert law(units.Quantity([5500.0, 8000.0], unit="angstrom")) == pytest.approx(in_micron, abs=1e-12)
    assert law(units.Quantity([0.55, 0.8], unit="micron")) == pytest.approx(in_micron, abs=1e-12)


# -- the universal extinction law -----------------------------------------------------------------

def test_the_universal_law_is_the_optical_law_between_0_3_and_1_micron_and_the_infrared_one_between_1_and_3_33():
    optical, infrared = np.array([0.35, 0.45, 0.55, 0.65, 0.9]), np.array([1.2, 1.5, 2.2, 3.0])
    assert universal_extinction_law(optical) == pytest.approx(extinction._wang_and_chen_2019_eq_9(optical), abs=1e-12)
    assert universal_extinction_law(infrared) == pytest.approx(extinction._wang_and_chen_2019_eq_10(infrared), abs=1e-12)


def test_the_universal_law_is_in_order_for_wavelengths_given_in_any_order():
    wavelengths = np.array([2.2, 0.55, 1.5, 0.35, 0.9])
    laws = [extinction._wang_and_chen_2019_eq_10, extinction._wang_and_chen_2019_eq_9, extinction._wang_and_chen_2019_eq_10,
            extinction._wang_and_chen_2019_eq_9, extinction._wang_and_chen_2019_eq_9]
    expected = np.array([law(wavelengths[i:i + 1])[0] for i, law in enumerate(laws)])
    assert universal_extinction_law(wavelengths) == pytest.approx(expected, abs=1e-12)


@pytest.mark.parametrize("wavelength", [0.05, 0.1, 0.29, 3.34, 3.5, 5.0, 12.0, 0.0, -1.0, np.inf, np.nan])
def test_outside_the_range_of_the_two_laws_the_coefficient_is_not_known_and_is_nan_with_a_warning(wavelength):
    said = f"only known from 0.3 to 3.33 micron: its coefficient is nan at the wavelength {wavelength:g} "
    with pytest.warns(UserWarning, match=said):
        coefficient = universal_extinction_law(np.array([wavelength]))
    assert np.isnan(coefficient).all()


@pytest.mark.parametrize("wavelength", [0.3, 1.0, 3.33])
def test_the_ends_of_the_range_and_the_join_of_the_two_laws_are_in_it_without_a_warning(wavelength):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert np.isfinite(universal_extinction_law(np.array([wavelength]))).all()


def test_a_wavelength_that_is_outside_of_the_range_does_not_change_the_others_and_one_warning_says_all_of_them():
    wavelengths = np.array([0.2, 0.55, 3.4, 2.2, 0.2])
    with pytest.warns(UserWarning) as warned:
        coefficients = universal_extinction_law(wavelengths)
    in_the_range = universal_extinction_law(np.array([0.55, 2.2]))
    assert np.isnan(coefficients[[0, 2, 4]]).all() and coefficients[[1, 3]] == pytest.approx(in_the_range, abs=1e-12)
    assert len(warned) == 1 and "wavelengths 0.2, 3.4 micron" in str(warned[0].message)


def test_nothing_is_warned_for_wavelengths_in_the_range():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert np.isfinite(universal_extinction_law(np.linspace(0.3, 3.33, 500))).all()


def test_next_to_the_ends_of_the_range_the_coefficient_is_not_zero():
    assert (universal_extinction_law(np.array([0.3 + 1e-6, 3.33 - 1e-6])) > 0.0).all()


@pytest.mark.parametrize("wavelength", [0.55, np.float64(0.55), np.array(0.55), units.Quantity(0.55, "micron"),
                                        units.Quantity(5500.0, "angstrom")],
                         ids=["float", "numpy float", "array of no dimension", "quantity", "quantity in angstrom"])
def test_the_universal_law_takes_one_wavelength_and_gives_its_coefficient_as_one_number(wavelength):
    coefficient = universal_extinction_law(wavelength)
    assert isinstance(coefficient, np.floating)                              # (a number, and not an array of no dimension)
    assert coefficient == pytest.approx(universal_extinction_law(np.array([0.55]))[0], abs=1e-12)


@pytest.mark.parametrize("shape", [(0,), (5,), (2, 3), (2, 1, 3)])
def test_the_universal_law_gives_the_shape_of_the_wavelengths_that_it_is_given(shape):
    wavelengths = np.random.default_rng(41).uniform(0.31, 3.32, shape)                    # (all in the range)
    coefficients = universal_extinction_law(wavelengths)
    assert coefficients.shape == shape
    assert coefficients.reshape(-1) == pytest.approx(universal_extinction_law(wavelengths.reshape(-1)), abs=1e-12)


def test_the_universal_law_takes_a_list_or_quantities_and_gives_one_coefficient_per_wavelength():
    expected = universal_extinction_law(np.array([0.55, 2.2]))
    assert expected.shape == (2,)
    assert universal_extinction_law([0.55, 2.2]) == pytest.approx(expected, abs=1e-12)
    assert universal_extinction_law(units.Quantity([5500.0, 22000.0], unit="angstrom")) == pytest.approx(expected, abs=1e-12)


def test_the_coefficient_decreases_with_the_wavelength_across_the_whole_range():
    wavelengths = np.linspace(0.31, 3.32, 200)
    wavelengths = wavelengths[np.abs(wavelengths - 1.0) > 1e-3]       # (leaving out the neighborhood of 1 micron, see below)
    assert (np.diff(universal_extinction_law(wavelengths)) < 0.0).all()


def test_the_coefficient_at_exactly_one_micron_is_that_of_the_laws_that_join_there():
    at_one = universal_extinction_law(np.array([1.0]))[0]
    assert 0.37 < at_one < 0.373
    one_micron = np.array([1.0])
    assert at_one in (extinction._wang_and_chen_2019_eq_9(one_micron)[0], extinction._wang_and_chen_2019_eq_10(one_micron)[0])


def test_there_is_no_wavelength_in_the_range_of_the_laws_where_the_coefficient_is_zero():
    wavelengths = np.append(np.linspace(0.31, 3.32, 3011), [1.0, 1.0 - 1e-12, 1.0 + 1e-12])   # (with the join of the laws)
    assert (universal_extinction_law(wavelengths) > 0.0).all()


def test_the_coefficient_goes_from_one_law_to_the_other_at_one_micron_without_a_jump():
    below, at, above = universal_extinction_law(np.array([1.0 - 1e-9, 1.0, 1.0 + 1e-9]))
    assert below == pytest.approx(at, abs=2e-3) and above == pytest.approx(at, abs=2e-3)


# -- the coefficients of the Gaia DR2 photometric system -----------------------------------------

def gaia_frame(color, extinction_0):
    """A frame with the columns that the coefficients are made from: the magnitudes whose difference is the color, and A_0."""
    color, extinction_0 = np.atleast_1d(color).astype(float), np.atleast_1d(extinction_0).astype(float)
    return pd.DataFrame({"gaia__dr2_gbp": color, "gaia__dr2_grp": np.zeros_like(color), "A_0": extinction_0})


def test_the_coefficients_of_gaia_dr2_are_those_of_the_table_of_the_paper_at_no_color_and_no_extinction():
    # the constants of the first column of Table 1 of Babusiaux et al. (2018)
    coefficients = extinction._temp(gaia_frame(0.0, 0.0))
    assert set(coefficients) == {"gaia__dr2_g", "gaia__dr2_gbp", "gaia__dr2_grp"}
    assert {band: float(np.asarray(value)[0]) for band, value in coefficients.items()} == pytest.approx(
        {"gaia__dr2_g": 0.9761, "gaia__dr2_gbp": 1.1517, "gaia__dr2_grp": 0.6104}, abs=1e-12)


def test_the_coefficients_of_gaia_dr2_are_the_sums_of_the_table_for_a_color_of_1_and_an_extinction_of_1():
    # each is the sum of the seven constants of its row of the table, as all the variables of the formula are 1
    sums = {"gaia__dr2_g": 0.9761 - 0.1704 + 0.0086 + 0.0011 - 0.0438 + 0.0013 + 0.0099,
            "gaia__dr2_gbp": 1.1517 - 0.0871 - 0.0333 + 0.0173 - 0.0230 + 0.0006 + 0.0043,
            "gaia__dr2_grp": 0.6104 - 0.0170 - 0.0026 - 0.0017 - 0.0078 + 0.00005 + 0.0006}
    coefficients = extinction._temp(gaia_frame(1.0, 1.0))
    assert {band: float(np.asarray(value)[0]) for band, value in coefficients.items()} == pytest.approx(sums, abs=1e-12)


def test_the_coefficients_of_gaia_dr2_are_given_for_every_star_of_the_frame():
    colors, extinctions = np.array([0.5, 1.0, 2.0, 0.1]), np.array([0.0, 1.0, 2.0, 0.5])
    coefficients = extinction._temp(gaia_frame(colors, extinctions))
    for band, value in coefficients.items():
        assert np.asarray(value).shape == (4,)
        for i in range(4):                                                  # each star has the coefficient that it has alone
            alone = extinction._temp(gaia_frame(colors[i], extinctions[i]))[band]
            assert np.asarray(value)[i] == pytest.approx(float(np.asarray(alone)[0]), abs=1e-12)


def test_the_extinction_coefficients_of_gaia_dr2_depend_on_the_extinction_as_the_paper_has_it():
    # at a color of 1, the coefficient of G goes as c1 + c2 + c3 + c4 + (c5 + c7) A_0 + c6 A_0^2
    extinction_0 = np.array([0.0, 0.5, 1.0, 2.0, 3.0])
    expected = 0.9761 - 0.1704 + 0.0086 + 0.0011 + (-0.0438 + 0.0099) * extinction_0 + 0.0013 * extinction_0 ** 2
    coefficient_of_g = extinction._temp(gaia_frame(np.ones(5), extinction_0))["gaia__dr2_g"]
    assert np.asarray(coefficient_of_g) == pytest.approx(expected, abs=1e-12)


def test_the_gaia_dr2_system_of_galaxia_has_these_coefficients_as_its_default():
    assert ph.available_photo_systems["padova/GAIA__DR2"].default_extinction_coeff is extinction._temp


if __name__ == '__main__':
    pass
