"""One fixed proving ground. Only test equipment and orders vary."""

from PIL import Image, ImageDraw
from ra2map.maplib import cell
from ra2map.render_minimap import center, pixels
from ra2map.terrain import box, uv, xy, wood_bridge
from ra2map.placement import FOUNDATIONS
from missions.briefing import font, INK, WHITE, GOLD, BLUE
from missions.checks import flood, nearby, require, sections
from missions.core import Campaign
from missions.settings import GRAY, RED
from missions.experiments.common import (
    PADS, AI, BRIDGE_SENTRY, WELL, FIELD_POINTS, MINING_BUILDINGS, ORANGE, GOALS, REACTOR, FACTORY,
    BRIDGE_GUARD, RHINO_LOOP_ORDER, bridge_attack,
)
from missions.experiments.production import TANK_GROUPS
from missions.experiments.assault import V3_CASES
from missions.experiments.air import (
    AIR_GROUND_CASES, KIROV_CASES, FLANK_AA, TRIO_LOOP_AA, SHARED_TANKS, SHARED_AA, LAB_SITE,
)
from missions.experiments.mines import MINE_RAIDS
from missions.experiments.bridge import FLANK_CASES, BRIDGE_FEINT_CASES, BRIDGE_FRONT_CASES
from missions.experiments.garrison import (
    BRIDGE_RELIEF_HEALTH, BRIDGE_FIRST_CASES, BRIDGE_SHARED_CASES, BRIDGE_RELIEF_CASES,
    BRIDGE_LOSS_CASES, BRIDGE_POST_CASES, BRIDGE_FIRST_ORDER, BRIDGE_SENTRY_CASES, NORMAL_GUARD_CASES,
)
from missions.experiments import CASES, GROUND_ATTACK_CASES


class ProvingGround(Campaign):
    number, variant = 1, 'lab'
    width, height, local = 64,56,(5,6,54,44)
    credits = 160
    deck = wood_bridge((46,67),(57,67))
    seed = 731
    case = 'base'
    skip_min_defense = False
    equipment = ()
    partner_sites = partner_miners = ()
    bridge_guards = ()
    points = FIELD_POINTS
    goals = GOALS
    defenses = (('NACNST',*points[6]),)
    neutral = (('CAOILD',*WELL),)
    base = (('GACNST',11,43),('GAPOWR',10,38),('GAREFN',18,43),
            ('GAPILE',17,38),('GAWEAP',25,43),('GAAIRC',34,43),('GAYARD',52,42),
            ('GAPOWR',21,40),('GAPOWR',37,38),('GAPOWR',40,43),*BRIDGE_GUARD)
    vehicles = (('CMIN',15,39),('FV',33,35),
                *(('MTNK',u,v) for u in (21,23,25,27) for v in (35,37)))
    infantry = (('ENGINEER',19,36),('SPY',20,36))
    deposits = ((34,20,5,False),(11,33,4,False))
    rebuild_order = ()
    production = AI

    @classmethod
    def command_for(cls, waypoint):
        return ORANGE if cls.partner_sites and waypoint==23 else RED

    def configure_enemy(self, country, data):
        super().configure_enemy(country,data)
        if self.partner_sites:
            data.update(Color='Orange' if country==ORANGE else 'DarkRed',
                        Allies=','.join(c+' House' for c in self.enemy_countries))

    def landscape(self):
        # The 2x2 shore tiles meet at (2a-1,2b-1). Straight banks at the bridge.
        def wet(a,b):
            u,v = uv((2*a-1,2*b-1),self.width)
            center = 26.75+max(-1,min(1,b-34))
            return u>=45 or abs(v-center)<2
        span = (self.width+self.height)//2+2
        self.stamp_water({p for p in box(0,0,span,span) if wet(*p)})
        for name,(_,u,v) in PADS.items():
            if name=='NAYARD':
                continue
            x,y,w,h = self.foundation(name,u,v)
            for p in box(x-1,y-1,w+2,h+2):
                self.set_tile(p,734)
        for u,v in ((7,15),(7,16),(8,16),(7,18),(8,19),(7,22),(8,22),
                    (39,15),(40,16),(41,16),(40,17),(40,31),(41,31),
                    (40,32),(39,32),(38,37),(39,38),(40,38),(41,40),
                    (7,46),(8,47),(9,47),(28,47),(29,47),(30,46)):
            self.trees[xy(u,v,self.width)] = 'TREE06'

    def place_objects(self):
        self.sections['General'] = 'CampaignMoneyDeltaEasy=0\nCampaignMoneyDeltaHard=0'
        if self.skip_min_defense:
            # Timed garrisons are not marked IsBaseDefense. Test the AI
            # prerequisite without changing the squad or the factory queue.
            self.sections['General'] += '\nUseMinDefenseRule=no'
        if self.scripted_miners:
            # Use the same native harvesting threshold across scripted order trials.
            self.sections['IQ'] = f'Harvester={self.production.iq+1}'
        super().place_objects()
        # Add the partner without changing the common ground or ore layout.
        for site in self.partner_sites:
            self.structure(ORANGE,*site,pave=False)
        for u,v in self.partner_miners:
            self.unit(ORANGE,'HARV',u,v,task='Harvest')
        for site in self.bridge_guards:
            self.unit(self.player,*site,task='Guard')

    @classmethod
    def validator(cls,m,spec):
        from .pipeline import standard_checks
        if cls.case=='kirovlab':
            require(not any(n=='GATECH' for _,_,n,_,_ in m.objects),'preplaced Allied lab')
        layout = standard_checks(m,cls)
        sec = sections(m)
        require(sec('General').get('CampaignMoneyDeltaEasy')==sec('General').get('CampaignMoneyDeltaHard')=='0',
                'difficulty changes trial funds')
        require(sec('General').get('UseMinDefenseRule')==('no' if cls.skip_min_defense else None)
                and 'MinimumAIDefensiveTeams' not in sec('General'),
                'wrong minimum defense rule for this exercise')
        require(sec('SpecialFlags').get('DestroyableBridges')=='no','bridge must survive the exercise')
        banks = {p for p in layout.flat if m.kind(p)=='shore'}
        require(m.wp[1] not in flood((layout.land|banks)-cls.deck.keys(),m.wp[3],diagonal=True),
                'land route bypasses the bridge')
        require(m.wp[1] in flood(layout.land-layout.occupied,m.wp[20]),'bridge approach is blocked')
        water = flood({p for p in layout.flat if m.kind(p)=='water'},m.wp[12])
        require(any(uv(p,m.w)[0]<6 for p in water),'missing river or blocked river mouth')
        bridge_sentry = cls.case in BRIDGE_SENTRY_CASES
        bridge_post = cls.case in BRIDGE_POST_CASES
        loss = cls.case in BRIDGE_LOSS_CASES
        watch = cls.case=='bridgewatch'
        if cls.alarm_lines or bridge_sentry or watch:
            south = flood(layout.land-layout.occupied-cls.deck.keys(),m.wp[3])
            require(m.wp[20] in south and all(m.wp[start] in south for _,start,_ in cls.waves),
                    'blocked south bank deployment')
        if cls.alarm_lines:
            require({cell(k) for k in sec('CellTags')}<=cls.deck.keys(),'alarm outside bridge')
            if cls.waves:
                x,y = m.wp[22]
                require(set(box(x-2,y-2,5,5))<=south-m.overlay.keys(),'blocked second tank deployment')
        allies = {(n,p) for k,h,n,p,_ in m.objects if k=='Structures' and h==cls.player+' House'}
        require(all((n,xy(u,v,m.w)) in allies for n,u,v in BRIDGE_GUARD) and
                sum(n=='GAPOWR' for n,p in allies)==4,'missing bridge defense or power')
        if cls.case=='kirovlab':
            buildings = {n for n,_ in allies}
            require({'GACNST','GAPILE','GAREFN','GAWEAP','GAAIRC'}<=buildings and
                    sec(cls.player+' House')['TechLevel']=='10',
                    'wrong starting tech for Allied lab trial')
            x,y = xy(*LAB_SITE,m.w)
            site = set(box(x-1,y-1,3,3))
            require(site<=layout.land-layout.occupied-m.overlay.keys() and
                    all(m.kind(p) in cls.foundation_surfaces for p in site),'blocked Allied lab site')
        for name,label in (('MTNK','tank'),('FV','air')):
            expected = {(xy(u,v,m.w),'256','Guard') for n,u,v in (*cls.vehicles,*cls.bridge_guards)
                        if n==name}
            guards = {(p,f[2],f[6]) for k,h,n,p,f in m.objects
                      if k=='Units' and h==cls.player+' House' and n==name}
            require(guards==expected,f'wrong Allied {label} defense')
        x,y = m.wp[19]
        require(set(box(x,y-1,5,3))<=layout.land-layout.occupied,'blocked south bridge exit')
        oil_points = (2,) if cls.case in KIROV_CASES + GROUND_ATTACK_CASES + FLANK_CASES else cls.oil_targets
        if oil_points:
            wells = {p for _,h,n,p,_ in m.objects if n=='CAOILD' and h==GRAY+' House'}
            require(all(m.wp[wp] in wells for wp in oil_points),'oil well must start neutral')
        # Check sites per owner. A correct total can conceal a swapped factory.
        objectives = tuple((n,*cls.points[wp]) for n,wp,_ in cls.goals.targets)
        setups = {RED+' House':((*cls.defenses,*objectives),cls.miners)}
        if cls.case in ('power','powercombo'):
            require(any(n=='NATECH' and h==RED+' House' for _,h,n,_,_ in m.objects),
                    'power trial needs a Soviet lab')
            require(all('Power' not in sec(n) and 'Prerequisite' not in sec(n)
                        for n,_,_ in setups[RED+' House'][0] if n in m.sec),
                    'unexpected power trial rule override')
            if cls.case=='power':
                require(not cls.waves and not sec('TeamTypes'),'unexpected combat orders')
            else:
                require(cls.defense_loss_times=={REACTOR:180,FACTORY:180} and
                        cls.rebuild_order==('NANRCT','NAWEAP'),'expected simultaneous loss and power first')
                require(not cls.waves and len(sec('TeamTypes'))==1 and
                        cls.production.assaults==(bridge_attack(60,180),),'expected one recurring Rhino order')
        if cls.partner_sites:
            setups[ORANGE+' House'] = (cls.partner_sites,cls.partner_miners)
            for country,color in ((RED,'DarkRed'),(ORANGE,'Orange')):
                house = sec(country+' House')
                require(house['Country']==country and house['Color']==color and
                        set(house['Allies'].split(','))==set(setups),'wrong trial alliance or color')
            require(sec(cls.player+' House')['Allies']==cls.player+' House','wrong player alliance')
        sentry = bridge_sentry or (cls.case in MINE_RAIDS and bool(cls.armor))
        station = xy(*BRIDGE_SENTRY[1:],m.w) if bridge_sentry or bridge_post else m.wp[4]
        for house,(sites,starts) in setups.items():
            expected = set()
            for name,u,v in sites:
                x,y = xy(u,v,m.w)
                w,h = FOUNDATIONS[name]
                expected.add((name,(x-(w-1)//2,y-(h-1)//2)))
            actual = {(n,p) for k,h,n,p,_ in m.objects if k=='Structures' and h==house}
            require(actual==expected,'wrong AI equipment for this exercise')
            if starts:
                # The bridge is also an overlay, but never counts as nearby ore.
                # Treat the sentry as a fixed obstruction when checking the mining route.
                post = {station} if sentry else set()
                north = flood(layout.land-cls.deck.keys()-post,m.wp[1])
                refinery, = [cells for n,_,cells,_,h in layout.objects if n=='NAREFN' and h==house]
                area = nearby(refinery,north,16)
                require(len(area & m.overlay.keys())>=20 and all(xy(*p,m.w) in area for p in starts),
                        'no short mining route on the north bank')
        miners = {(p,h,f[6]) for _,h,n,p,f in m.objects if n=='HARV'}
        require(miners=={(xy(*p,m.w),h,'Harvest') for h,(_,starts) in setups.items() for p in starts},
                'wrong starting miners')
        if cls.scripted_miners:
            require(sec('IQ').get('Harvester')==str(cls.production.iq+1)
                    and 'HarvestersPerRefinery' not in sec('General'),
                    'scripted miner requests must be isolated from native replacement')
        if cls.case=='manual' or cls.scripted_miners:
            require('AITriggerTypes' not in m.sec and 'AITriggerTypesEnable' not in m.sec,
                    'unexpected miner stock rule')
            if not cls.scripted_miners:
                require(all(f[7]=='None' for _,_,n,_,f in m.objects if n=='HARV'),
                        'unexpected manual miner tag')
        moves = layout.land-layout.occupied
        if cls.case in MINE_RAIDS or bridge_sentry:
            defenders = [f for k,h,n,_,f in m.objects
                         if k!='Structures' and n!='HARV' and (h in setups or n=='HTNK')]
            if sentry:
                x,y = station
                flags = ['0','0'] if bridge_sentry or cls.case in ('minezero','mineshared') else ['1','0']
                task = 'Guard' if cls.case in NORMAL_GUARD_CASES else 'Area Guard'
                # verify_factories checks the exact vehicle bound to the loss trigger.
                tag = defenders[0][7] if loss and defenders else 'None'
                health = BRIDGE_RELIEF_HEALTH if cls.case in BRIDGE_RELIEF_CASES else 256
                require(defenders==[[RED+' House','HTNK',str(health),str(x),str(y),'144',task,
                                     tag,'0','-1','0','-1',*flags]],
                        f'expected one {task.lower()} at {station} with recruitment '+','.join(flags))
            else:
                require(not defenders,'mine relief must come from the factory')
            if cls.mine_posts:
                require(len(sec('TeamTypes'))==2+len(cls.production.assaults) and 'CellTags' not in m.sec,
                        'expected the raider, mine relief and configured assaults only')
            else:
                require(all(f[7]=='None' for _,_,n,_,f in m.objects if n=='HARV'),
                        'unexpected miner tag in sentry trial')
                if cls.case not in FLANK_CASES and not loss:
                    teams = list(sec('TeamTypes').values())
                    require(len(teams)==(2 if cls.case=='bridgepair' else 1)
                            and all(sec(t)['House']==cls.player for t in teams) and 'CellTags' not in m.sec,
                            'only the Allied raiders may have teams in the sentry trial')
        if bridge_sentry or watch:
            # Leave a clear apron from the north turn to the full width of the bridge.
            x,y = m.wp[18]
            require(set(box(x-3,y-1,3,3))<=flood(moves-cls.deck.keys(),m.wp[1])-m.overlay.keys(),
                    'blocked north bridge entrance')
            if cls.case in BRIDGE_FEINT_CASES or cls.case=='bridgepair' or loss:
                require(m.wp[24] in cls.deck and m.wp[24] in flood(south | (moves & cls.deck.keys()),m.wp[3]),
                        'unreachable turn on the bridge')
            if cls.case in BRIDGE_FEINT_CASES:
                require(cls.approaches[20]==(3,24,3),'expected one retreat from the bridge')
            if cls.case in BRIDGE_FRONT_CASES or watch:
                require(24 not in m.wp and cls.approaches[20]==(3,1,3,1,3),
                        'expected two runs to the north bank')
            if watch:
                require(tuple(cls.reserve_orders())==((225,20,((1,'MTNK'),),(3,1,3,1,3)),)
                        and cls.reserve_target is None,'expected one delayed Allied crossing')
            if cls.case=='bridgepair' or loss:
                tank = ((1,'MTNK'),)
                runs = ((15,20,tank,(3,1,3,1,3)),(120,20,tank,(3,24,3)))
                if loss:
                    runs += ((225,20,tank,(3,1,3,1,3)),)
                require(tuple(cls.reserve_orders())==runs and cls.reserve_target is None,
                        'expected a straight run followed by a timed feint and configured follow-up')
        if cls.case in MINE_RAIDS:
            north = flood(moves-cls.deck.keys(),m.wp[1])
            clear = north-m.overlay.keys()
            for wp,radius in ((cls.reserve[1],2),(4,1)):
                x,y = m.wp[wp]
                site = set(box(x-radius,y-radius,2*radius+1,2*radius+1))
                if sentry and wp==4:
                    site.remove(m.wp[4])
                require(site<=clear,f'blocked mine defense waypoint {wp}')
            for name,(x,y),_,_,house in layout.objects:
                if name=='NAWEAP' and house in setups:
                    require((x+4,y+1) in clear,'blocked factory route to mine')
        # Reserve space for a full post before checking through traffic.
        for guard in cls.production.guards:
            x,y = m.wp[guard.rally]
            post = set(box(x-1,y-1,3,3))
            # The original guard vacates exactly one cell before its replacement is requested.
            vacant = moves | {station} if loss else moves
            require(post<=flood(vacant-cls.deck.keys(),m.wp[1])-m.overlay.keys(),
                    'garrison needs clear ground on the north bank')
            moves -= post
        if bridge_post:
            expected = BRIDGE_POST_CASES[cls.case]
            teams = list(sec('TeamTypes').values())
            raiders = 3 if loss else int(watch)
            order = BRIDGE_FIRST_ORDER if cls.case in BRIDGE_FIRST_CASES else RHINO_LOOP_ORDER
            attacks = (order,) if cls.case in BRIDGE_SHARED_CASES else ()
            require(cls.production.guards==(expected,) and m.wp[25]==station and cls.production.assaults==attacks
                    and len(teams)==1+raiders+len(attacks) and 'CellTags' not in m.sec,
                    'wrong north bridge post or attack orders')
            if attacks:
                require(sum(h==RED+' House' and n=='NAWEAP' for _,h,n,_,_ in m.objects)==1,
                        'bridge relief and assaults must share one red factory')
            if watch:
                require(all(f[7]=='None' for _,_,n,_,f in m.objects if n=='HARV'),
                        'unexpected miner tag in bridge watch')
            key, = [t for t in teams if sec(t)['House']==RED and sec(t)['Reinforce']=='yes']
            team = sec(key)
            require(team['House']==RED and team.get('Recruiter')=='no' and team.get('Prebuild')=='no'
                    and team.get('Group')==sec(team['TaskForce']).get('Group')=='-1',
                    'wrong bridge post recruitment')
            require(m.wp[19] in flood(moves,m.wp[1]),'bridge post blocks the crossing')
        if cls.production.miner_restock:
            require(all(sec(key).get('IsBaseDefense','no')=='no' for key in sec('TeamTypes').values()),
                    'unexpected base defense team in miner comparison')
        if cls.production.assaults or cls.case in FLANK_CASES or bridge_post:
            if cls.case=='mineshared':
                # The single preplaced sentry was checked above. Both orders use this same factory.
                require(cls.production.assaults==(RHINO_LOOP_ORDER,) and
                        sum(n=='NAWEAP' and h in setups for _,h,n,_,_ in m.objects)==1,
                    'expected one factory shared by mine relief and the five-tank loop')
            if sentry:
                trial = 'bridge sentry' if bridge_sentry else 'shared mine factory'
                for key in sec('TeamTypes').values():
                    team = sec(key)
                    if team['House'] in cls.enemy_countries:
                        require(team.get('Group')==sec(team['TaskForce']).get('Group')=='-1'
                                and team.get('Recruiter')=='no' and team.get('Prebuild')=='no',
                                f'wrong recruitment settings for {trial}')
            else:
                require(all(n=='HARV' for k,h,n,_,_ in m.objects if h in setups and k!='Structures'),
                        'only miners may be preplaced for the production trial')
            if cls.case in V3_CASES:
                expected_teams = 2 if cls.case=='v3follow' else 1
                require(not cls.waves and len(sec('TeamTypes'))==expected_teams and
                        sum(n=='NAWEAP' and h in setups for _,h,n,_,_ in m.objects)==1,
                        'wrong factory or team count in V3 trial')
                require(not {'V3','V3Launcher','V3ROCKET'} & m.sec.keys(),
                        'unexpected V3 rule override')
            if cls.case in KIROV_CASES:
                require(sec('ZEP').get('CanPassiveAquire')==sec('ZEP').get('OpportunityFire')=='yes',
                        'wrong Kirov attack settings')
            if cls.case in FLANK_CASES or any(unit!='ZEP' for order in cls.production.assaults for _,unit in order.force):
                require(m.wp[19] in flood(moves,m.wp[1]),
                        'blocked tank route to the south bank')
        if cls.case in FLANK_CASES:
            orders = () if cls.case=='flank' else (RHINO_LOOP_ORDER,)
            require(not cls.waves and cls.production.assaults==orders and len(sec('TeamTypes'))==3+len(orders),
                    'unexpected order in bridge response trial')
            north = flood(moves-cls.deck.keys(),m.wp[1])
            barracks, = [cells for n,_,cells,_,h in layout.objects if n=='NAHAND' and h==RED+' House']
            require(nearby(barracks,north,1) & north and m.wp[23] in north,
                    'blocked bridge response route')
            if bridge_sentry:
                # In bridgesentry the guard stopped on the first plank at (46,66).
                # Check each of the two remaining lanes independently.
                exits = {(x+4,y+1) for name,(x,y),_,_,h in layout.objects if name=='NAWEAP' and h in setups}
                for lane in (67,68):
                    route = (moves | {station}) - {p for p in cls.deck if p[1]!=lane}
                    require(exits | {m.wp[1],m.wp[23]} <= flood(route,m.wp[19]),
                            f'blocked bridge lane {lane} after interception')
        if cls.case in TANK_GROUPS or cls.case in GROUND_ATTACK_CASES + FLANK_CASES or bridge_post:
            clear = flood(moves-cls.deck.keys(),m.wp[1])-m.overlay.keys()
            for order in cls.production.assaults:
                if not order.via:
                    continue
                x,y = m.wp[order.lane]
                # Shift the second 5x5 area one cell away from the factory and ore.
                dx,dy = (-3,-1) if order.lane==23 else (-2,-2)
                require(set(box(x+dx,y+dy,5,5))<=clear,'tank team needs clear space at the north rally')
            # In heavy6 every tank left the 4x4 footprint past (x+4, y+1).
            for name,(x,y),_,_,house in layout.objects:
                if name=='NAWEAP' and house in setups:
                    require((x+4,y+1) in clear,f'blocked factory route to bridge at {(x,y)}')

    @classmethod
    def charts(cls,spec,m,preview,paths,times):
        yield '作战简报.png', field_chart(m,cls,preview)


def configure(case='base', extra=()):
    """Use an isolated class config for the common pipeline, never mutate the shared field."""
    plan = CASES[case]
    requested = set(plan.buildings).union(extra)
    unknown = requested.difference(PADS)
    if unknown:
        raise ValueError(f'unknown AI buildings: {sorted(unknown)}')
    for building,pad in plan.extra_sites:
        if pad in requested:
            raise ValueError(f'{case} uses the {pad} pad for {building}')
    partner = plan.settings.get('partner_sites',())
    for name in requested:
        if any(PADS[name][1:]==site[1:] for site in partner):
            raise ValueError(f'{case} uses the {name} pad for the second base')
    sites = tuple((n,n) for n in PADS if n in requested) + plan.extra_sites
    equipment = tuple(n for n,_ in sites) + tuple(n for n,_,_ in partner)
    # The normal victory target is the reactor. Its timed loss must leave the trial running.
    fixed = (REACTOR,) if REACTOR in plan.settings.get('defense_loss_times',{}) else ProvingGround.defenses
    settings = dict(case=case, equipment=equipment, **plan.settings,
                    defenses=(*fixed,*((n,*PADS[pad][1:]) for n,pad in sites)),
                    header=f'; Allied proving ground | {case} | {",".join(equipment) or "none"}\n\n')
    return type('ProvingGroundSetup',(ProvingGround,),settings)


def field_chart(m,cls,preview):
    """Print one setup sheet from the actual export, highlighting the occupied pads."""
    plan = CASES[cls.case]
    economy = cls.case=='economy'
    recovery = cls.case=='recovery'
    restock = cls.case=='restock'
    mine_raid_trial = cls.case in MINE_RAIDS
    flank = cls.case in FLANK_CASES
    bridge_sentry = cls.case in BRIDGE_SENTRY_CASES
    bridge_post = cls.case in BRIDGE_POST_CASES
    sentry = mine_raid_trial and bool(cls.armor)
    split = bool(cls.partner_sites)
    tempo = cls.case in ('tempo','tempo40')
    group = TANK_GROUPS.get(cls.case)
    kirov = cls.case in KIROV_CASES
    ground = cls.case in GROUND_ATTACK_CASES
    power_loss = REACTOR in cls.defense_loss_times
    watch_factory = FACTORY in cls.defense_loss_times or bool(cls.mine_posts) or kirov or ground or tempo or group is not None
    mark_miners = recovery or cls.scripted_miners or cls.case in ('staggered','manual')
    factory_trial = bool(cls.production.assaults) or mark_miners or mine_raid_trial
    show_equipment = factory_trial or power_loss
    w,h = preview.size
    x0,y0 = 36,108
    side = x0+w+38
    page = Image.new('RGB',(side+486,y0+h+88),INK)
    page.paste(preview,(x0,y0))
    draw = ImageDraw.Draw(page)
    muted,line = '#9bb6c7','#335464'

    def text(x,y,value,size,fill=WHITE,bold=False,anchor='lm'):
        draw.text((x,y),value,fill=fill,font=font(size,bold),anchor=anchor)

    def pos(p):
        x,y = pixels(m,p,12,True)
        return x0+x,y0+y

    def tag(x,y,value,bg):
        r = round(draw.textlength(value,font=font(14,True))/2)+5
        draw.rounded_rectangle((x-r,y-12,x+r,y+12),4,fill=bg)
        text(x,y,value,14,WHITE,True,'mm')

    red,blue = '#943537','#105687'
    text(x0,54,'通用试验场',39,WHITE,True)
    text(x0+224,60,'雪地    64 × 56     /     开局全图可见',18,muted)
    round_name = {'rebuild':'全程旁观 · 无需开火','tempo':'犀牛坦克 · 单车循环','tempo40':'首单 60 · 循环 40',
                  'power':'核电厂原址重建 · 无出兵订单',
                  'powercombo':'两厂同时自毁 · 犀牛订单继续',
                  'economy':'第二轮','recovery':'第三轮 · 六项合测','restock':'第四轮 · 犀牛订单不变',
                  'staggered':'原生补车 · 分批损失','manual':'手动截矿 · 原生补车',
                  'orders':'手动截矿 · 组队请求','unload':'手动截矿 · 回厂对照',
                  'rhino4':'四辆犀牛 · 南湾原选敌设置',
                  'rhino4open':'四辆犀牛 · 放宽选敌限制',
                  'rhino5':'每队五辆 · 允许重新招募',
                  'v3':'单座重工 · 一辆 V3 · 优先攻击防御建筑',
                  'v3pair':'单座重工 · 两辆 V3 · 同队出击',
                  'v3strict':'两辆 V3 · 启用选敌限制',
                  'v3escort':'三辆犀牛 + 一辆 V3 · 同队出击',
                  'v3follow':'三辆犀牛 + 一辆 V3 · 分队出击',
                  'split5':'红橙各五辆 · 共用一座桥',
                  'split5guard':'南岸桥头增派八辆灰熊',
                  'kirov':'单座重工 · 一次请求 · 一艘飞艇',
                  'kirovwp':'单艘飞艇 · 先移动再攻击',
                  'kirovopen':'保留路点 · 放宽目标限制',
                  'kirovdirect':'单艘飞艇 · 直接选敌',
                  'kirovloop':'单艇循环 · 南岸增派八辆防空车',
                  'kirov3':'三艘一队 · 盟军防空车 17 辆',
                  'kirov3loop':'每轮三艘 · 盟军防空车 22 辆',
                  'kirovlab':'实验室触发 · 每轮三艘',
                  'shared':'每轮 5 辆犀牛 + 3 艘基洛夫',
                  'sharedguard':'布防对照 · 仅调整站位',
                  'splitair':'红方 3 艘基洛夫 · 橙方 5 辆犀牛',
                  'mineguard':'自动袭矿 · 一次警报',
                  'minesentry':'自动袭矿 · 一辆犀牛驻防',
                  'minecombo':'一辆驻防 · 受击请求三辆犀牛',
                  'minezero':'驻军招募标志 1,0 → 0,0',
                  'mineshared':'常规进攻 5 辆 · 护矿反扑 3 辆',
                  'flank':'红方拦截 · 橙方袭电',
                  'flankloop':'红方每批 5 辆 · 橙方反扑 4 辆',
                  'bridgesentry':'单车警戒 · 无增援',
                  'flankguard':'驻军 1 辆 · 红方 5 辆 · 橙方 4 辆',
                  'bridgefeint':'单车警戒 · 只折返一次',
                  'bridgehold':'驻军任务 Guard · 只折返一次',
                  'bridgefront':'驻军任务 Guard · 首次过桥拦截',
                  'bridgepair':'同一辆犀牛 · 两次试探',
                  'bridgepost':'红方重工 · 每轮请求 1 辆犀牛',
                  'bridgeloss':'原车阵亡后请求补防 · 仅一次',
                  'bridgestay':'新车到位后就地警戒',
                  'bridgewatch':'重工单次驻防 · 一辆灰熊来袭',
                  'bridgerelief':'受损驻军 · 战损后补一辆',
                  'bridgeshared':'五车循环进攻 · 战损后补一辆',
                  'bridgepriority':'补防优先级 9 · 进攻优先级 5',
                  'bridgefirst':'进攻首单 60 → 130 · 补防优先级 9',
                  'bridgeequal':'进攻首单 130 · 补防优先级 9 → 5',
                  'single':'原车保留 · 定时请求'}.get(cls.case,'试验配置')
    if group:
        round_name = ('每家 ' if split else '') + group[0]
    text(page.width-36,57,round_name+'    /    '+cls.case.upper(),19,GOLD,True,'rm')
    draw.line((x0,88,page.width-36,88),fill=line,width=2)
    structures = {n:p for k,_,n,p,_ in m.objects if k=='Structures'}
    factories = [(h,p) for k,h,n,p,_ in m.objects if k=='Structures' and n=='NAWEAP']
    sides = {RED+' House':('红方',red), ORANGE+' House':('橙方','#a95005')}
    for name,(label,*site) in ({} if flank or bridge_sentry or bridge_post else PADS).items():
        x,y = pos(xy(*site,m.w))
        if name in structures:
            if watch_factory and name=='NAWEAP':
                for i,(owner,origin) in enumerate(factories,1):
                    x,y = pos(center(origin,name))
                    r = 27 if len(factories)==1 else 22
                    draw.ellipse((x-r,y-r,x+r,y+r),outline=INK,width=5)
                    draw.ellipse((x-r+1,y-r+1,x+r-1,y+r-1),outline=GOLD,width=3)
                    if split:
                        side_name,bg = sides[owner]
                        tag(x,y-(42 if owner==RED+' House' else 36),side_name+'重工',bg)
                    else:
                        tag(x,y-(42 if i==1 else 36),'观察重工' if len(factories)==1 else f'重工 {i}','#875616')
                continue
            if economy and name=='NAWEAP':
                label = '03/04 重工'
            if recovery:
                label = {'NAHAND':'05 兵营','NAWEAP':'06 重工'}.get(name,label)
            if restock and name=='NAWEAP':
                label = '01 重工'
            tag(x,y-(30 if name in ('NAFLAK','NALASR','TESLA') else 39),label,red)
        elif show_equipment:
            continue
        elif name=='NAYARD':
            draw.polygon([(x,y-33),(x+33,y),(x,y+33),(x-33,y)],outline=WHITE,width=2)
            text(x,y,label,14,WHITE,True,'mm')
        else:
            text(x,y,label,14,INK,True,'mm')
    for wp,label in ((6,'建造厂'),(7,'核电厂')):
        x,y = pos(m.wp[wp])
        if wp==7 and power_loss:
            draw.ellipse((x-27,y-27,x+27,y+27),outline=INK,width=5)
            draw.ellipse((x-26,y-26,x+26,y+26),outline=GOLD,width=3)
            tag(x,y-42,label,'#875616')
        else:
            tag(x,y-39,label,red)
    x,y = pos(m.wp[2])
    if ground or (kirov and not cls.production.assaults[0].only_target_house_enemy):
        draw.ellipse((x-13,y-13,x+13,y+13),outline=INK,width=5)
        draw.ellipse((x-12,y-12,x+12,y+12),outline=GOLD,width=3)
        tag(x-55,y,'中立油井','#815627')
    else:
        tag(x-48 if economy else x-37,y,'01 油井' if economy else '油井','#815627')
    if flank:
        sources = {(RED+' House','NAHAND'):'红方兵营',(ORANGE+' House','NAWEAP'):'橙方重工'}
        if cls.production.assaults:
            sources[RED+' House','NAWEAP'] = '红方重工'
        for kind,owner,name,p,_ in m.objects:
            if kind!='Structures':
                continue
            x,y = pos(center(p,name))
            if name=='GAPOWR':
                draw.ellipse((x-14,y-14,x+14,y+14),outline=INK,width=4)
                draw.ellipse((x-13,y-13,x+13,y+13),outline=GOLD,width=2)
            elif (owner,name) in sources:
                label,bg = sources[owner,name],sides[owner][1]
                draw.ellipse((x-21,y-21,x+21,y+21),outline=WHITE,width=5)
                draw.ellipse((x-20,y-20,x+20,y+20),outline=bg,width=3)
                if owner==RED+' House':
                    tag(x,132,label,bg)
                else:
                    draw.line((x+18,y+10,x+38,y+30,x+62,y+30),bg,2)
                    tag(x+91,y+30,label,bg)
        for key in sections(m)('CellTags'):
            x,y = pos(cell(key))
            draw.polygon(((x,y-6),(x+6,y),(x,y+6),(x-6,y)),outline=GOLD,width=2)
    if bridge_post:
        owner,origin = next((h,p) for h,p in factories if h==RED+' House')
        x,y = pos(center(origin,'NAWEAP'))
        draw.ellipse((x-23,y-23,x+23,y+23),outline=INK,width=5)
        draw.ellipse((x-22,y-22,x+22,y+22),outline=GOLD,width=3)
        tag(x,y-42,'① 红方重工',sides[owner][1])
        x,y = pos(m.wp[cls.production.guards[0].rally])
        draw.rectangle((x-9,y-9,x+9,y+9),outline=INK,width=5)
        draw.rectangle((x-8,y-8,x+8,y+8),outline=GOLD,width=3)
        draw.line((x+9,y,x+54,y),'#875616',2)
        tag(x+95,y,'② 驻防点','#875616')
    if bridge_sentry and not bridge_post:
        guard, = [p for _,h,n,p,_ in m.objects if h==RED+' House' and n=='HTNK']
        x,y = pos(guard)
        draw.rectangle((x-8,y-8,x+8,y+8),outline=INK,width=4)
        draw.rectangle((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
        draw.line((x+8,y,x+51,y),red,2)
        tag(x+82,y,'普通警戒' if cls.case in NORMAL_GUARD_CASES else '常驻犀牛',red)
        if cls.case=='bridgepair':
            turns = ((1,'① 直冲北岸',-1,33),(24,'② 桥面折返',-1,-5),(3,'撤回南岸',1,-10))
        elif cls.case in BRIDGE_FEINT_CASES:
            turns = ((24,'桥面折返',-1,-13),(3,'撤回南岸',1,-10))
        else:
            turns = ((1,'北岸折返',-1,29),(3,'南岸折返',1,-10))
        for wp,caption,sign,dy in turns:
            x,y = pos(m.wp[wp])
            draw.ellipse((x-5,y-5,x+5,y+5),blue,WHITE,2)
            draw.line((x+5*sign,y,x+34*sign,y+dy,x+62*sign,y+dy),blue,2)
            tag(x+94*sign,y+dy,caption,blue)
    if flank or bridge_sentry or cls.case=='bridgewatch':
        x,y = pos(m.wp[cls.reserve[1]])
        draw.ellipse((x-9,y-9,x+9,y+9),outline=blue,width=3)
        draw.line((x+7,y-7,x+28,y-28,x+52,y-28),blue,2)
        tag(x+82,y-28,'灰熊出发',blue)
    elif mine_raid_trial:
        x,y = pos(m.wp[cls.reserve[1]])
        draw.ellipse((x-10,y-10,x+10,y+10),outline=blue,width=3)
        draw.line((x-10,y,x-33,y,x-46,y-13),blue,2)
        tag(x-88,y-13,'灰熊出发',blue)
        for _,_,name,p,_ in m.objects:
            if name=='HARV':
                x,y = pos(p)
                draw.ellipse((x-10,y-10,x+10,y+10),outline=red,width=3)
        x,y = pos(m.wp[17])
        draw.line((x+10,y,x+40,y),red,2)
        tag(x+91,y,'矿车共用警报' if cls.mine_posts else '两辆矿车',red)
        x,y = pos(m.wp[4])
        draw.rectangle((x-8,y-8,x+8,y+8),outline=INK,width=4)
        draw.rectangle((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
        draw.line((x-8,y,x-36,y),'#875616',2)
        tag(x-70,y,'常驻犀牛' if sentry else '护卫集结','#875616')
    elif split and group:
        for order in cls.production.assaults:
            label,bg = sides[cls.command_for(order.lane)+' House']
            x,y = pos(m.wp[order.lane])
            sign = -1 if order.lane==1 else 1
            draw.ellipse((x-11,y-11,x+11,y+11),outline=INK,width=4)
            draw.ellipse((x-10,y-10,x+10,y+10),outline=bg,width=3)
            draw.line((x+8*sign,y+7,x+29*sign,322),bg,2)
            tag(x+55*sign,322,label+'集结',bg)
    elif kirov and cls.production.assaults[0].via:
        wp, = cls.production.assaults[0].via
        x,y = pos(m.wp[wp])
        fx,fy = pos(center(structures['NAWEAP'],'NAWEAP'))
        # Mark only the scripted leg. The engine chooses the attack target.
        for i in range(4,13,2):
            segment = [(fx+(x-fx)*t/15,fy+(y-fy)*t/15) for t in (i,i+1)]
            draw.line(segment,INK,5)
            draw.line(segment,GOLD,2)
        draw.ellipse((x-13,y-13,x+13,y+13),outline=INK,width=5)
        draw.ellipse((x-12,y-12,x+12,y+12),outline=GOLD,width=3)
        draw.line((x+13,y,x+36,y),'#875616',2)
        tag(x+78,y,f'北岸路点 {wp}','#875616')
    elif group:
        x,y = pos(m.wp[1])
        draw.ellipse((x-16,y-16,x+16,y+16),outline=INK,width=4)
        draw.ellipse((x-15,y-15,x+15,y+15),outline=GOLD,width=2)
        if len(factories)>1:
            draw.line((x+15,y,x+40,y),'#875616',2)
            tag(x+81,y,'北岸集结点','#875616')
        else:
            draw.line((x+11,y-11,x+30,y-32,x+40,y-32),'#875616',2)
            tag(x+81,y-32,'北岸集结点','#875616')
    if factory_trial and not watch_factory and not sentry and not flank:
        x,y = pos(m.wp[17])
        draw.line((x+9,y,x+18,y-11,x+30,y-11),red,2)
        tag(x+68,y-11,'02 矿车' if cls.case=='single' or not mark_miners else '01 / 03 矿车',red)
    if recovery:
        x,y = pos(m.wp[cls.production.guards[0].rally])
        draw.ellipse((x-7,y-7,x+7,y+7),red,WHITE,2)
        draw.line((x-7,y,x-30,y-14,x-47,y-14),red,2)
        tag(x-92,y-14,'04 守军集结',red)
    if cls.case not in BRIDGE_FEINT_CASES and cls.case!='bridgepair':
        x,y = pos(m.wp[98])
        active = 'CellTags' in m.sec
        draw.line((x-67,y,x-19,y),WHITE,2)
        bridge = '木桥 · 警戒' if active else {'economy':'05 木桥','recovery':'02 木桥'}.get(cls.case,'木桥')
        tag(x-96,y,bridge,red if active else '#76512c')
    if cls.case=='intercept':
        for (_,wp,_),label in zip(cls.waves,('1  桥头','2  雪地')):
            x,y = pos(m.wp[wp])
            draw.line((x,y,x+20,y-32,x+38,y-32),red,2)
            draw.ellipse((x-5,y-5,x+5,y+5),red,WHITE,2)
            tag(x+65,y-32,label,red)
    if cls.case=='kirovlab':
        x,y = pos(xy(*LAB_SITE,m.w))
        diamond = [(x,y-18),(x+18,y),(x,y+18),(x-18,y),(x,y-18)]
        draw.line(diamond,INK,5)
        draw.line(diamond,GOLD,3)
        draw.line((x,y-18,x,y-39),blue,2)
        tag(x,y-50,'建议放实验室',blue)
    elif cls.case in AIR_GROUND_CASES:
        if cls.case in ('sharedguard','splitair'):
            marked = cls.bridge_guards
            labels = ((20,32,-1,-32,'防空车后撤'),(30,30,1,-32,'灰熊守桥'))
        else:
            marked = SHARED_AA+SHARED_TANKS
            labels = ((21,33,-1,-32,'防空车 +6'),(31,31,1,-36,'灰熊每侧 +4'))
        for name,u,v in marked:
            x,y = pos(xy(u,v,m.w))
            if name=='FV':
                draw.ellipse((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
            else:
                draw.rectangle((x-6,y-6,x+6,y+6),outline=blue,width=2)
        for u,v,sign,dy,label in labels:
            x,y = pos(xy(u,v,m.w))
            draw.line((x+9*sign,y,x+35*sign,y+dy,x+55*sign,y+dy),blue,2)
            tag(x+98*sign,y+dy,label,blue)
    elif cls.bridge_guards:
        if cls.case=='kirov3loop':
            marked = TRIO_LOOP_AA
            labels = ((23,31,-1,-16,2),(33,31,1,-24,3))
        elif cls.case=='kirov3':
            marked = FLANK_AA
            labels = ((22,32,-1,-32,4),(33,33,1,0,4))
        else:
            marked = cls.bridge_guards
            right = (32,32) if kirov else (31,31)
            labels = ((26,32,-1,0,4),(*right,1,-24,4))
        caption = '增防' if cls.case in ('kirov3','kirov3loop') else ('防空车' if kirov else '灰熊')
        for _,u,v in marked:
            x,y = pos(xy(u,v,m.w))
            draw.ellipse((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
        for u,v,sign,dy,count in labels:
            x,y = pos(xy(u,v,m.w))
            draw.line((x+9*sign,y,x+35*sign,y+dy,x+54*sign,y+dy),blue,2)
            tag(x+96*sign,y+dy,f'{caption} × {count}',blue)
    elif cls.case in V3_CASES:
        for _,u,v in BRIDGE_GUARD:
            x,y = pos(xy(u,v,m.w))
            draw.ellipse((x-10,y-10,x+10,y+10),outline=INK,width=4)
            draw.ellipse((x-9,y-9,x+9,y+9),outline=GOLD,width=2)
    elif not bridge_sentry and cls.case!='bridgewatch':
        x,y = pos(xy(30,32,m.w))
        draw.line((x+11,y,x+25,y+14,x+42,y+14),blue,2)
        tag(x+85,y+14,'桥头防线',blue)
    for name,label in (('GACNST','建造厂'),('GAREFN','矿厂'),('GAWEAP','重工'),
                       ('GAAIRC','机场'),('GAYARD','船厂')):
        x,y = pos(structures[name])
        tag(x,y+53,label,blue)

    text(side,y0+17,'当前布置',18,BLUE,True)
    text(side,y0+67,plan.title,34,WHITE,True)
    added = ['重工 × 2' if n=='NAWEAP' and len(factories)==2 else PADS[n][0]
             for n in PADS if n in structures]
    if split:
        extra = [PADS[n][0] for n in PADS if n in structures and n not in MINING_BUILDINGS]
        if bridge_sentry:
            extra.append('驻防犀牛 × 1')
        added = ['建造厂','核电厂','兵营','重工','矿厂','武装采矿车 × 1']
        if extra:
            added.append('红方另加'+'、'.join(extra))
    text(side,y0+119,'每家配置' if split else '苏军加装',17,muted)
    for i in range(2):
        names = '、'.join(added[5*i:5*i+5])
        text(side+84,y0+119+i*26,names or ('无' if i==0 else ''),17,GOLD,True)
    draw.line((side,y0+175,page.width-36,y0+175),fill=line)
    step = min(55,168//max(1,len(plan.steps)-1))
    for i,msg in enumerate(plan.steps):
        y = y0+281+round((i-(len(plan.steps)-1)/2)*step)
        text(side,y,f'{i+1:02}',19,BLUE,True)
        text(side+47,y,msg,20)
    draw.rectangle((side,y0+389,page.width-36,y0+h),fill='#153447')
    note = {'base':'对照说明','rebuild':'从自毁开始计时','economy':'实测提示','recovery':'操作顺序 · 只需过桥一次',
            'restock':'操作顺序 · 只看北岸重工和矿厂'}.get(cls.case,'何时结束' if tempo else '观察结果')
    if group or kirov or ground or mine_raid_trial or flank or bridge_sentry or bridge_post or power_loss:
        note = '全程旁观'
    if cls.case=='kirovlab':
        note = '只需建一座作战实验室'
    rows = plan.report.splitlines()
    text(side+20,y0+(413 if len(rows)>1 else 427),note,17,BLUE,True)
    for i,row in enumerate(rows):
        y = y0+475+round((i-(len(rows)-1)/2)*29)
        text(side+20,y,row,18 if len(rows)>1 else 19,GOLD if len(rows)>1 and i==len(rows)-1 else WHITE,True)
    sec = sections(m)
    balances = [(cls.player,'盟军',BLUE),(RED,'红方' if split else '苏军','#ff9489')]
    if split:
        balances.append((ORANGE,'橙方','#ffb758'))
    for i,(country,label,color) in enumerate(balances):
        funds = 100*int(sec(country+' House')['Credits'])
        text(x0+205*i,y0+h+41,f'{label}    {funds:,}',20,color,True)
    if not split:
        text(x0+414,y0+h+41,'从盟军新战役开始' if show_equipment else '灰色空位供测试加装',16,muted)
    footer = '每轮请求一辆犀牛，全部由北岸重工生产。' if tempo else '测试结束可直接退出，或摧毁右上方核电厂。'
    if cls.case=='powercombo':
        footer = '只数从新重工开出的犀牛，忽略桥上的旧车和采矿车。'
    elif cls.case=='power':
        footer = '核电厂自毁后试验继续。请保留左上方的苏军建造厂。'
    elif cls.case in BRIDGE_SHARED_CASES:
        footer = '金圈是共用的红方重工。金框内的驻军单独计数。'
    elif cls.case=='bridgerelief':
        footer = '金框是驻点，金圈是红方重工。开局补造的矿车另计。'
    elif cls.case=='bridgewatch':
        footer = '金框是驻点。灰熊按计时出发，观察双方抵达的先后。'
    elif cls.case=='bridgestay':
        footer = '金框标出原驻点。本轮只去掉新车的主动选敌指令。'
    elif cls.case=='bridgeloss':
        footer = '金框为原驻点。只看红方重工新造的犀牛，矿车另计。'
    elif bridge_post:
        footer = '金圈标出红方重工。只看犀牛，开局补造的矿车不计入驻军。'
    elif bridge_sentry and flank:
        footer = '金框标出驻军，金圈标出电厂。观察车队能否绕过驻军。'
    elif cls.case=='bridgepair':
        footer = '金框标出原驻点。两辆灰熊从同一处定时出发，桥上无警报。'
    elif cls.case in BRIDGE_FEINT_CASES:
        footer = '金框标出犀牛原驻点。灰熊只跑一趟，桥上没有警报。'
    elif bridge_sentry:
        footer = '金框标出红方驻军。桥上没有警报，两家均无进攻订单。'
    elif cls.case=='flankloop':
        footer = '金圈标出盟军电厂。红方循环进攻，橙方只接报一次。'
    elif flank:
        footer = '金圈标出盟军电厂。两家苏军均无定时进攻。'
    elif cls.case=='mineshared':
        footer = '金框内的犀牛仍独立守矿。两队均向北岸重工要车。'
    elif cls.case=='minezero':
        footer = '只改金框内犀牛的招募标志。受击仍请求三辆犀牛。'
    elif cls.case=='minecombo':
        footer = '金框也是反攻队集结点。两辆矿车共用一次警报。'
    elif sentry:
        footer = '本轮关闭遇袭警报和重工增援，保留正常采矿与补车。'
    elif mine_raid_trial:
        footer = '只有灰熊定时出现。苏军护卫由矿车遇袭触发。'
    elif cls.case=='splitair':
        footer = '首单计时  ·  飞艇 60，犀牛 200。循环间隔均为 900。'
    elif cls.case=='sharedguard':
        footer = '灰熊 16 辆。防空车左翼 16 辆、右翼 11 辆、基地 1 辆。'
    elif cls.case=='shared':
        footer = '盟军共 16 辆灰熊、28 辆防空车。两队首单 60，循环 900。'
    elif cls.case=='v3strict':
        footer = '南岸金圈标出四座工事。两车留在北岸也能远程攻击。'
    elif cls.case=='v3pair':
        footer = '金圈标出四座工事。观察受损工事能否在下轮前回满血。'
    elif cls.case=='v3follow':
        footer = '金圈标出四座工事。犀牛和 V3 各自选择目标。'
    elif cls.case=='v3escort':
        footer = '南岸金圈标出四座工事。比较犀牛与 V3 的选敌。'
    elif cls.case=='v3':
        footer = '南岸金圈标出四座防御建筑。V3 自行选择目标。'
    elif split and ground:
        footer = '从盟军新战役开始。两队自行选敌，不指定路线。'
    elif cls.case=='rhino5':
        footer = '首单 60，循环 360。不指定路线，由车队自行选敌。'
    elif ground:
        footer = '只下单一次，不指定行军路线，由小队自行选敌。'
    elif cls.case=='kirovdirect':
        footer = '保留上局的选敌设置，取消先飞往桥头的指令。'
    elif cls.case=='kirovloop':
        footer = '首单 60，循环 360。飞艇自行选敌，无指定航线。'
    elif cls.case=='kirov3':
        footer = '保留原有九辆防空车，金圈标出两翼新增的八辆。'
    elif cls.case=='kirov3loop':
        footer = '首单 60，循环 900。金圈标出新增的五辆防空车。'
    elif cls.case=='kirovlab':
        footer = '南岸金框为建议位置。保留上局的 22 辆防空车。'
    elif cls.case=='kirovopen':
        footer = '虚线只表示第一段移动，之后由飞艇自行选敌。'
    elif cls.case=='kirovwp':
        footer = '虚线标出新增的移动指令，实际航线以游戏为准。'
    elif kirov:
        footer = '苏军已具备生产条件，盟军无需建造实验室。'
    elif split:
        footer = '从盟军新战役开始。每轮红、橙各出一队。'
    elif group and len(factories)>1:
        footer = '两厂同属一方，每轮只请求一支六车小队。'
    elif group:
        footer = f'每轮向同一座重工请求一队{group[1]}。'
    text(side,y0+h+41,footer,17,muted)
    return page
