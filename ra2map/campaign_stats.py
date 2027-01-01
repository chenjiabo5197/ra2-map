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
AA = {'NAFLAK', 'NASAM'}
GROUND = {'TESLA', 'ATESLA', 'GTGCAN', 'GAPILL', 'NALASR'}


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
    sides = {}
    for index, h in d['Houses'].items():
        # Some editors leave an unused final "13=House" paired with an empty country.
        if (h == 'House' and d['Countries'].get(index) == '' and
                d.get(h) == {'NodeCount': ''} and h != player and
                not any(obj[1] == h for obj in m.objects)):
            continue
        country = d[h].get('Country')
        if not country or country in sides:
            raise ValueError(f'Expected one campaign house per country at {h}')
        sides[country] = h
    others = set(sides.values()) - allies - {player, 'Neutral House', 'Special House'}
    triggers = {k: v.split(',') for k, v in d.get('Triggers', {}).items()}
    orders = list(actions(d))
    # Action 36 can transfer all objects of its trigger owner, even an entire base.
    transfers = {sides[triggers[k][0]] for k, op, arg in orders
                 if op == 36 and d['Countries'].get(arg) == d[player]['Country']}
    retained = others - transfers
    structures = [(h, n) for kind, h, n, _, _ in m.objects if kind == 'Structures']
    initial = Counter(n for h, n in structures if h in others)
    buildings = Counter(n for h, n in structures if h in retained)
    base = Counter(n for h, n in structures if h == player)
    opening = {n for kind, h, n, _, _ in m.objects
               if h == player and kind in ('Structures', 'Units')}
    producers = {h for h, n in structures if h in retained and n in FACTORIES}
    miners = sum(kind == 'Units' and h in retained and n in MINERS
                 for kind, h, n, _, _ in m.objects)
    # Count individual trigger IDs once, even when an action is listed many times.
    cell_tags = set(d.get('CellTags', {}).values())
    cell_triggers = {row.split(',')[2] for tag, row in d.get('Tags', {}).items()
                     if tag in cell_tags}
    repeating = {row.split(',')[2] for row in d.get('Tags', {}).values() if row.startswith('2,')}
    reinforcements, requests, repeat_units = set(), set(), set()
    timed, tech, entered, calls, units = set(), set(), set(), set(), set()
    for key, op, arg in orders:
        if op not in (4, 7, 80):
            continue
        team = d[arg]
        owner = sides[team['House']]
        force = {v.split(',')[1] for i, v in d[team['TaskForce']].items() if i.isdigit()}
        if (owner == player and op in (7, 80) and d['Events'][key] == '1,13,0,0'
                and triggers[key][3:7] == ['0', '1', '1', '1']):
            opening.update(force)
        if owner not in others:
            continue
        calls.add(key)
        units.update(force)
        if key in repeating:
            repeat_units.update(force)
            if op == 4:
                requests.add(key)
            else:
                reinforcements.add(key)
        # Classify only single-event triggers. Mixed conditions still count in calls.
        event = d['Events'][key].split(',')
        if event[:2] == ['1', '13']:
            timed.add(key)
        elif event[:2] == ['1', '32'] and triggers[key][0] == d[player]['Country']:
            tech.add(key)
        elif (event[:2] == ['1', '1'] and key in cell_triggers
              and d['Countries'].get(event[3]) == d[player]['Country']):
            entered.add(key)

    general = d.get('General', {})
    return {
        '可玩宽': m.local[2], '可玩高': m.local[3], '可玩宽乘高': m.local[2]*m.local[3],
        '玩家开局资金': int(d[player]['Credits'])*100,
        '简单资金修正字段': int(general.get('CampaignMoneyDeltaEasy', 0)),
        '困难资金修正字段': int(general.get('CampaignMoneyDeltaHard', 0)),
        '玩家开局双阵营建造厂或基地车': int(bool(opening & {'AMCV', 'GACNST'})
                                      and bool(opening & {'SMCV', 'NACNST'})),
        '玩家预置矿厂': base['GAREFN'] + base['NAREFN'],
        '玩家预置防空': sum(base[n] for n in AA),
        '玩家预置地面防御': sum(base[n] for n in GROUND),
        '初始非友军建筑含围墙': initial.total(),
        '其中围墙及常规防御': sum(initial[n] for n in AA | GROUND | {'GAWALL', 'NAWALL'}),
        '可能整方转给玩家数': len(others & transfers),
        '剔除转交后建筑': buildings.total(),
        '建造厂': buildings['GACNST'] + buildings['NACNST'],
        '核电站': buildings['NANRCT'],
        '重工': sum(buildings[n] for n in FACTORIES),
        '兵营': buildings['GAPILE'] + buildings['NAHAND'],
        '矿厂': buildings['GAREFN'] + buildings['NAREFN'],
        '预置矿车': miners,
        '对地固定防御': sum(buildings[n] for n in GROUND),
        '防空炮及爱国者': sum(buildings[n] for n in AA),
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
        '循环调兵触发': len(calls & repeating),
        '循环增援触发': len(reinforcements),
        '循环组队触发': len(requests),
        '循环调兵兵种数': len(repeat_units),
        '循环含空中单位': int(bool(repeat_units & AIR)),
        '文字提示动作': sum(op == 11 for _, op, _ in orders),
        '钻井标记': sum(v.startswith('TIBTRE') for v in m.terrain.values()),
    }


def compare(folder, current=None, *, more=(), quick=False):
    read = ml.MapMetadata if quick else ml.Map

    def row(group, path):
        try:
            return {'分组': group, '文件': path.name, **measure(read(path))}
        except (IndexError, KeyError, ValueError) as e:
            raise ValueError(f'{path}: {e}') from e

    groups = set()
    for source in (folder, *more):
        group = source.resolve().name if more else '参考'
        if group in groups or group == '对照':
            raise ValueError(f'Duplicate campaign group: {group}')
        groups.add(group)
        paths = sorted(p for p in source.iterdir() if p.is_file() and p.suffix.lower() == '.map')
        if not paths:
            raise ValueError(f'No campaign .map files found in {source}')
        for p in paths:
            yield row(group, p)
    if current:
        yield row('对照', current)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', type=Path, nargs='+', help='directories of RA2 single-player maps')
    parser.add_argument('--quick', action='store_true', help='skip terrain and overlay decompression')
    parser.add_argument('--compare', type=Path, help='single project map to append for comparison')
    parser.add_argument('--csv', type=Path, help='write UTF-8 CSV, defaults to stdout')
    args = parser.parse_args()
    rows = list(compare(args.folders[0], args.compare, more=args.folders[1:], quick=args.quick))
    for row in rows:
        for field in ('分组', '文件'):
            if row[field].lstrip().startswith(('=', '+', '-', '@')):
                row[field] = "'" + row[field]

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
