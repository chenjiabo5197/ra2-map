"""South Bay funding, synchronized attacks and timing alternatives."""

from contextlib import redirect_stdout
from collections import Counter
from dataclasses import replace
from io import StringIO
from itertools import product
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from missions import attack_audit as audit
from missions import bay_candidate
from missions import factory_audit as factory
from missions.air_audit import check_air_timing, sync_trial
from missions.pipeline import checked_generate, verify
from missions.registry import lookup
from missions.validators.common import sections, trigger_tables
from ra2map.terrain import xy


class RichStartAuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.spec = replace(lookup(1,'rich-start'), out=Path(tmp.name))
        cls.path = cls.spec.out/cls.spec.filename
        cls.map, _, _ = checked_generate(cls.path, cls.spec.cls)
        cls.orders = list(audit.read_orders(cls.map, cls.spec.cls))

    def test_rich_funds_are_per_house_before_difficulty_grants(self):
        sec = sections(self.map)
        self.assertEqual(sec('Alliance House')['Credits'], '80')
        for owner in ('Arabs', 'Confederation', 'Russians', 'French'):
            self.assertEqual(int(sec(owner+' House')['Credits'])*100, 200_000, owner)
        self.assertEqual(self.spec.cls.economy_targets, (800_000, 810_000, 830_000))

    def test_rich_assault_preserves_the_bay_and_resolves_both_rounds_from_the_export(self):
        cls = lookup(1,'rich-assault').cls
        with TemporaryDirectory() as tmp:
            m,_,_ = checked_generate(Path(tmp)/'all01t.map',cls)
        # Exclude the initiative logic and its renumbered team records only.
        changed = {k for k in m.sec.keys() | self.map.sec.keys()
                   if not k.isdigit() and m.sec.get(k)!=self.map.sec.get(k)}
        self.assertEqual(changed,{'TaskForces','ScriptTypes','TeamTypes','VariableNames',
                                  'Triggers','Tags','Events','Actions'})
        self.assertEqual(cls.waves,self.spec.cls.waves)
        self.assertEqual(cls.production.deadlines,[2489,3209])
        self.assertEqual(audit.verify_branches(m,cls.rounds),75)
        self.assertEqual(cls.production.air_clock.starts(600),(2710,3430))
        orders = list(audit.read_orders(m,cls,600))
        current = {o.name:o for o in orders}
        self.assertEqual({n for n in current if not current[n].restricted and n in
                          {o.name for o in self.orders if o.restricted}},
                         {'West armor','East armor','Counter raid 14','North air'})
        self.assertFalse(current['Tesla scout 1'].restricted)
        self.assertTrue(current['Tesla scout 2'].restricted)
        self.assertEqual([current[n].first for n in ('North tesla','North heavy')],[2850,3210])
        self.assertEqual({o.name:o.period for o in orders if o.role=='补防'},
                         {o.name:o.period for o in self.orders if o.role=='补防'})
        for a,b in product((130,180),repeat=2):
            resolved,notes = audit.resolve_trips(m,cls,orders,(a,b))
            self.assertEqual(notes,[(1603,a,'Heavy follow 1' if a==130 else 'V3 fallback 1',
                                     1793 if a==130 else 1823),
                                    (2323,b,'Heavy follow 2' if b==130 else 'V3 fallback 2',
                                     2513 if b==130 else 2543)])
            self.assertEqual(list(audit.overlaps(resolved)),[])
            count,units = audit.requested_units(resolved,4300)
            self.assertEqual((count,sum(units.values())),(67,275-2*(a==180)-2*(b==180)))
        # A heavy first follow-up occupies the single remaining northern factory.
        _,notes = audit.resolve_trips(m,cls,orders,(130,130),dual=False)
        self.assertEqual(notes[1][0],2365)
        with self.assertRaisesRegex(ValueError,'同刻'):
            audit.resolve_trips(m,cls,orders,(160,130))
        early = {o.name:o for o in audit.read_orders(m,cls,600,breaches={14:1000,15:3000})}
        self.assertEqual(early['Counter raid 14 follow'].first,2640)
        self.assertEqual(early['Counter raid 15 follow'].first,3720)
        self.assertEqual(list(factory.times(early['East power raid'],4300)),[])
        self.assertEqual(list(factory.times(early['West miners raid'],4300)),[2640])
        output = StringIO()
        with redirect_stdout(output), patch.object(audit,'verify_published',return_value=(m,[],[])):
            audit.main(['1','--variant','rich-assault','--published','--lab-at','600',
                        '--trips','180','130','--until','4300','--queue'])
        self.assertIn('已知进攻请求 67 次  编制名额 273',output.getvalue())
        self.assertIn('Arabs  名额总价 106800  首次超过启动金 —',output.getvalue())
        resolved,_ = audit.resolve_trips(m,cls,orders,(180,130))
        west = [o for o in resolved if o.owner=='Arabs']
        credits = int(sections(m)('Arabs House')['Credits'])*100
        self.assertEqual(factory.budget(west,8000,credits)[1],7230)
        self.assertIn('双厂同型成对  请求 30  累计等待帧 11316',output.getvalue())

    def test_response_delay_across_lab_times_trips_and_factory_loss(self):
        cls = lookup(1,'rich-assault').cls

        class OriginalDelay(cls):
            production = replace(cls.production,assaults=tuple(
                replace(o,first=360) if o.request_deadline is not None else o
                for o in cls.production.assaults))

        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'all01t.map'
            old = checked_generate(path,OriginalDelay)[0]
            new = checked_generate(path,cls)[0]
        self.assertEqual({k for k in old.sec if old.sec[k]!=new.sec[k]},{'Events'})
        waits,departures = Counter(),Counter()
        for lab in (None,0,300,600,900,1200,1800):
            orders = list(audit.read_orders(new,cls,lab))
            for dual,a,b in product((False,True),(105,130,155,180),(105,130,155,180)):
                def scenario(m):
                    plan,notes = audit.resolve_trips(m,cls,orders,(a,b),dual=dual)
                    wait = sum(factory.pressure(group,4300,dual).wait
                               for owner,group in factory.factories(plan).items()
                               if owner in ('Russians','Arabs'))
                    return wait,notes[1][0]
                previous,late = scenario(old)
                current,early = scenario(new)
                waits['less' if current<previous else 'more' if current>previous else 'equal'] += 1
                departures['early' if early<late else 'late' if early>late else 'equal'] += 1
        self.assertEqual(waits,{'less':161,'more':63})
        self.assertEqual(departures,{'early':168,'equal':56})

    def test_only_factory_requests_and_exact_contrasts(self):
        self.assertEqual(sum(o.role=='进攻' for o in self.orders), 13)
        self.assertEqual(sum(o.role=='补防' for o in self.orders), 6)
        self.assertEqual({o.name:o.contrast for o in self.orders if o.contrast},
                         {'West armor':'rhino5', 'East armor':'rhino5',
                          'North air':'kirov3', 'Counter raid 14':'flankloop'})
        self.assertNotIn('Intercept 17', {o.name for o in self.orders})
        self.assertTrue(all(o.first is None for o in self.orders if o.role=='支援'))
        self.assertEqual(sorted(t for t,*_ in audit.overlaps(self.orders)),
                         [2430,2550,2850,3570,3990,4080,6750,9120])

    def test_laboratory_scenario_is_optional_and_restarts_the_timer(self):
        air = next(o for o in self.orders if o.name=='North air')
        self.assertIsNone(air.first)
        late = list(audit.read_orders(self.map, self.spec.cls, lab_at=600))
        self.assertIn(replace(air, first=2490, period=900), late)
        extra = set(audit.overlaps(late)) - set(audit.overlaps(self.orders))
        self.assertEqual(extra, {(2490,'Russians','NAWEAP','North heavy','North air'),
                                 (4290,'Russians','NAWEAP','North tesla','North air')})
        for lab, expected in ((None,(65,269,0)),(600,(68,278,9)),(2000,(66,272,3))):
            orders = audit.read_orders(self.map, self.spec.cls, lab_at=lab)
            count, units = audit.requested_units(orders, 4300)
            self.assertEqual((count, sum(units.values()), units['ZEP']), expected)

    def test_routes_keep_factories_separate_and_only_north_has_air_orders(self):
        attacks = [o for o in self.orders if o.role == '进攻']
        rows = list(audit.factory_routes(self.map, self.spec.cls, attacks))
        self.assertEqual(len(rows), 7)
        self.assertEqual({uv for _,uv,_,_,air in rows if air is not None},
                         {(88,20), (69,19), (97,47)})
        for owner, _, road, stationary, air in rows:
            self.assertTrue(isfinite(road) and road <= stationary)
            self.assertEqual(air is not None, owner == 'Russians')

    def test_north_air_pairing_across_every_armor_phase(self):
        armor = next(o for o in self.orders if o.name == 'West armor')
        air = next(o for o in audit.read_orders(self.map, self.spec.cls, 0) if o.name == 'North air')
        for lab_at in range(armor.period):
            current = replace(air, first=air.first+lab_at)
            plan = audit.paired_air(current, armor, 140)
            self.assertEqual(plan[1].first-plan[0].first, 720)
            self.assertEqual(plan[0].first+plan[0].period-plan[1].first, 1080)
            self.assertTrue(0 <= plan[0].first-current.first < armor.period)
            for peer in self.orders:
                if peer.owner == air.owner and peer.sites & air.sites and peer.name != air.name:
                    self.assertTrue(all(audit.first_overlap(p, peer) is None for p in plan))

    def test_stagger_changes_only_four_guard_events(self):
        changes = audit.stagger(self.orders, 30)
        self.assertEqual(changes, {'West armor post':504,'East armor post':576,
                                   'West inner post':768,'East inner post':800})
        alt = audit.trial(self.spec.cls, changes)
        with TemporaryDirectory() as tmp:
            m, _, _ = checked_generate(Path(tmp)/self.spec.filename, alt)
        self.assertFalse(list(audit.overlaps(audit.read_orders(m, alt))))
        self.assertEqual(self.map.sec.keys(), m.sec.keys())
        self.assertEqual([k for k in m.sec if self.map.sec[k]!=m.sec[k]], ['Events'])
        old, new = sections(self.map), sections(m)
        modified = {old('Triggers')[k].split(',')[2]:v for k,v in new('Events').items()
                    if v!=old('Events')[k]}
        self.assertEqual(modified, {n+' relief':f'1,13,0,{p}' for n,p in changes.items()})

    def test_shifting_first_relief_preserves_frequency_and_demand(self):
        sites = Counter((h,n) for kind,h,n,_,_ in self.map.objects if kind=='Structures')
        changes = factory.shift_starts(self.orders,sites,30,4300)
        self.assertEqual(changes,{'West armor post':533,'East armor post':578,
                                  'West inner post':735,'East inner post':795})
        cls = audit.trial(self.spec.cls, changes, first_only=True)
        with TemporaryDirectory() as tmp:
            m,_,_ = checked_generate(Path(tmp)/self.spec.filename,cls)
        audit.verify_trial(self.map,m,changes,(),first_only=True)
        new = list(audit.read_orders(m,cls))
        self.assertEqual(new,[replace(o,first=changes.get(o.name,o.first)) for o in self.orders])
        self.assertFalse(list(audit.overlaps(new)))
        for owner,until,dual in product(('Arabs','Confederation'),(4300,8600,12900),(True,False)):
            a,b = (factory.pressure(factory.factories(orders)[owner],until,dual)
                   for orders in (self.orders,new))
            self.assertEqual((a.requests,a.busy),(b.requests,b.busy))
            self.assertLess(b.wait,a.wait)

    def test_combined_screen_only_adds_declared_guards_and_shifts_first_relief(self):
        original = self.path.read_bytes()
        m,before,after = bay_candidate.candidate(self.map)
        self.assertEqual(original,self.path.read_bytes())
        self.assertEqual(before,self.orders)
        self.assertEqual(len(list(audit.overlaps(before))),8)
        self.assertFalse(list(audit.overlaps(after)))
        for until in (4300,8600,12900):
            self.assertEqual(audit.requested_units(before,until),audit.requested_units(after,until))
        def units(level):
            return Counter((h,n,p) for k,h,n,p,_ in level.objects if k=='Units')
        source = units(self.map)
        for u,v in bay_candidate.MOVES:
            del source['French House','AEGIS',xy(u,v,m.w)]
        for u,v in (*bay_candidate.MOVES.values(),bay_candidate.CRUISER):
            source['French House','AEGIS',xy(u,v,m.w)] += 1
        for u,v in bay_candidate.TRACKS:
            h = self.spec.cls.owner_at(bay_candidate.NORTH,u)
            source[h+' House','HTK',xy(u,v,m.w)] += 1
        self.assertEqual(units(m),source)
        def structures(level):
            return Counter((h,n,p) for k,h,n,p,_ in level.objects if k=='Structures')
        buildings = structures(self.map)
        for u,v in bay_candidate.FLAK:
            h = self.spec.cls.owner_at(bay_candidate.NORTH,u)
            buildings[h+' House','NAFLAK',xy(u,v,m.w)] += 1
        self.assertEqual(structures(m),buildings)
        self.assertGreater(min(bay_candidate.Grid(m).opening.values()),0)

    def test_synchronized_air_uses_one_team_and_waits_for_the_next_slot(self):
        cls = sync_trial(self.spec.cls,140)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/self.spec.filename
            m,_,_ = checked_generate(path,cls)
            sec = sections(m)
            self.assertEqual(sec('TeamTypes'),sections(self.map)('TeamTypes'))
            replay = check_air_timing(m,cls.production)
            self.assertEqual(replay.run(600,6300),[2710,3430,4510,5230])
            self.assertEqual(replay.run(600,3000,clear=False),[2490])
            self.assertFalse(replay.run(None,10000))
            self.assertEqual(replay.run(820,3100),[2710])
            self.assertEqual(replay.run(820,3100,ready_first=False),[3070])
            attacks = list(audit.read_orders(m,cls,lab_at=600))
            self.assertEqual(audit.requested_units(attacks,4300)[1]['ZEP'],6)
            self.assertEqual(set(audit.overlaps(attacks)),set(audit.overlaps(self.orders)))
            triggers,_,_,actions,_,_ = trigger_tables(sec)
            keys = {row.split(',')[2]:k for k,row in triggers.items()}
            builds = [actions[k][0][2] for k in replay.keys if actions[k][0][0]=='4']
            self.assertEqual((len(builds),len(set(builds))), (4,1))
            original = path.read_bytes()
            for name,section,old,new in (
                    ('North air discard','Actions','1,57,0,','1,56,0,'),
                    ('North air phase 2','Events','13,0,720','13,0,721'),
                    ('North air repeat','Events','13,0,1800','13,0,900')):
                key = keys[name]
                source = sec(section)[key]
                damaged = original.replace(f'{key}={source}'.encode(),
                                           f'{key}={source.replace(old,new)}'.encode())
                self.assertNotEqual(damaged,original)
                path.write_bytes(damaged)
                with self.assertRaisesRegex(ValueError,'air clock'):
                    verify(path,cls)

    def test_target_changes_do_not_spread_to_miner_raid_or_local_intercept(self):
        targets = {o.name for o in self.orders if o.contrast}
        cls = audit.trial(self.spec.cls, {}, targets)
        with TemporaryDirectory() as tmp:
            m, _, _ = checked_generate(Path(tmp)/self.spec.filename, cls)
        audit.verify_trial(self.map, m, {}, targets)
        new = list(audit.read_orders(m, cls))
        self.assertEqual(new, [replace(o, restricted=False) if o.name in targets else o
                               for o in self.orders])
        self.assertEqual(cls.flank_target_overrides, {14:False})
        self.assertFalse(self.spec.cls.flank_target_overrides)
        sec = sections(m)
        teams = {sec(k)['Name']:k for k in sec('TeamTypes').values()}
        for name in ('Counter raid 15', 'Intercept 14', 'East power raid'):
            self.assertEqual(sec(teams[name])['OnlyTargetHouseEnemy'], 'yes')
        key = teams['Counter raid 15']
        with patch.dict(m.sec, {key:m.sec[key].replace('OnlyTargetHouseEnemy=yes','OnlyTargetHouseEnemy=no')}):
            with self.assertRaisesRegex(ValueError,'地图字段'):
                audit.verify_trial(self.map, m, {}, targets)
        for overrides in ({999:False}, {14:'no'}):
            with patch.object(cls, 'flank_target_overrides', overrides), self.assertRaisesRegex(ValueError,'flank'):
                cls()

    def test_two_rounds_have_distinct_signals_deadlines_and_original_loops(self):
        source = audit.trial(self.spec.cls, audit.stagger(self.orders, 30),
                             {o.name for o in self.orders if o.contrast})
        cls, rounds = audit.branch_trial(source, 240)
        with TemporaryDirectory() as tmp:
            m, _, _ = checked_generate(Path(tmp)/self.spec.filename, cls)
        self.assertEqual(audit.verify_branches(m, rounds), 75)
        current = {o.name:o for o in audit.read_orders(m, cls)}
        self.assertEqual(len(current), len(self.orders)+6)
        self.assertEqual(cls.production.deadlines, [2489,3209])
        self.assertEqual(list(audit.branch_windows(cls, current, rounds[0])), [
            ('Heavy follow 1', 1770, 2488, [(1890,'Lab sentries'),(2130,'Tesla scout 2')]),
            ('V3 fallback 1', 2010, 2488, [(2016,'West armor post'),(2130,'West armor'),
                                           (2175,'West siege')]),
        ])
        for name in ('North tesla','North heavy'):
            old = next(o for o in self.orders if o.name==name)
            self.assertEqual(current[name], replace(old, first=old.first+2*old.period))
        for i, branch in enumerate(rounds):
            scout, follow, reserve = (current[n] for n in (branch.scout, branch.advance, branch.fallback))
            self.assertEqual(scout.first, 1410+720*i)
            self.assertEqual((follow.owner, follow.force), ('Russians', ('4,APOC',)))
            self.assertEqual((reserve.owner, reserve.force), ('Arabs', ('2,V3',)))
            self.assertTrue(all(o.period is None for o in (scout,follow,reserve)))
            self.assertIsNone(follow.first)
            self.assertIsNone(reserve.first)
            for name, start, end, collisions in audit.branch_windows(cls, current, branch):
                first = {}
                for tick in range(start, end+1):
                    for peer in current.values():
                        if (peer.first is None or peer.owner!=current[name].owner or
                                not peer.sites & current[name].sites or peer.first>tick):
                            continue
                        if tick==peer.first or (peer.period and (tick-peer.first)%peer.period==0):
                            first.setdefault(peer.name, tick)
                self.assertEqual(collisions, sorted((t,n) for n,t in first.items()))
        sec = sections(m)
        for name in ('Structures','Units','Infantry','CellTags','Waypoints','Map','IsoMapPack5'):
            self.assertEqual(m.sec[name], self.map.sec[name])
        triggers,_,events,_,_,_ = trigger_tables(sec)
        keys = {row.split(',')[2]:k for k,row in triggers.items()}
        for field in (1,-1):  # Rewire Arrival or Closed to the other round.
            a,b = (keys[r.advance] for r in rounds)
            self.assertNotEqual(events[a][field], events[b][field])
            orig = sec('Events')[a]
            fields = list(events[a])
            fields[field] = events[b][field]
            altered = str(len(fields))+','+','.join(','.join(row) for row in fields)
            broken = m.sec['Events'].replace(a+'='+orig, a+'='+altered)
            with patch.dict(m.sec, {'Events':broken}), self.assertRaisesRegex(ValueError,'分支错误'):
                audit.verify_branches(m, rounds)
        with self.assertRaisesRegex(ValueError,'cannot fire'):
            audit.branch_trial(source, 719)[0].production.arrival_flags()

    def test_response_keeps_the_opposite_raid_and_switches_only_after_crossing(self):
        sites = Counter((h,n) for kind,h,n,_,_ in self.map.objects if kind=='Structures')
        changes = factory.shift_starts(self.orders,sites,30,4300)
        shifted = audit.trial(self.spec.cls,changes,{o.name for o in self.orders if o.contrast},
                              first_only=True)
        branched, rounds = audit.branch_trial(sync_trial(shifted,140),240)
        cls = audit.response_trial(branched)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/self.spec.filename
            m,_,_ = checked_generate(path,cls)
            sec = sections(m)
            self.assertEqual(audit.verify_branches(m,rounds),75)
            check_air_timing(m,cls.production)
            flags = {v:k for k,v in sec('VariableNames').items()}
            west, east, opened = (flags[name+',0'] for name in ('Breach14','Breach15','RaidWindow1920'))
            tr,_,ev,ac,_,_ = trigger_tables(sec)
            keys = {v.split(',')[2]:k for k,v in tr.items()}
            self.assertEqual(len(tr),len(keys))
            for n in (14,15):
                self.assertIn(f'Intercept {n}',keys)
                self.assertEqual(ac[keys[f'Counter raid {n}']],ac[keys[f'Counter raid {n} follow']])
            original = path.read_bytes()
            for label,old,new in (('East power raid repeat',f'37,0,{west}',f'37,0,{east}'),
                                  ('Counter raid 15 follow',f'36,0,{opened}',f'36,0,{west}')):
                key = keys[label]
                src = f"{key}={sec('Events')[key]}"
                path.write_bytes(original.replace(src.encode(),src.replace(old,new).encode()))
                with self.assertRaises(ValueError):
                    verify(path,cls)
        for line,old,other in ((14,'East power raid','West miners raid'),
                               (15,'West miners raid','East power raid')):
            for tick in (0,1200,1919,1920,1921,2639,2640,2641,3000,3359,3360,3361,5000):
                orders = {o.name:o for o in audit.read_orders(m,cls,600,breaches={line:tick})}
                self.assertEqual(orders[old].stop,tick)
                self.assertIsNone(orders[other].stop)
                self.assertEqual(orders[f'Intercept {line}'].first,tick)
                instant = orders[f'Counter raid {line}']
                follow = orders[instant.name+' follow']
                self.assertEqual((instant.first,instant.period),(tick,None))
                self.assertEqual((follow.first,follow.period),(max(2640,tick+720),720))
                self.assertEqual((follow.owner,follow.force,follow.script,follow.restricted),
                                 (orders[old].owner,('4,HTNK',),instant.script,line==15))
                self.assertIsNone(audit.first_overlap(orders[old],follow))
                for horizon in (2640,4300,8600):
                    n,_ = audit.requested_units([orders[old],follow],horizon)
                    self.assertLessEqual(n,audit.requested_units([orders[other]],horizon)[0])
        both = {o.name:o for o in audit.read_orders(m,cls,breaches={14:1300,15:3000})}
        self.assertEqual(both['Counter raid 14 follow'].first,2640)
        self.assertEqual(both['Counter raid 15 follow'].first,3720)

    def test_published_report_never_replaces_the_source(self):
        before = self.path.read_bytes()
        output = StringIO()
        with redirect_stdout(output):
            audit.report(self.spec, published=True, window=30, routes=True, open_targets=True,
                         branch_timeout=240)
        self.assertIn('跨基地同刻请求', output.getvalue())
        self.assertIn('临时放宽选敌 4 队', output.getvalue())
        self.assertIn('75 种信号组合通过', output.getvalue())
        self.assertIn('8 → 0 对', output.getvalue())
        self.assertIn('偏移 +180，2 轮后重复', output.getvalue())
        self.assertNotIn('循环间隔', output.getvalue())
        with redirect_stdout(output), patch.object(audit, 'lookup', return_value=self.spec):
            audit.main(['1','--variant','rich-start','--published','--lab-at','600',
                        '--lead','140','--until','4300'])
        self.assertIn('已知进攻请求 68 次  编制名额 278', output.getvalue())
        self.assertIn('候选 [2710, 3430]  循环间隔 [720, 1080]', output.getvalue())
        self.assertNotIn('对 West miners raid', output.getvalue())
        self.assertNotIn('对 West escort', output.getvalue())
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.spec.out.iterdir()), [self.path])
