"""South Bay with four independent economies and overlapping artillery batteries."""
from ra2map.placement import FOUNDATIONS, PADS, anchor
from ra2map.terrain import box, xy
from missions.levels.bay_defenses import (AIR_SCREEN, CORE, CRUISERS, FORTIFICATIONS, FRENCH_BASE,
                                         FRENCH_GUARDS, FRENCH_MINERS, POSTS, RESERVES)
from missions.mechanics.defense import Garrison
from missions.mechanics.economy import DepotGroup, rebuild_nodes
from missions.levels.grand_bay import GrandBay
from missions.mechanics.production import Assault, Production
from missions.settings import GRAY, OUTPUT_ROOT, RED

OUT = OUTPUT_ROOT / 'AI富资金版'
RICH = 2_000  # Credits are stored in hundreds, per independent AI house.
WEST, EAST, NORTH = 'Arabs', 'Confederation', RED
FRANCE = 'French'

DEPOTS = (
    DepotGroup(WEST,'CAFARM02',3000,1,((30,50),(48,52),(37,39),(56,35))),
    DepotGroup(EAST,'CAFARM02',3000,1,((135,49),(108,48),(139,54),(146,39))),
    DepotGroup(NORTH,'CAFARM01',4000,1,((72,22),(94,31),(75,49),(95,40))),
)


class RichStart(GrandBay):
    variant = 'rich-start'
    # Only the original three commands draw the difficulty-specific grants.
    economy_targets = (800_000,810_000,830_000)
    sentry_recruitment = (0,0)
    enemy_countries = (NORTH,WEST,EAST,FRANCE)
    colors = {WEST:'Orange',EAST:'Purple',NORTH:'DarkRed',FRANCE:'Gold'}
    french_rebuild = ('GACNST','GAPOWR','GAREFN','GAPILE','GAWEAP','GAAIRC')
    french_miners = FRENCH_MINERS
    # Neither coastal base owns the unique mission lab. Allow a surviving
    # construction yard to replace the reactor without that shared dependency.
    reactor_rules = GrandBay.reactor_rules+'\nPrerequisite=NACNST'
    oil_targets = {}
    scripted_miners = False
    outposts = [('NAWEAP',128,44) if site==('NAWEAP',128,45) else site
                for site in GrandBay.outposts] + [('NACNST',35,47),('NACNST',139,41)]
    # Keep the full hospital and outpost footprints off the convoy routes.
    late_neutral = {('CATHOSP',56,58):(56,57), ('CAOUTP',81,86):(81,91)}
    strict_foundations = True
    # Keep village footprints, reserving CAFARM01 exclusively for northern silos.
    neutral = [('CAHSE02' if (u,v)==(116,44) else 'CAHSE03' if n=='CAFARM01' else n,u,v)
               for n,u,v in GrandBay.neutral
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
    # Each base has its own inner perimeter, independent of the road used to enter.
    rallies = {**GrandBay.rallies,24:(34,50),25:(137,48)}
    alarm_lines = ((14,6,74.5,106), (15,95.5,161.5,106), (17,75,95,106),
                   (24,15,51,35,64), (25,118,153,32,64), (16,62,99,10,38))
    alarm_origins = {24:6,25:6,16:6}
    intercepts = {14:(((4,'HTNK'),),False),15:(((4,'HTNK'),),False),
                  17:(((2,'APOC'),),True), 24:(((4,'HTNK'),),False),
                  25:(((4,'HTNK'),),False), 16:(((2,'APOC'),),False)}
    rebuild_order = ('NANRCT','NACNST','NAPOWR','NAWEAP','NAHAND','NAREFN','NADEPT','NARADR')
    core_defenses = CORE
    reinforcements_at_start = ((FORTIFICATIONS,None),(POSTS,'Guard'),(RESERVES,'Area Guard'),
                               (AIR_SCREEN,'Guard'))
    # Attacking the west draws an eastern power raid, and vice versa for miners.
    flank_responses = {14:(3,9),15:(0,3)}
    production = Production(
        depot_plan=DEPOTS, without_depots=(FRANCE,),
        iq=5, credits=RICH, miners_per_refinery=2,
        guards=(
            Garrison('West armor post',14,'NAWEAP',((3,'HTNK'),),period=510,
                     attack_base_threats=False,priority=6),
            Garrison('East armor post',15,'NAWEAP',((3,'HTNK'),),period=570,
                     attack_base_threats=False,priority=6),
            Garrison('HQ sentries',16,'NAHAND',((4,'E2'),(2,'FLAKT')),period=660,
                     attack_base_threats=False),
            Garrison('Lab sentries',17,'NAWEAP',((2,'HTNK'),(1,'HTK')),period=630,
                     attack_base_threats=False,priority=6),
            Garrison('West inner post',24,'NAHAND',((4,'E2'),(2,'FLAKT')),period=750,
                     attack_base_threats=False),
            Garrison('East inner post',25,'NAHAND',((4,'E2'),(2,'FLAKT')),period=810,
                     attack_base_threats=False),
        ),
        assaults=(
            # Keep assigned soldiers and tanks in their own teams during relief calls.
            Assault('West infantry',0,990,480,((3,'E2'),(2,'FLAKT'))),
            Assault('East infantry',3,990,480,((3,'E2'),(2,'SHK'))),
            Assault('West armor',0,1050,360,((5,'HTNK'),)),
            Assault('East armor',3,1050,360,((5,'HTNK'),)),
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
        self.neutral = [site for site in self.neutral if site not in self.late_neutral]
        for name,u,v in self.late_neutral:
            self.protected.update(box(*anchor(name,u,v,self.width),*PADS[name]))
        # Preserve the original scatter sequence without placing northern oil.
        for site in GrandBay.oil_targets.values():
            self.protected.update(box(*xy(*site,self.width),2,2))

    @classmethod
    def additional_sites(cls):
        for groups,task in cls.reinforcements_at_start:
            for country,types in groups.items():
                for name,sites in types.items():
                    for u,v in sites:
                        if cls.owner_at(RED,u)!=country:
                            raise ValueError(f'wrong sector for {name} at {u,v}')
                        yield country,name,u,v,task
        if FRANCE in cls.enemy_countries:
            for name,sites in FRENCH_BASE.items():
                for u,v in sites:
                    yield FRANCE,name,u,v,None
            for name,sites in FRENCH_GUARDS.items():
                for u,v in sites:
                    yield FRANCE,name,u,v,'Area Guard'
            for u,v in cls.french_miners:
                yield FRANCE,'CMIN',u,v,'Harvest'
            for u,v in CRUISERS:
                yield FRANCE,'AEGIS',u,v,'Guard'

    def layout(self):
        masks = super().layout()
        for (name,_,_),site in self.late_neutral.items():
            self.structure(GRAY,name,*site)
        # Infill after the original mines, trees and troops, preserving the player side.
        self.place_sites(self.additional_sites())
        # Alarm lines need the physical footprint in both directions. A spare
        # pad cell skipped here would be an untagged route past the sentries.
        self.busy = set(self.deck)
        for row in (*self.buildings,*self.units,*self.troops):
            _,name,_,x,y,*_ = row.split(',')
            self.busy.update(box(int(x),int(y),*FOUNDATIONS.get(name,(1,1))))
        self.placement_sizes = FOUNDATIONS
        self.place_sites(self.infill_sites())
        return masks

    @classmethod
    def infill_sites(cls):
        # These locations are specified against actual footprints, after scatter.
        return ()

    def place_sites(self, sites):
        for country,name,u,v,task in sites:
            if task is None:
                self.structure(country,name,u,v)
            elif task=='Harvest':
                self.unit(country,name,u,v,task=task)
            else:
                self.unit(country,name,u,v,foot=name in ('E2','FLAKT','DOG'),task=task,recruitment=(0,0))

    @classmethod
    def validator(cls, m, spec):
        from missions.validators.common import require, sections
        result = super().validator(m,spec)
        sec = sections(m)
        for key in sec('TeamTypes').values():
            team = sec(key)
            if team['House'] in cls.enemy_countries and team['Autocreate']=='yes':
                require(team.get('Recruiter')==team.get('AreTeamMembersRecruitable')=='no',
                        f'factory team permits transfers: {team["Name"]}')
        for kind,owner,name,p,row in m.objects:
            if kind=='Infantry' and name in ('E2','FLAKT') and owner.removesuffix(' House') in cls.enemy_countries:
                require(row[-2:]==['0','0'],f'recruitable infantry sentry at {p}')
        actual = {(h,n,p):(kind,row) for kind,h,n,p,row in m.objects}
        for country,name,u,v,task in (*cls.additional_sites(),*cls.infill_sites()):
            x,y = xy(u,v,m.w)
            if not task:
                x,y = anchor(name,u,v,m.w)
            kind,row = actual.get((country+' House',name,(x,y)),(None,None))
            expected = 'Structures' if not task else 'Infantry' if name in ('E2','FLAKT','DOG') else 'Units'
            require(kind==expected, f'missing {country} {name} at {u,v}')
            if task and task!='Harvest':
                require(row[6]==task and row[-2:]==['0','0'], f'wrong guard assignment at {u,v}')
        return result

    def rebuild_nodes(self, country=RED):
        if country==FRANCE:
            # Keep cleared artillery positions open after a successful breach.
            return rebuild_nodes(self.buildings,self.french_rebuild,country)
        nodes = super().rebuild_nodes(country)
        # Only the selected inner coils and AA guns return after industry.
        nodes.extend((n,*xy(u,v,self.width)) for n,u,v in self.core_defenses.get(country,()))
        return nodes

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
        return {0:WEST,14:WEST,24:WEST,3:EAST,15:EAST,25:EAST,16:NORTH,17:NORTH}[waypoint]

    def configure_enemy(self, country, data):
        super().configure_enemy(country,data)
        data.update(Color=self.colors[country],
                    Allies=','.join(c+' House' for c in self.enemy_countries))

    @classmethod
    def charts(cls,spec,m,preview,paths,times):
        from missions.rendering.rich_start import briefing, defense_chart
        yield '作战说明.png',briefing(m,cls)
        yield '防御推演.png',defense_chart(m,cls)
