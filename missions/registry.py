"""Resolve variant names within a campaign mission. Legacy flags select mission 01."""
from dataclasses import dataclass, replace
from pathlib import Path

from missions.settings import OUTPUT_ROOT
from missions.levels.grand_bay import GrandBay, OUT as LARGE_OUT
from missions.levels.rich_start import RichStart, OUT as RICH_OUT
from missions.levels.rich_assault import RichAssault, RichSortie, OUT as ASSAULT_OUT, SORTIE_OUT
from missions.levels.rich_defense import RichDefense, RichEscort
from missions.levels.bay_intercept import RichIntercept
from missions.levels.strait_blockade import Mission02
from missions.levels.bay_fleet import RichFleet, RichSector, RichSectorOnce, RichSectorReady, RichSectorCover
from missions.levels.bay_push import RichSectorPush
from missions.levels.bay_lakes import RichSectorLakes
from missions.levels.bay_rally import RichSectorRally, RichSectorWatch
from missions.levels.bay_screen import RichSectorScreen
from missions.levels.bay_relief import RichSectorRelief
from missions.trials import ProvingGround


@dataclass(frozen=True)
class Variant:
    key: str
    cls: type
    out: Path
    filename: str = 'all01t.map'
    playtest: bool = False


MISSIONS = {
    1: {
        'large': Variant('large', GrandBay, LARGE_OUT),
        'rich-start': Variant('rich-start', RichStart, RICH_OUT),
        'rich-assault': Variant('rich-assault', RichAssault, ASSAULT_OUT),
        'rich-sortie': Variant('rich-sortie', RichSortie, SORTIE_OUT),
        'rich-defense': Variant('rich-defense', RichDefense, OUTPUT_ROOT/'南湾防线-纵深防守版'),
        'rich-escort': Variant('rich-escort', RichEscort, OUTPUT_ROOT/'南湾防线-护航与天启版'),
        'rich-intercept': Variant('rich-intercept', RichIntercept, OUTPUT_ROOT/'南湾防线-西岸截击版'),
        'rich-fleet': Variant('rich-fleet', RichFleet, OUTPUT_ROOT/'南湾防线-海湾与内湖版'),
        'rich-sector': Variant('rich-sector', RichSector, OUTPUT_ROOT/'南湾防线-区域防守版'),
        'rich-sector-once': Variant('rich-sector-once', RichSectorOnce, OUTPUT_ROOT/'南湾防线-区域防守版-单批造舰'),
        'rich-sector-ready': Variant('rich-sector-ready', RichSectorReady, OUTPUT_ROOT/'南湾防线-区域防守版-三路独立补防'),
        'rich-sector-cover': Variant('rich-sector-cover', RichSectorCover, OUTPUT_ROOT/'南湾防线-区域防守版-海空联防'),
        'rich-sector-push': Variant('rich-sector-push', RichSectorPush, OUTPUT_ROOT/'南湾防线-区域防守版-协同攻坚'),
        'rich-sector-lakes': Variant('rich-sector-lakes', RichSectorLakes, OUTPUT_ROOT/'南湾防线-海空联防版-内湖护航'),
        'rich-sector-relief': Variant('rich-sector-relief', RichSectorRelief, OUTPUT_ROOT/'南湾防线-区域防守版-炮群协防'),
        'rich-sector-rally': Variant('rich-sector-rally', RichSectorRally, OUTPUT_ROOT/'南湾防线-前沿集合版'),
        'rich-sector-watch': Variant('rich-sector-watch', RichSectorWatch, OUTPUT_ROOT/'南湾防线-西岸接防版'),
        'rich-sector-screen': Variant('rich-sector-screen', RichSectorScreen, OUTPUT_ROOT/'南湾防线-内湖联防版'),
    },
    2: {'default': Variant('default', Mission02, OUTPUT_ROOT/'02-海峡封锁', filename='all02s.map', playtest=True)},
}
# One reusable Allied entry slot, outside the numbered campaign and golden baselines.
LAB = Variant('lab',ProvingGround,OUTPUT_ROOT/'通用试验场')


def variants():
    for group in MISSIONS.values():
        yield from group.values()


def bay_keys(base=RichStart):
    """Registered South Bay editions sharing the requested set of mechanics."""
    return tuple(k for k,spec in MISSIONS[1].items() if issubclass(spec.cls,base))


def coordinated_keys():
    return bay_keys(RichAssault)


def lookup(number, key='default'):
    if number==1 and key=='default':
        key = 'large'
    try:
        return MISSIONS[number][key]
    except KeyError:
        raise ValueError(f'unknown mission or variant: {number}/{key}') from None


def add_modes(parser):
    parser.add_argument('--large',action='store_true',help='large South Bay (default)')


def select(*, mission=1, large=False):
    if large and mission!=1:
        raise ValueError('South Bay is mission 01 only')
    return lookup(mission)


def for_class(cls):
    """Resolve a Mission class (including test subclasses) to its variant."""
    key = getattr(cls, 'variant', None)
    if key==LAB.key and issubclass(cls,LAB.cls):
        return replace(LAB,cls=cls)
    variants = MISSIONS.get(getattr(cls,'number',None),{})
    if key not in variants or not issubclass(cls, variants[key].cls):
        raise ValueError(f'unknown or incompatible mission variant: {key!r} for {cls!r}')
    return variants[key]
