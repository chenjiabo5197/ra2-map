"""Independent relief, miner replacement, mine escorts, oil capture and interception."""
from dataclasses import dataclass

from ra2map import maplib as ml
from ra2map.triggers import act, team_waypoint
from .settings import kv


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


def register_guards(mission,offset,team):
    ids = mission.production_ids
    for i,order in enumerate(mission.production.guards):
        script = [f'3,{order.rally}','0,8','5,2','6,1']
        key = team(offset,order,order.rally,script,True)
        offset += 1
        # Mission triggers replace local AI rules: Action 4 requests the team on a timer.
        # The one-team cap keeps relief requests bounded.
        guard = ids.guards[i]
        mission.trigger(guard,order.name+' relief',[(13,600+60*i)],
                [act(4,key,1,team_waypoint(order.rally))],repeat=True,owner=mission.command_for(order.rally))

    return offset


def register_support(mission,offset,team,player):
    trigger = mission.trigger
    if mission.scripted_miners:
        miners = Support('Replace miner',((1,'HARV'),),len(mission.miners))
        wp = mission.miner_rally
        key = team(offset,miners,wp,['11,10'],civilian=True,priority=10)
        offset += 1
        for i in range(len(mission.miners)):
            trigger(mission.miner_start+i,f'Miner loss {i+1}',[(48,0)],
                    [act(4,key,1,team_waypoint(wp))],owner=mission.command_for(wp))

    # Each post has a single alarm shared by the nearby starting miners.
    # Their task stays Harvest. Only the factory response gets a combat script.
    for wp in mission.mine_posts:
        order = Support(f'Mine relief {wp}',((3,'HTNK'),))
        key = team(offset,order,wp,[f'3,{wp}','0,8','0,1'],priority=9)
        offset += 1
        trigger(mission.mine_ids[wp],order.name,[(44,player)],
                [act(4,key,1,team_waypoint(wp))],owner=mission.command_for(wp))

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


def register_intercepts(mission,offset,team,player):
    trigger = mission.trigger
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
        alarm = [act(80 if direct else 4,key,1,team_waypoint(rally))]
        if mission.alarm_sound:
            alarm.append(act(19,mission.alarm_sound,7))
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
                    [act(4,response,1,team_waypoint(lane))],owner=mission.command_for(lane))
        trigger(num,order.name,[(1,player)],alarm,owner=mission.command_for(rally))
        kinds = ('water',) if rally in mission.naval_alarms else ('snow','grass','road','concrete','ice')
        for p,tile in mission.tiles.items():
            x,y = ml.project(*p,mission.width)
            if not (left<=x<=right and v<=y<v+2 and tile['level']==0):
                continue
            if p in mission.deck:
                if rally in mission.naval_alarms:
                    continue
            elif ml.terrain_kind(tile['index']) not in kinds or p in mission.busy or p in mission.trees:
                continue
            cells[ml.code(p)] = f'0200{num:04d}'
    mission.sections['CellTags'] = kv(cells)
    return offset
