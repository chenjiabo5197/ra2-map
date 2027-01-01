"""从南湾 .r2log 逐队核对造齐、选敌和抵近入口。只读回放和参考图。"""
import argparse
from pathlib import Path

from ra2map.recording.identity import read_metadata
from missions.registry import coordinated_keys, lookup
from missions.analysis.sorties import (
    CHECKS, Sortie, definitions, vehicles, members, Tracker, readiness, report,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log',type=Path)
    parser.add_argument('--variant',choices=coordinated_keys(),help='默认按同局版本记录选择，旧记录默认 rich-assault')
    parser.add_argument('--radius',type=int,default=8)
    args = parser.parse_args()
    if args.radius<=0:
        parser.error('入口半径必须为正数')
    entry = read_metadata(args.log).get('entry') or {}
    hint = entry.get('variant') if isinstance(entry,dict) else None
    variant = args.variant or (hint if hint in coordinated_keys() else 'rich-assault')
    print(f'参考版本 {variant}。入口信息不能确认读档版本，继续核对回放中的实际定义。')
    report(args.log,lookup(1,variant),args.radius)


if __name__=='__main__':
    main()
