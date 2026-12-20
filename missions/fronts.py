"""Three independent allied Soviet bases. A and B vary only the global AI switch."""
from .grand_bay import GrandBay
from .production import Assault, Production
from .snow_echo import RED, box, xy

WEST, EAST, NORTH = 'Arabs', 'Confederation', RED


class FrontProduction(Production):
    """One 50% purifier per base at start, then one on normal and two on hard."""

    def depot_groups(self):
        return (
            (WEST,'CAFARM02',3000,1,((30,50),(48,52),(37,39),(56,35))),
            (EAST,'CAFARM02',3000,1,((135,49),(108,48),(139,54),(146,39))),
            (NORTH,'CAFARM01',4000,1,((72,22),(94,31),(75,49),(95,40))),
        )


class Fronts(GrandBay):
    variant = 'fronts'
    enemy_countries = (NORTH,WEST,EAST)
    # Starting credits in hundreds. The difficulty grants follow the same ratio.
    funds = {WEST:60,EAST:60,NORTH:80}
    colors = {WEST:'Orange',EAST:'Purple',NORTH:'DarkRed'}
    # Neither coastal base owns the unique mission lab. Allow a surviving
    # construction yard to replace the reactor without that shared dependency.
    reactor_rules = GrandBay.reactor_rules+'\nPrerequisite=NACNST'
    oil_targets = {}
    scripted_miners = False
    outposts = [*GrandBay.outposts,('NACNST',35,47),('NACNST',139,41)]
    # Keep village footprints, reserving CAFARM01 exclusively for northern silos.
    neutral = [('CAHSE03' if n=='CAFARM01' else n,u,v) for n,u,v in GrandBay.neutral
               if n!='CAOILD' or (u,v) not in GrandBay.oil_targets.values()]
    # Only the first central breach gets immediate reinforcements. The two
    # coastal garrisons have no battle lab and request conventional armor.
    intercepts = {14:(((3,'HTNK'),),False),15:(((3,'HTNK'),),False),
                  17:(((2,'APOC'),),True)}
    production = FrontProduction(
        iq=5, credits=200, guards=GrandBay.production.guards,
        assaults=(
            Assault('West armor',0,1050,450,((4,'HTNK'),),recruitable=True),
            Assault('East armor',3,1200,450,((4,'HTNK'),),recruitable=True),
            Assault('West infantry',0,1110,450,((3,'E2'),(2,'FLAKT')),recruitable=True),
            Assault('East infantry',3,1260,450,((3,'E2'),(2,'SHK')),recruitable=True),
            Assault('North tesla',16,1470,600,((3,'TTNK'),),target=7),
            Assault('East escort',3,1740,600,((3,'HTNK'),(1,'HTK')),target=7,limit=1),
            Assault('North heavy',16,2080,600,((3,'APOC'),),target=6,limit=1),
            Assault('West escort',0,2320,600,((3,'HTNK'),(1,'HTK')),target=6,limit=1),
            Assault('North air',16,1890,1200,((2,'ZEP'),),target=2,limit=1,needs_lab=True),
            Assault('West miners raid',0,2770,900,((2,'HTNK'),),target=3,limit=1),
            Assault('East power raid',3,3140,900,((2,'HTNK'),),target=9,limit=1),
        ),
    )

    def __init__(self):
        super().__init__()
        # Preserve the original scatter sequence without placing northern oil.
        for site in GrandBay.oil_targets.values():
            self.protected.update(box(*xy(*site,self.width),2,2))

    @classmethod
    def owner_at(cls, side, u):
        if side!=RED:
            return side
        return WEST if u<62 else EAST if u>=100 else NORTH

    @classmethod
    def command_for(cls, waypoint):
        return {0:WEST,14:WEST,3:EAST,15:EAST,16:NORTH,17:NORTH}[waypoint]

    def configure_enemy(self, country, data):
        super().configure_enemy(country,data)
        data.update(Credits=self.funds[country],Color=self.colors[country],
                    Allies=','.join(c+' House' for c in self.enemy_countries))


class GlobalFronts(Fronts):
    variant = 'fronts-global'
    ignore_global_ai = False


class CoordinatedFronts(Fronts):
    """C: pair requests across houses, then alternate siege and heavy support."""
    variant = 'fronts-coordinated'
    # Rally site and starting miner coordinates. Tag the miners, not the ground.
    mine_posts = {
        18:((22,56),((23,52),(23,51))),
        19:((147,43),((146,45),(145,45))),
        20:((95,24),((93,21),)),
        21:((79,57),((74,58),)),
        22:((51,31),((53,30),)),
        23:((103,49),((101,49),)),
    }
    intercepts = {14:(((4,'HTNK'),),False),15:(((4,'HTNK'),),False),
                  17:(((2,'APOC'),),True)}
    # Attacking the west draws an eastern power raid, and vice versa for miners.
    flank_responses = {14:(3,9),15:(0,3)}
    production = FrontProduction(
        iq=5, credits=200, guards=Fronts.production.guards, miners_per_refinery=2,
        assaults=(
            Assault('West infantry',0,990,480,((3,'E2'),(2,'FLAKT')),recruitable=True),
            Assault('East infantry',3,990,480,((3,'E2'),(2,'SHK')),recruitable=True),
            Assault('West armor',0,1050,360,((5,'HTNK'),),recruitable=True),
            Assault('East armor',3,1050,360,((5,'HTNK'),),recruitable=True),
            Assault('North tesla',16,1410,720,((4,'TTNK'),),target=7),
            Assault('West siege',0,1455,720,((2,'V3'),),target=7,limit=1,priority=6),
            Assault('East siege',3,1455,720,((2,'V3'),),target=7,limit=1,priority=6),
            Assault('North heavy',16,1770,720,((4,'APOC'),),target=6,limit=1,priority=6),
            Assault('West escort',0,1830,720,((3,'HTNK'),(1,'HTK')),target=7,limit=1),
            Assault('East escort',3,1830,720,((3,'HTNK'),(1,'HTK')),target=6,limit=1),
            Assault('North air',16,1890,900,((3,'ZEP'),),target=2,limit=1,needs_lab=True,priority=7),
            Assault('West miners raid',0,2640,720,((3,'HTNK'),),target=3,limit=1),
            Assault('East power raid',3,2640,720,((2,'V3'),),target=9,limit=1,priority=6),
        ),
    )

    @classmethod
    def command_for(cls, waypoint):
        if waypoint in cls.mine_posts:
            rally,_ = cls.mine_posts[waypoint]
            return cls.owner_at(RED,rally[0])
        return super().command_for(waypoint)
