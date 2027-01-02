"""Synthetic campaign snapshots only. No Windows installation, game or save required."""
import csv
from pathlib import Path
from types import SimpleNamespace
import struct
import tempfile
import unittest
from unittest.mock import patch

from ra2map.publication import digest, write_manifest
from ra2map.recording.identity import identify_entry, metadata_path, read_metadata
from ra2map.recording import naval, posts, repairs
from ra2map import live as l
from ra2map import live_details as d, live_report, trace


def record(size, fields):
    data = bytearray(size)
    for offset, value in fields.items():
        if isinstance(value, str):
            value = value.encode('ascii') + b'\0'
            data[offset:offset+len(value)] = value
        else:
            struct.pack_into('<I', data, offset, value)
    return data


def fixture():
    player, ai, neutral = 0x10000, 0x30000, 0x50000
    miner, pending, factory, plant = 0x80000, 0x81000, 0x82000, 0x83000
    data = {l.MODE: record(4, {0: 0}), l.FRAME: record(4, {0: 150}),
            l.PLAYER: record(4, {0: player}), l.SCENARIO: record(4, {0: 0xA0000}),
            0xA0000+2108: record(64, {0: 'all01t.map'})}
    for i, (house, name) in enumerate(((player, 'Alliance'), (ai, 'Russians'), (neutral, 'Neutral'))):
        data[house] = record(592, {0: l.HOUSE, 48: i, 292: 40000, 588: 38500})
        data[house+89824] = record(64, {0: name + ' House'})
    for base, items in ((l.HOUSES, (player, ai, neutral)), (l.UNITS, (miner, pending)),
                        (l.BUILDINGS, (plant,))):
        data[base] = record(20, {4: base+32, 8: len(items), 16: len(items)})
        data[base+32] = struct.pack(f'<{len(items)}I', *items)
    data[0x90000] = record(100, {0: l.UNIT_TYPE, 36: 'HARV'})
    data[0x91000] = record(100, {0: l.BUILDING_TYPE, 36: 'NAWEAP'})
    on_map = {108: 500, 136: 48*256+128, 140: 47*256+128, 436: ai}
    for unit in (miner, pending):
        data[unit] = record(1456, {**on_map, 0: l.UNIT, 1452: 0x90000})
    data[plant] = record(1056, {**on_map, 0: l.BUILDING, 1048: 0x91000, 1052: factory})
    data[factory] = record(108, {0: l.FACTORY, 36: 23, 84: pending, 104: ai})
    return data


class LiveTest(unittest.TestCase):
    def test_repair_report_tracks_dips_and_targets_without_joining_unrelated_stops(self):
        def sample(f,*,hp=70,owner=1,target=2,x=10,ident=72,lock=0,stamp=None):
            def vehicle(i,u,side,life,t=0,team=0):
                return record(1456,{16:i,108:life,136:u*256,140:20*256,436:side,552:t,1220:team})
            objects = {1:'FV#71',2:f'SREF#{ident}',3:'HTNK#81(9,20)',4:'HTNK#82',5:'HTNK#83'}
            records = {(1,1456):vehicle(71,x,1,200,target),(2,1456):vehicle(ident,11,owner,hp),
                       (3,1456):vehicle(81,9,2,300,lock,8),(4,1456):vehicle(82,9,1,300,1),
                       (5,1456):vehicle(83,9,2,0,1)}
            row = trace.Frame(stamp or f*16000,f,0,0,records)
            detail = SimpleNamespace(objects=objects,teams={8:(2,'P14 test')})
            return row,(f,1,'map',[SimpleNamespace(owner=2)]),detail

        samples = [sample(1,hp=3), sample(11,hp=53,lock=2), sample(21,hp=8,lock=1),
                   sample(31,hp=150),sample(41,target=0),sample(51),sample(61),sample(71,hp=40)]
        one,two = repairs.stops(samples)
        self.assertEqual((one.first,one.last,one.samples),(1,31,4))
        self.assertTrue(one.gained and one.damaged)
        self.assertEqual(one.fv_targets,{'HTNK#81/P14'})
        self.assertEqual(one.tank_targets,one.fv_targets)
        self.assertFalse(two.gained or two.fv_targets)
        self.assertTrue(two.damaged)
        for change in (dict(ident=43),dict(x=11),dict(x=8),dict(owner=2),
                       dict(target=0),dict(stamp=4000000)):
            self.assertFalse(list(repairs.stops([sample(1),sample(11,**change),sample(21)])))
        self.assertFalse(list(repairs.stops([sample(1),sample(50),sample(51)])))
        lines = []
        repairs.report(samples,lines.append)
        self.assertIn('光棱净回血 1 段',lines[-1])
        self.assertIn('任一车掉血 2 段',lines[-1])

    def test_post_report_backfills_only_continuous_motionless_moves(self):
        def sample(frame,stamp,*,x=4500,step=0,target=0,missing=False):
            foot = record(1452,{16:7,108:100,136:x,140:9000,152:2,436:100,552:target,1220:88})
            records = {(d.INFANTRY,20):record(20,{4:111,8:1,16:1}),
                       (111,4):record(4,{0:222}),(222,1452):foot}
            row = trace.Frame(stamp,frame,0,0,records)
            sides = [SimpleNamespace(owner=100,vehicles={'HTNK':3})]
            detail = SimpleNamespace(
                teams={88:(100,f'AAA 实例=58 步位参考=S@{step} 编组参考=1'),
                       89:(100,'BBB 实例=59'),90:(100,'BBB 实例=5A')},
                rules={'AAA':'E2×4 FLAKT×2 脚本 S [3,28→5,2→6,1]',
                       'BBB':'HTNK×3 脚本 T [3,31→5,2→3,32→5,2→6,1]'},
                objects={},errors={'步兵缺读'} if missing else set())
            return row,(frame,0,'',sides),detail
        lines = []
        posts.report([sample(1,0),sample(11,200000),sample(21,4500000),sample(31,4700000,target=5)],
                     lines.append,window=20,minimum=20)
        self.assertIn('1–11  50.00  4.0  1.0  1.0  1',lines)
        self.assertIn('21–31  50.00  4.0  1.0  0.5  1',lines)
        self.assertIn('多点巡逻 BBB  同型队伍同时存在峰值 2',lines)
        self.assertIn('驻防与巡逻 AAA  同时在队成员峰值 1  累计不同成员 1',lines)
        for change in (dict(missing=True),dict(x=4501),dict(step=1),dict(target=5)):
            lines = []
            posts.report([sample(1,0),sample(11,200000,**change),sample(21,400000)],
                         lines.append,minimum=20)
            self.assertIn('1–21  50.00  4.0  1.0  0.0  0',lines)

    def test_post_report_counts_a_staged_patrol_once_and_ignores_invalid_loops(self):
        rules = {
            'west':'HTNK×4 脚本 S [3,89→5,130→3,77→5,2→3,78→5,2→6,3]',
            'trial':'HTNK×4 脚本 T [3,24→5,130→3,25→5,2→3,26→5,2→6,3]',
            'single':'HTNK×4 脚本 S [3,89→5,130→3,77→5,2→6,3]',
            'restart':'HTNK×4 脚本 S [3,89→5,130→3,77→5,2→3,78→5,2→6,1]',
            'attack':'HTNK×4 脚本 S [3,89→0,1→3,77→5,2→3,78→5,2→6,3]',
        }
        row = trace.Frame(0,1,0,0,{(d.INFANTRY,20):record(20,{}),
            (1,1456):record(1456,{16:7,108:400,136:512,140:512,436:100,1220:88})})
        detail = SimpleNamespace(teams={k:(100,code) for k,code in enumerate(rules,88)},
                                 objects={1:'HTNK#7'},rules=rules)
        sides = [SimpleNamespace(owner=100,vehicles={'HTNK':1})]
        _,guards,_,patrols,members = posts.assignments(row,sides,detail)
        self.assertEqual(guards,0)
        self.assertEqual(patrols,{'west':1,'trial':1})
        self.assertEqual(members,{'west':{(100,7)}})

    def test_post_report_distinguishes_replacements_from_concurrent_members(self):
        def sample(frame,ids,missing=False):
            records = {(d.INFANTRY,20):record(20,{})}
            # Reuse the same addresses. Only the member IDs change after losses.
            for ptr,ident in enumerate((*ids,11,12,13),1):
                records[ptr,1456] = record(1456,{16:ident,108:0 if ident==11 else 400,
                    136:512,140:512,436:101 if ident==12 else 100,1220:88})
            row = trace.Frame(frame*20000,frame,0,0,records)
            # 11 is dead, 12 belongs to another house, 13 is still in production.
            detail = SimpleNamespace(teams={88:(100,'BBB 实例=58')},
                objects={ptr:'HTNK' for ptr in range(1,len(ids)+3)},
                rules={'BBB':'HTNK×3 脚本 T [3,31→5,2→3,32→5,2→6,1]'},
                errors={'小队缺读'} if missing else set())
            return row,(frame,0,'',[SimpleNamespace(owner=100,vehicles={'HTNK':len(ids)})]),detail
        lines = []
        posts.report([sample(1,[1,2,3]),sample(2,[2,3]),sample(3,[2,3,4]),
                      sample(4,[5,6,7],True),sample(5,[4,2,3])],lines.append)
        self.assertIn('多点巡逻 BBB  同型队伍同时存在峰值 1',lines)
        self.assertIn('驻防与巡逻 BBB  同时在队成员峰值 3  累计不同成员 4',lines)

    def setUp(self):
        self.data = fixture()

    def read(self, address, size):
        self.assertEqual(len(self.data[address]), size)
        return self.data[address]

    def change(self, address, offset, value):
        struct.pack_into('<I', self.data[address], offset, value)

    def expanded(self):
        for key in (0x10000, 0x30000, 0x50000):
            self.data[key+21200] = record(32, {0:2000, 4:85})
        for base, key in ((d.TRIGGERS, 0xb0000), (d.DEFINITIONS, 0xb1000),
                          (d.FACTORIES, 0x82000), (d.TEAMS, 0xb7000), (d.INFANTRY, 0),
                          (d.AI_RULES, 0xba000), (d.AIRCRAFTS, 0)):
            self.data[base] = record(20, {4:base+8, 8:1, 16:int(bool(key))})
            self.data[base+8] = record(4, {0:key})
        self.data.update({
            0xb0000: record(68, {0:d.TRIGGER, 36:0xb1000, 64:1}),
            0xb1000: record(180, {0:d.TRIGGER_TYPE, 36:'Loss1', 172:0xb2000, 176:0xb3000}),
            0xb2000: record(56, {0:d.EVENT, 44:48}),
            0xb3000: record(120, {0:d.ACTION, 44:4, 48:0xb4000}),
            0xb4000: record(224, {0:d.TEAM_TYPE, 36:'Replace', 216:0xb5000, 220:0xb6000}),
            0xb5000: record(564, {0:d.SCRIPT_TYPE, 36:'Return', 160:1, 164:58, 168:15}),
            0xb6000: record(212, {0:d.FORCE, 156:1, 164:1, 168:0x90000}),
            0xb7000: record(156, {0:d.TEAM, 36:0xb4000, 40:0xb8000, 44:0x30000, 72:1}),
            0xb8000: record(48, {0:d.SCRIPT, 36:0xb5000}),
            0xb9000: record(8, {0:0x90000, 4:0x90000}),
            0xba000: record(260, {0:d.AI_RULE, 36:'Miners', 216:0x90000, 220:0xb4000}),
        })
        for offset, value in ((64, 0xb9000), (68, 2), (76, 2)):
            self.change(0x82000, offset, value)
        self.change(0x80000, 16, 41)
        self.change(0x80000, 1220, 0xb7000)
        self.change(0x81000, 16, 42)

    def detailed(self, address, size):
        if address not in self.data:
            raise OSError('模拟读取失败')
        return bytes(self.read(address, size))

    def single_eagle(self):
        self.expanded()
        self.data[0x94000] = record(100,{0:0x79B678,36:'BEAG'})
        self.change(0xb6000,168,0x94000)
        self.change(0xb7000,44,0x10000)
        self.change(0xb7000,56,0x95000)
        self.change(0xb7000,84,0x95000)
        self.data[0x95000] = record(1224,{0:d.AIRCRAFT,16:73,108:160,136:55*256,140:48*256,
                                          436:0x10000,1220:0xb7000})
        self.data[0x91000] = record(100,{0:l.BUILDING_TYPE,36:'NAFLAK'})
        self.change(0x83000,16,99)
        self.change(0x83000,552,0x95000)

    def test_recording_identity_keeps_entry_distinct_from_observed_rules(self):
        self.expanded()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game,logs = root/'installed',root/'logs'
            game.mkdir()
            logs.mkdir()
            entry = game/'ALL01T.MAP'
            entry.write_bytes(b'[Basic]\nName=Example\n[Structures]\n0=French House,GTGCAN,256\n')
            write_manifest(game,1,'rich-defense',entry.name)
            self.assertIsNone(identify_entry(game,'../ALL01T.MAP',root))
            logger = l.Recorder(logs,game=game,revision='abc')
            try:
                snapshot,extra = l.capture(self.detailed)
                logger.record(snapshot,extra)
                path = Path(logger.file.name).with_suffix('.r2log')
                info = read_metadata(path)
                self.assertEqual(info['recorder_commit'],'abc')
                self.assertEqual(info['first_frame'],150)
                self.assertEqual(info['entry']['variant'],'rich-defense')
                self.assertEqual(info['entry']['sha256'],digest(entry))
                self.assertEqual(info['entry']['structures'],{'GTGCAN':1})
                self.assertFalse(info['entry_is_evidence_of_loaded_save'])
                self.assertTrue(extra.rules)
                self.assertEqual(info['observed_rules'],extra.rules)
                entry.write_bytes(b'changed after startup')
                self.change(l.FRAME,0,151)
                snapshot,extra = l.capture(self.detailed)
                extra.rules['later'] = 'new rule'
                logger.record(snapshot,extra)
                updated = read_metadata(path)
                self.assertEqual(updated['entry'],info['entry'])
                self.assertEqual(updated['observed_rules']['later'],'new rule')
            finally:
                logger.close()
            metadata_path(path).write_text('{',encoding='utf8')
            self.assertEqual(read_metadata(path),{})
            metadata_path(path).unlink()
            self.assertEqual(read_metadata(path),{})
            self.assertEqual(len(list(live_report.replay(path))),2)

    def test_metadata_error_does_not_interrupt_recording(self):
        self.expanded()
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                with patch.object(l,'save_metadata',side_effect=OSError('simulated')):
                    status = logger.record(*l.capture(self.detailed))
                self.assertIn('版本记录失败',status)
                path = Path(logger.file.name).with_suffix('.r2log')
            finally:
                logger.close()
            self.assertEqual(len(list(live_report.replay(path))),1)

    def test_single_eagle_and_flak_target_survive_replay(self):
        self.single_eagle()
        expected = 'BEAG#73 位置=(55,48) 生命参考=160 防空炮指向参考=1 NAFLAK#99(48,47)'
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                logger.record(*l.capture(self.detailed))
                path = Path(logger.file.name)
            finally:
                logger.close()
            self.assertIn(expected,path.with_suffix('.txt').read_text(encoding='utf-8-sig'))
            (_,_,detail), = live_report.replay(path.with_suffix('.r2log'))
            self.assertFalse(detail.errors)
            self.assertEqual(list(l.flight_reports(detail)),[expected])

    def test_sea_scorpion_tracked_on_an_air_raid(self):
        self.single_eagle()
        self.data[0x90000] = record(100,{0:l.UNIT_TYPE,36:'HYD'})
        self.change(0x80000,552,0x95000)
        self.change(0x80000,1220,0)
        snapshot,detail = l.capture(self.detailed)
        self.assertIn('HYD#41',next(l.flight_reports(detail)))
        row = SimpleNamespace(records=detail.records,failed=0)
        lines = []
        naval.report([(row,snapshot,detail)],lines.append)
        self.assertTrue(any('HYD#41' in line and '指向 BEAG#73' in line for line in lines))

    def test_bad_flight_references_do_not_discard_base_or_team_evidence(self):
        for address,offset in ((0xb7000,56),(0x95000,436),(0x95000,1220)):
            self.single_eagle()
            self.change(address,offset,0)
            snapshot,detail = l.capture(self.detailed)
            self.assertTrue(snapshot and detail.teams)
            self.assertTrue(any(msg.startswith('黑鹰单机缺读') for msg in detail.errors))
            self.assertNotIn((0x95000,1224),detail.records)
            self.assertFalse(detail.aircraft)

    def two_factories(self):
        self.expanded()
        for base,items in ((l.BUILDINGS,(0x83000,0x84000)),(d.FACTORIES,(0x82000,0x85000)),
                           (l.UNITS,(0x80000,0x81000,0x86000))):
            self.data[base] = record(20,{4:base+32,8:len(items),16:len(items)})
            self.data[base+32] = struct.pack(f'<{len(items)}I',*items)
        self.data[0x92000] = record(100,{0:l.UNIT_TYPE,36:'APOC'})
        self.data[0x84000] = self.data[0x83000].copy()
        self.data[0x85000] = record(108,{0:l.FACTORY,36:11,84:0x86000,104:0x30000})
        self.data[0x86000] = self.data[0x81000].copy()
        self.change(0x84000,1052,0x85000)
        for i,(plant,unit,x,y) in enumerate(((0x83000,0x81000,36,49),(0x84000,0x86000,42,55))):
            self.change(plant,16,10+i)
            self.change(plant,136,x*256+128)
            self.change(plant,140,y*256+128)
            self.change(unit,16,42+i)
            self.change(unit,1452,0x92000)

    def replay_factories(self):
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                logger.record(*l.capture(self.detailed))
                path = Path(logger.file.name)
            finally:
                logger.close()
            with path.open(encoding='utf-8-sig',newline='') as f:
                rows = list(csv.DictReader(f))
            (_,snapshot,detail), = live_report.replay(path.with_suffix('.r2log'))
            self.assertFalse(detail.errors)
            return rows,snapshot[3]

    def test_two_factories_making_the_same_type_keep_distinct_products_in_replay(self):
        self.two_factories()
        (row,),(soviet,) = self.replay_factories()
        self.assertEqual(row['重工数'],'2')
        self.assertEqual(row['在造车辆编号'],'(36,49) APOC#42 | (42,55) APOC#43')
        self.assertEqual(soviet.in_progress,{42:('(36,49)','APOC',23),43:('(42,55)','APOC',11)})
        self.assertNotIn('APOC',soviet.vehicles)

    def test_vehicle_team_changes_follow_built_ids_without_bridging_missing_references(self):
        self.two_factories()
        self.data[0xbc000] = self.data[0xb7000].copy()
        self.data[0xbd000] = record(224, {0:d.TEAM_TYPE,36:'Relief',216:0xb5000,220:0xb6000})
        self.change(0xbc000,36,0xbd000)
        self.data[d.TEAMS] = record(20, {4:0xbe000,8:2,16:2})
        self.data[0xbe000] = struct.pack('<2I',0xb7000,0xbc000)
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                logger.record(*l.capture(self.detailed))
                path = Path(logger.file.name).with_suffix('.r2log')
                self.change(0x84000,1052,0)
                self.change(0x85000,84,0)
                for frame,ref in ((160,0),(170,0xb7000),(180,0xb7000),(190,0xbc000),
                                  (200,0xbf000),(210,0xb7000)):
                    self.change(l.FRAME,0,frame)
                    self.change(0x86000,1220,ref)
                    logger.record(*l.capture(self.detailed))
            finally:
                logger.close()
            lines = []
            live_report.report(path,unit_teams=('APOC',),emit=lines.append)
            events = [line for line in lines if '车辆编组' in line]
            self.assertEqual([line.split()[0] for line in events],['160','170','190','210'])
            self.assertTrue(all('APOC#43' in line and '第150帧 (42,55) 同号在造' in line for line in events))
            self.assertIn('未编队 → Replace@B7000',events[1])
            self.assertIn('第180帧 Replace@B7000 → Relief@BC000',events[2])
            self.assertNotIn('→',events[3])
            self.assertEqual([line for line in lines if line.startswith('在队变更')],
                             ['在队变更  Russians House  APOC  Replace → Relief  原队仍可见  1 次'])

    def test_fleet_matches_combined_conditions_and_new_products_after_each_yard_loss(self):
        detail = SimpleNamespace(errors=set(),objects={},aircraft={},teams={},triggers={},rules={
            'Fleet':'HYD×2 SUB×1 脚本 Patrol',
            'Early':'事件44 事件32 动作4 Fleet','Late':'事件32 事件13 动作4 Fleet',
            'Original':'事件44 动作4 Fleet','Land':'事件13 动作4 Other'})
        row = SimpleNamespace(records={},failed=0)
        def samples():
            for t,(yard,ident) in enumerate(((1,9),(0,9),(0,9),(0,10),(0,10),(0,None),
                                             (1,11),(0,12),(0,12),(0,13))):
                side = l.Side('East',100,owner=7,yards=['NAYARD']*yard,factories=['NAWEAP'])
                if ident:
                    side.in_progress[ident] = ('(2,3)','HTNK',t)
                    side.products.append(f'(2,3) HTNK#{ident}')
                other = l.Side('West',100,owner=8,in_progress={t:('(3,4)','V3',1)})
                yield row,(t,1,None,[side,other]),detail
        lines = []
        naval.report(samples(),lines.append)
        self.assertEqual([s.split()[2] for s in lines if '舰队警报' in s],['Early','Late','Original'])
        self.assertEqual([s.split()[0] for s in lines if '首见在造' in s],['3','9'])
        self.assertEqual([s.split()[0] for s in lines if '船厂缺位' in s and '未见在造' in s],['5'])
        self.assertTrue(any('船厂 0→1' in s for s in lines))
        self.assertTrue(any('船厂 1→0' in s and 'HTNK#12' in s for s in lines))

    def test_shipyard_and_land_factory_then_ship_track_in_replay(self):
        self.two_factories()
        self.data[0x93000] = record(100,{0:l.BUILDING_TYPE,36:'NAYARD'})
        self.data[0x94000] = record(100,{0:l.UNIT_TYPE,36:'HYD'})
        self.change(0x84000,1048,0x93000)
        self.change(0x86000,1452,0x94000)
        self.change(0xb6000,168,0x94000)
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                logger.record(*l.capture(self.detailed))
                path = Path(logger.file.name)
                self.change(0x84000,1052,0)
                self.change(d.FACTORIES,16,1)
                self.data[d.FACTORIES+32] = self.data[d.FACTORIES+32][:4]
                self.change(0x86000,1220,0xb7000)
                for frame,x,y,hp in ((154,46,56,400),(240,53,63,400),(300,53,63,0)):
                    self.change(l.FRAME,0,frame)
                    self.change(0x86000,136,x*256)
                    self.change(0x86000,140,y*256)
                    self.change(0x86000,108,hp)
                    logger.record(*l.capture(self.detailed))
            finally:
                logger.close()
            with path.open(encoding='utf-8-sig',newline='') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[0]['重工数'],'1')
            self.assertEqual(rows[0]['在造车辆编号'],'(36,49) APOC#42')
            self.assertNotIn('NAYARD',rows[0]['重工血量及排队参考'])
            self.assertEqual(rows[0]['船厂数'],'1')
            self.assertIn('排队=空 HYD#43',rows[0]['船厂状态及排队参考'])
            self.assertEqual(rows[0]['在造舰艇及进度'],'NAYARD#11(42,55) HYD#43 11/54')
            self.assertNotIn('HYD',rows[0]['在场车辆'])
            self.assertFalse(rows[0]['在场舰艇'])
            self.assertFalse(rows[1]['在造舰艇及进度'])
            self.assertIn('HYD#43(46,56)',rows[1]['在场舰艇'])
            self.assertIn('HYD#43(53,63)',rows[2]['在场舰艇'])
            self.assertFalse(rows[3]['在场舰艇'])
            trace_path = path.with_suffix('.r2log')
            sides = [snap[3][0] for _,snap,_ in live_report.replay(trace_path)]
            self.assertEqual(sides[0].in_progress[43],('NAYARD#11(42,55)','HYD',11))
            self.assertEqual(sides[1].ships[43].team,0xb7000)
            self.assertEqual(sides[2].ships[43].pos,'(53,63)')
            self.assertEqual(sides[3].ships,{})
            output = []
            live_report.report(trace_path,emit=output.append)
            text = '\n'.join(output)
            self.assertIn('HYD×1',text)
            self.assertIn('HYD#43 在场，与第150帧NAYARD#11(42,55)在造编号相同',text)
            self.assertIn('HYD#43(53,63)',text)
            self.assertIn('HYD#43 不再见于在场舰艇',text)
            events = []
            naval.report(live_report.replay(trace_path),events.append)
            self.assertTrue(any('在造 HYD#43' in line for line in events))
            self.assertTrue(any('HYD#43(46,56)' in line and '小队 Replace' in line for line in events))
            self.assertTrue(any('HYD#43 不再可见' in line for line in events))

    def test_soviet_transport_in_water_and_another_in_production(self):
        self.expanded()
        self.data[0x91000] = record(100,{0:l.BUILDING_TYPE,36:'NAYARD'})
        self.data[0x90000] = record(100,{0:l.UNIT_TYPE,36:'SAPC'})
        self.change(0x80000,108,300)
        (row,),(soviet,) = self.replay_factories()
        self.assertIn('SAPC#42 23/54',row['在造舰艇及进度'])
        self.assertIn('SAPC#41(48,47) HP=300',row['在场舰艇'])
        self.assertEqual(set(soviet.ships),{41})
        self.assertEqual(soviet.ships[41].team,0xb7000)
        self.assertEqual(soviet.in_progress[42][1],'SAPC')

    def test_transport_cargo_report_uses_the_same_sample_and_omits_stale_positions(self):
        self.expanded()
        self.data[0x90000] = record(100,{0:l.UNIT_TYPE,36:'SAPC'})
        self.data[0x94000] = record(100,{0:l.UNIT_TYPE,36:'HTNK'})
        self.change(0x81000,1452,0x94000)
        self.change(0x83000,1052,0)
        self.change(d.FACTORIES,16,0)
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                for frame,count,first in ((150,0,0),(180,1,0x81000),(210,1,0x81000),
                                          (240,1,0x99000),(270,0,0)):
                    self.change(l.FRAME,0,frame)
                    self.change(0x80000,248,count)
                    self.change(0x80000,252,first)
                    logger.record(*l.capture(self.detailed))
                path = Path(logger.file.name).with_suffix('.r2log')
            finally:
                logger.close()
            output = []
            live_report.report(path,emit=output.append)
            self.assertEqual([line for line in output if '载员数参考=' in line],[
                '150  SAPC#41  载员数参考=0 首位引用=无',
                '180  SAPC#41  载员数参考=1 首位引用=HTNK#42',
                '240  SAPC#41  载员数参考=1 首位引用=?',
                '270  SAPC#41  载员数参考=0 首位引用=无'])

    def test_yard_only_house_and_missing_legacy_product_type(self):
        self.expanded()
        self.data[0x91000] = record(100,{0:l.BUILDING_TYPE,36:'GAYARD'})
        self.change(0x30000,292,0)
        self.change(0x30000,588,0)
        self.change(0x80000,108,0)
        self.change(0x81000,1452,0x94000)
        snap,extra = l.capture(self.detailed)
        side, = snap[3]
        self.assertTrue(side.active)
        self.assertTrue(any('在造舰艇类型' in e for e in extra.errors))
        self.assertEqual(side.yard_progress,['GAYARD#0(48,47) ?#42 23/54'])
        self.assertFalse(side.factories or side.vehicles or side.ships)
        self.data[0x94000] = record(100,{0:l.UNIT_TYPE,36:'DEST'})
        self.change(0x82000,76,9999)
        snap,extra = l.capture(self.detailed)
        self.assertIn('排队=? DEST#42',snap[3][0].yards[0])
        self.assertFalse(snap[3][0].ships)
        self.change(0x82000,104,0x10000)
        with self.assertRaisesRegex(ValueError,'归属变化'):
            l.capture(self.detailed)

    def test_two_houses_keep_separate_cash_and_factory_rows_on_the_same_frame(self):
        self.two_factories()
        # Use the third house slot for a second AI in this fixture.
        orange = 0x50000
        self.data[orange+89824] = record(64,{0:'Arabs House'})
        self.change(orange,588,37500)
        for obj,offset in ((0x84000,436),(0x85000,104),(0x86000,436)):
            self.change(obj,offset,orange)
        rows,sides = self.replay_factories()
        self.assertEqual([(r['游戏帧'],r['AI所属方'],r['现金'],r['重工数'],r['在造车辆编号']) for r in rows],
                         [('150','Russians House','38500','1','(36,49) APOC#42'),
                          ('150','Arabs House','37500','1','(42,55) APOC#43')])
        self.assertEqual({s.name:s.in_progress for s in sides},
                         {'Russians House':{42:('(36,49)','APOC',23)},
                          'Arabs House':{43:('(42,55)','APOC',11)}})

    def test_airship_product_flight_and_player_building_health_in_replay(self):
        self.expanded()
        self.data[0x92000] = record(100,{0:l.UNIT_TYPE,36:'ZEP'})
        self.change(0x81000,1452,0x92000)
        self.change(0xb6000,168,0x92000)
        self.change(0x80000,1220,0)
        self.data[0x93000] = record(100,{0:l.BUILDING_TYPE,36:'GAPILL'})
        self.data[0x94000] = record(1056,{0:l.BUILDING,16:77,1048:0x93000,436:0x10000,
                                         108:400,136:56*256+128,140:71*256+128})
        self.data[l.BUILDINGS] = record(20,{4:l.BUILDINGS+32,8:2,16:2})
        self.data[l.BUILDINGS+32] = struct.pack('<2I',0x83000,0x94000)
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                logger.record(*l.capture(self.detailed))
                path = Path(logger.file.name).with_suffix('.r2log')
                self.change(0x83000,1052,0)
                self.change(d.FACTORIES,16,0)
                self.change(0x81000,1220,0xb7000)
                for frame,x,y,hp in ((154,38,49,400),(900,56,71,220)):
                    self.change(l.FRAME,0,frame)
                    self.change(0x81000,136,x*256+128)
                    self.change(0x81000,140,y*256+128)
                    self.change(0x94000,108,hp)
                    logger.record(*l.capture(self.detailed))
            finally:
                logger.close()
            samples = list(live_report.replay(path))
        self.assertEqual(samples[0][1][3][0].in_progress[42][1],'ZEP')
        self.assertEqual([detail.objects[0x81000] for _,_,detail in samples[1:]],
                         ['ZEP#42(38,49)','ZEP#42(56,71)'])
        self.assertEqual(samples[-1][2].objects[0x94000],'GAPILL#77(56,71)')
        self.assertEqual([d.number(row.read(0x94000,1056),108) for row,_,_ in samples],[400,400,220])

    def test_details_and_replay(self):
        self.expanded()
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                first, extra = l.capture(self.detailed)
                self.assertFalse(extra.errors)
                self.assertIn('58,15', extra.rules['Replace'])
                self.assertEqual(extra.rules['Loss1'], '事件48 动作4 Replace')
                self.assertEqual(extra.rules['Miners'], 'AI 条件对象 HARV 主小队 Replace')
                self.assertEqual(extra.queues[0x82000], 'HARV,HARV')
                self.assertIn('Replace', extra.links[0x30000][0])
                logger.record(first, extra)
                path = Path(logger.file.name)
                logger.failure(ValueError('引用变化'))
                logger.failure(OSError('不可读'))
                self.change(l.FRAME, 0, 154)
                self.change(0x30000, 540, 26)
                self.change(0x30000, 588, 39249)
                self.change(0x80000, 108, 360)
                self.change(0x83000, 1052, 0)
                self.change(d.FACTORIES, 16, 0)
                self.change(d.TRIGGERS, 16, 0)
                logger.record(*l.capture(self.detailed))
                self.change(l.FRAME, 0, 220)
                self.change(0x80000, 108, 0)
                self.change(0x81000, 108, 230)
                logger.record(*l.capture(self.detailed))
            finally:
                logger.close()
            with path.open(encoding='utf-8-sig', newline='') as f:
                rows = list(csv.DictReader(f))
            self.assertTrue(all(None not in row and None not in row.values() for row in rows))
            self.assertEqual(rows[1]['现金差额加支出增量'], '775')
            self.assertEqual(rows[1]['期间读取失败次数'], '2')
            self.assertEqual(rows[1]['相邻采样帧差'], '4')
            self.assertEqual(rows[2]['期间读取失败次数'], '0')
            binary = path.with_suffix('.r2log')
            samples = list(live_report.replay(binary))
            self.assertEqual(samples[0][1], first)
            self.assertNotIn((0x82000,108), samples[1][0].records)
            self.assertEqual(samples[-1][1][3][0].tracked[0].hp, 230)
            output = []
            live_report.report(binary, emit=output.append)
            text = '\n'.join(output)
            self.assertIn('在造编号相同', text)
            self.assertIn('同格 66 帧', text)
            self.assertIn('Loss1 未见实例', text)
            self.assertIn('其他净变动 +775', text)
            self.assertIn('读取失败 2 次', text)
            binary.write_bytes(binary.read_bytes()[:-1])
            frames = trace.frames(binary)
            self.assertEqual(next(frames).frame, 150)
            self.assertEqual(next(frames).frame, 154)
            with self.assertRaisesRegex(ValueError, '末尾'):
                next(frames)

    def test_optional_failure_does_not_erase_main_sample(self):
        self.expanded()
        self.change(0x82000, 76, 9999)
        self.change(0xb5000, 160, 51)
        snap, extra = l.capture(self.detailed)
        self.assertEqual(snap[3][0].progress, ['(48,47) HARV 23/54'])
        self.assertNotIn(0x82000, extra.queues)
        self.assertIn('排队=?', extra.plants[0x30000][0])
        self.assertTrue(any('生产队列' in err for err in extra.errors))
        self.assertTrue(any('小队' in err for err in extra.errors))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'optional.r2log'
            with path.open('wb') as f:
                writer = trace.Writer(f)
                writer.append(1, 150, 0, 0, extra.records, extra.errors)
                writer.append(2, 151, 0, 0, extra.records)
            failed, recovered = trace.frames(path)
            self.assertEqual(failed.warnings(), extra.errors)
            self.assertFalse(recovered.warnings())

    def test_partial_return_then_full_delivery_in_offline_replay(self):
        self.expanded()
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                # The same wounded miner leaves with its partial load, then unloads a full one.
                for frame, x, cargo, cash, mission in (
                        (4269, 46, 34, 40200, 7), (4364, 46, 34, 40200, 2),
                        (4698, 51, 34, 40200, 10), (5184, 46, 40, 41200, 7),
                        (5253, 46, 0, 42200, 16)):
                    self.change(l.FRAME, 0, frame)
                    self.change(0x80000, 108, 250)
                    self.change(0x80000, 136, x*256)
                    self.change(0x80000, 152, mission)
                    struct.pack_into('<4f', self.data[0x80000], 660, cargo, 0, 0, 0)
                    self.change(0x30000, 588, cash)
                    snap, extra = l.capture(self.detailed)
                    self.assertEqual(snap[3][0].tracked[0].ore_candidate, cargo)
                    self.assertIn(f'矿槽参考={cargo}/0/0/0', extra.links[0x30000][0])
                    logger.record(snap, extra)
                path = Path(logger.file.name).with_suffix('.r2log')
            finally:
                logger.close()
            lines = []
            live_report.report(path, miner=41, emit=lines.append)
            self.assertTrue(any('34→34' in line and line.endswith('增量 0') for line in lines))
            self.assertTrue(any('40→0' in line and line.endswith('增量 1000') for line in lines))

    def test_disk_pressure_keeps_summary(self):
        self.expanded()
        with tempfile.TemporaryDirectory() as tmp, patch('ra2map.live.shutil.disk_usage') as disk:
            disk.return_value.free = 1024
            logger = l.Recorder(Path(tmp))
            try:
                status = logger.record(*l.capture(self.detailed))
                path = Path(logger.file.name)
            finally:
                logger.close()
            self.assertIn('空间不足', status)
            self.assertFalse(path.with_suffix('.r2log').exists())
            self.assertIn('Russians', path.read_text(encoding='utf-8-sig'))

    def test_loading_excluded_and_read_span_preserved(self):
        self.expanded()
        self.change(l.FRAME, 0, 0)
        self.assertIsNone(l.capture(self.detailed)[0])
        frames = iter((210, 212))
        def read(address, size):
            if address == l.FRAME:
                return struct.pack('<I', next(frames))
            return self.detailed(address, size)
        snap, extra = l.capture(read)
        self.assertEqual((snap[0], extra.span), (210, 2))
        self.assertEqual(l.number(extra.records[l.FRAME, 4]), 210)

    def test_production_is_separate_from_units_in_play(self):
        frame, _, mission, (side,) = l.sample(self.read)
        self.assertEqual((frame, mission, side.name, side.cash), (150, 'ALL01T.MAP', 'Russians House', 38500))
        self.assertEqual(side.miners, ['HARV(48,47)'])
        self.assertEqual(side.vehicles, {'HARV': 1})
        self.assertEqual(side.factories, ['NAWEAP(48,47) HARV'])
        self.assertEqual(side.progress, ['(48,47) HARV 23/54'])
        self.change(0x83000, 1052, 0)
        side = l.sample(self.read)[3][0]
        self.assertEqual(side.vehicles, {'HARV': 2})
        self.assertEqual(side.factories, ['NAWEAP(48,47) 空闲'])
        self.change(0x80000, 108, 0)
        self.change(0x81000, 136, 0)
        self.assertFalse(l.sample(self.read)[3][0].miners)

    def test_non_campaign_skipped_before_object_reads(self):
        for mode in (1, 2, 3, 4, 5):
            self.data = {l.MODE: record(4, {0: mode})}
            self.assertIsNone(l.sample(self.read))

    def test_watcher_can_start_before_game(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(l.CampaignProcess, 'find', return_value=None):
            directory = Path(tmp)
            def stop(_):
                self.assertIn('等待原版 RA2', (directory/'状态.txt').read_text(encoding='utf-8'))
                (directory/'stop').touch()
            with patch.object(l.time, 'sleep', side_effect=stop):
                l.watch(None, directory)
            self.assertFalse(list(directory.glob('*.r2log')))

    def test_status_requires_both_live_lock_and_recent_heartbeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            status = folder/'状态.txt'
            status.write_text('等待原版 RA2 启动',encoding='utf8')
            self.assertFalse(l.watcher_status(folder)[0])
            with patch.object(l,'watcher_locked',return_value=True):
                self.assertEqual(l.watcher_status(folder),(True,'等待原版 RA2 启动'))
                with patch.object(l.time,'time',return_value=status.stat().st_mtime+11):
                    self.assertFalse(l.watcher_status(folder)[0])
                (folder/'stop').touch()
                self.assertFalse(l.watcher_status(folder)[0])

    def test_miner_damage_and_consecutive_factory_orders(self):
        self.change(0x80000,16,41)
        self.change(0x80000,152,10)
        self.change(0x81000,16,42)
        struct.pack_into('<4f', self.data[0x80000], 660, 23.0, 0.0, 0.0, 0.0)
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                logger.record(l.sample(self.read))
                path = Path(logger.file.name)
                self.change(l.FRAME,0,151)
                self.change(0x80000,136,50*256+128)
                logger.record(l.sample(self.read))  # Moving alone is not a damage event.
                self.change(l.FRAME,0,152)
                self.change(0x80000,108,301)
                logger.record(l.sample(self.read))
                self.change(l.FRAME,0,153)
                self.change(0x81000,16,43)
                logger.record(l.sample(self.read))
            finally:
                logger.close()
            with path.open(encoding='utf-8-sig', newline='') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[2]['矿车跟踪'],'HARV#41(50,47) HP=301 任务=10 矿量参考=23')
            self.assertIn('HARV#43',rows[3]['在造车辆编号'])
            events = path.with_suffix('.txt').read_text(encoding='utf-8-sig')
            self.assertNotIn('第151帧',events)
            self.assertIn('第152帧',events)
            self.assertIn('第153帧',events)

    def test_refinery_is_distinct_from_factory(self):
        self.data[0x91000] = record(100,{0:l.BUILDING_TYPE,36:'NAREFN'})
        self.change(0x83000,1052,0)
        side = l.sample(self.read)[3][0]
        self.assertEqual(side.refineries,['NAREFN(48,47) HP=500'])
        self.assertEqual(side.factories,[])

    def test_missing_player_and_unverified_image(self):
        self.change(l.PLAYER, 0, 0)
        self.assertIsNone(l.sample(self.read))
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'game.exe').write_bytes(b'other')
            with self.assertRaises(ValueError):
                l.game_image(tmp)

    def test_inconsistent_samples_rejected(self):
        for address, offset, value in ((l.UNITS, 16, 999999), (0x82000, 104, 0x10000),
                                       (0x82000, 36, 55), (0x90000, 0, 0)):
            with self.subTest(address=address, offset=offset):
                self.data = fixture()
                self.change(address, offset, value)
                with self.assertRaises(ValueError):
                    l.sample(self.read)

    def test_pause_reload_and_zero_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            logger = l.Recorder(directory)
            try:
                start = l.sample(self.read)
                logger.record(start)
                logger.record(start)
                first = Path(logger.file.name)
                logger.record((151, start[1], start[2], [l.Side('Russians House', 0)]))
                logger.record(start)
                self.assertNotEqual(first, Path(logger.file.name))
                logger.record(None)
                self.assertIsNone(logger.file)
            finally:
                logger.close()
            with first.open(encoding='utf-8-sig', newline='') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r['在场矿车'] for r in rows], ['1', '0'])
            self.assertEqual([r['重工数'] for r in rows], ['1', '0'])
            self.assertIn('23/54', rows[0]['重工进度'])
            self.assertIn('无重工', first.with_suffix('.txt').read_text(encoding='utf-8-sig'))
