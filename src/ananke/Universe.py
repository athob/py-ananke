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
Contains the Universe class definition

Please note that this module is private. The Universe class is
available in the main ``ananke`` namespace - use that instead.
"""
from __future__ import annotations
from typing import TYPE_CHECKING, Any, Dict
from numpy.typing import ArrayLike, NDArray
import numpy as np
from galaxia_ananke._defaults import DEFAULTS_FOR_PARFILE

from ._constants import *

if TYPE_CHECKING:
    from .Ananke import Ananke

__all__ = ['Universe']


class Universe:
    """
        Store the Universe parameters.
    """
    _rmin = 'r_min'
    _rmax = 'r_max'
    _rshell = [_rmin,_rmax]
    _default_rshell = np.array([DEFAULTS_FOR_PARFILE[_p] for _p in _rshell])

    def __init__(self, ananke: Ananke, rshell: ArrayLike, **kwargs: Any) -> None:
        """
        Parameters
        ----------
        ananke : Ananke object
            The Ananke object that utilizes this Universe object
        rshell : array-like shape (2,)
            Range of distances from the observer position of the
            particles that are to be considered.
        **kwargs
            Additional parameters
        """
        self.__ananke: Ananke = ananke
        self.__rshell: NDArray = self.__prepare_rshell(rshell)
        self.__parameters: Dict[str, Any] = kwargs
    
    def __prepare_rshell(self, rshell: ArrayLike) -> NDArray:
        """
        Check the shape of the range of distances and fill what is missing in it with its default.

        Parameters
        ----------
        rshell : array-like, shape (2,)
            Range of distances given, with nan for what is missing.

        Returns
        -------
        rshell : ndarray, shape (2,)
            The range of distances, with the default for the limits that were missing.

        Raises
        ------
        ValueError
            If ``rshell`` does not have shape (2,).
        """
        rshell = np.array(rshell)
        if rshell.shape != self._default_rshell.shape:
            raise ValueError(f"The range of distances rshell must be an array-like of shape {self._default_rshell.shape}, "
                             f"got shape {rshell.shape}")
        rshell[np.isnan(rshell)] = self._default_rshell[np.isnan(rshell)]
        return rshell

    @property
    def ananke(self) -> Ananke:
        """The Ananke object that utilizes this Universe object."""
        return self.__ananke

    @property
    def rshell(self) -> NDArray:
        """The range of distances from the observer position of the particles that are considered, of shape (2,), in kpc."""
        return self.__rshell
    
    @property
    def to_galaxia_kwargs(self) -> Dict[str, float]:
        """The limits of the range of distances, under the keywords of Galaxia: r_min and r_max."""
        return dict(zip(self._rshell, self.rshell))
        
    @property
    def parameters(self) -> Dict[str, Any]:
        """The additional keyword arguments that the Universe object was given."""
        return self.__parameters


if __name__ == '__main__':
    raise NotImplementedError()
