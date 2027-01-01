"""Timed waves, reserves and counterattacks. These never consume factory orders."""
from ra2map.triggers import act, team_waypoint
from missions.settings import kv, lines


def reinforcement(mission,n, num, label, seconds, start, force, route, friendly=False, *, announce=True):
    tf,sc,team = (f'03{k:02d}{n:04d}' for k in (1,2,3))
    wp = team_waypoint(start)
    # Action 80 preloads a Full team into its transport. HTK escorts must drive separately.
    full = 'no' if any(unit in ('ENGINEER','HTK') for _,unit in force) else 'yes'
    mission.sections[tf] = lines([f'{count},{unit}' for count,unit in force])+f'\nName={label}\nGroup=-1'
    orders = [f'3,{node}' for node in route]
    # Normal Allied reserves wait for player orders. A scripted raid needs
    # to acquire its own target even when the player has no house enemy.
    attack = '0,1' if mission.production else '0,0'
    raid = friendly and (mission.reserve_target is not None or mission.reserve_strike is not None)
    if friendly and mission.reserve_strike is not None:
        orders.extend((f'1,{mission.reserve_strike}',f'3,{start}'))
    else:
        if friendly:
            attack = f'0,{mission.reserve_target}' if raid else '5,1'
        orders.append(attack)
    mission.sections[sc] = lines(orders)+f'\nName={label}'
    side = mission.player if friendly else mission.command_for(start)
    mission.sections[team] = kv(dict(Name=label,House=side,Script=sc,TaskForce=tf,Waypoint=wp,
        Max=1,Full=full,Group=-1,Priority=5,TechLevel=0,VeteranLevel=1,Aggressive='yes',
        Autocreate='no',Prebuild='no',Recruiter='no',Reinforce='no',Suicide='no',
        OnlyTargetHouseEnemy='no' if raid else 'yes',AreTeamMembersRecruitable='no'))
    actions = [act(80,team,1,wp)]
    if friendly:
        actions.append(act(17,start))
        if announce:  # One EVA call per simultaneous wave, even with separate spawn cells.
            actions.append(act(21,'EVA_ReinforcementsHaveArrived',6))
    mission.trigger(num,label,[(13,seconds)],actions,owner=side)
