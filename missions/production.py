"""Native RA2 production orders. Opening reinforcements remain separate from the economy."""
from dataclasses import dataclass
from .snow_echo import BLUE, GRAY, RED, TEMPLATE, kv, lines, ml


@dataclass(frozen=True)
class Assault:
    name: str
    lane: int
    first: int
    period: int
    force: tuple[tuple[int, str], ...]
    target: int = 1
    limit: int = 2
    needs_lab: bool = False
    recruitable: bool = False
    priority: int = 5


@dataclass(frozen=True)
class Garrison:
    name: str
    rally: int
    factory: str
    force: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class Support:
    name: str
    force: tuple[tuple[int, str], ...]
    limit: int = 1


@dataclass(frozen=True)
class ProductionIds:
    start: int
    assaults: tuple[tuple[int, int], ...]
    guards: tuple[int, ...]


@dataclass(frozen=True)
class Production:
    assaults: tuple[Assault, ...]
    guards: tuple[Garrison, ...]
    iq: int = 4
    credits: int = 120
    depots: tuple[tuple[int, int], ...] = ()
    miners_per_refinery: int = 1

    @property
    def watch_lab(self):
        return any(order.needs_lab for order in self.assaults)

    def depot_groups(self):
        # country, building type, cash on transfer, always-active count, sites
        return ((RED,'CAFARM02',5000,2,self.depots),) if self.depots else ()

    def place_depots(self, mission):
        groups = self.depot_groups()
        count = sum(3*fixed for _,_,_,fixed,_ in groups)
        mission.depot_start = mission.ids.claim_block(count,'Soviet ore depots',60)
        num = mission.depot_start
        for owner,building,_,fixed,sites in groups:
            if len(sites)!=4*fixed:
                raise ValueError('expected 1:1:2 base, normal and hard silos')
            for i,(u,v) in enumerate(sites):
                if i<fixed:
                    mission.structure(owner,building,u,v)
                else:
                    mission.structure(GRAY,building,u,v,f'0200{num:04d}')
                    num += 1

    def register_depots(self, mission, indices, trigger, act):
        # Each producing house needs the same ore multiplier. Split the startup
        # grant among owners so that the total difficulty budget stays constant.
        groups = self.depot_groups()
        fixed = groups[0][3]
        if fixed<=0 or 50%fixed or any(count!=fixed for _,_,_,count,_ in groups):
            raise ValueError('all houses must use the same number of fixed ore depots dividing 50')
        mission.sections['General'] = kv(dict(
            CampaignMoneyDeltaEasy=0,CampaignMoneyDeltaHard=0,PurifierBonus=f'{50//fixed}%'))
        num = mission.depot_start
        for owner,building,grant,_,_ in groups:
            mission.sections[building] = kv(dict(
                TechLevel=11,OrePurifier='yes',Powered='no',Power=0,NeedsEngineer='no',
                ProduceCashStartup=grant,ProduceCashAmount=0,ProduceCashDelay=0,
                Capturable='no',Unsellable='yes',AIBuildThis='no',BaseNormal='no',
                Selectable='yes',Insignificant='no'))
            for i in range(3*fixed):
                trigger(num,f'Ore depot {num-mission.depot_start+1}',[(13,0)],
                        [act(14,indices[owner])],owner=owner,
                        difficulties='0,1,1' if i<fixed else '0,0,1')
                num += 1

    def allocate(self, ids, start=20):
        """Reserve the start trigger, a starter/loop pair per assault, and one trigger per guard."""
        count = 1 + 2*len(self.assaults) + len(self.guards)
        first = ids.claim_block(count, 'Soviet production', start)
        assaults = tuple((first+1+2*i, first+2+2*i) for i in range(len(self.assaults)))
        guards = tuple(range(first+1+2*len(self.assaults), first+count))
        return ProductionIds(first, assaults, guards)

    def register(self, mission, offset, trigger, act):
        sections = mission.sections
        ids = mission.production_ids
        countries = ml.sections(TEMPLATE.read_text(encoding='ascii'))['Countries']
        indices = {name:k for k,name in ml.entries(countries)}
        for i,country in enumerate(mission.enemy_countries):
            num = ids.start if i==0 else mission.ids.claim_block(1,country+' production',51)
            label = 'Start Soviet production' if i==0 else 'Start '+country+' production'
            trigger(num,label,[(13,0)],[act(op,indices[country]) for op in (3,13,74)],owner=country)
        if self.depot_groups():
            self.register_depots(mission,indices,trigger,act)
        if self.watch_lab:
            # Observe Allied tech independently so air orders remain Soviet.
            watch = mission.ids.claim_block(1,'Allied lab spotted',50)
            trigger(watch,'Allied lab spotted',[(32,6)],
                    [act(56,3),act(17,16)],owner=BLUE)

        def team(n, order, start, script, defense=False, civilian=False, priority=5, direct=False):
            tf,sc,key = (f'03{k:02d}{n:04d}' for k in (1,2,3))
            sections[tf] = lines([f'{count},{unit}' for count,unit in order.force])+f'\nName={order.name}\nGroup=-1'
            sections[sc] = lines(script)+f'\nName={order.name}'
            # Autocreate=yes lets the engine order missing units from factories.
            # Preplaced troops have the opposite recruitment flags (1,0).
            sections[key] = kv(dict(
                Name=order.name,House=mission.command_for(start),Script=sc,TaskForce=tf,Waypoint=chr(65+start),
                Group=-1,Max=1 if defense else order.limit,Priority=priority,TechLevel=0,VeteranLevel=1,
                Full='no',
                Autocreate='no' if direct else 'yes',Recruiter='no',Prebuild='no',Aggressive='no' if civilian else 'yes',
                Reinforce='yes' if defense else 'no',Suicide='no',
                OnlyTargetHouseEnemy='no' if civilian else 'yes',AreTeamMembersRecruitable='yes' if getattr(order,'recruitable',False) else 'no'))
            return key

        for i,order in enumerate(self.assaults):
            # Acquire enemies immediately. Do not wait for a full team at a
            # shared ground waypoint, especially with jumpjet units.
            script = [f'0,{order.target}']
            if order.target != 1:
                script.append('0,1')
            key = team(offset,order,order.lane,script,priority=order.priority)
            offset += 1
            # Create Team (4) requests production, unlike the free Action 80 waves.
            build = act(4,key,1,chr(65+order.lane))
            starter,loop = ids.assaults[i]
            tests = [(13,order.first)]
            if order.needs_lab:
                tests.append((36,3))
            owner = mission.command_for(order.lane)
            trigger(starter,order.name,tests,[build,act(53,f'0100{loop:04d}',2)],owner=owner)
            trigger(loop,order.name+' repeat',[(13,order.period)],[build],
                    repeat=True,owner=owner,disabled=True)

        for i,order in enumerate(self.guards):
            script = [f'3,{order.rally}','0,8','5,2','6,1']
            key = team(offset,order,order.rally,script,True)
            offset += 1
            # Mission triggers replace local AI rules: Action 4 requests the team on a timer.
            # The one-team cap keeps relief requests bounded.
            guard = ids.guards[i]
            trigger(guard,order.name+' relief',[(13,600+60*i)],
                    [act(4,key,1,chr(65+order.rally))],repeat=True,owner=mission.command_for(order.rally))

        if getattr(mission,'alarm_lines',None):
            offset = self.support_orders(mission,offset,team,trigger,act,indices[BLUE])
        return offset

    def support_orders(self, mission, offset, team, trigger, act, player):
        # Kirovs must be able to fire at an opportunity while approaching a structure.
        mission.sections['ZEP'] = kv(dict(CanPassiveAquire='yes',OpportunityFire='yes'))
        # The IQ threshold and fleet target are independent of scripted loss orders.
        mission.sections['IQ'] = 'Harvester=1'
        mission.sections['General'] += f'\nHarvestersPerRefinery={self.miners_per_refinery}'
        if mission.scripted_miners:
            miners = Support('Replace miner',((1,'HARV'),),len(mission.miners))
            key = team(offset,miners,16,['11,10'],civilian=True,priority=10)
            offset += 1
            for i in range(len(mission.miners)):
                trigger(mission.miner_start+i,f'Miner loss {i+1}',[(48,0)],
                        [act(4,key,1,'Q')],owner=RED)

        # Each post has a single alarm shared by the nearby starting miners.
        # Their task stays Harvest. Only the factory response gets a combat script.
        for wp in mission.mine_posts:
            order = Support(f'Mine relief {wp}',((3,'HTNK'),))
            key = team(offset,order,wp,[f'3,{wp}','0,8','0,1'],priority=9)
            offset += 1
            trigger(mission.mine_ids[wp],order.name,[(44,player)],
                    [act(4,key,1,chr(65+wp))],owner=mission.command_for(wp))

        if mission.oil_targets:
            oil_start = mission.ids.claim_block(len(mission.oil_targets),'Oil capture',80)
            for i,wp in enumerate(mission.oil_targets):
                order = Support(f'Secure oil {wp}',((1,'SENGINEER'),))
                key = team(offset,order,14+i,[f'1,{wp}'],civilian=True)
                offset += 1
                trigger(oil_start+i,order.name,[(13,240+150*i)],
                        [act(4,key,1,chr(65+14+i))],owner=RED)

        # First Allied crossing of each line requests a local intercept, once.
        first = mission.ids.claim_block(len(mission.alarm_lines),'Base perimeter',90)
        cells = {}
        for i,(rally,left,right,v) in enumerate(mission.alarm_lines):
            num = first+i
            force,direct = mission.intercepts[rally]
            order = Support(f'Intercept {rally}',force)
            script = ['0,1'] if direct else [f'3,{rally}','0,1']
            key = team(offset,order,rally,script,priority=8,direct=direct)
            offset += 1
            alarm = [act(80 if direct else 4,key,1,chr(65+rally))]
            if rally in mission.flank_responses:
                # Signal the other house: its own factories must supply the raid.
                lane,target = mission.flank_responses[rally]
                signal = len(mission.variables)
                mission.variables.append(f'Breach{rally},0')
                alarm.append(act(56,signal))
                raid = Support(f'Counter raid {rally}',((4,'HTNK'),))
                response = team(offset,raid,lane,[f'0,{target}','0,1'],priority=8)
                offset += 1
                response_id = mission.ids.claim_block(1,raid.name,100)
                trigger(response_id,raid.name,[(36,signal)],
                        [act(4,response,1,chr(65+lane))],owner=mission.command_for(lane))
            trigger(num,order.name,[(1,player)],alarm,owner=mission.command_for(rally))
            for p,tile in mission.tiles.items():
                x,y = ml.project(*p,mission.width)
                if left<=x<=right and v<=y<v+2 and tile['level']==0 and \
                        ml.terrain_kind(tile['index']) in ('snow','grass','road','concrete','ice'):
                    if p not in mission.busy and p not in mission.trees:
                        cells[ml.code(p)] = f'0200{num:04d}'
        mission.sections['CellTags'] = kv(cells)
        return offset
