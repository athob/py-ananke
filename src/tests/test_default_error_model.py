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
Tests of the default error model of the Gaia DR2 photometric system, an approximation to the uncertainties of the Gaia DR2
release paper (their Table 3): the standard deviation of the magnitudes, the parallax, the position, the proper motion and the
radial velocity of each star as a function of its magnitude (and, for the radial velocity, of its temperature).

They need nothing but NumPy and pandas. The numbers are checked against the typical uncertainties that the papers of the
release give (parallaxes of 0.04, 0.1, 0.7 and 2 mas, and proper motions of 0.06, 0.2, 1.2 and 3.5 mas/yr at the magnitudes 15,
17, 20 and 21, which the model follows to a factor of 2, and to ten percent at 20), against the median uncertainty of the parallax of
Table B.1 of Lindegren et al. 2018 (which the parallax follows), and against what a model of this kind has to be: finite where it is
defined, growing with the magnitude, the same for what the release treats as the same.
"""
import numpy as np
import pandas as pd
import pytest
from galaxia_ananke import photometry as ph

from ..ananke import _default_error_model as error_model

MAGNITUDES = ["gaia__dr2_g", "gaia__dr2_gbp", "gaia__dr2_grp"]
ASTROMETRICS = ["pi", "ra", "dec", "mura", "mudec"]
KEYS = MAGNITUDES + ASTROMETRICS + ["vr"]
MAS_TO_DEG = 1.0 / 3.6e6


# the median uncertainties of Table B.1 of Lindegren et al. 2018 at G = 12 (and brighter), 13, ..., 21, in mas, by property, and where the code has them
B1 = {"pi": [0.041, 0.029, 0.028, 0.038, 0.057, 0.094, 0.165, 0.317, 0.651, 2.104],
      "ra": [0.033, 0.023, 0.023, 0.031, 0.047, 0.077, 0.137, 0.268, 0.548, 1.457],
      "dec": [0.030, 0.022, 0.020, 0.027, 0.041, 0.069, 0.123, 0.242, 0.490, 1.559],
      "mura": [0.068, 0.047, 0.047, 0.063, 0.096, 0.158, 0.280, 0.550, 1.164, 3.114],
      "mudec": [0.059, 0.042, 0.040, 0.054, 0.082, 0.137, 0.243, 0.479, 1.011, 3.374]}
IN_THE_CODE = {"pi": error_model._B1_PARALLAX, "ra": error_model._B1_ALPHA, "dec": error_model._B1_DELTA, "mura": error_model._B1_MU_ALPHA,
               "mudec": error_model._B1_MU_DELTA}


def in_mas(errors, key):
    """The standard deviation of a property, in mas (that of ra and dec is in degrees)."""
    return errors[key] / MAS_TO_DEG if key in ("ra", "dec") else errors[key]


def stars(g, g_minus_rp=0.8, teff=5000.0, dec=0.0):
    """A frame of stars of these magnitudes G (the color G - G_RP, the temperature and the declination, in degrees, may be a number or
    one for each star; they are on the celestial equator unless said)."""
    g = np.atleast_1d(np.asarray(g, dtype=float))
    return pd.DataFrame({"gaia__dr2_g": g, "gaia__dr2_grp": g - g_minus_rp, "gaia__dr2_gbp": g + 0.2,
                         "teff": np.broadcast_to(np.asarray(teff, dtype=float), g.shape).copy(),
                         "dec": np.broadcast_to(np.asarray(dec, dtype=float), g.shape).copy()})


def errors_of(g, **keywords):
    return {key: np.asarray(value) for key, value in error_model._temp(stars(g, **keywords)).items()}


# -- what it gives ------------------------------------------------------------------------------------------

def test_there_is_a_standard_deviation_for_each_magnitude_the_astrometrics_and_the_radial_velocity_of_each_star():
    errors = errors_of(np.linspace(8.0, 19.0, 7))
    assert set(errors) == set(KEYS)
    assert all(value.shape == (7,) and value.dtype == float for value in errors.values())


def test_a_catalogue_without_stars_has_no_standard_deviation():
    errors = errors_of(np.array([]))
    assert set(errors) == set(KEYS) and all(value.shape == (0,) for value in errors.values())


def test_what_is_given_is_not_changed():
    frame = stars(np.linspace(8.0, 19.0, 5))
    before = frame.copy()
    error_model._temp(frame)
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("key", KEYS[:-1])
def test_the_standard_deviations_are_positive_and_finite_between_the_magnitudes_3_and_21(key):
    value = errors_of(np.linspace(3.1, 20.9, 40))[key]
    assert np.isfinite(value).all() and (value > 0.0).all()


@pytest.mark.parametrize("key", KEYS[:-1])
def test_there_is_no_standard_deviation_for_stars_that_are_brighter_than_3_or_fainter_than_21(key):
    assert np.isnan(errors_of(np.array([0.0, 2.0, 2.9, 21.1, 22.0, 25.0]))[key]).all()


def test_a_star_that_has_no_magnitude_has_no_standard_deviation():
    errors = errors_of(np.array([12.0, np.nan, 15.0]))
    for key in KEYS[:-1]:
        assert np.isnan(errors[key][1]) and np.isfinite(errors[key][[0, 2]]).all()


@pytest.mark.parametrize("key", [key for key in KEYS[:-1] if key not in ("pi", "ra", "dec", "mura", "mudec")])      # (those of Table B.1 have a dip, tested further down)
def test_the_standard_deviations_grow_with_the_magnitude(key):
    value = errors_of(np.linspace(3.5, 20.5, 60))[key]
    assert (np.diff(value) > 0.0).all()


@pytest.mark.parametrize("key", list(B1))
def test_the_standard_deviation_has_the_dip_of_table_b1_and_grows_with_the_magnitude_after_it(key):
    # the table has its largest value at G = 12 and brighter, then a minimum at G = 14 (that of ra is as low at 13), then it grows: the median
    # uncertainty of the brightest sources is larger (saturation, calibration of the bright sources), which a curve in the magnitude alone
    # does not have
    magnitudes = np.linspace(12.0, 20.9, 90)
    value = errors_of(magnitudes)[key]
    after = magnitudes >= 14.0
    assert (np.diff(value[after]) > 0.0).all()
    assert (np.diff(value[~after]) <= 0.0).all() and value[0] > value[after][0]


# -- what is the same for what the release treats as the same ---------------------------------------------

def test_the_blue_and_the_red_photometers_have_the_same_standard_deviation_which_is_not_that_of_the_g_band():
    errors = errors_of(np.linspace(5.0, 20.0, 30))
    assert errors["gaia__dr2_gbp"].tolist() == errors["gaia__dr2_grp"].tolist()
    assert not np.allclose(errors["gaia__dr2_gbp"], errors["gaia__dr2_g"])


@pytest.mark.parametrize("key", list(B1))
def test_the_property_has_the_median_uncertainty_of_table_b1_at_its_magnitudes_up_to_20(key):
    assert in_mas(errors_of(np.arange(12.0, 21.0)), key) == pytest.approx(B1[key][:-1], rel=1e-12)
    assert IN_THE_CODE[key].tolist() == B1[key] and error_model._B1_MAGNITUDES.tolist() == list(np.arange(12.0, 22.0))


@pytest.mark.parametrize("key", list(B1))
def test_between_the_magnitudes_of_the_table_the_property_is_the_geometric_mean_of_its_neighbors_at_the_half_magnitude(key):
    # the logarithm is interpolated linearly: halfway, the uncertainty is the geometric mean of the two of the table
    halves = in_mas(errors_of(np.arange(12.5, 20.5)), key)
    assert halves == pytest.approx(np.sqrt(np.array(B1[key][:-2]) * np.array(B1[key][1:-1])), rel=1e-12)
    assert in_mas(errors_of(np.array([16.25])), key)[0] == pytest.approx(B1[key][4] ** 0.75 * B1[key][5] ** 0.25, rel=1e-12)


@pytest.mark.parametrize("key", list(B1))
def test_brighter_than_the_first_magnitude_of_the_table_the_property_has_the_uncertainty_of_the_first_one(key):
    assert in_mas(errors_of(np.array([3.5, 6.0, 11.99])), key) == pytest.approx([B1[key][0]] * 3, rel=1e-3)
    assert in_mas(errors_of(np.array([3.5])), key)[0] == pytest.approx(B1[key][0], rel=1e-12)


@pytest.mark.parametrize("key", list(B1))
def test_the_property_does_not_depend_on_the_color_the_temperature_or_the_declination(key):
    reference = errors_of(np.array([13.0, 17.0, 19.5]))[key]
    for keywords in ({"g_minus_rp": 1.5}, {"teff": 6500.0}, {"dec": 70.0}):
        if key == "ra" and "dec" in keywords:                                 # (ra has the cosine of the declination: tested apart)
            continue
        np.testing.assert_array_equal(errors_of(np.array([13.0, 17.0, 19.5]), **keywords)[key], reference)


@pytest.mark.parametrize("declination", [0.0, 30.0, 45.0, 60.0, -60.0, 85.0])
def test_the_standard_deviation_of_ra_is_that_of_the_position_on_the_sky_divided_by_the_cosine_of_the_declination(declination):
    # the uncertainty of Gaia is that of alpha cos(delta) (its ra_error): ra is the angle, which is 1 / cos(delta) times as spread
    g = np.linspace(5.0, 20.0, 30)
    errors, on_the_equator = errors_of(g, dec=declination), errors_of(g)
    assert errors["ra"] == pytest.approx(on_the_equator["ra"] / np.cos(np.radians(declination)), rel=1e-12)
    for key in set(KEYS) - {"ra"}:                                      # (nothing else depends on the declination)
        np.testing.assert_array_equal(errors[key], on_the_equator[key])


def test_each_star_has_the_standard_deviation_of_ra_of_its_own_declination():
    declinations = np.array([0.0, 30.0, 60.0, -45.0, 80.0])
    errors = errors_of(np.full(5, 15.0), dec=declinations)
    assert errors["ra"] / errors_of(np.full(5, 15.0))["ra"] == pytest.approx(1.0 / np.cos(np.radians(declinations)), rel=1e-12)


def test_a_star_without_a_declination_has_no_standard_deviation_of_ra_and_the_others_keep_theirs():
    errors = errors_of(np.array([12.0, 12.0]), dec=np.array([np.nan, 10.0]))
    assert np.isnan(errors["ra"][0]) and np.isfinite(errors["ra"][1])
    assert np.isfinite(errors["dec"]).all() and np.isfinite(errors["pi"]).all()


def test_outside_of_the_magnitudes_of_the_model_ra_has_no_standard_deviation_whatever_the_declination():
    errors = errors_of(np.array([2.0, 22.0]), dec=60.0)
    assert np.isnan(errors["ra"]).all() and np.isnan(errors["dec"]).all()


# -- the numbers of the release -----------------------------------------------------------------------------

# G, parallax (mas), proper motion (mas/yr)
PUBLISHED = [(15.0, 0.04, 0.06), (17.0, 0.1, 0.2), (20.0, 0.7, 1.2), (21.0, 2.0, 3.5)]


@pytest.mark.parametrize("g, parallax, proper_motion", PUBLISHED)
def test_the_parallax_and_the_proper_motion_are_within_a_factor_of_2_of_the_typical_ones_of_the_release(
        g, parallax, proper_motion):
    errors = errors_of(np.array([g - 1e-9 if g == 21.0 else g]))                          # (just inside the range at 21)
    assert 0.5 < errors["pi"][0] / parallax < 2.0
    assert 0.5 < errors["mura"][0] / proper_motion < 2.0


def test_at_the_magnitude_20_the_parallax_is_that_of_the_release_to_ten_percent_and_the_proper_motion_to_a_few():
    errors = errors_of(np.array([20.0]))
    assert errors["pi"][0] == pytest.approx(0.7, rel=0.1)                                 # (0.651 of Table B.1, which the release rounds to 0.7)
    assert errors["mura"][0] == pytest.approx(1.2, rel=0.05)


def test_the_standard_deviation_of_the_photometry_of_the_g_band_is_about_ten_millimagnitudes_at_the_magnitude_20():
    assert errors_of(np.array([20.0]))["gaia__dr2_g"][0] == pytest.approx(0.01, rel=0.2)


# -- a pin of the numbers that the model gives now -------------------------------------------------------------
# Not what the release says (that is above), but what this model gives, so that a coefficient that is changed by mistake is
# seen. A change of the model on purpose changes them, and these are to be changed with it.

def test_the_model_gives_these_standard_deviations_at_the_magnitudes_12_15_18_and_20():
    errors = errors_of(np.array([12.0, 15.0, 18.0, 20.0]))
    assert errors["gaia__dr2_g"] == pytest.approx([0.0003158, 0.0007777, 0.003339, 0.01], rel=2e-3)
    assert errors["gaia__dr2_gbp"] == pytest.approx([0.001974, 0.005375, 0.04218, 0.2], rel=2e-3)
    assert errors["ra"] / MAS_TO_DEG == pytest.approx([0.033, 0.031, 0.137, 0.548], rel=1e-12)         # (the right ascension on the equator: Table B.1)
    assert errors["pi"] == pytest.approx([0.041, 0.038, 0.165, 0.651], rel=1e-12)                      # (the parallax: Table B.1 at 12, 15, 18, 20)
    assert errors["dec"] / MAS_TO_DEG == pytest.approx([0.030, 0.027, 0.123, 0.490], rel=1e-12)        # (the declination: Table B.1 at 12, 15, 18, 20)
    assert errors["mura"] == pytest.approx([0.068, 0.063, 0.280, 1.164], rel=1e-12)                    # (the proper motion in right ascension: Table B.1)
    assert errors["mudec"] == pytest.approx([0.059, 0.054, 0.243, 1.011], rel=1e-12)                   # (in declination: Table B.1)


@pytest.mark.parametrize("color, teff, expected", [(0.8, 5000.0, [0.5234, 1.713, 3.825]),
                                                   (1.3, 4500.0, [0.4713, 1.385, 3.011]),
                                                   (1.5, 4500.0, [0.465, 1.345, 2.912]),
                                                   (1.6, 4500.0, [0.4708, 1.382, 3.004])],
                         ids=["the polynomial below 1.4", "just below 1.4", "just above 1.4", "the polynomial above 1.4"])
def test_the_model_gives_these_radial_velocity_standard_deviations_at_the_red_magnitudes_10_12_and_13(color, teff, expected):
    g_rp = np.array([10.0, 12.0, 13.0])
    frame = pd.DataFrame({"gaia__dr2_g": g_rp + color, "gaia__dr2_grp": g_rp, "gaia__dr2_gbp": g_rp + color + 0.2,
                          "teff": np.full(3, teff), "dec": np.zeros(3)})
    assert np.asarray(error_model._temp(frame)["vr"]) == pytest.approx(expected, rel=2e-3)


# -- the radial velocity --------------------------------------------------------------------------------------

def test_the_radial_velocity_has_a_standard_deviation_only_for_the_temperatures_where_the_release_has_one():
    errors = errors_of(np.full(6, 12.0), teff=np.array([3000.0, 3549.0, 3550.0, 6900.0, 6901.0, 9000.0]))
    assert np.isnan(errors["vr"][[0, 1, 4, 5]]).all() and np.isfinite(errors["vr"][[2, 3]]).all()


def test_a_star_that_has_no_temperature_has_no_standard_deviation_for_its_radial_velocity():
    assert np.isnan(errors_of(np.array([12.0]), teff=np.nan)["vr"]).all()


def test_the_radial_velocity_has_a_standard_deviation_for_the_stars_that_the_spectrograph_sees_and_not_for_the_others():
    # the magnitude of the spectrograph is the red one less a term of the color, about 0.3 mag for this one: it sees G_RP up
    # to 14
    g_rp = np.array([8.0, 11.0, 13.0, 14.0, 14.5, 16.0, 19.0])
    errors = {k: np.asarray(v) for k, v in error_model._temp(pd.DataFrame(
        {"gaia__dr2_g": g_rp + 0.8, "gaia__dr2_grp": g_rp, "gaia__dr2_gbp": g_rp + 1.0, "teff": np.full(7, 5000.0),
         "dec": np.zeros(7)})).items()}
    assert np.isfinite(errors["vr"][:4]).all() and np.isnan(errors["vr"][4:]).all()


def test_the_radial_velocity_never_goes_below_the_floor_of_the_systematics_and_grows_with_the_magnitude():
    g_rp = np.linspace(4.0, 13.5, 40)
    frame = pd.DataFrame({"gaia__dr2_g": g_rp + 0.8, "gaia__dr2_grp": g_rp, "gaia__dr2_gbp": g_rp + 1.0,
                          "teff": np.full(40, 5000.0), "dec": np.zeros(40)})
    value = np.asarray(error_model._temp(frame)["vr"])
    assert np.isfinite(value).all() and (value >= 0.11).all() and (np.diff(value) > 0.0).all()


def test_the_radial_velocity_is_hardly_different_on_either_side_of_the_color_where_the_two_polynomials_of_its_magnitude_meet():
    # the magnitude of the spectrograph is made by two polynomials of the color G - G_RP, one below 1.4 and one above, which
    # join there
    value = []
    for color in (1.4 - 1e-6, 1.4 + 1e-6):
        frame = pd.DataFrame({"gaia__dr2_g": [11.0 + color], "gaia__dr2_grp": [11.0], "gaia__dr2_gbp": [12.0],
                              "teff": [4500.0], "dec": [0.0]})
        value.append(float(np.asarray(error_model._temp(frame)["vr"])[0]))
    assert value[0] == pytest.approx(value[1], rel=0.02)


def test_at_the_same_red_magnitude_a_redder_star_is_brighter_to_the_spectrograph_and_has_the_smaller_radial_velocity_error():
    # the magnitude of the spectrograph is G_RP less 0.17 at the color 0.5, and G_RP less 0.63 at 1.4: the bluer is the fainter
    frames = [pd.DataFrame({"gaia__dr2_g": [12.0 + color], "gaia__dr2_grp": [12.0], "gaia__dr2_gbp": [13.0], "teff": [5000.0], "dec": [0.0]})
              for color in (0.5, 1.4)]
    bluer, redder = (float(np.asarray(error_model._temp(frame)["vr"])[0]) for frame in frames)
    assert bluer > redder > 0.0


# -- where it is registered ---------------------------------------------------------------------------------

def test_the_gaia_dr2_system_of_galaxia_has_this_model_as_its_default():
    assert ph.available_photo_systems["padova/GAIA__DR2"].default_error_model is error_model._temp


if __name__ == '__main__':
    pass
