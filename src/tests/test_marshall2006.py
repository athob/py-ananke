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
Tests of marshall2006, which makes the 3D extinction map of Marshall et al. (2006) from its VizieR catalogue, J/A+A/453/635: a
table with a row for each distance bin of each sightline, with the position of the sightline, the distance of the bin, its
extinction converted from the Ks band to the V band, its heliocentric galactic cartesian coordinates, and the identifier of its
sightline.

The catalogue is replaced by one of the same columns and of values that the tests know: no network is needed. The table of
what marshall2006 makes needs astropy to be made, and it is what the tests ask of it that is checked: the bins that it keeps,
and the numbers of each, that are computed here from geometry and from the extinction law.
"""
import warnings

import numpy as np
import pytest
from astropy import table, units
from astropy.utils.metadata import MergeConflictWarning
from galaxia_ananke import photometry as ph

from ..ananke import _default_extinction_coeff as extinction
from ..ananke._default_extinction_coeff import marshall2006, universal_extinction_law

# The sightlines of the catalogue, in the order of its rows: longitude and latitude in degrees, and the distances in kpc and
# the extinctions in the Ks band in magnitudes of their bins (nb of them). The catalogue is sorted by nb in the table that is
# made, so that its order is not that of the rows. Where a bin has a value that is None it has no measurement.
SIGHTLINES = [
    dict(lon=10.0, lat=5.0, r=[1.0, 2.0], ext=[0.10, 0.20]),
    dict(lon=190.0, lat=-20.0, r=[0.5, 1.5, 3.0], ext=[0.05, 0.15, 0.30]),
    dict(lon=359.0, lat=40.0, r=[2.0, 4.0], ext=[0.20, None]),                        # the second bin has no extinction
    dict(lon=90.0, lat=0.0, r=[None, 2.0], ext=[0.07, 0.14]),                         # the first bin has no distance
]
GARBAGE = 99.0                                                                  # in the bins beyond nb, that are not read


def make_catalogue(sightlines=SIGHTLINES):
    """A table as VizieR gives it: a row for each sightline, with GLON, GLAT, nb, and r1..rN and ext1..extN of the bins, masked
    where there is no measurement, a description for each of the columns that is not the same for each bin, and the metadata
    that VizieR gives to its columns, a null value that is nan among them."""
    n = max(len(s["r"]) for s in sightlines)
    catalogue = table.Table(masked=True)
    catalogue["GLON"] = table.MaskedColumn([s["lon"] for s in sightlines], unit="deg", description="Galactic longitude")
    catalogue["GLAT"] = table.MaskedColumn([s["lat"] for s in sightlines], unit="deg", description="Galactic latitude")
    catalogue["nb"] = table.MaskedColumn([len(s["r"]) for s in sightlines], description="Number of bins")
    for i in range(n):
        for name, unit, description in (("r", "kpc", "Distance of the bin"), ("ext", "mag", "Extinction in the bin")):
            values = [s[name][i] if i < len(s[name]) else GARBAGE for s in sightlines]   # (beyond nb, a value that is no bin)
            mask = [i < len(s[name]) and s[name][i] is None for s in sightlines]
            catalogue[f"{name}{i + 1}"] = table.MaskedColumn(
                [GARBAGE if v is None else v for v in values], mask=mask, unit=unit, description=f"{description} {i + 1}",
                meta={"ucd": f"phys.{name}", "null": float("nan")})                      # (a column of VizieR has these)
    return catalogue


class FakeVizier:
    """The service of VizieR, that keeps how it is made and what it is asked, and gives the catalogue."""
    instances = []

    def __init__(self, **keywords):
        self.keywords, self.asked = keywords, []
        self.VIZIER_SERVER = keywords.get("vizier_server", "configured.example.org")        # (as astroquery has it)
        FakeVizier.instances.append(self)

    def get_catalogs(self, name):
        self.asked.append(name)
        return [make_catalogue()]


@pytest.fixture
def vizier(monkeypatch):
    """Replace VizieR by the fake one, and forget what marshall2006 made, before and after."""
    FakeVizier.instances = []
    monkeypatch.setattr(extinction.vizier, "Vizier", FakeVizier)
    monkeypatch.setattr(extinction, "_server_answers", lambda server, timeout=3.0: True)      # (no network in a test)
    marshall2006.cache_clear()
    yield FakeVizier
    marshall2006.cache_clear()


def numbers(column, unit=None):
    """The numbers of a column of the table, without its mask, in a unit if there is one."""
    column = getattr(column, "unmasked", column)
    return np.asarray(column.to_value(unit) if unit is not None else getattr(column, "value", column), dtype=float)


def expected_bins():
    """The bins that the table has to have, as (sightline, r, ext in Ks): those that have both a distance and an extinction."""
    return [(i, s["r"][j], s["ext"][j]) for i, s in enumerate(SIGHTLINES) for j in range(len(s["r"]))
            if s["r"][j] is not None and s["ext"][j] is not None]


def sorted_by_sightline_and_distance(result):
    order = np.lexsort((numbers(result["r"], "kpc"), numbers(result["sightline"])))
    return {name: (numbers(result[name], "kpc") if name == "r" else numbers(result[name]))[order] for name in result.colnames}


def ks_to_v():
    """What the extinction of the Ks band is divided by to be that of the V band: the coefficient of the law at the wavelength
    of Ks."""
    system = ph.available_photo_systems["padova/2MASS+Spitzer+WISE"]
    ks = dict(zip(system.mag_names, system.effective_wavelengths))["Ks"].to("micron").value
    return universal_extinction_law([ks])[0]


# -- what it asks of VizieR ----------------------------------------------------------------------------------

def test_it_asks_vizier_for_all_the_columns_and_all_the_rows_of_the_catalogue_of_marshall_et_al(vizier):
    marshall2006()
    (service,) = vizier.instances
    assert service.keywords["columns"] == ["**"] and service.keywords["row_limit"] == -1
    assert service.asked == ["J/A+A/453/635"]


def test_it_asks_the_mirror_that_it_is_given_and_keeps_the_map_of_each_mirror(vizier):
    first = marshall2006("mirror.example.org")
    (service,) = vizier.instances
    assert service.keywords["vizier_server"] == "mirror.example.org" and service.asked == ["J/A+A/453/635"]
    assert marshall2006("mirror.example.org") is first and len(vizier.instances) == 1
    assert marshall2006("other.example.org") is not first and len(vizier.instances) == 2


def test_what_it_makes_is_kept_and_it_is_made_again_when_it_is_forgotten(vizier):
    first = marshall2006()
    assert marshall2006() is first and len(vizier.instances) == 1
    marshall2006.cache_clear()
    assert marshall2006() is not first and len(vizier.instances) == 2


# -- the table that it makes ----------------------------------------------------------------------------------

def test_the_table_has_for_each_bin_its_sightline_position_distance_extinction_and_cartesian_coordinates(vizier):
    result = marshall2006()
    assert isinstance(result, table.Table)
    assert set(result.colnames) == {"sightline", "GLON", "GLAT", "r", "ext", "x", "y", "z"}


def test_it_has_a_row_for_each_bin_that_has_a_distance_and_an_extinction_and_for_no_other(vizier):
    result = marshall2006()
    bins = expected_bins()
    assert len(result) == len(bins) == 7
    by_bin = sorted_by_sightline_and_distance(result)
    expected = sorted((i, r) for i, r, _ in bins)
    assert list(zip(by_bin["sightline"].astype(int).tolist(), by_bin["r"].tolist())) == expected


def test_the_bins_beyond_the_number_of_bins_of_a_sightline_are_not_read(vizier):
    result = marshall2006()
    assert not (numbers(result["r"], "kpc") == GARBAGE).any() and not (numbers(result["ext"]) == GARBAGE).any()


def test_the_sightline_of_a_bin_is_the_row_of_the_catalogue_that_it_comes_from_whatever_the_order_of_the_table(vizier):
    result = marshall2006()
    by_bin = sorted_by_sightline_and_distance(result)
    for sightline, lon, lat in zip(by_bin["sightline"].astype(int), by_bin["GLON"], by_bin["GLAT"]):
        expected_lon = (SIGHTLINES[sightline]["lon"] + 180.0) % 360.0 - 180.0
        assert lon == pytest.approx(expected_lon, abs=1e-9) and lat == pytest.approx(SIGHTLINES[sightline]["lat"], abs=1e-9)
    assert set(by_bin["sightline"].astype(int).tolist()) == {0, 1, 2, 3}


def test_the_distances_are_those_of_the_bins_in_kpc(vizier):
    result = marshall2006()
    assert result["r"].unit == units.kpc
    assert sorted(numbers(result["r"], "kpc").tolist()) == sorted(r for _, r, _ in expected_bins())


def test_the_longitudes_are_between_minus_180_and_180_degrees_and_the_latitudes_are_those_of_the_catalogue(vizier):
    result = marshall2006()
    lon = numbers(result["GLON"], "deg")
    assert (lon >= -180.0).all() and (lon < 180.0).all()
    assert sorted(set(np.round(lon, 9).tolist())) == [-170.0, -1.0, 10.0, 90.0]                    # 190 and 359 are wrapped
    assert sorted(set(np.round(numbers(result["GLAT"], "deg"), 9).tolist())) == [-20.0, 0.0, 5.0, 40.0]


def test_the_extinction_is_that_of_the_v_band_made_from_that_of_the_ks_band_by_the_law_of_extinction(vizier):
    result = marshall2006()
    coefficient = ks_to_v()
    assert 0.06 < coefficient < 0.09                                    # the Ks band has about 7 % of the extinction of V
    by_bin = sorted_by_sightline_and_distance(result)
    expected = [ext / coefficient for _, _, ext in sorted(expected_bins(), key=lambda b: (b[0], b[1]))]
    assert by_bin["ext"] == pytest.approx(expected, rel=1e-9)
    assert (by_bin["ext"] > 10.0 * np.array([ext for _, _, ext in sorted(expected_bins(), key=lambda b: (b[0], b[1]))])).all()


def test_the_cartesian_coordinates_are_those_of_the_galactic_frame_centered_on_the_sun(vizier):
    result = marshall2006()
    for column in ("x", "y", "z"):
        assert result[column].unit == units.kpc
    by_bin = sorted_by_sightline_and_distance(result)
    lon, lat, r = np.radians(by_bin["GLON"]), np.radians(by_bin["GLAT"]), by_bin["r"]
    assert by_bin["x"] == pytest.approx(r * np.cos(lat) * np.cos(lon), abs=1e-9)
    assert by_bin["y"] == pytest.approx(r * np.cos(lat) * np.sin(lon), abs=1e-9)
    assert by_bin["z"] == pytest.approx(r * np.sin(lat), abs=1e-9)


def test_the_bins_of_a_sightline_have_the_same_direction_and_their_distance_is_how_far_along_it_they_are(vizier):
    result = marshall2006()
    by_bin = sorted_by_sightline_and_distance(result)
    norm = np.sqrt(by_bin["x"] ** 2 + by_bin["y"] ** 2 + by_bin["z"] ** 2)
    assert norm == pytest.approx(by_bin["r"], abs=1e-9)


def test_the_descriptions_and_the_metadata_of_the_columns_of_the_bins_do_not_make_the_table_of_the_bins_conflict(vizier):
    # The bins of the catalogue have a column each, with a description that is its own, and the metadata of VizieR, with a
    # null value that is nan: tables that are stacked warn when the descriptions of a column are not the same, unless they
    # have been taken out, and when two nan are merged, as one is not equal to the other, unless that is said to be silent
    with warnings.catch_warnings():
        warnings.simplefilter("error", MergeConflictWarning)
        marshall2006()


def test_the_catalogue_of_the_tests_has_the_null_value_that_is_nan_of_the_columns_of_vizier():
    # (otherwise the test above would pass for what it is not asked to check)
    column = make_catalogue()["r1"]
    assert column.meta["null"] != column.meta["null"] and column.meta["ucd"] == "phys.r"


def test_stacking_columns_that_have_a_null_value_that_is_nan_warns_unless_it_is_told_to_be_silent():
    # what the table of the bins relies on: two columns of VizieR that are stacked have a meta null that is nan on each side
    def one_bin():
        return table.QTable({"r": table.MaskedColumn([1.0, 2.0], unit="kpc", meta={"null": float("nan")})})
    with pytest.warns(MergeConflictWarning, match="Cannot merge meta key 'null'"):
        table.vstack([one_bin(), one_bin()])
    with warnings.catch_warnings():
        warnings.simplefilter("error", MergeConflictWarning)
        table.vstack([one_bin(), one_bin()], metadata_conflicts="silent")


if __name__ == '__main__':
    pass
