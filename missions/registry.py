"""Single registry for the shipped variants of mission 01.

Add new variants or missions here instead of branching on flags in
build_echo / verify_echo / probe_echo.
"""
from dataclasses import dataclass
from pathlib import Path

from .snow_echo import Mission, OUT as DEFAULT_OUT
from .south_bay import SouthBay, OUT as DEFENSE_OUT
from .grand_bay import GrandBay, OUT as LARGE_OUT


@dataclass(frozen=True)
class Variant:
    key: str
    cls: type
    out: Path
    defense: bool
    large: bool


VARIANTS = {
    'default': Variant('default', Mission, DEFAULT_OUT, False, False),
    'defense': Variant('defense', SouthBay, DEFENSE_OUT, True, False),
    'large': Variant('large', GrandBay, LARGE_OUT, True, True),
}


def select(*, large=False, defense=False):
    """Resolve CLI flags to a variant; --large implies the defensive profile."""
    if large:
        return VARIANTS['large']
    if defense:
        return VARIANTS['defense']
    return VARIANTS['default']


def for_class(cls):
    """Resolve a Mission class (including test subclasses) to its variant."""
    key = getattr(cls, 'variant', None)
    if key in VARIANTS:
        return VARIANTS[key]
    for item in VARIANTS.values():
        if issubclass(cls, item.cls):
            return item
    return VARIANTS['default']
