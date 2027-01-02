"""Synthetic Black Eagle formations and original 1.006 trace compatibility."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ra2map import air_tracking as air, flight_report, live, trace
from ra2map import live_details as d
from tests import live_support


class FormationTest(unittest.TestCase):
    def setUp(self):
        sim = live_support.LiveTestCase()
        sim.setUp()
        sim.single_eagle()
        self.sim = sim
        self.members = [0x95000+0x1000*i for i in range(8)]
        self.team = 0xb7000
        sim.change(0xb6000,164,8)
        sim.change(self.team,72,8)
        # The second reference is not required to be the head.
        sim.change(self.team,56,self.members[3])
        for i,p in enumerate(self.members):
            sim.data[p] = live_support.record(1228,{
                0:d.AIRCRAFT,16:73+i,108:200,136:(65+i)*256+128,140:28*256+128,
                144:900,436:0x10000,552:0x83000,1220:self.team,
                1224:self.members[i+1] if i<7 else 0})
        sim.change(0x83000,1052,0)
        sim.data[0x91000] = live_support.record(100,{0:live.BUILDING_TYPE,36:'NANRCT'})
        sim.data[0x90000] = live_support.record(100,{0:live.UNIT_TYPE,36:'AEGIS'})
        sim.change(0x80000,1220,0)
        sim.change(0x80000,552,self.members[0])
        sim.change(0x82000,84,0)

    def capture(self):
        return live.capture(self.sim.detailed)

    def manual_flight(self):
        sim = self.sim
        sim.change(d.TEAMS,16,0)
        sim.change(0xb3000,44,17)  # No scripted BEAG team or reinforcement.
        sim.data[d.AIRCRAFTS] = live_support.record(20,{4:0xc0000,8:8,16:8})
        sim.data[0xc0000] = live_support.record(32,{4*i:p for i,p in enumerate(self.members)})
        for p in self.members:
            sim.data[p].extend(bytes(1456-1228))
            sim.change(p,1220,0)
            sim.change(p,1452,0x94000)

    def test_player_eagles_without_templates_and_old_replays(self):
        self.manual_flight()
        sim = self.sim
        snap,detail = self.capture()
        self.assertFalse(detail.errors or detail.eagle_sizes or detail.flight_teams)
        self.assertEqual(list(detail.aircraft),self.members)
        self.assertIn('玩家无队',next(live.flight_reports(detail)))
        self.assertTrue(air.needs_burst(detail))
        events = []
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'player.r2log'
            with path.open('xb') as stream:
                writer = trace.Writer(stream)
                legacy = {k:v for k,v in detail.records.items() if k[0] not in self.members+[d.AIRCRAFTS,0xc0000]}
                sim.change(live.FRAME,0,151)
                for p in self.members:
                    sim.change(p,136,62*256+128)
                _,next_detail = self.capture()
                legacy[live.FRAME,4] = live_support.record(4,{0:149})
                for frame,records in ((149,legacy),(150,detail.records),(151,next_detail.records)):
                    writer.append(frame,frame,0,0,records)
            summary = flight_report.report(path,gate=(63,28,-1,0),emit=events.append)
        self.assertEqual(summary.partial,0)
        self.assertEqual(len(summary.gates['玩家无队@150']),8)
        self.assertFalse(any('全队平均' in line for line in events))
        self.assertFalse(summary.planned)

    def test_player_filter_excludes_parked_foreign_queued_and_other_aircraft(self):
        self.manual_flight()
        sim = self.sim
        sim.data[0xd0000] = live_support.record(100,{0:d.AIRCRAFT_TYPE,36:'ORCA'})
        for p,(off,value) in zip(self.members,((144,0),(436,0x30000),(108,0),
                                               (1452,0xd0000),(1220,self.team),(136,0))):
            sim.change(p,off,value)
        sim.change(0x82000,104,0x10000)
        sim.change(0x82000,84,self.members[6])
        _,detail = self.capture()
        self.assertFalse(detail.errors)
        self.assertEqual(list(detail.aircraft),self.members[-1:])
        self.assertTrue(air.needs_burst(detail))
        sim.change(self.members[-1],0,live.UNIT)
        snapshot,bad = self.capture()
        self.assertTrue(snapshot and bad.errors)
        self.assertFalse(bad.aircraft)

    def test_changing_player_list_is_discarded_on_capture_and_replay(self):
        self.manual_flight()
        sim = self.sim
        def changing(address,size):
            data = sim.detailed(address,size)
            if address==0xc0000:
                sim.change(d.AIRCRAFTS,16,0)
            return data
        snap,ev = live.capture(changing)
        self.assertFalse(ev.aircraft)
        self.assertIn('玩家飞机缺读(飞机列表变化)',ev.errors)
        with tempfile.TemporaryDirectory() as tmp:
            recorder = live.Recorder(Path(tmp))
            try:
                recorder.record(snap,ev)
                path = Path(recorder.archive.file.name)
            finally:
                recorder.close()
            summary = flight_report.report(path,emit=lambda line:None)
        self.assertFalse(summary.flights)
        self.assertEqual(summary.partial,1)

    def test_landing_during_burst_keeps_only_the_initial_observation(self):
        self.manual_flight()
        snap,ev = self.capture()
        self.sim.change(live.FRAME,0,151)
        self.sim.change(self.members[-1],144,0)
        air.burst(ev,snap[0],live.FRAME,(live.PLAYER,),duration=1,limit=1)
        self.assertFalse(any(k==air.BURST for k,n in ev.records))
        self.assertEqual(len(ev.aircraft),8)

    def test_dense_screen_keeps_foes_nearby_target_and_all_player_planes(self):
        self.manual_flight()
        sim = self.sim
        snap,ev = self.capture()
        sim.change(live.FRAME,0,151)
        for i in range(100):
            p = 0xe0000+i*2048
            data = live_support.record(1056,{0:live.BUILDING,16:i+200,108:900,436:0x30000,
                                          136:(65+i)*256,140:28*256})
            ev.objects[p] = f'NAFLAK#{i+200}'
            ev.records[p,1056] = sim.data[p] = data
        # The original ship has a lock but is distant. Always retain it.
        air.burst(ev,snap[0],live.FRAME,(live.PLAYER,),duration=1,limit=1)
        row = trace.Frame(0,150,0,0,ev.records)
        primary,extra = air.scans(row,ev)
        self.assertGreater(len(primary.tracks),air.MAX_OBJECTS)
        self.assertLessEqual(len(extra.tracks),air.MAX_OBJECTS)
        self.assertEqual(sum(bool(t.group) for t in extra.tracks),8)
        observed = {t.name.split('#')[0] for t in extra.tracks}
        self.assertEqual(observed,{'BEAG','AEGIS','NANRCT','NAFLAK'})
        self.assertNotIn('NAFLAK#299',{t.name for t in extra.tracks})
        events = []
        summary = flight_report.Analysis(None,events.append)
        summary.consume(primary)
        summary.consume(extra,'加采')
        after = tuple(t._replace(hp=700) if t.name=='NAFLAK#299' else t for t in primary.tracks)
        summary.consume(air.Scan(155,0,after))
        self.assertIn('150–155  NAFLAK#299 生命 900→700',events)
        for missing in ('BEAG','NANRCT'):
            subset = [t for t in extra.tracks if not t.name.startswith(missing+'#')]
            raw = json.dumps([[151,0,subset]]).encode()
            row.records = {(air.BURST,len(raw)):raw}
            with self.assertRaisesRegex(ValueError,'成员'):
                list(air.scans(row,ev))
        previous = air.focus(ev)
        ev.aircraft.clear()
        sim.change(live.FRAME,0,160)
        ev.records = {k:v for k,v in ev.records.items() if k[0]!=air.BURST}
        air.burst(ev,155,live.FRAME,(live.PLAYER,),duration=1,limit=1,
                  follow=True,previous_focus=previous)
        _,late = air.scans(trace.Frame(0,155,0,0,ev.records),ev)
        self.assertTrue(any(t.name.startswith('NANRCT#') for t in late.tracks))
        self.assertFalse(any(t.group for t in late.tracks))

    def test_eight_and_surviving_last_member(self):
        _,detail = self.capture()
        self.assertFalse(detail.errors)
        self.assertEqual(list(detail.aircraft),self.members)
        self.assertIn('AEGIS#41',next(live.flight_reports(detail)))
        for off,val in ((72,1),(56,self.members[-1]),(84,self.members[-1])):
            self.sim.change(self.team,off,val)
        _,detail = self.capture()
        self.assertFalse(detail.errors)
        self.assertEqual(list(detail.aircraft),self.members[-1:])

    def test_drop_invalid_chain_without_losing_factory_or_team(self):
        a,b = self.members[:2]
        for p,off,val in ((a,0,live.UNIT),(a,1224,a),(b,1224,0),(b,1220,123),(b,436,0),
                          (b,16,73),(self.team,72,9),(self.team,56,1),(b,1224,0xdead0),
                          (self.members[-1],1224,a),(0xb6000,164,33)):
            with self.subTest(field=(p,off,val)):
                old = d.number(self.sim.data[p],off)
                self.sim.change(p,off,val)
                snapshot,detail = self.capture()
                self.assertTrue(snapshot and detail.teams and detail.queues)
                self.assertTrue(any('黑鹰编队' in msg for msg in detail.errors))
                self.assertFalse(detail.aircraft)
                self.assertFalse(any(n==1228 for k,n in detail.records))
                self.sim.change(p,off,old)

    def test_mixed_templates_are_not_walked(self):
        self.sim.change(0xb6000,156,2)
        self.sim.change(0xb6000,172,1)
        self.sim.change(0xb6000,176,0x90000)
        _,detail = self.capture()
        self.assertFalse(detail.aircraft or detail.flight_teams or detail.errors)

    def test_team_changes_during_read(self):
        def changing(addr,n):
            data = self.sim.detailed(addr,n)
            if addr==self.members[-1]:
                self.sim.change(self.team,72,7)
            return data
        snapshot,detail = live.capture(changing)
        self.assertTrue(snapshot and detail.errors)
        self.assertFalse(detail.aircraft)

    def test_two_independent_flights_from_the_same_template(self):
        sim = self.sim
        other,plane = 0xbc000,0xbd000
        for off in (8,16):
            sim.change(d.TEAMS,off,2)
        sim.data[d.TEAMS+8] = live_support.record(8,{0:self.team,4:other})
        sim.data[other] = live_support.record(156,{0:d.TEAM,36:0xb4000,44:0x10000,
                                                56:plane,72:1,84:plane})
        sim.data[plane] = live_support.record(1228,{0:d.AIRCRAFT,16:90,108:42,436:0x10000,1220:other})
        _,ev = self.capture()
        self.assertFalse(ev.errors)
        self.assertEqual(len(ev.aircraft),9)
        groups = {t.group for t in air.full(150,ev).tracks if t.group}
        self.assertEqual(groups,{'Replace/B7000','Replace/BC000'})
        sim.change(self.members[1],1224,0)
        _,ev = self.capture()
        self.assertTrue(ev.errors)
        self.assertEqual(list(ev.aircraft),[plane])

    def test_incomplete_flight_and_repeated_burst_boundary(self):
        for off,val in ((72,1),(56,self.members[-1]),(84,self.members[-1])):
            self.sim.change(self.team,off,val)
        _,ev = self.capture()
        self.sim.change(live.FRAME,0,151)
        self.sim.change(self.members[-1],108,70)
        air.burst(ev,150,live.FRAME,(live.PLAYER,),duration=1,limit=1)
        self.assertTrue(any(k==air.BURST for k,n in ev.records))
        self.sim.change(self.members[-1],108,42)
        _,after = self.capture()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'overlap.r2log'
            with path.open('xb') as stream:
                writer = trace.Writer(stream)
                writer.append(0,150,0,0,ev.records)
                writer.append(1,151,0,0,after.records)
            events = []
            result = flight_report.report(path,emit=events.append)
            self.assertEqual(result.count,2)
            self.assertTrue(any('计划 8 架' in s and '未见满编' in s for s in events))
            self.assertTrue(any('生命 200→42' in s for s in events))

    def test_corrupt_burst_cannot_invent_a_plane(self):
        _,ev = self.capture()
        data = json.dumps([[151,0,[['BEAG#99','bogus',200,0,0,0,'-']]]]).encode()
        row = trace.Frame(0,150,0,0,{(air.BURST,len(data)):data})
        with self.assertRaisesRegex(ValueError,'成员'):
            list(air.scans(row,ev))

    def test_oversized_screen_falls_back_to_valid_normal_frames(self):
        _,ev = self.capture()
        with patch.object(air,'MAX_OBJECTS',8):
            air.burst(ev,150,live.FRAME,(live.PLAYER,))
        self.assertIn(air.SKIP_BURST,ev.errors)
        self.assertFalse(any(k==air.BURST for k,n in ev.records))
        self.assertFalse(air.full(150,ev).partial)
        self.assertTrue(air.full(150,ev,failed=1).partial)

    def test_empty_cruiser_target_does_not_mean_no_attack(self):
        events = []
        summary = flight_report.Analysis(None,events.append)
        ship = air.Track('AEGIS#1','',800,0,0,0,'-')
        plane = air.Track('BEAG#2','A',200,0,0,0,'-')
        summary.consume(air.Scan(1,0,(ship,)))
        summary.consume(air.Scan(5,1,(ship,plane)))
        summary.consume(air.Scan(8,2,(ship,plane._replace(hp=100))))
        summary.consume(air.Scan(12,0,(ship,)))
        summary.finish()
        self.assertEqual(summary.aa_samples['AEGIS#1'],{'-':2})
        self.assertTrue(any('5–10  BEAG#2 生命 200→100' in s for s in events))
        self.assertTrue(any('无法确定换靶用时' in s for s in events))

    def test_follow_after_last_member_only_samples_current_objects(self):
        snap,ev = self.capture()
        recorder = live.Recorder(None)
        self.assertTrue(recorder.follow_flight(snap,ev))
        recorder.previous = snap[:3]
        self.sim.change(self.team,72,0)
        self.sim.change(live.FRAME,0,151)
        after,empty = self.capture()
        self.assertFalse(air.needs_burst(empty))
        self.assertTrue(recorder.follow_flight(after,empty))
        self.sim.change(0x83000,108,550)
        self.sim.change(live.FRAME,0,152)
        empty.attempt('空袭加采',air.burst,empty,151,live.FRAME,(live.PLAYER,),
                      duration=1,limit=1,follow=True)
        self.assertFalse(empty.errors)
        row = trace.Frame(0,151,0,0,empty.records)
        start,end = air.scans(row,empty)
        self.assertFalse(any(t.group for t in end.tracks))
        self.assertEqual(next(t.hp for t in end.tracks if t.name.startswith('NANRCT')),550)
        self.assertTrue(recorder.follow_flight((210,*after[1:]),empty))
        self.assertFalse(recorder.follow_flight((211,*after[1:]),empty))
        self.assertFalse(recorder.follow_flight((1,*after[1:]),empty))
        self.assertEqual(recorder.flight_until,0)

    def test_timer_uses_last_burst_aircraft_but_not_a_defender_only_sample(self):
        snap,ev = self.capture()
        recorder = live.Recorder(None)
        self.sim.change(live.FRAME,0,158)
        recorder.sample_flight(snap,ev)
        self.assertEqual(recorder.flight_until,218)
        recorder.previous = snap[:3]
        self.sim.change(self.team,72,0)
        snap,ev = self.capture()
        self.sim.change(live.FRAME,0,167)
        recorder.sample_flight(snap,ev)
        self.assertTrue(any(k==air.BURST for k,n in ev.records))
        self.assertEqual(recorder.flight_until,218)

    def test_old_bursts_leave_ammunition_unknown(self):
        _,ev = self.capture()
        tracks = [t[:7] for t in air.full(150,ev).tracks]
        data = json.dumps([[151,0,tracks]]).encode()
        row = trace.Frame(0,150,0,0,{(air.BURST,len(data)):data})
        _,old = air.scans(row,ev)
        self.assertTrue(all(t.ammo_hint is None for t in old.tracks))

    def test_trace_roundtrip_with_high_rate_ship_switch_and_exact_xy(self):
        self.sim.change(self.members[0],596,1)
        snap,ev = self.capture()
        def advance(_):
            self.sim.change(live.FRAME,0,151)
            self.sim.change(0x80000,552,self.members[1])
            self.sim.change(self.members[0],136,62*256+128)
            self.sim.change(self.members[0],108,100)
            self.sim.change(self.members[0],596,0)
        with patch.object(air.time,'sleep',advance):
            air.burst(ev,150,live.FRAME,(live.MODE,live.PLAYER,live.SCENARIO),duration=1,limit=2)
        self.assertTrue(any(k==air.BURST for k,n in ev.records))
        with tempfile.TemporaryDirectory() as tmp:
            logger = live.Recorder(Path(tmp))
            try:
                logger.record(snap,ev)
                self.sim.change(live.FRAME,0,154)
                self.sim.change(self.members[1],136,64*256+128)
                logger.record(*self.capture())
                self.sim.change(live.FRAME,0,155)
                self.sim.change(self.members[1],136,62*256+128)
                logger.record(*self.capture())
                path = Path(logger.file.name).with_suffix('.r2log')
            finally:
                logger.close()
            out = Path(tmp)/'air.csv'
            events = []
            summary = flight_report.report(path,gate=(63,28,-1,0),output=out,emit=events.append)
            self.assertEqual([r.frame for r in trace.frames(path)],[150,154,155])
            self.assertEqual(summary.count,4)
            self.assertEqual(summary.turns,{'AEGIS#41':1})
            self.assertEqual(summary.aa_samples['AEGIS#41'],{'BEAG#73':1,'BEAG#74':3})
            self.assertEqual(summary.partial,0)
            self.assertTrue(any('BEAG#73 生命 200→100' in msg for msg in events))
            self.assertTrue(any('150–151  BEAG#73 弹药参考 1→0' in msg for msg in events))
            self.assertTrue(any('范围 3–5 帧' in msg for msg in events))
            self.assertFalse(any('全队平均' in msg for msg in events))
            with out.open(encoding='utf-8-sig') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(sum(r['对象'].startswith('BEAG#') for r in rows),32)
            self.assertTrue(any(r['来源']=='加采' and r['对象']=='AEGIS#41' and
                                r['目标参考']=='BEAG#74' for r in rows))
            self.assertEqual(next(r['XY横'] for r in rows if r['对象']=='BEAG#73'),'65.0')
            with self.assertRaises(FileExistsError):
                flight_report.report(path,output=out)

    def test_no_extra_sample_after_scene_or_member_change(self):
        for addr,off,val in ((live.PLAYER,0,0),(self.members[4],16,157)):
            _,ev = self.capture()
            orig = d.number(self.sim.data[addr],off)
            self.sim.change(addr,off,val)
            self.sim.change(live.FRAME,0,151)
            air.burst(ev,150,live.FRAME,(live.PLAYER,),duration=1,limit=1)
            self.assertFalse(any(k==air.BURST for k,n in ev.records))
            self.sim.change(addr,off,orig)
            self.sim.change(live.FRAME,0,150)

    def test_overlapping_windows_and_partial_samples(self):
        emit = []
        summary = flight_report.Analysis((63,28,-1,0),emit.append)
        def scan(frame,x,partial=False):
            tracks = tuple(air.Track(f'BEAG#{i}','A',100,x*256+128,128,0,'-') for i in (1,2))
            summary.consume(air.Scan(frame,1,tracks,partial))
        scan(1,65)
        scan(4,60,True)
        scan(7,61)
        self.assertFalse(any(summary.gates.values()))
        scan(12,65)
        scan(15,62)
        summary.finish()
        self.assertTrue(any('先后未定' in msg for msg in emit))
        self.assertEqual(summary.partial,1)

    def test_average_only_when_all_eight_cross_even_if_neighbors_overlap(self):
        events = []
        summary = flight_report.Analysis((63,28,-1,0),events.append)
        summary.planned['A'] = 8
        for frame in range(0,26,2):
            tracks = tuple(air.Track(f'BEAG#{i}','A',200,(64+3*i-frame)*256+128,128,0,'-')
                           for i in range(8))
            summary.consume(air.Scan(frame,0,tracks))
        summary.finish()
        self.assertTrue(any('先后未定' in s for s in events))
        # First bracket [0,2], last [20,22]. Seven intervals span 18 to 22 frames.
        self.assertTrue(any('全队平均过线间隔估计 3.00 帧，范围 2.57–3.14 帧' in s for s in events))
