"""Try Soviet infill on a disposable mission. No changes to sources or published files."""
import argparse
from collections import Counter
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

from .snow_echo import FOUNDATIONS, RED, box
from .registry import select
from .verify_echo import checked_generate

SUPPORT = {'NACNST','NAREFN','NADEPT','NAHAND','NAWEAP','NARADR','NAFLAK','NALASR','TESLA'}


def candidates(mission, name, u, v, radius=8):
    """Find nearby vacant foundations before texturing. Only a full trial checks paths."""
    cells = [(a,b) for a in range(u-radius,u+radius+1) for b in range(v-radius,v+radius+1)]
    for a,b in sorted(cells,key=lambda p:(p[0]-u)**2+(p[1]-v)**2):
        try:
            footprint = mission.foundation(name,a,b)
        except ValueError:
            continue
        x,y,w,h = footprint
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
        path = Path(folder)/'all01t.map'
        data,paths,_ = checked_generate(path,Trial)
        counts = Counter(n for k,h,n,_,_ in data.objects if k=='Structures' and h==RED+' House')
        return counts,len(paths)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--large',action='store_true',help='large South Bay')
    modes.add_argument('--defense',action='store_true',help='small South Bay')
    parser.add_argument('--add',nargs=3,action='append',default=[],metavar=('ID','U','V'),
                        help='try one or more Soviet buildings together, in preview coordinates')
    parser.add_argument('--suggest',nargs=3,metavar=('ID','U','V'),
                        help='list nearby empty sites only, without route checks')
    args = parser.parse_args()
    variant = select(defense=args.defense, large=args.large).cls

    def site(row):
        name,u,v = row
        if name not in SUPPORT or name not in FOUNDATIONS:
            parser.error('supported Soviet buildings: '+', '.join(sorted(SUPPORT)))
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
        print(f'PASS {variant.__name__}: {counts.total()} Soviet buildings, {waves} scripted waves')
        if variant.production:
            print(f'{len(variant.production.assaults)} recurring factory orders, '
                  f'{len(variant.production.guards)} garrison requests, '
                  f'{len(variant.counterattacks)} timed counterattacks')
        print('  '.join(f'{n}={c}' for n,c in sorted(counts.items())))
        if additions:
            print('Trial only. To keep these, append to outposts:',additions)
    except ValueError as error:
        parser.error(str(error))


if __name__=='__main__':
    main()
