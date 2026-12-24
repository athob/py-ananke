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
Tests of ErrorModelDriver, the proxy to the error model of an Ananke object, that gives the standard deviations of the
properties of the stars of a catalogue and draws the errors that are added to them. They run its code with an Ananke object
made for the tests (see fakes.py), and its pipeline on pandas frames, where Galaxia gives it the frames of vaex.
"""
import ast
import importlib
import os
import pathlib
import re
import warnings
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from ..ananke.ErrorModelDriver import ErrorModelDriver
from .fakes import FakeAnanke, FakeOutput, FakePhotoSystem

PIPELINE = ErrorModelDriver._ErrorModelDriver__pp_pipeline           # the pipeline that the driver gives to the catalogue
INTRINSIC = FakeAnanke._intrinsic_mag_template
EXTINCTION = "A_{}".format


def constant_model(**sigmas):
    """An error model, a function of the frame that gives the standard deviation of each of the given properties for each
    star."""
    return lambda df: {name: np.full(df.shape[0], value) for name, value in sigmas.items()}


def catalogue(n=6, extinguished=False):
    """A frame of n stars with what the pipeline reads: for each magnitude, its intrinsic value and the distance modulus that
    the magnitude is made of (and the extinction, when asked), and astrometric properties."""
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"dmod": np.full(n, 10.0), "pi": rng.uniform(0.1, 1.0, n), "mura": rng.normal(size=n)})
    for mag in ("g", "r"):
        df[INTRINSIC(mag)] = rng.uniform(3.0, 6.0, n)
        df[mag] = df[INTRINSIC(mag)] + df["dmod"]
        if extinguished:
            df[EXTINCTION(mag)] = rng.uniform(0.1, 0.5, n)
            df[mag] += df[EXTINCTION(mag)]
    return df


def run(df, keys, model):
    PIPELINE(df, set(keys), model, "dmod", INTRINSIC, EXTINCTION)


# -- the driver and its parameters -----------------------------------------------------------------

def test_the_driver_gives_the_ananke_object_that_it_was_made_for_and_its_output():
    output = FakeOutput()
    ananke = FakeAnanke(galaxia_output=output)
    driver = ErrorModelDriver(ananke, error_model=constant_model(g=0.1))
    assert driver.ananke is ananke and driver.galaxia_output is output


def test_the_parameters_are_those_that_are_given_and_the_errors_are_not_ignored_unless_asked():
    model = constant_model(g=0.1)
    assert ErrorModelDriver(FakeAnanke(), error_model=model).parameters == {"error_model": model}
    assert ErrorModelDriver(FakeAnanke(), error_model=model).ignore is False
    assert ErrorModelDriver(FakeAnanke(), error_model=model, ignore=True).ignore is True


def test_the_warning_of_a_system_without_an_error_model_is_given_by_the_process_that_made_the_function_and_not_by_the_workers(monkeypatch):
    # the post-processing sends the function to the workers of a pool, each a process that gives again the warning that the
    # process that made it gave when the driver was made
    system = FakePhotoSystem("fake/missing", ["g", "r"])
    with pytest.warns(UserWarning):
        driver = ErrorModelDriver(FakeAnanke(photosystems=[system]))
    (model,) = driver.error_model
    maker = os.getpid()
    monkeypatch.setattr(os, "getpid", lambda: maker + 1)                              # (a worker)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        errors = model(catalogue(4))
    assert set(errors) == {"g", "r"} and all((value == 0).all() for value in errors.values())
    monkeypatch.setattr(os, "getpid", lambda: maker)                                  # (and the process that made it)
    with pytest.warns(UserWarning, match="default_error_model isn't defined for photometric system fake/missing"):
        model(catalogue(4))


def test_an_error_model_that_is_ignored_is_not_checked_and_a_system_without_one_does_not_warn():
    calls = []

    def model(df):
        calls.append(len(df))
        raise AssertionError("an ignored error model is not applied")

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        driver = ErrorModelDriver(FakeAnanke(photosystems=[FakePhotoSystem("fake/missing", ["g"])]), ignore=True)
        assert driver.ignore and ErrorModelDriver(FakeAnanke(), error_model=model, ignore=True).ignore
    assert not calls
    with pytest.raises(AssertionError):                                              # (while a model that is not ignored is)
        ErrorModelDriver(FakeAnanke(), error_model=model)
    assert len(calls) == 1


def test_the_error_model_is_the_one_that_is_given():
    model = [constant_model(g=0.1), {"r": 0.2}]
    assert ErrorModelDriver(FakeAnanke(), error_model=model).error_model is model


def test_the_driver_gives_the_particle_attributes_of_its_ananke_object_and_no_other_attribute():
    ananke = FakeAnanke(particle_masses=np.arange(3.0), particle_positions=np.zeros((3, 3)))
    driver = ErrorModelDriver(ananke, error_model=constant_model(g=0.1))
    assert driver.particle_masses is ananke.particle_masses and driver.particles is ananke.particles
    with pytest.raises(AttributeError):
        driver.particle_that_does_not_exist
    with pytest.raises(AttributeError):
        driver.galaxia_catalogue_keys                         # that Ananke has, but is not a particle attribute
    with pytest.raises(AttributeError):
        driver.not_an_attribute_at_all


# -- the error model of the photometric systems -----------------------------------------------------------

def test_the_default_error_model_is_that_of_each_photometric_system():
    first, second = constant_model(g=0.1), constant_model(r=0.2)
    systems = [FakePhotoSystem("one", ["g"], default_error_model=first),
               FakePhotoSystem("two", ["r"], default_error_model=second)]
    assert ErrorModelDriver(FakeAnanke(photosystems=systems)).error_model == [first, second]


def test_a_photometric_system_without_an_error_model_has_errors_of_zero_for_all_its_magnitudes_and_a_warning():
    system = FakePhotoSystem("fake/missing", ["g", "r"])
    with pytest.warns(UserWarning, match="default_error_model isn't defined for photometric system fake/missing"):
        driver = ErrorModelDriver(FakeAnanke(photosystems=[system]))
    (model,) = driver.error_model
    with pytest.warns(UserWarning, match="fake/missing"):
        errors = model(catalogue(4))
    assert set(errors) == {"g", "r"} and all(np.array_equal(value, np.zeros(4)) for value in errors.values())


# -- the check of the error model when the driver is made --------------------------------------------------

@pytest.mark.parametrize("model", [{"g": 0.1, "pi": 0.05},
                                   {"g": np.array([0.1, 0.2, 0.3]), "pi": np.array([0.05, 0.05, 0.05])}],
                         ids=["numbers", "arrays"])
def test_a_dictionary_given_on_its_own_is_one_model_as_one_in_a_list_is(model):
    alone = ErrorModelDriver._expand_and_apply_error_model(catalogue(3), model)
    in_a_list = ErrorModelDriver._expand_and_apply_error_model(catalogue(3), [model])
    assert set(alone) == {"g", "pi"} and {prop: np.asarray(value).tolist() for prop, value in alone.items()} == \
        {prop: np.asarray(value).tolist() for prop, value in in_a_list.items()}


def test_a_function_on_its_own_is_still_one_model_and_a_list_of_models_is_still_merged():
    alone = ErrorModelDriver._expand_and_apply_error_model(catalogue(3), constant_model(g=0.5))
    assert alone["g"].tolist() == [0.5, 0.5, 0.5]
    merged = ErrorModelDriver._expand_and_apply_error_model(catalogue(3), [{"g": 1.0, "pi": 2.0}, constant_model(g=3.0)])
    assert merged["g"].tolist() == [3.0, 3.0, 3.0] and merged["pi"] == 2.0


def test_the_driver_accepts_a_dictionary_given_on_its_own_and_the_pipeline_uses_it():
    driver = ErrorModelDriver(FakeAnanke(), error_model={"g": 0.1, "pi": 0.05})
    assert driver.error_model == {"g": 0.1, "pi": 0.05}
    df, original = catalogue(6), catalogue(6)
    run(df, {"g_Err", "pi_Err"}, driver.error_model)
    assert df["g_Sig"].tolist() == [0.1] * 6 and df["pi_Sig"].tolist() == [0.05] * 6
    assert df["g"].to_numpy() == pytest.approx((original["g"] + df["g_Err"]).to_numpy(), abs=1e-12)


def test_an_error_model_for_a_part_of_the_magnitudes_and_astrometrics_is_accepted():
    ErrorModelDriver(FakeAnanke(), error_model=constant_model(g=0.1))
    ErrorModelDriver(FakeAnanke(), error_model=[constant_model(g=0.1, pi=0.2), {"mura": 0.3}])
    ErrorModelDriver(FakeAnanke(), error_model=[])


def test_an_error_model_for_a_property_that_the_catalogue_does_not_have_is_refused():
    with pytest.raises(ValueError, match="wrong set of keys.*misincludes.*not_a_property"):
        ErrorModelDriver(FakeAnanke(), error_model=constant_model(g=0.1, not_a_property=0.2))


def test_an_error_model_that_reads_a_column_that_the_catalogue_does_not_have_is_refused_with_the_key_error():
    with pytest.raises(KeyError, match="no_such_column"):
        ErrorModelDriver(FakeAnanke(), error_model=lambda df: {"g": df["no_such_column"]})


def test_an_error_model_is_tried_on_a_frame_that_has_all_the_columns_of_the_catalogue():
    seen = []
    ErrorModelDriver(FakeAnanke(), error_model=lambda df: seen.append(set(df.columns)) or {"g": 0.1})
    assert seen and set(FakeAnanke().galaxia_catalogue_keys) <= seen[0]


# -- the models, and the keys that they make --------------------------------------------------------------

def test_a_model_is_a_function_or_a_dictionary_or_a_list_of_them_and_the_properties_are_merged():
    df = catalogue(3)
    expand = ErrorModelDriver._expand_and_apply_error_model
    assert expand(df, constant_model(g=0.5))["g"].tolist() == [0.5] * 3
    assert expand(df, [{"g": 0.1}]) == {"g": 0.1}
    merged = expand(df, [constant_model(g=0.5, r=0.6), {"pi": 0.7}, lambda frame: {"mura": frame["pi"] * 2.0}])
    assert set(merged) == {"g", "r", "pi", "mura"} and merged["pi"] == 0.7
    assert merged["mura"].tolist() == (df["pi"] * 2.0).tolist()


def test_when_two_models_have_the_same_property_the_last_one_is_used():
    merged = ErrorModelDriver._expand_and_apply_error_model(catalogue(2), [{"g": 1.0, "r": 2.0}, {"g": 3.0}])
    assert merged == {"g": 3.0, "r": 2.0}


def test_the_names_of_the_standard_deviations_and_of_the_errors_are_made_from_the_magnitudes_of_the_catalogue():
    driver = ErrorModelDriver(FakeAnanke(mags=("g", "r", "i")), error_model=constant_model(g=0.1))
    assert driver._sigma_keys == {"g_Sig", "r_Sig", "i_Sig"} and driver._error_keys == {"g_Err", "r_Err", "i_Err"}
    assert ErrorModelDriver._sigma_template("pi") == "pi_Sig" and ErrorModelDriver._error_template("pi") == "pi_Err"
    assert ErrorModelDriver._clean_template("pi") == "pi_Clean"


def test_the_properties_that_have_an_error_are_those_that_the_model_gives():
    driver = ErrorModelDriver(FakeAnanke(), error_model=[constant_model(g=0.1), {"pi": 0.2}])
    assert driver._error_prop_names == {"g", "pi"}


# -- the errors of the catalogue ---------------------------------------------------------------------------

def test_the_errors_are_made_by_the_pipeline_on_the_catalogue_and_are_the_keys_of_the_errors_of_the_magnitudes():
    df = catalogue(5)
    output = FakeOutput(df)
    driver = ErrorModelDriver(FakeAnanke(galaxia_output=output), error_model=constant_model(g=0.1, r=0.2))
    errors = driver.errors
    (pipeline, args, keywords), = output.pipelines
    assert pipeline == PIPELINE and output.converted
    assert args[0] == {"g_Err", "r_Err"} and args[2:4] == ("dmod", FakeAnanke._intrinsic_mag_template)
    assert args[4] is not None and args[4]("g") == "A_g"
    assert set(keywords["flush_with_columns"]) == {"g", "r"} and set(output.selections[0]) == {"g_Err", "r_Err"}
    assert set(errors.columns) == {"g_Err", "r_Err"}


def test_the_catalogue_is_given_the_standard_deviation_and_an_error_of_each_property_and_the_error_is_added_to_it():
    df, original = catalogue(8), catalogue(8)
    run(df, {"g_Err", "r_Err"}, [constant_model(g=0.1, r=0.5)])
    assert df["g_Sig"].tolist() == [0.1] * 8 and df["r_Sig"].tolist() == [0.5] * 8
    assert np.abs(df["g_Err"]).max() > 0.0 and np.abs(df["r_Err"]).max() > 0.0
    for mag in ("g", "r"):
        assert df[mag].to_numpy() == pytest.approx((original[mag] + df[f"{mag}_Err"]).to_numpy(), abs=1e-12)
    assert np.abs(df["r_Err"]).max() > np.abs(df["g_Err"]).max()            # the errors scale with their standard deviation


def test_the_error_is_a_gaussian_draw_of_the_standard_deviation_of_each_star():
    df = catalogue(4000)
    run(df, {"g_Err"}, [lambda frame: {"g": np.where(np.arange(frame.shape[0]) < 2000, 0.1, 1.0)}])
    first, second = df["g_Err"].to_numpy()[:2000], df["g_Err"].to_numpy()[2000:]
    assert abs(first.mean()) < 0.01 and first.std() == pytest.approx(0.1, rel=0.1)
    assert abs(second.mean()) < 0.1 and second.std() == pytest.approx(1.0, rel=0.1)


def test_the_errors_are_drawn_from_the_global_generator_of_numpy_which_nothing_of_the_package_seeds():
    # (the README tells it: seed numpy before the run to draw the same errors again)
    def errors(seed):
        np.random.seed(seed)
        df = catalogue(50)
        run(df, {"g_Err"}, [constant_model(g=0.3)])
        return df["g_Err"].to_numpy()
    assert np.array_equal(errors(3), errors(3))
    assert not np.array_equal(errors(3), errors(4))


def test_a_catalogue_that_already_has_all_the_errors_is_left_as_it_is_and_the_model_is_not_asked():
    df = catalogue(4)
    run(df, {"g_Err", "r_Err"}, [constant_model(g=0.1, r=0.2)])
    once = df.copy()
    def model_that_must_not_be_asked(frame):
        raise AssertionError("the error model was asked")
    run(df, {"g_Err", "r_Err"}, [model_that_must_not_be_asked])
    pd.testing.assert_frame_equal(df, once)


@pytest.mark.parametrize("extinguished", [False, True])
def test_a_property_that_already_has_its_error_is_not_given_it_again_when_the_error_of_another_is_missing(extinguished):
    # g has its error, and r does not: the catalogue is in a state that a run that stopped leaves. The extinction that the
    # magnitudes may have is part of what the error is added to
    df, original = catalogue(6, extinguished), catalogue(6, extinguished)
    run(df, {"g_Err"}, [constant_model(g=0.1)])
    after_g = df.copy()
    run(df, {"g_Err", "r_Err"}, [constant_model(g=0.1, r=0.2)])
    assert df["g"].tolist() == after_g["g"].tolist() and df["g_Err"].tolist() == after_g["g_Err"].tolist()
    assert df["g"].to_numpy() == pytest.approx((original["g"] + df["g_Err"]).to_numpy(), abs=1e-12)
    assert df["r"].to_numpy() == pytest.approx((original["r"] + df["r_Err"]).to_numpy(), abs=1e-12)


def test_a_catalogue_that_already_has_the_standard_deviations_keeps_them_and_draws_with_them():
    df = catalogue(6)
    df["g_Sig"] = 0.0                                                       # that the model of 0.5 does not change
    run(df, {"g_Err"}, [constant_model(g=0.5)])
    assert df["g_Sig"].tolist() == [0.0] * 6 and df["g_Err"].tolist() == [0.0] * 6


def test_a_catalogue_without_stars_is_given_the_columns_and_nothing_else():
    df = catalogue(0)
    run(df, {"g_Err", "r_Err"}, [constant_model(g=0.1, r=0.2)])
    assert df.shape[0] == 0 and {"g_Sig", "g_Err", "r_Sig", "r_Err"} <= set(df.columns)


def test_a_property_that_is_not_a_magnitude_keeps_a_clean_copy_and_is_given_the_error_once():
    df, original = catalogue(6), catalogue(6)
    run(df, {"pi_Err"}, [constant_model(pi=0.05)])
    assert df["pi_Clean"].tolist() == original["pi"].tolist()
    assert df["pi"].to_numpy() == pytest.approx((original["pi"] + df["pi_Err"]).to_numpy(), abs=1e-12)
    once = df.copy()
    run(df, {"pi_Err"}, [constant_model(pi=0.05)])
    pd.testing.assert_frame_equal(df, once)


def test_a_property_whose_error_is_nan_for_all_the_stars_is_nan_and_the_others_are_given_their_error():
    df, original = catalogue(6), catalogue(6)
    run(df, {"g_Err", "pi_Err"}, [{"g": 0.1, "pi": np.nan}])                       # (it did not run: argmax of nothing)
    assert df["pi_Sig"].isna().all() and df["pi_Err"].isna().all() and df["pi"].isna().all()
    assert df["g"].to_numpy() == pytest.approx((original["g"] + df["g_Err"]).to_numpy(), abs=1e-12)
    assert df["g_Err"].notna().all() and (df["g_Err"] != 0.0).any()


def test_a_property_whose_error_is_nan_for_some_of_the_stars_has_nan_for_them_and_the_others_are_given_their_error():
    df, original = catalogue(6), catalogue(6)
    sigma = np.array([0.1, np.nan, 0.1, 0.1, np.nan, 0.1])
    run(df, {"g_Err"}, [{"g": sigma}])
    nan = np.isnan(sigma)
    assert df["g"].isna().tolist() == nan.tolist()
    assert df["g"].to_numpy()[~nan] == pytest.approx((original["g"] + df["g_Err"]).to_numpy()[~nan], abs=1e-12)


def test_a_stopped_run_goes_on_for_a_property_whose_error_is_nan_for_some_of_the_stars_without_giving_the_others_two_errors():
    sigma = np.array([0.1, np.nan, 0.1, 0.1, np.nan, 0.1])
    df, original = catalogue(6), catalogue(6)
    run(df, {"g_Err"}, [{"g": sigma}])
    stopped = df.drop(columns=["g_Sig", "g_Err"])                                  # stopped before the error of g was kept
    stopped["g_Err"] = df["g_Err"]                                                 # (but the error that was drawn is there)
    run(stopped, {"g_Err", "g_Sig"}, [{"g": sigma}])
    nan = np.isnan(sigma)
    assert stopped["g"].to_numpy()[~nan] == pytest.approx((original["g"] + df["g_Err"]).to_numpy()[~nan], abs=1e-12)


def test_a_star_that_has_no_error_does_not_keep_the_others_from_being_given_theirs():
    df, original = catalogue(6), catalogue(6)
    sigma = np.array([0.0, 0.1, 0.1, 0.1, 0.1, 0.1])                               # the first star has no error
    run(df, {"g_Err"}, [{"g": sigma}])
    assert df["g"].to_numpy() == pytest.approx((original["g"] + df["g_Err"]).to_numpy(), abs=1e-12)
    assert df["g"][0] == original["g"][0] and (df["g"][1:] != original["g"][1:]).all()


def test_a_catalogue_without_stars_goes_through_with_an_error_that_is_nan():
    df = catalogue(0)
    run(df, {"g_Err", "pi_Err"}, [{"g": 0.1, "pi": np.nan}])
    assert df.shape[0] == 0 and {"g_Sig", "pi_Sig"} <= set(df.columns)


def test_a_clean_copy_that_the_catalogue_has_is_kept_and_not_made_again_from_the_property():
    # a run that stopped after the clean copy and before the error: the property is not the clean copy here
    df, original = catalogue(6), catalogue(6)
    clean = original["pi"].to_numpy() * 0.5
    df["pi_Clean"] = clean
    run(df, {"pi_Err"}, [constant_model(pi=0.05)])
    assert df["pi_Clean"].tolist() == clean.tolist()
    assert df["pi"].to_numpy() == pytest.approx((original["pi"] + df["pi_Err"]).to_numpy(), abs=1e-12)


class FrameWithVirtualColumns(pd.DataFrame):
    """A pandas frame that has, as a vaex frame has, columns that are virtual: they are in the names of its columns, which
    is what column_names says, and they are not in its columns."""
    _metadata = ["_virtual_data"]

    @property
    def _constructor(self):
        return FrameWithVirtualColumns

    @property
    def column_names(self):
        return list(self.columns) + list(self._virtual_data)

    def __getitem__(self, key):
        if isinstance(key, str) and key in self._virtual_data:
            return pd.Series(self._virtual_data[key], index=self.index)
        return super().__getitem__(key)


def test_a_clean_copy_that_is_a_virtual_column_of_the_frame_is_kept_and_not_made_again():
    df, original = FrameWithVirtualColumns(catalogue(6)), catalogue(6)
    df._virtual_data = {"pi_Clean": original["pi"].to_numpy().copy()}
    run(df, {"pi_Err"}, [constant_model(pi=0.05)])
    assert "pi_Clean" not in df.columns                                       # (it was there, as a virtual column)
    assert df["pi"].to_numpy() == pytest.approx((original["pi"] + df["pi_Err"]).to_numpy(), abs=1e-12)
    once = df.copy()
    once._virtual_data = df._virtual_data
    run(df, {"pi_Err"}, [constant_model(pi=0.05)])
    pd.testing.assert_frame_equal(df, once)
    assert df["pi"].to_numpy() == pytest.approx((original["pi"] + df["pi_Err"]).to_numpy(), abs=1e-12)


def test_the_magnitudes_do_not_have_a_clean_copy_made_in_any_frame():
    for df in (catalogue(6), FrameWithVirtualColumns(catalogue(6))):
        if isinstance(df, FrameWithVirtualColumns):
            df._virtual_data = {}
        run(df, {"g_Err"}, [constant_model(g=0.1)])
        assert "g_Clean" not in df.columns and "g_Clean" not in getattr(df, "column_names", df.columns)


if __name__ == '__main__':
    pass


# -- the README ----------------------------------------------------------------------------------------------

def errors_of_the_readme():
    readme = (pathlib.Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    return readme.split("### Errors")[1].split("\n## ")[0]


def test_the_examples_of_the_errors_in_the_readme_are_what_the_driver_accepts_and_does():
    section = errors_of_the_readme()
    code = re.search(r"```python\n(.*?)```", section, flags=re.S).group(1)
    called = []
    namespace = {"an": SimpleNamespace(Ananke=lambda *args, **keywords: called.append((args, keywords))), "particles": {},
                 "survey_settings": {}}
    exec(code, namespace)                                                            # (the examples, as a user would run them)
    (_, own_model), (_, no_errors) = called
    ananke = FakeAnanke(mags=("gaia__dr2_g", "gaia__dr2_gbp"), astrometrics=("pi",))
    # the standard deviations that the example gives are what the driver reads, and the errors are not ignored
    driver = ErrorModelDriver(ananke, **own_model["err_params"])
    assert not driver.ignore
    assert driver._expand_and_apply_error_model(catalogue(3), driver.error_model) == {"gaia__dr2_g": 0.01}
    # and `ignore` is what the second example asks for, which has no warning of a default model that it would not use
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert ErrorModelDriver(ananke, **no_errors["err_params"]).ignore       # (the fake system has no default model to try)
    # a function, a dictionary of arrays and a list of them are accepted, the last one counting for a property
    model = [constant_model(gaia__dr2_g=0.1, pi=0.2), {"gaia__dr2_g": np.array([0.3, 0.3, 0.3])}]
    merged = ErrorModelDriver(ananke, error_model=model)
    assert merged._expand_and_apply_error_model(catalogue(3), merged.error_model)["gaia__dr2_g"].tolist() == [0.3, 0.3, 0.3]
    # a model may cover only some of the properties, but not one that the catalogue does not have
    ErrorModelDriver(ananke, error_model={"pi": 0.1})
    with pytest.raises(ValueError, match="wrong set of keys"):
        ErrorModelDriver(ananke, error_model={"not_a_property": 0.1})
    # the keys of the parameters are documented, by the method that the README gives
    docstring = ErrorModelDriver.__init__.__doc__
    assert "error_model :" in docstring and "ignore :" in docstring
    assert callable(importlib.import_module("..ananke.Ananke", __package__).Ananke.display_errormodel_docs)
    assert "`Ananke.display_errormodel_docs()`" in section


def test_the_readme_gives_the_properties_and_the_ranges_of_the_default_model_that_the_code_has():
    section = errors_of_the_readme()
    source = (pathlib.Path(__file__).resolve().parents[1] / "ananke" / "_default_error_model.py").read_text(encoding="utf-8")
    temp = next(node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef) and node.name == "_temp")
    # the names that the model gives are the capitalised constants of the function, which are the properties of the README
    names = {node.targets[0].id: node.value.value for node in temp.body
             if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
             and node.targets[0].id.isupper()}
    properties = {names[key] for key in ("GMAG", "BPMAG", "RPMAG", "PI", "RA", "DEC", "PMRA", "PMDEC", "VR")}
    assert properties == {"gaia__dr2_g", "gaia__dr2_gbp", "gaia__dr2_grp", "pi", "ra", "dec", "mura", "mudec", "vr"}
    assert all(f"`{name}`" in section for name in properties)
    # and its ranges are those of the code
    for statement in ("(gmag>3.0) & (gmag<21.0)", "(grvs<14) & (3550<=teff) & (teff<=6900)"):
        assert statement in source
    assert "$3 < G < 21$" in section and "$G_\\text{RVS} < 14$" in section and "from 3550 to 6900 K" in section


# -- the README: what an error model is, what the step makes, and the model of Gaia DR2 -------------------------------------

DEFAULT_MODEL = importlib.import_module("..ananke._default_error_model", __package__)
MAS_TO_DEG = 1.0 / 3.6e6


def default_model_errors(g, g_minus_rp=0.8, teff=5000.0, dec=0.0):
    g = np.atleast_1d(np.asarray(g, dtype=float))
    frame = pd.DataFrame({"gaia__dr2_g": g, "gaia__dr2_grp": g - g_minus_rp, "teff": np.full(g.shape, teff), "dec": np.full(g.shape, dec)})
    return {key: np.asarray(value) for key, value in DEFAULT_MODEL.ph.available_photo_systems["padova/GAIA__DR2"].default_error_model(frame).items()}


def coefficients_of_the_code():
    source = (pathlib.Path(__file__).resolve().parents[1] / "ananke" / "_default_error_model.py").read_text(encoding="utf-8")
    assignment = next(node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "coeffs")
    return ast.literal_eval(assignment.value), source


def test_the_readme_gives_the_coefficients_and_the_form_of_the_standard_deviations_of_the_default_model_that_the_code_has():
    section = errors_of_the_readme()
    coefficients, source = coefficients_of_the_code()
    assert "c[0] + c[1]*np.exp(prop/c[2])" in source and "$\\sigma(x) = c_0 + c_1 e^{x / c_2}$" in section
    rows = {}
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("| `") and len(cells) == 5:
            rows[cells[0]] = (cells[1], *map(float, cells[2:]))
    expected = {"`gaia__dr2_g`": "gmag", "`gaia__dr2_gbp` and `gaia__dr2_grp`": "bprpmag", 
                "`vr` (with $x = G_\\text{RVS}$)": "rv"}
    assert set(rows) == set(expected)
    for name, key in expected.items():
        assert rows[name][1:] == pytest.approx(coefficients[key], rel=1e-12), name
    assert [rows[name][0] for name in expected] == ["mag", "mag", "km/s"]
    # and a value of each is what the model gives, at a magnitude where it holds (the radial velocity with a magnitude G_RVS of its own)
    g = np.array([14.5])
    errors = default_model_errors(g)
    c = coefficients
    assert errors["gaia__dr2_g"] == pytest.approx(c["gmag"][0] + c["gmag"][1] * np.exp(g / c["gmag"][2]))
    assert errors["gaia__dr2_gbp"] == pytest.approx(c["bprpmag"][0] + c["bprpmag"][1] * np.exp(g / c["bprpmag"][2]))


def test_what_the_readme_says_of_the_shared_standard_deviations_and_the_floor_is_what_the_default_model_does():
    section = " ".join(errors_of_the_readme().split())
    errors = default_model_errors(np.array([12.0, 16.0, 19.0]))
    assert errors["gaia__dr2_gbp"].tolist() == errors["gaia__dr2_grp"].tolist()          # (the magnitudes share one standard deviation)
    at_sixty = default_model_errors(np.array([12.0, 16.0, 19.0]), dec=60.0)
    assert at_sixty["ra"] == pytest.approx(errors["ra"] / np.cos(np.radians(60.0)))      # (`ra` is divided by the cosine of the declination)
    assert at_sixty["dec"].tolist() == errors["dec"].tolist()                            # (and `dec` is not)
    assert "The standard deviations of `ra` and `dec`, in milliarcseconds in the tables, are converted to degrees, and that of `ra` is divided by the cosine of the declination of the star" in section
    assert "the `ra_error` of the catalogue of Gaia is that of $\\alpha \\cos\\delta$" in section
    assert "every standard deviation but those of the astrometry is the same function" in section       # (the others have the curve of the table)
    # the parallax and the declination are not of this form: they are the median uncertainties of Table B.1 of Lindegren et al., which the README gives
    raw = errors_of_the_readme()
    paragraph = raw[raw.index("**The astrometry.**"):].split("\n\n", 1)[0]
    assert "Table B.1" in paragraph and "interpolated linearly in its logarithm" in paragraph
    assert "(`parallax_error`, `ra_error`, `dec_error`, `pmra_error` and `pmdec_error`); that of `ra` is on the sky" in paragraph
    assert "`mura` includes the cosine of the declination, as the `pmra` of Gaia does" in paragraph
    assert "the parallax, the right ascension, the declination and the proper motions in right ascension and in declination of the sources" in paragraph
    table = {}
    for line in raw[raw.index("**The astrometry.**"):].splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("| `") and len(cells) == 12:
            table[cells[0]] = (cells[1], [float(cell) for cell in cells[2:]])
    assert table == {"`pi`": ("mas", DEFAULT_MODEL._B1_PARALLAX.tolist()), "`ra`": ("mas", DEFAULT_MODEL._B1_ALPHA.tolist()),
                     "`dec`": ("mas", DEFAULT_MODEL._B1_DELTA.tolist()), "`mura`": ("mas/yr", DEFAULT_MODEL._B1_MU_ALPHA.tolist()),
                     "`mudec`": ("mas/yr", DEFAULT_MODEL._B1_MU_DELTA.tolist())}
    assert "| Property | Unit | $G \\le 12$ | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 |" in raw
    assert "`gaia__dr2_gbp` and `gaia__dr2_grp` share one standard deviation" in section
    # the floor: even for the brightest stars of the range the radial velocity has at least 0.11 km/s
    bright = default_model_errors(np.array([8.0]), teff=5000.0)["vr"]
    # (for G - G_RP = 0.8 the magnitude G_RVS is that of the relations of the release paper for the colors under 1.4)
    g, grp = 8.0, 8.0 - 0.8
    c = coefficients_of_the_code()[0]["rv"]
    grvs = grp + 0.042319 - 0.65124 * 0.8 + 1.0215 * 0.8 ** 2 - 1.3947 * 0.8 ** 3 + 0.53768 * 0.8 ** 4
    assert bright[0] == pytest.approx(np.hypot(c[0] + c[1] * np.exp(grvs / c[2]), 0.11), rel=1e-9)
    assert "0.11 km/s is added in quadrature" in section
    # the model reads G, G_RP and the temperature, and gives nan outside of its range
    assert "reads the magnitudes `gaia__dr2_g` and `gaia__dr2_grp`, the effective temperature `teff` and the declination `dec`" in section
    outside = default_model_errors(np.array([2.9, 21.1]))
    assert np.isnan(outside["gaia__dr2_g"]).all() and np.isnan(outside["pi"]).all()
    assert np.isnan(default_model_errors(np.array([12.0]), teff=3000.0)["vr"]).all()


def test_what_the_readme_says_of_what_a_model_is_and_what_the_step_makes_is_what_the_driver_does():
    section = " ".join(errors_of_the_readme().split())
    # the names of the columns that the step makes
    assert ErrorModelDriver._sigma_template("<property>") == "<property>_Sig" and "`<property>_Sig`" in section
    assert ErrorModelDriver._error_template("<property>") == "<property>_Err" and "`<property>_Err`" in section
    assert ErrorModelDriver._clean_template("<property>") == "<property>_Clean" and "`<property>_Clean`" in section
    assert "`<property>_Intrinsic + dmod + A_<property>`" in section and INTRINSIC("<property>") == "<property>_Intrinsic"
    # one draw for each star and for each property: two properties with the same standard deviation have independent errors
    df = catalogue(4000)
    run(df, {"g_Err", "r_Err"}, [constant_model(g=0.3, r=0.3)])
    assert not np.array_equal(df["g_Err"].to_numpy(), df["r_Err"].to_numpy())
    assert abs(np.corrcoef(df["g_Err"], df["r_Err"])[0, 1]) < 0.06
    # nothing is truncated: errors of both signs on a positive property (as a parallax can be negative)
    parallax = catalogue(4000)
    run(parallax, {"pi_Err"}, [constant_model(pi=1.0)])
    assert (parallax["pi"] < 0).any() and (parallax["pi_Clean"] > 0).all()
    # a standard deviation of nan makes the property nan, and the star stays
    nan = catalogue(6)
    run(nan, {"pi_Err"}, [lambda frame: {"pi": np.array([0.1, np.nan, 0.1, np.nan, 0.1, 0.1])}])
    assert nan.shape[0] == 6 and np.isnan(nan["pi"].to_numpy()).tolist() == [False, True, False, True, False, False]
    assert not np.isnan(nan["pi_Clean"].to_numpy()).any()
    # a property that the model does not cover has no error and none of the columns
    partial = catalogue(6)
    run(partial, {"g_Err"}, [constant_model(g=0.1)])
    assert not {"r_Sig", "r_Err", "mura_Sig", "mura_Err", "mura_Clean"} & set(partial.columns)
    # the properties that a model may cover are the magnitudes and the astrometric ones, and no other
    ananke = FakeAnanke(mags=("gaia__dr2_g",), astrometrics=("pi", "ra"))
    ErrorModelDriver(ananke, error_model={"pi": 0.1, "ra": 0.1, "gaia__dr2_g": 0.1})
    with pytest.raises(ValueError, match="wrong set of keys"):
        ErrorModelDriver(ananke, error_model={"glon": 0.1})
    for statement in ("A model can cover the magnitudes and the astrometric properties of the catalog (`ra`, `dec`, `pi`, `mura`, `mudec` and `vr`",
                      "A $\\sigma$ of nan says that the model does not hold for the star: its property is nan in the catalog, and the star stays in it",
                      "the last one counting for a property", "there is no covariance between them", "so a parallax can be negative",
                      "the Galactic columns `glon`, `glat`, `mul` and `mub` are made again from the equatorial ones"):
        assert statement in section, statement
    assert "(see \"Reproducibility\" above)" in section and "Reproducibility." in (pathlib.Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")


def test_the_readme_says_that_the_list_of_existing_models_will_receive_updates_and_has_only_the_model_of_gaia_dr2_in_it_as_the_code_does():
    section = " ".join(errors_of_the_readme().split())
    assert "the list will receive updates. For now, only the photometric system of Gaia DR2 is in it." in section
    systems = DEFAULT_MODEL.ph.available_photo_systems
    with_a_model = [f"{category}/{name}" for category, members in systems.items() for name, system in members.items()
                    if hasattr(system, "default_error_model")]
    assert with_a_model == ["padova/GAIA__DR2"]
    assert "In `py-ananke`, an error model is a function of the catalog" in section


def test_the_readme_shows_the_figure_of_the_error_model_with_a_caption_and_no_longer_says_that_a_fuller_description_is_coming():
    section = errors_of_the_readme()
    assert re.search(r"!\[[^\]]+\]\(docs/source/_static/error_model\.svg\)\n\n\*[^\n]+\*\n", section)
    assert "coming soon" not in section
    assert [heading for heading in re.findall(r"^\*\*([^*]+)\.\*\*", section, flags=re.M)] == [
        "The error model of `py-ananke`", "The columns of the step", "Existing models in `py-ananke`", "The astrometry", "Your own model"]
    # (a part of the post-processing reads on its own: it does not say that it is the last)
    assert "last of the post-processing" not in section and section.startswith("\n\nThe error step gives the stars")
