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
Tests of Ananke, the object that represents one pipeline: what it keeps of what it is given, the properties through which the
rest of the package and the users read it, its post-processing of the catalogue, and how `run` hands everything to Galaxia.
Galaxia is where its names and its helpers come from, and they are used here as they are, but what a run of Galaxia does is not
tested: the input and the survey are replaced by objects that keep what they are given (the whole pipeline is run by
test_example_run.py).

What is deprecated is in test_ananke_deprecated.py.
"""
import contextlib
import importlib
import io
import warnings
from types import SimpleNamespace

import enbid_ananke
import numpy as np
import pandas as pd
import pytest
from astropy import units

from ..ananke.Ananke import Ananke
from ..ananke._constants import Q_DUST, TOTAL_TO_SELECTIVE
from ..ananke.ErrorModelDriver import ErrorModelDriver
from ..ananke.ExtinctionDriver import ExtinctionDriver
from ..ananke.IntegratedLightDriver import IntegratedLightDriver
from ..ananke.KernelsDriver import KernelsDriver
from ..ananke.Observer import Observer
from ..ananke.Universe import Universe

MODULE = importlib.import_module("..ananke.Ananke", __package__)                 # (the name of the class hides it in ananke)
Galaxia = MODULE.Galaxia


# -- the data of the tests --------------------------------------------------------------------------------

def make_ananke(n=40, with_kernels=True, **keywords):
    """An Ananke object for dummy particles, and these particles. It is given a shell, which a user is not obliged to give."""
    particles = Ananke.make_dummy_particles_input(n, with_kernels=with_kernels)
    keywords.setdefault("rshell", [0, 400])
    return Ananke(particles, "sim", **keywords), particles


TWO_SYSTEMS = ["padova/GAIA__DR2", "padova/2MASS+Spitzer+WISE"]


def make_ananke_of_two_systems(**keywords):
    """An Ananke object of two photometric systems. The second one has no default extinction coefficients nor error model,
    which both drivers say when they are made."""
    with pytest.warns(UserWarning) as warnings_given:
        made = make_ananke(photo_sys=TWO_SYSTEMS, **keywords)
    messages = [str(warning.message) for warning in warnings_given]
    assert any("default_extinction_coeff isn't defined for photometric system padova/2MASS" in message for message in messages)
    assert any("default_error_model isn't defined for photometric system padova/2MASS" in message for message in messages)
    return made


def values_of(quantities):
    """The numbers of an array of numbers or of quantities, or of a list of quantities."""
    if isinstance(quantities, (list, tuple)) and quantities and isinstance(quantities[0], units.Quantity):
        quantities = units.Quantity(quantities)
    return np.asarray(getattr(quantities, "value", quantities), dtype=float)


class FakeOutput:
    """The catalogue that a run gives, as far as `run` uses it: it keeps the states that were checked, and calls what it is
    given."""
    def __init__(self):
        self.states = []

    def check_state_before_running(self, description, level=0):
        def decorator(function):
            def wrapped(*args, **keywords):
                self.states.append((description, level))
                return function(*args, **keywords)
            return wrapped
        return decorator


def fake_galaxia(monkeypatch):
    """Replace the input and the survey of Galaxia by objects that keep what they are given, and a survey that gives a fake
    output."""
    record = SimpleNamespace(inputs=[], surveys=[], made=[], output=FakeOutput())

    class FakeInput:
        def __init__(self, particles, kernels, **keywords):
            record.inputs.append((particles, kernels, keywords))

    class FakeSurvey(Galaxia.Survey):
        """The real survey gives the photometric systems, through a classmethod, and keeps its input in a private attribute
        behind a property that cannot be set: this one keeps it in its own, and has a representation that does not read what
        it has not."""
        input = property(lambda self: self._fake_input)

        def __init__(self, input, **keywords):
            self._fake_input = input
            record.surveys.append((input, keywords))

        def __repr__(self):
            return "FakeSurvey"

        def make_survey(self, **keywords):
            record.made.append(keywords)
            return record.output

    monkeypatch.setattr(Galaxia, "Input", FakeInput)
    monkeypatch.setattr(Galaxia, "Survey", FakeSurvey)
    return record


def silence_post_processing(monkeypatch, ananke):
    """Replace the three steps of the post-processing of a run by ones that say that they ran."""
    steps = []
    monkeypatch.setattr(ananke, "_pp_observed_mags", lambda output: steps.append("observed_mags"))
    monkeypatch.setattr(ananke, "_pp_extinctions", lambda: steps.append("extinctions"))
    monkeypatch.setattr(ananke, "_pp_errors", lambda: steps.append("errors"))
    return steps


# -- what an Ananke object keeps -------------------------------------------------------------------------

def test_the_ananke_object_keeps_the_particles_the_name_and_the_number_of_neighbors():
    ananke, particles = make_ananke(ngb=32)
    assert ananke.particles is particles and ananke.name == "sim" and ananke.ngb == 32
    assert make_ananke()[0].ngb == 64


def test_the_parameters_that_are_not_those_of_the_pipeline_are_kept_for_galaxia():
    ananke, _ = make_ananke(sampling_factor=0.01, cmd_magnames="G,Gbp-Grp", photo_sys="padova/GAIA__DR2")
    assert ananke.parameters == {"sampling_factor": 0.01, "cmd_magnames": "G,Gbp-Grp"}
    assert ananke.photo_sys == "padova/GAIA__DR2"


def test_the_photometric_system_is_that_of_galaxia_by_default_and_the_one_that_is_given_otherwise():
    assert make_ananke()[0].photo_sys == Galaxia.DEFAULT_PSYS
    assert make_ananke_of_two_systems()[0].photo_sys == TWO_SYSTEMS


def test_the_proxies_are_the_drivers_and_the_universe_and_the_observer_that_know_their_ananke_object():
    ananke, _ = make_ananke()
    assert isinstance(ananke.universe, Universe) and isinstance(ananke.observer, Observer)
    assert isinstance(ananke._kernelsdriver_proxy, KernelsDriver)
    assert isinstance(ananke._extinctiondriver_proxy, ExtinctionDriver)
    assert isinstance(ananke._errormodeldriver_proxy, ErrorModelDriver)
    assert isinstance(ananke._integratedlightdriver_proxy, IntegratedLightDriver)
    for proxy in (ananke.universe, ananke.observer, ananke._kernelsdriver_proxy, ananke._extinctiondriver_proxy,
                  ananke._errormodeldriver_proxy, ananke._integratedlightdriver_proxy):
        assert proxy.ananke is ananke


def test_the_parameters_of_each_driver_are_given_to_it():
    ananke, _ = make_ananke(k_params={"foo": 1}, e_params={"q_dust": 1.0e22}, err_params={"ignore": True},
                            il_params={"bar": 2})
    assert ananke._kernelsdriver_proxy.parameters == {"foo": 1}
    assert ananke._extinctiondriver_proxy.q_dust == 1.0e22
    assert ananke._errormodeldriver_proxy.ignore is True
    assert ananke._integratedlightdriver_proxy.parameters == {"bar": 2}


def test_the_kernels_that_the_particles_have_are_the_kernels_of_the_pipeline():
    ananke, particles = make_ananke()
    assert ananke._galaxia_kernels is particles[Ananke._kernels]


def test_caching_and_the_hash_are_off_and_unset_by_default_and_are_kept_when_given():
    ananke, _ = make_ananke()
    assert ananke.caching is False and ananke.append_hash is None
    with pytest.warns(UserWarning, match="caching mode"):
        cached, _ = make_ananke(caching=True, append_hash=False)
    assert cached.caching is True and cached.append_hash is False


def test_the_names_of_the_particles_are_those_of_galaxia_and_the_names_that_the_pipeline_adds_are_its_own():
    assert Ananke._pos == Galaxia.Input._pos and Ananke._vel == Galaxia.Input._vel and Ananke._mass == Galaxia.Input._mass
    assert Ananke._required_particles_keys == Galaxia.Input._required_keys_in_particles
    assert Ananke._galaxia_particles_keys == (Galaxia.Input._required_keys_in_particles
                                              | Galaxia.Input._optional_keys_in_particles)
    assert Ananke._kernels == KernelsDriver._kernels and Ananke._log10NH == ExtinctionDriver._col_density
    assert Ananke._intrinsic_mag_template("g") == "g_Intrinsic"


# -- the particles --------------------------------------------------------------------------------------

def test_each_property_of_the_particles_is_the_array_that_has_its_key():
    ananke, particles = make_ananke(with_kernels=False)
    assert ananke.particle_masses is particles[Ananke._mass]
    assert ananke.particle_initialmasses is particles[Ananke._massinit]
    assert ananke.particle_positions is particles[Ananke._pos] and ananke.particle_velocities is particles[Ananke._vel]
    assert ananke.particle_metallicities is particles[Ananke._feh] and ananke.particle_ages is particles[Ananke._age]


def test_the_parent_of_a_particle_is_its_own_index_when_the_particles_do_not_say():
    ananke, particles = make_ananke(n=7)
    assert ananke.particle_parentids is particles[Ananke._par_id]
    del particles[Ananke._par_id]
    assert ananke.particle_parentids.tolist() == list(range(7))


def test_the_particles_that_galaxia_does_not_know_are_not_given_to_it():
    ananke, particles = make_ananke()
    particles["something_of_the_user"] = np.zeros(40)
    given = ananke._galaxia_particles
    assert set(given) <= Ananke._galaxia_particles_keys and "something_of_the_user" not in given
    assert Ananke._log10NH not in given and Ananke._kernels not in given and Ananke._pos in given
    assert all(given[key] is particles[key] for key in given)


# -- the universe and the observer ---------------------------------------------------------------------

def test_the_shell_is_the_one_that_is_given_and_the_universe_is_told_it():
    ananke, _ = make_ananke(rshell=[1, 300])
    assert ananke.universe_rshell.tolist() == [1, 300] and ananke.universe.rshell.tolist() == [1, 300]


def test_the_observer_is_where_galaxia_puts_it_by_default():
    ananke, _ = make_ananke()
    assert ananke.observer_position.tolist() == Ananke._def_obs_position.tolist()
    assert ananke.observer_velocity.tolist() == Ananke._def_obs_velocity.tolist()


@pytest.mark.parametrize("observer, position, velocity", [
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], None),
    (np.array([1.0, np.nan, 3.0]), [1.0, None, 3.0], None),
    ({Ananke._pos: [1.0, 2.0, 3.0]}, [1.0, 2.0, 3.0], None),
    ({Ananke._pos: [1.0, 2.0, 3.0], Ananke._vel: [4.0, 5.0, 6.0]}, [1.0, 2.0, 3.0], [4.0, 5.0, 6.0]),
], ids=["an array", "an array with a nan", "a position", "a position and a velocity"])
def test_the_observer_can_be_given_as_a_position_or_as_a_dictionary_of_a_position_and_a_velocity(observer, position, velocity):
    ananke, _ = make_ananke(observer=observer)
    default_position, default_velocity = Ananke._def_obs_position, Ananke._def_obs_velocity
    assert ananke.observer_position.tolist() == [d if p is None else p for p, d in zip(position, default_position)]
    assert ananke.observer_velocity.tolist() == (default_velocity.tolist() if velocity is None else velocity)


@pytest.mark.parametrize("keywords, said", [
    (dict(rshell=[1.0, 2.0, 3.0]), "rshell must be an array-like of shape \\(2,\\), got shape \\(3,\\)"),
    (dict(observer=[1.0, 2.0]), "position of the observer must be an array-like of shape \\(3,\\), got shape \\(2,\\)"),
    (dict(observer={Ananke._vel: [1.0, 2.0, 3.0, 4.0]}), "velocity of the observer must be an array-like of shape \\(3,\\)"),
], ids=["a shell of three limits", "a position of two coordinates", "a velocity of four coordinates"])
def test_a_shell_or_an_observer_of_the_wrong_shape_is_refused_when_the_object_is_made(keywords, said):
    with pytest.raises(ValueError, match=said):
        make_ananke(**keywords)


def test_the_particles_are_seen_from_the_observer():
    ananke, particles = make_ananke(observer={Ananke._pos: [1.0, 2.0, 3.0], Ananke._vel: [4.0, 5.0, 6.0]})
    assert ananke.particle_observed_positions == pytest.approx(particles[Ananke._pos] - [1.0, 2.0, 3.0], abs=1e-12)
    assert ananke.particle_observed_velocities == pytest.approx(particles[Ananke._vel] - [4.0, 5.0, 6.0], abs=1e-12)
    norms = np.linalg.norm(ananke.particle_observed_positions, axis=1)
    assert ananke.particle_observed_distances == pytest.approx(norms, abs=1e-12)
    assert ananke.particle_observed_distances.shape == (40,) and (ananke.particle_observed_distances >= 0.0).all()


# -- the kernels that the input has, and the distance to the nearest star ---------------------------------

def finished_run(ananke, kernels):
    """Give an Ananke object the output of a run that has the input with these kernels."""
    output = SimpleNamespace(survey=SimpleNamespace(input=SimpleNamespace(kernels=kernels)))
    ananke._Ananke__galaxia_output = output
    return output


def test_before_a_run_there_is_no_catalogue_and_after_it_the_survey_and_the_input_are_those_of_the_output():
    ananke, _ = make_ananke()
    with pytest.raises(RuntimeError, match="must use the `run` method"):
        ananke._galaxia_output
    output = finished_run(ananke, np.ones((40, 2)))
    assert ananke._galaxia_output is output and ananke._galaxia_survey is output.survey
    assert ananke._galaxia_input is output.survey.input


def test_the_kernels_of_the_input_are_the_kernels_of_the_positions_in_kpc_and_of_the_velocities_in_km_per_s():
    ananke, _ = make_ananke()
    kernels = np.random.default_rng(0).uniform(0.1, 2.0, (40, 2))
    finished_run(ananke, kernels)
    assert ananke.particle_input_kernels is kernels
    assert ananke.particle_input_position_kernels.tolist() == kernels[:, 0].tolist()
    assert ananke.particle_input_velocity_kernels.tolist() == kernels[:, 1].tolist()


def test_the_nearest_a_star_can_be_is_the_distance_of_its_particle_less_its_kernel_and_never_less_than_ten_pc():
    ananke, _ = make_ananke()
    observed = ananke.particle_observed_distances
    kernels = np.column_stack([observed - 0.5, np.ones(40)])               # kernels that put the nearest at 0.5 kpc...
    kernels[:5, 0] = observed[:5] + 3.0                                     # ... and for a few, inside the observer
    finished_run(ananke, kernels)
    nearest = ananke.particle_nearest_observed_distances
    assert nearest[5:] == pytest.approx(np.full(35, 0.5), abs=1e-9) and nearest[:5].tolist() == [0.01] * 5


def test_the_distance_modulus_of_the_nearest_a_star_can_be_is_that_of_that_distance():
    ananke, _ = make_ananke()
    finished_run(ananke, np.column_stack([np.full(40, 0.0), np.ones(40)]))
    nearest = ananke.particle_nearest_observed_distances
    expected = 5.0 * np.log10(nearest * 1000.0 / 10.0)                          # 5 log10 (d / 10 pc)
    assert values_of(ananke.particle_nearest_observed_distmod) == pytest.approx(expected, abs=1e-9)


# -- Galaxia's side: the photometric systems and the keys of the catalogue ---------------------------------

def test_the_photometric_systems_are_those_that_galaxia_prepares_for_the_name_or_the_names_that_are_given():
    one, _ = make_ananke(photo_sys="padova/GAIA__DR2")
    assert [system.key for system in one.galaxia_photosystems] == ["padova/GAIA__DR2"]
    two, _ = make_ananke_of_two_systems()
    assert [system.key for system in two.galaxia_photosystems] == TWO_SYSTEMS


def test_the_magnitudes_of_the_catalogue_are_those_of_its_systems_one_after_the_other():
    ananke, _ = make_ananke_of_two_systems()
    systems = ananke.galaxia_photosystems
    assert ananke.galaxia_catalogue_mag_names == tuple(systems[0].to_export_keys) + tuple(systems[1].to_export_keys)
    assert ananke.galaxia_catalogue_mag_names == Galaxia.Output._compile_export_mag_names(systems)


def test_the_intrinsic_magnitudes_have_the_names_of_the_magnitudes_with_the_suffix():
    ananke, _ = make_ananke()
    assert ananke.intrinsic_catalogue_mag_names == tuple(f"{mag}_Intrinsic" for mag in ananke.galaxia_catalogue_mag_names)


def test_the_magnitudes_and_the_astrometrics_are_the_magnitudes_the_parallax_the_position_the_proper_motion_and_the_velocity():
    ananke, _ = make_ananke()
    output = Galaxia.Output
    assert ananke.galaxia_catalogue_mag_and_astrometrics == (
        ananke.galaxia_catalogue_mag_names + (output._pi,) + output._cel + output._mu + (output._vr,))
    assert Galaxia.Output._pi in ananke.galaxia_catalogue_mag_and_astrometrics


def test_the_keys_of_the_catalogue_are_those_that_galaxia_makes_for_its_systems():
    ananke, _ = make_ananke()
    assert set(ananke.galaxia_catalogue_keys) == set(Galaxia.Output._make_catalogue_keys(ananke.galaxia_photosystems))
    assert set(ananke.galaxia_catalogue_mag_names) <= set(ananke.galaxia_catalogue_keys)


def test_the_zero_points_are_those_of_the_systems_one_after_the_other_and_by_the_name_of_their_magnitude():
    ananke, _ = make_ananke_of_two_systems()
    systems = ananke.galaxia_photosystems
    expected = np.concatenate([values_of(system.zeropoints) for system in systems])
    assert values_of(ananke.photosystems_zeropoints) == pytest.approx(expected, abs=1e-12)
    by_name = ananke.photosystems_zeropoints_dict
    assert list(by_name) == list(ananke.galaxia_catalogue_mag_names)
    assert values_of(list(by_name.values())) == pytest.approx(expected, abs=1e-12)


def test_what_is_given_to_the_survey_is_the_shell_the_observer_and_the_other_parameters():
    ananke, _ = make_ananke(rshell=[1, 300], observer={Ananke._pos: [1.0, 2.0, 3.0], Ananke._vel: [4.0, 5.0, 6.0]},
                            sampling_factor=0.01)
    given = ananke._galaxia_kwargs
    assert (given["r_min"], given["r_max"]) == (1, 300) and given["sampling_factor"] == 0.01
    assert [given[f"rSun{i}"] for i in range(3)] == [1.0, 2.0, 3.0]
    assert [given[f"vSun{i}"] for i in range(3)] == [4.0, 5.0, 6.0]
    assert set(given) == {"r_min", "r_max", "rSun0", "rSun1", "rSun2", "vSun0", "vSun1", "vSun2", "sampling_factor"}


# -- what a run makes of the catalogue, one step after the other ---------------------------------------------

PIPELINE = Ananke._Ananke__pp_observed_mags


def magnitudes_frame(n=6):
    rng = np.random.default_rng(0)
    return pd.DataFrame({"dmod": rng.uniform(10.0, 20.0, n), "g": rng.uniform(3.0, 6.0, n), "r": rng.uniform(3.0, 6.0, n)})


def test_the_magnitudes_become_the_observed_ones_and_the_intrinsic_ones_are_kept():
    df, original = magnitudes_frame(), magnitudes_frame()
    PIPELINE(df, ["g", "r"], "dmod")
    for mag in ("g", "r"):
        assert df[f"{mag}_Intrinsic"].tolist() == original[mag].tolist()
        assert df[mag].to_numpy() == pytest.approx((original[mag] + original["dmod"]).to_numpy(), abs=1e-12)


def test_the_distance_modulus_is_not_added_twice_to_a_magnitude():
    df = magnitudes_frame()
    PIPELINE(df, ["g", "r"], "dmod")
    once = df.copy()
    PIPELINE(df, ["g", "r"], "dmod")
    pd.testing.assert_frame_equal(df, once)


def test_a_magnitude_that_already_has_its_distance_modulus_is_left_when_the_next_one_does_not():
    df, original = magnitudes_frame(), magnitudes_frame()
    PIPELINE(df, ["g"], "dmod")                                                # a run that stopped after the first magnitude
    after_g = df.copy()
    PIPELINE(df, ["g", "r"], "dmod")
    assert df["g"].tolist() == after_g["g"].tolist()
    assert df["r"].to_numpy() == pytest.approx((original["r"] + original["dmod"]).to_numpy(), abs=1e-12)


def test_the_distance_modulus_is_added_to_a_magnitude_that_has_its_intrinsic_one_and_not_its_modulus():
    df, original = magnitudes_frame(), magnitudes_frame()
    df["g_Intrinsic"] = original["g"]
    PIPELINE(df, ["g"], "dmod")
    assert df["g"].to_numpy() == pytest.approx((original["g"] + original["dmod"]).to_numpy(), abs=1e-12)


def test_a_catalogue_without_stars_is_given_the_intrinsic_magnitudes_and_nothing_else():
    df = pd.DataFrame({"dmod": [], "g": []}, dtype=float)
    PIPELINE(df, ["g"], "dmod")
    assert df.shape[0] == 0 and "g_Intrinsic" in df.columns


def test_the_observed_magnitudes_step_gives_the_pipeline_the_magnitudes_and_a_line_to_the_header_of_the_catalogue():
    ananke, _ = make_ananke()
    calls = []
    output = SimpleNamespace(_dmod="dmod", apply_post_process_pipeline_and_flush=lambda *a, **k: calls.append((a, k)))
    with contextlib.redirect_stdout(io.StringIO()) as printed:
        ananke._pp_observed_mags(output)
    (args, keywords), = calls
    assert "observed_magnitudes" in printed.getvalue()
    assert args[0] == PIPELINE and args[1] == ananke.galaxia_catalogue_mag_names and args[2] == "dmod"
    assert keywords["flush_with_columns"] == ananke.galaxia_catalogue_mag_names
    header = keywords["update_metadata"][Galaxia.METADATA_HEADER_KEY]({Galaxia.METADATA_HEADER_KEY: "THE HEADER"})
    assert header == (f"THE HEADER\nModified by Python module {MODULE.NAME} v{MODULE.__version__}, "
                      f"software available at <{MODULE.__url__}>.")


@pytest.fixture
def driver_calls(monkeypatch):
    """Make the extinctions and the errors of the drivers say that they were asked for."""
    calls = []
    monkeypatch.setattr(ExtinctionDriver, "extinctions",
                        property(lambda self: calls.append("extinctions") or "the extinctions"))
    monkeypatch.setattr(ErrorModelDriver, "errors", property(lambda self: calls.append("errors") or "the errors"))
    return calls


def test_the_extinctions_step_makes_the_extinctions_when_the_particles_have_column_densities(driver_calls):
    ananke, _ = make_ananke()
    with contextlib.redirect_stdout(io.StringIO()) as printed:
        ananke._pp_extinctions()
    assert driver_calls == ["extinctions"] and "extinctions post-processing" in printed.getvalue()


def test_the_extinctions_step_makes_the_extinctions_for_a_map_of_the_milky_way_without_column_densities(driver_calls):
    ananke, particles = make_ananke(e_params={"mw_model": "Marshall2006"})
    del particles[Ananke._log10NH]
    with contextlib.redirect_stdout(io.StringIO()):
        ananke._pp_extinctions()
    assert driver_calls == ["extinctions"]


def test_the_extinctions_step_does_nothing_without_column_densities_or_a_map(driver_calls):
    ananke, particles = make_ananke()
    del particles[Ananke._log10NH]
    with contextlib.redirect_stdout(io.StringIO()):
        ananke._pp_extinctions()
    assert driver_calls == []


def test_the_errors_step_makes_the_errors_unless_they_are_ignored(driver_calls):
    with contextlib.redirect_stdout(io.StringIO()) as printed:
        make_ananke()[0]._pp_errors()
        assert driver_calls == ["errors"]
        make_ananke(err_params={"ignore": True})[0]._pp_errors()
    assert driver_calls == ["errors"] and "error_modeling" in printed.getvalue()


def test_the_extinctions_and_the_errors_and_the_residuals_are_those_of_the_drivers(driver_calls, monkeypatch):
    monkeypatch.setattr(IntegratedLightDriver, "particle_residual_photometry", property(lambda self: "the residuals"))
    ananke, _ = make_ananke()
    assert ananke.extinctions == "the extinctions" and ananke.errors == "the errors" and ananke.residuals == "the residuals"


# -- running the pipeline -----------------------------------------------------------------------------------

def test_a_run_gives_galaxia_the_particles_and_the_kernels_the_survey_and_what_remains_of_its_parameters(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, particles = make_ananke(observer={Ananke._pos: [1.0, 2.0, 3.0]}, sampling_factor=0.01)
    steps = silence_post_processing(monkeypatch, ananke)
    output = ananke.run(input_dir="/an/input", k_factor=2.0, surveyname="mysurvey", output_dir="/an/output", something=3)
    (given_particles, given_kernels, input_keywords), = record.inputs
    assert set(given_particles) == set(ananke._galaxia_particles) and given_kernels is particles[Ananke._kernels]
    assert all(given_particles[key] is particles[key] for key in given_particles)
    assert input_keywords == {"name": "sim", "ngb": 64, "caching": False, "input_dir": "/an/input", "k_factor": 2.0}
    (survey_input, survey_keywords), = record.surveys
    assert survey_keywords == {"photo_sys": Galaxia.DEFAULT_PSYS, "surveyname": "mysurvey"}
    (made,) = record.made
    assert made["output_dir"] == "/an/output" and made["something"] == 3 and made["sampling_factor"] == 0.01
    assert (made["r_min"], made["r_max"]) == (0, 400) and made["rSun0"] == 1.0
    assert "input_dir" not in made and "k_factor" not in made and "surveyname" not in made
    assert output is record.output and ananke._galaxia_output is output and steps == ["observed_mags", "extinctions", "errors"]


def test_the_directory_of_a_run_is_the_directory_of_its_input_and_of_its_output(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke()
    silence_post_processing(monkeypatch, ananke)
    ananke.run(i_o_dir="/the/directory")
    assert record.inputs[0][2]["input_dir"] == "/the/directory" and record.made[0]["output_dir"] == "/the/directory"
    ananke.run(i_o_dir="/other", input_dir="/ignored", output_dir="/ignored too")
    assert record.made[1]["output_dir"] == "/other"                                  # it overrides what the others say


def test_what_the_directory_the_factor_the_name_and_the_survey_parameters_are_when_they_are_given_to_the_constructor(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke(i_o_dir="/the/directory", k_factor=2.0, surveyname="mysurvey", sampling_factor=0.01, something=3)
    silence_post_processing(monkeypatch, ananke)
    assert ananke.parameters == {"sampling_factor": 0.01, "something": 3, "output_dir": "/the/directory"}
    ananke.run()
    assert record.inputs[0][2]["input_dir"] == "/the/directory" and record.inputs[0][2]["k_factor"] == 2.0
    assert record.surveys[0][1]["surveyname"] == "mysurvey"
    made, = record.made
    assert made["output_dir"] == "/the/directory" and made["sampling_factor"] == 0.01 and made["something"] == 3
    assert not {"i_o_dir", "input_dir", "k_factor", "surveyname"} & set(made)


def test_what_is_given_to_a_run_wins_over_what_is_given_to_the_constructor_whatever_the_keyword(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke(input_dir="/an/input", output_dir="/an/output", k_factor=2.0, surveyname="mysurvey",
                            sampling_factor=0.01, something=3)
    silence_post_processing(monkeypatch, ananke)
    ananke.run(input_dir="/other/input", output_dir="/other/output", k_factor=3.0, surveyname="other", sampling_factor=0.02)
    assert record.inputs[0][2]["input_dir"] == "/other/input" and record.inputs[0][2]["k_factor"] == 3.0
    assert record.surveys[0][1]["surveyname"] == "other"
    made, = record.made
    assert made["output_dir"] == "/other/output" and made["sampling_factor"] == 0.02 and made["something"] == 3


def test_what_is_not_given_to_a_run_is_what_the_constructor_was_given_field_by_field(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke(i_o_dir="/the/directory", k_factor=2.0)
    silence_post_processing(monkeypatch, ananke)
    ananke.run(output_dir="/an/output")                                   # the input directory stays the one of the constructor
    assert record.inputs[0][2]["input_dir"] == "/the/directory" and record.inputs[0][2]["k_factor"] == 2.0
    assert record.made[0]["output_dir"] == "/an/output"


def test_the_directory_that_i_o_dir_gives_overrides_the_input_and_output_directories_given_at_the_same_place(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke(i_o_dir="/the/directory", input_dir="/ignored", output_dir="/ignored too")
    silence_post_processing(monkeypatch, ananke)
    ananke.run()
    assert record.inputs[0][2]["input_dir"] == "/the/directory" and record.made[0]["output_dir"] == "/the/directory"
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke(input_dir="/an/input", output_dir="/an/output")
    silence_post_processing(monkeypatch, ananke)
    ananke.run(i_o_dir="/other")                                           # at the run, it overrides what the constructor says
    assert record.inputs[0][2]["input_dir"] == "/other" and record.made[0]["output_dir"] == "/other"


def test_the_verbose_of_the_constructor_is_the_default_of_the_run_and_is_given_to_the_survey_of_galaxia(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke(verbose=False, sampling_factor=0.01)
    silence_post_processing(monkeypatch, ananke)
    assert ananke.verbose is False and "verbose" not in ananke.parameters
    ananke.run()
    assert record.made[0]["verbose"] is False and record.made[0]["sampling_factor"] == 0.01


def test_the_verbose_of_a_run_wins_and_replaces_the_one_of_the_object_so_that_the_kernels_driver_gives_it_to_enbid(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke(verbose=False)
    silence_post_processing(monkeypatch, ananke)
    ananke.run(verbose=True)
    assert record.made[0]["verbose"] is True and ananke.verbose is True and ananke._kernelsdriver_proxy.verbose is True


def test_no_verbose_is_given_to_the_survey_unless_one_is_given_to_the_constructor_or_to_the_run(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke()
    silence_post_processing(monkeypatch, ananke)
    ananke.run()
    assert ananke.verbose is None and "verbose" not in record.made[0]
    ananke.run(verbose=None)                                               # None is the verbose that is not given
    assert ananke.verbose is None and "verbose" not in record.made[1]


def test_a_run_checks_the_state_before_each_step_of_the_post_processing_the_second_and_third_at_the_next_level(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke()
    silence_post_processing(monkeypatch, ananke)
    ananke.run()
    assert record.output.states == [("ananke_pp_observed_mags", 0), ("ananke_pp_extinctions", 1), ("ananke_pp_errors", 1)]


def test_a_run_without_post_processing_does_none_of_it(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke()
    steps = silence_post_processing(monkeypatch, ananke)
    ananke.run(no_post_processing=True)
    assert steps == [] and record.output.states == [] and len(record.made) == 1


def test_a_run_can_change_the_caching_and_the_hash_for_the_input_and_for_the_object(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke()
    silence_post_processing(monkeypatch, ananke)
    with pytest.warns(UserWarning, match="caching mode"):
        ananke.run(caching=True, append_hash=True)
    assert ananke.caching is True and ananke.append_hash is True
    assert record.inputs[0][2]["caching"] is True and record.inputs[0][2]["append_hash"] is True


def test_the_input_does_not_have_a_hash_unless_the_object_has_one(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke()
    silence_post_processing(monkeypatch, ananke)
    ananke.run()
    assert "append_hash" not in record.inputs[0][2]


def test_a_second_run_uses_the_input_and_the_survey_of_the_first_one(monkeypatch):
    record = fake_galaxia(monkeypatch)
    ananke, _ = make_ananke()
    silence_post_processing(monkeypatch, ananke)
    ananke.run()
    ananke.run()
    assert len(record.inputs) == 1 and len(record.surveys) == 1 and len(record.made) == 2


# -- the input that is made up --------------------------------------------------------------------------------

def test_dummy_particles_have_what_galaxia_requires_and_the_column_densities_of_the_extinction():
    particles = Ananke.make_dummy_particles_input(200)
    assert Ananke._required_particles_keys <= set(particles) and Ananke._log10NH in particles
    assert all(len(array) == 200 for array in particles.values())
    assert particles[Ananke._pos].shape == (200, 3) and abs(particles[Ananke._log10NH].mean() - 22.0) < 0.5


def test_the_dummy_column_densities_are_those_of_ordinary_sightlines_whose_extinction_never_gets_absurd(monkeypatch):
    # a column density that is 3 dex above 1e22 cm^-2 gives an extinction of 1e4 mag and more, which the extinction of the
    # Gaia DR2 system (cubic in it) turns into magnitudes that are astronomical: its colors overflow the radial velocity error
    monkeypatch.setattr(MODULE.Galaxia, "make_dummy_particles_input", lambda n_parts: {Ananke._massinit: np.ones(n_parts)})
    log10_nh = Ananke.make_dummy_particles_input(10 ** 5)[Ananke._log10NH]
    a_0 = TOTAL_TO_SELECTIVE * 10 ** log10_nh / Q_DUST
    assert abs(np.median(log10_nh) - 22.0) < 0.01 and a_0.min() > 0.05 and a_0.max() < 50


def test_dummy_particles_have_a_current_mass_that_is_less_than_the_initial_one_unless_they_have_kernels():
    without_kernels = Ananke.make_dummy_particles_input(200)
    assert Ananke._kernels not in without_kernels
    mass, initial_mass = without_kernels[Ananke._mass], without_kernels[Ananke._massinit]
    assert (mass <= initial_mass).all() and (mass >= 0).all()
    with_kernels = Ananke.make_dummy_particles_input(200, with_kernels=True)
    assert Ananke._mass not in with_kernels and with_kernels[Ananke._kernels].shape == (200, 2)


def test_dummy_particles_are_a_hundred_thousand_by_default():
    assert len(Ananke.make_dummy_particles_input()[Ananke._pos]) == 10 ** 5


def test_the_description_of_the_dummy_dictionary_says_which_keys_it_has():
    description = Ananke.make_dummy_dictionary_description()
    assert f"via key ``{Galaxia.Input._masscurrent_prop[0]}``" in description
    assert f"via key ``{Ananke._kernels}``" in description
    assert Galaxia.Input.particles_dictionary_description.strip()[:30] in description


# -- what the class says of itself ------------------------------------------------------------------------------

def printed_by(function):
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        function()
    return printed.getvalue()


def test_the_documentations_that_the_class_prints_are_those_of_what_they_are_about():
    assert printed_by(Ananke.display_kernels_docs) == f"{KernelsDriver.__init__.__doc__}\n"
    assert printed_by(Ananke.display_extinction_docs) == f"{ExtinctionDriver.__init__.__doc__}\n"
    assert printed_by(Ananke.display_errormodel_docs) == f"{ErrorModelDriver.__init__.__doc__}\n"
    assert printed_by(Ananke.display_integratedlight_docs) == f"{IntegratedLightDriver.__init__.__doc__}\n"
    assert printed_by(Ananke.display_galaxia_makesurvey_docs) == f"{Galaxia.Survey.make_survey.__doc__}\n"
    assert printed_by(Ananke.display_EnBiD_docs) == f"{enbid_ananke.run_enbid.__doc__}\n"


def test_the_photometric_systems_that_are_available_are_those_of_galaxia():
    assert Ananke.display_available_photometric_systems() is MODULE.Galaxia_photo.available_photo_systems


def test_what_the_pool_of_the_post_processing_is_sent_is_pickled_by_dill_without_a_warning():
    # Galaxia runs the post-processing in a pool of processes, to which dill sends the method with the class Ananke, whose hints
    # it pickles as well: a hint that dill cannot pickle (a class that refers to itself, such as that of the photometric systems)
    # is only a warning, and the workers then never receive the task, so that the run waits for them for ever
    dill = pytest.importorskip("dill")
    with warnings.catch_warnings():
        warnings.simplefilter("error", dill.PicklingWarning)
        pickled = dill.dumps(Ananke._Ananke__pp_observed_mags)
    assert dill.loads(pickled) is not None


def test_every_display_method_that_the_documentation_of_ananke_names_exists():
    import re
    named = set(re.findall(r"``(display_\w+_docs)``", Ananke.__init__.__doc__))
    assert named == {"display_kernels_docs", "display_extinction_docs", "display_errormodel_docs",
                     "display_integratedlight_docs"}
    for name in named:
        assert callable(getattr(Ananke, name)), name


def test_every_method_that_the_readme_tells_to_call_to_display_documentation_exists():
    import pathlib
    import re
    readme = (pathlib.Path(__file__).resolve().parents[2] / "README.md").read_text()
    named = set(re.findall(r"Ananke\.(display_\w+)\(\)", readme))
    assert "display_kernels_docs" in named                                    # (the section of the age windows says it)
    for name in named:
        assert callable(getattr(Ananke, name)), name


def test_the_documentation_of_run_declares_the_directories_once():
    """_run_galaxia declares "input_dir, output_dir" as one entry, whose name for the parser is that whole string, so
    ignore must hold that string for run to declare the two directories once, in its own entry with i_o_dir."""
    import re
    declared = re.findall(r"^ *([\w, ]+) : ", Ananke.run.__doc__, re.M)
    names = [name.strip() for entry in declared for name in entry.split(",")]
    for name in ("input_dir", "output_dir", "i_o_dir"):
        assert names.count(name) == 1, name


if __name__ == '__main__':
    pass
