"""Resolve variant names within a campaign mission. Legacy flags select mission 01."""
from dataclasses import dataclass, replace
from pathlib import Path

from .settings import OUTPUT_ROOT
from .snow_echo import Mission, OUT as DEFAULT_OUT
from .fronts import CoordinatedFronts, Fronts, GlobalFronts
from .south_bay import SouthBay, OUT as DEFENSE_OUT
from .grand_bay import GrandBay, OUT as LARGE_OUT
from .mission02 import Mission02
from .trials import ProvingGround


@dataclass(frozen=True)
class Variant:
    key: str
    cls: type
    out: Path
    defense: bool = False
    large: bool = False
    filename: str = 'all01t.map'
    playtest: bool = False


VARIANTS = {
    'default': Variant('default', Mission, DEFAULT_OUT, False, False),
    'defense': Variant('defense', SouthBay, DEFENSE_OUT, True, False),
    'large': Variant('large', GrandBay, LARGE_OUT, True, True),
    'fronts': Variant('fronts', Fronts, OUTPUT_ROOT/'01-雪原回声-三线反击-A', True, True),
    'fronts-global': Variant('fronts-global', GlobalFronts, OUTPUT_ROOT/'01-雪原回声-三线反击-B', True, True),
    'fronts-coordinated': Variant('fronts-coordinated', CoordinatedFronts,
                                  OUTPUT_ROOT/'01-雪原回声-三线反击-C', True, True),
}
MISSIONS = {
    1: VARIANTS,
    2: {'default': Variant('default', Mission02, OUTPUT_ROOT/'02-海峡封锁', True, True, 'all02s.map', playtest=True)},
}
# One reusable Allied entry slot, outside the numbered campaign and golden baselines.
LAB = Variant('lab',ProvingGround,OUTPUT_ROOT/'通用试验场')
FRONT_KEYS = {'A':'fronts', 'B':'fronts-global', 'C':'fronts-coordinated'}


def variants():
    for group in MISSIONS.values():
        yield from group.values()


def lookup(number, key='default'):
    try:
        return MISSIONS[number][key]
    except KeyError:
        raise ValueError(f'unknown mission or variant: {number}/{key}') from None


def add_modes(parser):
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--large',action='store_true',help='original large South Bay')
    modes.add_argument('--defense',action='store_true',help='small South Bay')
    modes.add_argument('--fronts',choices=tuple(FRONT_KEYS),help='global AI off (A), on (B), coordinated assaults (C)')


def select(*, mission=1, large=False, defense=False, fronts=None):
    """Resolve CLI flags to a variant; --large implies the defensive profile."""
    if mission not in MISSIONS:
        raise ValueError(f'unknown mission {mission}')
    variants = MISSIONS[mission]
    if mission!=1 and (large or defense or fronts is not None):
        raise ValueError('South Bay flags select mission 01 only')
    if fronts is not None:
        if fronts not in FRONT_KEYS or large or defense:
            raise ValueError('use --fronts A, B or C alone')
        return variants[FRONT_KEYS[fronts]]
    if large:
        return variants['large']
    if defense:
        return variants['defense']
    return variants['default']


def for_class(cls):
    """Resolve a Mission class (including test subclasses) to its variant."""
    key = getattr(cls, 'variant', None)
    if key==LAB.key and issubclass(cls,LAB.cls):
        return replace(LAB,cls=cls)
    variants = MISSIONS.get(getattr(cls,'number',None),{})
    if key not in variants or not issubclass(cls, variants[key].cls):
        raise ValueError(f'unknown or incompatible mission variant: {key!r} for {cls!r}')
    return variants[key]
