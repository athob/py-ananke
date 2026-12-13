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
Contains the ErrorModelDriver class definition

Please note that this module is private. The ErrorModelDriver class is
available in the main ``ananke`` namespace - use that instead.
"""
from __future__ import annotations
from typing import TYPE_CHECKING, Any, Union, Set, List, Dict, Callable, cast
from numpy.typing import NDArray
from warnings import warn
import os
from collections.abc import Iterable, Mapping
import numpy as np
import pandas as pd

from . import utils
from ._default_error_model import *
from ._constants import *

if TYPE_CHECKING:
    from .Ananke import Ananke
    import galaxia_ananke as Galaxia
    from galaxia_ananke.photometry.PhotoSystem import PhotoSystem

__all__ = ['ErrorModelDriver']


class ErrorModelDriver:
    """
        Proxy to the utilities for given error model driver parameters.
    """
    _sigma_formatter = '{}_Sig'
    _sigma_template = _sigma_formatter.format
    _error_formatter = '{}_Err'
    _error_template = _error_formatter.format
    _clean_formatter = '{}_Clean'
    _clean_template = _clean_formatter.format
    _extra_output_keys = ()

    def __init__(self, ananke: Ananke, **kwargs: Any) -> None:
        """
            Parameters
            ----------
            ananke : Ananke object
                The Ananke object that utilizes this ErrorModel object
                
            error_model : function [df --> dict(prop: coefficient)]
                Use to specify a model that returns error's standard deviations
                per property from characterisitics of the mock star given in a
                dataframe format. The function must return the standard deviations
                per property in a dictionary format with keys corresponding to
                the property names returned by Galaxia (use property
                galaxia_catalogue_mag_and_astrometrics of the Ananke object).
                By default, the class will query the chosen photometric system
                to check if it has a default model to use. If it doesn't find one
                it will fill the standard deviations with zeros, with a warning.
                A dictionary of the standard deviations per property (numbers, or
                arrays with one for each star) can be given instead, as well as a
                list of functions and dictionaries, whose results are merged, the
                last one for a property being used.

            ignore : bool
                Optional, if True the post-processing pipeline that follows a run
                does not apply the error model, which is then not checked either.
                Default to False.
        """
        self.__ananke: Ananke = ananke
        self.__parameters: Dict[str, Any] = kwargs
        if not self.ignore:
            self._test_error_model()
    
    def __getattr__(self, item: str) -> Any:
        """
        Give the attribute of the Ananke object that the driver serves, if its name starts with ``particle`` and the Ananke
        object has it (so that the driver reads the particles as the Ananke object has them), and else the attribute of the
        driver, which raises an ``AttributeError`` if it has none.

        Parameters
        ----------
        item : str
            The name of the attribute, which the driver does not have by itself.

        Returns
        -------
        value : Any
            The value of the attribute.
        """
        if (item in self.ananke.__dir__() and item.startswith('particle')):
            return getattr(self.ananke, item)
        else:
            return self.__getattribute__(item)

    @property
    def ananke(self) -> Ananke:
        """The Ananke object that this driver serves."""
        return self.__ananke

    @property
    def galaxia_output(self) -> Galaxia.Output:
        """The output of Galaxia of the Ananke object, whose catalogue the errors are applied to."""
        return self.ananke._galaxia_output

    @staticmethod
    def _expand_and_apply_error_model(df: utils.PDOrVaexDF, error_model: Any) -> Dict[str, Union[float, NDArray]]:
        """
        Give the standard deviation of the error of each property that the error model covers.

        Parameters
        ----------
        df : pandas.DataFrame or vaex.DataFrame
            The stars, which the functions of the error model read.
        error_model : callable or dict or list
            What gives the standard deviations, by the name of the property: a function of ``df``, or a dictionary of numbers
            or arrays with one value per star, or a list of them, whose results are merged, the last one for a property being
            used.

        Returns
        -------
        sigmas : dict
            The standard deviation of each property, a number or one value per star, by the name of the property.
        """
        # (a dictionary, that can be iterated, is one model, as a function is, and not a list of them)
        if not isinstance(error_model, Iterable) or isinstance(error_model, Mapping):
            error_model = [error_model]
        return {key: error for error_dict in [(err_model(df) if callable(err_model) else err_model) for err_model in error_model] for key,error in error_dict.items()}  # TODO adapt to dataframe type of output?

    def _test_error_model(self) -> None:
        """
        Check that the error model can be applied, and covers only the magnitudes and the astrometric properties of the
        catalogue of Galaxia, on a catalogue with a single star whose values are all nan.

        Raises
        ------
        KeyError
            If a function of the error model reads a column that the catalogue does not have.
        ValueError
            If the error model does not give exactly the properties that are asked of it.
        """
        dummy_df = utils.RecordingDataFrame([], columns = self.ananke.galaxia_catalogue_keys + self._extra_output_keys)  # TODO make use of dummy_df.record_of_all_used_keys
        dummy_df.loc[0] = np.nan
        try:
            dummy_err = self._expand_and_apply_error_model(dummy_df, self.error_model)
        except KeyError as KE:
            raise KE  # TODO make it more informative
        utils.compare_given_and_required(dummy_err.keys(), set(), self.ananke.galaxia_catalogue_mag_and_astrometrics, error_message="Given error model function returns wrong set of keys")
    
    @property
    def _sigma_keys(self) -> Set[str]:
        """The names of the columns of the standard deviation of each magnitude: its name followed by ``_Sig``."""
        return set(map(self._sigma_template, self.ananke.galaxia_catalogue_mag_names))

    @property
    def _error_keys(self) -> Set[str]:
        """The names of the columns of the error drawn for each magnitude: its name followed by ``_Err``."""
        return set(map(self._error_template, self.ananke.galaxia_catalogue_mag_names))

    @classmethod
    def __pp_pipeline(cls, df: utils.PDOrVaexDF, error_keys: Set[str],
                           error_model: List[Union[Callable[[utils.PDOrVaexDF],
                                                            Dict[str, NDArray]],
                                                   Dict[str, float]]], _dmod: str,
                           _intrinsic_mag_template: Callable[[str],str],
                           _extinction_template: Callable[[str],str]) -> None:
        """
        Apply the error model to a partition of the catalogue, in place: for each property that the model covers, add the
        column of its standard deviation (``_Sig``), the column of an error drawn from a gaussian of that standard deviation
        (``_Err``), and, for a property that is not a magnitude, a copy of its values without the error (``_Clean``), and add
        the drawn error to the property.

        A column that the partition already has is not made again, and neither is the error added to a property that already
        has it, as when a run that stopped is run again.

        Parameters
        ----------
        df : pandas.DataFrame or vaex.DataFrame
            The partition of the catalogue.
        error_keys : set of str
            The names of the columns of the drawn errors of the magnitudes. Nothing is done if the partition has them all.
        error_model : list of callable or dict
            What gives the standard deviations (see ``_expand_and_apply_error_model``).
        _dmod : str
            The name of the column of the distance modulus.
        _intrinsic_mag_template : callable
            What gives the name of the column of the intrinsic magnitude of a band from the name of its magnitude.
        _extinction_template : callable
            What gives the name of the column of the extinction of a band from the name of its magnitude.
        """
        if error_keys.difference(df.columns):
            for prop_name, error in cls._expand_and_apply_error_model(df, error_model).items():
                # pre-generate the keys to use for the standard error and its actual gaussian drawn error of property prop_name
                prop_sig_name, prop_err_name, prop_clean_name = cls._sigma_template(prop_name), cls._error_template(prop_name), cls._clean_template(prop_name)
                prop_intrinsic_name = _intrinsic_mag_template(prop_name)
                prop_extinction_name = _extinction_template(prop_name)
                prop_is_mag = prop_intrinsic_name in df.columns
                if prop_sig_name not in df.columns:
                    # assign the column of the standard error values for property prop_name in the final catalogue output 
                    df[prop_sig_name] = error
                if prop_err_name not in df.columns:
                    # assign the column of the actual gaussian drawn error values for property prop_name in the final catalogue output 
                    df[prop_err_name] = df[prop_sig_name].to_numpy()*np.random.randn(df.shape[0])
                if not prop_is_mag:
                    # (all the columns: a vaex frame has virtual ones that its columns do not have, a pandas frame has none)
                    if prop_clean_name not in getattr(df, 'column_names', df.columns):
                        df[prop_clean_name] = df[prop_name]
                # determine if drawn error has already been added to property (which takes a star that has an error: if
                # none has, because it is nan for all the stars, adding it gives the same property, that is nan)
                abs_err = np.abs(df[prop_err_name] if isinstance(df, pd.DataFrame) else df[prop_err_name].to_pandas_series())
                if df.shape[0] and abs_err.notna().any():
                    i_max_err = abs_err.argmax()
                    max_err = df[prop_err_name][i_max_err:i_max_err+1].to_numpy()[0]
                    prop_at_max_err = df[prop_name][i_max_err:i_max_err+1].to_numpy()[0]
                    clean_prop_at_max_err = (
                        (df[prop_intrinsic_name][i_max_err:i_max_err+1].to_numpy()
                        + df[_dmod][i_max_err:i_max_err+1].to_numpy()
                        + (df[prop_extinction_name][i_max_err:i_max_err+1].to_numpy()
                            if prop_extinction_name in df.columns else 0))
                        if prop_is_mag else
                        df[prop_clean_name][i_max_err:i_max_err+1].to_numpy()
                        )[0]
                    not_done = np.abs(clean_prop_at_max_err + max_err - prop_at_max_err) > 2*np.abs(np.nextafter(clean_prop_at_max_err, prop_at_max_err)-clean_prop_at_max_err)
                else: 
                    not_done = True
                if not_done:
                    # add the drawn error value to the existing quantity for property prop_name
                    df[prop_name] += df[prop_err_name]

    @property
    def errors(self) -> Any:  # TODO figure out output typing
        """
        The error drawn for each magnitude, as the columns of the output of Galaxia. Reading it applies the error model to
        the catalogue, in parallel, adds the errors to the properties, and has the output convert its coordinates from ICRS to
        galactic.
        """
        galaxia_output = self.galaxia_output
        error_keys = self._error_keys
        galaxia_output.apply_post_process_pipeline_and_flush(self.__pp_pipeline, error_keys, self.error_model,
                                                             self.galaxia_output._dmod, self.ananke._intrinsic_mag_template,
                                                             self.ananke._extinctiondriver_proxy._extinction_template,
                                                             flush_with_columns=tuple(self._error_prop_names))
        galaxia_output._pp_convert_icrs_to_galactic()
        # (the key of an output is what vaex takes, a list of keys as well as a key, which the hint of Galaxia does not say)
        return cast(Any, galaxia_output)[list(error_keys)]

    @property
    def _error_prop_names(self) -> Set[str]:
        """The names of the properties that the error model covers, found by applying it to a catalogue of a single star."""
        dummy_df = utils.RecordingDataFrame([], columns = self.ananke.galaxia_catalogue_keys + self._extra_output_keys)  # TODO make use of dummy_df.record_of_all_used_keys
        dummy_df.loc[0] = np.nan
        return set(self._expand_and_apply_error_model(dummy_df, self.error_model).keys())

    @property
    def parameters(self) -> Dict[str, Any]:
        """The keywords that the driver was given."""
        return self.__parameters
    
    @property
    def ignore(self) -> bool:
        """Whether the post-processing pipeline of a run leaves out the error model."""
        return self.parameters.get('ignore', False)
    
    @property
    def error_model(self) -> List[Union[Callable[[utils.PDOrVaexDF], Dict[str, NDArray]], Dict[str, float]]]:  # TODO design
        """
        What gives the standard deviations of the properties: the ones that the driver was given, or else, for each
        photometric system, its default model, or errors of zero with a warning if it has none.
        """
        return self.parameters.get('error_model', [getattr(psys, 'default_error_model', self.__missing_default_error_model_for_photosystem(psys)) for psys in self.ananke.galaxia_photosystems])
    
    @staticmethod
    def __missing_default_error_model_for_photosystem(photosystem: PhotoSystem) -> Callable[[utils.PDOrVaexDF], Dict[str, NDArray]]:
        """
        Make the error model for a photometric system that has no default one: it warns, and gives a standard deviation of
        zero for each magnitude of the system.

        Parameters
        ----------
        photosystem : galaxia_ananke.photometry.PhotoSystem.PhotoSystem
            The photometric system.

        Returns
        -------
        function : callable
            The function, which gives the zeros by the name of the magnitude, with one for each star of the dataframe that it
            is given.
        """
        maker = os.getpid()  # (the workers of the pipeline that are sent this function do not warn again: only the process that made it does)
        def __return_zero_error_and_warn(df: utils.PDOrVaexDF) -> Dict[str, NDArray]:
            with utils.warnings_only_in_process(maker):
                warn(f"Method default_error_model isn't defined for photometric system {photosystem.key}", UserWarning, stacklevel=2)
                return {mag: np.zeros(df.shape[0]) for mag in photosystem.to_export_keys}
        return __return_zero_error_and_warn


if __name__ == '__main__':
    raise NotImplementedError()
