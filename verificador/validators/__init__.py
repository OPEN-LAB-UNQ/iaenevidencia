from .indec import IndecInflationValidator
from .official_sources import BcraValidator, BoletinOficialValidator, InfolegValidator
from .registry import OfficialSourceValidator

__all__ = [
    "BcraValidator",
    "BoletinOficialValidator",
    "IndecInflationValidator",
    "InfolegValidator",
    "OfficialSourceValidator",
]
