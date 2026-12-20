"""Snow Echo, Allied mission 01. Legacy coordinate and generate imports remain available."""
import math
from ra2map.terrain import box, near, uv, xy
from ra2map.placement import FOUNDATIONS
from .settings import BLUE, GRAY, LEGACY_HEADER, RED, TEMPLATE, OUTPUT_ROOT
from .core import Campaign, generate as generate_campaign

OUT = OUTPUT_ROOT / '01-雪原回声'
W, H = 84, 90
LOCAL = (3, 5, 78, 80)
# Trigger waypoints A/B/C and D/E/F use the same numbering as the scripts.
POINTS = {0:(14,31), 1:(18,41), 2:(20,51), 3:(67,32), 4:(57,42),
          5:(42,58), 6:(26,68), 7:(20,28), 8:(68,22), 9:(38,11),
          10:(45,21), 98:(23,69), 99:(24,69)}


class Mission(Campaign):
    # Old neutral oil/outpost sites straddle the snow-to-ice transition.
    foundation_surfaces = Campaign.foundation_surfaces + ('ice',)
    auto_harvest = False

    @classmethod
    def validator(cls,m,spec):
        from .verify_echo import inspect_echo
        return inspect_echo(m,spec,cls)

    @staticmethod
    def charts(spec,m,preview,paths,times):
        from .build_echo import board, defense_detail, enemy_detail
        from .registry import FRONT_KEYS
        fronts = next((mode for mode,key in FRONT_KEYS.items() if key==spec.key),None)
        yield '作战简报.png',board(m,paths,times,defense=spec.defense,fronts=fronts)
        if spec.defense:
            yield '南湾防线.png',defense_detail(m)
        if spec.large:
            yield '苏军据点.png',enemy_detail(m,fronts=fronts)

    number = 1
    header = LEGACY_HEADER
    seed = 24001
    progress = ('WestOffline','EastOffline','NorthOffline')
    width, height, local = W, H, LOCAL
    tree_density, scattered = .39, .015
    points = POINTS
    credits = 60
    reveal = (98,7,8,9,10)
    ridges = [(10,20,10,14),(27,17,10,8),(36,29,6,6),(56,20,8,8),
              (75,13,14,12),(11,59,10,12),(39,53,8,8),(63,64,14,10),
              (49,74,10,16),(72,77,12,10),(9,79,10,8)]
    base = [('GACNST',22,70),('GAPOWR',18,70),('GAPILE',24,66),('GAREFN',17,66),
            ('GAPILL',20,62),('GAPILL',29,68)]
    neutral = [('CAOILD',9,34),('CAOILD',62,54),('CAOILD',30,55),
               ('CATHOSP',53,32),('CAOUTP',38,48),('CAAIRP',51,63),
               ('CAHSE01',46,64),('CAHSE02',48,66),('CAHSE03',53,59),
               ('CAHSE04',19,45),('CAHSE02',21,47),('CAHSE01',13,35),
               ('CAHSE03',58,38),('CAHSE04',60,34),('CAFARM01',22,58)]
    vehicles = [('CMIN',14,67),('MTNK',24,61),('MTNK',26,62),('MTNK',28,63),
                ('FV',28,66),('FV',22,63)]
    infantry = [('ENGINEER',25,69),('ENGINEER',26,69),('SPY',24,71),
                ('E1',22,61),('E1',23,61),('E1',29,65),('E1',30,65)]
    deposits = [(11,68,4,False),(26,76,4,False),(27,52,3,True),
                (60,58,4,False),(37,43,2,True),(72,30,3,False),
                (11,30,3,False),(59,15,4,True),(54,67,3,False)]
    waves = [(95,0,[(5,'E2'),(2,'FLAKT')]),
             (185,3,[(3,'HTNK'),(1,'HTK')]),
             (310,0,[(4,'HTNK'),(2,'HTK')]),
             (445,3,[(2,'V3'),(4,'HTNK'),(2,'HTK')]),
             (600,0,[(2,'APOC'),(4,'HTNK')]),
             (615,3,[(3,'HTNK'),(2,'V3')])]
    # Soviet counterattacks after the opening: (name, timer, start waypoint, force).
    counterattacks = ()
    counter_routes = {}
    approaches = {0:(1,2,6),3:(4,5,6)}
    reserve = None
    cut_supply = False
    defenses = [
        ('NAHAND',16,27),('NALASR',18,32),('NALASR',23,30),('NAFLAK',20,24),
        ('NARADR',72,24),('NAFLAK',65,20),('NALASR',65,26),('TESLA',69,27),
        ('NAHAND',52,12),('NAWEAP',47,10),('NAFLAK',42,9),('NAFLAK',35,14),
        ('TESLA',41,14),('NALASR',33,11),('NAFLAK',48,21),('NAFLAK',42,21),
        ('TESLA',42,24),('TESLA',48,24),('TESLA',45,18),('NALASR',51,24),
        ('NALASR',40,21),('NALASR',25,32),('NALASR',57,34),
        ('NALASR',37,36),('NALASR',63,38)]
    armor = [('HTNK',16,33),('HTK',23,32),('HTNK',61,29),('HTNK',64,30),
             ('HTK',56,36),('HTNK',36,33),('HTNK',35,34),('APOC',45,26),
             ('HTNK',42,17),('HTNK',49,17),('HTK',34,14),('HTNK',58,13)]
    patrols = [(19,34),(25,31),(62,31),(56,32),(34,36),(51,25),(41,19),(35,16),(41,10)]
    dogs = [(43,26),(49,25),(67,26),(20,31),(40,13)]
    forests = [(7,10,9,12),(22,10,5,5),(10,27,4,7),(23,21,6,3),(30,29,4,5),
               (60,10,7,5),(76,22,7,9),(60,24,3,6),(51,29,3,5),
               (8,50,4,5),(20,54,4,6),(35,59,4,4),(49,53,5,3),
               (61,73,7,5),(71,68,5,6),(75,81,10,5),(36,78,8,6),
               (12,76,6,3),(6,63,3,5),(31,35,3,3),(68,56,3,5)]

    def highways(self):
        # A ring road. Straight sections and all four bends retain complete TMP footprints.
        self.stamp(306,59,54,3,4)
        self.stamp(303,98,54,4,3)
        self.stamp(302,59,114,4,3)
        self.stamp(305,99,113,3,4)
        for x in range(62,98):
            self.stamp(293,x,54,1,3)
        for x in range(63,99):
            self.stamp(293,x,114,1,3)
        for y in range(58,114):
            self.stamp(294,59,y,3,1)
        for y in range(57,113):
            self.stamp(294,99,y,3,1)

    def river(self):
        # Water samples define a continuous shoreline, leaving two highway crossings
        # and a narrow foot/vehicle route between the two central inlets.
        wet = set()
        for a, b in box(0,0,89,89):
            p = (2*a,2*b)
            u, v = uv(p)
            if not (0 <= u < W and 0 <= v < H):
                continue
            west = (u < 16 and 34 + .38*u < v < 47 + .23*u) or near((9,45),4.5,7,p)<1
            middle = (near((28,42),7.4,6,p) < 1 or near((24,38),4.6,6.2,p) < 1 or
                      near((31,47),4.0,4.4,p) < 1)
            east = (near((46,42),9.2,5.0,p) < 1 or near((43,38),5.1,6.8,p) < 1 or
                    near((49,47),6.2,5,p) < 1)
            gulf = (u>60 and 38 + 3*math.sin(u/4) < v < 50 + 4*math.sin(u/3.6))
            cove = near((73,55),5.6,8,p)<1 or near((76,34),4,6,p)<1
            if 33.5 <= u <= 39.5 and 33 <= v <= 52:
                continue
            if not (west or middle or east or gulf or cove):
                continue
            if ((50 <= p[1] <= 120 and min(abs(p[0]-60),abs(p[0]-100))<6) or
                (55 <= p[0] <= 105 and min(abs(p[1]-115),abs(p[1]-55))<6)):
                continue
            wet.add((a,b))
        self.stamp_water(wet)

    def place_objects(self):
        for name,u,v in self.base:
            self.structure(BLUE,name,u,v)
        for tag,(u,v) in enumerate([self.points[7],self.points[8],self.points[9]]):
            self.structure(RED,'NANRCT',u,v,f'0200000{tag}')
        self.structure(RED,'NATECH',*self.points[10],tag='02000003')
        for name,u,v in self.defenses:
            self.structure(RED,name,u,v)
        for name,u,v in self.neutral:
            self.structure(GRAY,name,u,v)

        self.deploy()

    def tree_zone(self,u,v):
        return not (34<=u<=39 and 32<=v<=51) and 4<u<80 and 6<v<84

    def reserve_objectives(self):
        for num, name in enumerate(('Reactor 1','Reactor 2','Reactor 3',
                                    'Lab lost','Outpost lost','Recover lab','Begin')):
            self.ids.claim(num, name)

    def register_objectives(self,trigger,act,wave_start):
        for j in range(3):
            actions = [act(56,j)]
            if self.cut_supply and j < 2:
                actions.extend(act(54,f'0100{wave_start+n:04d}',2)
                               for n,(_,start,_) in enumerate(self.waves)
                               if start == (0,3)[j])
            trigger(j, f'Reactor {j+1}', [(48,0)], actions)
        trigger(3,'Lab lost',[(48,0)],[act(68)])
        trigger(4,'Outpost lost',[(11,1)],[act(68)])
        # Building types use zero-based ordering, not the numeric keys of rules.ini.
        trigger(5,'Recover lab',[(36,0),(36,1),(36,2),(32,10)],
                [act(113,1),act(21,'EVA_MissionAccomplished',6),act(67)])
        trigger(6,'Begin',[(13,0)],[act(112,98,wp='CU'),act(21,'EVA_EstablishBattlefieldControl',6),
                                     *(act(17,j) for j in self.reveal)])


def generate(path,variant=Mission):
    return generate_campaign(path,variant)


if __name__ == '__main__':
    from .build_echo import build
    build()
