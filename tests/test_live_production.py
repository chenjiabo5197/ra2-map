"""Campaign factory production, vehicle transfers, shipyards and cargo."""

import csv
from pathlib import Path
from types import SimpleNamespace
import struct
import tempfile

from ra2map.recording import naval
from ra2map import live as l
from ra2map import live_details as d, live_report

from tests.live_support import LiveTestCase, record


class ProductionReplayTest(LiveTestCase):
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
