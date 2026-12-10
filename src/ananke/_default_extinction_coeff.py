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
    """
    Give the extinction coefficient of the universal law for the optical, from 0.3 to 1 micron, by Equation 9 of Wang and
    Chen (2019).

    Parameters
    ----------
    lambda_eff : array_like or astropy.units.Quantity
        The effective wavelengths. A number without a unit is in micron. The range of the equation is not checked.

    Returns
    -------
    coefficients : np.ndarray
        The extinction coefficients A_lambda/A_V, with the shape of the wavelengths.
    """
    lambda_eff = units.Quantity(lambda_eff, unit='micron').value
    coefficients = np.array([[1.0, 0.7499, -0.1086, -0.08909, 0.02905, 0.01069, 0.001707, -0.001002]]).T
    Y = 1/lambda_eff - 1.82
    return np.matmul(Y[...,np.newaxis]**np.arange(coefficients.shape[0])[np.newaxis], coefficients)[...,0]


def _wang_and_chen_2019_eq_10(lambda_eff: Union[ArrayLike, units.Quantity]) -> NDArray:
    """
    Give the extinction coefficient of the universal law for the near infrared, from 1 to 3.33 micron, by Equation 10 of
    Wang and Chen (2019).

    Parameters
    ----------
    lambda_eff : array_like or astropy.units.Quantity
        The effective wavelengths. A number without a unit is in micron. The range of the equation is not checked.

    Returns
    -------
    coefficients : np.ndarray
        The extinction coefficients A_lambda/A_V, with the shape of the wavelengths.
    """
    lambda_eff = units.Quantity(lambda_eff, unit='micron').value
    coefficient = 0.3722
    exponent = -2.070
    return coefficient * lambda_eff**exponent


def universal_extinction_law(lambda_eff: Union[ArrayLike, units.Quantity]) -> Union[float, NDArray]:
    """
    Give the extinction coefficient A_lambda/A_V of the universal law of extinction of Wang and Chen (2019) at the effective
    wavelengths: their Equation 9 up to 1 micron and their Equation 10 from there to 3.33 micron.

    Parameters
    ----------
    lambda_eff : array_like or astropy.units.Quantity
        The effective wavelengths. A number without a unit is in micron.

    Returns
    -------
    coefficients : float or np.ndarray
        The extinction coefficients, with the shape of the wavelengths (a float for a single wavelength). They are nan
        where the law says nothing, outside of its range of 0.3 to 3.33 micron.

    Warns
    -----
    UserWarning
        If some wavelengths are outside of the range of the law, the warning names them.
    """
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
    """
    Empty the description that a column or a quantity has in its metadata.

    Parameters
    ----------
    quantity : astropy.table.Column or astropy.units.Quantity
        The column or the quantity, whose ``info`` has a description. It is changed in place.

    Returns
    -------
    quantity : astropy.table.Column or astropy.units.Quantity
        The same object, without description.
    """
    quantity.info.description = ""
    return quantity


# The mirrors of VizieR that the CDS lists (https://vizier.cds.unistra.fr), for an astroquery that cannot find one by itself
_VIZIER_MIRRORS = ('vizier.idia.ac.za', 'vizier.cfa.harvard.edu', 'vizier.nao.ac.jp', 'vizier.china-vo.org')
_MARSHALL_CATALOGUE = 'J/A+A/453/635'


def _server_answers(server: str, timeout: float = 3.0) -> bool:
    """
    Tell whether there is anything at all at a VizieR server: whether it answers a head request, with whatever status.

    That is no sign that it can be asked for a catalogue (a server that is down can answer with a 404, as those of the CDS
    did): only the query says that, and this is only there not to wait for the servers that do not answer at all.

    Parameters
    ----------
    server : str
        The name of the server, such as ``vizier.cfa.harvard.edu``.
    timeout : float, optional
        The time to wait for the answer, in seconds. Default to 3.

    Returns
    -------
    answers : bool
        Whether the server answered. A connection that fails, a server that does not exist or that does not answer in time
        is False.
    """
    request = urllib.request.Request(f"https://{server}/viz-bin/votable", method='HEAD')
    try:
        urllib.request.urlopen(request, timeout=timeout).close()
    except urllib.error.HTTPError:
        return True
    except OSError:  # (no connection, no answer in time, no such server: the errors of urllib are errors of the system)
        return False
    return True


def _astroquery_finds_a_mirror() -> bool:
    """
    Tell whether the astroquery that is installed can find the fastest mirror of VizieR by itself, as it can from the
    version 0.4.12.

    Returns
    -------
    finds : bool
        Whether the client of VizieR of astroquery takes the keyword ``find_mirror``.
    """
    return 'find_mirror' in inspect.signature(vizier.VizierClass).parameters  # astroquery 0.4.12 and later


def _vizier_attempts(vizier_server: Optional[str] = None) -> List[Tuple[str, Callable[[], Any]]]:
    """
    List the VizieR services to ask for the map, in the order to try them.

    By default the server of the configuration of astroquery is tried first (the user can choose it, in the section vizier of
    ~/.astropy/config/astroquery.cfg), then the fastest mirror, that astroquery finds if it can (0.4.12 and later), and then
    the mirrors that the CDS lists.

    Parameters
    ----------
    vizier_server : str, optional
        The server to ask, which is then the only one to try. Default to None, which makes the list above.

    Returns
    -------
    attempts : list of tuple
        The services as ``(label, make)``, to try in turn until one gives the map. The label names the server, and ``make``
        gives the service, or None for a server that does not answer.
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
    """
    Make the error for when no server of VizieR gave the map, which says what each said and how to choose another mirror.

    Parameters
    ----------
    failures : list of tuple
        The servers that were asked, as ``(label, reason)``, where the reason is a text, or the exception that the server
        raised.

    Returns
    -------
    error : RuntimeError
        The error, which is not raised.
    """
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
    """
    Make the text of the warning for a server that could not give the map, when the next one is tried.

    Parameters
    ----------
    label : str
        The server, as it is named in the attempts: its name, or a description that starts with "the ".
    reason : str or BaseException
        Why it could not: a text for a server that did not answer, or the exception that it raised. A server that answers
        without the catalogue is the exception ``_CatalogueNotInMirror``.

    Returns
    -------
    warning : str
        The text of the warning.
    """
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
    """
    Make the text of the warning for when the map was got from another server than the first that was asked, which says how
    to ask that one first.

    Parameters
    ----------
    server : str
        The server that gave the map.
    first : str
        The first server that was asked, which astroquery is configured to use.

    Returns
    -------
    warning : str
        The text of the warning.
    """
    return (f"The 3D extinction map of Marshall et al. (2006) was got from VizieR at {server}, and not from {first}, the "
            f"server that astroquery is configured to use. To ask {server} first, use the keyword "
            f"e_params={{'vizier_server': '{server}'}} of Ananke, or for good on the machine the line "
            f"vizier_server = {server} in the section [vizier] of the file ~/.astropy/config/astroquery.cfg (how to "
            f"configure astroquery: https://docs.astropy.org/projects/astroquery/en/latest/configuration.html)")


def _marshall_catalogs(vizier_server: Optional[str] = None) -> Tuple[str, Any]:
    """
    Ask the servers of ``_vizier_attempts`` in turn for the catalogue of the map, and give that of the first that gives it.

    A server that does not answer, or answers with an error (the servers of the CDS can answer that the service is not
    found), or does not have the catalogue, is left for the next one, with a warning that says so, and what each said is kept
    for the error that is raised when none gives it. When the map is got from another server than the first that was asked,
    a warning says how to ask that one first.

    Parameters
    ----------
    vizier_server : str, optional
        The server to ask, which is then the only one. Default to None, which asks the servers of ``_vizier_attempts`` in
        turn.

    Returns
    -------
    server : str
        The server that gave the catalogue.
    catalogs : astroquery.utils.TableList
        The catalogues that it gave.

    Raises
    ------
    RuntimeError
        If no server gives the catalogue, or if the list of the servers cannot be made. The message says what each said, and
        the cause is the last error that a server raised.

    Warns
    -----
    UserWarning
        For each server that could not give the catalogue, except the last, and if the catalogue came from another server
        than the first that was asked.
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

    Parameters
    ----------
    vizier_server : str, optional
        The VizieR mirror to get the map from, which is then the only one asked. Default to None, which asks the server
        that astroquery is configured to use, and then the mirrors that can give the map.

    Returns
    -------
    map : astropy.table.Table
        The map, with the columns above. Bins without a measurement are left out.

    Raises
    ------
    RuntimeError
        If no server of VizieR gives the catalogue.

    Notes
    -----
    The map is cached for each server that is asked for: the same table is given at every call.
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

    Parameters
    ----------
    df : pandas.DataFrame or vaex.DataFrame
        The stars, with their intrinsic magnitudes ``gaia__dr2_gbp`` and ``gaia__dr2_grp``, and their extinction ``A_0``.

    Returns
    -------
    coefficients : dict
        The extinction coefficients A_band/A_0 of the bands ``gaia__dr2_g``, ``gaia__dr2_gbp`` and ``gaia__dr2_grp``, with
        one for each star, by the name of the band.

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
