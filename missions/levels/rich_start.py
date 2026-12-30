"""Standalone South Bay scenario with 50,000 credits for each Soviet house."""
from ra2map.terrain import box, xy
from missions.mechanics.economy import DepotGroup
from missions.levels.grand_bay import GrandBay
from missions.mechanics.production import Assault, Production
from missions.settings import OUTPUT_ROOT, RED

OUT = OUTPUT_ROOT / 'AI富资金版'
RICH = 500  # Credits are stored in hundreds: 500 -> 50,000
WEST, EAST, NORTH = 'Arabs', 'Confederation', RED

DEPOTS = (
    DepotGroup(WEST,'CAFARM02',3000,1,((30,50),(48,52),(37,39),(56,35))),
    DepotGroup(EAST,'CAFARM02',3000,1,((135,49),(108,48),(139,54),(146,39))),
    DepotGroup(NORTH,'CAFARM01',4000,1,((72,22),(94,31),(75,49),(95,40))),
)


class RichStart(GrandBay):
    variant = 'rich-start'
    # Three starting budgets plus the difficulty-specific depot grants.
    economy_targets = (150000,160000,180000)
    enemy_countries = (NORTH,WEST,EAST)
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
    production = Production(
        depot_plan=DEPOTS,
        iq=5, credits=RICH, guards=GrandBay.production.guards, miners_per_refinery=2,
        assaults=(
            Assault('West infantry',0,990,480,((3,'E2'),(2,'FLAKT')),recruitable=True),
            Assault('East infantry',3,990,480,((3,'E2'),(2,'SHK')),recruitable=True),
            Assault('West armor',0,1050,360,((5,'HTNK'),),recruitable=True),
            Assault('East armor',3,1050,360,((5,'HTNK'),),recruitable=True),
            Assault('North tesla',16,1410,720,((4,'TTNK'),),target=7),
            Assault('West siege',0,1455,720,((2,'V3'),),target=7,limit=1,priority=6,
                    only_target_house_enemy=False),
            Assault('East siege',3,1455,720,((2,'V3'),),target=7,limit=1,priority=6,
                    only_target_house_enemy=False),
            Assault('North heavy',16,1770,720,((4,'APOC'),),target=6,limit=1,priority=6),
            Assault('West escort',0,1830,720,((3,'HTNK'),(1,'HTK')),target=7,limit=1),
            Assault('East escort',3,1830,720,((3,'HTNK'),(1,'HTK')),target=6,limit=1),
            Assault('North air',16,1890,900,((3,'ZEP'),),target=2,limit=1,needs_lab=True,priority=7),
            Assault('West miners raid',0,2640,720,((3,'HTNK'),),target=3,limit=1),
            Assault('East power raid',3,2640,720,((2,'V3'),),target=9,limit=1,priority=6),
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
        if waypoint in cls.mine_posts:
            rally,_ = cls.mine_posts[waypoint]
            return cls.owner_at(RED,rally[0])
        return {0:WEST,14:WEST,3:EAST,15:EAST,16:NORTH,17:NORTH}[waypoint]

    def configure_enemy(self, country, data):
        super().configure_enemy(country,data)
        data.update(Color=self.colors[country],
                    Allies=','.join(c+' House' for c in self.enemy_countries))

    @classmethod
    def charts(cls,spec,m,preview,paths,times):
        from missions.rendering.rich_start import briefing
        yield '作战说明.png',briefing(m,cls)
