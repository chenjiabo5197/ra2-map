"""Read-only survey of RA2 mission packs (maps + CSF) into CSV/JSON for design research.

Usage (from project root):
    python -m ra2map.pack_survey --packs "D:\\BaiduNetdiskDownload\\红警2任务001~152"
    python -m ra2map.pack_survey --packs <dir> --out 新关卡/分析

Every .map is parsed with the project's Latin-1 INI reader. Every .csf is
parsed with the XOR-aware string-table parser documented in
docs/skill/references/format-notes.md. Nothing in the source packs is modified.

Outputs (UTF-8 BOM CSV, UTF-8 JSON):
    maps.csv        one row per .map with gameplay-relevant counters
    csf_labels.csv  mission strings and labels used by the same pack's maps
    summary.json    counts, text reference coverage, CSF inventory and failures
"""
import argparse
import csv
import hashlib
import json
import struct
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from . import maplib as ml
from .publication import publish_files

DEFAULT_OUT = Path(__file__).resolve().parent.parent / '新关卡' / '分析'
TEXT_ACTIONS = ('11', '103')
MISSION_PREFIXES = ('mission:', 'brief:', 'desc:', 'loadbrief:', 'story:', 'objective')

FACTORIES = {'GAWEAP', 'NAWEAP'}
BARRACKS = {'GAPILE', 'NAHAND'}
REFINERIES = {'GAREFN', 'NAREFN'}
WALLS = {'GAWALL', 'NAWALL'}
POWER = {'GAPOWR', 'NAPOWR', 'GAGAS', 'NAGAS', 'NANRCT', 'GAAIRC', 'NAAIRC'}
DEFENSE = {
    'GAPILL', 'NALASR', 'ATESLA', 'TESLA', 'GTGCAN', 'GAPILL', 'NASAM',
    'NAFLAK', 'GASAM', 'GATUNK', 'NAPRISM', 'GAPRISM', 'NAFLAK', 'GAFLAK',
    'NAIONC', 'GAIONC', 'NATOMB', 'GATOMB', 'NABUNK', 'GABUNK', 'NAWALL',
    'GAWALL', 'NAMRAD', 'GAMRAD', 'NANRCT', 'GAPSYP', 'NAPSYP', 'GANC',
    'NANC', 'GAWEAP', 'NAWEAP', 'GACNST', 'NACNST',
}
MINERS = {'CMIN', 'HARV', 'CMON'}
AIR = {'ORCA', 'BEAG', 'JUMPJET', 'ZEP', 'Kirov', 'KIROV', 'HARPIER', 'SPY'}


def entries(body):
    return list(ml.entries(body or ''))


def parse_actions(body):
    out = []
    for key, row in entries(body):
        parts = row.split(',')
        try:
            n = int(parts[0])
        except ValueError:
            continue
        rest = parts[1:]
        for i in range(n):
            chunk = rest[i * 8:(i + 1) * 8]
            if not chunk:
                continue
            out.append((key, chunk[0], chunk[1:]))
    return out


def parse_events(body):
    out = []
    for key, row in entries(body):
        parts = row.split(',')
        try:
            n = int(parts[0])
        except ValueError:
            continue
        rest = parts[1:]
        for i in range(n):
            chunk = rest[i * 3:(i + 1) * 3]
            if len(chunk) < 2:
                continue
            out.append((key, chunk[0], chunk[1:]))
    return out


def decode_csf_string(raw):
    """Mission-pack CSF strings have every byte XORed with 0xFF."""
    return bytes(b ^ 0xff for b in raw).decode('utf-16le', errors='replace')


def parse_csf(path):
    data = path.read_bytes()
    if data[:4] != b' FSC':
        raise ValueError(f'not a CSF file: {path}')
    _, version, n_labels, _ = struct.unpack_from('<4sIII', data, 0)
    if len(data) < 24:
        raise ValueError('truncated CSF header')
    off = 24
    labels = []
    for _ in range(n_labels):
        tag = data[off:off + 4]
        off += 4
        if tag != b' LBL':
            raise ValueError(f'bad LBL tag {tag!r} at {off} in {path}')
        n = struct.unpack_from('<I', data, off)[0]
        off += 4
        ln = struct.unpack_from('<I', data, off)[0]
        off += 4
        name = data[off:off + ln].decode('latin1')
        off += ln
        if off > len(data):
            raise ValueError('truncated CSF label')
        for _ in range(n):
            tag = data[off:off + 4]
            off += 4
            if tag not in (b' RTS', b'ERT', b'WRTS'):
                raise ValueError(f'bad STR tag {tag!r} at {off} in {path}')
            sl = struct.unpack_from('<I', data, off)[0]
            off += 4
            text = decode_csf_string(data[off:off + sl * 2])
            off += sl * 2
            if tag in (b'ERT', b'WRTS'):
                xl = struct.unpack_from('<I', data, off)[0]
                off += 4 + xl
            if off > len(data):
                raise ValueError('truncated CSF string')
            labels.append((name, text))
    return version, labels


def measure_map(path):
    row, _ = _map_and_text_refs(path)
    return row


def _map_and_text_refs(path):
    text = path.read_bytes().decode('latin1')
    s = ml.sections(text)
    d = {k: dict(entries(v)) for k, v in s.items() if not k.endswith(('Pack', 'Pack5'))}
    props = dict(entries(s.get('Map', '')))
    size = list(map(int, props['Size'].split(',')))
    local = [int(float(v)) for v in props.get('LocalSize', props['Size']).split(',')]
    basic = dict(entries(s.get('Basic', '')))
    player = basic.get('Player', '')

    houses = {i: h for i, h in entries(s.get('Houses', ''))}
    countries = {i: c for i, c in entries(s.get('Countries', ''))}
    house_country = {h: countries.get(i, '') for i, h in houses.items()}
    allies = {h.strip() for h in d.get(player, {}).get('Allies', '').split(',')}

    objects = []
    for kind in ('Structures', 'Units', 'Infantry', 'Aircraft'):
        for _, row in entries(s.get(kind, '')):
            fields = row.split(',')
            if len(fields) >= 2:
                objects.append((kind, fields[0], fields[1]))
    structures = [(h, n) for kind, h, n in objects if kind == 'Structures']
    units = [(h, n) for kind, h, n in objects if kind == 'Units']
    infantry = [(h, n) for kind, h, n in objects if kind == 'Infantry']

    # Count every house except the player and declared allies. Packs often
    # transfer an entire house to the player; those are tracked separately.
    triggers = {k: v.split(',') for k, v in d.get('Triggers', {}).items()}
    actions = parse_actions(s.get('Actions', ''))
    events = parse_events(s.get('Events', ''))
    tags = {k: v.split(',') for k, v in d.get('Tags', {}).items()}
    celltags = set(d.get('CellTags', {}).values())
    repeating = {v[2] for v in tags.values() if len(v) > 2 and v[0] == '2'}

    country2house = {c: h for h, c in house_country.items()}
    transfers = set()
    player_country = d.get(player, {}).get('Country')
    for key, op, params in actions:
        if op == '36' and key in triggers and len(params) >= 2:
            h = country2house.get(triggers[key][0])
            if h and countries.get(params[1]) == player_country:
                transfers.add(h)
    others = set(houses.values()) - allies - {player, 'Neutral House', 'Special House'} - transfers

    action_types = Counter(op for _, op, _ in actions)
    event_types = Counter(op for _, op, _ in events)
    cell_triggers = {tags[tag][2] for tag in celltags
                     if tag in tags and len(tags[tag]) > 2}
    timed = {k for k, op, _ in events if op == '13'}
    tech = {k for k, op, _ in events if op == '32'}
    entered = {k for k, op, _ in events if op == '1' and k in cell_triggers}

    team_calls = set()
    team_units = set()
    repeat_calls = set()
    for key, op, params in actions:
        if op not in ('4', '7', '80') or len(params) < 2:
            continue
        arg = params[1]
        if arg not in d:
            continue
        team = d[arg]
        house = country2house.get(team.get('House'))
        if house not in others:
            continue
        team_calls.add(key)
        if key in repeating:
            repeat_calls.add(key)
        tf = d.get(team.get('TaskForce', ''), {})
        for k, v in tf.items():
            if k.isdigit() and ',' in v:
                team_units.add(v.split(',')[1])

    credits, iq, nodes = {}, {}, {}
    for h in houses.values():
        sec = d.get(h, {})
        if 'Credits' in sec:
            credits[h] = int(sec['Credits'] or 0)
        if 'IQ' in sec:
            iq[h] = int(sec['IQ'] or 0)
        if 'NodeCount' in sec:
            nodes[h] = int(sec['NodeCount'] or 0)

    own_structures = [(h, n) for h, n in structures if h in others]
    own_units = [(h, n) for h, n in units if h in others]
    player_structures = [(h, n) for h, n in structures if h == player]
    count = lambda pairs, names: sum(1 for _, n in pairs if n in names)

    row = {
        '包': path.parent.name,
        '文件': path.name,
        'MD5': hashlib.md5(path.read_bytes()).hexdigest(),
        '剧场': props.get('Theater', ''),
        '地图宽': size[2], '地图高': size[3],
        '可玩宽': local[2], '可玩高': local[3],
        '可玩面积': local[2] * local[3],
        '玩家': player,
        '玩家国家': d.get(player, {}).get('Country', ''),
        '玩家资金': int(d.get(player, {}).get('Credits', 0) or 0) * 100,
        '敌对建筑': len(own_structures),
        '敌对围墙': count(own_structures, WALLS),
        '敌对防御': count(own_structures, DEFENSE - WALLS),
        '敌对重工': count(own_structures, FACTORIES),
        '敌对兵营': count(own_structures, BARRACKS),
        '敌对矿厂': count(own_structures, REFINERIES),
        '敌对电厂': count(own_structures, POWER),
        '敌对矿车': count(own_units, MINERS),
        '敌对单位': len(own_units),
        '敌对步兵': sum(1 for h, _ in infantry if h in others),
        '玩家建筑': len(player_structures),
        '玩家矿厂': count(player_structures, REFINERIES),
        '玩家重工': count(player_structures, FACTORIES),
        '玩家电厂': count(player_structures, POWER),
        '所属方数': len(houses),
        '敌对方数': len(others),
        '最大敌方资金': max((credits[h] for h in others if h in credits), default=0),
        '最高IQ': max((iq[h] for h in others if h in iq), default=0),
        '建设计划节点': sum(nodes[h] for h in others),
        '有建设计划的敌方': sum(1 for h in others if nodes.get(h, 0) > 0),
        '触发器数': len(triggers),
        '事件数': len(events),
        '动作数': len(actions),
        '文字提示动作': action_types['11'],
        '调兵动作': action_types['4'] + action_types['7'] + action_types['80'],
        '敌方调兵触发': len(team_calls),
        '循环调兵触发': len(repeat_calls),
        '计时触发': len(timed),
        '建筑触发': len(tech),
        '进入区域触发': len(entered),
        '蜂鸣/路点': len(d.get('Waypoints', {})),
        'CellTag数': len(celltags),
        'TaskForce数': len(d.get('TaskForces', {})),
        'TeamType数': len(d.get('TeamTypes', {})),
        'AI触发器数': len(d.get('AITriggerTypes', {})),
        '本地AI规则启用': len(d.get('AITriggerTypesEnable', {})),
        '禁用全局AI': int(basic.get('IgnoreGlobalAITriggers', 'no').lower() in ('yes', 'true', '1')),
        '钻井数': sum(1 for v in d.get('Terrain', {}).values() if v.startswith('TIBTRE')),
        '玩家盟友数': len(allies),
        '转交敌方数': len(transfers),
        '调兵兵种': '|'.join(sorted(team_units)),
        '事件类型': '|'.join(f'{k}:{v}' for k, v in sorted(event_types.items())),
        '动作类型': '|'.join(f'{k}:{v}' for k, v in sorted(action_types.items())),
    }
    refs = [(op, params[1]) for _, op, params in actions
            if op in TEXT_ACTIONS and len(params) >= 2 and params[0] == '4']
    return row, refs


def _pack_text(pack, tables, refs, coverage):
    """Count calls, but export each matching CSF record in its original spelling."""
    names = {name for _, _, labels in tables for name, _ in labels}
    folded = {name.casefold() for name in names}
    for op, label in refs:
        if not tables:
            status = 'no_csf'
        elif label in names:
            status = 'exact'
        elif label.casefold() in folded:
            status = 'case_only'
        else:
            status = 'unmatched'
        coverage[op][status] += 1

    referenced = {label.casefold() for _, label in refs}
    for filename, digest, labels in tables:
        for name, text in labels:
            key = name.casefold()
            # Preserve the legacy NAME: subset without importing all generic Name: entries.
            if key in referenced or key.startswith(MISSION_PREFIXES) or name.startswith('NAME:'):
                yield {'包': pack, '文件': filename, 'MD5': digest, '标签': name, '文本': text}


def survey(packs, out):
    """Scan `packs` and write maps.csv, csf_labels.csv and summary.json into `out`."""
    packs, out = Path(packs), Path(out)
    if not packs.is_dir():
        raise ValueError(f'packs directory not found: {packs}')
    rows, csf_rows, csf_files, failures = [], [], [], []
    coverage = {op: dict(exact=0, case_only=0, unmatched=0, no_csf=0) for op in TEXT_ACTIONS}
    for pack in sorted(packs.iterdir()):
        if not pack.is_dir():
            continue
        refs, tables = [], []
        for path in sorted(pack.iterdir()):
            if not path.is_file():
                continue
            suffix = path.suffix.lower()
            if suffix == '.map':
                try:
                    row, map_refs = _map_and_text_refs(path)
                    rows.append(row)
                    refs.extend(map_refs)
                except Exception as exc:
                    failures.append((str(path), type(exc).__name__, str(exc)[:160]))
            elif suffix == '.csf':
                try:
                    version, labels = parse_csf(path)
                    digest = hashlib.md5(path.read_bytes()).hexdigest()
                    csf_files.append((pack.name, path.name, version, len(labels), digest))
                    tables.append((path.name, digest, labels))
                except Exception as exc:
                    failures.append((str(path), type(exc).__name__, str(exc)[:160]))
        # A CSF can sort before its map. Identical maps may ship with different translations.
        csf_rows.extend(_pack_text(pack.name, tables, refs, coverage))

    if failures:
        details = '\n'.join(f'{path}: {kind}: {why}' for path, kind, why in failures[:30])
        raise ValueError(f'{len(failures)} file(s) failed, outputs unchanged:\n{details}')
    if not rows:
        raise ValueError(f'no maps found in pack subfolders of {packs}, outputs unchanged')

    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as temp:
        staged = Path(temp)
        for name, fields, records in (
            ('maps.csv', list(rows[0]), rows),
            ('csf_labels.csv', ['包', '文件', 'MD5', '标签', '文本'], csf_rows),
        ):
            with (staged / name).open('w', encoding='utf-8-sig', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerows(records)
        (staged / 'summary.json').write_text(json.dumps({
            'maps': len(rows), 'csf': csf_files,
            'csf_labels': len(csf_rows), 'text_actions': coverage, 'failures': failures,
        }, ensure_ascii=False, indent=2), encoding='utf-8')
        publish_files(staged, out)
    return {'maps': len(rows), 'csf': len(csf_files),
            'csf_labels': len(csf_rows), 'failures': failures,
            'out': str(out)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packs', required=True,
                        help='directory containing one subfolder per mission pack')
    parser.add_argument('--out', default=str(DEFAULT_OUT),
                        help='output directory (default: 新关卡/分析)')
    args = parser.parse_args(argv)
    try:
        result = survey(args.packs, args.out)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"maps={result['maps']} csf={result['csf']} "
          f"mission_labels={result['csf_labels']} failures={len(result['failures'])}")
    print(f"output: {result['out']}")


if __name__ == '__main__':
    main()
