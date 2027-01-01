'''South Bay defense in depth, retaining the coordinated orders and friendly opening.'''
from dataclasses import replace

from ra2map.terrain import xy
from missions.levels.bay_patrols import PATROL_POINTS, POSITIONS, RELOCATED
from missions.levels.rich_assault import RichAssault
from missions.levels.rich_start import FRANCE, NORTH
from missions.mechanics.defense import PerimeterPatrol
from missions.validators.common import require


def mobile_guards(guards):
    # Rotate the regular armor relief between the factory approaches and the
    # second line instead of concentrating every request on the same square.
    via = {14:(41,28),15:(42,31),17:(33,)}
    return tuple(replace(g,via=via.get(g.rally,())) for g in guards)


class RichDefense(RichAssault):
    variant = 'rich-defense'
    title = '纵深防守版'
    header = RichAssault.header.replace('rich-assault',variant)
    patrol_points = PATROL_POINTS
    production = replace(RichAssault.production,guards=mobile_guards(RichAssault.production.guards))
    # Each road unlocks armor patrols. Inner borders send dogs from the
    # barracks, independently of the armor queue and of the initial response.
    perimeter_patrols = {
        14:PerimeterPatrol(540,((3,'HTNK'),),(26,27,28)),
        15:PerimeterPatrol(570,((3,'HTNK'),),(29,30,31)),
        17:PerimeterPatrol(660,((2,'TTNK'),),(32,33)),
        24:PerimeterPatrol(720,((2,'DOG'),),(34,35)),
        25:PerimeterPatrol(750,((2,'DOG'),),(36,37)),
        16:PerimeterPatrol(780,((2,'DOG'),),(38,39,40)),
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
        for country,types in POSITIONS.items():
            for name,sites in types.items():
                for u,v in sites:
                    task = 'Area Guard' if name in ('APOC','V3','HTNK','DOG') else None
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
            require(total-load>(0 if country==FRANCE else 2000),f'no spare power in {country}')
        return result
