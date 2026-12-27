"""Native RA2 production orders. Opening reinforcements remain separate from the economy."""
from dataclasses import dataclass
from missions.settings import BLUE, TEMPLATE, kv, lines
from missions.mechanics.economy import DepotGroup, DepotRules, configure_mining
from missions.mechanics.defense import Garrison, MinerRestock, register_guards, register_support
from ra2map import maplib as ml
from ra2map.triggers import team_waypoint


@dataclass(frozen=True)
class Assault:
    name: str
    lane: int
    first: int
    period: int | None  # None requests one team without enabling a repeat trigger.
    force: tuple[tuple[int, str], ...]
    target: int = 1
    limit: int = 2
    needs_lab: bool = False
    recruitable: bool = False
    priority: int = 5
    via: tuple[int, ...] = ()
    only_target_house_enemy: bool = True


@dataclass(frozen=True)
class ProductionIds:
    start: int
    assaults: tuple[tuple[int, int | None], ...]
    guards: tuple[int, ...]


@dataclass(frozen=True)
class Production(DepotRules):
    assaults: tuple[Assault, ...] = ()
    guards: tuple[Garrison, ...] = ()
    iq: int = 4
    credits: int = 120
    depots: tuple[tuple[int, int], ...] = ()
    miners_per_refinery: int | None = 1
    depot_plan: tuple[DepotGroup, ...] = ()
    miner_restock: MinerRestock | None = None

    @property
    def watch_lab(self):
        return any(order.needs_lab for order in self.assaults)

    @property
    def loop_count(self):
        return sum(order.period is not None for order in self.assaults)

    def allocate(self, ids, start=20):
        """Reserve the start trigger, orders with optional loops, then guards."""
        count = 1 + len(self.assaults) + self.loop_count + len(self.guards)
        first = ids.claim_block(count, 'Soviet production', start)
        slots = iter(range(first+1, first+count))
        assaults = tuple((next(slots), next(slots) if o.period is not None else None)
                         for o in self.assaults)
        return ProductionIds(first, assaults, tuple(slots))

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
            notice = [act(56,mission.lab_flag)]
            if mission.air_alert is not None:
                notice.append(act(17,mission.air_alert))
            trigger(watch,'Allied lab spotted',[(32,6)],notice,owner=BLUE)

        def team(n, order, start, script, defense=False, civilian=False, priority=5, direct=False):
            tf,sc,key = (f'03{k:02d}{n:04d}' for k in (1,2,3))
            sections[tf] = lines([f'{count},{unit}' for count,unit in order.force])+f'\nName={order.name}\nGroup=-1'
            sections[sc] = lines(script)+f'\nName={order.name}'
            # Autocreate=yes lets the engine order missing units from factories.
            # Preplaced troops have the opposite recruitment flags (1,0).
            sections[key] = kv(dict(
                Name=order.name,House=mission.command_for(start),Script=sc,TaskForce=tf,Waypoint=team_waypoint(start),
                Group=-1,Max=1 if defense else order.limit,Priority=priority,TechLevel=0,VeteranLevel=1,
                Full='no',
                Autocreate='no' if direct else 'yes',Recruiter='no',Prebuild='no',Aggressive='no' if civilian else 'yes',
                Reinforce='yes' if defense else 'no',Suicide='no',
                OnlyTargetHouseEnemy='yes' if not civilian and getattr(order,'only_target_house_enemy',True) else 'no',
                AreTeamMembersRecruitable='yes' if getattr(order,'recruitable',False) else 'no'))
            return key

        for i,order in enumerate(self.assaults):
            # Only add a movement step when the order explicitly requests one.
            script = [*(f'3,{wp}' for wp in order.via),f'0,{order.target}']
            if order.target != 1:
                script.append('0,1')
            key = team(offset,order,order.lane,script,priority=order.priority)
            offset += 1
            # Create Team (4) requests production, unlike the free Action 80 waves.
            build = act(4,key,1,team_waypoint(order.lane))
            starter,loop = ids.assaults[i]
            tests = [(13,order.first)]
            if order.needs_lab:
                tests.append((36,mission.lab_flag))
            owner = mission.command_for(order.lane)
            if loop is None:
                trigger(starter,order.name,tests,[build],owner=owner)
                continue
            trigger(starter,order.name,tests,[build,act(53,f'0100{loop:04d}',2)],owner=owner)
            trigger(loop,order.name+' repeat',[(13,order.period)],[build],
                    repeat=True,owner=owner,disabled=True)

        offset = register_guards(mission,offset,team)
        if any(unit=='ZEP' for order in self.assaults for _,unit in order.force):
            sections['ZEP'] = kv(dict(CanPassiveAquire='yes',OpportunityFire='yes'))
        configure_mining(mission,self.miners_per_refinery)
        return register_support(mission,offset,team,indices[BLUE])
