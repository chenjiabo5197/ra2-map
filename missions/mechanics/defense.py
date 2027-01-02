"""Independent relief, miner replacement, mine escorts, oil capture and interception."""
from dataclasses import dataclass

from ra2map import maplib as ml
from ra2map.triggers import act, team_waypoint
from missions.settings import kv


@dataclass(frozen=True)
class Garrison:
    name: str
    rally: int
    factory: str
    force: tuple[tuple[int, str], ...]
    period: int | None = None
    on_loss: tuple[str, int, int] | None = None  # One original vehicle (name, u, v).
    attack_base_threats: bool = True
    once_at: int | None = None  # A single timed order, independent of combat losses.
    priority: int = 5
    first_at: int | None = None  # Optional phase offset. Subsequent requests keep the original period.
    via: tuple[int, ...] = ()
    station: int | None = None  # Script destination, independent of the team creation waypoint.
    # One shared alarm per group of original vehicles, possibly an allied house's.
    on_attack: tuple[tuple[str, str, int, int], ...] = ()  # country, type, u, v
    only_target_house_enemy: bool = True
    reinforce: bool = True  # Replace casualties in a live team, independent of repeat orders.
    needs_shipyard: bool = False  # Check the ordering house's NAYARD before Action 4.
    needs_radar: bool = False  # Sea Scorpions also require an operational base with NARADR.

    def __post_init__(self):
        if self.needs_shipyard and self.factory!='NAYARD':
            raise ValueError('shipyard condition requires a naval garrison')
        if self.needs_radar and not self.needs_shipyard:
            raise ValueError('naval radar condition requires a shipyard check')
        if self.on_attack and any(v is not None for v in (self.on_loss,self.once_at,self.first_at,self.period)):
            raise ValueError('an attack alarm cannot also wait for a timer or loss')
        if type(self.priority) is not int or self.priority<0:
            raise ValueError('garrison priority must be a non-negative integer')
        if self.first_at is not None and (type(self.first_at) is not int or self.first_at<=0
                or self.once_at is not None or self.on_loss is not None):
            raise ValueError('first_at requires a positive opening timer and a periodic garrison')

    @property
    def destination(self):
        return self.rally if self.station is None else self.station

    def patrol(self):
        # In bridgeloss the attack step selected another target after combat.
        steps = [f'3,{self.destination}']
        if self.attack_base_threats:
            steps.append('0,8')
        for waypoint in self.via:
            steps.extend(['5,2',f'3,{waypoint}'])
        return [*steps,'5,2','6,1']

    def relief_period(self,index):
        if self.on_attack:
            return None
        if self.once_at is not None:
            if self.on_loss is not None or self.period is not None:
                raise ValueError('a one-shot garrison cannot also repeat or wait for a loss')
            if type(self.once_at) is not int or self.once_at<=0:
                raise ValueError('a one-shot garrison needs a positive delay')
            return None
        if self.on_loss is not None:
            if self.period is not None:
                raise ValueError('a loss-triggered garrison cannot also have a timer')
            return None
        # Existing missions stagger the requests for multiple posts.
        if self.period is None:
            return 600+60*index
        if self.period<=0:
            raise ValueError('garrison relief period must be positive')
        return self.period


@dataclass(frozen=True)
class Support:
    name: str
    force: tuple[tuple[int, str], ...]
    limit: int = 1
    only_target_house_enemy: bool = True


@dataclass(frozen=True)
class PerimeterPatrol:
    delay: int
    force: tuple[tuple[int, str], ...]
    route: tuple[int, ...]

    def __post_init__(self):
        if self.delay<=0 or len(set(self.route))<2 or not self.force:
            raise ValueError('a perimeter patrol needs a positive delay, a force and distinct stops')


@dataclass(frozen=True)
class MinerRestock:
    """A local Soviet AI order, checked against live miners after every loss."""
    rally: int
    target: int = 2
    interval: int = 300  # TeamDelays uses frames, unlike mission event 13.

    def register(self,mission,offset,team):
        production = mission.production
        if production.miners_per_refinery is not None or mission.scripted_miners:
            raise ValueError('choose one miner replacement method for stock checks')
        # The IQ threshold and AI polling interval apply to the whole map.
        owner = mission.command_for(self.rally)
        if mission.enemy_countries!=(owner,) or not mission.ignore_global_ai:
            raise ValueError('miner stock checks need one AI and no global AI triggers')
        if self.rally not in mission.points or not 0<self.target<2**31 or self.interval<=0:
            raise ValueError('invalid miner stock check')
        settings = dict(ml.entries(mission.sections.get('General','')))
        settings['TeamDelays'] = ','.join([str(self.interval)]*3)
        mission.sections['General'] = kv(settings)
        mission.sections['IQ'] = kv({'Harvester':production.iq+1})

        # One pending team at a time. Send it to our refinery (NAREFN is
        # BuildingTypes index 15 in RA2), then let the engine handle mining.
        order = Support('Restock miners',((1,'HARV'),))
        key = team(offset,order,self.rally,['58,15'],civilian=True,priority=10)
        num = mission.ids.claim_block(1,order.name,90)
        rule = f'0400{num:04d}'
        # Condition 1 counts our own vehicles. The second little-endian
        # integer is zero (strictly less than), followed by six unused zeros.
        comparator = (self.target.to_bytes(4,'little')+bytes(28)).hex()
        mission.sections['AITriggerTypes'] = kv({rule:
            f'{order.name},{key},{owner},1,1,HARV,{comparator},5000,5000,5000,0,0,2,0,<none>,1,1,1'})
        mission.sections['AITriggerTypesEnable'] = kv({rule:'yes'})


def register_guards(mission,offset,team,orders,player):
    ids = mission.production_ids
    for i,order in orders:
        key = team(offset,order,order.rally,order.patrol(),defense=True,priority=order.priority)
        offset += 1
        # Action 4 can create another team while the previous one is still alive.
        # A loss tag belongs only to the original vehicle and fires once.
        guard = ids.guards[i]
        period = order.relief_period(i)
        # Original RA2 BuildingTypes index (zero-based). This only gates team creation.
        conditions = [(32,61)] if order.needs_shipyard else []
        if order.needs_radar:
            conditions.append((32,13))
        if order.first_at is not None:
            label = order.name+' relief'
            loop = mission.ids.claim_block(1,label+' repeat',110)
            owner = mission.command_for(order.rally)
            build = act(4,key,1,team_waypoint(order.rally))
            mission.trigger(guard,label,[(13,order.first_at),*conditions],
                            [build,act(53,f'0100{loop:04d}',2)],owner=owner)
            mission.trigger(loop,label+' repeat',[(13,period),*conditions],[build],owner=owner,
                            repeat=True,disabled=True)
            continue
        delay = order.once_at if order.once_at is not None else period
        event = (48,0) if delay is None else (13,delay)
        if order.on_attack:
            event = (44,player)
        mission.trigger(guard,order.name+' relief',[event,*conditions],
                [act(4,key,1,team_waypoint(order.rally))],repeat=period is not None,
                owner=mission.command_for(order.rally))

    return offset


def register_support(mission,offset,team,player):
    trigger = mission.trigger
    if mission.production.miner_restock:
        mission.production.miner_restock.register(mission,offset,team)
        offset += 1
    if mission.scripted_miners:
        miners = Support('Replace miner',((1,'HARV'),),len(mission.miners))
        wp = mission.miner_rally
        key = team(offset,miners,wp,mission.miner_script,civilian=True,priority=10)
        offset += 1
        for i in range(len(mission.miners)):
            trigger(mission.miner_start+i,f'Miner loss {i+1}',[mission.miner_order_event(i)],
                    [act(4,key,1,team_waypoint(wp))],owner=mission.command_for(wp))

    # Each post has a single alarm shared by the nearby starting miners.
    # Their task stays Harvest. Only the factory response gets a combat script.
    for wp in mission.mine_posts:
        order = Support(f'Mine relief {wp}',((3,'HTNK'),))
        key = team(offset,order,wp,[f'3,{wp}','0,8','0,1'],priority=9)
        offset += 1
        alarm = [act(4,key,1,team_waypoint(wp))]
        if mission.alarm_sound:
            alarm.append(act(19,mission.alarm_sound,7))
        trigger(mission.mine_ids[wp],order.name,[(44,player)],alarm,owner=mission.command_for(wp))

    if mission.oil_targets:
        oil_start = mission.ids.claim_block(len(mission.oil_targets),'Oil capture',80)
        for i,wp in enumerate(mission.oil_targets):
            order = Support(f'Secure oil {wp}',((1,'SENGINEER'),))
            rally = mission.oil_rallies[wp]
            key = team(offset,order,rally,[f'1,{wp}'],civilian=True)
            offset += 1
            trigger(oil_start+i,order.name,[(13,mission.oil_first+150*i)],
                    [act(4,key,1,team_waypoint(rally))],owner=mission.command_for(rally))

    if mission.alarm_lines:
        offset = register_intercepts(mission,offset,team,player)
    return offset


def on_perimeter(x, y, left, right, top, bottom=None):
    """Two rows across a road, or a two-cell border around a base in preview UV."""
    if bottom is None:
        return left<=x<=right and top<=y<top+2
    return (left<=x<=right and top<=y<=bottom
            and min(x-left, right-x, y-top, bottom-y)<2)


def register_intercepts(mission,offset,team,player):
    trigger = mission.trigger
    # First Allied crossing of each line requests a local intercept, once.
    first = mission.ids.claim_block(len(mission.alarm_lines),'Base perimeter',90)
    cells = {}
    for i,(rally,*bounds) in enumerate(mission.alarm_lines):
        num = first+i
        force,direct = mission.intercepts[rally]
        order = Support(f'Intercept {rally}',force,
                        only_target_house_enemy=mission.intercept_only_target_house_enemy)
        script = ['0,1'] if direct else [f'3,{rally}','0,1']
        if len(bounds)==4:
            # Keep the second response on its home post after the breach.
            script = [f'3,{rally}','5,2','6,1']
        elif rally in mission.intercept_routes:
            # Order once. Survivors return to the threatened sector without
            # requesting replacements or marching on an unrelated enemy base.
            front,rear = mission.intercept_routes[rally]
            script = [f'3,{front}','5,2',f'3,{rear}','5,2','6,1']
            if rally in mission.intercept_staging:
                post,ticks = mission.intercept_staging[rally]
                # Script jump lines are one-based. Do not repeat the initial hold.
                script = [f'3,{post}',f'5,{ticks}',*script[:-1],'6,3']
        key = team(offset,order,rally,script,priority=8,direct=direct)
        offset += 1
        alarm = [act(80 if direct else 4,key,1,team_waypoint(rally))]
        if mission.alarm_sound:
            alarm.append(act(19,mission.alarm_sound,7))
        if rally in mission.flank_responses:
            # Signal the other house: its own factories must supply the raid.
            lane,target = mission.flank_responses[rally]
            signal = mission.variables.index(f'Breach{rally},0')
            alarm.append(act(56,signal))
            raid = Support(f'Counter raid {rally}',mission.flank_force(rally),
                           only_target_house_enemy=mission.flank_restricted(rally))
            attack = [f'0,{target}','0,1']
            if rally in mission.flank_clear_defenses:
                attack.insert(0,'0,7')
            if rally in mission.flank_assembly:
                attack.insert(0,f'3,{mission.flank_assembly[rally]}')
            response = team(offset,raid,lane,attack,priority=8)
            offset += 1
            response_id = mission.ids.claim_block(1,raid.name,100)
            build = act(4,response,1,team_waypoint(lane))
            trigger(response_id,raid.name,[(36,signal)],[build],owner=mission.command_for(lane))
            prior = mission.production.handoffs.get(rally)
            if prior:
                # Keep the immediate response. Reuse its team and Max for
                # late requests only after both the opening and the breach.
                window = mission.variables.index(f'RaidWindow{prior.first-prior.period},0')
                label = raid.name+' follow'
                trigger(mission.ids.claim_block(1,label,110),label,
                        [(13,prior.period),(36,window),(36,signal)],[build],
                        repeat=True,owner=mission.command_for(lane))
        # Only the route loops. Repeating the factory request stacks living
        # patrols indefinitely, even with Max=1 on the TeamType.
        patrol = mission.perimeter_patrols.get(rally)
        if patrol:
            label = f'Perimeter patrol {rally}'
            dispatch = mission.ids.claim_block(1,label,120)
            alarm.append(act(53,f'0100{dispatch:04d}',2))
            route = [op for wp in patrol.route for op in (f'3,{wp}','5,2')]
            patrol_team = team(offset,Support(label,patrol.force,only_target_house_enemy=False),
                               rally,[*route,'6,1'],defense=True,priority=7)
            offset += 1
            trigger(dispatch,label,[(13,patrol.delay)],[act(4,patrol_team,1,team_waypoint(rally))],
                    disabled=True,owner=mission.command_for(rally))
        trigger(num,order.name,[(1,player)],alarm,owner=mission.command_for(rally))
        kinds = ('water',) if rally in mission.naval_alarms else ('snow','grass','road','concrete','ice')
        for p,tile in mission.tiles.items():
            x,y = ml.project(*p,mission.width)
            if tile['level'] or not on_perimeter(x,y,*bounds):
                continue
            if p in mission.deck:
                if rally in mission.naval_alarms:
                    continue
            elif ml.terrain_kind(tile['index']) not in kinds or p in mission.busy or p in mission.trees:
                continue
            cells[ml.code(p)] = f'0200{num:04d}'
    mission.sections['CellTags'] = kv(cells)
    return offset
