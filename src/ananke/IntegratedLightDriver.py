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
Contains the IntegratedLightDriver class definition

Please note that this module is private, and that the class is experimental:
it is not in the main ``ananke`` namespace, and an Ananke object makes it (see
its ``il_params``, ``display_integratedlight_docs`` and ``residuals``) - use
that instead.
"""
from __future__ import annotations
from typing import TYPE_CHECKING, Any, Tuple, List, Dict, Callable, cast
from numpy.typing import ArrayLike, NDArray
from functools import cached_property
import numpy as np
import pandas as pd
from scipy import integrate, interpolate
from astropy import constants, units, table

import galaxia_ananke as Galaxia
from galaxia_ananke.Output import vaex
from galaxia_ananke.photometry.Formatting import Formatting as Galaxia_photo_Formatting
from galaxia_ananke._templates import FTTAGS

from ._constants import *
from .utils import classproperty


if TYPE_CHECKING:
    from .Ananke import Ananke
    from galaxia_ananke.photometry.PhotoSystem import PhotoSystem

__all__ = ['IntegratedLightDriver']


def make_truncated_kroupa_imf(m_min: float = 0.01, m_max: float = 120) -> Tuple[Callable[[ArrayLike], NDArray], float, float, float]:
    """
    Make a Kroupa initial mass function, truncated to a range of masses and normalized over it.

    The function of the number of stars per unit mass is a broken power law, continuous at its breaks: it goes as the mass to
    the power -0.3 below 0.08 solar masses, -1.3 between 0.08 and 0.5, and -2.3 above 0.5. It is 0 outside of the range of
    masses, and its integral over that range is 1.

    Parameters
    ----------
    m_min : float
        Lower bound of the range of masses, in solar masses, below 0.08. Default to 0.01.
    m_max : float
        Upper bound of the range of masses, in solar masses, above 0.5. Default to 120.

    Returns
    -------
    imf : callable
        The normalized function. It takes a mass or an array of masses, in solar masses, and gives a number or an array of the
        function at them.
    average_mass : float
        The average mass of a star over the range, in solar masses.
    m_min : float
        Lower bound of the range, as given.
    m_max : float
        Upper bound of the range, as given.

    Raises
    ------
    ValueError
        If ``m_min`` is not below 0.08 or ``m_max`` is not above 0.5.
    """
    # Check given mass range
    if m_min >= 0.08 or m_max <= 0.5:
        raise ValueError("Mass range should have a lower bound below 0.08, and a upper bound above 0.5")
    # Compute normalization constant
    normalization_constant = (
          10/7*(0.08**0.7-m_min**0.7)
        + 8/30*(0.08**-0.3-0.5**-0.3)
        + 4/130*(0.5**-1.3-m_max**-1.3)
        )
    # Compute average mass over mass range
    average_mass = (
          10/17*(0.08**1.7-m_min**1.7)
        + 8/70*(0.5**0.7-0.08**0.7)
        + 4/30*(0.5**-0.3-m_max**-0.3)
    ) / normalization_constant
    # Vectorized Kroupa IMF
    def __kroupa_piecewise_imf(m: ArrayLike) -> Any:   # an array, or a number for a number
        m = np.atleast_1d(m)  # Ensure input is an array (even if single value)
        result = np.zeros_like(m)  # Create an array to store the results
        # Define piecewise conditions
        lower_mask = (m >= m_min) & (m < 0.08)
        result[lower_mask] = m[lower_mask] ** -0.3
        middle_mask = (m >= 0.08) & (m < 0.5)
        result[middle_mask] = 0.08*m[middle_mask] ** -1.3
        upper_mask = (m >= 0.5) & (m <= m_max)
        result[upper_mask] = 0.04*m[upper_mask] ** -2.3
        # Truncate upper/lower bounds
        truncation_mask = (m < m_min) | (m > m_max)
        result[truncation_mask] = 0*m[truncation_mask]
        return result if result.size > 1 else result[0]  # Return scalar if input was scalar
    # Define normalized IMF
    def imf(m: ArrayLike) -> NDArray:
        return __kroupa_piecewise_imf(m) / normalization_constant
    return imf, average_mass, m_min, m_max


class IntegratedLightDriver:
    """
        Experimental driver that integrates the light of the stars that a
        survey does not draw, to find the residual photometry of each parent
        particle (``Ananke.residuals``).

        It is a work in progress: it may change, or be removed, in any later
        version, and it is not part of the stable interface of ananke.
    """
    _mini = Galaxia_photo_Formatting._mini
    _mact = Galaxia_photo_Formatting._mact
    _lum = Galaxia_photo_Formatting._lum
    _teff = Galaxia_photo_Formatting._teff
    _grav = Galaxia_photo_Formatting._grav
    # _label = Galaxia_photo_Formatting._label
    _ms_labels = [0,1]
    _default_imf_utils: Tuple[Callable[[ArrayLike], NDArray], float, float, float] = make_truncated_kroupa_imf()
    _zero_imf: Callable[[ArrayLike], NDArray] = staticmethod(lambda m: 0*m)
    # _hydrogen_burning_limit = table.QTable({ # https://ui.adsabs.harvard.edu/abs/2023A%26A...671A.119C
    #     Galaxia_photo_Formatting._mini: [(0.075*units.Msun).to(Galaxia_photo_Formatting._unit_mass)],
    #     Galaxia_photo_Formatting._lum: [(-4.19*units.LogUnit(units.Lsun)).to(Galaxia_photo_Formatting._unit_lum)],
    #     Galaxia_photo_Formatting._teff: [(1800*units.Kelvin).to(Galaxia_photo_Formatting._unit_temp)],
    #     Galaxia_photo_Formatting._radi: [(0.083*units.Rsun).to(Galaxia_photo_Formatting._unit_radi)]
    #     })
    def __init__(self, ananke: Ananke, **kwargs: Any) -> None:
        """
        Experimental: this driver may change, or be removed, in any later
        version.

        Parameters
        ----------
        ananke : Ananke object
            The Ananke object that utilizes this IntegratedLightDriver object
        **kwargs
            Additional parameters
        """
        self.__ananke: Ananke = ananke
        self.__parameters: Dict[str, Any] = kwargs

    @classproperty
    def _default_imf(cls) -> Callable[[ArrayLike], NDArray]:
        """
        The default initial mass function: the Kroupa one, truncated between 0.01 and 120 solar masses and normalized over
        that range.
        """
        return cls._default_imf_utils[0]

    @classproperty
    def _default_imf_average(cls) -> float:
        """The average mass of a star of the default initial mass function, in solar masses."""
        return cls._default_imf_utils[1]

    @classproperty
    def _default_imf_m_min(cls) -> float:
        """The lower bound of the range of masses of the default initial mass function, in solar masses."""
        return cls._default_imf_utils[2]

    @classproperty
    def _default_imf_m_max(cls) -> float:
        """The upper bound of the range of masses of the default initial mass function, in solar masses."""
        return cls._default_imf_utils[3]

    @property
    def ananke(self) -> Ananke:
        """The Ananke object that utilizes this IntegratedLightDriver object."""
        return self.__ananke

    @property
    def galaxia_output(self) -> Galaxia.Output:
        """The output of Galaxia that the Ananke object made by running."""
        return self.ananke._galaxia_output

    @property
    def parameters(self) -> Dict[str, Any]:
        """The additional keyword arguments that the driver was given."""
        return self.__parameters

    @cached_property
    def particle_mass_factors(self) -> NDArray:
        """
        The number of stars that each particle stands for with the default initial mass function: its current mass over the
        average mass of a star.
        """
        return self.ananke.particle_masses / self._default_imf_average  # TODO remember to replace with particles initial mass 

    @cached_property
    def particle_total_star_numbers(self) -> NDArray:
        """
        The number of stars that the survey is expected to draw for each particle, as an array of integers: its mass
        factor times the sampling factor of the survey, rounded.
        """
        return np.round(self.galaxia_output.survey.sampling_factor*self.particle_mass_factors).astype(int)

    @cached_property
    def particle_nearest_isochrone_tracks(self) -> List[List[table.QTable]]:
        """
        For each photometric system, the isochrone track that is nearest to the age and metallicity of each particle, as a
        list of tables.
        """
        return [
            photo_sys.get_nearest_isochrone_track_for_age_and_metallicity(self.ananke.particle_ages,
                                                                          self.ananke.particle_metallicities)
            for photo_sys in self.ananke.galaxia_photosystems
        ]

    @cached_property
    def particle_nearest_isochrone_mass_ranges(self) -> List[List[Tuple[float,float]]]:
        """
        For each photometric system, the range of initial masses of the isochrone track of each particle, from its first to
        its last point, in solar masses, as a list of pairs.
        """
        isochrone_tracks: List[List[table.QTable]] = self.particle_nearest_isochrone_tracks
        return [[tuple(qtable[self._mini][[0,-1]].value) for qtable in qtables ] for qtables in isochrone_tracks]

    @cached_property
    def particle_output_mass_ranges(self) -> List[Tuple[float,float]]:
        """
        For each particle, the range of initial masses, in solar masses, of the stars of its isochrone track that are bright
        enough for the magnitude limits of the survey, as seen from the nearest distance at which the particle can be
        observed, with a margin of 0.6 magnitude. Experimental, and not right in two cases: where the track is bright enough
        up to its last point, the upper bound of the range is not a mass (it is the magnitude of that last point); where the
        first point of the track is already bright enough, the lower bound is interpolated between the last and the first
        row of the track, which do not bracket the limit, so that it raises a ValueError or gives a meaningless mass.
        """
        magnitude_name = self.galaxia_output.parameter_magnitude_name
        magnitude_highs = 0.6+np.minimum(
            self.galaxia_output.parameter_abs_mag_hi,
            self.galaxia_output.parameter_app_mag_hi-self.ananke.particle_nearest_observed_distmod
            )
        return [
            (interpolate.interp1d(*(lambda qt: (qt[magnitude_name].physical,qt[self._mini]))(track[np.where(track[magnitude_name].value<=mag_hi)[0][0]-1+np.arange(2)]))(units.Magnitude(mag_hi).physical),
             interpolate.interp1d(*(lambda qt: (qt[magnitude_name].physical,qt[self._mini]))(track[np.where(track[magnitude_name].value<=mag_hi)[0][-1]+np.arange(2)]))(units.Magnitude(mag_hi).physical) if track[magnitude_name][-1].value>mag_hi else track[magnitude_name][-1].value)
            for track, mag_hi in zip(self.particle_nearest_isochrone_tracks[0], magnitude_highs)
            ]

    @cached_property
    def particle_dimensionless_flux_interpolators_of_nearest_isochrone_tracks(self) -> pd.DataFrame:  # TODO could typing hint to DataFrame[interpolate.interp1d] ? pandera?
        """
        For each particle (row) and each filter of the photometric systems (column), the function that interpolates the
        dimensionless flux of the star along the isochrone track of the particle, by initial mass in solar masses, as a data
        frame of interpolators.
        """
        isochrone_tracks: List[List[table.QTable]] = self.particle_nearest_isochrone_tracks
        unique_tracks_index_and_inverse: List[Tuple[NDArray,NDArray]] = [
            np.unique(list(map(id, qtables)), return_inverse=True, return_index=True)[1:]
            for qtables in isochrone_tracks
        ]
        unique_dimensionless_flux_interpolators: List[pd.DataFrame] = [  # TODO could typing hint to DataFrame[interpolate.interp1d] ? pandera?
            pd.DataFrame([
                self.make_dimensionless_flux_interpolators_from_qtable(qtables[i], photo_sys)
                for i in index
                ])
            for (index,_), qtables, photo_sys
            in zip(unique_tracks_index_and_inverse, isochrone_tracks, self.ananke.galaxia_photosystems)
        ]
        return pd.concat([
            flux_interpolators.loc[inverse].reset_index(drop=True)
            for (_,inverse),flux_interpolators
            in zip(unique_tracks_index_and_inverse, unique_dimensionless_flux_interpolators)
        ], axis=1)

    # The two private properties below are not used by anything (the public ones of the same names without the double
    # underscore replaced them): they are commented out, not removed, until this driver is reworked.
    # @cached_property
    # def __particle_integrated_photometry(self) -> table.QTable:
    #     dimensionless_flux_interpolators: pd.DataFrame = self.particle_dimensionless_flux_interpolators_of_nearest_isochrone_tracks
    #     imf: Callable[[ArrayLike], NDArray] = self._default_imf
    #     particle_mass_factor: NDArray = self.particle_mass_factors
    #     dimensionless_integrated_fluxes: pd.DataFrame = dimensionless_flux_interpolators.apply(
    #         lambda series: particle_mass_factor*series.map(
    #             lambda interp1d: self.integrate_flux_interpolator(interp1d, imf)
    #             )
    #         )
    #     return table.QTable({key: series.to_numpy()*zeropoint
    #                          for (key,series),zeropoint
    #                          in zip(dimensionless_integrated_fluxes.items(),self.ananke.photosystems_zeropoints)})

    @cached_property
    def particle_residual_distribution_functions(self) -> List[Callable[[ArrayLike], NDArray]]:
        """
        For each particle, the function of the initial mass that gives the part of its initial mass function that the survey
        did not draw: the function minus the estimate of the distribution of the stars that were drawn for it, over its
        number of stars, and not below 0. It is the function itself for a particle that no star was drawn for.
        """
        actual_magnames: List[str] = list(self.ananke.galaxia_catalogue_mag_names)
        sub_vaex: vaex.DataFrame = self.galaxia_output[~self.galaxia_output['|'.join(map(lambda c: f"({c}!={c})", actual_magnames))]][[self.galaxia_output._parentid, self.galaxia_output._minit]]
        sub_vaex_groupby_parentid: vaex.GroupBy = sub_vaex.groupby(self.galaxia_output._parentid)
        imf: Callable[[ArrayLike], NDArray] = self._default_imf
        sample_number_imfs: List[Callable[[ArrayLike], NDArray]] = [  # TODO this step may be highly inefficient, and vaex may have better tools
            self.estimate_number_distribution_function(
                sub_vaex_groupby_parentid.get_group(i)[self.galaxia_output._minit].to_numpy(),
                mass_range,
                lambda m: total_star_number*imf(m),
                (self._default_imf_m_min, self._default_imf_m_max)
                ) if (i,) in sub_vaex_groupby_parentid.groups else self._zero_imf
            for i, mass_range, total_star_number
            in zip(self.ananke.particle_parentids, self.particle_output_mass_ranges, self.particle_total_star_numbers)
        ]
        # each function holds its own values, as defaults: a lambda reads the loop variables when it is called, not when it is made
        # (the cast is for the type checker, that cannot tell what a lambda with defaults is: it is called with one argument)
        return [cast(Callable[[ArrayLike], NDArray],
                     lambda m, sample_number_imf=sample_number_imf, total_star_number=total_star_number:
                     np.clip(imf(m) - sample_number_imf(m)/total_star_number, 0, np.inf))
                for sample_number_imf, total_star_number
                in zip(sample_number_imfs, self.particle_total_star_numbers)]

    @cached_property
    def particle_residual_photometry(self) -> table.QTable:
        """
        For each particle and each filter, the flux of the stars that the survey did not draw (see
        particle_residual_distribution_functions), as a table with the unit of the zeropoints of the photometric systems.
        """
        dimensionless_flux_interpolators: pd.DataFrame = self.particle_dimensionless_flux_interpolators_of_nearest_isochrone_tracks
        residual_imfs: List[Callable[[ArrayLike], NDArray]] = self.particle_residual_distribution_functions
        particle_mass_factor: NDArray = self.particle_mass_factors
        dimensionless_integrated_fluxes: pd.DataFrame = dimensionless_flux_interpolators.transform(
            lambda series: list(zip(series, residual_imfs))
            ).apply(
            lambda series: particle_mass_factor*series.map(
                lambda interp1d_imf: self.integrate_flux_interpolator(*interp1d_imf)
                )
            )
        return table.QTable({key: series.to_numpy()*zeropoint
                             for (key,series),zeropoint
                             in zip(dimensionless_integrated_fluxes.items(),self.ananke.photosystems_zeropoints)})

    @cached_property
    def particle_integrated_photometry(self) -> table.QTable:
        """
        For each particle and each filter, the flux of all the stars of its initial mass function, drawn or not, as a table
        with the unit of the zeropoints of the photometric systems.
        """
        isochrone_tracks: List[List[table.QTable]] = self.particle_nearest_isochrone_tracks
        unique_tracks_index_and_inverse: List[Tuple[NDArray,NDArray]] = [
            np.unique(list(map(id, qtables)), return_inverse=True, return_index=True)[1:]
            for qtables in isochrone_tracks
        ]
        unique_tracks: List[List[table.QTable]] = [
            [qtables[i] for i in index]
            for (index,_),qtables in zip(unique_tracks_index_and_inverse, isochrone_tracks)
        ]
        imf: Callable[[ArrayLike], NDArray] = self._default_imf
        imf_average: float = self._default_imf_average
        unique_integrated_photometry: List[table.QTable] = [
            table.vstack([self.integrate_qtable(qtable, photo_sys, imf) for qtable in qtables])
            for qtables, photo_sys in zip(unique_tracks, self.ananke.galaxia_photosystems)
        ]
        particle_mass_factor = self.particle_mass_factors
        return table.hstack([
            table.QTable({key: particle_mass_factor * column for key,column in qtable[inverse].items()})
            for (_,inverse),qtable in zip(unique_tracks_index_and_inverse, unique_integrated_photometry)
        ])

    # @cached_property
    # def __particle_residual_photometry(self) -> table.QTable:
    #     intrinsic_magnames: List[str] = list(self.ananke.intrinsic_catalogue_mag_names)
    #     actual_magnames: List[str] = list(self.ananke.galaxia_catalogue_mag_names)
    #     sub_vaex = self.galaxia_output[~self.galaxia_output['|'.join(map(lambda c: f"({c}!={c})", actual_magnames))]][[self.galaxia_output._parentid]+intrinsic_magnames]
    #     lambda_function = lambda m: units.Magnitude(m).physical
    #     for i_mag, a_mag in zip(intrinsic_magnames, actual_magnames):
    #         sub_vaex[a_mag] = sub_vaex[i_mag].apply(lambda_function, vectorize=True)
    #     summed_df_per_parentid = sub_vaex.groupby(self.galaxia_output._parentid).agg(
    #         dict(zip(actual_magnames, len(actual_magnames)*['sum']))
    #         ).to_pandas_df().set_index(self.galaxia_output._parentid)
    #     summed_df_per_parentid = pd.concat([
    #         summed_df_per_parentid,
    #         pd.DataFrame({},index=list(set(self.ananke.particle_parentids)-set(summed_df_per_parentid.index)))
    #     ]).fillna(0).loc[self.ananke.particle_parentids]
    #     particle_catalogue_photometry =  table.QTable({
    #         magname: summed.to_numpy()*zeropoint for (magname,summed),zeropoint in zip(summed_df_per_parentid.items(), self.ananke.photosystems_zeropoints)
    #     })
    #     sampling_factor = self.galaxia_output.survey.sampling_factor
    #     return table.QTable({
    #         magname: sampling_factor*integrated-catalogue for (magname,integrated),(_,catalogue) in zip(self.particle_integrated_photometry.items(),particle_catalogue_photometry.items())
    #     })

    @classmethod
    def integrate_qtable(cls, qtable: table.QTable, photo_sys: PhotoSystem,
                              imf: Callable[[ArrayLike], NDArray]) -> table.QTable:
        """
        Integrate the flux of an isochrone track over an initial mass function, for each filter of a photometric system.

        Parameters
        ----------
        qtable : astropy.table.QTable
            The isochrone track.
        photo_sys : PhotoSystem
            The photometric system, which gives the filters and their zeropoints.
        imf : callable
            The function of the initial mass, in solar masses, that weighs the flux of the stars of the track.

        Returns
        -------
        integrated_photometry : astropy.table.QTable
            A table of one row, with a column for each filter, of the integrated flux in the unit of the zeropoints.
        """
        flux_interpolators = cls.make_dimensionless_flux_interpolators_from_qtable(qtable, photo_sys)
        return table.QTable({mag_name: zeropoint*[cls.integrate_flux_interpolator(flux_interpolator, imf)]
                             for (mag_name,flux_interpolator),zeropoint in zip(flux_interpolators.items(), photo_sys.zeropoints)})

    @classmethod
    def make_dimensionless_flux_interpolators_from_qtable(
        cls, qtable: table.QTable, photo_sys: PhotoSystem
        ) -> Dict[str,interpolate.interp1d]:
        """
        Make, for each filter of a photometric system, the function that interpolates the flux along an isochrone track.

        Parameters
        ----------
        qtable : astropy.table.QTable
            The isochrone track.
        photo_sys : PhotoSystem
            The photometric system, which gives the filters.

        Returns
        -------
        flux_interpolators : dict
            The interpolators of the dimensionless flux (the physical value of the magnitude) by initial mass in solar masses,
            under the keys that the filters are exported with.
        """
        return {photo_sys.mag_names_to_export_keys_mapping[mag_name]: 
                interpolate.interp1d(qtable[cls._mini].to(units.Msun).value,
                                     magnitude.physical[np.newaxis])
                for mag_name, magnitude in qtable[photo_sys.mag_names].items()}

    @staticmethod
    def integrate_flux_interpolator(flux_interpolator: interpolate.interp1d,
                                    imf: Callable[[ArrayLike], NDArray]) -> float:
        """
        Integrate the flux of a track over an initial mass function, between the first and the last mass of the track.

        Parameters
        ----------
        flux_interpolator : scipy.interpolate.interp1d
            The flux by initial mass, as made by ``make_dimensionless_flux_interpolators_from_qtable``.
        imf : callable
            The function of the initial mass that weighs the flux.

        Returns
        -------
        flux : float
            The integral of the product of ``imf`` and the flux, in the units of the interpolator.
        """
        return integrate.quad(lambda m: np.squeeze(imf(m)*flux_interpolator(m)),
                              flux_interpolator.x[0],
                              flux_interpolator.x[-1])[0]

    @staticmethod
    def estimate_number_distribution_function(masses: NDArray, mass_range: Tuple[float, float],
                                              number_imf: Callable[[ArrayLike], NDArray],
                                              imf_range: Tuple[float, float], n_windows: int = 20) -> interpolate.interp1d:
        """
        Estimate the distribution in mass of a number of stars of which only the masses of some are known.

        The distribution is first a step function, with a step for each of ``n_windows`` windows that hold as many of the
        masses. It is then lowered where it would go above ``number_imf`` at the center of its step, with what it loses given
        to the next step. It is finally made piecewise linear, with the same integral, and extended to the range of the
        initial mass function by zeros.

        Parameters
        ----------
        masses : ndarray
            The masses of the stars that are known, in solar masses.
        mass_range : tuple of float
            The range of masses that the stars could be drawn from; it is widened where it does not hold all the masses.
        number_imf : callable
            The number of stars of the whole population by unit mass: the bound that the estimate is kept under.
        imf_range : tuple of float
            The range of masses of the initial mass function, that the estimate is extended to with zeros.
        n_windows : int
            Number of windows that hold as many masses. It should be even: with an odd number the windows do not cover all the
            masses, and the estimate holds fewer stars than it is given. Default to 20.

        Returns
        -------
        distribution : scipy.interpolate.interp1d
            The distribution by mass, in the unit of ``number_imf``.
        """
        # clean up mass range
        mass_range_arr = np.sort(mass_range)
        masses = np.sort(masses)
        mass_range_arr[0] = min(mass_range_arr[0], np.nextafter(masses[0],0))
        mass_range_arr[1] = max(mass_range_arr[1], np.nextafter(masses[-1],np.inf))
        # make initial stepwise distribution function estimate
        window = int(np.ceil(masses.shape[0]/n_windows))
        indices = np.unique(np.clip(masses.shape[0]//2 + window*(np.arange(n_windows+1) - n_windows//2), 0, masses.shape[0]-1))
        distribution_masses = np.hstack([mass_range_arr[0], masses[indices], mass_range_arr[1]])
        mass_diff = np.diff(distribution_masses)
        distribution = np.hstack([0.5,np.diff(indices),0.5])/mass_diff
        # get steps centroids and find number IMF values
        distribution_mass_centroids = (distribution_masses[:-1]+distribution_masses[1:])/2
        number_imf_at_centroids = number_imf(distribution_mass_centroids)
        # from peak to trough, assure estimate at centroids is under number IMF
        peak_to_trough = np.argsort((np.log10(number_imf_at_centroids) - np.log10(distribution))*mass_diff)
        for i in range(peak_to_trough.shape[0]-1):
            current = peak_to_trough[i]
            nextone = peak_to_trough[i+1]
            residual = number_imf_at_centroids[current]-distribution[current]
            if residual < 0:  # TODO redistribution could take into account proximity of remaining mass bins
                distribution[current] -= np.abs(residual)
                distribution[nextone] += np.abs(residual)*mass_diff[current]/mass_diff[nextone]
        # refine estimate by shifting from stepwise to linear, conserving integral
        masses = distribution_masses[1:-1]
        distribution_masses = np.hstack([distribution_masses[[0,-1]], distribution_mass_centroids, masses])
        # (points of the same mass keep the order that they were made in, the one that they have between the edges and the
        # centroids: a mass range widened to just beyond the masses makes such ties at its ends, and the integral changes with
        # the order that a sort gives them)
        rank = np.hstack([-1, 2*distribution_mass_centroids.size, 2*np.arange(distribution_mass_centroids.size), 2*np.arange(masses.size) + 1])
        temp = np.lexsort((rank, distribution_masses))
        distribution_masses = np.hstack([mass_range_arr[0],distribution_masses[temp],mass_range_arr[1]])
        distribution = np.hstack([0,np.hstack([distribution[[0,-1]],distribution,((masses-distribution_mass_centroids[:-1])*distribution[:-1] + (distribution_mass_centroids[1:]-masses)*distribution[1:])/np.diff(distribution_mass_centroids)])[temp],0])
        # filling zeros and applying interpolation
        distribution_masses = np.hstack([imf_range[0], distribution_masses, imf_range[1]])
        distribution = np.hstack([0, distribution, 0])
        return interpolate.interp1d(distribution_masses, distribution)


if __name__ == '__main__':
    raise NotImplementedError()
