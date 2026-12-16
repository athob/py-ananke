#!/usr/bin/env python
#
# Author: Adrien CR Thob
# Copyright (C) 2022  Adrien CR Thob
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
Contains the Ananke class definition

Please note that this module is private. The Ananke class is
available in the main ``ananke`` namespace - use that instead.
"""
from typing import TYPE_CHECKING, Any, Optional, Union, Tuple, List, Dict, Iterable
from numpy.typing import NDArray
from galaxia_ananke.photometry.PhotoSystem import PhotoSystem
from warnings import warn
import numpy as np
import pandas as pd
from astropy import units, coordinates, table

import galaxia_ananke as Galaxia
import galaxia_ananke.photometry as Galaxia_photo

from . import utils
from .__metadata__ import *
from ._constants import *
from .Universe import Universe
from .Observer import Observer
from .KernelsDriver import KernelsDriver
from .ExtinctionDriver import ExtinctionDriver
from .ErrorModelDriver import ErrorModelDriver
from .IntegratedLightDriver import IntegratedLightDriver


__all__ = ['Ananke']


class Ananke:
    """
        Represents a single ananke pipeline.
    """
    _mass = Galaxia.Input._mass  # current mass in solar masses
    _massinit = Galaxia.Input._massinit  # initial mass in solar masses
    _pos = Galaxia.Input._pos  # position in kpc
    _vel = Galaxia.Input._vel  # velocity in km/s
    _age = Galaxia.Input._age  # log age in yr 
    _feh = Galaxia.Input._feh  # [Fe/H] in dex relative to solar
    # _alph = Galaxia.Input._alph  # [Mg/Fe]
    # _elem_list = Galaxia.Input._elem_list  # other abundances in the list as [X/H]
    _par_id = Galaxia.Input._parentid  # indices of parent particles in snapshot
    # _dform = Galaxia.Input._dform  # formation distance
    _kernels = KernelsDriver._kernels
    _log10NH = ExtinctionDriver._col_density
    _required_particles_keys = Galaxia.Input._required_keys_in_particles
    _optional_particles_keys = Galaxia.Input._optional_keys_in_particles
    _galaxia_particles_keys = _required_particles_keys.union(_optional_particles_keys)
    _photo_sys = "photo_sys"
    _run_keywords = ("input_dir", "k_factor", "surveyname")  # those of run that are given to the input and to the survey of Galaxia
    _def_obs_position = Observer._default_position
    _def_obs_velocity = Observer._default_velocity
    _def_uni_rshell = Universe._default_rshell
    _def_photo_sys = Galaxia.DEFAULT_PSYS
    _def_ngb = 64
    _def_cmd_mags = Galaxia.DEFAULT_CMD
    _intrinsic_mag_formatter = '{}_Intrinsic'
    _intrinsic_mag_template = _intrinsic_mag_formatter.format

    def __init__(self, particles: Dict[str, NDArray], name: str, ngb: int = _def_ngb, caching: bool = False, append_hash: Optional[bool] = None,
                 k_params: Dict[str, Any] = {}, e_params: Dict[str, Any] = {}, err_params: Dict[str, Any] = {}, il_params: Dict[str, Any] = {},
                 **kwargs: Any) -> None:
        """
            Parameters
            ----------
            particles : dict
                A dictionary of same-length arrays representing particles
                data of a stellar population - see notes for formatting

            name : str
                Name for the pipeline

            ngb : int
                Number of neighbours to use in kernel density estimation. Default to {_def_ngb}. It is also given to Galaxia,
                which records it as a fact of the kernels and does not use it.

            caching : bool
                Whether the work that is already done for the same input, in
                the same directory, is not done again: the files of the input
                are not written again if their hash is the one of the data,
                and the steps of the survey that a state file says are done
                are skipped. This is experimental, and a warning says so.
                Default to False.

            append_hash : bool
                Whether the names of the files of the input end with the first
                7 characters of the hash of the data, so that data that differ
                do not share their files. Default to True.

            verbose : bool
                Whether Galaxia and EnBiD print what they do. Default to what
                each of them does by default (True). It is also the default of
                the ``verbose`` of ``run``, which replaces it, as the ``caching``
                of ``run`` replaces that of the object. The ``verbose`` that is
                in ``k_params`` is the one of EnBiD, and wins for it. It is not
                given to a kernels estimator that is not the one of EnBiD.

            k_params : dict
                Parameters to configure the kernel sizes estimation. Use
                class method ``display_kernels_docs`` to find what parameters
                can be defined

            e_params : dict
                Parameters to configure the extinction pipeline. Use class
                method ``display_extinction_docs`` to find what parameters can
                be defined

            err_params : dict
                Parameters to configure the error model pipeline. Use class
                method ``display_errormodel_docs`` to find what parameters can
                be defined

            il_params : dict
                Parameters to configure the integrated light pipeline. Use
                class method ``display_integratedlight_docs`` to find what
                parameters can be defined

            observer : array-like shape (3,) or dict of array-like shape (3,)
                Coordinates for the observer in phase space. Position and
                velocity quantities must respectively be given in kpc and km/s.
                To only specify position, an array-like object of shape (3,) is
                enough. If specifying both position and velocity, please
                provide a dictionary containing both coordinates as array-like
                objects of shape (3,), respectively denoting the position and
                velocity coordinates with keys ``{_pos}`` and ``{_vel}``. The
                keywords rSun0, rSun1, rSun2, vSun0, vSun1 and vSun2 of Galaxia
                are not accepted: this keyword is how to give them.
                Position coordinates default to::
                
                    {_def_obs_position}
                
                and velocity coordinates default to::
                
                    {_def_obs_velocity}
            
            rshell : array-like shape (2,)
                Range in kpc of distances from the observer position of the
                particles that are to be considered. The keywords r_min and
                r_max of Galaxia are not accepted: this keyword is how to give
                them. Default to::
                
                    {_def_uni_rshell}

            photo_sys : string or list
                Name(s) of the photometric system(s) Galaxia should use to
                generate the survey. Default to ``{_def_photo_sys}``.
                Available photometric systems can be queried with the class
                method ``display_available_photometric_systems``.

            cmd_magnames : string or dict
                Names of the filters Galaxia should use for the color-magnitude
                diagram box selection.
                The input can be given as string in which case it must meet the
                following format::

                    "band1,band2-band3"
                
                where ``band1`` is the magnitude filter and ``(band2, band3)``
                are the filters that define the ``band2-band3`` color index.
                Alternatively, a dictionary can be passed with the following
                format::

                    dict('magnitude': band1,
                         'color_minuend': band2,
                         'color_subtrahend': band3)
                
                The filter names must correspond to filters that are part of
                the first chosen photometric system in photo_sys. Default to
                ``'{_def_cmd_mags}'``.
            {parameters_from_galaxia}
            
            Notes
            -----
            The keyword arguments of ``run`` that are not given a place above (``input_dir``, ``output_dir``, ``i_o_dir``,
            ``k_factor`` and ``surveyname``) and the parameters of the survey that ``run`` takes can be given here too: what
            is given here is the default of ``run``, and what is given to ``run`` wins, field by field (``i_o_dir`` is
            ``input_dir`` and ``output_dir`` together, at either place, and overrides both of them at that place).

            The input particles must include same-length arrays for every key
            of the list of keys return by property required_particles_keys.
            Particular attention should be given to arrays of keys ``'{_pos}'``
            and ``'{_vel}'`` that must be shaped as (Nx3) arrays of,
            respectively, position and velocity vectors. Use the class method
            ``make_dummy_particles_input`` to generate a dummy example of such
            input dictionary.
        """
        self.__particles: Dict[str, NDArray] = particles
        self.__name: str = name
        self.__ngb: int = ngb
        self._refuse_removed_keywords(kwargs)
        self.__universe_proxy: Universe = self._prepare_universe_proxy(kwargs)
        self.__photo_sys: str = kwargs.pop(self._photo_sys, Galaxia.DEFAULT_PSYS)
        self.__observer_proxy: Observer = self._prepare_observer_proxy(kwargs)
        self.verbose = kwargs.pop('verbose', None)
        kwargs = self._expand_i_o_dir(kwargs)
        self.__run_defaults: Dict[str, Any] = {key: kwargs.pop(key) for key in self._run_keywords if key in kwargs}
        self.__parameters: Dict[str, Any] = kwargs
        self.__kernelsdriver_proxy: KernelsDriver = self._prepare_kernelsdriver_proxy(k_params)
        self.__extinctiondriver_proxy: ExtinctionDriver = self._prepare_extinctiondriver_proxy(e_params)
        self.__errormodeldriver_proxy: ErrorModelDriver = self._prepare_errormodeldriver_proxy(err_params)
        self.__integratedlightdriver_proxy: IntegratedLightDriver = self._prepare_integratedlightdriver_proxy(il_params)
        self.__galaxia_input: Union[Galaxia.Input, None] = None
        self.__galaxia_survey: Union[Galaxia.Survey, None] = None
        self.__galaxia_output: Union[Galaxia.Output, None] = None
        self.caching: bool = caching
        self.append_hash = append_hash

    utils.format_docstring(__init__,
                           _def_obs_position=_def_obs_position,
                           _def_obs_velocity=_def_obs_velocity,
                           _def_uni_rshell=_def_uni_rshell,
                           _def_photo_sys=_def_photo_sys,
                           _def_ngb=_def_ngb,
                           parameters_from_galaxia = utils.extract_parameters_from_docstring(
                               Galaxia.Survey.make_survey.__doc__,
                               parameters=[
                                   'sampling_factor',
                                   'app_mag_lim_lo, app_mag_lim_hi, abs_mag_lim_lo, abs_mag_lim_hi, color_lim_lo, color_lim_hi'
                                ]).replace("\n", "\n            "),
                           _def_cmd_mags=_def_cmd_mags,
                           _pos=_pos, _vel=_vel)

    @staticmethod
    def _expand_i_o_dir(kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Copy keyword arguments and replace i_o_dir by input_dir and output_dir, which it overrides.

        Parameters
        ----------
        kwargs : dict
            The keyword arguments given to the constructor or to the run.

        Returns
        -------
        expanded : dict
            A copy of ``kwargs`` where the value of ``i_o_dir``, if it was given, is that of ``input_dir`` and of ``output_dir``.
        """
        expanded = dict(kwargs)
        if 'i_o_dir' in expanded:  expanded['input_dir'] = expanded['output_dir'] = expanded.pop('i_o_dir')
        return expanded

    def _refuse_removed_keywords(self, kwargs: Dict[str, Any], when_running: bool = False) -> None:
        """
        Refuse the keywords of Galaxia for the shell and the observer, with what replaces them.

        Parameters
        ----------
        kwargs : dict
            The keyword arguments given to the constructor or to the run.
        when_running : bool
            Whether the keywords are those of the run: the message then says that they are not accepted by it, and that the
            shell and the observer are given when the Ananke object is made. Default to False.

        Raises
        ------
        TypeError
            If ``kwargs`` has r_min, r_max, rSun0, rSun1, rSun2, vSun0, vSun1 or vSun2; the message names each of them and the
            keyword that gives them.
        """
        # Galaxia has keywords of its own for the shell and for the observer, that would win in Galaxia over what the Ananke
        # object knows of them, and that were once the way to give them to Ananke: whatever the other keywords that are given,
        # they are refused, with what replaces them. The run refuses them too, before it does anything, as the shell and the
        # observer are those that the object was made with
        replacements = [
            (('r_min', 'r_max'), "the range of distances is given by the keyword rshell, as rshell=[r_min, r_max]"),
            (('rSun0', 'rSun1', 'rSun2'), "the position of the observer is given by the keyword observer, "
                                          "as observer=[x, y, z]"),
            (('vSun0', 'vSun1', 'vSun2'), f"the velocity of the observer is given by the keyword observer, as "
                                          f"observer={{'{self._pos}': [x, y, z], '{self._vel}': [vx, vy, vz]}}")]
        problems = []
        for names, replacement in replacements:
            given = [name for name in names if name in kwargs]
            if given:
                problems.append(f"The keyword{'s' if len(given) > 1 else ''} {', '.join(given)} "
                                f"{'are' if len(given) > 1 else 'is'} "
                                f"{'not accepted by run' if when_running else 'no longer accepted'}: {replacement}"
                                f"{', when the Ananke object is made' if when_running else ''}")
        if problems:
            raise TypeError('\n'.join(problems))

    def _prepare_universe_proxy(self, kwargs: Dict[str, Any]) -> Universe:
        """
        Make the Universe object of the pipeline from the keyword ``rshell``.

        Parameters
        ----------
        kwargs : dict
            The keyword arguments given to the constructor; ``rshell`` is removed from it.

        Returns
        -------
        universe : Universe
            The Universe object, with the default for a range of distances that is not given.
        """
        _rshell = kwargs.pop('rshell', None)
        return Universe(self, np.array([np.nan, np.nan]) if _rshell is None else _rshell)

    def _prepare_observer_proxy(self, kwargs: Dict[str, Any]) -> Observer:
        """
        Make the Observer object of the pipeline from the keyword ``observer``.

        Parameters
        ----------
        kwargs : dict
            The keyword arguments given to the constructor; ``observer`` is removed from it. It is the position of the observer
            if it is not a dictionary.

        Returns
        -------
        observer : Observer
            The Observer object, with the default for the coordinates that are not given.

        Raises
        ------
        ValueError
            If the dictionary of the observer has the keys 'pos' or 'vel', which are no longer accepted.
        """
        _obs = kwargs.pop('observer', None)
        if not isinstance(_obs, dict):
            _obs = {self._pos: _obs}
        removed = [f"'{key}' (use '{getattr(self, f'_{key}')}' instead)" for key in ['pos', 'vel'] if key in _obs]
        if removed:
            raise ValueError(f"The key{'s' if len(removed) > 1 else ''} {' and '.join(removed)} of the observer dictionary "
                             f"{'are' if len(removed) > 1 else 'is'} no longer accepted")
        return Observer(self, **_obs)

    def _prepare_kernelsdriver_proxy(self, k_params: Dict[str, Any]) -> KernelsDriver:
        """
        Make the KernelsDriver object of the pipeline.

        Parameters
        ----------
        k_params : dict
            The parameters that configure the kernel sizes estimation, as the keyword arguments of the KernelsDriver.

        Returns
        -------
        driver : KernelsDriver
            The KernelsDriver object of this pipeline.
        """
        return KernelsDriver(self, **k_params)

    def _prepare_extinctiondriver_proxy(self, e_params: Dict[str, Any]) -> ExtinctionDriver:
        """
        Make the ExtinctionDriver object of the pipeline.

        Parameters
        ----------
        e_params : dict
            The parameters that configure the extinction pipeline, as the keyword arguments of the ExtinctionDriver.

        Returns
        -------
        driver : ExtinctionDriver
            The ExtinctionDriver object of this pipeline.
        """
        return ExtinctionDriver(self, **e_params)

    def _prepare_errormodeldriver_proxy(self, err_params: Dict[str, Any]) -> ErrorModelDriver:
        """
        Make the ErrorModelDriver object of the pipeline.

        Parameters
        ----------
        err_params : dict
            The parameters that configure the error model pipeline, as the keyword arguments of the ErrorModelDriver.

        Returns
        -------
        driver : ErrorModelDriver
            The ErrorModelDriver object of this pipeline.
        """
        return ErrorModelDriver(self, **err_params)

    def _prepare_integratedlightdriver_proxy(self, il_params: Dict[str, Any]) -> IntegratedLightDriver:
        """
        Make the IntegratedLightDriver object of the pipeline.

        Parameters
        ----------
        il_params : dict
            The parameters that configure the integrated light pipeline, as the keyword arguments of the IntegratedLightDriver.

        Returns
        -------
        driver : IntegratedLightDriver
            The IntegratedLightDriver object of this pipeline.
        """
        return IntegratedLightDriver(self, **il_params)

    def _prepare_galaxia_input(self, **kwargs: Any) -> Galaxia.Input:
        """
        Make the input of Galaxia, once: the next calls return the one that was made.

        Parameters
        ----------
        **kwargs
            Keyword arguments of the input of Galaxia that are given to it after the name, the number of neighbours, the
            caching and the append_hash of the pipeline (append_hash is only given when it is not None): input_dir and
            k_factor.

        Returns
        -------
        input : Galaxia.Input
            The input of Galaxia, made of the particles and the kernel sizes of the pipeline.
        """
        input_kwargs = {'name': self.name, 'ngb': self.ngb, 'caching': self.caching}
        if self.append_hash is not None:  input_kwargs['append_hash'] = self.append_hash
        input_kwargs = {**input_kwargs, **kwargs}  # input_dir, k_factor
        if self.__galaxia_input is None:
            self.__galaxia_input = Galaxia.Input(self._galaxia_particles, self._galaxia_kernels, **input_kwargs)
        return self.__galaxia_input

    def _prepare_galaxia_survey(self, input: Galaxia.Input, **kwargs: Any) -> Galaxia.Survey:
        """
        Make the survey of Galaxia, once: the next calls return the one that was made.

        Parameters
        ----------
        input : Galaxia.Input
            The input of Galaxia that the survey is made from.
        **kwargs
            Keyword arguments of the survey of Galaxia that are given to it after the photometric systems of the pipeline:
            surveyname.

        Returns
        -------
        survey : Galaxia.Survey
            The survey of Galaxia.
        """
        survey_kwargs = {'photo_sys': self.photo_sys, **kwargs}  # surveyname
        if self.__galaxia_survey is None:
            self.__galaxia_survey = Galaxia.Survey(input, **survey_kwargs)
        return self.__galaxia_survey

    def _run_galaxia(self, **kwargs: Any) -> Galaxia.Output:
        """
            Method to generate the survey out of the pipeline particles
            
            Parameters
            ----------
            input_dir, output_dir : string
                Optional arguments to specify paths for the directories where
                ananke should generate input and output data.
                
            k_factor : float
                Scaling factor applied to the kernels lengths to adjust all
                the kernels sizes uniformly. Lower values reduces the kernels
                extents, while higher values increases them.
                Default to 1 (no adjustment).
                 
            surveyname : string
                Optional name Galaxia should use for the output files. Default
                to 'survey'.
            {parameters_from_galaxia}

            Returns
            -------
            output : :obj:`Galaxia.Output`
                Handler with utilities to utilize the output survey and its data.

            Notes
            -----
            {notes_from_galaxia_output}
            """
        given = {**self._run_defaults, **{k: kwargs.pop(k) for k in self._run_keywords if k in kwargs}}  # the run wins
        input: Galaxia.Input = self._prepare_galaxia_input(**{k: given[k] for k in ['input_dir', 'k_factor'] if k in given})
        survey: Galaxia.Survey = self._prepare_galaxia_survey(input, **{k: given[k] for k in ['surveyname'] if k in given})
        self.__galaxia_output = survey.make_survey(**{**self._galaxia_kwargs, **kwargs})  # the run wins
        return self._galaxia_output

    utils.format_docstring(_run_galaxia,
                           parameters_from_galaxia = utils.extract_parameters_from_docstring(
                               Galaxia.Survey.make_survey.__doc__,
                               ignore=[
                                   'fsample', 'sampling_factor', 'cmd_magnames', 'parfile', 'output_dir',
                                   'rSun0, rSun1, rSun2', 'vSun0, vSun1, vSun2', 'r_max, r_min',
                                   'app_mag_lim_lo, app_mag_lim_hi, abs_mag_lim_lo, abs_mag_lim_hi, color_lim_lo, color_lim_hi'
                                ]).replace("\n", "\n            "),
                           notes_from_galaxia_output = utils.extract_notes_from_docstring(
                               Galaxia.Output.__init__.__doc__).replace("\n", "\n            "))

    @classmethod
    def __pp_observed_mags(cls, df: utils.PDOrVaexDF, mag_names: Iterable[str], _dmod: str) -> None:
        """
        Turn the magnitudes of a catalogue from absolute to apparent, in place.

        The absolute magnitudes are kept in the columns of intrinsic magnitudes, and the distance modulus is added to the
        magnitudes. It is not added again to the magnitudes of a catalogue that already has it: the check is made on the row
        of the largest distance modulus.

        Parameters
        ----------
        df : pandas.DataFrame or vaex.DataFrame
            The catalogue, or a part of it.
        mag_names : iterable of str
            The names of the magnitude columns.
        _dmod : str
            The name of the column of the distance modulus.
        """
        for mag in mag_names:
            intrinsic_mag = cls._intrinsic_mag_template(mag)
            if intrinsic_mag not in df.columns:
                df[intrinsic_mag] = df[mag]
            if df.shape[0]:
                i_max_dmod = np.abs(df[_dmod] if isinstance(df, pd.DataFrame) else df[_dmod].to_pandas_series()).argmax()
                max_dmod = df[_dmod][i_max_dmod:i_max_dmod+1].to_numpy()[0]
                mag_at_max_dmod = df[mag][i_max_dmod:i_max_dmod+1].to_numpy()[0]
                int_mag_at_max_dmod = df[intrinsic_mag][i_max_dmod:i_max_dmod+1].to_numpy()[0]
                not_done = np.abs(int_mag_at_max_dmod + max_dmod - mag_at_max_dmod) > 2*np.abs(np.nextafter(int_mag_at_max_dmod, mag_at_max_dmod)-int_mag_at_max_dmod)
            else: 
                not_done = True
            if not_done:
                df[mag] += df[_dmod]

    def _pp_observed_mags(self, galaxia_output: Galaxia.Output) -> None:
        """
        Run the post-processing pipeline that replaces the absolute magnitudes of the output by the apparent ones.

        The header of the metadata of the output says that it was modified by this module.

        Parameters
        ----------
        galaxia_output : Galaxia.Output
            The output of Galaxia, which is changed and flushed.
        """
        pipeline_name = "observed_magnitudes"
        print(f"Running {pipeline_name} post-processing pipeline")
        mag_names = self.galaxia_catalogue_mag_names
        # (Galaxia takes a function of the attributes of the file as well as a value, which its hint does not say)
        update_metadata: Dict[str, Any] = {
            Galaxia.METADATA_HEADER_KEY:
            (
                lambda attrs:
                f"{attrs[Galaxia.METADATA_HEADER_KEY]}\n"
                f"Modified by Python module {NAME} v{__version__}, "
                f"software available at <{__url__}>."
            ),
        }
        galaxia_output.apply_post_process_pipeline_and_flush(self.__pp_observed_mags, mag_names, galaxia_output._dmod, flush_with_columns=mag_names, update_metadata=update_metadata)

    def _pp_extinctions(self) -> None:
        """
        Run the extinction post-processing pipeline, if the particles have a column density or the extinction driver has a
        model of the Milky Way.
        """
        pipeline_name = "extinctions"
        print(f"Running {pipeline_name} post-processing pipeline")
        if self._extinctiondriver_proxy._col_density in self.particles or self._extinctiondriver_proxy.mw_model is not None:
            _ = self.extinctions

    def _pp_errors(self) -> None:
        """Run the error model post-processing pipeline, unless the error model driver is told to ignore the error model."""
        pipeline_name = "error_modeling"
        print(f"Running {pipeline_name} post-processing pipeline")
        if not self._errormodeldriver_proxy.ignore:
            _ = self.errors

    def run(self, caching: Optional[bool] = None, append_hash: Optional[bool] = None,
                  no_post_processing: Optional[bool] = False, **kwargs: Any) -> Galaxia.Output:
        """
            Method to run the pipeline

            The keyword arguments of this method for the input and the survey of
            Galaxia (all but ``no_post_processing``) can also be given to the
            constructor, as the defaults of this method: what is given here wins.
            The ``verbose`` that is given here is also given to EnBiD (unless the
            ``k_params`` of the constructor have one), and it replaces the one of
            the object, as ``caching`` does.
            
            Parameters
            ----------
            caching : bool
                Whether the work that is already done for the same input, in
                the same directory, is not done again: the files of the input
                are not written again if their hash is the one of the data,
                and the steps of the survey that a state file says are done
                are skipped. This is experimental, and a warning says so.
                Default to the caching given to the object at construction.

            append_hash : bool
                Whether the names of the files of the input end with the first
                7 characters of the hash of the data, so that data that differ
                do not share their files. Default to the append_hash given to
                the object at construction (True if it was not given any).

            input_dir, output_dir, i_o_dir : string
                Optional arguments to specify paths for the directories where
                ananke should generate input and output data. If the i_o_dir
                keyword argument is provided, it overrides any path given to
                the input_dir and output_dir keyword arguments. Default to what
                was given to the object at construction, and then to the
                directory that Galaxia has by default.

            no_post_processing : bool
                If True, ignore the post-processing pipeline following the
                galaxia_ananke run. This post-processing pipeline involves
                the replacement of absolute magnitude quantities by their
                apparent ones, followed by the extinction estimation pipeline
                and by the error model application. Default to False.
            {parameters_from_run_galaxia}

            Returns
            -------
            galaxia_output : :obj:`Galaxia.Output`
                Handler with utilities to utilize the output survey and its
                data.
            
            Notes
            -----
            The shell and the observer of the survey are those that the Ananke
            object was made with: the keywords r_min, r_max, rSun0, rSun1,
            rSun2, vSun0, vSun1 and vSun2 of Galaxia are not accepted by this
            method.

            {notes_from_run_galaxia}

            Ananke complements this set of properties with those that its
            post-processing makes once Galaxia has made the stars, unless
            ``no_post_processing`` is True. The post-processing goes through
            three steps, in this order. A step does not redo what it finds
            already done, so that a step that stopped part of the way can be run
            again.

            * The observed magnitudes replace the absolute magnitudes of the
              bands by the apparent ones, by adding the distance modulus (key
              ``{_dmod}``). The absolute magnitudes are kept in the suffixed
              ``{_Intrinsic}`` keys.
            * The extinction, if the particles have a column density (key
              ``{log10_NH}``) or the extinction driver has a 'mw_model', adds
              the extinction of each band to its magnitude, and stores it in the
              prefixed ``{A_}`` keys. It also adds 3 properties: the
              line-of-sight hydrogen column density in {col_NH_unit} via key
              ``{col_NH}`` (not its logarithm: the key ``{log10_NH}`` is that of
              the particles), the reddening index via key ``{E_B_V}``, and the
              reference extinction (which extinction coefficients are based
              on) via key ``{A_0}``.
            * The error model, unless it is told to ignore, draws for each
              property that it covers an error from a gaussian, and adds it to
              the property. The standard deviations are stored in the suffixed
              ``{_Sig}`` keys and the errors that were actually drawn in the
              suffixed ``{_Err}`` keys. Because the error model generally also
              affects astrometry, these two suffixing rules also apply to the
              astrometric properties, whose values without the error are kept in
              the suffixed ``{_Clean}`` keys (a magnitude has none).

            As a result, the ``photosys_filtername``-formatted columns contain
            the apparent photometry, computed with addition of extinction and
            instrument error, and the magnitude of a band is the sum of four of
            the columns above: $m = M + μ + A + ε$, with the intrinsic magnitude
            $M$, the distance modulus $μ$, the extinction $A$ and the drawn
            error $ε$.

            .. figure:: /_static/magnitude_anatomy.svg
               :alt: The magnitude of a star in four stages, with what each step adds to it
               :target: https://raw.githubusercontent.com/athob/py-ananke/main/docs/source/_static/magnitude_anatomy.svg
               :width: 100%
               :class: dark-light

               The magnitude of a star in one band, with the numbers of a toy
               star: the absolute magnitude, the distance modulus, the
               extinction and the drawn error that the three steps add, each in
               its own column.
        """
        self._refuse_removed_keywords(kwargs, when_running=True)
        given_verbose = kwargs.pop('verbose', None)
        if given_verbose is not None:  self.verbose = given_verbose
        if caching is not None:  self.caching: bool = caching
        if append_hash is not None:  self.append_hash: bool = append_hash
        galaxia_output: Galaxia.Output = self._run_galaxia(**Ananke._expand_i_o_dir(kwargs))
        if not no_post_processing:
            galaxia_output.check_state_before_running(description="ananke_pp_observed_mags")(self._pp_observed_mags)(galaxia_output)
            galaxia_output.check_state_before_running(description="ananke_pp_extinctions", level=1)(self._pp_extinctions)()
            galaxia_output.check_state_before_running(description="ananke_pp_errors", level=1)(self._pp_errors)()
        return galaxia_output

    utils.format_docstring(run,
        parameters_from_run_galaxia = utils.extract_parameters_from_docstring(
            _run_galaxia.__doc__,
            ignore=['input_dir, output_dir']).replace("\n", "\n            "),  # ONE name: the parser reads that entry as one
        notes_from_run_galaxia = utils.extract_notes_from_docstring(
            _run_galaxia.__doc__).replace("\n", "\n            "),
        _dmod = Galaxia.Output._dmod,
        _Intrinsic = _intrinsic_mag_template(""),
        A_ = ExtinctionDriver._extinction_template(""),
        _Sig = ErrorModelDriver._sigma_template(""),
        _Err = ErrorModelDriver._error_template(""),
        _Clean = ErrorModelDriver._clean_template(""),
        log10 = "$log_{10}$",
        col_NH_unit = "$cm^{-2}$",
        col_NH = ExtinctionDriver._interp_col_dens,
        log10_NH = _log10NH,
        E_B_V = ExtinctionDriver._reddening,
        A_0 = ExtinctionDriver._extinction_0)

    @property
    def _kernelsdriver_proxy(self) -> KernelsDriver:
        """The KernelsDriver object of this pipeline."""
        return self.__kernelsdriver_proxy

    @property
    def _extinctiondriver_proxy(self) -> ExtinctionDriver:
        """The ExtinctionDriver object of this pipeline."""
        return self.__extinctiondriver_proxy

    @property
    def _errormodeldriver_proxy(self) -> ErrorModelDriver:
        """The ErrorModelDriver object of this pipeline."""
        return self.__errormodeldriver_proxy

    @property
    def _integratedlightdriver_proxy(self) -> IntegratedLightDriver:
        """The IntegratedLightDriver object of this pipeline."""
        return self.__integratedlightdriver_proxy

    @property
    def particles(self) -> Dict[str, NDArray]:
        """The dictionary of arrays that represent the particles, as given at construction."""
        return self.__particles

    @property
    def particle_masses(self) -> NDArray:
        """The current masses of the particles, in solar masses."""
        return self.particles[self._mass]

    @property
    def particle_initialmasses(self) -> NDArray:
        """The initial masses of the particles, in solar masses."""
        return self.particles[self._massinit]
    
    @property
    def particle_positions(self) -> NDArray:
        """The positions of the particles, as an array of shape (N, 3), in kpc."""
        return self.particles[self._pos]

    @property
    def particle_velocities(self) -> NDArray:
        """The velocities of the particles, as an array of shape (N, 3), in km/s."""
        return self.particles[self._vel]

    @property
    def particle_metallicities(self) -> NDArray:
        """The metallicities of the particles, as [Fe/H] in dex relative to solar."""
        return self.particles[self._feh]

    @property
    def particle_ages(self) -> NDArray:
        """The ages of the particles, as decimal logarithms of the age in years."""
        return self.particles[self._age]

    @property
    def particle_parentids(self) -> NDArray:
        """
        The indices of the parent particles of the particles in the snapshot, or the indices of the particles themselves if
        the particles do not have any.
        """
        return self.particles[self._par_id] if self._par_id in self.particles else np.arange(self.particle_initialmasses.shape[0])

    @property
    def name(self) -> str:
        """The name of the pipeline."""
        return self.__name

    @property
    def ngb(self) -> int:
        """The number of neighbours used in the kernel density estimation."""
        return self.__ngb

    @property
    def caching(self) -> bool:
        """Whether the caching mode is active (it is experimental, and setting it on warns)."""
        return self.__caching

    @caching.setter
    def caching(self, value: bool) -> None:
        if value:
            warn(f"You have requested caching mode, be aware this feature is currently experimental and may result in unintended behaviour.", UserWarning, stacklevel=2)
        self.__caching: bool = value
      
    @property
    def append_hash(self) -> Optional[bool]:
        """
        Whether the names of the files of the input end with a truncated hash of the data, or None if it is left to Galaxia
        (which does).
        """
        return self.__append_hash

    @append_hash.setter
    def append_hash(self, value: Optional[bool]) -> None:
        self.__append_hash: Optional[bool] = value

    @property
    def verbose(self) -> Optional[bool]:
        """
        Whether Galaxia and EnBiD print what they do, or None if it is left to each of them (which print). The ``verbose`` of
        the kernels driver of EnBiD wins for EnBiD.
        """
        return self.__verbose

    @verbose.setter
    def verbose(self, value: Optional[bool]) -> None:
        self.__verbose: Optional[bool] = value

    @property
    def universe(self) -> Universe:
        """
        The Universe object of this pipeline, which stores the range of distances of the particles that are considered.
        """
        return self.__universe_proxy

    @property
    def universe_rshell(self) -> NDArray:
        """
        The range of distances from the observer position of the particles that are considered, as an array of shape (2,),
        in kpc.
        """
        return self.universe.rshell

    @property
    def observer(self) -> Observer:
        """The Observer object of this pipeline, which stores the position and the velocity of the observer."""
        return self.__observer_proxy

    @property
    def observer_position(self) -> NDArray:
        """The position of the observer, as an array of shape (3,), in kpc."""
        return self.observer.position

    @property
    def observer_velocity(self) -> NDArray:
        """The velocity of the observer, as an array of shape (3,), in km/s."""
        return self.observer.velocity

    @property
    def particle_observed_positions(self) -> NDArray:
        """The positions of the particles relative to the observer, as an array of shape (N, 3), in kpc."""
        return self.particle_positions - self.observer_position

    @property
    def particle_observed_velocities(self) -> NDArray:
        """The velocities of the particles relative to the observer, as an array of shape (N, 3), in km/s."""
        return self.particle_velocities - self.observer_velocity

    @property
    def particle_observed_distances(self) -> NDArray:
        """The distances of the particles from the observer, in kpc."""
        return np.linalg.norm(self.particle_observed_positions, axis=1)

    @property
    def particle_input_kernels(self) -> NDArray:
        """The kernel sizes that Galaxia takes as input, as an array of shape (N, 2): in position and in velocity."""
        return self._galaxia_input.kernels
    
    @property
    def particle_input_position_kernels(self) -> NDArray:
        """The kernel sizes in position space that Galaxia takes as input."""
        return self.particle_input_kernels.T[0]
    
    @property
    def particle_input_velocity_kernels(self) -> NDArray:
        """The kernel sizes in velocity space that Galaxia takes as input."""
        return self.particle_input_kernels.T[1]
    
    @property
    def particle_nearest_observed_distances(self) -> NDArray:
        """
        The distances from the observer of the nearest point of the kernel of each particle, in kpc: the distance of the
        particle minus its kernel size in position, not below 0.01 kpc.
        """
        return np.clip(self.particle_observed_distances - self.particle_input_position_kernels, 0.01, np.inf)
    
    @property
    def particle_nearest_observed_distmod(self) -> NDArray:
        """The distance moduli, in magnitudes, of the nearest observed distances of the particles."""
        return coordinates.Distance(self.particle_nearest_observed_distances*units.kpc).distmod.value

    @property
    def extinctions(self) -> Any:  # TODO figure out output typing
        """The extinctions of the particles, as computed by the ExtinctionDriver object."""
        return self._extinctiondriver_proxy.extinctions

    @property
    def errors(self) -> Any:  # TODO figure out output typing
        """The errors of the particles, as computed by the ErrorModelDriver object."""
        return self._errormodeldriver_proxy.errors

    @property
    def residuals(self) -> table.QTable:
        """The residual photometry of the particles, as computed by the IntegratedLightDriver object (experimental)."""
        return self._integratedlightdriver_proxy.particle_residual_photometry

    @property
    def parameters(self) -> Dict[str, Any]:
        """The additional keyword arguments that the survey of Galaxia is given, as the defaults of the run."""
        return self.__parameters

    @property
    def _run_defaults(self) -> Dict[str, Any]:
        """The keyword arguments of the run for the input and the survey of Galaxia that were given to the constructor."""
        return self.__run_defaults

    @property
    def photo_sys(self) -> str:
        """The name or the names of the photometric systems that Galaxia uses to generate the survey."""
        return self.__photo_sys

    @property
    def galaxia_photosystems(self) -> List[PhotoSystem]:  # TODO race condition with the implementation in extinction using the following 3 properties, requires rethinking Galaxia, maybe with the future photometryspecs implementation: ultimate goal is to get isochrones from a Galaxia object without explicitely calling Galaxia class methods
        """The photometric systems of Galaxia that are selected by photo_sys, as a list of PhotoSystem objects."""
        return Galaxia.Survey.prepare_photosystems(self.photo_sys)
   
    @property
    def galaxia_catalogue_mag_names(self) -> Tuple[str, ...]:
        """The names of the magnitude columns of the catalogue of Galaxia, for the selected photometric systems."""
        return Galaxia.Output._compile_export_mag_names(self.galaxia_photosystems)

    @property
    def intrinsic_catalogue_mag_names(self) -> Tuple[str, ...]:
        """
        The names of the columns of intrinsic magnitudes, which are those of the magnitude columns with the suffix of the
        intrinsic ones.
        """
        return tuple(map(self._intrinsic_mag_template, self.galaxia_catalogue_mag_names))

    @property
    def galaxia_catalogue_mag_and_astrometrics(self) -> Tuple[str, ...]:
        """
        The names of the magnitude columns of the catalogue of Galaxia followed by those of its astrometric columns:
        parallax, celestial coordinates, proper motions and radial velocity.
        """
        return self.galaxia_catalogue_mag_names + (Galaxia.Output._pi,) + Galaxia.Output._cel + Galaxia.Output._mu + (Galaxia.Output._vr,)

    @property
    def galaxia_catalogue_keys(self) -> Tuple[str, ...]:
        """The names of all the columns of the catalogue of Galaxia, for the selected photometric systems."""
        return Galaxia.Output._make_catalogue_keys(self.galaxia_photosystems)

    @property
    def photosystems_zeropoints(self) -> units.Quantity:
        """The zeropoints of the filters of the selected photometric systems, as one quantity array."""
        return np.hstack([ps.zeropoints for ps in self.galaxia_photosystems])

    @property
    def photosystems_zeropoints_dict(self) -> Dict[str, units.Quantity]:
        """The zeropoints of the filters of the selected photometric systems, by name of the magnitude column."""
        return dict(zip(self.galaxia_catalogue_mag_names, self.photosystems_zeropoints))

    @property
    def _galaxia_kwargs(self) -> Dict[str, Any]:
        """
        The keyword arguments that the survey of Galaxia is made with: the limits of the range of distances, the coordinates
        of the observer and the additional parameters.
        """
        verbose = {} if self.verbose is None else {'verbose': self.verbose}
        return {**self.universe.to_galaxia_kwargs, **self.observer.to_galaxia_kwargs, **self.parameters, **verbose}

    @property
    def _galaxia_particles(self) -> Dict[str, NDArray]:
        """The entries of the particles dictionary that Galaxia takes as input."""
        return {key: self.particles[key] for key in self._galaxia_particles_keys if key in self.particles}

    @property
    def _galaxia_kernels(self) -> NDArray:
        """The kernel sizes that Galaxia takes as input, as computed or given to the KernelsDriver object."""
        return self._kernelsdriver_proxy.kernels

    @property
    def _galaxia_output(self) -> Galaxia.Output:
        """The output of Galaxia that the run made; accessing it before the run raises a RuntimeError."""
        if self.__galaxia_output is None:
            raise RuntimeError("You must use the `run` method before accessing the catalogue")
        else:
            return self.__galaxia_output

    @property
    def _galaxia_survey(self) -> Galaxia.Survey:
        """The survey of Galaxia that the run made."""
        return self._galaxia_output.survey

    @property
    def _galaxia_input(self) -> Galaxia.Input:
        """The input of Galaxia that the run was made with."""
        return self._galaxia_survey.input

    @classmethod
    def make_dummy_dictionary_description(cls) -> str:
        """
        Describe the dictionary of the input particles of Ananke.

        Returns
        -------
        description : str
            The description of the dictionary of particles of Galaxia, completed with the current mass that Ananke needs to
            compute the kernel sizes, and with the kernel sizes that can be given in place of them.
        """
        description = """{particles_dictionary_description}
            Ananke compute the phase space densities that are used to
            determine particle kernel lengths, and requires for that the
            particle current stellar mass:
            {current_mass_properties}
            
            but the dictionary can also alternatively receive pre-computed
            kernels with the following entries:
            {kernel_properties}
        """.format(particles_dictionary_description=Galaxia.Input.particles_dictionary_description,
                   current_mass_properties=''.join(
                       [f"\n            * {desc} via key ``{str(key)}``"
                        for key, desc in [Galaxia.Input._masscurrent_prop]]),
                   kernel_properties=''.join(
                       [f"\n            * {desc} via key ``{str(key)}``"
                        for key, desc in [(KernelsDriver._kernels, Galaxia.Input._kernels_prop[1])]]))
        return description

    @classmethod
    def make_dummy_particles_input(cls, n_parts: int = 10**5, with_kernels: bool = False) -> Dict[str, NDArray]:
        """
            Generate an example dummy input particles dictionary for Ananke
            made of randomly generated arrays.

            Parameters
            ----------
            n_parts : int
                Number of particles the example include. Default to 10**5.
            
            with_kernels : bool
                Flag to include dummy kernels estimates in the returned
                dictionary. Default to False

            Returns
            -------
            p : dict
                Dummy example input particles dictionary for Ananke.
            
            Notes
            -----
            {dummy_dictionary_description}
        """
        p = Galaxia.make_dummy_particles_input(n_parts)
        p[cls._log10NH] = 22 + 0.2*np.random.randn(n_parts)
        if with_kernels:
            p[cls._kernels] = Galaxia.make_dummy_kernels_input(n_parts)
        else:
            p[cls._mass] = np.clip(0.7 + 0.05*np.random.randn(n_parts), 0, 1)*p[cls._massinit]
        return p

    # (the hint is a string and not the class: to send the post-processing to a pool of processes, dill pickles the class Ananke
    # with the hints of its methods, and it cannot pickle Galaxia_photo.Photometry, which refers to itself: the run then waited
    # for ever, and a test pickles what the pool is sent)
    @classmethod
    def display_available_photometric_systems(cls) -> "Galaxia_photo.Photometry":
        """
            Return a nested dictionary of all photometric systems that are
            available in Galaxia.

            Returns
            -------
            available_photo_systems : dict
                Dictionary of dictionaries of Isochrone objects.
        """
        return Galaxia_photo.available_photo_systems

    @classmethod
    def display_kernels_docs(cls) -> None:
        """
            Print the KernelsDriver constructor docstring
        """
        print(KernelsDriver.__init__.__doc__)

    @classmethod
    def display_EnBiD_docs(cls) -> None:
        """
            Print the EnBiD.run_enbid method docstring
        """
        KernelsDriver.display_EnBiD_docs()

    @classmethod
    def display_extinction_docs(cls) -> None:
        """
            Print the ExtinctionDriver constructor docstring
        """
        print(ExtinctionDriver.__init__.__doc__)

    @classmethod
    def display_errormodel_docs(cls) -> None:
        """
            Print the ErrorModelDriver constructor docstring
        """
        print(ErrorModelDriver.__init__.__doc__)

    @classmethod
    def display_integratedlight_docs(cls) -> None:
        """
            Print the IntegratedLightDriver constructor docstring
        """
        print(IntegratedLightDriver.__init__.__doc__)

    @classmethod
    def display_galaxia_makesurvey_docs(cls) -> None:
        """
            Print the Galaxia.Survey.make_survey method docstring
        """
        print(Galaxia.Survey.make_survey.__doc__)


utils.format_docstring(Ananke.make_dummy_particles_input,
                       dummy_dictionary_description=Ananke.make_dummy_dictionary_description())


if __name__ == '__main__':
    raise NotImplementedError()
