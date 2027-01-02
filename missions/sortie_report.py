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
    parser.add_argument('--responses',action='store_true',help='按防区核对装甲岗、迎击队与反扑队选敌及最近距离')
    parser.add_argument('--after',type=int,help='分兵种分析目标与协同。常规攻坚队按满编帧选取，掩护按 V3 抵近帧选取')
    parser.add_argument('--air-shifts',type=int,nargs='+',default=(),
                        help='将飞艇首伤至末见窗口平移指定帧数，保持正面装甲实测时间不变')
    args = parser.parse_args()
    if args.radius<=0:
        parser.error('入口半径必须为正数')
    if args.after is not None and args.after<0:
        parser.error('起始帧不能为负数')
    entry = read_metadata(args.log).get('entry') or {}
    hint = entry.get('variant') if isinstance(entry,dict) else None
    variant = args.variant or (hint if hint in coordinated_keys() else 'rich-assault')
    print(f'参考版本 {variant}。入口信息不能确认读档版本，继续核对回放中的实际定义。')
    report(args.log,lookup(1,variant),args.radius,after=args.after,responses=args.responses,air_shifts=args.air_shifts)


if __name__=='__main__':
    main()
