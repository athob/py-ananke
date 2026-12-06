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
Tests of the helper of _builtin_utils that loads a source file as a module, import_source_file. The two siblings have
it too, and test it the same.
"""
import sys
from unittest import mock

import pytest

from ..ananke._builtin_utils import import_source_file
from .utils import in_tmp_wd


@in_tmp_wd
def test_a_source_file_is_imported_as_the_module_of_that_name():
    with open('mine.py', 'w') as f:
        f.write('VALUE = 42\ndef double(x):\n    return 2 * x\n')
    try:
        module = import_source_file('a_module_made_for_this_test', 'mine.py')
        assert module.VALUE == 42 and module.double(4) == 8
        assert sys.modules['a_module_made_for_this_test'] is module
    finally:
        sys.modules.pop('a_module_made_for_this_test', None)


@in_tmp_wd
def test_importing_a_source_file_again_reads_it_again():
    # Python trusts the bytecode it cached for a file whose size and modification time (to the second) are those
    # it was made from, and the two versions of this file are written within the same second and have the same
    # size: no bytecode is written here, so that what is tested is the function, not that cache.
    try:
        with mock.patch.object(sys, 'dont_write_bytecode', True):
            with open('mine.py', 'w') as f:
                f.write('VALUE = 1\n')
            assert import_source_file('a_module_made_for_this_test', 'mine.py').VALUE == 1
            with open('mine.py', 'w') as f:
                f.write('VALUE = 2\n')
            assert import_source_file('a_module_made_for_this_test', 'mine.py').VALUE == 2
    finally:
        sys.modules.pop('a_module_made_for_this_test', None)


@in_tmp_wd
def test_a_source_file_that_does_not_exist_is_a_file_not_found_error():
    with pytest.raises(FileNotFoundError):
        import_source_file('a_module_made_for_this_test', 'nothing here.py')


if __name__ == '__main__':
    pass
