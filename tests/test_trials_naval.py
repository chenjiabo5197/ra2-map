"""通用试验场 · 舰艇生产、编队与航行"""

from dataclasses import replace
from unittest.mock import patch

from missions.checks import flood, inspect_layout, nearby, sections, trigger_tables, wide_track
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure
from ra2map.naval import SHIPS
from ra2map.terrain import box

from tests.trial_support import TrialTestCase


class NavalTrialTest(TrialTestCase):
    def test_shipisle_obstructs_the_observed_track_but_keeps_the_east_channel(self):
        single,isle = configure('shipyard'),configure('shipisle')
        baseline,_,_ = checked_generate(self.path,single)
        with self.assertRaisesRegex(ValueError,'missing or malformed navigation island'):
            verify(self.path,isle)
        m,_,_ = checked_generate(self.path,isle)
        with self.assertRaisesRegex(ValueError,'unexpected island'):
            verify(self.path,single)
        self.assertEqual({k for k in baseline.sec.keys() | m.sec.keys()
                          if baseline.sec.get(k)!=m.sec.get(k)},{'IsoMapPack5'})
        # Two overlapping 6x6 patches, including complete 2x2 shoreline stamps.
        changed = {p for p in m.tiles if m.tiles[p]!=baseline.tiles[p]}
        self.assertEqual(changed,set(box(69,31,6,6)) | set(box(71,33,6,6)))
        self.assertTrue(all(baseline.kind(p)=='water' for p in changed))
        self.assertEqual(sum(m.kind(p)=='shore' for p in changed),48)
        self.assertEqual(sum(m.kind(p)=='ice' for p in changed),8)
        self.assertEqual([m.kind(p) for p in ((68,29),(72,32),(76,36),(79,38))],
                         ['water','shore','shore','water'])
        layout = inspect_layout(m,sections(m),isle)
        yard, = [cells for name,cells,_ in layout.buildings if name=='NAYARD']
        track = wide_track(layout.sea)
        east = {p for p in track if not 19<=layout.coords[p][1]<=23 or layout.coords[p][0]>53}
        self.assertTrue(nearby(yard,layout.sea,3) & flood(east,m.wp[12]))
        with patch.dict(m.tiles[72,32],sub=0):
            with self.assertRaisesRegex(ValueError,'malformed navigation island'):
                isle.validator(m,LAB)
        with patch.dict(m.tiles[78,29],index=734):
            with self.assertRaisesRegex(ValueError,'blocked launch route'):
                isle.validator(m,LAB)

    def test_islepair_combines_the_same_island_and_the_same_pair_order(self):
        solo,pair,both = map(configure,('shipisle','shippair','islepair'))
        isle,_,_ = checked_generate(self.path,solo)
        straight,_,_ = checked_generate(self.path,pair)
        m,paths,times = checked_generate(self.path,both)
        self.assertFalse(paths or times or both.naval_guards)
        self.assertEqual(m.tiles,isle.tiles)
        self.assertEqual(m.sec,{**straight.sec,'IsoMapPack5':isle.sec['IsoMapPack5']})
        key, = sections(isle)('TeamTypes').values()
        force = sections(isle)(key)['TaskForce']
        self.assertEqual(m.sec,{**isle.sec,force:isle.sec[force].replace('0=1,HYD','0=2,HYD')})
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,solo)
        with self.assertRaisesRegex(ValueError,'unexpected island'):
            verify(self.path,pair)

    def test_dreadnought_uses_one_order_with_original_weapons_and_a_lab(self):
        single,dread = configure('shipyard'),configure('dread')
        baseline,_,_ = checked_generate(self.path,single)
        m,paths,times = checked_generate(self.path,dread)
        self.assertFalse(paths or times or dread.naval_guards)
        self.assertEqual(dread.production,replace(single.production,assaults=(
            replace(single.production.assaults[0],name='Dreadnought launch',force=((1,'DRED'),)),)))
        for section in ('Units','Infantry','Waypoints','Russians House','Alliance House','Events','Actions'):
            self.assertEqual(m.sec[section],baseline.sec[section])
        self.assertEqual(m.tiles,baseline.tiles)
        self.assertEqual([(h,p) for _,h,n,p,_ in m.objects if n=='NATECH'],[('Russians House',(35,62))])
        sec = sections(m)
        key, = sec('TeamTypes').values()
        self.assertEqual(sec(sec(key)['TaskForce'])['0'],'1,DRED')
        self.assertEqual(sec(key)['OnlyTargetHouseEnemy'],'no')
        for name in ('DRED','DredLauncher','DMISL','NATECH'):
            with self.subTest(name=name),patch.dict(m.sec,{name:'Range=50'}):
                with self.assertRaisesRegex(ValueError,'rule override'):
                    dread.validator(m,LAB)
        with patch.object(dread,'defenses',tuple(site for site in dread.defenses if site[0]!='NATECH')):
            with self.assertRaisesRegex(ValueError,'lacks NATECH for DRED'):
                checked_generate(self.path,dread)
        with patch.object(dread,'points',{**dread.points,12:(52,23)}):
            with self.assertRaisesRegex(ValueError,'outside nominal bombardment range'):
                checked_generate(self.path,dread)

    def test_asw_adds_only_one_allied_guard_beside_the_submarine_route(self):
        solo,guard = configure('submarine'),configure('asw')
        checked_generate(self.path,solo)
        baseline = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'destroyer guard'):
            verify(self.path,guard)
        m,_,_ = checked_generate(self.path,guard)
        lines = self.path.read_bytes().splitlines()[1:]
        dest, = [line for line in lines if b',DEST,' in line]
        self.assertEqual(dest.split(b'=',1)[1],b'Alliance House,DEST,256,80,41,32,Guard,None,0,-1,0,-1,1,0')
        lines.remove(dest)
        self.assertEqual(lines,baseline)
        with self.assertRaisesRegex(ValueError,'destroyer guard'):
            verify(self.path,solo)
        with patch.dict(m.sec,{'ASWLauncher':'Range=99'}):
            with self.assertRaisesRegex(ValueError,'naval rule override'):
                guard.validator(m,LAB)
        original = self.path.read_bytes()
        for wrong in (dest.replace(b',Guard,',b',Sleep,'),dest.replace(b',80,41,',b',81,41,'),
                      dest.replace(b',256,',b',128,'),dest.replace(b',DEST,',b',AEGIS,')):
            self.path.write_bytes(original.replace(dest,wrong))
            with self.subTest(row=wrong),self.assertRaisesRegex(ValueError,'destroyer guard'):
                verify(self.path,guard)

    def test_submarine_changes_only_the_ship_and_its_name(self):
        single,sub = configure('shipyard'),configure('submarine')
        original,_,_ = checked_generate(self.path,single)
        with self.assertRaisesRegex(ValueError,'production timing|assault composition'):
            verify(self.path,sub)
        m,paths,times = checked_generate(self.path,sub)
        self.assertFalse(paths or times)
        self.assertEqual(m.sec,{key:value.replace('Sea Scorpion launch','Submarine launch')
                                .replace('1,HYD','1,SUB') for key,value in original.sec.items()})
        sec = sections(m)
        key, = sec('TeamTypes').values()
        self.assertEqual(sec(sec(key)['TaskForce'])['0'],'1,SUB')
        self.assertEqual([p for _,_,n,p,_ in m.objects if n=='GAYARD'],[(94,53)])
        self.assertFalse(any(n in SHIPS for _,_,n,_,_ in m.objects))
        for name in ('SUB','SubTorpedo','GAYARD'):
            with self.subTest(name=name),patch.dict(m.sec,{name:'Strength=1'}):
                with self.assertRaisesRegex(ValueError,'naval rule override'):
                    sub.validator(m,LAB)
        with patch.object(sub,'defenses',tuple(site for site in sub.defenses if site[0]!='NAYARD')):
            with self.assertRaisesRegex(ValueError,'lacks NAYARD for SUB'):
                checked_generate(self.path,sub)

    def test_shippair_changes_only_the_size_of_one_order(self):
        single,pair = configure('shipyard'),configure('shippair')
        checked_generate(self.path,single)
        baseline = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,pair)
        m,paths,times = checked_generate(self.path,pair)
        self.assertFalse(paths or times or pair.naval_guards)
        lines = self.path.read_bytes().splitlines()[1:]
        self.assertEqual(baseline.count(b'0=1,HYD'),1)
        self.assertEqual(lines,[b'0=2,HYD' if line==b'0=1,HYD' else line for line in baseline])
        sec = sections(m)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(sec(team)['TaskForce'])['0'],'2,HYD')
        self.assertEqual((sec(team)['Max'],sec(team)['Full']),('1','no'))
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,single)

    def test_shiploop_adds_only_a_repeat_to_the_same_ship_order(self):
        once,loop = configure('shipyard'),configure('shiploop')
        original,_,_ = checked_generate(self.path,once)
        with self.assertRaisesRegex(ValueError,'recurring production order'):
            verify(self.path,loop)
        m,paths,times = checked_generate(self.path,loop)
        self.assertFalse(paths or times)
        self.assertEqual(loop.production,replace(once.production,
                         assaults=(replace(once.production.assaults[0],period=90),)))
        changed = {k for k in original.sec.keys() | m.sec.keys() if original.sec.get(k)!=m.sec.get(k)}
        self.assertEqual(changed,{'Triggers','Tags','Events','Actions'})
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Max'],'1')
        start, = [k for k,ops in actions.items() if any(a[0]=='53' for a in ops)]
        build,enable = actions[start]
        repeat = enable[2]
        self.assertEqual(build,('4','1',team,'0','0','0','0','M'))
        self.assertEqual(actions[repeat],[build])
        self.assertEqual((events[start],events[repeat]),([('13','0','60')],[('13','0','90')]))
        self.assertEqual((modes[start],modes[repeat]),('0','2'))
        self.assertEqual(triggers[repeat].split(',')[3],'1')
        self.assertFalse(any(a[0] in ('7','80') for ops in actions.values() for a in ops))
        with patch.dict(m.sec,{'Events':m.sec['Events'].replace(f'{repeat}=1,13,0,90',f'{repeat}=1,13,0,60')}):
            with self.assertRaisesRegex(ValueError,'wrong production timing'):
                loop.validator(m,LAB)
        with patch.dict(m.tiles[(78,38)],index=734):
            with self.assertRaisesRegex(ValueError,'blocked launch route'):
                loop.validator(m,LAB)
        with self.assertRaisesRegex(ValueError,'recurring production order'):
            verify(self.path,once)

    def test_single_ship_order_and_open_water_destination(self):
        trial = configure('shipyard')
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times)
        self.assertEqual((m.wp[11],m.wp[12]),((67,26),(79,38)))
        self.assertEqual([p for _,_,n,p,_ in m.objects if n=='NAYARD'],[(66,25)])
        self.assertCountEqual([n for _,h,n,_,_ in m.objects if h=='Russians House'],
                              ['NACNST','NANRCT','NAREFN','NARADR','NAYARD','HARV','HARV'])
        self.assertFalse(any(n in SHIPS for _,_,n,_,_ in m.objects))
        sec = sections(m)
        self.assertEqual(sec('Russians House')['Credits'],'1000')
        self.assertTrue(any(a.startswith('3,112,0,11,') for a in sec('Actions').values()))
        _,_,events,actions,_,modes = trigger_tables(sec)
        key, = sec('TeamTypes').values()
        team = sec(key)
        order, = [k for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual((events[order],modes[order]),([('13','0','60')],'0'))
        self.assertEqual(actions[order],[('4','1',key,'0','0','0','0','M')])
        self.assertFalse(any(a[0] in ('7','53','80') for ops in actions.values() for a in ops))
        self.assertEqual((team['House'],team['Waypoint'],team['Max'],team['OnlyTargetHouseEnemy']),
                         ('Russians','M','1','no'))
        self.assertEqual(sec(team['TaskForce'])['0'],'1,HYD')
        script = team['Script']
        self.assertEqual([v for k,v in sec(script).items() if k.isdigit()],['3,12','0,1'])
        with patch.dict(m.sec,{script:m.sec[script].replace('3,12','3,11')}):
            with self.assertRaisesRegex(ValueError,'bad production attack target'):
                trial.validator(m,LAB)
        with patch.dict(m.sec,{'HYD':'Prerequisite=NAYARD'}):
            with self.assertRaisesRegex(ValueError,'naval rule override'):
                trial.validator(m,LAB)
        with self.assertRaises(ValueError):
            verify(self.path,configure('base',trial.equipment))

    def test_missing_technology_and_blocked_route(self):
        trial = configure('shipyard')
        for name in ('NARADR','NAYARD'):
            with self.subTest(name=name),patch.object(trial,'defenses',tuple(
                    site for site in trial.defenses if site[0]!=name)):
                with self.assertRaisesRegex(ValueError,f'lacks {name} for HYD'):
                    checked_generate(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        for site,error in (((70,26),'blocked shipyard exit'),((78,38),'blocked launch route')):
            with self.subTest(site=site),patch.dict(m.tiles[site],index=734):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)
