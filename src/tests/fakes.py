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
Stand-ins for what the drivers take from the objects around them, so that the code of a driver runs in a test without Galaxia,
a catalogue on disk, or a photometric system: an Ananke object that has the attributes that the drivers read, a photometric
system, the catalogue that the pipelines of the drivers are applied to, and the table of the sightlines of a map of the
extinction.
"""
from types import SimpleNamespace

import numpy as np


class FakePhotoSystem:
    """A photometric system with the attributes that the drivers read. The default models are attributes of the system when it
    has them, and missing when it does not, as in Galaxia: the drivers look for them with getattr."""
    def __init__(self, key, to_export_keys, effective_wavelengths=None, default_error_model=None,
                 default_extinction_coeff=None):
        self.key, self.to_export_keys = key, tuple(to_export_keys)
        if effective_wavelengths is not None:
            self.effective_wavelengths = effective_wavelengths
        if default_error_model is not None:
            self.default_error_model = default_error_model
        if default_extinction_coeff is not None:
            self.default_extinction_coeff = default_extinction_coeff


class FakeAnanke:
    """An Ananke object, with the attributes that the drivers read from it. Any other attribute can be given as a keyword."""
    _intrinsic_mag_template = "{}_Intrinsic".format             # as in Ananke

    def __init__(self, mags=("g", "r"), astrometrics=("pi", "mura"), photosystems=None, particles=None, galaxia_output=None,
                 **attributes):
        self.galaxia_catalogue_mag_names = tuple(mags)
        self.galaxia_catalogue_mag_and_astrometrics = tuple(mags) + tuple(astrometrics)
        intrinsic_mags = tuple(map(self._intrinsic_mag_template, mags))
        self.galaxia_catalogue_keys = ("px", "py", "pz", "dmod") + tuple(mags) + intrinsic_mags + tuple(astrometrics)
        self.galaxia_photosystems = (list(photosystems) if photosystems is not None
                                     else [FakePhotoSystem("fake/system", mags)])
        self.particles = particles if particles is not None else {}
        self._galaxia_output = galaxia_output
        self._extinctiondriver_proxy = SimpleNamespace(_extinction_template="A_{}".format)
        for name, value in attributes.items():
            setattr(self, name, value)


class FakeOutput:
    """The catalogue of Galaxia, as far as the drivers use it: it applies a pipeline to a frame, that it has, and keeps what it
    was asked, so that a test can see it."""
    _dmod = "dmod"

    def __init__(self, frame=None):
        self.frame = frame
        self.pipelines, self.selections, self.converted = [], [], False

    def apply_post_process_pipeline_and_flush(self, post_process, *args, **keywords):
        self.pipelines.append((post_process, args, keywords))
        if self.frame is not None:
            post_process(self.frame, *args)

    def _pp_convert_icrs_to_galactic(self):
        self.converted = True

    def __getitem__(self, keys):
        self.selections.append(keys)
        return self.frame[keys] if self.frame is not None else keys


class FakeColumn(np.ndarray):
    """A column of a table of astropy, that gives its values in a unit: it records the units that it is asked for, and gives
    its values as they are (they are in the unit that the test asks for)."""
    def __new__(cls, values):
        column = np.asarray(values).view(cls)
        column.asked_units = []
        return column

    def __array_finalize__(self, obj):
        self.asked_units = getattr(obj, "asked_units", [])

    def to_value(self, unit):
        self.asked_units.append(unit)
        return np.asarray(self)

    @property
    def value(self):
        return np.asarray(self)


def fake_table(**columns):
    """A table that has the given columns, each of them with a to_value that records the unit that it is asked for."""
    return {name: FakeColumn(values) for name, values in columns.items()}
