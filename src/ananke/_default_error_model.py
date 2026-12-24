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
Contains the definition of default error model estimators for
existing photometric systems of Galaxia.

Please note that this module is private.
"""
from typing import Any, Dict
import numpy as np
from numpy.typing import NDArray
from astropy import units
from galaxia_ananke import photometry as ph

# The median standard uncertainties of the astrometry of the sources of Gaia DR2 with a five-parameter solution, in mas (mas/yr for the proper
# motions), at the magnitudes G = 12 (and brighter), 13, ..., 21: the formal uncertainties of the catalogue (`parallax_error`, `ra_error`,
# `dec_error`, `pmra_error`, `pmdec_error`), from Table B.1 of Lindegren et al. 2018 (A&A 616, A2). Those of the right ascension and of its
# proper motion are on the sky, those of alpha cos(delta) and of mu_alpha cos(delta).
_B1_MAGNITUDES = np.arange(12.0, 22.0)
_B1_PARALLAX = np.array([0.041, 0.029, 0.028, 0.038, 0.057, 0.094, 0.165, 0.317, 0.651, 2.104])
_B1_ALPHA = np.array([0.033, 0.023, 0.023, 0.031, 0.047, 0.077, 0.137, 0.268, 0.548, 1.457])
_B1_DELTA = np.array([0.030, 0.022, 0.020, 0.027, 0.041, 0.069, 0.123, 0.242, 0.490, 1.559])
_B1_MU_ALPHA = np.array([0.068, 0.047, 0.047, 0.063, 0.096, 0.158, 0.280, 0.550, 1.164, 3.114])
_B1_MU_DELTA = np.array([0.059, 0.042, 0.040, 0.054, 0.082, 0.137, 0.243, 0.479, 1.011, 3.374])


def _median_uncertainty(gmag: NDArray, medians: NDArray) -> NDArray:
    """
    Give the median uncertainty of a table of medians (:data:`_B1_PARALLAX`, :data:`_B1_ALPHA`, :data:`_B1_DELTA`, :data:`_B1_MU_ALPHA`, :data:`_B1_MU_DELTA`) at some magnitudes.

    The logarithm of the uncertainty is interpolated linearly in the magnitude between the magnitudes of the table, which is the way it
    varies (it is, to a good approximation, an exponential of G above G = 15), and the uncertainty is that of the table's first magnitude
    (G = 12, which stands for the brighter sources too) below it.

    Parameters
    ----------
    gmag : numpy.ndarray
        The magnitudes G.
    medians : numpy.ndarray
        The median uncertainty at each magnitude of the table (:data:`_B1_MAGNITUDES`).

    Returns
    -------
    numpy.ndarray
        The uncertainty at each of the magnitudes, with the unit of the table.
    """
    return np.exp(np.interp(gmag, _B1_MAGNITUDES, np.log(medians)))


def _temp(df: Any) -> Dict[str, NDArray]:
    """
    Default error model function for the Gaia DR2 photometric system.

    Parameters
    ----------
    df : pandas.DataFrame or vaex.DataFrame
        The stars, with their magnitudes ``gaia__dr2_g`` and ``gaia__dr2_grp``, their effective temperature ``teff``, in Kelvin, and their
        declination ``dec``, in degrees.

    Returns
    -------
    errors : dict
        The standard deviations of the magnitudes ``gaia__dr2_g``, ``gaia__dr2_gbp`` and ``gaia__dr2_grp`` (in magnitudes), of
        the parallax ``pi`` (in mas), of the position ``ra`` and ``dec`` (in degrees: that of ``ra`` is the uncertainty on the sky divided
        by the cosine of the declination of the star, see the notes), of the proper motions ``mura`` and
        ``mudec`` (in mas/yr) and of the radial velocity ``vr`` (in km/s), with one for each star, by the name of the
        property. The model covers the stars with 3 < G < 21 for the magnitudes and the astrometry, and those whose magnitude
        G_RVS (which the model derives from G and G_RP) is below 14 and whose effective temperature is from 3550 to 6900 K
        for the radial velocity, to which a systematic floor of 0.11 km/s is added in quadrature. The values for the other
        stars are nan.

    Notes
    -----
    Approximate error model is based on the Gaia DR2 release paper
    (https://ui.adsabs.harvard.edu/abs/2018A%26A...616A...1G/abstract) and its
    Table 3 which returns uncertainty estimates in magnitudes, mas, mas/yr,
    km/s. The standard deviations of the astrometry (the parallax, the position
    and the proper motions) are the exceptions: they are the median
    uncertainties of the catalogue, from
    Table B.1 of Lindegren et al. 2018 (A&A 616, A2), interpolated between the
    magnitudes of the table (see ``_median_uncertainty``).

    The uncertainty of the position that the model gives is on the sky, as that of the catalogue of Gaia: its ``ra_error`` is the
    standard uncertainty of alpha cos(delta) (Appendix A of Lindegren et al. 2018). ``ra`` is the angle alpha itself, along a
    parallel, whose length is cos(delta) times as small, so that the standard deviation of ``ra`` is the one of the model divided by
    the cosine of the declination of the star: it is that of ``dec`` for a star on the equator, and it grows toward the poles.
    """
    GMAG  = 'gaia__dr2_g'
    RPMAG = 'gaia__dr2_grp'
    BPMAG = 'gaia__dr2_gbp'
    PI    = 'pi'
    RA    = 'ra'
    DEC   = 'dec'
    PMRA  = 'mura'
    PMDEC = 'mudec'
    VR    = 'vr'
    TEFF  = 'teff'
    MAS_TO_DEG = (units.mas/units.deg).si.scale
    def grvs_from_g_rp(gmag: NDArray, rpmag: NDArray) -> NDArray:
        # from equations 2 and 3 of DR2 release paper
        ggrp = gmag - rpmag
        grvs = rpmag + 132.32 - 377.28*ggrp + 402.32*ggrp**2 - 190.97*ggrp**3 + 34.026*ggrp**4
        mask = ggrp < 1.4
        grvs[mask] = rpmag[mask] + 0.042319 - 0.65124*ggrp[mask] + 1.0215*ggrp[mask]**2 - 1.3947*ggrp[mask]**3 + 0.53768*ggrp[mask]**4
        return grvs    
    def _model(prop: NDArray, errtype: str) -> NDArray:
        coeffs = {'gmag'    : [0.000214143, 1.07523e-7, 1.75147],
                  'bprpmag' : [0.00162729, 2.52848e-8, 1.25981],
                  'rv'      : [0.278939, 0.0000355589, 1.10179]
        }
        c=coeffs[errtype]
        return c[0] + c[1]*np.exp(prop/c[2])
    gmag  = df[GMAG].to_numpy()
    dec   = df[DEC].to_numpy()
    rpmag = df[RPMAG].to_numpy()
    teff  = df[TEFF].to_numpy()
    errors = {k: np.zeros_like(gmag)*np.nan for k in [GMAG, RPMAG, BPMAG, PI, RA, DEC, PMRA, PMDEC, VR]}
    ################################
    maglims = (gmag>3.0) & (gmag<21.0)
    errors[GMAG][maglims] = _model(gmag[maglims], 'gmag')
    errors[RPMAG][maglims] = errors[BPMAG][maglims] = _model(gmag[maglims], 'bprpmag')
    errors[PI][maglims] = _median_uncertainty(gmag[maglims], _B1_PARALLAX)  # parallax (in mas)
    errors[DEC][maglims] = _median_uncertainty(gmag[maglims], _B1_DELTA)  # declination (in mas)
    errors[RA][maglims] = _median_uncertainty(gmag[maglims], _B1_ALPHA)  # right ascension, on the sky (in mas)
    errors[PMRA][maglims] = _median_uncertainty(gmag[maglims], _B1_MU_ALPHA)  # proper motion in right ascension, with its cosine (in mas/yr)
    errors[PMDEC][maglims] = _median_uncertainty(gmag[maglims], _B1_MU_DELTA)  # proper motion in declination (in mas/yr)
    errors[RA][maglims] *= MAS_TO_DEG / np.cos(np.radians(dec[maglims]))   # (the uncertainty is on the sky: the angle ra is cos(dec) times longer)
    errors[DEC][maglims] *= MAS_TO_DEG
    ################################
    grvs = grvs_from_g_rp(gmag, rpmag)
    maglims = (grvs<14) & (3550<=teff) & (teff<=6900)
    errors[VR][maglims] = _model(grvs[maglims], 'rv')
    errors[VR][maglims] = np.sqrt(errors[VR][maglims]**2 + 0.11**2) #systematic floor
    return errors

ph.available_photo_systems['padova/GAIA__DR2'].default_error_model = _temp


if __name__ == '__main__':
    raise NotImplementedError()
