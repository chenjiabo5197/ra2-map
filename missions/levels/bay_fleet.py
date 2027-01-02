"""South Bay naval deployments. Keep the installed dense trial reproducible."""

from dataclasses import replace

from missions.levels.bay_intercept import RichIntercept
from missions.levels.bay_patrols import AIR_REINFORCEMENTS
from missions.levels.rich_assault import RichSortie
from missions.levels.rich_defense import RichEscort
from missions.levels.rich_start import EAST, FRANCE, NORTH, WEST
from missions.mechanics.defense import Garrison
from missions.validators.common import require

# Keep the player's original shipyards clear. A destroyer's sensor radius
# only gives a chance of contact, not a guaranteed kill.
DESTROYERS = (
    # Western bay
    (9,117), (11,114), (22,110), (27,111), (29,112), (37,115), (41,115), (46,111),
    (46,115), (53,120), (54,117), (63,117), (63,120), (65,118),
    # Eastern bay
    (89,116), (102,117), (104,120), (108,116), (110,113), (115,114), (121,110), (126,114),
    (136,113), (137,117), (138,112), (151,118), (153,115),
)
SUBMARINES = (
    # Western bay
    (11,110), (17,110), (19,109), (24,116), (25,113), (29,114), (33,114), (39,115),
    (45,121), (46,113), (46,123), (47,119), (49,112), (50,119), (50,124), (51,121),
    # Eastern bay
    (104,117), (112,114), (115,110), (118,113), (122,113), (127,112), (132,112), (141,112),
    (145,111),
    # Western lake
    (7,75), (7,80), (8,78), (10,65), (10,68), (10,75), (10,81), (10,84),
    (11,73), (11,86), (13,67), (13,75), (13,83), (14,64), (14,86), (16,62), (16,70),
    (16,74), (17,65), (17,72), (18,77), (18,83), (19,81), (20,70), (22,79), (23,68),
    (23,72), (24,80), (26,65), (26,77), (28,68), (28,73), (28,80), (29,77),
    (32,67), (32,70), (34,72), (35,68),
    # West central lake
    (48,81), (49,86), (50,83), (53,77), (54,85), (55,76), (55,89), (56,78),
    (57,80), (57,88), (59,70), (59,86), (60,73), (62,65), (62,79), (63,72),
    (63,87), (65,66), (65,83), (66,80), (66,89), (67,65), (67,69), (67,76), (68,92),
    (69,73), (71,76), (71,93), (72,85), (73,80), (73,92), (74,75), (74,84),
    (74,88), (76,76),
    # East central lake
    (92,81), (92,91), (93,71), (93,75), (94,90), (95,84), (96,68), (97,66),
    (97,71), (97,76), (97,81), (97,92), (99,84), (99,90), (100,67), (100,93), (101,77),
    (101,91), (102,74), (103,83), (104,86), (106,74), (106,77), (106,90), (107,87),
    (108,75), (109,84), (111,86), (112,81), (113,71), (115,70), (115,78), (116,74),
    (117,79), (119,73), (120,75), (121,72),
    # Eastern lake
    (132,85), (132,88), (134,87), (138,83), (139,81), (141,71), (141,80), (144,66), (144,69),
    (144,76), (147,62), (147,80), (148,77), (149,71), (150,62), (150,68), (151,82), (152,76),
    (153,66), (154,84), (156,67), (156,83), (157,70), (157,76), (157,85), (158,66),
    (159,68), (159,84), (160,76),
)


class RichFleet(RichEscort):
    """Combine the two land comparisons with independent naval pickets."""
    variant = 'rich-fleet'
    title = '纵深防守版 · 海湾与内湖'
    header = RichEscort.header.replace('rich-escort',variant)
    patrol_points = RichIntercept.patrol_points
    production = RichIntercept.production
    naval_guards = {'DEST':DESTROYERS,'SUB':SUBMARINES}
    mobile_subs = frozenset()

    @classmethod
    def infill_sites(cls):
        yield from super().infill_sites()
        for name,sites in cls.naval_guards.items():
            for u,v in sites:
                owner = FRANCE if name=='DEST' else cls.owner_at(NORTH,u)
                task = 'Area Guard' if name=='SUB' and (u,v) in cls.mobile_subs else 'Guard'
                yield owner,name,u,v,task

    @classmethod
    def validator(cls,m,spec):
        result = super().validator(m,spec)
        from missions.simulation.fleet import verify_screen
        for name,sites in cls.naval_guards.items():
            rows = [row for _,_,n,_,row in m.objects if n==name]
            require(len(rows)==len(sites) and all(r[2]=='256' for r in rows),
                    f'unexpected naval guard or health: {name}')
        verify_screen(m,cls)
        return result


def sector_air_defense():
    """Retain the extra fixed battery at the central crossing and ship cover on both flanks."""
    return {
        owner:{name:tuple((u,v) for u,v in sites if name not in ('NAFLAK','NASAM') or 75<=u<=96)
               for name,sites in types.items() if name!='HTK'}
        for owner,types in AIR_REINFORCEMENTS.items()
    }


def sector_assaults(orders):
    """Alternate the two shores' siege support without adding units or clock pulses."""
    for order in orders:
        if order.name in ('West armor','East armor'):
            # Two frontal teams per 720 ticks each release one tank to the launchers.
            yield replace(order,force=((4,'HTNK'),))
        elif order.name in ('West siege','East siege'):
            # Leave the scout fallbacks and power raids independent. Launchers can
            # stop at range while the tanks of the same team continue forward.
            west = order.name=='West siege'
            # The regular 1410 / 1770 slots alternate. The east has a longer
            # launcher route but is supporting the slower northern heavy tanks.
            yield replace(order,force=((2,'V3'),(2,'HTNK')),
                          first=1373 if west else 1768,target=7 if west else 6)
        elif order.name=='East escort':
            yield replace(order,first=1385,target=7)
        elif order.name=='West escort':
            yield replace(order,target=6)
        else:
            yield order


def shore_sentries(sites):
    # Keep the original loss tags. Coastal factories must supply their own rhinos.
    return {(kind,u,v):(0,0) for kind,u,v in sites
            if kind=='HTNK' and RichEscort.owner_at(NORTH,u)!=NORTH}


def sea_patrol(name,rally,*turns):
    # Only the outer cruisers share the alarm. The four lakes are separate
    # bodies of water, so no yard can respond to a loss there.
    ships = tuple((FRANCE,'AEGIS',u,v) for u,v in AIR_REINFORCEMENTS[FRANCE]['AEGIS']
                  if v>=110 and (u<RichEscort.width/2)==(rally==2))
    return Garrison(name,rally,'NAYARD',((2,'HYD'),(1,'SUB')),on_attack=ships,
                    attack_base_threats=False,only_target_house_enemy=False,via=turns)


class RichSector(RichFleet):
    """Defend positions that matter and leave room for a diversion or a landing."""
    variant = 'rich-sector'
    title = '区域防守版 · 海陆协同'
    header = RichEscort.header.replace('rich-escort',variant)
    air_reinforcements = sector_air_defense()
    armor_recruitment = RichEscort.armor_recruitment | shore_sentries(RichEscort.armor)
    reserve_recruitment = RichEscort.reserve_recruitment | shore_sentries(RichEscort.reserve_armor)
    # Only team origins require single-letter waypoints. Preserve the two
    # existing road bends at the same cells, under script-only numbers.
    points = {**RichEscort.points,83:RichEscort.points[2],84:RichEscort.points[5],
              2:(51,118),85:(32,116),87:(61,119),
              5:(106,118),86:(136,119),88:(119,117)}
    approaches = {0:(1,83,11,6),3:(4,84,11,6),12:(13,)}
    shipyards = {WEST:(22,115),EAST:(126,114)}
    paired_siege = True
    rebuild_order = (*RichEscort.rebuild_order,'NAYARD')

    @classmethod
    def command_for(cls, waypoint):
        if waypoint in (2,5):
            return WEST if waypoint==2 else EAST
        return super().command_for(waypoint)

    @classmethod
    def infill_sites(cls):
        yield from super().infill_sites()
        for owner,(u,v) in cls.shipyards.items():
            yield owner,'NAYARD',u,v,None

    # Central armor now depends on the northern factories, like the two wings.
    intercepts = {**RichEscort.intercepts,17:(((2,'APOC'),),False)}
    intercept_routes = {14:(77,78),15:(79,80),17:(81,82)}
    # Fixed power targets justify a standoff weapon. Keep the mobile
    # four-Rhino team on the opposite shore for the miner raid.
    flank_forces = {14:((1,'V3'),(3,'HTNK'))}
    # Patrol between the forward gun batteries. Loss of a frontline sentry
    # requests the second team on the inland approach, not at the player's rear.
    patrol_points = {
        **RichEscort.patrol_points,
        26:(43,89), 27:(31,91), 28:(39,81),
        29:(119,90), 30:(124,85),
        # Keep the delayed central patrol behind the narrow gun line.
        32:(79,67),
        # Move the second standing section of each road up to its batteries.
        55:(32,95), 56:(53,94), 62:(115,92), 63:(126,94),
        69:(83,95), 70:(87,97),
        60:(42,71), 61:(39,75),
        # The breach team shuttles between the guns and the inland approach.
        77:(36,87), 78:(40,78), 79:(121,87), 80:(130,78),
        81:(83,89), 82:(86,75),
    }
    production = replace(RichEscort.production,
        assaults=tuple(sector_assaults(RichEscort.production.assaults)),
        guards=tuple(replace(g,on_loss=('HTNK',43,99)) if g.rally==14 and g.station==60 else g
                     for g in RichEscort.production.guards) + (
            sea_patrol('West bay patrol',2,87,85), sea_patrol('East bay patrol',5,88,86)))

    # One local reaction element per lake, plus mobile escorts in the bays.
    # Keep destroyers on sonar duty even when a submarine pursues a decoy.
    mobile_subs = frozenset((
        (19,109),(33,114),(59,118),(104,117),(118,113),(134,117),
        (24,80),(59,86),(104,86),(139,81),
    ))

    naval_guards = {
        'DEST': (
            (11,114),(27,111),(37,115),(46,115),(54,117),(65,118),
            (102,117),(110,117),(121,114),(136,113),(139,116),(153,115),
        ),
        'SUB': (
            # Support the outer cruiser groups, leaving the player ports open.
            (19,109),(33,114),(46,113),(59,118),
            (104,117),(118,113),(134,117),(149,115),
            # Four separate lakes. Protect the cruiser groups near the guns.
            (13,83),(18,77),(24,80),(26,77),(28,73),(32,70),
            (50,83),(54,85),(59,86),(66,89),(71,93),(72,85),(73,80),(74,75),
            (97,76),(97,81),(97,92),(99,90),(104,86),(109,84),(111,86),(115,78),
            (132,85),(139,81),(144,69),(148,77),(153,66),(157,76),
        ),
    }


class RichSectorOnce(RichSector):
    """Same shores and patrol routes, one shipbuilding request per bay."""
    variant = 'rich-sector-once'
    title = '区域防守版 · 海湾单批造舰'
    header = RichSector.header.replace(RichSector.variant,variant)
    production = replace(RichSector.production,guards=tuple(
        replace(g,needs_shipyard=True,reinforce=False) if g.factory=='NAYARD' else g
        for g in RichSector.production.guards))


class RichSectorReady(RichSectorOnce):
    """Keep the shore fix and separate the last nine northern sentries from factory orders."""
    variant = 'rich-sector-ready'
    title = '区域防守版 · 三路独立补防'
    header = RichSectorOnce.header.replace(RichSectorOnce.variant,variant)
    # The two coasts and the northern APOCs already use the minezero flags.
    # Only eight original HTNK and one HTK still advertise themselves as available.
    armor_recruitment = RichSortie.armor_recruitment
    reserve_recruitment = RichSortie.reserve_recruitment


# Cover the seaward side of each group. Keep an independent reserve behind
# the two mobile pickets that were drawn away before the first cruiser alarm.
ESCORTS = {
    'DEST': RichSectorReady.naval_guards['DEST'] + (
        (12,117),(28,112),(48,116),(66,117),
        (90,117),(101,117),(113,114),(135,116),(154,118)),
    'SUB': RichSectorReady.naval_guards['SUB'] + (
        (11,117),(27,113),(46,117),(64,117),(66,116),
        (89,116),(103,117),(111,115),(119,111),(137,114),(154,116)),
    # These are on station from the opening. They cannot be recruited into
    # either new patrol, and cost no future yard or war factory requests.
    'HYD': ((25,113),(38,120),(44,114),(47,114),(52,115),(63,120),
            (103,119),(105,120),(107,116),(130,116),(133,115),(146,114)),
}
FALLBACK = {(74,116):(65,117),(72,117):(56,117)}


def covered_patrol(order):
    if order.factory!='NAYARD':
        return order
    cruisers = tuple((country,n,*FALLBACK.get((u,v),(u,v))) for country,n,u,v in order.on_attack)
    escorts = tuple((FRANCE if n=='DEST' else RichSectorReady.owner_at(NORTH,u),n,u,v)
                    for n,sites in ESCORTS.items() for u,v in sites
                    if v>=108 and (u<RichSectorReady.width/2)==(order.rally==2))
    return replace(order,on_attack=cruisers+escorts,needs_radar=True)


class RichSectorCover(RichSectorReady):
    """Local contact alarms, close escorts and a reserve against follow-up air raids."""
    variant = 'rich-sector-cover'
    title = '区域防守版 · 海空联防'
    header = RichSectorReady.header.replace(RichSectorReady.variant,variant)
    naval_guards = ESCORTS
    escort_alarm = True
    air_reinforcements = sector_air_defense()
    air_reinforcements[FRANCE]['AEGIS'] = tuple(
        FALLBACK.get(p,p) for p in air_reinforcements[FRANCE]['AEGIS'])
    production = replace(RichSectorReady.production,guards=tuple(
        covered_patrol(g) for g in RichSectorReady.production.guards))
