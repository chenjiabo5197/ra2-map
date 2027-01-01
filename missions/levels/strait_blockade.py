"""Strait Blockade. Protect the original Allied harbor and break four coastal defenses."""
import math

from missions.mechanics.economy import DepotGroup
from missions.mechanics.production import Assault, Garrison, Production
from missions.core import Campaign
from missions.mechanics.objectives import Objectives
from missions.settings import RED
from ra2map.terrain import box, uv, xy

WEST, NORTH = 'Arabs', RED


DEPOTS = (
    DepotGroup(WEST, 'CAFARM02', 5000, 1, ((23,41),(50,32),(53,42),(41,55))),
    DepotGroup(NORTH,'CAFARM01', 5000, 1, ((99,32),(128,27),(125,43),(148,33))),
)


class Mission02(Campaign):
    @classmethod
    def validator(cls,m,spec):
        from missions.validators.strait_blockade import inspect_strait
        inspect_strait(m,cls)

    @classmethod
    def charts(cls,spec,m,preview,paths,times):
        from missions.rendering.strait_blockade import briefing
        yield '作战简报.png',briefing(m,cls,preview)

    number = 2
    variant = 'default'
    header = '; Strait Blockade | Allied mission 02\n; Protect the harbor and destroy the coastal defenses and shipyard.\n\n'
    width, height, local = 184, 180, (6,10,172,160)
    seed = 24002
    credits = 80
    enemy_countries = (NORTH,WEST)
    rebuild_order = ('NANRCT','NACNST','NAWEAP','NAHAND','NAREFN','NADEPT','NARADR','NATECH','NAYARD')
    air_alert = 16
    depot_limit = 65
    alarm_origins = {14:6,15:13}
    goals = Objectives(
        destroy=(('NAYARD',7,'DockHit'),('TESLA',8,'BluffHit'),
                 ('TESLA',9,'PointHit'),('TESLA',10,'CapeHit')),
        protect=(('GAYARD',24,'Home port lost'),),
        reveal_on_loss=(('NANRCT',26,'WestBlackout',18),('NANRCT',27,'NorthBlackout',21)),
        victory='Blockade lifted',
    )
    points = {
        0:(25,73), 1:(47,95), 2:(66,114), 6:(76,124),  # west highway
        3:(92,65), 4:(85,87), 5:(113,107),             # inner channel
        11:(132,68), 12:(141,86), 13:(136,104),         # outer channel
        7:(111,57), 8:(55,83), 9:(83,52), 10:(151,57),
        14:(41,71), 15:(114,65), 16:(122,40), 17:(147,49),
        18:(24,51), 19:(54,28), 20:(95,28), 21:(150,44),
        26:(35,37), 27:(121,26), 24:(130,116), 25:(114,83),
        22:(156,111), 23:(143,113), 98:(126,135), 99:(127,135),
    }
    reveal = (98,24,6,7,8,9,10,25)
    approaches = {0:(1,2,6),3:(4,5),11:(12,13),22:(23,)}
    waves = (
        (180,0, ((6,'E2'),(2,'FLAKT'))),
        (300,3, ((1,'SUB'),)),
        (435,0, ((3,'HTNK'),(1,'HTK'))),
        (565,11,((2,'HYD'),(1,'SUB'))),
        (710,0, ((5,'HTNK'),(1,'HTK'))),
        (865,3, ((3,'SUB'),)),
    )
    # All action-80 waypoints fit in A..Z. The reserve joins the harbor from the east.
    reserve = (935, 22, ((2,'DEST'),(1,'AEGIS')))
    counterattacks = (('Armored reserve',1190,14,((1,'APOC'),(3,'HTNK'),(1,'HTK'))),)
    counter_routes = {14:(1,2,6)}
    alarm_lines = ((14,6,67,91),(15,58,177.5,72))
    naval_alarms = (15,)
    intercepts = {14:(((3,'HTNK'),),False),15:(((2,'SUB'),),False)}
    scripted_miners = False
    oil_targets = flank_responses = {}
    mine_posts = {
        18:(points[18],((23,48),(23,49))), 19:(points[19],((51,25),(52,25))),
        20:(points[20],((92,23),(92,24))), 21:(points[21],((153,39),(153,40))),
    }
    drills = ((17,48),(55,21),(87,22),(159,39),(109,139),(155,138))
    production = Production(
        depot_plan=DEPOTS,
        iq=5, credits=100, miners_per_refinery=2,
        assaults=(
            Assault('Column',0,1000,360,((4,'HTNK'),),recruitable=True),
            Assault('Wolfpack',3,1050,480,((2,'SUB'),),via=(4,5)),
            Assault('Motor rifles',0,1120,480,((4,'E2'),(2,'FLAKT')),recruitable=True),
            Assault('Screen',11,1290,480,((3,'HYD'),),via=(12,13)),
            Assault('Siege',0,1420,720,((2,'V3'),),target=7,limit=1,only_target_house_enemy=False),
            Assault('Bombardment',11,1670,960,((1,'DRED'),),target=6,limit=1,via=(12,13)),
            Assault('Heavy armor',0,1820,720,((2,'APOC'),),target=6,limit=1),
            Assault('Air raid',16,2010,1200,((1,'ZEP'),),target=2,limit=1,needs_lab=True),
            Assault('Cut ore',0,2330,720,((3,'HTNK'),),target=3,limit=1),
            Assault('Cut power',0,2690,720,((2,'V3'),),target=9,limit=1),
        ),
        guards=(
            Garrison('Bluff guard',14,'NAWEAP',((2,'HTNK'),(1,'HTK'))),
            Garrison('Port patrol',15,'NAYARD',((2,'HYD'),)),
            Garrison('Lab guard',16,'NAHAND',((4,'E2'),(2,'FLAKT'))),
            Garrison('Cape guard',17,'NAWEAP',((3,'HTNK'),)),
        ),
    )

    @classmethod
    def owner_at(cls,side,u):
        return WEST if side==RED and u<72 else side

    @classmethod
    def command_for(cls,wp):
        return WEST if wp in (0,14,18,19) else NORTH

    def configure_enemy(self,country,data):
        super().configure_enemy(country,data)
        data.update(Color='Orange' if country==WEST else 'DarkRed',
                    Allies=','.join(c+' House' for c in self.enemy_countries))

    base = (
        ('GAPILL',78,123),('GAPILL',75,127),('ATESLA',82,126),('ATESLA',78,130),
        ('GAPOWR',116,134),('GAPOWR',139,133),('GAPOWR',141,145),('GAPOWR',121,147),
        ('GAPILE',121,134),('GAWEAP',130,138),('GACNST',124,141),('GAAIRC',133,146),
        ('GAREFN',115,139),('GAREFN',148,138),('NASAM',126,127),('NASAM',135,127),
    )
    vehicles = (('MTNK',82,132),('MTNK',85,130),('MTNK',87,133),('MTNK',85,134),
                ('FV',88,131),('FV',128,129),('CMIN',112,139),('CMIN',151,138),
                ('DEST',124,111),('DEST',135,111),('LCRF',139,117))
    infantry = (('ENGINEER',124,132),('ENGINEER',125,132),('ENGINEER',126,132),
                ('SPY',120,138),('E1',79,126),('E1',78,128),('E1',82,129),
                ('E1',80,131),('E1',129,127),('E1',132,127))
    defenses = (
        ('NACNST',35,28),('NATECH',42,33),('NAWEAP',32,48),('NAWEAP',42,46),
        ('NAHAND',27,42),('NAHAND',38,59),('NAREFN',26,48),('NAREFN',48,25),
        ('NARADR',30,34),('NADEPT',36,42),('NAFLAK',24,37),('NAFLAK',39,29),
        ('NAFLAK',39,48),('NAFLAK',47,55),('NAFLAK',51,81),('NAFLAK',32,61),
        ('NALASR',21,52),('NALASR',33,54),('NALASR',43,60),('NALASR',47,77),
        ('NALASR',51,85),('NALASR',55,79),('NALASR',50,29),('NALASR',29,24),
        ('NACNST',112,25),('NATECH',117,34),('NARADR',108,39),('NADEPT',130,36),
        ('NAWEAP',105,31),('NAWEAP',138,39),('NAHAND',92,39),('NAHAND',143,44),('NAHAND',112,46),
        ('NAREFN',95,23),('NAREFN',150,39),('NAFLAK',95,33),('NAFLAK',109,43),
        ('NAFLAK',115,22),('NAFLAK',124,33),('NAFLAK',135,31),('NAFLAK',149,52),
        ('NAFLAK',83,48),('NAFLAK',153,45),('NAFLAK',116,46),('NALASR',112,42),
        ('NALASR',89,46),('NALASR',80,50),('NALASR',149,28),('NALASR',143,52),
        ('NALASR',155,54),('NALASR',157,44),('NALASR',104,21),('NALASR',127,41),
    )
    armor = (('HTNK',30,56),('HTNK',39,55),('HTK',45,59),('HTNK',42,64),
             ('HTNK',27,54),('HTK',50,78),('HTNK',47,84),('HTNK',52,80),
             ('APOC',38,35),('HTNK',53,31),('HTNK',80,46),('HTNK',88,49),
             ('HTK',90,42),('HTK',121,44),('APOC',114,39),('HTNK',134,42),
             ('HTNK',146,53),('HTK',154,51),('HTNK',148,46),('HTNK',97,29),
             ('HYD',103,58),('HYD',119,59),('SUB',98,63),('SUB',148,66))
    patrols = ((31,40),(41,50),(29,59),(35,64),(50,83),(47,75),(51,35),
               (83,50),(90,44),(114,44),(125,38),(133,34),(145,47),(151,54))
    dogs = ((35,32),(47,30),(45,56),(52,77),(86,51),(119,38),(148,51))
    neutral = (
        ('CAOILD',116,87),('CAAIRP',110,85),('CAHSE04',112,91),('CAHSE01',106,82),
        ('CAOILD',96,130),('CAOILD',63,104),('CAOILD',152,152),('CAOILD',38,149),
        ('CAOUTP',54,107),('CATHOSP',34,86),('CAHSE02',39,92),('CAHSE03',48,104),
        ('CAHSE01',54,98),('CAHSE04',44,101),('CAHSE03',29,89),('CAHSE01',25,84),
        ('CAHSE04',45,68),('CAHSE03',49,65),('CAHSE02',51,69),
        ('CAHSE02',100,128),('CAHSE01',103,132),('CAHSE04',148,156),
        ('CAHSE02',141,157),('CAHSE03',138,153),('CATHOSP',163,142),
        ('CAOUTP',66,147),('CAHSE02',56,151),('CAHSE03',59,154),
        ('CAHSE03',28,145),('CAHSE04',29,151),('CAHSE01',42,152),
        ('CAHSE04',74,32),('CAHSE02',75,37),('CAHSE01',79,34),
        ('CAHSE03',165,45),('CAHSE04',163,50),('CAHSE02',160,48),
    )
    deposits = (
        (17,48,5,False),(55,21,5,True),(87,22,5,True),(159,39,5,False),
        (109,139,5.4,False),(155,138,5.6,False),(143,162,4.5,True),
        (101,155,5,False),(166,149,4,True),(47,158,5,True),(23,141,5,False),
        (58,104,3.2,True),(17,86,4,False),(60,46,4,False),(133,21,4,False),
        (163,28,4,True),(86,41,3.3,False),
    )
    expansion_plots = ((112,128,152,162),(155,166,155,163))
    ridges = (
        (16,20,14,14),(24,29,8,8),(41,17,10,8),(72,18,10,8),
        (15,61,10,16),(51,54,8,8),(13,77,8,10),(60,34,8,10),
        (100,17,8,10),(132,48,10,8),(146,19,14,8),(170,37,10,10),
        (113,78,8,8),(18,155,14,16),(69,159,16,10),(90,157,12,14),
        (170,135,8,8),(133,161,8,10),
    )
    tree_density, scattered = .22,.0025
    forests = (
        (15,21,10,16),(28,15,12,6),(14,37,8,9),(43,18,8,7),(63,15,12,7),
        (65,35,10,9),(55,54,10,9),(49,45,5,6),(29,34,5,6),(35,59,6,6),
        (11,53,7,6),(16,64,9,10),(12,80,9,9),(17,100,11,10),(33,96,10,5),
        (48,69,7,5),(57,75,5,5),(54,108,9,5),(68,102,8,5),(46,116,7,4),
        (81,16,9,7),(96,16,7,7),(75,43,8,8),(95,44,6,7),(110,16,12,6),
        (122,45,6,6),(132,46,8,8),(142,18,8,10),(131,27,6,6),(152,26,8,8),
        (170,17,9,10),(171,39,10,12),(164,50,8,6),(111,78,9,6),(103,86,6,6),
        (120,89,5,8),(153,95,6,8),(76,69,7,5),(165,81,5,4),
        (16,143,9,12),(13,159,10,12),(34,165,14,7),(31,143,7,5),(57,148,9,10),
        (69,159,9,10),(88,159,10,12),(97,131,6,5),(103,161,6,7),(113,167,9,6),
        (136,161,6,8),(150,153,7,5),(169,130,9,11),(171,160,8,11),(163,141,6,5),
    )

    def __init__(self):
        super().__init__()
        for p in self.tiles:
            u,v = uv(p,self.width)
            if (abs(v-u-48)<=4 and 18<=u<=101 or 115<u<145 and 126<v<148 or
                    any(l<=u<=r and t<=v<=b for l,r,t,b in self.expansion_plots)):
                self.protected.add(p)
        for wp in (*range(7),*range(11,24),98):
            x,y = xy(*self.points[wp],self.width)
            self.protected.update(box(x-3,y-3,7,7))

    def tree_zone(self,u,v):
        return 7<u<177 and 11<v<169

    def highways(self):
        # The western switchback follows the causeway to the harbor suburbs.
        self.stamp(302,96,231,4,3)
        for x in range(100,242):
            self.stamp(293,x,231,1,3)
        self.stamp(430,242,231,1,3)
        for x,first,last in ((96,210,231),(183,278,310),(197,273,298)):
            self.stamp(431,x,first,3,1)
            for y in range(first+1,last):
                self.stamp(294,x,y,3,1)
            if x!=96:
                self.stamp(433,x,last,3,1)
        for x,y,length in ((109,119,46),(163,81,29),(233,219,27)):
            self.stamp(432,x,y,1,3)
            for a in range(x+1,x+length):
                self.stamp(293,a,y,1,3)
            self.stamp(430,x+length,y,1,3)

    def river(self):
        wet = set()
        span = (self.width+self.height)//2+2
        for a,b in box(0,0,span,span):
            u,v = uv((2*a,2*b),self.width)
            if not (-5<u<self.width+5 and -5<v<self.height+5):
                continue

            def oval(x,y,w,h):
                return ((u-x)/w)**2+((v-y)/h)**2<1

            top = (52 + 3*math.sin((u-65)/8) + 1.4*math.sin(u/4)
                   + 11*math.exp(-((u-152)/14)**2))
            bottom = 123 + 3*math.sin((u-117)/7) + 1.3*math.cos(u/3)
            islands = (oval(112,85,14,14) or oval(119,88,10,8) or oval(106,79,7,6)
                       or oval(156,94,7,10) or oval(165,80,5,5) or oval(74,70,6,6))
            inlet = (u>60+3*math.sin(v/5) and top<v<min(bottom,u+41.5)
                     or oval(68,61,8,13) or oval(171,116,12,12))
            lagoon = (v>max(108+5*math.sin(u/7),u+54.5) and
                      v<130+4*math.cos(u/7)+9*math.exp(-((u-76)/17)**2))
            if (inlet and not islands or lagoon or oval(16,117,16,15)
                    or oval(41,122,12,12) or oval(12,37,6,7)
                    or oval(68,48,7,8) or oval(172,60,9,12)
                    or oval(81,147,6,4) or oval(102,120,9,5)):
                wet.add((a,b))
        # Resolve checkerboard masks before stamping 2x2 shores.
        for a,b in sorted(wet):
            for dy in (-1,1):
                if (a+1,b+dy) in wet and (a+1,b) not in wet and (a,b+dy) not in wet:
                    wet.add((a+1,b))
        self.stamp_water(wet)
