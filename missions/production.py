"""Native RA2 production orders. Opening reinforcements remain separate from the economy."""
from dataclasses import dataclass
from .snow_echo import RED, TEMPLATE, kv, lines, ml


@dataclass(frozen=True)
class Assault:
    name: str
    lane: int
    first: int
    period: int
    force: tuple[tuple[int, str], ...]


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


@dataclass(frozen=True)
class Production:
    assaults: tuple[Assault, ...]
    guards: tuple[Garrison, ...]
    iq: int = 4
    credits: int = 120

    def allocate(self, ids, start=20):
        """Reserve the start trigger plus a starter/loop pair per assault."""
        first = ids.claim_block(1 + 2*len(self.assaults), 'Soviet production', start)
        return ProductionIds(first, tuple((first+1+2*i, first+2+2*i)
                                         for i in range(len(self.assaults))))

    def register(self, mission, offset, trigger, act):
        sections = mission.sections
        ids = mission.production_ids
        countries = ml.sections(TEMPLATE.read_text(encoding='ascii'))['Countries']
        country, = [k for k,name in ml.entries(countries) if name==RED]
        trigger(ids.start,'Start Soviet production',[(13,0)],
                [act(op,country) for op in (3,13,74)],owner=RED)

        def team(n, order, start, script, defense):
            tf,sc,key = (f'03{k:02d}{n:04d}' for k in (1,2,3))
            sections[tf] = lines([f'{count},{unit}' for count,unit in order.force])+f'\nName={order.name}\nGroup=-1'
            sections[sc] = lines(script)+f'\nName={order.name}'
            # Autocreate=yes lets the engine order missing units from factories.
            # Preplaced troops have the opposite recruitment flags (1,0).
            sections[key] = kv(dict(
                Name=order.name,House=RED,Script=sc,TaskForce=tf,Waypoint=chr(65+start),
                Group=-1,Max=1,Priority=5,TechLevel=0,VeteranLevel=1,
                Full='no' if any(u=='HTK' for _,u in order.force) else 'yes',
                Autocreate='yes',Recruiter='no',Prebuild='no',Aggressive='yes',
                Reinforce='yes' if defense else 'no',Suicide='no',
                OnlyTargetHouseEnemy='yes',AreTeamMembersRecruitable='no'))
            return key

        for i,order in enumerate(self.assaults):
            route = [order.lane,*mission.approaches[order.lane]]
            key = team(offset,order,order.lane,[f'3,{wp}' for wp in route]+['0,0'],False)
            offset += 1
            # Create Team (4) requests production, unlike the free Action 80 waves.
            build = act(4,key,1,chr(65+order.lane))
            starter,loop = ids.assaults[i]
            trigger(starter,order.name,[(13,order.first)],[build,act(53,f'0100{loop:04d}',2)],owner=RED)
            trigger(loop,order.name+' repeat',[(13,order.period)],[build],
                    repeat=True,owner=RED,disabled=True)

        ai = {}
        # Owner has at least one corresponding factory. Comparator is eight LE words.
        comparison = '0100000003000000'+'0'*48
        for i,order in enumerate(self.guards):
            script = [f'3,{order.rally}','5,30','6,1']
            key = team(offset,order,order.rally,script,True)
            offset += 1
            # Local AI rules select replacements up to TeamType.Max, on all difficulties.
            ai[f'0400{i:04d}'] = (f'{order.name},{key},{RED},1,1,{order.factory},{comparison},'
                                 '80.000000,80.000000,80.000000,0,0,2,0,<none>,1,1,1')
        sections['AITriggerTypes'] = kv(ai)
        sections['AITriggerTypesEnable'] = kv({key:'yes' for key in ai})
        return offset
