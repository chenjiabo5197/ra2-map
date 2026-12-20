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
    limit: int = 3
    needs_lab: bool = False


@dataclass(frozen=True)
class Garrison:
    name: str
    rally: int
    factory: str
    force: tuple[tuple[int, str], ...]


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

    @property
    def watch_lab(self):
        return any(order.needs_lab for order in self.assaults)

    def place_depots(self, mission):
        """Place after trees/ore. Each neutral silo has its own one-shot tag."""
        if len(self.depots) != 8:
            raise ValueError('expected 2 base, 2 normal and 4 hard silos')
        mission.depot_start = mission.ids.claim_block(6,'Soviet ore depots',60)
        for i,(u,v) in enumerate(self.depots):
            if i < 2:
                mission.structure(RED,'CAFARM02',u,v)
            else:
                mission.structure(GRAY,'CAFARM02',u,v,f'0200{mission.depot_start+i-2:04d}')

    def register_depots(self, mission, country, trigger, act):
        # 20k baseline + 5k per transfer. 2/4/8 silos at +25% give
        # target yields of 1.5/2/3. Cash on transfer needs an engine test.
        mission.sections['General'] = kv(dict(
            CampaignMoneyDeltaEasy=0,CampaignMoneyDeltaHard=0,PurifierBonus='25%'))
        mission.sections['CAFARM02'] = kv(dict(
            TechLevel=11,OrePurifier='yes',Powered='no',Power=0,NeedsEngineer='no',
            ProduceCashStartup=5000,ProduceCashAmount=0,ProduceCashDelay=0,
            Capturable='no',Unsellable='yes',AIBuildThis='no',BaseNormal='no',
            Selectable='yes',Insignificant='no'))
        for i in range(6):
            trigger(mission.depot_start+i,f'Ore depot {i+1}',[(13,0)],
                    [act(14,country)],owner=RED,
                    difficulties='0,1,1' if i<2 else '0,0,1')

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
        country, = [k for k,name in ml.entries(countries) if name==RED]
        trigger(ids.start,'Start Soviet production',[(13,0)],
                [act(op,country) for op in (3,13,74)],owner=RED)
        if self.depots:
            self.register_depots(mission,country,trigger,act)
        if self.watch_lab:
            # Observe Allied tech independently so air orders remain Soviet.
            watch = mission.ids.claim_block(1,'Allied lab spotted',50)
            trigger(watch,'Allied lab spotted',[(32,6)],
                    [act(56,3),act(17,16)],owner=BLUE)

        def team(n, order, start, script, defense):
            tf,sc,key = (f'03{k:02d}{n:04d}' for k in (1,2,3))
            sections[tf] = lines([f'{count},{unit}' for count,unit in order.force])+f'\nName={order.name}\nGroup=-1'
            sections[sc] = lines(script)+f'\nName={order.name}'
            # Autocreate=yes lets the engine order missing units from factories.
            # Preplaced troops have the opposite recruitment flags (1,0).
            sections[key] = kv(dict(
                Name=order.name,House=RED,Script=sc,TaskForce=tf,Waypoint=chr(65+start),
                Group=-1,Max=1 if defense else order.limit,Priority=5,TechLevel=0,VeteranLevel=1,
                Full='no' if any(u=='HTK' for _,u in order.force) else 'yes',
                Autocreate='yes',Recruiter='no',Prebuild='no',Aggressive='yes',
                Reinforce='yes' if defense else 'no',Suicide='no',
                OnlyTargetHouseEnemy='yes',AreTeamMembersRecruitable='no'))
            return key

        for i,order in enumerate(self.assaults):
            routes = mission.counter_routes if order.lane in mission.counter_routes else mission.approaches
            route = [order.lane,*routes[order.lane]]
            key = team(offset,order,order.lane,[f'3,{wp}' for wp in route]+['0,0'],False)
            offset += 1
            # Create Team (4) requests production, unlike the free Action 80 waves.
            build = act(4,key,1,chr(65+order.lane))
            starter,loop = ids.assaults[i]
            tests = [(13,order.first)]
            if order.needs_lab:
                tests.append((36,3))
            trigger(starter,order.name,tests,[build,act(53,f'0100{loop:04d}',2)],owner=RED)
            trigger(loop,order.name+' repeat',[(13,order.period)],[build],
                    repeat=True,owner=RED,disabled=True)

        for i,order in enumerate(self.guards):
            script = [f'3,{order.rally}','5,30','6,1']
            key = team(offset,order,order.rally,script,True)
            offset += 1
            # Mission triggers replace local AI rules: Action 4 requests the team on a timer.
            # Max=1 makes the order a no-op while the garrison lives and refills after losses.
            guard = ids.guards[i]
            trigger(guard,order.name+' relief',[(13,600+60*i)],
                    [act(4,key,1,chr(65+order.rally))],repeat=True,owner=RED)
        return offset
