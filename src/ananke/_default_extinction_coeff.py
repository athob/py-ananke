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
Contains the definition of default extinction coefficient estimators for
existing photometric systems of Galaxia.

Please note that this module is private.
"""
from functools import cache
from typing import Any, Callable, Dict, List, Optional, Tuple, Union, cast
from warnings import warn
import inspect
import urllib.error
import urllib.request
import numpy as np
from numpy.typing import ArrayLike, NDArray
from astroquery import vizier
from astropy import units, table, coordinates

from galaxia_ananke import photometry as ph


__all__ = ['universal_extinction_law', 'marshall2006']


def _wang_and_chen_2019_eq_9(lambda_eff: Union[ArrayLike, units.Quantity]) -> NDArray:
    # for optical 0.3 to 1 micron
    lambda_eff = units.Quantity(lambda_eff, unit='micron').value
    coefficients = np.array([[1.0, 0.7499, -0.1086, -0.08909, 0.02905, 0.01069, 0.001707, -0.001002]]).T
    Y = 1/lambda_eff - 1.82
    return np.matmul(Y[...,np.newaxis]**np.arange(coefficients.shape[0])[np.newaxis], coefficients)[...,0]


def _wang_and_chen_2019_eq_10(lambda_eff: Union[ArrayLike, units.Quantity]) -> NDArray:
    # for near IR 1 to 3.33 micron
    lambda_eff = units.Quantity(lambda_eff, unit='micron').value
    coefficient = 0.3722
    exponent = -2.070
    return coefficient * lambda_eff**exponent


def universal_extinction_law(lambda_eff: Union[ArrayLike, units.Quantity]) -> Union[float, NDArray]:
    # return extinction coefficient A_lambda/A_V at lambda effective: it is nan, with a warning, where the two laws do not say
    # anything, outside of their range of 0.3 to 3.33 micron
    lambda_eff = np.asarray(units.Quantity(lambda_eff, unit='micron').value, dtype=float)
    # (a coefficient for each wavelength, whatever the shape that they are given in, that is given back)
    shape, lambda_eff = lambda_eff.shape, lambda_eff.reshape(-1)
    optical = (0.3 <= lambda_eff) & (lambda_eff <= 1)  # up to 1 micron, where the two laws join
    infrared = (1 < lambda_eff) & (lambda_eff <= 3.33)
    coefficients = np.full(lambda_eff.shape, np.nan)
    coefficients[optical] = _wang_and_chen_2019_eq_9(lambda_eff[optical])
    coefficients[infrared] = _wang_and_chen_2019_eq_10(lambda_eff[infrared])
    outside = ~(optical | infrared)
    if outside.any():
        unknown = np.unique(lambda_eff[outside])
        warn(f"The universal law of extinction is only known from 0.3 to 3.33 micron: its coefficient is nan at the "
             f"wavelength{'s' if unknown.size > 1 else ''} {', '.join(f'{wavelength:g}' for wavelength in unknown)} micron",
             UserWarning, stacklevel=2)
    return coefficients.reshape(shape)[()]


def __remove_description_from_quantity(quantity: Any) -> Any:
    quantity.info.description = ""
    return quantity


# The mirrors of VizieR that the CDS lists (https://vizier.cds.unistra.fr), for an astroquery that cannot find one by itself
_VIZIER_MIRRORS = ('vizier.idia.ac.za', 'vizier.cfa.harvard.edu', 'vizier.nao.ac.jp', 'vizier.china-vo.org')
_MARSHALL_CATALOGUE = 'J/A+A/453/635'


def _server_answers(server: str, timeout: float = 3.0) -> bool:
    # whether there is anything at all at a VizieR server: it answers a head request, with whatever status. That is no
    # sign that it can be asked for a catalogue (a server that is down can answer with a 404, as those of the CDS did):
    # only the query says that, and this is only there not to wait for the servers that do not answer at all
    request = urllib.request.Request(f"https://{server}/viz-bin/votable", method='HEAD')
    try:
        urllib.request.urlopen(request, timeout=timeout).close()
    except urllib.error.HTTPError:
        return True
    except OSError:  # (no connection, no answer in time, no such server: the errors of urllib are errors of the system)
        return False
    return True


def _astroquery_finds_a_mirror() -> bool:
    return 'find_mirror' in inspect.signature(vizier.VizierClass).parameters  # astroquery 0.4.12 and later


def _vizier_attempts(vizier_server: Optional[str] = None) -> List[Tuple[str, Callable[[], Any]]]:
    """
    The VizieR services to ask for the map, as a list of ``(label, make)`` to try in turn until one gives it, where ``make``
    gives the service, or None for a server that does not answer. The server that is asked for is the only one to try. By
    default the server of the configuration of astroquery is tried first (the user can choose it, in the section vizier of
    ~/.astropy/config/astroquery.cfg), then the fastest mirror, that astroquery finds if it can (0.4.12 and later), and then
    the mirrors that the CDS lists.
    """
    options = dict(columns=['**'], row_limit=-1)
    if vizier_server is not None:
        return [(vizier_server, lambda: vizier.Vizier(vizier_server=vizier_server, **options))]

    configured = vizier.Vizier(**options)

    def a_mirror(server: str) -> Callable[[], Any]:
        return lambda: vizier.Vizier(vizier_server=server, **options) if _server_answers(server) else None

    attempts = [(configured.VIZIER_SERVER, lambda: configured if _server_answers(configured.VIZIER_SERVER) else None)]
    if _astroquery_finds_a_mirror():
        attempts.append(("the fastest mirror that astroquery finds", lambda: vizier.Vizier(find_mirror=True, **options)))
    attempts += [(server, a_mirror(server)) for server in _VIZIER_MIRRORS if server != configured.VIZIER_SERVER]
    return attempts


def _vizier_failure(failures: List[Tuple[str, Union[str, BaseException]]]) -> RuntimeError:
    asked = "\n".join(f"  {label}: {reason if isinstance(reason, str) else f'{type(reason).__name__}: {reason}'}"
                      for label, reason in failures)
    return RuntimeError(
        f"The 3D extinction map of Marshall et al. (2006), the catalogue {_MARSHALL_CATALOGUE} of VizieR, could not be "
        f"got from VizieR, where it was asked of:\n{asked}\n"
        f"Another mirror of VizieR can be chosen for the run, with the keyword "
        f"e_params={{'vizier_server': 'vizier.cfa.harvard.edu'}} of Ananke, or for good on the machine, with the line "
        f"vizier_server = vizier.cfa.harvard.edu in the section [vizier] of the file ~/.astropy/config/astroquery.cfg "
        f"(how to configure astroquery: https://docs.astropy.org/projects/astroquery/en/latest/configuration.html). "
        f"The mirrors are listed, with the state of the servers of the CDS, on https://vizier.cds.unistra.fr")


class _CatalogueNotInMirror(LookupError):
    """The server answers, and does not have the catalogue."""


_NO_ANSWER = "no answer to a request within 3 seconds"


def _vizier_warning(label: str, reason: Union[str, BaseException]) -> str:
    # what is said when a server could not give the map and the next one is tried
    subject = label[0].upper() + label[1:] if label.startswith("the ") else f"VizieR at {label}"
    if isinstance(reason, str):
        said = "did not answer a request within 3 seconds, so that the map of Marshall et al. (2006) was not asked of it"
    elif isinstance(reason, _CatalogueNotInMirror):
        said = f"does not have the catalogue {_MARSHALL_CATALOGUE} of the map of Marshall et al. (2006)"
    else:
        said = (f"could not give the map of Marshall et al. (2006), the catalogue {_MARSHALL_CATALOGUE}: "
                f"{type(reason).__name__}: {reason}")
    return f"{subject} {said}; the next server is tried"


def _vizier_recommendation(server: str, first: str) -> str:
    # what is said when the map was got from another server than the first that was asked
    return (f"The 3D extinction map of Marshall et al. (2006) was got from VizieR at {server}, and not from {first}, the "
            f"server that astroquery is configured to use. To ask {server} first, use the keyword "
            f"e_params={{'vizier_server': '{server}'}} of Ananke, or for good on the machine the line "
            f"vizier_server = {server} in the section [vizier] of the file ~/.astropy/config/astroquery.cfg (how to "
            f"configure astroquery: https://docs.astropy.org/projects/astroquery/en/latest/configuration.html)")


def _marshall_catalogs(vizier_server: Optional[str] = None) -> Tuple[str, Any]:
    """
    Ask the servers of ``_vizier_attempts`` in turn for the catalogue of the map, and return ``(server, catalogs)`` of the
    first that gives it. A server that does not answer, or answers with an error (the servers of the CDS can answer
    that the service is not found), or does not have the catalogue, is left for the next one, with a warning that says so,
    and what each said is kept for the error that is raised when none gives it. When the map is got from another server
    than the first that was asked, a warning says how to ask that one first.
    """
    failures: List[Tuple[str, Union[str, BaseException]]] = []
    try:
        attempts = _vizier_attempts(vizier_server)
    except Exception as error:
        raise _vizier_failure([("VizieR as astroquery makes it", error)]) from error
    asked = set()
    for position, (label, make) in enumerate(attempts):
        # (what astroquery makes is untyped, so that the service and the catalogues are Any)
        service: Any = None
        reason: Union[str, BaseException, None] = None
        catalogs: Any = None
        try:
            service = make()
            if service is None:
                reason = _NO_ANSWER
            elif service.VIZIER_SERVER in asked:  # (the mirror that astroquery found is one that was asked already)
                continue
            else:
                asked.add(service.VIZIER_SERVER)
                catalogs = service.get_catalogs(_MARSHALL_CATALOGUE)
                if len(catalogs) == 0:
                    raise _CatalogueNotInMirror("the catalogue is not in this mirror")
        except Exception as error:
            reason = error
        # (what is said is said outside of the try: a warning that is an error is not a server that failed)
        if reason is None:
            if failures:
                warn(_vizier_recommendation(service.VIZIER_SERVER, attempts[0][0]), UserWarning, stacklevel=3)
            return service.VIZIER_SERVER, catalogs
        label = getattr(service, 'VIZIER_SERVER', label)
        failures.append((label, reason))
        if position < len(attempts) - 1:  # (the last one is said by the error)
            warn(_vizier_warning(label, reason), UserWarning, stacklevel=3)
    last = next((reason for _, reason in reversed(failures) if isinstance(reason, Exception)), None)
    raise _vizier_failure(failures) from last


@cache
def marshall2006(vizier_server: Optional[str] = None) -> table.Table:
    """
    Returns the 3D extinction map of Marshall et al. 2006 (VizieR J/A+A/453/635), as a table with one row per
    distance bin of each sightline: its galactic longitude GLON (within [-180, 180) degrees) and latitude GLAT,
    the distance r of the bin, the extinction ext (converted from Ks to V band), the heliocentric galactic
    cartesian coordinates x, y, z of the bin, and the identifier sightline of its sightline (the row of the
    catalogue it comes from). It is got from the VizieR mirror vizier_server, or, by default, from the server that
    astroquery is configured to use, and if that cannot give it from a mirror that can.
    """
    _, catalogs = _marshall_catalogs(vizier_server)
    marshall2006 = table.QTable(catalogs[0])
    # identify each sightline by its row in the catalogue
    marshall2006['sightline'] = np.arange(len(marshall2006))
    #
    marshall2006.sort('nb')
    # (the columns of the bins that are stacked have each the metadata of VizieR, among which a null value, that is nan, that
    # nan is not equal to itself, so that stacking them warns that two nan cannot be merged: that is the same value)
    marshall2006 = table.vstack([
            table.vstack([
                table.QTable({
                    k.replace(f'{i}',''): __remove_description_from_quantity(t[k])
                    for k in ['sightline', 'GLON', 'GLAT', f'r{i}', f'ext{i}']})
                for i in range(1,t['nb'][0]+1)], metadata_conflicts='silent')
            for t in marshall2006.group_by('nb').groups], metadata_conflicts='silent')
    # leave out bins without a measurement, if any (bins beyond nb are never read)
    without_measurement = np.zeros(len(marshall2006), dtype=bool)
    for column in ('r', 'ext'):
        without_measurement |= np.asarray(getattr(marshall2006[column], 'mask', False))
    marshall2006 = marshall2006[~without_measurement]
    marshall2006 = table.hstack([marshall2006, table.QTable(dict(zip(['x','y','z'], coordinates.Galactic(l=marshall2006['GLON'], b=marshall2006['GLAT'], distance=marshall2006['r']).cartesian.xyz.to('kpc'))))])
    marshall2006['GLON'] = (marshall2006['GLON']+180*units.deg)%(360*units.deg)-180*units.deg
    # (the law gives an array for a list of wavelengths, a float only for a wavelength alone)
    marshall2006['ext'] /= cast(NDArray, universal_extinction_law([dict(zip(ph.available_photo_systems['padova/2MASS+Spitzer+WISE'].mag_names, ph.available_photo_systems['padova/2MASS+Spitzer+WISE'].effective_wavelengths))['Ks'].to('micron').value]))[0]
    return marshall2006


def _temp(df: Any) -> Dict[str, Any]:
    """
    Default extinction coefficient function for the Gaia DR2 photometric
    system.

    Notes
    -----
    Constants for the empirical extinction model are taken from Table 1 of
    Babusiaux et al. 2018 (ui.adsabs.harvard.edu/abs/2018A%26A...616A..10G)
    with the coefficients determined their Equation 1
    """
    # Constants for the empirical extinction model from Table of Babusiaux et al. 2018
    consts = {
        'gaia__dr2_g': [0.0, 0.9761,-0.1704,0.0086,0.0011,-0.0438,0.0013,0.0099],
        'gaia__dr2_gbp':[0.0, 1.1517,-0.0871,-0.0333,0.0173,-0.0230,0.0006,0.0043],
        'gaia__dr2_grp':[0.0, 0.6104,-0.0170,-0.0026,-0.0017,-0.0078,0.00005,0.0006]
    }
    bp_rp_int = df['gaia__dr2_gbp'] - df['gaia__dr2_grp']
    A_0 = df['A_0']
    # Coeffients from Equation 1 of Babusiaux et al. 2018
    return {b: c[1] + c[2]*bp_rp_int + c[3]*bp_rp_int**2 + c[4]*bp_rp_int**3 +c[5]*A_0 +c[6]*A_0**2 +c[7]*bp_rp_int*A_0 for b,c in consts.items()}

ph.available_photo_systems['padova/GAIA__DR2'].default_extinction_coeff = _temp

# def _temp():
#     """
#     Default extinction coefficient function for the JWST NIRCam photometric
#     system.

#     Notes
#     -----
#     Extinction coefficients are adapted from Table 2 of Wang et al. 2024
#     (ui.adsabs.harvard.edu/abs/2024ApJ...964L...3W) assuming an average alpha
#     value of 1.98, and using the V-band to F200W relative extinction
#     coefficient showcased in Table 5 of Wang et al. 2019
#     (ui.adsabs.harvard.edu/abs/2019ApJ...877..116W)
#     """
#     # Extinction coefficients from Table 2 of Wang et al. 2024
#     coeffs_vs_f200w = {
#         'jwst__nircam_f070w': 7.321,
#         'jwst__nircam_f090w': 4.791,
#         'jwst__nircam_f115w': 2.965,
#         'jwst__nircam_f150w': 1.75,
#         'jwst__nircam_f200w': 1.0,
#         'jwst__nircam_f277w': 0.524,
#         'jwst__nircam_f356w': 0.306,
#         'jwst__nircam_f444w': 0.193,
#         'jwst__nircam_f150w2': 1.772,
#         'jwst__nircam_f322w2': 0.422,
#         'jwst__nircam_f140m': 1.972,
#         'jwst__nircam_f162m': 1.48,
#         'jwst__nircam_f182m': 1.154,
#         'jwst__nircam_f210m': 0.874,
#         'jwst__nircam_f250m': 0.623,
#         'jwst__nircam_f300m': 0.45,
#         'jwst__nircam_f335m': 0.349,
#         'jwst__nircam_f360m': 0.288,
#         'jwst__nircam_f410m': 0.225,
#         'jwst__nircam_f430m': 0.199,
#         'jwst__nircam_f460m': 0.18,
#         'jwst__nircam_f480m': 0.166
#     }
#     # V-band to F200W coefficient from Table 5 of Wang et al. 2019
#     V_to_f200w_coeff = 0.0919
#     return {b: V_to_f200w_coeff*c for b,c in coeffs_vs_f200w.items()}

# ph.available_photo_systems['padova/JWST__NIRCam'].default_extinction_coeff = _temp()


if __name__ == '__main__':
    raise NotImplementedError()
