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
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).parent))
import setuptools
from setuptools import setup

from src._build_utils import *
from src._constants import NAME, SRC_DIR
from src._readme_links import translated_readme
from src.__metadata__ import *

# (the requirements are in a file, which the sdist holds: the wheel is built from it. The submodules are checked first, and cloned if the sources are an
# sdist, which does not hold them: the links of the README to them are put on the commit that each is at, which the long description reads from their folders)
install_requires = append_install_requires_with_submodules(read_requirements(pathlib.Path(__file__).parent / 'requirements.txt'))

# (the README has relative links, which GitHub follows inside of the repository: PyPI needs them absolute, on the commit that the package is built from)
long_description = translated_readme(pathlib.Path(__file__).parent, __url__)

setup(name=NAME,
      version=__version__,
      author=__author__,
      author_email=__email__,
      maintainer=__maintainer__,
      maintainer_email=__email__,
      url=__url__,
      description=f"{__project__}: {__description__}",
      long_description=long_description,
      long_description_content_type="text/markdown",
      classifiers=__classifiers__,
      license=__license__,
      copyright=__copyright__,
      python_requires='>=3.9,<3.16',
      packages=setuptools.find_namespace_packages(
          SRC_DIR, exclude=['tests']),
      package_dir={'': SRC_DIR},
      package_data=make_package_data(),
      include_package_data=True,
      install_requires=install_requires,
      cmdclass=make_cmdclass(),
      )
