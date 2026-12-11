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
import os
import pathlib

import numpy as np

from .utils import in_tmp_wd

D = 200 # *units.kpc
rshell = [0, 2*D]
sampling_factor = 0.01
photo_sys = 'padova/GAIA__DR2'
cmd_magnames = {'magnitude': 'G',
                'color_minuend': 'Gbp',
                'color_subtrahend': 'Grp'}
cmd_box = {
           'abs_mag_lim_lo': -1000,
           'abs_mag_lim_hi': 1000,
        #    'app_mag_lim_lo' : -1000,
           'app_mag_lim_hi': 30,
        #    'color_lim_lo' : -1000,
        #    'color_lim_hi' : 1000
           }
name = 'sim'


def hdf5_files_held_open(directory):
    """The HDF5 files of DIRECTORY that this process holds open, where the system says (Linux, through /proc): none elsewhere."""
    descriptors = pathlib.Path('/proc/self/fd')
    if not descriptors.is_dir():
        return []
    held = []
    for descriptor in descriptors.iterdir():
        try:
            target = pathlib.Path(os.readlink(descriptor))
        except OSError:  # a descriptor that was closed since the listing
            continue
        if target.suffix == '.h5' and target.is_relative_to(directory.resolve()):
            held.append(target.name)
    return sorted(held)


def make_observer():
    # drawn in the test, and not when the module is read, so that the seed of the test sets it
    observer = np.nan*np.ones(3)
    while not np.linalg.norm(observer)<1:
        observer = 2*np.random.rand(3)-1
    return observer * (D/np.linalg.norm(observer))


@in_tmp_wd
def test_example_run():
    from .. import ananke as an
    observer = make_observer()
    p = an.Ananke.make_dummy_particles_input()
    ananke = an.Ananke(p, name, sampling_factor=sampling_factor,
                       observer=observer, rshell=rshell,
                       photo_sys=photo_sys, cmd_magnames=cmd_magnames,
                       **cmd_box)
    # Galaxia takes the working directory at the time that it is imported as the default directory of its files, and the other
    # tests import it when they are collected, from where pytest runs: the directory of this test is given, as it works there
    survey = ananke.run(i_o_dir=pathlib.Path.cwd())
    try:
        print(survey)
    finally:
        # the output holds the HDF5 files of the catalogue open until it is closed: left to the garbage collector, they are closed
        # whenever it finds them, with a ResourceWarning in whichever test is running then
        survey.close()
    assert not hdf5_files_held_open(pathlib.Path.cwd()), "closing the output leaves its files open"


if __name__ == '__main__':
    pass
