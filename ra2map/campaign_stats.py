"""Compare RA2 single-player maps offline. Counts describe INI data, not engine outcomes."""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

from . import maplib as ml

FACTORIES = {'GAWEAP', 'NAWEAP'}
AIR = {'ORCA', 'BEAG', 'JUMPJET', 'ZEP'}
MINERS = {'CMIN', 'HARV', 'CMON'}


def actions(sections):
    for key, row in sections.get('Actions', {}).items():
        count, *fields = row.split(',')
        if int(count)*8 != len(fields):
            raise ValueError(f'Bad action count for {key}')
        for i in range(0, len(fields), 8):
            yield key, int(fields[i]), fields[i+2]


def measure(m):
    """Group by the TeamType owner. A player trigger can request enemy reinforcements."""
    d = {k: dict(ml.entries(body)) for k, body in m.sec.items()
         if not k.endswith(('Pack', 'Pack5'))}
    player = d['Basic']['Player']
    allies = {h.strip() for h in d[player].get('Allies', '').split(',')}
    others = set(d['Houses'].values()) - allies - {player, 'Neutral House', 'Special House'}
    sides = {d[h]['Country']: h for h in d['Houses'].values()}
    if len(sides) != len(d['Houses']):
        raise ValueError('Expected one campaign house per country')
    triggers = {k: v.split(',') for k, v in d.get('Triggers', {}).items()}
    orders = list(actions(d))
    # Action 36 can transfer all objects of its trigger owner, even an entire base.
    transfers = {sides[triggers[k][0]] for k, op, arg in orders
                 if op == 36 and d['Countries'].get(arg) == d[player]['Country']}
    retained = others - transfers
    structures = [(h, n) for kind, h, n, _, _ in m.objects if kind == 'Structures']
    initial = Counter(n for h, n in structures if h in others)
    buildings = Counter(n for h, n in structures if h in retained)
    producers = {h for h, n in structures if h in retained and n in FACTORIES}
    miners = sum(kind == 'Units' and h in retained and n in MINERS
                 for kind, h, n, _, _ in m.objects)
    # Count individual trigger IDs once, even when an action is listed many times.
    cell_tags = set(d.get('CellTags', {}).values())
    cell_triggers = {row.split(',')[2] for tag, row in d.get('Tags', {}).items()
                     if tag in cell_tags}
    timed, tech, entered, calls, units = set(), set(), set(), set(), set()
    for key, op, arg in orders:
        if op not in (4, 7, 80):
            continue
        team = d[arg]
        if sides[team['House']] not in others:
            continue
        calls.add(key)
        units.update(v.split(',')[1] for i, v in d[team['TaskForce']].items() if i.isdigit())
        # Classify only single-event triggers. Mixed conditions still count in calls.
        event = d['Events'][key].split(',')
        if event[:2] == ['1', '13']:
            timed.add(key)
        elif event[:2] == ['1', '32'] and triggers[key][0] == d[player]['Country']:
            tech.add(key)
        elif (event[:2] == ['1', '1'] and key in cell_triggers
              and d['Countries'].get(event[3]) == d[player]['Country']):
            entered.add(key)

    return {
        '可玩宽': m.local[2], '可玩高': m.local[3], '可玩宽乘高': m.local[2]*m.local[3],
        '玩家开局资金': int(d[player]['Credits'])*100,
        '玩家预置矿厂': sum(h == player and n in ('GAREFN', 'NAREFN') for h, n in structures),
        '初始非友军建筑含围墙': initial.total(),
        '其中围墙及常规防御': sum(initial[n] for n in (
            'NAWALL', 'GAWALL', 'NAFLAK', 'NASAM', 'TESLA', 'ATESLA', 'GTGCAN', 'GAPILL', 'NALASR')),
        '可能整方转给玩家数': len(others & transfers),
        '剔除转交后建筑': buildings.total(),
        '重工': sum(buildings[n] for n in FACTORIES),
        '兵营': buildings['GAPILE'] + buildings['NAHAND'],
        '矿厂': buildings['GAREFN'] + buildings['NAREFN'],
        '预置矿车': miners,
        '防空炮及爱国者': buildings['NAFLAK'] + buildings['NASAM'],
        '重工所属方数': len(producers),
        '重工方最高Credits原值': max((int(d[h]['Credits']) for h in producers), default=0),
        '重工方最低IQ': min((int(d[h]['IQ']) for h in producers), default=0),
        '重工方NodeCount合计': sum(int(d[h].get('NodeCount') or 0) for h in producers),
        '禁用全局AI': int(d['Basic'].get('IgnoreGlobalAITriggers', 'no').lower() in ('yes','true','1')),
        '本地AI规则': len(d.get('AITriggerTypes', {})),
        '普通触发器': len(triggers),
        '限制难度的触发器': sum(v[4:7] != ['1','1','1'] for v in triggers.values()),
        '非友军调兵触发': len(calls), '其中计时': len(timed),
        '其中玩家拥有建筑': len(tech), '其中玩家进入区域': len(entered),
        '调兵涉及空中单位': int(bool(units & AIR)),
        '文字提示动作': sum(op == 11 for _, op, _ in orders),
        '钻井标记': sum(v.startswith('TIBTRE') for v in m.terrain.values()),
    }


def compare(folder, current=None):
    paths = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == '.map')
    if not paths:
        raise ValueError('No campaign .map files found')
    for p in paths + ([current] if current else []):
        try:
            yield {'分组': '对照' if p is current else '参考', '文件': p.name, **measure(ml.Map(p))}
        except (IndexError, KeyError, ValueError) as e:
            raise ValueError(f'{p.name}: {e}') from e


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='directory of RA2 single-player maps')
    parser.add_argument('--compare', type=Path, help='single project map to append for comparison')
    parser.add_argument('--csv', type=Path, help='write UTF-8 CSV, defaults to stdout')
    args = parser.parse_args()
    rows = list(compare(args.folder, args.compare))
    for row in rows:
        if row['文件'].lstrip().startswith(('=', '+', '-', '@')):
            row['文件'] = "'" + row['文件']

    def output(stream):
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

    if args.csv:
        if args.csv.suffix.lower() != '.csv':
            parser.error('output must be a .csv file')
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open('w', encoding='utf-8-sig', newline='') as stream:
            output(stream)
    else:
        output(sys.stdout)


if __name__ == '__main__':
    main()
