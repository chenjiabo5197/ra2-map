"""Read a snapshot or compare two RA2 campaign saves, without launching the game."""
import argparse
import json
from collections import Counter
from pathlib import Path

from . import maplib
from .savegame import MINERS, load


def check_map(snapshot, path):
    """Compare the named definitions we can identify, not full map identity."""
    tables = maplib.sections(path.read_bytes().decode('latin1'))

    def section(name):
        return dict(maplib.entries(tables.get(name, '')))

    if 'Map' not in tables or 'Basic' not in tables:
        raise ValueError('对照文件不是任务地图')
    issues = []
    saved = snapshot['triggers']
    expected = section('Triggers')
    for key in sorted(set(saved) | set(expected)):
        if key not in expected:
            issues.append(f'{key} 只在存档中有触发器定义')
        elif key not in saved:
            issues.append(f'{key} 只在地图中有触发器定义')
        elif expected[key].split(',')[2:3] != [saved[key]['name']]:
            issues.append(f'{key} 触发器名称不同')

    rules = {r['id']: r for r in snapshot['miner_rules']}
    local = []
    for key, row in section('AITriggerTypes').items():
        parts = row.split(',')
        if len(parts) < 7:
            raise ValueError(f'地图 AI 规则 {key} 不完整')
        if parts[5] not in MINERS:
            continue
        team = section(parts[1])
        script = section(team.get('Script', ''))
        force = section(team.get('TaskForce', ''))
        # Scope here is the one-vehicle primary team in MinerRestock.
        if force.get('0') != '1,' + parts[5] or '1' in force:
            continue
        local.append(key)
        steps = {str(i): ','.join(map(str, step)) for i, step in
                 enumerate(rules[key]['steps'])} if key in rules else {}
        if (key not in rules or rules[key]['team'] != parts[1]
                or rules[key]['target'] != parts[5]
                or str(rules[key]['condition']) != parts[4]
                or rules[key]['comparator'] != parts[6].lower()
                or rules[key]['script'] != team.get('Script')
                or rules[key]['force'] != team.get('TaskForce')
                or steps != {k: v for k, v in script.items() if k.isdigit()}):
            issues.append(f'{key} 矿车规则、小队或脚本不一致')
    # A live unit may have moved since the initial placement. A tag is stronger
    # evidence than matching its coordinates, but cannot guarantee identity.
    initial = Counter()
    for line in section('Units').values():
        fields = line.split(',')
        if len(fields) >= 8 and fields[1] in MINERS and fields[7].lower() not in ('', 'none', '<none>'):
            initial[fields[0], fields[1], fields[7]] += 1
    current = Counter((owner, m['type'], m['tag']) for owner, house in snapshot['houses'].items()
                      for m in house['miners'] if m['tag'])
    return dict(file=path.name, local_miners=local, issues=issues,
                starting_miner_tags=sum(initial.values()), matching_miner_tags=sum((initial & current).values()))


def compare(first, second):
    if (first['scenario'] != second['scenario']
            or first['houses'].keys() != second['houses'].keys()
            or {k: t['name'] for k, t in first['triggers'].items()} !=
               {k: t['name'] for k, t in second['triggers'].items()}
            or first['miner_rules'] != second['miner_rules']):
        raise ValueError('场景、所属方或任务定义不同，不能作为同一任务对比')
    result = {}
    for name, before in first['houses'].items():
        after = second['houses'][name]
        changes = {}
        for kind in ('vehicles', 'buildings'):
            delta = Counter(after[kind])
            delta.subtract(before[kind])
            changes[kind] = {k: v for k, v in sorted(delta.items()) if v}
        if any(changes.values()):
            result[name] = changes
    return result


def counts(values, signed=False):
    return '  '.join(f'{key} {v:+d}' if signed else f'{key} × {v}'
                     for key, v in sorted(values.items())) or '无'


def display(s):
    print(f"\n{s['save']}  /  {s['scenario']}  /  存档内部版本 {s['version']}")
    if 'map_check' in s:
        check = s['map_check']
        if check['issues']:
            print(f"警告：与 {check['file']} 存在 {len(check['issues'])} 项差异，请核对版本。")
            for issue in check['issues'][:6]:
                print('  ' + issue)
        else:
            print('对照地图的触发器编号、名称及受检矿车队一致。未比较全部规则。')
            if check['starting_miner_tags']:
                print(f"仍能对应的初始矿车标签  {check['matching_miner_tags']} / {check['starting_miner_tags']}")
    for name, house in s['houses'].items():
        base = {k: v for k, v in house['buildings'].items()
                if k in ('NAREFN', 'GAREFN', 'NAWEAP', 'GAWEAP')}
        if not house['vehicles'] and not base and not house['start_credits']:
            continue
        print(f"\n{name}  |  初始资金 {house['start_credits']:,}  |  推测现金 {house['cash_candidate']:,}")
        print('  矿厂与重工  ' + counts(base))
        print('  有坐标的载具  ' + counts(house['vehicles']))
        for m in house['miners']:
            print(f"  {m['type']}  XY {tuple(m['cell'])}  标签 {m['tag'] or '无'}")

    print('\n生产记录（只统计建筑、生产记录和车辆三者能互相对应的项目）')
    if not s['production']:
        print('  保存时未找到可确认的在造车辆。')
    for item in s['production']:
        print(f"  {item['owner']}  {item['factory']} {item['cell']} → {item['vehicle']}")
    if s['other_factories'] or s['unlocated_vehicles']:
        print(f"  其他生产记录 {s['other_factories']}，无坐标载具 {s['unlocated_vehicles']}。")

    flags = Counter(row['enabled'] for row in s['triggers'].values())
    print(f"\n地图触发器 {len(s['triggers'])} 条  |  启用标志 {flags[True]}  关闭标志 {flags[False]}  无实例 {flags[None]}")
    print('矿车相关规则（存档中有定义，未确认是否执行）')
    for rule in s['miner_rules']:
        source = '对照图内' if rule['id'] in s.get('map_check', {}).get('local_miners', []) else '存档中'
        steps = ' → '.join(f'{a},{b}' for a, b in rule['steps'])
        print(f"  {source}  {rule['id']}  {rule['name']}  {rule['target']}  小队 {rule['team']}  脚本 {steps}")


def main(argv=None):
    parser = argparse.ArgumentParser(description='只读检查原版 RA2 单人战役存档')
    parser.add_argument('save', type=Path, help='第一份 .sav 文件')
    parser.add_argument('--map', type=Path, help='可选，同一版 .map 文件')
    parser.add_argument('--compare', type=Path, help='同一局稍后保存的另一份 .sav 文件')
    parser.add_argument('--json', action='store_true', help='以 JSON 输出到终端')
    args = parser.parse_args(argv)
    snapshots = []
    try:
        for path in [args.save] + ([args.compare] if args.compare else []):
            snap = load(path)
            snap['save'] = path.name
            if args.map:
                snap['map_check'] = check_map(snap, args.map)
            snapshots.append(snap)
        mismatched = any(s.get('map_check', {}).get('issues') for s in snapshots)
        delta = compare(*snapshots) if args.compare and not mismatched else None
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    note = '存档是单个时刻的快照。现金字段待实机校准，数量变化不能证明出厂、采矿或卸矿次数。'
    if args.json:
        print(json.dumps(dict(snapshots=snapshots, changes=delta, note=note), ensure_ascii=False, indent=2))
    else:
        for s in snapshots:
            display(s)
        if delta is not None:
            print('\n第二份减第一份（净变化）')
            for name, changes in delta.items():
                print(f"  {name}  载具 {counts(changes['vehicles'], True)}  建筑 {counts(changes['buildings'], True)}")
            if not delta:
                print('  载具和建筑数量没有变化。')
        print('\n' + note)
    return int(mismatched)


if __name__ == '__main__':
    raise SystemExit(main())
