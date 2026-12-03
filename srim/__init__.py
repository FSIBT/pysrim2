from importlib.metadata import version as _version

__version__ = _version("pysrim2")

from ._deprecation import Pysrim2DeprecationWarning
from .core import Element, ElementDB, Ion, Layer, Material, Target
from .output._common import SRIMOutputParseError
from .spec import SpecError
from .srim import SR, TRIM, SRIMProcessError, SRIMRunError, SRSettings, TRIMSettings

__all__ = [
    "Element",
    "ElementDB",
    "Ion",
    "Layer",
    "Material",
    "Target",
    "SR",
    "TRIM",
    "TRIMSettings",
    "SRSettings",
    "SpecError",
    "SRIMRunError",
    "SRIMProcessError",
    "SRIMOutputParseError",
    "Pysrim2DeprecationWarning",
]
