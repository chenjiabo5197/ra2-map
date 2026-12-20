"""Build, check or probe any registered mission. --verify reads existing files only."""
import argparse
from .pipeline import publish, verify
from .probe import add_probe_args, probe
from .registry import lookup, variants


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mission',nargs='?',type=int,help='campaign mission number')
    parser.add_argument('--variant',default='default',help='variant key from --list')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--list',action='store_true',help='list registered missions')
    modes.add_argument('--verify',action='store_true',help='read the published map without rebuilding')
    modes.add_argument('--probe',action='store_true',help='generate and check in a temporary directory')
    add_probe_args(parser)
    args = parser.parse_args(argv)
    if (args.verify or args.list) and (args.suggest or args.add):
        parser.error('site trials require --probe or no mode')
    if args.list:
        for spec in variants():
            print(f'{spec.cls.number:02d}  {spec.key:20}  {spec.out.name}/{spec.filename}')
        return
    if args.mission is None:
        parser.error('select a mission number or use --list')
    try:
        spec = lookup(args.mission,args.variant)
        if args.probe or args.add or args.suggest:
            probe(spec,args,parser)
        elif args.verify:
            m,paths,_ = verify(spec.out/spec.filename,spec.cls)
            print(f'PASS {spec.out.name}/{spec.filename} | {len(m.tiles)} tiles, '
                  f'{len(m.objects)} objects, {len(paths)} waves')
        else:
            publish(spec)
    except (ValueError,OSError) as error:
        parser.error(str(error))


if __name__=='__main__':
    main()
