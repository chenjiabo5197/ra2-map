'''South Bay defense in depth, retaining the coordinated orders and friendly opening.'''
from dataclasses import replace

from ra2map.terrain import xy
from missions.levels.bay_patrols import AIR_REINFORCEMENTS, PATROL_POINTS, POSITIONS, RELOCATED
from missions.levels.rich_assault import RichAssault
from missions.levels.rich_start import FRANCE, NORTH
from missions.mechanics.defense import PerimeterPatrol
from missions.settings import GRAY
from missions.validators.common import require


def bounded_guards(guards):
    """Keep the first three requests at each post, then respond to local losses."""
    routes = {
        14: ((14,41), (55,56), (57,58)),
        15: ((15,42), (62,63), (64,65)),
        17: ((17,76), (69,70), (71,72)),
        16: ((43,), (44,), (45,)),
        24: ((47,), (48,), (49,)),
        25: ((51,), (52,), (53,)),
    }
    # Each event 48 belongs to exactly one original vehicle. A new team
    # never inherits its trigger. Keep these orders separate from attacks.
    reserves = {
        14: ((('HTNK',35,57),(59,)), (('HTK',48,68),(60,61))),
        15: ((('HTNK',142,55),(66,)), (('HTK',129,71),(67,68))),
        17: ((('APOC',87,51),(73,)), (('HTNK',82,68),(74,75))),
        16: ((('HTNK',81,29),(46,)),),
        24: ((('HTNK',27,58),(50,)),),
        25: ((('HTNK',132,51),(54,)),),
    }
    for g in guards:
        first = g.first_at or g.period
        for i,(station,*via) in enumerate(routes[g.rally]):
            yield replace(g,name=g.name if not i else f'{g.name} {i+1}',
                          first_at=None,period=None,once_at=first+i*g.period,
                          station=station,via=tuple(via))
        for i,(site,(station,*via)) in enumerate(reserves[g.rally],1):
            yield replace(g,name=f'{g.name} reserve {i}',first_at=None,period=None,
                          on_loss=site,station=station,via=tuple(via))


class RichDefense(RichAssault):
    variant = 'rich-defense'
    title = '纵深防守版 · 分区补防'
    air_reinforcements = AIR_REINFORCEMENTS
    header = RichAssault.header.replace('rich-assault',variant)
    # A full French chrono miner switched missions on this service depot.
    # Move it seven raw Y cells off the recorded return route, including rebuilds.
    outposts = [('NADEPT',80.5,42.5) if site==('NADEPT',77,46) else site
                for site in RichAssault.outposts]
    patrol_points = PATROL_POINTS
    production = replace(RichAssault.production,guards=tuple(bounded_guards(RichAssault.production.guards)))
    # Each road unlocks armor patrols. Inner borders send dogs from the
    # barracks, independently of the armor queue and of the initial response.
    perimeter_patrols = {
        14:PerimeterPatrol(180,((3,'HTNK'),),(26,27,28)),
        15:PerimeterPatrol(190,((3,'HTNK'),),(29,30,31)),
        17:PerimeterPatrol(220,((2,'TTNK'),),(32,33)),
        24:PerimeterPatrol(240,((2,'DOG'),),(34,35)),
        25:PerimeterPatrol(250,((2,'DOG'),),(36,37)),
        16:PerimeterPatrol(260,((2,'DOG'),),(38,39,40)),
    }
    # Native French construction only. Leave forward gun losses permanent.
    french_batteries = (('GTGCAN',39,66),('GTGCAN',45,70),('GTGCAN',78,65),
                        ('GTGCAN',87,55),('GTGCAN',121,65),('GTGCAN',128,76))

    def layout(self):
        masks = super().layout()
        # Locate patrols in existing clearings without changing forest scatter.
        self.points.update(self.patrol_points)
        return masks

    @classmethod
    def additional_sites(cls):
        for country,name,u,v,task in super().additional_sites():
            if name=='GTGCAN':
                u,v = RELOCATED.get((u,v),(u,v))
            yield country,name,u,v,task

    @classmethod
    def infill_sites(cls):
        for groups in (POSITIONS,cls.air_reinforcements):
            for country,types in groups.items():
                for name,sites in types.items():
                    task = None
                    if name in ('APOC','V3','HTNK','DOG'):
                        task = 'Area Guard'
                    elif name in ('HTK','AEGIS'):
                        # Hold the air approach instead of pursuing ground scouts.
                        task = 'Guard'
                    for u,v in sites:
                        yield country,name,u,v,task

    def rebuild_nodes(self,country=NORTH):
        nodes = super().rebuild_nodes(country)
        if country==FRANCE:
            nodes.extend((n,*xy(u,v,self.width)) for n,u,v in self.french_batteries)
        return nodes

    @classmethod
    def validator(cls,m,spec):
        from missions.simulation.defense import power
        result = super().validator(m,spec)
        for country,load,total in power(m,cls):
            require(total-load>2000,f'no spare power in {country}')
        return result


def independent_sentries(sites):
    # The shore escorts need HTK, the two northern follow-ups need APOC.
    # Keep the northern flak track and all rhinos on their previous settings.
    return {(kind,u,v):(0,0) for kind,u,v in sites
            if (kind=='HTK' and RichDefense.owner_at(NORTH,u)!=NORTH)
            or (kind=='APOC' and RichDefense.owner_at(NORTH,u)==NORTH)}


class RichEscort(RichDefense):
    """Compare nine sentries while supporting the player's rear economy."""
    variant = 'rich-escort'
    title = '纵深防守版 · 护航与天启'
    header = RichDefense.header.replace('rich-defense',variant)
    armor_recruitment = independent_sentries(RichDefense.armor)
    reserve_recruitment = independent_sentries(RichDefense.reserve_armor)
    player_oil = tuple((u,158) for u in (67,72,76,80,86,90,94,99))

    @classmethod
    def infill_sites(cls):
        yield from super().infill_sites()
        # Neutral until captured by an engineer. Keep the reserve lane at U=83 clear.
        for u,v in cls.player_oil:
            yield GRAY,'CAOILD',u,v,None
