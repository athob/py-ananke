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
Tests of the settings of pytest in pyproject.toml (the ``filterwarnings`` entries): each one has to ignore the warning that it
is for, and no other. They only need the settings, which are in force while a test runs, and pytest shows a DeprecationWarning
that they do not ignore.
"""
import warnings

import pytest


def warned(message, category, filename, module):
    """The warnings that are left when this one is raised from that file and module, with the settings in force."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.warn_explicit(message, category, filename, 1, module=module, registry={})
    return [w.filename for w in caught]


def test_the_settings_ignore_the_fork_warning_of_multiprocess_and_that_of_no_other_module():
    message = "This process (pid=1) is multi-threaded, use of fork() may lead to deadlocks in the child."
    assert warned(message, DeprecationWarning, "multiprocess/popen_fork.py", "multiprocess.popen_fork") == []
    assert warned(message, DeprecationWarning, "another/module.py", "another.module") == ["another/module.py"]


def test_the_settings_ignore_the_warning_of_the_import_of_galaxia_ananke_and_no_other_runtime_warning():
    message = ("Importing galaxia_ananke monkey-patches vaex's HDF5 reading, "
               "which may cause unexpected behavior in vaex's other uses.")
    assert warned(message, RuntimeWarning, "galaxia_ananke/_defaults.py", "galaxia_ananke._defaults") == []
    assert warned("something else is going on", RuntimeWarning, "galaxia_ananke/_defaults.py", "galaxia_ananke._defaults") \
        == ["galaxia_ananke/_defaults.py"]


@pytest.mark.parametrize("message", [
    "'oneOf' deprecated - use 'one_of'",
    "'parseString' deprecated - use 'parse_string'",
    "'resetCache' deprecated - use 'reset_cache'",
    "'enablePackrat' deprecated - use 'enable_packrat'",
])
def test_the_settings_ignore_the_names_that_matplotlib_calls_and_pyparsing_deprecated_in_matplotlib_alone(message):
    assert warned(message, DeprecationWarning, "matplotlib/_fontconfig_pattern.py", "matplotlib._fontconfig_pattern") == []
    assert warned(message, DeprecationWarning, "matplotlib/_mathtext.py", "matplotlib._mathtext") == []
    assert warned(message, DeprecationWarning, "my_package/parsing.py", "my_package.parsing") == ["my_package/parsing.py"]


def test_the_settings_do_not_ignore_another_deprecation_of_matplotlib():
    assert warned("'something_else' is deprecated since 3.4", DeprecationWarning, "matplotlib/axes.py", "matplotlib.axes") \
        == ["matplotlib/axes.py"]


if __name__ == '__main__':
    pass
