"""Try Soviet infill on a disposable mission. No changes to sources or published files."""
import argparse
from collections import Counter
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

from ra2map.placement import FOUNDATIONS, factory_exit
from ra2map.terrain import box, uv
from missions.pipeline import checked_generate
from missions.registry import for_class

SUPPORT = {'NACNST','NAREFN','NADEPT','NAHAND','NAWEAP','NARADR','NAFLAK','NALASR','TESLA'}


def candidates(mission, name, u, v, radius=8):
    """Find nearby vacant foundations before texturing. Only a full trial checks paths."""
    blocked = mission.physical_cells() | mission.ore.keys() | mission.trees.keys()
    for row in mission.buildings:
        _,kind,_,x,y,*_ = row.split(',')
        if kind=='NAWEAP':
            blocked.add(factory_exit(int(x),int(y)))
    left,top,width,height = mission.local

    def clear(p):
        a,b = uv(p,mission.width)
        return (left<=a<left+width and top<=b<top+height
                and p not in blocked and mission.available(p))

    cells = [(a,b) for a in range(u-radius,u+radius+1) for b in range(v-radius,v+radius+1)]
    for a,b in sorted(cells,key=lambda p:(p[0]-u)**2+(p[1]-v)**2):
        try:
            footprint = mission.foundation(name,a,b)
        except ValueError:
            continue
        x,y,w,h = footprint
        # Some actual foundations extend past the legacy placement pad.
        if not all(clear(p) for p in box(x,y,*FOUNDATIONS[name])):
            continue
        if name=='NAWEAP' and not clear(factory_exit(x,y)):
            continue
        if not mission.protected.isdisjoint(box(*footprint)):
            continue
        if any(p in mission.busy or p in mission.ore or p in mission.trees
               for p in box(x-1,y-1,w+2,h+2)):
            continue
        yield name,a,b


def trial(variant, additions):
    class Trial(variant):
        outposts = (*variant.outposts, *additions)

    with TemporaryDirectory() as folder:
        path = Path(folder)/for_class(variant).filename
        data,paths,_ = checked_generate(path,Trial)
        counts = Counter(n for k,h,n,_,_ in data.objects if k=='Structures' and h in {c+' House' for c in variant.enemy_countries})
        return counts,len(paths)


def add_probe_args(parser):
    parser.add_argument('--add',nargs=3,action='append',default=[],metavar=('ID','U','V'),
                        help='try one or more Soviet buildings together, in preview coordinates')
    parser.add_argument('--suggest',nargs=3,metavar=('ID','U','V'),
                        help='list nearby empty sites only, without route checks')


def probe(spec,args,parser):
    variant = spec.cls
    protected = {n for n,_,_ in variant.goals.targets+variant.goals.protect} if variant.goals else set()
    support = SUPPORT-protected

    def site(row):
        name,u,v = row
        if name not in support or name not in FOUNDATIONS:
            parser.error('supported Soviet buildings: '+', '.join(sorted(support)))
        return name,int(u),int(v)

    try:
        additions = [site(row) for row in args.add]
        if args.suggest:
            mission = variant()
            mission.outposts = (*mission.outposts,*additions)
            mission.layout()
            options = list(islice(candidates(mission,*site(args.suggest)),6))
            if not options:
                parser.error('no vacant foundation nearby')
            print('Vacant sites only. Test with --add before editing outposts.')
            for option in options:
                print(repr(option))
            return
        counts,waves = trial(variant,additions)
        print(f'PASS {variant.__name__}: {counts.total()} enemy buildings, {waves} scripted waves')
        overrides = variant.armor_recruitment | getattr(variant,'reserve_recruitment',{})
        for (name,u,v),(manual,auto) in overrides.items():
            print(f'{name} at UV=({u},{v}) recruitment flags: {manual},{auto}')
        for (name,u,v),health in variant.armor_health.items():
            print(f'{name} at UV=({u},{v}) initial health: {health}/256')
        if variant.production:
            loops = variant.production.loop_count
            singles = len(variant.production.assaults)-loops
            print(f'{singles} one-shot factory orders, {loops} recurring factory orders, '
                  f'{len(variant.production.guards)} garrison requests, '
                  f'timed counterattacks: {len(variant.counterattacks)}')
            for index,guard in enumerate(variant.production.guards):
                period = guard.relief_period(index)
                if guard.once_at is not None:
                    when = f'once at {guard.once_at}'
                elif guard.on_loss is not None:
                    when = f'once on loss of {guard.on_loss}'
                elif guard.on_attack:
                    when = f'once on player attack on any of {len(guard.on_attack)} sentries'
                elif guard.first_at is not None:
                    when = f'first at {guard.first_at}, period {period}'
                else:
                    when = f'period {period}'
                if guard.needs_shipyard:
                    when += ' with own NAYARD'
                if guard.needs_radar:
                    when += ' and NARADR'
                if not guard.reinforce:
                    when += ', no casualty replacements'
                print(f'Garrison: {variant.command_for(guard.rally)} {guard.factory} requests {guard.force} '
                      f'at waypoint {guard.rally}, {when}, priority {guard.priority}, '
                      f'script {" -> ".join(guard.patrol())}')
            if variant.scripted_miners:
                if variant.first_miner_order_delay is not None:
                    print(f'1 timed HARV request (event 13, {variant.first_miner_order_delay}), '
                          f'{len(variant.miners)-1} on loss; no scripted destruction')
                else:
                    print(f'{len(variant.miners)} one-shot miner loss triggers, each requests 1 HARV via Create Team')
            if variant.production.miner_restock:
                print(f'Miner AI rule: own HARV count below {variant.production.miner_restock.target}')
            if variant.mine_posts:
                miners = sum(len(sites) for _,sites in variant.mine_posts.values())
                print(f'Mine defense: {miners} starting HARV, one-shot alarms: {len(variant.mine_posts)}, '
                      'each requests 3 HTNK on attack')
            for wp,(lane,target) in variant.flank_responses.items():
                opening = '0,7 -> ' if wp in variant.flank_clear_defenses else ''
                if wp in variant.flank_assembly:
                    opening = f'3,{variant.flank_assembly[wp]} -> '+opening
                print(f'Breach{wp}: {variant.command_for(wp)} intercept, '
                      f'{variant.command_for(lane)} counter raid, attack {opening}0,{target}')
            if variant.production.miners_per_refinery is not None:
                print(f'Native miner target per refinery: {variant.production.miners_per_refinery}')
        for timer,start,force,route in variant.reserve_orders():
            print(f'Allied reserve at {timer}: {force} from {start} via {route}')
            target,strike = variant.reserve_task(start)
            if strike is not None:
                print(f'Allied reserve: strike waypoint {strike}, then move to {start}')
            if target is not None:
                print(f'Allied reserve: waypoint {start}, attack 0,{target} after route')
        if getattr(variant,'trial_end',None) is not None:
            print(f'Observation ends at timer {variant.trial_end}')
        print('  '.join(f'{n}={c}' for n,c in sorted(counts.items())))
        if additions:
            print('Trial only. To keep these, append to outposts:',additions)
    except ValueError as error:
        parser.error(str(error))


def legacy_main(number):
    from missions.registry import add_modes, select
    parser = argparse.ArgumentParser(description=__doc__)
    if number==1:
        add_modes(parser)
    add_probe_args(parser)
    args = parser.parse_args()
    spec = select(large=args.large) if number==1 else select(mission=number)
    probe(spec,args,parser)
