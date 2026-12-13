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
Tests of ExtinctionDriver, the proxy to the extinction of an Ananke object: the interpolator of the column densities (of the
particles, or of the map of Marshall et al. 2006), the coefficients of the bands, and the pipeline that gives their extinction
to the magnitudes of a catalogue. They run its code with an Ananke object made for the tests (see fakes.py), and its pipeline
on pandas frames, where Galaxia gives it the frames of vaex. The map of Marshall et al. is replaced by a table of the same
columns, that has what the driver reads from it.
"""
import contextlib
import importlib
import io
import os
import pathlib
import re
import warnings
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from astropy import units

from ..ananke._constants import Q_DUST, TOTAL_TO_SELECTIVE
from ..ananke.ExtinctionDriver import ExtinctionDriver
from ..ananke._default_extinction_coeff import universal_extinction_law
from ..ananke.utils import LinearLOSGridInterpolatorExtrapolator, LinearNDInterpolatorLOSExtrapolator
from .fakes import FakeAnanke, FakeColumn, FakeOutput, FakePhotoSystem, fake_table

MODULE = importlib.import_module("..ananke.ExtinctionDriver", __package__)     # (the name of the class hides it in ananke)
PIPELINE = ExtinctionDriver._ExtinctionDriver__pp_pipeline              # the pipeline that the driver gives to the catalogue
INTRINSIC = FakeAnanke._intrinsic_mag_template
EXTINCTION = ExtinctionDriver._extinction_template


# -- the data of the tests -------------------------------------------------------------------------------

def coefficients(**values):
    """A function of the frame that gives, for each of the given bands, the same coefficient for each star."""
    return lambda df: {band: np.full(df.shape[0], value) for band, value in values.items()}


def make_driver(ananke=None, **parameters):
    parameters.setdefault("extinction_coeff", coefficients(g=0.8, r=0.6))
    return ExtinctionDriver(ananke if ananke is not None else FakeAnanke(), **parameters)


def catalogue(n=6, seed=0):
    """A frame of n stars with what the pipeline reads: positions, and for each band its intrinsic magnitude, the distance
    modulus and the magnitude that they make."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"px": rng.normal(size=n), "py": rng.normal(size=n), "pz": rng.normal(size=n), "dmod": np.full(n, 10.0)})
    for band in ("g", "r"):
        df[INTRINSIC(band)] = rng.uniform(3.0, 6.0, n)
        df[band] = df[INTRINSIC(band)] + df["dmod"]
    return df


def column_densities_of(positions):
    """A column density for each position, a function of them."""
    return 1e21 * (1.0 + np.asarray(positions)[:, 0] ** 2)


def run(df, keys=("A_g", "A_r"), interpolator=column_densities_of, coefficient=None, q_dust=2.5e22, total_to_selective=3.1):
    models = [coefficient or coefficients(g=0.8, r=0.6)]
    PIPELINE(df, interpolator, q_dust, total_to_selective, set(keys), models, "dmod", INTRINSIC)


def directions(n, rng):
    vectors = rng.normal(size=(n, 3))
    return vectors / np.linalg.norm(vectors, axis=1)[:, None]


def cartesian(longitude, latitude, distance):
    lon, lat = np.radians(longitude), np.radians(latitude)
    distance = np.asarray(distance, dtype=float)
    return np.stack(np.broadcast_arrays(distance * np.cos(lat) * np.cos(lon), distance * np.cos(lat) * np.sin(lon),
                                        distance * np.sin(lat)), axis=-1)


def sky_grid(longitudes, latitudes, distances):
    return tuple(a.ravel() for a in np.meshgrid(longitudes, latitudes, distances, indexing="ij"))


LONGITUDES, LATITUDES, DISTANCES = np.arange(0.0, 41.0, 10.0), np.arange(-20.0, 21.0, 10.0), np.arange(1.0, 5.0)


def plane(longitude, latitude):
    return 1.0 + 0.01 * np.asarray(longitude) + 0.02 * np.asarray(latitude)


def sightlines_map():
    """The table of a map of sightlines, as the driver reads it, and the value of the map at each of its bins, which is the
    distance times a plane in longitude and latitude."""
    lon, lat, dist = sky_grid(LONGITUDES, LATITUDES, DISTANCES)
    ids = np.repeat(np.arange(len(LONGITUDES) * len(LATITUDES)), len(DISTANCES))
    return fake_table(GLON=lon, GLAT=lat, r=dist, sightline=ids), dist * plane(lon, lat)


def interior_queries(n, rng, distances=None):
    lon, lat = rng.uniform(2.0, 38.0, n), rng.uniform(-18.0, 18.0, n)
    return lon, lat, rng.uniform(1.05, 3.95, n) if distances is None else distances


# -- the driver and its parameters ------------------------------------------------------------------------

def test_the_driver_gives_the_ananke_object_that_it_was_made_for_and_its_output():
    output, ananke = FakeOutput(), FakeAnanke()
    ananke._galaxia_output = output
    driver = make_driver(ananke)
    assert driver.ananke is ananke and driver.galaxia_output is output


def test_the_parameters_default_to_the_constants_of_the_package():
    driver = make_driver()
    assert driver.q_dust == Q_DUST and driver.total_to_selective == TOTAL_TO_SELECTIVE
    assert driver.mw_model is None and driver.spherical_interpolation is False and driver.no_extrapolation is False


def test_the_parameters_are_those_that_are_given():
    driver = make_driver(q_dust=1.0e22, total_to_selective=4.0, mw_model="Marshall2006", spherical_interpolation=True,
                         no_extrapolation=True)
    assert (driver.q_dust, driver.total_to_selective, driver.mw_model) == (1.0e22, 4.0, "Marshall2006")
    assert driver.spherical_interpolation is True and driver.no_extrapolation is True
    assert set(driver.parameters) == {"extinction_coeff", "q_dust", "total_to_selective", "mw_model",
                                      "spherical_interpolation", "no_extrapolation"}


def test_the_documentation_of_the_parameters_gives_the_default_constants():
    assert str(Q_DUST) in ExtinctionDriver.__init__.__doc__ and str(TOTAL_TO_SELECTIVE) in ExtinctionDriver.__init__.__doc__


def test_the_names_of_the_columns_that_the_driver_makes():
    assert ExtinctionDriver._extinction_template("g") == "A_g" and ExtinctionDriver._extinction_0 == "A_0"
    assert ExtinctionDriver._extra_output_keys == ("E(B-V)", "A_0")
    assert make_driver()._extinction_keys == {"A_g", "A_r"}


def test_the_driver_gives_the_particle_attributes_of_its_ananke_object_and_no_other_attribute():
    ananke = FakeAnanke(particle_masses=np.arange(3.0))
    driver = make_driver(ananke)
    assert driver.particle_masses is ananke.particle_masses and driver.particles is ananke.particles
    for name in ("particle_that_does_not_exist", "galaxia_catalogue_keys", "not_an_attribute_at_all"):
        with pytest.raises(AttributeError):
            getattr(driver, name)


# -- the coefficients of the bands ------------------------------------------------------------------------

def test_the_default_coefficients_are_those_of_each_photometric_system():
    first, second = coefficients(g=0.8), coefficients(r=0.6)
    systems = [FakePhotoSystem("one", ["g"], default_extinction_coeff=first),
               FakePhotoSystem("two", ["r"], default_extinction_coeff=second)]
    assert ExtinctionDriver(FakeAnanke(photosystems=systems)).extinction_coeff == [first, second]


def wide_system():
    """A system whose bands are one in the ultraviolet, one in the optical, and one in the mid infrared like those of WISE."""
    wavelengths = units.Quantity([0.2, 0.55, 3.4], "micron")
    return FakePhotoSystem("fake/wide", ["uv", "g", "w1"], effective_wavelengths=wavelengths), wavelengths


def test_a_band_of_a_system_without_coefficients_that_is_outside_of_the_range_of_the_law_is_nan_with_a_warning():
    system, wavelengths = wide_system()
    with pytest.warns(UserWarning) as when_made:                                    # (it is tried when the driver is made)
        driver = ExtinctionDriver(FakeAnanke(mags=("uv", "g", "w1"), photosystems=[system]))
    assert any("default_extinction_coeff isn't defined for photometric system fake/wide" in str(warning.message)
               for warning in when_made)
    (model,) = driver.extinction_coeff
    with pytest.warns(UserWarning) as warned:
        result = model(catalogue(4))
    messages = [str(warning.message) for warning in warned]
    assert any("the universal law of extinction is used, which is nan for the bands outside of its range" in message
               for message in messages)
    assert any("only known from 0.3 to 3.33 micron" in m and "wavelengths 0.2, 3.4 micron" in m for m in messages)
    assert np.isnan(result["uv"]).all() and np.isnan(result["w1"]).all()
    assert result["g"] == pytest.approx(np.full(4, universal_extinction_law(wavelengths[1])), abs=1e-12)


def test_the_warnings_of_the_universal_law_are_given_by_the_process_that_made_the_function_and_not_by_the_workers(monkeypatch):
    # the post-processing sends the function to the workers of a pool, each a process that gives again the warnings that the
    # process that made it gave when the driver was made
    system, _ = wide_system()
    with pytest.warns(UserWarning):
        driver = ExtinctionDriver(FakeAnanke(mags=("uv", "g", "w1"), photosystems=[system]))
    (model,) = driver.extinction_coeff
    maker = os.getpid()
    monkeypatch.setattr(os, "getpid", lambda: maker + 1)                              # (a worker)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = model(catalogue(4))
    assert set(result) == {"uv", "g", "w1"} and np.isnan(result["uv"]).all() and np.isfinite(result["g"]).all()
    monkeypatch.setattr(os, "getpid", lambda: maker)                                  # (and the process that made it)
    with pytest.warns(UserWarning) as warned:
        model(catalogue(4))
    messages = [str(warning.message) for warning in warned]
    assert any("default_extinction_coeff isn't defined for photometric system fake/wide" in message for message in messages)
    assert any("only known from 0.3 to 3.33 micron" in message for message in messages)


def test_the_magnitude_of_a_band_outside_of_the_range_of_the_law_is_nan_and_those_in_it_are_extinguished():
    system = FakePhotoSystem("fake/wide", ["g", "r"], effective_wavelengths=units.Quantity([0.55, 3.4], "micron"))
    with pytest.warns(UserWarning):
        driver = ExtinctionDriver(FakeAnanke(photosystems=[system]))
    (model,) = driver.extinction_coeff
    df, original = catalogue(5), catalogue(5)
    with pytest.warns(UserWarning):
        run(df, coefficient=model)
    assert df["A_r"].isna().all() and df["r"].isna().all()
    assert df["g"].to_numpy() == pytest.approx(
        (original["g"] + universal_extinction_law(units.Quantity(0.55, "micron")) * df["A_0"]).to_numpy(), abs=1e-12)


def test_the_documentation_says_that_the_universal_law_is_used_and_what_it_gives_outside_of_its_range():
    documentation = ExtinctionDriver.__init__.__doc__
    assert "universal law of extinction" in documentation and "Wang and Chen (2019)" in documentation
    assert "nan values for the bands that are outside" in documentation and "0.3 to 3.33 micron" in documentation
    assert "simply fill extinction with nan" not in documentation


def test_the_coefficients_that_are_given_are_used():
    model = [coefficients(g=0.8), {"r": np.array([0.6])}]
    assert make_driver(extinction_coeff=model).extinction_coeff is model


def test_a_photometric_system_without_coefficients_has_those_of_the_universal_law_and_a_warning():
    wavelengths = units.Quantity([0.55, 2.2], "micron")
    system = FakePhotoSystem("fake/missing", ["g", "r"], effective_wavelengths=wavelengths)
    with pytest.warns(UserWarning, match="default_extinction_coeff isn't defined for photometric system fake/missing"):
        driver = ExtinctionDriver(FakeAnanke(photosystems=[system]))
    (model,) = driver.extinction_coeff
    with pytest.warns(UserWarning, match="fake/missing"):
        result = model(catalogue(4))
    expected = universal_extinction_law(wavelengths)
    assert set(result) == {"g", "r"}
    assert result["g"] == pytest.approx(np.full(4, expected[0]), abs=1e-12)
    assert result["r"] == pytest.approx(np.full(4, expected[1]), abs=1e-12)
    assert expected[0] == pytest.approx(1.0, abs=2e-3) and expected[1] == pytest.approx(0.0728, abs=1e-3)


# -- the check of the coefficients when the driver is made ----------------------------------------------

def test_coefficients_for_all_the_bands_of_the_catalogue_and_no_other_are_accepted():
    make_driver(extinction_coeff=coefficients(g=0.8, r=0.6))
    make_driver(extinction_coeff=[coefficients(g=0.8), coefficients(r=0.6)])


def test_coefficients_that_miss_a_band_are_refused():
    with pytest.raises(ValueError, match="wrong set of keys.*misses.*r"):
        make_driver(extinction_coeff=coefficients(g=0.8))


def test_coefficients_for_a_band_that_the_catalogue_does_not_have_are_refused():
    with pytest.raises(ValueError, match="wrong set of keys.*misincludes.*z"):
        make_driver(extinction_coeff=coefficients(g=0.8, r=0.6, z=0.1))


def test_coefficients_that_read_a_column_that_the_catalogue_does_not_have_are_refused_with_the_key_error():
    with pytest.raises(KeyError, match="no_such_column"):
        make_driver(extinction_coeff=lambda df: {"g": df["no_such_column"], "r": df["no_such_column"]})


def test_the_coefficients_are_tried_on_a_frame_that_has_the_columns_of_the_catalogue_and_the_extinction():
    seen = []
    make_driver(extinction_coeff=lambda df: seen.append(set(df.columns)) or coefficients(g=1.0, r=1.0)(df))
    assert seen and set(FakeAnanke().galaxia_catalogue_keys) | {"E(B-V)", "A_0"} <= seen[0]


# -- the coefficients and the extinction that they are applied to --------------------------------------------

def test_the_coefficients_are_multiplied_by_the_extinction_in_the_band_v_for_each_star():
    df, a0 = catalogue(3), np.array([1.0, 2.0, 3.0])
    expand = ExtinctionDriver._expand_and_apply_extinction_coeff
    assert expand(df, a0, coefficients(g=0.5))["g"].tolist() == [0.5, 1.0, 1.5]
    assert expand(df, pd.Series(a0), coefficients(g=0.5))["g"].tolist() == [0.5, 1.0, 1.5]    # a column is taken as its values
    assert expand(df, a0, [{"g": pd.Series([1.0, 1.0, 1.0])}])["g"].tolist() == [1.0, 2.0, 3.0]
    assert expand(df, a0, [{"g": np.array([0.1, 0.2, 0.3])}])["g"] == pytest.approx([0.1, 0.4, 0.9], abs=1e-12)


def test_the_models_are_functions_or_dictionaries_or_lists_of_them_and_the_bands_are_merged():
    df, a0 = catalogue(2), np.array([1.0, 2.0])
    merged = ExtinctionDriver._expand_and_apply_extinction_coeff(
        df, a0, [{"g": np.array([1.0, 1.0])}, coefficients(r=2.0)])
    assert set(merged) == {"g", "r"} and merged["g"].tolist() == [1.0, 2.0] and merged["r"].tolist() == [2.0, 4.0]


def test_when_two_models_have_the_same_band_the_last_one_is_used():
    merged = ExtinctionDriver._expand_and_apply_extinction_coeff(
        catalogue(2), np.array([1.0, 1.0]), [coefficients(g=1.0, r=2.0), coefficients(g=3.0)])
    assert merged["g"].tolist() == [3.0, 3.0] and merged["r"].tolist() == [2.0, 2.0]


@pytest.mark.parametrize("model", [[{"g": 0.5}], [lambda df: {"g": 0.5}]],
                         ids=["a dictionary of numbers", "a function of numbers"])
def test_a_coefficient_that_is_a_number_is_the_same_for_all_the_stars(model):
    merged = ExtinctionDriver._expand_and_apply_extinction_coeff(catalogue(3), np.array([1.0, 2.0, 3.0]), model)
    assert merged["g"].tolist() == [0.5, 1.0, 1.5]


@pytest.mark.parametrize("number", [0.5, np.float64(0.5), np.float32(0.5), np.array(0.5), 1, np.int64(2)],
                         ids=["float", "numpy float64", "numpy float32", "array of no dimension", "int", "numpy int"])
def test_a_coefficient_that_is_a_number_of_any_kind_multiplies_the_extinction_of_each_star(number):
    extinction_0 = np.array([1.0, 2.0, 3.0])
    merged = ExtinctionDriver._expand_and_apply_extinction_coeff(catalogue(3), extinction_0, [{"g": number}])
    assert merged["g"].shape == (3,) and merged["g"] == pytest.approx(float(number) * extinction_0, abs=1e-7)


@pytest.mark.parametrize("model", [{"g": 0.5, "r": 2.0}, {"g": np.array([0.5, 0.25, 0.1]), "r": np.array([2.0, 2.0, 2.0])}],
                         ids=["numbers", "arrays"])
def test_a_dictionary_given_on_its_own_is_one_model_as_one_in_a_list_is(model):
    extinction_0 = np.array([1.0, 2.0, 3.0])
    alone = ExtinctionDriver._expand_and_apply_extinction_coeff(catalogue(3), extinction_0, model)
    in_a_list = ExtinctionDriver._expand_and_apply_extinction_coeff(catalogue(3), extinction_0, [model])
    assert set(alone) == {"g", "r"} and {band: value.tolist() for band, value in alone.items()} == \
        {band: value.tolist() for band, value in in_a_list.items()}


def test_a_function_on_its_own_is_still_one_model_and_a_list_of_models_is_still_merged():
    extinction_0 = np.array([1.0, 2.0, 3.0])
    alone = ExtinctionDriver._expand_and_apply_extinction_coeff(catalogue(3), extinction_0, coefficients(g=0.5))
    assert alone["g"].tolist() == [0.5, 1.0, 1.5]
    models = [{"g": 1.0, "r": 2.0}, coefficients(g=3.0)]
    merged = ExtinctionDriver._expand_and_apply_extinction_coeff(catalogue(3), extinction_0, models)
    assert merged["g"].tolist() == [3.0, 6.0, 9.0] and merged["r"].tolist() == [2.0, 4.0, 6.0]


def test_the_driver_accepts_a_dictionary_given_on_its_own_and_the_pipeline_uses_it():
    driver = make_driver(extinction_coeff={"g": 0.8, "r": 0.6})
    assert driver.extinction_coeff == {"g": 0.8, "r": 0.6}
    df, original = catalogue(6), catalogue(6)
    PIPELINE(df, column_densities_of, 2.5e22, 3.1, {"A_g", "A_r"}, driver.extinction_coeff, "dmod", INTRINSIC)
    assert df["A_g"].to_numpy() == pytest.approx(0.8 * df["A_0"].to_numpy(), rel=1e-12)
    assert df["r"].to_numpy() == pytest.approx((original["r"] + 0.6 * df["A_0"]).to_numpy(), abs=1e-12)


def test_a_dictionary_given_on_its_own_with_the_wrong_bands_is_refused_when_the_driver_is_made():
    with pytest.raises(ValueError):
        make_driver(extinction_coeff={"g": 0.8})                          # (the band r is missing)


def test_a_band_whose_extinction_is_nan_for_all_the_stars_has_nan_magnitudes_and_the_others_are_extinguished():
    df, original = catalogue(6), catalogue(6)
    run(df, coefficient={"g": 0.8, "r": np.nan})                                    # (it did not run: argmax of nothing)
    assert df["A_r"].isna().all() and df["r"].isna().all()
    assert df["g"].to_numpy() == pytest.approx((original["g"] + 0.8 * df["A_0"]).to_numpy(), abs=1e-12)


def test_a_band_whose_extinction_is_nan_for_some_of_the_stars_has_nan_for_them_and_the_others_are_extinguished():
    df, original = catalogue(6), catalogue(6)
    coefficient = np.array([0.6, np.nan, 0.6, 0.6, np.nan, 0.6])
    run(df, coefficient={"g": 0.8, "r": coefficient})
    nan = np.isnan(coefficient)
    assert df["r"].isna().tolist() == nan.tolist()
    assert df["r"].to_numpy()[~nan] == pytest.approx((original["r"] + 0.6 * df["A_0"]).to_numpy()[~nan], abs=1e-12)


def test_a_stopped_run_goes_on_for_a_band_that_is_nan_for_all_the_stars_without_extinguishing_the_other_twice():
    df, original = catalogue(6), catalogue(6)
    run(df, coefficient={"g": 0.8, "r": 0.6})                                       # a run that went through
    stopped = df.drop(columns=["A_r"])                                              # and was stopped before the band r
    stopped["r"] = original["r"]
    run(stopped, coefficient={"g": 0.8, "r": np.nan})
    assert stopped["g"].tolist() == df["g"].tolist() and stopped["A_g"].tolist() == df["A_g"].tolist()
    assert stopped["A_r"].isna().all() and stopped["r"].isna().all()


def test_a_stopped_run_goes_on_for_a_band_that_is_nan_for_some_of_the_stars_without_extinguishing_the_others_twice():
    coefficient = np.array([0.6, np.nan, 0.6, 0.6, np.nan, 0.6])
    df, original = catalogue(6), catalogue(6)
    run(df, coefficient={"g": 0.8, "r": coefficient})
    stopped = df.drop(columns=["A_r"])                                           # stopped before the extinction of r was kept
    run(stopped, coefficient={"g": 0.8, "r": coefficient})
    pd.testing.assert_series_equal(stopped["r"], df["r"], check_names=False)
    assert stopped["r"].to_numpy()[~np.isnan(coefficient)] == pytest.approx(
        (original["r"] + 0.6 * df["A_0"]).to_numpy()[~np.isnan(coefficient)], abs=1e-12)


def test_a_star_that_has_no_extinction_does_not_keep_the_others_from_being_extinguished():
    df, original = catalogue(6), catalogue(6)
    coefficient = np.array([0.0, 0.8, 0.8, 0.8, 0.8, 0.8])                          # the first star is not extinguished
    run(df, coefficient={"g": coefficient, "r": 0.6})
    assert df["g"].to_numpy() == pytest.approx((original["g"] + coefficient * df["A_0"]).to_numpy(), abs=1e-12)
    assert df["g"][0] == original["g"][0] and (df["g"][1:] > original["g"][1:]).all()


def test_a_catalogue_without_stars_goes_through_with_a_band_that_is_nan():
    df = catalogue(0)
    run(df, coefficient={"g": 0.8, "r": np.nan})
    assert df.shape[0] == 0 and {"A_g", "A_r"} <= set(df.columns)


def test_a_coefficient_that_is_a_number_for_one_band_and_one_for_each_star_for_another_are_both_applied():
    extinction_0 = np.array([1.0, 2.0, 3.0])
    merged = ExtinctionDriver._expand_and_apply_extinction_coeff(
        catalogue(3), extinction_0, [{"g": 0.5, "r": np.array([1.0, 0.5, 0.1])}])
    assert merged["g"].tolist() == [0.5, 1.0, 1.5] and merged["r"] == pytest.approx([1.0, 1.0, 0.3], abs=1e-12)


def test_a_coefficient_that_is_a_column_of_the_catalogue_still_multiplies_the_extinction_of_each_star():
    df = catalogue(3)
    df["coefficient"] = [0.5, 0.25, 0.1]
    model = [lambda frame: {"g": frame["coefficient"]}]
    merged = ExtinctionDriver._expand_and_apply_extinction_coeff(df, pd.Series([1.0, 2.0, 3.0]), model)
    assert merged["g"] == pytest.approx([0.5, 0.5, 0.3], abs=1e-12)


def test_the_driver_accepts_coefficients_that_are_numbers_and_the_pipeline_uses_them():
    driver = make_driver(extinction_coeff=[{"g": 0.8, "r": 0.6}])                   # (it is checked when it is made)
    assert driver.extinction_coeff == [{"g": 0.8, "r": 0.6}]
    df, original = catalogue(6), catalogue(6)
    run(df, coefficient={"g": 0.8, "r": 0.6})
    assert df["A_g"].to_numpy() == pytest.approx(0.8 * df["A_0"].to_numpy(), rel=1e-12)
    assert df["r"].to_numpy() == pytest.approx((original["r"] + 0.6 * df["A_0"]).to_numpy(), abs=1e-12)


# -- the column densities ------------------------------------------------------------------------------

def test_the_column_densities_of_the_particles_are_those_that_they_have_or_nan():
    densities = np.array([21.0, 22.0, 23.0])
    with_densities = FakeAnanke(particles={"log10_NH": densities}, particle_masses=np.ones(3))
    assert make_driver(with_densities).particle_column_densities is densities
    without = make_driver(FakeAnanke(particles={}, particle_masses=np.ones(3))).particle_column_densities
    assert without.shape == (3,) and np.isnan(without).all()


def test_the_interpolator_of_the_particles_is_linear_in_cartesian_coordinates_within_the_shell_of_the_particles():
    # Particles on a sphere of 1.5 have a linear column density; others are far, at 10, with values that are not: with the
    # shell of the particles, 1 to 2, the far ones are not used
    rng = np.random.default_rng(1)
    near, far = directions(60, rng) * 1.5, directions(40, rng) * 10.0
    field = np.array([0.7, -1.3, 0.4])
    positions, values = np.vstack([near, far]), np.concatenate([near @ field, np.full(40, 1.0e9)])
    inside = directions(100, rng) * rng.uniform(0.05, 0.5, 100)[:, None]
    between = directions(100, rng) * rng.uniform(3.0, 8.0, 100)[:, None]       # beyond the shell, short of the far particles
    shell = ExtinctionDriver._make_column_density_interpolator(positions, values, rshell=(1.0, 2.0))
    assert isinstance(shell, LinearNDInterpolatorLOSExtrapolator)
    assert shell(inside) == pytest.approx(inside @ field, abs=1e-9)
    assert np.abs(shell(between)).max() < 10.0                                 # the values of the particles of the shell, held
    everything = ExtinctionDriver._make_column_density_interpolator(positions, values)
    assert np.abs(everything(between)).max() > 1.0e6                           # with the far particles, values of theirs


def test_the_interpolator_of_the_particles_is_in_spherical_coordinates_if_asked():
    # A column density that is the distance: linear in spherical coordinates, and not in cartesian ones
    lon, lat, dist = sky_grid(LONGITUDES, LATITUDES, DISTANCES)
    positions, values = cartesian(lon, lat, dist), 0.5 * dist
    rng = np.random.default_rng(2)
    queries = cartesian(*interior_queries(100, rng, rng.uniform(0.05, 3.95, 100)))
    expected = 0.5 * np.linalg.norm(queries, axis=1)
    spherical = ExtinctionDriver._make_column_density_interpolator(positions, values, spherical_interpolation=True)
    assert spherical(queries) == pytest.approx(expected, abs=1e-9)
    cartesian_one = ExtinctionDriver._make_column_density_interpolator(positions, values)
    assert np.abs(cartesian_one(queries) - expected).max() > 1e-3


def test_the_interpolator_of_the_particles_extrapolates_beyond_them_unless_asked_not_to():
    lon, lat, dist = sky_grid(LONGITUDES, LATITUDES, DISTANCES)
    positions, values = cartesian(lon, lat, dist), 0.5 * dist
    rng = np.random.default_rng(3)
    beyond = cartesian(*interior_queries(50, rng, 9.0))
    held = ExtinctionDriver._make_column_density_interpolator(positions, values, spherical_interpolation=True)
    assert held(beyond) == pytest.approx(np.full(50, 0.5 * 4.0), abs=1e-9)                        # the value of the last layer
    none = ExtinctionDriver._make_column_density_interpolator(positions, values, spherical_interpolation=True,
                                                              no_extrapolation=True)
    assert np.isnan(none(beyond)).all()


def test_the_interpolator_of_a_map_of_sightlines_is_in_degrees_and_kpc_and_linear_along_them_and_between_them():
    table, values = sightlines_map()
    interpolator = ExtinctionDriver._make_sightlines_column_density_interpolator(table, values)
    assert isinstance(interpolator, LinearLOSGridInterpolatorExtrapolator)
    assert [c.asked_units for c in (table["GLON"], table["GLAT"], table["r"])] == [["deg"], ["deg"], ["kpc"]]
    rng = np.random.default_rng(4)
    lon, lat, dist = interior_queries(100, rng)
    assert interpolator(cartesian(lon, lat, dist)) == pytest.approx(dist * plane(lon, lat), abs=1e-9)
    # (held beyond the last bin)
    assert interpolator(cartesian(lon, lat, 9.0)) == pytest.approx(4.0 * plane(lon, lat), abs=1e-9)


def test_the_interpolator_of_a_map_of_sightlines_does_not_extrapolate_if_asked_not_to():
    table, values = sightlines_map()
    interpolator = ExtinctionDriver._make_sightlines_column_density_interpolator(table, values, no_extrapolation=True)
    rng = np.random.default_rng(5)
    lon, lat, dist = interior_queries(30, rng)
    assert np.isnan(interpolator(cartesian(lon, lat, 9.0))).all()
    assert interpolator(cartesian(lon, lat, dist)) == pytest.approx(dist * plane(lon, lat), abs=1e-9)


def test_the_sightlines_of_the_map_are_those_that_the_table_says():
    # the same bins, with the identifiers of the sightlines scrambled: the map is the same
    table, values = sightlines_map()
    scrambled = dict(table)
    new_ids = np.random.default_rng(6).permutation(len(LONGITUDES) * len(LATITUDES))
    scrambled["sightline"] = new_ids[np.asarray(table["sightline"])]
    rng = np.random.default_rng(7)
    queries = cartesian(*interior_queries(60, rng))
    one = ExtinctionDriver._make_sightlines_column_density_interpolator(table, values)
    other = ExtinctionDriver._make_sightlines_column_density_interpolator(scrambled, values)
    assert other(queries) == pytest.approx(one(queries), abs=1e-12)


def test_the_identifiers_of_the_sightlines_of_the_table_and_the_extrapolation_are_given_to_the_interpolator(monkeypatch):
    received = []
    def recorder(*args, **keywords):
        received.append((args, keywords))
        return "an interpolator"
    monkeypatch.setattr(MODULE.utils, "LinearLOSGridInterpolatorExtrapolator", recorder)
    table, values = sightlines_map()
    made = ExtinctionDriver._make_sightlines_column_density_interpolator(table, values, no_extrapolation=True)
    assert made == "an interpolator"
    (args, keywords), = received
    assert args[3] is values and keywords["sightlines"].tolist() == np.asarray(table["sightline"]).tolist()
    assert keywords["extrapolator"] is False


# -- the interpolator that the driver chooses ------------------------------------------------------------

def particle_ananke():
    rng = np.random.default_rng(8)
    sphere = directions(60, rng)                                      # the particles are on a sphere of 1 around the observer
    observer = np.array([1.0, 2.0, 3.0, 0.1, 0.2, 0.3])
    log10_nh = rng.uniform(20.0, 22.0, 60)
    ananke = FakeAnanke(particles={"log10_NH": log10_nh}, particle_masses=np.ones(60),
                        particle_positions=sphere + observer[:3],
                        observer_position=observer, universe_rshell=(1.0, 1.0))
    return ananke, sphere, log10_nh


def test_the_interpolator_of_the_driver_is_that_of_the_particles_around_the_observer_with_their_column_densities():
    ananke, sphere, log10_nh = particle_ananke()
    interpolator = make_driver(ananke).column_density_interpolator
    assert isinstance(interpolator, LinearNDInterpolatorLOSExtrapolator)
    assert interpolator(sphere) == pytest.approx(10.0 ** log10_nh, rel=1e-9)      # the column densities are the powers of 10


def test_the_interpolator_of_the_driver_is_made_once():
    driver = make_driver(particle_ananke()[0])
    assert driver.column_density_interpolator is driver.column_density_interpolator


def test_the_interpolator_of_the_driver_is_given_the_options_and_the_shell_of_the_universe(monkeypatch):
    ananke, sphere, log10_nh = particle_ananke()
    received = []
    def recorder(cls, *args, **keywords):
        received.append((args, keywords))
        return "an interpolator"
    monkeypatch.setattr(ExtinctionDriver, "_make_column_density_interpolator", classmethod(recorder))
    driver = make_driver(ananke, spherical_interpolation=True, no_extrapolation=True)
    assert driver.column_density_interpolator == "an interpolator"
    (args, keywords), = received
    assert args[0] == pytest.approx(sphere, abs=1e-12) and args[1] == pytest.approx(10.0 ** log10_nh, rel=1e-12)
    assert keywords == {"rshell": (1.0, 1.0), "spherical_interpolation": True, "no_extrapolation": True}


def marshall_map(monkeypatch, through_unmasked=False):
    table, values = sightlines_map()
    extinction = FakeColumn(values)
    if through_unmasked:       # a masked column: the right values are those that it has with no mask
        extinction = type("Masked", (), {"unmasked": extinction, "value": np.full(len(values), np.nan)})()
    table["ext"] = extinction
    monkeypatch.setattr(MODULE, "marshall2006", lambda: table)
    return table, values


@pytest.mark.parametrize("through_unmasked", [False, True], ids=["a column", "a masked column that has its values unmasked"])
def test_the_interpolator_of_the_map_of_marshall_has_the_column_densities_of_its_extinctions(monkeypatch, through_unmasked):
    table, extinctions = marshall_map(monkeypatch, through_unmasked)
    driver = make_driver(mw_model="Marshall2006", q_dust=2.0e22, total_to_selective=4.0)
    interpolator = driver.column_density_interpolator
    assert isinstance(interpolator, LinearLOSGridInterpolatorExtrapolator)
    lon, lat, dist = sky_grid(LONGITUDES, LATITUDES, DISTANCES)
    inside = (lon > 0) & (lon < 40) & (lat > -20) & (lat < 20)              # (the bins that are not on the edge of the map)
    on_the_bins = cartesian(lon, lat, dist)[inside]
    # N_H = A_V q_dust / R_V
    assert interpolator(on_the_bins) == pytest.approx(extinctions[inside] * 2.0e22 / 4.0, rel=1e-9)


def test_the_interpolator_of_the_map_of_marshall_does_not_extrapolate_if_asked_not_to(monkeypatch):
    marshall_map(monkeypatch)
    beyond = cartesian(20.0, 5.0, 9.0)
    assert np.isnan(make_driver(mw_model="Marshall2006", no_extrapolation=True).column_density_interpolator(beyond)).all()
    held = make_driver(mw_model="Marshall2006").column_density_interpolator(beyond)       # the value of the last bin
    assert held == pytest.approx([4.0 * plane(20.0, 5.0) * Q_DUST / TOTAL_TO_SELECTIVE], rel=1e-9)


def test_a_model_of_the_milky_way_that_is_not_known_is_refused():
    with pytest.raises(ValueError, match="Unknown mw_model 'Unknown2099'.*only available model is 'Marshall2006'"):
        make_driver(mw_model="Unknown2099").column_density_interpolator


# -- the pipeline that gives their extinction to the magnitudes -------------------------------------------

def test_the_pipeline_makes_the_column_density_the_reddening_and_the_extinctions_and_adds_them_to_the_magnitudes():
    df, original = catalogue(8), catalogue(8)
    run(df, q_dust=2.5e22, total_to_selective=3.1)
    column_density = column_densities_of(original[["px", "py", "pz"]])
    assert df["col_NH"].to_numpy() == pytest.approx(column_density, rel=1e-12)
    assert df["E(B-V)"].to_numpy() == pytest.approx(column_density / 2.5e22, rel=1e-12)
    assert df["A_0"].to_numpy() == pytest.approx(3.1 * column_density / 2.5e22, rel=1e-12)
    for band, coefficient in (("g", 0.8), ("r", 0.6)):
        assert df[f"A_{band}"].to_numpy() == pytest.approx(coefficient * df["A_0"].to_numpy(), rel=1e-12)
        assert df[band].to_numpy() == pytest.approx((original[band] + df[f"A_{band}"]).to_numpy(), abs=1e-12)


def test_the_pipeline_uses_the_parameters_of_the_dust_that_it_is_given():
    one, other = catalogue(5), catalogue(5)
    run(one, q_dust=2.5e22, total_to_selective=3.1)
    run(other, q_dust=5.0e22, total_to_selective=6.2)
    assert other["E(B-V)"].to_numpy() == pytest.approx(one["E(B-V)"].to_numpy() / 2.0, rel=1e-12)
    assert other["A_0"].to_numpy() == pytest.approx(one["A_0"].to_numpy(), rel=1e-12)


def test_a_catalogue_that_has_all_the_extinctions_is_left_as_it_is_and_nothing_is_asked():
    df = catalogue(4)
    run(df)
    once = df.copy()
    def must_not_be_asked(*args):
        raise AssertionError("it was asked")
    run(df, interpolator=must_not_be_asked, coefficient=must_not_be_asked)
    pd.testing.assert_frame_equal(df, once)


def test_a_catalogue_without_stars_is_given_the_columns_and_nothing_else():
    df = catalogue(0)
    run(df)
    assert df.shape[0] == 0 and {"col_NH", "E(B-V)", "A_0", "A_g", "A_r"} <= set(df.columns)


def test_a_magnitude_that_already_has_its_extinction_is_not_given_it_again():
    # g has its extinction, that its column A_g has, and nothing else is there: the catalogue that a run that stopped leaves
    df, original = catalogue(6), catalogue(6)
    extinction_g = np.linspace(0.1, 0.5, 6)
    df["A_g"] = extinction_g
    df["g"] += extinction_g
    run(df)
    assert df["g"].to_numpy() == pytest.approx((original["g"] + extinction_g).to_numpy(), abs=1e-12)
    assert df["A_g"].tolist() == extinction_g.tolist()
    assert df["r"].to_numpy() == pytest.approx((original["r"] + df["A_r"]).to_numpy(), abs=1e-12)


def test_a_catalogue_that_has_the_reddening_and_lacks_the_extinction_of_a_band_is_given_that_extinction_once():
    df, original = catalogue(6), catalogue(6)
    run(df, keys=("A_g",), coefficient=coefficients(g=0.8))                   # a run that made the extinction of g only
    after_g = df.copy()
    run(df)                                                                   # the next run makes the other
    assert df["g"].tolist() == after_g["g"].tolist() and df["A_g"].tolist() == after_g["A_g"].tolist()
    assert df["r"].to_numpy() == pytest.approx((original["r"] + 0.6 * df["A_0"]).to_numpy(), abs=1e-12)


STARTED = {"the column density": ["col_NH"],
           "the column density and the reddening": ["col_NH", "E(B-V)"],
           "the column density, the reddening and A_0": ["col_NH", "E(B-V)", "A_0"]}


@pytest.mark.parametrize("present", list(STARTED.values()), ids=list(STARTED))
def test_a_catalogue_that_has_the_first_part_of_what_the_pipeline_makes_ends_as_one_that_has_none(present):
    # what a run that stopped leaves: the pipeline goes on from there, and gives the same as a run that was not stopped
    complete, started = catalogue(7), catalogue(7)
    run(complete)
    for column in present:
        started[column] = complete[column]
    run(started)
    pd.testing.assert_frame_equal(started, complete, check_like=True)


def must_not_be_asked(*args):
    raise AssertionError("it was asked")


def test_a_column_density_that_the_catalogue_has_is_used_and_the_interpolator_is_not_asked():
    df, original = catalogue(5), catalogue(5)
    given = np.linspace(1e21, 5e21, 5)                                             # not what the interpolator would give
    df["col_NH"] = given
    run(df, interpolator=must_not_be_asked, q_dust=2.5e22, total_to_selective=3.1)
    assert df["col_NH"].tolist() == given.tolist()
    assert df["E(B-V)"].to_numpy() == pytest.approx(given / 2.5e22, rel=1e-12)
    assert df["A_0"].to_numpy() == pytest.approx(3.1 * given / 2.5e22, rel=1e-12)
    assert df["g"].to_numpy() == pytest.approx((original["g"] + 0.8 * df["A_0"]).to_numpy(), abs=1e-12)


def test_a_reddening_that_the_catalogue_has_is_used_and_not_made_again():
    df, original = catalogue(5), catalogue(5)
    given = np.linspace(0.01, 0.05, 5)
    df["E(B-V)"] = given
    run(df, q_dust=2.5e22, total_to_selective=3.1)
    assert df["E(B-V)"].tolist() == given.tolist()
    assert df["A_0"].to_numpy() == pytest.approx(3.1 * given, rel=1e-12)
    assert df["r"].to_numpy() == pytest.approx((original["r"] + 0.6 * df["A_0"]).to_numpy(), abs=1e-12)


def test_an_a_0_that_the_catalogue_has_is_used_and_the_coefficients_apply_to_it():
    df, original = catalogue(5), catalogue(5)
    given = np.linspace(0.1, 0.5, 5)
    df["A_0"] = given
    run(df)                                                       # (the column density and the reddening are made too)
    assert df["A_0"].tolist() == given.tolist()
    assert df["A_g"].to_numpy() == pytest.approx(0.8 * given, rel=1e-12)
    assert df["g"].to_numpy() == pytest.approx((original["g"] + 0.8 * given).to_numpy(), abs=1e-12)


# -- the extinctions of the catalogue --------------------------------------------------------------------

def test_the_extinctions_are_made_by_the_pipeline_on_the_catalogue_with_the_interpolator_and_the_parameters_of_the_dust():
    ananke, sphere, log10_nh = particle_ananke()
    df, original = catalogue(60), catalogue(60)
    df[["px", "py", "pz"]], original[["px", "py", "pz"]] = sphere, sphere         # the stars are the particles
    ananke._galaxia_output = output = FakeOutput(df)
    driver = make_driver(ananke, q_dust=2.0e22, total_to_selective=4.0)
    with contextlib.redirect_stdout(io.StringIO()):
        extinctions = driver.extinctions
    (pipeline, args, keywords), = output.pipelines
    assert pipeline == PIPELINE and args[0] is driver.column_density_interpolator
    assert args[1:3] == (2.0e22, 4.0) and args[3] == {"A_g", "A_r"} and args[4] is driver.extinction_coeff
    assert args[5] == "dmod" and args[6] is FakeAnanke._intrinsic_mag_template
    assert keywords == {"flush_with_columns": ("g", "r"), "consolidate_partitions_per_process": True}
    assert set(extinctions.columns) == {"A_g", "A_r"} and set(output.selections[0]) == {"A_g", "A_r"}
    assert extinctions["A_g"].to_numpy() == pytest.approx(0.8 * 4.0 * 10.0 ** log10_nh / 2.0e22, rel=1e-9)
    assert df["g"].to_numpy() == pytest.approx((original["g"] + extinctions["A_g"]).to_numpy(), abs=1e-12)


# -- what the README says of the extinction ---------------------------------------------------------------

def readme_section():
    readme = (pathlib.Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    return readme.split("\n### Extinction\n")[1].split("\n### ")[0]


def test_the_keys_that_the_readme_lists_for_e_params_are_those_that_the_driver_documents_with_their_defaults():
    section = readme_section()
    listed = section.split("The keys of `e_params` are:\n\n")[1].split("\n\n")[0]
    keys = re.findall(r"^- `(\w+)`", listed, flags=re.M)
    documented = re.findall(r"^\s+(\w+) : ", ExtinctionDriver.__init__.__doc__, flags=re.M)
    assert keys == [key for key in documented if key != "ananke"]
    assert f"{Q_DUST} by default" in listed and f"{TOTAL_TO_SELECTIVE} by default" in listed


def test_the_examples_of_the_readme_are_what_the_driver_accepts_and_do_what_the_readme_says():
    blocks = re.findall(r"```python\n(.*?)```", readme_section(), flags=re.S)
    assert len(blocks) == 2
    called = []
    namespace = {"an": SimpleNamespace(Ananke=lambda *args, **keywords: called.append((args, keywords))),
                 "particles": {}, "log10_nh": np.array([21.0, 22.0]), "survey_settings": {"sampling_factor": 1}}
    for block in blocks:                                                         # (the examples, as a user would run them)
        exec(block.replace("import ananke as an\n", ""), namespace)
    (args_1, keywords_1), (args_2, keywords_2) = called
    assert args_1 == (namespace["particles"], "my_galaxy") and list(namespace["particles"]) == ["log10_NH"]
    assert args_2 == (namespace["particles"], "my_galaxy") and keywords_1["sampling_factor"] == keywords_2["sampling_factor"] == 1
    # the first: the particles' column densities, the defaults of the ratios written out, and the spherical interpolation
    wavelengths = units.Quantity([0.55, 2.2], "micron")
    system = FakePhotoSystem("fake/missing", ["g", "r"], effective_wavelengths=wavelengths)
    with pytest.warns(UserWarning, match="default_extinction_coeff isn't defined"):
        first = ExtinctionDriver(FakeAnanke(photosystems=[system]), **keywords_1["e_params"])
    assert (first.q_dust, first.total_to_selective) == (Q_DUST, TOTAL_TO_SELECTIVE)
    assert first.spherical_interpolation is True and first.mw_model is None
    # the second: the map, the mirror of VizieR that is given, and the coefficients of the three bands of Gaia DR2
    bands = ("gaia__dr2_g", "gaia__dr2_gbp", "gaia__dr2_grp")
    second = ExtinctionDriver(FakeAnanke(mags=bands), **keywords_2["e_params"])
    assert second.mw_model == "Marshall2006" and second.vizier_server == "vizier.cfa.harvard.edu"
    a_0 = np.array([0.5, 2.0])
    extinctions = ExtinctionDriver._expand_and_apply_extinction_coeff(catalogue(2), a_0, second.extinction_coeff)
    assert set(extinctions) == set(bands)
    assert extinctions["gaia__dr2_gbp"] == pytest.approx(1.05 * a_0, abs=1e-12)


def test_the_particles_used_are_those_in_the_shell_of_the_run_widened_by_ten_percent_on_each_side(monkeypatch):
    received = []
    class Recorder:
        def __init__(self, points, values, **keywords):
            received.append(np.linalg.norm(points, axis=1))
    monkeypatch.setattr(MODULE.utils, "LinearNDInterpolatorLOSExtrapolator", Recorder)
    radii = np.array([0.85, 0.89, 0.91, 1.5, 2.19, 2.21, 2.4])
    positions = np.zeros((radii.size, 3))
    positions[:, 0] = radii
    ExtinctionDriver._make_column_density_interpolator(positions, np.ones(radii.size), rshell=(1.0, 2.0))
    assert received[0] == pytest.approx([0.91, 1.5, 2.19])


def test_the_observer_has_no_dust_and_a_star_beyond_the_particles_takes_the_value_where_its_line_of_sight_leaves_them():
    ananke, sphere, log10_nh = particle_ananke()
    interpolator = make_driver(ananke).column_density_interpolator
    assert interpolator(np.zeros(3)) == 0.0
    assert interpolator(3.0 * sphere) == pytest.approx(10.0 ** log10_nh, rel=1e-9)                # (the particles are on the hull)
    assert np.isnan(make_driver(ananke, no_extrapolation=True).column_density_interpolator(3.0 * sphere)).all()


def test_a_star_outside_of_the_map_has_no_dust_unless_it_is_asked_for_nan(monkeypatch):
    marshall_map(monkeypatch)
    outside = cartesian(80.0, 0.0, 2.0)                                           # (the map is from 0 to 40 degrees of longitude)
    assert make_driver(mw_model="Marshall2006").column_density_interpolator(outside) == 0.0
    assert np.isnan(make_driver(mw_model="Marshall2006", no_extrapolation=True).column_density_interpolator(outside)).all()


def test_the_map_is_used_when_the_particles_have_column_densities_too(monkeypatch):
    marshall_map(monkeypatch)
    ananke, _, _ = particle_ananke()
    assert isinstance(make_driver(ananke, mw_model="Marshall2006").column_density_interpolator,
                      LinearLOSGridInterpolatorExtrapolator)


def test_the_reference_extinction_of_a_star_is_the_extinction_of_the_map_at_its_position_whatever_the_two_ratios(monkeypatch):
    table, extinctions = marshall_map(monkeypatch)
    lon, lat, dist = sky_grid(LONGITUDES, LATITUDES, DISTANCES)
    inside = (lon > 0) & (lon < 40) & (lat > -20) & (lat < 20)
    positions = cartesian(lon, lat, dist)[inside]
    for q_dust, total_to_selective in ((2.5e22, 3.1), (1.0e22, 5.0)):
        df = pd.DataFrame(positions, columns=["px", "py", "pz"])
        driver = make_driver(mw_model="Marshall2006", q_dust=q_dust, total_to_selective=total_to_selective)
        for band in ("g", "r"):
            df[INTRINSIC(band)], df[band] = 1.0, 11.0
        df["dmod"] = 10.0
        run(df, interpolator=driver.column_density_interpolator, q_dust=q_dust, total_to_selective=total_to_selective)
        assert df["A_0"].to_numpy() == pytest.approx(extinctions[inside], rel=1e-9)


if __name__ == '__main__':
    pass
