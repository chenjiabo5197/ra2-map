"""Single registry for the shipped variants of mission 01.

Keep variant selection for build_echo / verify_echo / probe_echo together.
Scope the keys by mission before registering another campaign level.
"""
from dataclasses import dataclass
from pathlib import Path

from .snow_echo import Mission, OUTPUT_ROOT, OUT as DEFAULT_OUT
from .fronts import Fronts, GlobalFronts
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
    'fronts': Variant('fronts', Fronts, OUTPUT_ROOT/'01-雪原回声-三线反击-A', True, True),
    'fronts-global': Variant('fronts-global', GlobalFronts, OUTPUT_ROOT/'01-雪原回声-三线反击-B', True, True),
}


def add_modes(parser):
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--large',action='store_true',help='original large South Bay')
    modes.add_argument('--defense',action='store_true',help='small South Bay')
    modes.add_argument('--fronts',choices=('A','B'),help='three bases, global AI off (A) or on (B)')


def select(*, large=False, defense=False, fronts=None):
    """Resolve CLI flags to a variant; --large implies the defensive profile."""
    if fronts is not None:
        if fronts not in ('A','B') or large or defense:
            raise ValueError('choose --fronts A or --fronts B alone')
        return VARIANTS['fronts' if fronts=='A' else 'fronts-global']
    if large:
        return VARIANTS['large']
    if defense:
        return VARIANTS['defense']
    return VARIANTS['default']


def for_class(cls):
    """Resolve a Mission class (including test subclasses) to its variant."""
    key = getattr(cls, 'variant', None)
    if key not in VARIANTS or not issubclass(cls, VARIANTS[key].cls):
        raise ValueError(f'unknown or incompatible mission variant: {key!r} for {cls!r}')
    return VARIANTS[key]
