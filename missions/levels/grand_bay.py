"""Snow Echo, Allied mission 01: defend South Bay and capture the Soviet lab."""
import math

from ra2map.placement import PADS, anchor
from ra2map.terrain import box, uv, xy
from missions.core import Campaign
from missions.settings import BLUE, GRAY, LEGACY_HEADER, OUTPUT_ROOT, RED
from missions.mechanics.production import Assault, Garrison, Production

OUT = OUTPUT_ROOT / '01-雪原回声-大地图防守反击'


class GrandBay(Campaign):
    number = 1
    header = LEGACY_HEADER
    seed = 24001
    progress = ('WestOffline','EastOffline','NorthOffline')
    foundation_surfaces = Campaign.foundation_surfaces + ('ice',)
    auto_harvest = False
    variant = 'large'
    width, height, local = 168, 180, (6,10,156,160)
    expansion_plots = [(59,76,147,157),(103,116,143,151)]
    reveal = (98,6,7,8,9,10,12)
    depot_limit = 65
    credits = 80
    # Event 13 parameters. Never spawn two lanes together. No siege launchers at the gate.
    waves = [
        (165,0,[(6,'E2'),(2,'FLAKT')]),
        (295,3,[(3,'HTNK'),(1,'HTK')]),
        (430,0,[(4,'HTNK'),(2,'HTK')]),
        (570,3,[(5,'HTNK'),(1,'HTK')]),
        (720,0,[(1,'APOC'),(4,'HTNK')]),
        (875,3,[(2,'APOC'),(4,'HTNK'),(1,'HTK')]),
    ]
    reserve = (960,12,[(2,'SREF'),(2,'MTNK')])
    approaches = {0:(1,2,11,6), 3:(4,5,11,6), 12:(13,)}
    counter_routes = {16:(11,6),17:(11,6)}
    counterattacks = (
        ('North ridge counterattack',800,16,
         ((3,'HTNK'),(1,'HTK'))),
        ('Lab counterattack',1350,17,
         ((1,'APOC'),(2,'HTNK'),(1,'HTK'))),
    )
    air_alert = miner_rally = 16
    oil_rallies = {18:14,19:15,20:16}
    scripted_miners = True
    mine_posts = {}
    flank_responses = {}
    # Force and delivery method on first entry. True selects a one-shot reinforcement.
    intercepts = {wp:(((2,'APOC'),),False) for wp in (14,15,17)}
    oil_targets = {18:(21,57),19:(151,54),20:(100,26)}
    # One alarm per northern approach, beyond the opening defensive perimeter.
    alarm_lines = ((14,36,57,72),(15,116,140,72),(17,73,93,74))
    production = Production(
        iq=5, credits=200,
        # Two Soviet silos, two more on normal/hard and four more on hard.
        depots=((30,50),(135,49),(72,21),(96,40),(56,35),(108,48),(78,53),(77,25)),
        assaults=(
            # Smaller, mostly single-type teams leave factories sooner. Later
            # attacks choose defenses and factories rather than adding escorts.
            Assault('West armor',0,1050,450,((4,'HTNK'),)),
            Assault('East armor',3,1200,450,((4,'HTNK'),)),
            Assault('West infantry',0,1110,450,((3,'E2'),(2,'FLAKT'))),
            Assault('East infantry',3,1260,450,((3,'E2'),(2,'SHK'))),
            Assault('West tesla',0,1470,600,((3,'TTNK'),),target=7),
            Assault('East tesla',3,1740,600,((3,'TTNK'),),target=7),
            Assault('West heavy',0,2080,600,((3,'APOC'),),target=6,limit=1),
            Assault('East heavy',3,2320,600,((3,'APOC'),),target=6,limit=1),
            Assault('North air',16,1890,1200,((1,'ZEP'),),target=2,limit=1,needs_lab=True),
            # A late raid on logistics and another on power, one active team each.
            Assault('West miners raid',0,2770,900,((2,'HTNK'),),target=3,limit=1),
            Assault('East power raid',3,3140,900,((2,'TTNK'),),target=9,limit=1),
        ),
        guards=(
            Garrison('West sentries',14,'NAHAND',((4,'E2'),(2,'FLAKT'))),
            Garrison('East sentries',15,'NAWEAP',((3,'HTNK'),)),
            Garrison('HQ sentries',16,'NAHAND',((4,'E2'),(2,'FLAKT'))),
            Garrison('Lab sentries',17,'NAWEAP',((2,'HTNK'),(1,'HTK'))),
        ),
    )
    rallies = {14:(41,56),15:(134,52),16:(82,31),17:(85,56)}
    miners = [(23,52),(23,51),(146,45),(145,45),(93,21),(74,58),(53,30),(101,49)]
    drills = [(20,54),(149,45),(97,23),(69,55),(55,24),(104,55)]
    reserve_recruitment = {}  # Per-site overrides, as for the original armor.
    reserve_armor = [
        ('HTNK',34,58),('HTNK',39,53),('HTNK',128,53),('HTNK',132,57),
        ('HTNK',69,28),('APOC',88,29),('HTNK',81,61),('APOC',88,59),
        ('HTNK',58,34),('HTNK',102,56),('HTK',43,54),('HTK',125,51),
    ]
    sentries = [(42,58),(42,57),(24,58),(25,58),(129,55),(131,55),(140,57),(141,57),
                (70,28),(71,28),(93,27),(94,27),(79,63),(80,63),(88,58),(89,59)]
    points = {
        0:(45,62),1:(36,83),2:(52,104),3:(134,63),4:(128,81),5:(106,103),
        6:(82,121),7:(32,51),8:(138,45),9:(76,22),10:(87,44),
        11:(82,111),12:(83,154),13:(83,136),98:(82,132),99:(82,133),
    }

    # Reserve an unobstructed central corridor and two separate refinery aprons.
    base = [
        ('GAPILL',80,122),('GAPILL',84,122),('ATESLA',80,125),('ATESLA',84,125),
        ('GAPOWR',75,130),('GAPOWR',89,130),('GAPOWR',92,143),
        ('GAPILE',78,130),('GAWEAP',87,133),('GACNST',78,138),
        ('GAREFN',69,137),('GAREFN',96,137),('GAAIRC',74,143),
    ]
    vehicles = [
        ('MTNK',80,128),('MTNK',84,128),('MTNK',79,129),('MTNK',85,129),
        ('FV',78,127),('FV',86,127),('CMIN',66,138),('CMIN',99,137),
    ]
    infantry = [
        ('E1',81,123),('E1',84,123),('E1',81,124),('E1',83,124),
        ('E1',79,126),('E1',85,126),('ENGINEER',76,134),('ENGINEER',77,134),
        ('ENGINEER',78,134),('SPY',75,137),
    ]

    # Military clusters are sized for the units they contain, not scaled-up footprints.
    defenses = [
        ('NAHAND',27,51),('NALASR',28,56),('NALASR',36,54),('NAFLAK',33,46),
        ('NAFLAK',26,47),('NALASR',38,49),('NALASR',32,59),
        ('NARADR',144,45),('NAFLAK',137,40),('NAFLAK',144,49),
        ('NALASR',133,44),('TESLA',136,51),('NALASR',143,53),
        ('NAHAND',82,21),('NAWEAP',88,20),('NAFLAK',79,17),('NAFLAK',70,23),
        ('TESLA',79,27),('NALASR',71,18),('NALASR',74,28),('NALASR',90,26),
        ('NAFLAK',92,42),('NAFLAK',82,42),('TESLA',83,48),('TESLA',92,48),
        ('TESLA',87,39),('NALASR',95,45),('NALASR',80,45),
        ('NALASR',51,61),('NALASR',49,65),('NALASR',122,62),
        ('NALASR',132,69),('NALASR',80,69),('NALASR',87,69),
    ]
    # Add to existing clearings without rerolling the surrounding forests or ore.
    outposts = [
        # West bank: refinery at the ore field, repair and production by the road.
        ('NAREFN',25,53),('NAWEAP',41,48),('NADEPT',37,43),('NARADR',29,44),
        ('NAHAND',46,55),('NAFLAK',43,52),('NALASR',23,55),('NALASR',34,41),('NAFLAK',37,61),
        # East bank: a workshop behind the garrison and barracks towards the junction.
        ('NAREFN',144,41),('NAWEAP',128,44),('NADEPT',134,38),('NAHAND',140,49),
        ('NAHAND',129,57),('NAFLAK',128,51),('NALASR',130,42),('NALASR',147,54),('NAFLAK',139,58),
        # Northern headquarters and gem refinery. Keep the three reactors as sole suppliers.
        ('NAREFN',91,23),('NAWEAP',69,19),('NAHAND',68,26),('NACNST',83,13),
        ('NADEPT',84,26),('NARADR',74,16),('NALASR',94,25),('NAFLAK',92,16),('NALASR',66,22),
        # Laboratory perimeter and the central valley, leaving room for engineers.
        ('NAWEAP',97,47),('NADEPT',77,46),('NARADR',87,34),('NAHAND',97,42),
        ('NAHAND',84,61),('NAREFN',77,58),('NAFLAK',90,63),
        # Expansion mines in the north, branch factories and defenses on the return route.
        ('NAREFN',54,33),('NAREFN',101,46),('NAWEAP',39,58),('NAWEAP',135,57),
        ('NAHAND',59,31),('NAHAND',106,56),('NAFLAK',50,28),('NAFLAK',104,57),
        ('TESLA',43,59),('TESLA',125,54),('TESLA',84,64),('TESLA',85,31),
        ('NALASR',57,32),('NALASR',103,58),('NALASR',39,62),('NALASR',129,54),
        ('NADEPT',82,58),('NALASR',88,62),
    ]
    armor = [
        ('HTNK',27,58),('HTK',38,56),('HTNK',35,57),
        ('HTNK',132,51),('HTNK',142,55),('HTK',136,55),
        ('HTK',129,71),('HTNK',86,67),('HTNK',82,68),('HTK',48,68),
        ('APOC',87,51),('HTNK',83,39),('HTNK',92,39),('HTK',73,25),
        ('HTNK',87,25),('HTNK',81,29),
    ]
    patrols = [(27,55),(39,54),(132,54),(140,53),(82,70),(92,49),(80,40),
               (74,26),(81,17),(46,69),(128,70),(91,27)]
    dogs = [(86,49),(94,47),(137,52),(32,55),(78,24)]

    # Reserve the original pads during scatter, then clear the road and convoy.
    late_neutral = {('CATHOSP',56,58):(56,57), ('CAOUTP',81,86):(81,91)}
    neutral = [
        # Southern industrial basin and satellite settlements.
        ('CAOILD',66,145),('CAOILD',32,152),('CAOILD',130,146),
        ('CAHSE01',44,145),('CAHSE03',45,149),('CAFARM01',40,151),
        ('CAHSE04',121,145),('CAHSE02',126,147),('CAFARM01',125,141),
        # Foothold on the north bank and two towns at the road exits.
        ('CAAIRP',91,104),('CAOUTP',75,102),('CAOILD',58,105),
        ('CAHSE01',75,106),('CAHSE02',79,106),('CAHSE04',86,106),
        ('CAHSE03',95,105),('CAHSE02',98,106),('CAFARM01',69,105),
        ('CAHSE04',41,88),('CAHSE02',46,92),('CAHSE01',39,96),
        ('CAHSE02',44,100),('CAHSE04',35,93),('CAOILD',27,99),
        ('CAHSE03',116,96),('CAHSE04',121,93),('CAHSE02',124,98),
        ('CAHSE01',113,103),('CAHSE03',129,95),('CAOILD',138,103),
        # Forward tech buildings on the way to each objective.
        ('CATHOSP',56,58),('CATHOSP',109,63),('CAOUTP',81,86),
        ('CAOILD',21,57),('CAOILD',151,54),('CAOILD',100,26),
        ('CAHSE04',49,47),('CAHSE01',52,50),('CAFARM01',52,44),
        ('CAHSE02',116,44),('CAHSE02',122,46),('CAFARM01',118,39),
        ('CAHSE02',66,32),('CAHSE04',63,29),('CAHSE01',107,35),
    ]
    deposits = [
        (61,138,5.5,False),(104,137,5.6,False),(94,151,4.2,True),
        (39,159,5,False),(116,155,5,False),(134,138,4,True),(31,142,3.8,True),
        (55,99,4.2,True),(109,97,4,False),(87,92,3,True),(26,105,4,False),
        (135,98,4,True),(18,52,4,False),(149,48,4,False),(69,58,4.5,False),
        (102,53,3.6,True),(98,20,4.8,True),(55,27,4.0,False),
    ]
    ridges = [
        (19,17,10,12),(30,32,24,10),(45,21,10,16),(62,19,8,12),
        (111,20,10,16),(132,25,22,12),(153,18,10,18),
        (17,41,10,14),(61,38,12,10),(74,54,10,8),(92,56,8,10),
        (109,43,14,10),(150,34,14,8),
        (15,98,8,10),(64,103,8,8),(100,103,6,6),(147,99,10,8),
        (15,155,14,18),(50,158,10,18),(108,163,14,8),(148,155,18,10),
    ]
    tree_density, scattered = .18,.003
    forests = [
        (10,17,11,19),(20,18,12,7),(26,29,13,7),(42,37,6,9),(51,14,9,7),
        (63,24,5,9),(72,14,6,5),(90,15,7,5),(110,14,11,8),(126,27,12,6),
        (150,22,13,13),(157,39,6,10),(12,48,7,13),(23,43,7,8),
        (46,43,5,5),(60,51,5,10),(69,38,6,5),(73,62,7,4),(97,61,8,7),
        (108,48,5,6),(115,35,6,7),(126,55,6,6),(151,57,9,5),
        (15,94,12,7),(25,107,9,6),(48,109,8,4),(63,99,7,5),(78,93,4,6),
        (100,101,5,5),(125,105,8,5),(148,102,13,8),(156,90,9,8),
        (11,140,8,12),(22,157,11,9),(38,165,12,7),(53,156,6,8),
        (67,166,10,6),(83,164,7,4),(103,164,9,7),(121,164,7,6),
        (145,161,13,10),(157,146,8,14),(51,132,8,4),(114,132,6,5),
        (57,147,4,5),(144,136,6,7),(26,138,5,6),(35,132,6,5),
    ]

    def __init__(self):
        super().__init__()
        self.neutral = [site for site in self.neutral if site not in self.late_neutral]
        for name,u,v in self.late_neutral:
            self.protected.update(box(*anchor(name,u,v,self.width),*PADS[name]))
        # The rallies are fitted to existing clearings after the original random layout.
        self.points = {**self.points,**self.rallies,**self.oil_targets}
        # Hold two large contiguous plots for the player, and clear the rally corridor.
        for p in self.tiles:
            u,v = uv(p,self.width)
            if ((76<=u<=88 and 108<=v<=158) or (50<=u<=111 and 102<=v<=114) or
                (65<=u<=100 and 128<=v<=142) or
                any(l<=u<=r and t<=v<=b for l,r,t,b in self.expansion_plots)):
                self.protected.add(p)
        for k in (0,3,12,13):
            x,y = xy(*self.points[k],self.width)
            self.protected.update(box(x-3,y-3,7,7))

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

    def layout(self):
        masks = super().layout()
        for site in self.rallies.values():
            x,y = xy(*site,self.width)
            self.protected.update(box(x-1,y-1,3,3))
        self.place_drills()
        self.place_miners()
        if any(site not in self.reserve_armor for site in self.reserve_recruitment):
            raise ValueError('reserve recruitment override needs a preplaced reserve')
        for name,u,v in self.reserve_armor:
            self.unit(RED,name,u,v,recruitment=self.reserve_recruitment.get((name,u,v),(1,0)))
        for i,(u,v) in enumerate(self.sentries):
            self.unit(RED,'FLAKT' if i%2 else 'E2',u,v,foot=True,recruitment=self.sentry_recruitment)
        self.production.place_depots(self)
        for (name,_,_),site in self.late_neutral.items():
            self.structure(GRAY,name,*site)
        return masks

    def tree_zone(self,u,v):
        return 7<u<161 and 11<v<169 and not (80<=u<=88 and 65<=v<=108)

    def highways(self):
        # Main road, two branch junctions to the garrisons, and two suburban roads.
        self.stamp(306,119,109,3,4)
        self.stamp(303,208,109,4,3)
        self.stamp(302,119,219,4,3)
        self.stamp(299,119,179,3,3)
        self.stamp(300,177,109,3,3)
        for y in range(113,219):
            if not 179<=y<=181:
                self.stamp(294,119,y,3,1)
        for x in range(122,208):
            if not 177<=x<=179:
                self.stamp(293,x,109,1,3)
        for x in range(123,164):
            self.stamp(293,x,219,1,3)
        self.stamp(430,164,219,1,3)
        for y in range(112,174):
            self.stamp(294,209,y,3,1)
        self.stamp(433,209,174,3,1)
        self.stamp(432,92,179,1,3)
        for x in range(93,119):
            self.stamp(293,x,179,1,3)
        for y in range(82,109):
            self.stamp(294,177,y,3,1)
        for center,first,last in [(190,237,266),(258,179,194)]:
            for y in range(first,last):
                self.stamp(294,center-1,y,3,1)
            self.stamp(433,center-1,last,3,1)

    def river(self):
        # Wet vertices of each 2x2 shore tile. Short branches form inlets, with
        # connected snow corridors at the two highways and the central valley.
        wet = set()
        span = (self.width+self.height)//2+2
        for a,b in box(0,0,span,span):
            x,y = 2*a,2*b
            u,v = uv((x,y),self.width)
            if not -4<u<172 or not 0<v<178:
                continue
            def lake(cx,cy,rx,ry):
                return ((u-cx)/rx)**2 + ((v-cy)/ry)**2 < 1
            # The choke keeps the small map's width, independent of map scale.
            upper = 115 + 1.7*math.sin((u-71)/6) + 1.1*math.sin(u/3)
            if 53<=u<=112:
                upper = max(upper,115.5+math.sin(u/4))
            lower = 125 + 1.5*math.sin(u/5) + .9*math.sin(u/3)
            if u<50 or u>118:
                upper -= 3.5
                lower += 4
            south = (upper<=v<=lower or lake(18,120,15,12) or lake(148,122,17,12)
                     or lake(47,120,9,10) or lake(118,118,11,9))
            if south and not 78.5<u<86.5:
                wet.add((a,b))
                continue
            if (min(abs(x-120),abs(x-210))<8 and 103<y<227 or
                min(abs(y-110),abs(y-220))<8 and 113<x<217):
                continue
            if 78<=u<=90 and 61<v<107:
                continue
            if (u<37 and 69+5*math.sin(u/6)<v<86+4*math.sin(u/8)
                    or lake(15,69,9,8) or lake(29,76,13,10)
                    or lake(62,82,18,12) or lake(53,75,10,10) or lake(71,89,8,11)
                    or lake(64,72,8,8) or lake(96,76,9,11) or lake(106,82,15,11)
                    or lake(98,91,8,8) or lake(116,75,9,7)
                    or u>122 and 70+3*math.cos(u/7)<v<87+5*math.sin(u/4)
                    or lake(147,73,9,11) or lake(132,84,12,7)
                    or lake(11,29,6,10) or lake(150,66,10,5)
                    or lake(16,137,9,6) or lake(138,161,6,5)):
                wet.add((a,b))
        # A diagonal-only wet pair has no matching shore tile. Open one corner.
        for a,b in sorted(tuple(wet)):
            if (a+1,b) not in wet:
                for dy in (-1,1):
                    if (a+1,b+dy) in wet and (a,b+dy) not in wet:
                        wet.add((a+1,b))
        self.stamp_water(wet)

    def landscape(self):
        super().landscape()
        for p,t in self.tiles.items():
            u,v = uv(p,self.width)
            if t['index']==0 and 80.5<=u<=83.5 and 110<=v<=136:
                self.set_tile(p,734)

    def reserve_objectives(self):
        for num, name in enumerate(('Reactor 1','Reactor 2','Reactor 3',
                                    'Lab lost','Outpost lost','Recover lab','Begin')):
            self.ids.claim(num, name)

    def register_objectives(self,trigger,act,wave_start):
        for j in range(3):
            # Record progress without cancelling orders if the reactor is rebuilt.
            trigger(j, f'Reactor {j+1}', [(48,0)], [act(56,j)])
        trigger(3,'Lab lost',[(48,0)],[act(68)])
        trigger(4,'Outpost lost',[(11,1)],[act(68)])
        # Building types use zero-based ordering, not the numeric keys of rules.ini.
        trigger(5,'Recover lab',[(36,0),(36,1),(36,2),(32,10)],
                [act(113,1),act(21,'EVA_MissionAccomplished',6),act(67)])
        trigger(6,'Begin',[(13,0)],[act(112,98,wp='CU'),act(21,'EVA_EstablishBattlefieldControl',6),
                                     *(act(17,j) for j in self.reveal)])

    @classmethod
    def validator(cls,m,spec):
        from missions.validators.grand_bay import inspect_echo
        return inspect_echo(m,cls)

    @staticmethod
    def charts(spec,m,preview,paths,times):
        from missions.rendering.grand_bay import board, defense_detail, enemy_detail
        yield '作战简报.png',board(m,paths,times)
        yield '南湾防线.png',defense_detail(m)
        yield '苏军据点.png',enemy_detail(m)
