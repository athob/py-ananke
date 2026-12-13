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
Contains the ExtinctionDriver class definition

Please note that this module is private. The ExtinctionDriver class is
available in the main ``ananke`` namespace - use that instead.
"""
from __future__ import annotations
from typing import TYPE_CHECKING, Any, Union, Tuple, Set, List, Dict, Callable, Optional, cast
from numpy.typing import ArrayLike, NDArray
from warnings import warn
import os
from functools import cached_property
from collections.abc import Iterable, Mapping
from numbers import Number
import numpy as np
import pandas as pd

from . import utils
from ._default_extinction_coeff import *
from ._constants import *

if TYPE_CHECKING:
    from astropy import table
    from .Ananke import Ananke
    import galaxia_ananke as Galaxia
    from galaxia_ananke.photometry.PhotoSystem import PhotoSystem

__all__ = ['ExtinctionDriver']


class ExtinctionDriver:
    """
        Proxy to the utilities for given extinction parameters.
    """
    _col_density = "log10_NH"  # log10 NH column densities between Observer position and particle
    _galaxia_pos = ['px', 'py', 'pz']
    _interp_col_dens = "col_NH" # _col_density
    _reddening = 'E(B-V)'
    _extinction_formatter = 'A_{}'
    _extinction_template = _extinction_formatter.format
    _extinction_0 = _extinction_template(0)
    _extra_output_keys = (_reddening, _extinction_0)

    def __init__(self, ananke: Ananke, **kwargs: Any) -> None:
        """
            Parameters
            ----------
            ananke : Ananke object
                The Ananke object that utilizes this ExtinctionDriver object
                
            q_dust : float
                Ratio of total neutral hydrogen column density to color excess
                or reddening N_H/E(B-V). Default to {Q_DUST}.
                The Notes show where it is in the chain from a column density to a magnitude.

            total_to_selective : float
                Optical total-to-selective extinction ratio between extinction and
                reddenning A_V/E(B-V). Default to {TOTAL_TO_SELECTIVE}.
                The Notes show where it is in the chain from a column density to a magnitude.

            mw_model : str
                Optional, can be used to request a specific MW extinction model.
                The only available model is "Marshall2006", future updates may
                expand model availability.
                The Notes show how the column density of a star is made from the lines of sight of its map.

            vizier_server : str
                Optional, used with an mw_model: the name of the VizieR mirror
                that its map is got from, such as "vizier.cfa.harvard.edu" (the
                mirrors are listed on https://vizier.cds.unistra.fr), the only
                one that is asked. By default the server that astroquery is
                configured to use is asked first (it can be chosen in the
                section [vizier] of the file ~/.astropy/config/astroquery.cfg),
                and if it does not answer or cannot give the map, the fastest
                mirror, with an astroquery that can find it (0.4.12 and later),
                and then those of the CDS, in turn. A warning says so for each
                server that could not give the map, and when the map is got
                from another server than the first, a warning says how to ask
                the one that worked first, with this keyword or the file.

            spherical_interpolation : bool
                Optional, can be used to request the interpolation to be done
                along spherical coordinates. Default is to keep interpolation
                in cartesian coordinates. Only applies to column densities
                given with the particles: the map of an mw_model is always
                interpolated along its own sightlines.
                The Notes show the mesh that is interpolated.
            
            no_extrapolation : bool
                Optional, forces the interpolator to not apply an extrapolation
                strategy. This will result in NaN extinctions out of the hull
                of the Delaunay interpolator, or for an mw_model, beyond the
                last distance of its sightlines and outside of its footprint.
                Default is to extrapolate.
                The Notes show where it applies, for the particles and for a map.
            
            extinction_coeff : function [df --> dict(band: coefficient)]
                Use to specify a function that returns extinction coefficients per
                band from characterisitics of the extinguished star given in a
                dataframe format. The function must return the coefficients per
                band in a dictionary format with keys corresponding to the band
                names returned by Galaxia (use property galaxia_catalogue_mag_names
                of the Ananke object). By default, the class will query the chosen
                photometric system to check if it has a default function to use.
                If it doesn't find one it will use the universal law of extinction
                of Wang and Chen (2019) at the effective wavelength of each band,
                and fill extinction with nan values for the bands that are outside
                of its range, from 0.3 to 3.33 micron, with a warning. A
                dictionary of the coefficients per band (numbers, or arrays
                with one for each star) can be given instead, as well as a
                list of functions and dictionaries, whose results are merged,
                the last one for a band being used.

            Notes
            -----
            The figures show what the parameters do to the column density of a star and to its extinction. The column density
            of a star, whether it comes from the particles or from a dust map, becomes its reddening E(B-V) when it is
            divided by ``q_dust``, and then its reference extinction ``{_extinction_0}`` when that is multiplied by
            ``total_to_selective``. The extinction of each band is ``{_extinction_0}`` multiplied by the coefficient of the
            band, which ``extinction_coeff`` gives, and it is added to the magnitude of the band.

            .. figure:: /_static/extinction_chain.svg
               :alt: From a column density to a magnitude, with the parameter that sets each step
               :target: https://raw.githubusercontent.com/athob/py-ananke/main/docs/source/_static/extinction_chain.svg
               :width: 100%
               :class: dark-light

               From a column density to a magnitude: what each step makes, and below it the parameter that sets it, with
               its default. The column density comes from your particles or from a dust map.

            Where the particles carry a column density (the key ``{_col_density}``), that of a star is interpolated from those
            of the particles. The particles of the shell of distances of the run, widened by 10% on each side, are the corners
            of a mesh of cells that fills the space between them (their Delaunay triangulation, made of triangles in two
            dimensions and of tetrahedra in three), together with the observer, who has no dust. The column density of a star
            is the average of the corners of its cell, each weighted by how close the star is to it. A star beyond the
            particles takes the value where its line of sight leaves the mesh, or nan with ``no_extrapolation``. With
            ``spherical_interpolation`` the mesh is made in distance, longitude and latitude from the observer, and not in
            cartesian coordinates.

            .. figure:: /_static/extinction_particles.svg
               :alt: The mesh of triangles of the particles and the observer, in two cases of the observer's place
               :target: https://raw.githubusercontent.com/athob/py-ananke/main/docs/source/_static/extinction_particles.svg
               :width: 100%
               :class: dark-light

               The mesh of the column densities of the particles, in two dimensions, with the observer among the particles
               (a survey of the inside of a galaxy) and far from them (a survey of a galaxy nearby). The corners are the
               observer, with no dust, and the particles. The star inside of the shaded triangle has the weighted average
               of its three corners, and the star beyond the particles has the value where its line of sight leaves the
               mesh.

            With ``mw_model`` the column densities come from a dust map, which gives them along lines of sight. The lines of
            sight are points on the sky, in longitude and latitude, whose Delaunay triangulation makes triangles of three of
            them. Along each line of sight the column density goes linearly from 0 at the observer through the bins of the
            map, and holds the value of its last bin beyond it. The column density of a star in a triangle is the average, at
            its distance, of those of the three lines of sight of its triangle, each weighted by how close the direction of
            the star is to it. A star in no triangle, outside of the map, has no dust. With ``no_extrapolation`` its column
            density is nan, as it is for a star beyond the last bin of the nearest of the three lines of sight of its
            triangle.

            .. figure:: /_static/extinction_sightlines.svg
               :alt: The triangles of the lines of sight of a dust map, and the column density along three of them
               :target: https://raw.githubusercontent.com/athob/py-ananke/main/docs/source/_static/extinction_sightlines.svg
               :width: 100%
               :class: dark-light

               The mesh of the lines of sight of a toy map. On the left, the sky: the star inside of a triangle has the
               weighted average of its three corners. On the right, the column density along the three lines of sight, and
               along the star, which is their average: the lines of sight stop at different distances, and the star keeps
               the last value beyond them, up to a nan beyond the nearest last bin with ``no_extrapolation`` (the open
               circle). The star outside of the map has no dust.

            Where the photometric system of a band has no function of its own for the coefficients, and ``extinction_coeff``
            does not give them, the extinction of the band is that of the universal law of extinction of Wang and Chen (2019)
            at the effective wavelength of the band. The optical law and the near-infrared law join at 1 micron, and the law
            has nothing to say outside of 0.3 to 3.33 micron: a band beyond it has an extinction of nan, with a warning.

            .. figure:: /_static/extinction_universal_law.svg
               :alt: The universal law of extinction against wavelength, from 0.3 to 3.33 micron
               :target: https://raw.githubusercontent.com/athob/py-ananke/main/docs/source/_static/extinction_universal_law.svg
               :width: 100%
               :class: dark-light

               The universal law of extinction: the optical law and the near-infrared law join at 1 micron, and the law is
               nan outside of 0.3 to 3.33 micron.
        """
        self.__ananke: Ananke = ananke
        self.__parameters: Dict[str, Any] = kwargs
        self._test_extinction_coeff()
    
    utils.format_docstring(__init__, Q_DUST=Q_DUST, TOTAL_TO_SELECTIVE=TOTAL_TO_SELECTIVE, _col_density=_col_density,
                           _extinction_0=_extinction_0)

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
    def particle_column_densities(self) -> NDArray:
        """
        The decimal logarithm of the column density of hydrogen N_H between the observer and each particle, as the particles
        of the Ananke object have it, or nan for all of them if they have none.
        """
        return self.particles[self._col_density] if self._col_density in self.particles else np.nan*self.particle_masses
    
    @property
    def galaxia_output(self) -> Galaxia.Output:
        """The output of Galaxia of the Ananke object, whose catalogue the extinction is applied to."""
        return self.ananke._galaxia_output

    @classmethod
    def _make_column_density_interpolator(cls, xhel_p: NDArray, col_nh: NDArray,
                                          rshell: ArrayLike = (0,np.inf),
                                          spherical_interpolation: bool = False,
                                          no_extrapolation: bool = False) -> utils.LinearNDInterpolatorLOSExtrapolator:
        """
        Make the interpolator of the column density of hydrogen from the column densities of the particles, along the
        lines of sight that start from the observer.

        Parameters
        ----------
        xhel_p : np.ndarray
            The positions of the particles relative to the observer, shape (N, 3).
        col_nh : np.ndarray
            The column density of hydrogen N_H of each particle, shape (N,).
        rshell : array_like, optional
            The inner and the outer radius of the shell of the particles that Galaxia uses. Only the particles within the
            shell, widened by 10%, are interpolated. Default to the whole space, (0, inf).
        spherical_interpolation : bool, optional
            Whether to interpolate along spherical coordinates, rather than cartesian ones. Default to False.
        no_extrapolation : bool, optional
            Whether to leave the interpolator without extrapolation, which gives nan outside of the hull of the particles.
            Default to False.

        Returns
        -------
        interpolator : utils.LinearNDInterpolatorLOSExtrapolator
            The interpolator, to be called with positions relative to the observer.
        """
        # TODO coordinates.SkyCoord(**dict(zip([*'uvw'], xhel_p.T)), unit='kpc', representation_type='cartesian', frame='galactic') ?
        # return distances from observer to particles
        dhel_p = np.linalg.norm(xhel_p, axis=1)
        # return the min,max extent of the shell of particles used by Galaxia (with a +-0.1 margin factor)
        rmin, rmax = np.array(rshell) * [0.9, 1.1]
        # create a mask for the particles that are within the shell
        sel_interp = (rmin<dhel_p) & (dhel_p<rmax)
        # generate the interpolator to use to get the column densities at positions in and around the particles
        return utils.LinearNDInterpolatorLOSExtrapolator(xhel_p[sel_interp],
                                                         col_nh[sel_interp],
                                                         spherical=spherical_interpolation,
                                                         extrapolator=not(no_extrapolation),
                                                         rescale=False)

    @classmethod
    def _make_sightlines_column_density_interpolator(cls, sightlines_table: table.QTable,
                                                     col_nh: NDArray,
                                                     no_extrapolation: bool = False) -> utils.LinearLOSGridInterpolatorExtrapolator:
        """
        Make the interpolator of the column density of hydrogen from a map given along sightlines.

        Parameters
        ----------
        sightlines_table : astropy.table.QTable
            The map, with one row per distance bin of each sightline and the columns ``sightline`` (its identifier),
            ``GLON`` and ``GLAT`` (its direction) and ``r`` (the distance of the bin).
        col_nh : np.ndarray
            The column density of hydrogen N_H at each row of the table.
        no_extrapolation : bool, optional
            Whether to leave the interpolator without extrapolation, which gives nan beyond the last distance of each
            sightline and outside of the footprint of the map. Default to False.

        Returns
        -------
        interpolator : utils.LinearLOSGridInterpolatorExtrapolator
            The interpolator, to be called with positions relative to the observer.
        """
        # generate the interpolator to use to get the column densities at positions along and around the sightlines of a
        # map given as a table with one row per distance bin of each sightline (identifier, GLON, GLAT, distance r)
        return utils.LinearLOSGridInterpolatorExtrapolator(sightlines_table['GLON'].to_value('deg'),
                                                           sightlines_table['GLAT'].to_value('deg'),
                                                           sightlines_table['r'].to_value('kpc'),
                                                           col_nh,
                                                           sightlines=np.asarray(sightlines_table['sightline']),
                                                           extrapolator=not(no_extrapolation))

    @cached_property
    def column_density_interpolator(self) -> Union[utils.LinearNDInterpolatorLOSExtrapolator, utils.LinearLOSGridInterpolatorExtrapolator]:
        """
        The interpolator of the column density of hydrogen, called with the positions of the stars relative to the observer:
        by default made from the column densities of the particles, and from the map of the model of the Milky Way if there
        is one. It is made when first needed. An ``mw_model`` that is not known is a ``ValueError``.
        """
        if self.mw_model is None:
            xhel_p = self.ananke.particle_positions - self.ananke.observer_position[:3]
            col_nh = 10**self.particle_column_densities
            rshell = self.ananke.universe_rshell
            return self._make_column_density_interpolator(xhel_p, col_nh,
                                                          rshell=rshell,
                                                          spherical_interpolation=self.spherical_interpolation,
                                                          no_extrapolation=self.no_extrapolation)
        elif self.mw_model == 'Marshall2006':
            marshall2006_map = self._marshall2006
            extinctions = marshall2006_map['ext']
            col_nh = getattr(extinctions, 'unmasked', extinctions).value*self.q_dust/self.total_to_selective
            return self._make_sightlines_column_density_interpolator(marshall2006_map, col_nh,
                                                                     no_extrapolation=self.no_extrapolation)
        else:
            raise ValueError(f"Unknown mw_model {self.mw_model!r}, the only available model is 'Marshall2006'")

    @staticmethod
    def _expand_and_apply_extinction_coeff(df: utils.PDOrVaexDF, A0: Any, extinction_coeff: Any) -> Dict[str, NDArray]:
        """
        Give the extinction of each band: the extinction coefficient times the extinction A_0.

        Parameters
        ----------
        df : pandas.DataFrame or vaex.DataFrame
            The stars, which the functions of extinction coefficients read.
        A0 : np.ndarray or pandas.Series or vaex.expression.Expression
            The extinction A_0 of each star.
        extinction_coeff : callable or dict or list
            What gives the extinction coefficients, by the name of the band: a function of ``df``, or a dictionary of numbers
            or arrays with one value per star, or a list of them, whose results are merged, the last one for a band being
            used.

        Returns
        -------
        extinctions : dict
            The extinction of each band, with one value per star, by the name of the band.
        """
        # (a dictionary, that can be iterated, is one model, as a function is, and not a list of them)
        if not isinstance(extinction_coeff, Iterable) or isinstance(extinction_coeff, Mapping):
            extinction_coeff = [extinction_coeff]
        # (a coefficient that is a number is the same for all the stars, and multiplies the extinction as it is)
        return {
            key: ((coeff if isinstance(coeff, (np.ndarray, Number)) else coeff.to_numpy())*
                  (A0 if isinstance(A0, np.ndarray) else A0.to_numpy()))  # TODO temporary fix while waiting issue https://github.com/vaexio/vaex/issues/2405 to be fixed
            for coeff_dict in [
                (ext_coeff(df) if callable(ext_coeff) else ext_coeff)
                for ext_coeff in extinction_coeff
                ]
            for key,coeff in coeff_dict.items()
            }  # TODO adapt to dataframe type of output?

    def _test_extinction_coeff(self) -> None:
        """
        Check that the extinction coefficients can be applied, and give the bands of the catalogue of Galaxia, on a
        catalogue with a single star whose values are all nan.

        Raises
        ------
        KeyError
            If a function of extinction coefficients reads a column that the catalogue does not have.
        ValueError
            If the coefficients are not those of exactly the bands of the catalogue.
        """
        dummy_df = utils.RecordingDataFrame([], columns = self.ananke.galaxia_catalogue_keys + self._extra_output_keys)  # TODO make use of dummy_df.record_of_all_used_keys
        dummy_df.loc[0] = np.nan
        try:
            dummy_ext = self._expand_and_apply_extinction_coeff(dummy_df, dummy_df[self._extinction_0], self.extinction_coeff)
        except KeyError as KE:
            raise KE  # TODO make it more informative
        utils.compare_given_and_required(dummy_ext.keys(), self.ananke.galaxia_catalogue_mag_names, error_message="Given extinction coeff function returns wrong set of keys")
    
    @property
    def _extinction_keys(self) -> Set[str]:
        """The names of the columns of the extinction of each band, ``A_`` followed by the name of the magnitude."""
        return set(map(self._extinction_template, self.ananke.galaxia_catalogue_mag_names))

    @classmethod
    def __pp_pipeline(cls, df: utils.PDOrVaexDF, column_density_interpolator: utils.LinearNDInterpolatorLOSExtrapolator,
                           q_dust: float, total_to_selective: float, extinction_keys: Set[str],
                           extinction_coeff: List[Union[Callable[[utils.PDOrVaexDF],
                                                                 Dict[str, NDArray]],
                                                        Dict[str, float]]], _dmod: str,
                           _intrinsic_mag_template: Callable[[str],str]) -> None:
        """
        Apply the extinction to a partition of the catalogue, in place: add the column density of hydrogen, the reddening,
        the extinction A_0 and the extinction of each band, and add that to the magnitude of each band.

        A column that the partition already has is not made again, and neither is the extinction added to a magnitude that
        already has it, as when a run that stopped is run again.

        Parameters
        ----------
        df : pandas.DataFrame or vaex.DataFrame
            The partition of the catalogue.
        column_density_interpolator : utils.LinearNDInterpolatorLOSExtrapolator
            The interpolator of the column density of hydrogen.
        q_dust : float
            The ratio of the column density of hydrogen to the reddening, N_H/E(B-V).
        total_to_selective : float
            The ratio of the extinction to the reddening, A_V/E(B-V).
        extinction_keys : set of str
            The names of the columns of the extinction of each band.
        extinction_coeff : list of callable or dict
            What gives the extinction coefficients of each band (see ``_expand_and_apply_extinction_coeff``).
        _dmod : str
            The name of the column of the distance modulus.
        _intrinsic_mag_template : callable
            What gives the name of the column of the intrinsic magnitude of a band from the name of its magnitude.
        """
        # each of these is made from the one before it, read from the catalogue: a run that stopped leaves some of them in it
        if cls._interp_col_dens not in df.columns:
            df[cls._interp_col_dens] = column_density_interpolator(np.array(df[cls._galaxia_pos]))
        if cls._reddening not in df.columns:
            df[cls._reddening]       = q_dust**-1 * df[cls._interp_col_dens].to_numpy()
        if cls._extinction_0 not in df.columns:
            df[cls._extinction_0]    = total_to_selective * df[cls._reddening].to_numpy()
        if extinction_keys.difference(df.columns):
            extinction_0 = df[cls._extinction_0].to_numpy()
            for mag_name, extinction in cls._expand_and_apply_extinction_coeff(df, extinction_0, extinction_coeff).items():
                extinction_mag_name = cls._extinction_template(mag_name)
                if extinction_mag_name not in df.columns:
                    # assign the column of the extinction values for filter mag_name in the final catalogue output 
                    df[extinction_mag_name] = extinction
                # determine if extinction value has already been added to photometric magnitude (which takes a star that
                # has an extinction: if none has, because it is nan for all the stars, adding it gives the same magnitudes,
                # that are nan)
                abs_ext = np.abs(df[extinction_mag_name] if isinstance(df, pd.DataFrame)
                                 else df[extinction_mag_name].to_pandas_series())
                if df.shape[0] and abs_ext.notna().any():
                    i_max_ext = abs_ext.argmax()
                    max_ext = df[extinction_mag_name][i_max_ext:i_max_ext+1].to_numpy()[0]
                    mag_at_max_ext = df[mag_name][i_max_ext:i_max_ext+1].to_numpy()[0]
                    unext_mag_at_max_ext = (
                        df[_intrinsic_mag_template(mag_name)][i_max_ext:i_max_ext+1].to_numpy()
                        + df[_dmod][i_max_ext:i_max_ext+1].to_numpy()
                        )[0]
                    not_done = np.abs(unext_mag_at_max_ext + max_ext - mag_at_max_ext) > 2*np.abs(np.nextafter(unext_mag_at_max_ext, mag_at_max_ext)-unext_mag_at_max_ext)
                else:
                    not_done = True
                if not_done:
                    # add the extinction value to the existing photometric magnitude for filter mag_name
                    df[mag_name] += df[extinction_mag_name]

    @property
    def extinctions(self) -> Any:  # TODO figure out output typing
        """
        The extinction of each band, as the columns of the output of Galaxia. Reading it applies the extinction to the
        catalogue, in parallel, and adds it to the magnitudes.
        """
        galaxia_output = self.galaxia_output
        print(f"Preparing interpolator")
        coldens_interpolator = self.column_density_interpolator
        extinction_keys = self._extinction_keys
        print(f"Now parallelizing extinctions pipeline")
        galaxia_output.apply_post_process_pipeline_and_flush(self.__pp_pipeline, coldens_interpolator,
                                                             self.q_dust, self.total_to_selective,
                                                             extinction_keys, self.extinction_coeff,
                                                             self.galaxia_output._dmod, self.ananke._intrinsic_mag_template,
                                                             flush_with_columns=self.ananke.galaxia_catalogue_mag_names,
                                                             consolidate_partitions_per_process=True)
        # (the key of an output is what vaex takes, a list of keys as well as a key, which the hint of Galaxia does not say)
        return cast(Any, galaxia_output)[list(extinction_keys)]

    @property
    def parameters(self) -> Dict[str, Any]:
        """The keywords that the driver was given."""
        return self.__parameters
    
    @property
    def q_dust(self) -> float:
        """The ratio of the column density of hydrogen to the reddening, N_H/E(B-V)."""
        return self.parameters.get('q_dust', Q_DUST)
        
    @property
    def total_to_selective(self) -> float:
        """The ratio of the extinction to the reddening, A_V/E(B-V)."""
        return self.parameters.get('total_to_selective', TOTAL_TO_SELECTIVE)

    @property
    def mw_model(self) -> Optional[str]:
        """The model of the Milky Way that the column density of hydrogen is taken from, or None for the particles."""
        return self.parameters.get('mw_model', None)
    
    @property
    def vizier_server(self) -> Optional[str]:
        """The VizieR mirror that the map of the model is got from, or None for the server that astroquery uses by default."""
        return self.parameters.get('vizier_server', None)

    @property
    def _marshall2006(self) -> table.Table:
        """The map of Marshall et al. (2006), got from the VizieR mirror of the driver."""
        return marshall2006() if self.vizier_server is None else marshall2006(self.vizier_server)

    @property
    def spherical_interpolation(self) -> bool:
        """Whether the column density of the particles is interpolated along spherical coordinates."""
        return self.parameters.get('spherical_interpolation', False)

    @property
    def no_extrapolation(self) -> bool:
        """Whether the interpolation of the column density does not extrapolate, which gives nan beyond what it covers."""
        return self.parameters.get('no_extrapolation', False)

    @property
    def extinction_coeff(self) -> List[Union[Callable[[utils.PDOrVaexDF], Dict[str, NDArray]], Dict[str, float]]]:
        """
        What gives the extinction coefficients of the bands: the ones that the driver was given, or else, for each
        photometric system, its default function, or the universal law of extinction if it has none.
        """
        return self.parameters.get('extinction_coeff', [getattr(psys, 'default_extinction_coeff', self.__missing_default_extinction_coeff_for_photosystem(psys)) for psys in self.ananke.galaxia_photosystems])
    
    @staticmethod
    def __missing_default_extinction_coeff_for_photosystem(photosystem: PhotoSystem) -> Callable[[utils.PDOrVaexDF], Dict[str, NDArray]]:
        """
        Make the function of extinction coefficients for a photometric system that has no default one: it warns, and gives
        the coefficients of the universal law of extinction at the effective wavelength of each band.

        Parameters
        ----------
        photosystem : galaxia_ananke.photometry.PhotoSystem.PhotoSystem
            The photometric system.

        Returns
        -------
        function : callable
            The function, which gives the coefficients by the name of the band, with one for each star of the dataframe that
            it is given.
        """
        maker = os.getpid()  # (the workers of the pipeline that are sent this function do not warn again: only the process that made it does)
        def __return_universal_law_coeff_and_warn(df: utils.PDOrVaexDF) -> Dict[str, NDArray]:
            with utils.warnings_only_in_process(maker):
                warn(f"Method default_extinction_coeff isn't defined for photometric system {photosystem.key}: the universal law "
                     f"of extinction is used, which is nan for the bands outside of its range of 0.3 to 3.33 micron",
                     UserWarning, stacklevel=2)
                return {mag: np.zeros(df.shape[0])*0. + coeff for mag, coeff in zip(photosystem.to_export_keys, cast(NDArray, universal_extinction_law(photosystem.effective_wavelengths)))}
        return __return_universal_law_coeff_and_warn


if __name__ == '__main__':
    raise NotImplementedError()
