"""Build, check or probe any registered mission. --verify reads existing files only."""
import argparse
from .pipeline import publish, verify
from .probe import add_probe_args, probe
from .registry import LAB, for_class, lookup, variants
from .trials import CASES, PADS, configure


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mission',nargs='?',type=int,help='campaign mission number')
    parser.add_argument('--variant',help='variant key from --list')
    parser.add_argument('--lab',nargs='?',const='base',choices=CASES,
                        help='reuse the same proving ground with one optional test order')
    parser.add_argument('--ai',nargs='+',type=str.upper,choices=PADS,
                        help='place extra Soviet buildings on fixed pads (requires --lab)')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--list',action='store_true',help='list registered missions')
    modes.add_argument('--verify',action='store_true',help='read the published map without rebuilding')
    modes.add_argument('--probe',action='store_true',help='generate and check in a temporary directory')
    add_probe_args(parser)
    args = parser.parse_args(argv)
    if (args.verify or args.list) and (args.suggest or args.add):
        parser.error('site trials require --probe or no mode')
    if args.lab and (args.mission is not None or args.variant or args.add or args.suggest):
        parser.error('use --lab with --ai, without campaign or free-placement options')
    if args.ai and not args.lab:
        parser.error('--ai requires --lab')
    if args.list:
        for spec in variants():
            print(f'{spec.cls.number:02d}  {spec.key:20}  {spec.out.name}/{spec.filename}')
        print(f'--lab  {", ".join(CASES)}  ->  {LAB.out.name}/{LAB.filename}')
        return
    if args.mission is None and not args.lab:
        parser.error('select a mission number, --lab or --list')
    try:
        if args.lab:
            cls = configure(args.lab,args.ai or ())
            spec = for_class(cls)
            print(f'{spec.out.name} | {CASES[cls.case].title} | AI + {", ".join(cls.equipment) or "none"}')
        else:
            spec = lookup(args.mission,args.variant or 'default')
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
