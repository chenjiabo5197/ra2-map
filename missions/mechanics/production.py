"""Native RA2 production orders. Opening reinforcements remain separate from the economy."""
from dataclasses import dataclass
from missions.settings import BLUE, TEMPLATE, kv, lines
from missions.mechanics.coordination import AirPair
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
    target: int | None = 1  # None omits the final attack by target category.
    limit: int = 2
    needs_lab: bool = False
    recruitable: bool = False
    priority: int = 5
    via: tuple[int, ...] = ()
    only_target_house_enemy: bool = True
    load_at_rally: bool = False  # Meet on land at lane, then board before following via.
    unload_at: int | None = None  # Land waypoint after the water route.
    return_on_unload: bool = False  # Request a return to the boarding location.
    needs_war_factory: bool = False  # Require the ordering house to own NAWEAP on each request.
    attack_waypoints: tuple[int, ...] = ()  # Attack these cells in order before selecting a category.
    stop_on_allied_yard_loss: bool = False  # Stop new requests once the player has no GAYARD left.
    start_after_allied_yard_loss: bool = False  # Apply the loss condition to the first request only.
    after_arrival_of: str | None = None  # First request waits for another order's last via waypoint.
    arrival_timeout: int | None = None  # Time from starting the route to reaching its last waypoint.
    after_timeout_of: str | None = None  # Alternative first request if that route times out.
    request_deadline: int | None = None  # Absolute map timer for closing a one-shot follow-up.
    handoff_on_breach: int | None = None  # Replace later requests with the existing cross-base raid.
    gather_before_attack: bool = False  # Script 53,0. The engine chooses the enemy-side assembly point.

    def __post_init__(self):
        if self.gather_before_attack and self.target is None and not self.attack_waypoints:
            raise ValueError('gather requires a subsequent attack')
        if self.handoff_on_breach is not None and (
                not self.period or self.period<=0 or self.first<=self.period or self.needs_lab
                or self.needs_war_factory or self.stop_on_allied_yard_loss or self.start_after_allied_yard_loss
                or self.after_arrival_of is not None or self.after_timeout_of is not None):
            raise ValueError('breach handoff needs a late, unconditional periodic order')
        if self.stop_on_allied_yard_loss and self.start_after_allied_yard_loss:
            raise ValueError('conflicting Allied yard loss conditions')
        if self.after_arrival_of is not None and self.after_timeout_of is not None:
            raise ValueError('choose arrival or timeout for the first request')
        if self.arrival_timeout is not None and (
                self.arrival_timeout <= 0 or self.period is not None or not self.via):
            raise ValueError('arrival timeout requires a positive delay and a one-shot route')
        if self.request_deadline is not None and (
                type(self.request_deadline) is not int or self.request_deadline <= self.first
                or self.period is not None or not (self.after_arrival_of or self.after_timeout_of)):
            raise ValueError('deadline requires a one-shot follow-up with time to fire')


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
    # Allies with separate starting funds and ordinary ore income, without silo transfers.
    without_depots: tuple[str, ...] = ()
    air_pair: AirPair | None = None

    @property
    def air_clock(self):
        return self.air_pair.resolve(self.assaults) if self.air_pair else None

    @property
    def watch_lab(self):
        return any(order.needs_lab for order in self.assaults)

    @property
    def watch_allied_yard(self):
        return any(o.stop_on_allied_yard_loss or o.start_after_allied_yard_loss for o in self.assaults)

    def arrival_flags(self):
        """Share a single local variable among orders waiting for the same team."""
        orders = {o.name:o for o in self.assaults}
        sources = {o.name for o in self.assaults if o.arrival_timeout is not None}
        for o in self.assaults:
            if o.after_arrival_of is not None:
                sources.add(o.after_arrival_of)
            if o.after_timeout_of is not None:
                source = orders.get(o.after_timeout_of)
                if source is None or source.arrival_timeout is None:
                    raise ValueError(f'no arrival timeout configured for {o.after_timeout_of}')
            if o.request_deadline is not None:
                source = orders.get(o.after_arrival_of or o.after_timeout_of)
                if source is not None:
                    earliest = source.first + o.first + (source.arrival_timeout if o.after_timeout_of else 0)
                    if earliest >= o.request_deadline:
                        raise ValueError(f'follow-up cannot fire before deadline: {o.name}')
        for name in sources:
            seen = set()
            while name is not None:
                if name in seen:
                    raise ValueError(f'cyclic arrival dependency at {name}')
                if name not in orders or not orders[name].via:
                    raise ValueError(f'arrival requires a named order with a route: {name}')
                seen.add(name)
                order = orders[name]
                name = order.after_arrival_of if order.after_arrival_of is not None else order.after_timeout_of
        return {o.name:f'Arrival{i}' for i,o in enumerate(self.assaults) if o.name in sources}

    @property
    def deadlines(self):
        return sorted({o.request_deadline for o in self.assaults if o.request_deadline is not None})

    @property
    def handoffs(self):
        orders = [o for o in self.assaults if o.handoff_on_breach is not None]
        by_line = {o.handoff_on_breach:o for o in orders}
        if len(by_line)!=len(orders):
            raise ValueError('duplicate breach handoff')
        return by_line

    @property
    def raid_windows(self):
        return sorted({o.first-o.period for o in self.handoffs.values()})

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
        if self.watch_allied_yard:
            # Event 57 checks the trigger owner. GAYARD is entry 23 counting from zero.
            yard_lost = len(mission.variables)
            mission.variables.append('AlliedYardLost,0')
            watch = mission.ids.claim_block(1,'Allied yard lost',51)
            trigger(watch,'Allied yard lost',[(57,23)],[act(56,yard_lost)],owner=mission.player)
        arrivals = {}
        for name,flag in self.arrival_flags().items():
            arrivals[name] = len(mission.variables)
            mission.variables.append(f'{flag},0')
        departures, timeouts = {}, {}
        for i,order in enumerate(self.assaults):
            if order.arrival_timeout is None:
                continue
            # Decide once, independently of factory availability or either follow-up delay.
            departures[order.name] = len(mission.variables)
            mission.variables.append(f'Departure{i},0')
            timeouts[order.name] = len(mission.variables)
            mission.variables.append(f'TimedOut{i},0')
            watch = mission.ids.claim_block(1,order.name+' timeout',52)
            trigger(watch,order.name+' timeout',
                    [(13,order.arrival_timeout),(36,departures[order.name]),(37,arrivals[order.name])],
                    [act(56,timeouts[order.name])],owner=mission.command_for(order.lane))
        # Close both alternatives together, even if the scout never started.
        # A latched flag blocks new requests without cancelling an active team.
        closed = {}
        for deadline in self.deadlines:
            closed[deadline] = len(mission.variables)
            mission.variables.append(f'Closed{deadline},0')
            name = f'Close follow-ups {deadline}'
            trigger(mission.ids.claim_block(1,name,52),name,[(13,deadline)],
                    [act(56,closed[deadline])],owner=mission.player)

        # Reserve the same signals the original perimeter alarms would write.
        breaches = {}
        for rally,*_ in mission.alarm_lines:
            if rally in mission.flank_responses:
                breaches[rally] = len(mission.variables)
                mission.variables.append(f'Breach{rally},0')
        for rally,o in self.handoffs.items():
            if rally not in breaches or mission.flank_responses[rally][0]!=o.lane:
                raise ValueError('breach handoff must use the responding lane')
        for timer in self.raid_windows:
            flag = len(mission.variables)
            mission.variables.append(f'RaidWindow{timer},0')
            label = f'Open raid window {timer}'
            trigger(mission.ids.claim_block(1,label,110),label,[(13,timer)],[act(56,flag)],owner=mission.player)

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
                Reinforce='yes' if defense and getattr(order,'reinforce',True) else 'no',Suicide='no',
                OnlyTargetHouseEnemy='yes' if not civilian and getattr(order,'only_target_house_enemy',True) else 'no',
                AreTeamMembersRecruitable='yes' if getattr(order,'recruitable',False) else 'no'))
            return key

        clock = self.air_clock
        for i,order in enumerate(self.assaults):
            script = [f'3,{order.lane}','14,0'] if order.load_at_rally else []
            if order.name in departures:
                script.append(f'39,{departures[order.name]}')
            script.extend(f'3,{wp}' for wp in order.via)
            if order.name in arrivals:
                script.append(f'39,{arrivals[order.name]}')
            if order.unload_at is not None:
                if not order.load_at_rally:
                    raise ValueError('unload requires a pickup order')
                script.extend((f'3,{order.unload_at}','8,2'))
            if order.gather_before_attack:
                script.append('53,0')
            for wp in order.attack_waypoints:
                if wp not in mission.points:
                    raise ValueError(f'missing attack waypoint {wp}')
                script.append(f'1,{wp}')
            if order.target is not None:
                script.append(f'0,{order.target}')
                if order.target != 1:
                    script.append('0,1')
            elif not order.via and not order.attack_waypoints:
                raise ValueError('movement-only order needs a waypoint')
            key = team(offset,order,order.lane,script,priority=order.priority)
            if order.return_on_unload:
                if not order.load_at_rally or order.unload_at is None:
                    raise ValueError('transport return requires pickup and unload')
                sections[key] += '\nTransportsReturnOnUnload=yes'
            offset += 1
            # Create Team (4) requests production, unlike the free Action 80 waves.
            build = act(4,key,1,team_waypoint(order.lane))
            starter,loop = ids.assaults[i]
            if clock and clock.name==order.name:
                clock.register(mission, (starter,loop), mission.command_for(order.lane), build, act)
                continue
            tests = [(13,order.first)]
            if order.needs_lab:
                tests.append((36,mission.lab_flag))
            if order.start_after_allied_yard_loss:
                tests.append((36,yard_lost))
            if order.after_arrival_of is not None:
                tests.append((36,arrivals[order.after_arrival_of]))
                if order.after_arrival_of in timeouts:
                    tests.append((37,timeouts[order.after_arrival_of]))
            if order.after_timeout_of is not None:
                tests.append((36,timeouts[order.after_timeout_of]))
            if order.request_deadline is not None:
                tests.append((37,closed[order.request_deadline]))
            # Event 32 uses the zero-based BuildingTypes index (NAWEAP is the 15th entry).
            conditions = [(32,14)] if order.needs_war_factory else []
            if order.stop_on_allied_yard_loss:
                conditions.append((37,yard_lost))
            if order.handoff_on_breach is not None:
                conditions.append((37,breaches[order.handoff_on_breach]))
            tests.extend(conditions)
            owner = mission.command_for(order.lane)
            if loop is None:
                trigger(starter,order.name,tests,[build],owner=owner)
                continue
            trigger(starter,order.name,tests,[build,act(53,f'0100{loop:04d}',2)],owner=owner)
            trigger(loop,order.name+' repeat',[(13,order.period),*conditions],[build],
                    repeat=True,owner=owner,disabled=True)

        # Append extra squads at an existing rally after support, keeping the
        # original patrol and counterattack team IDs usable in older replays.
        first, extra = {}, []
        for index,guard in enumerate(self.guards):
            if guard.rally in first or guard.on_attack:
                extra.append((index,guard))
            else:
                first[guard.rally] = index,guard
        offset = register_guards(mission,offset,team,first.values(),indices[BLUE])
        if any(unit=='ZEP' for order in self.assaults for _,unit in order.force):
            sections['ZEP'] = kv(dict(CanPassiveAquire='yes',OpportunityFire='yes'))
        configure_mining(mission,self.miners_per_refinery)
        offset = register_support(mission,offset,team,indices[BLUE])
        return register_guards(mission,offset,team,extra,indices[BLUE])
