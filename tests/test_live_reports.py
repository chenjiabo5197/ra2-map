"""Campaign replay of patrols, repairs, aircraft and damage."""

from pathlib import Path
from types import SimpleNamespace
import struct
import tempfile

from ra2map.recording import naval, posts, repairs
from ra2map import live as l
from ra2map import live_details as d, live_report, trace

from tests.live_support import LiveTestCase, record


class LiveReportsTest(LiveTestCase):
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
