"""Strait Blockade regression tests run entirely in disposable directories."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from missions.validators.common import groups
from missions.levels.strait_blockade import Mission02
from missions.registry import for_class, select
from missions.core import generate
from ra2map.terrain import xy
from missions.verify02 import checked_generate, verify_bases, verify_layout
from missions.validators.orders import verify_orders
from ra2map import maplib as ml


class StraitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.path = Path(folder.name)/select(mission=2).filename
        cls.data = checked_generate(cls.path)
        cls.home,cls.sea = verify_layout(cls.data,lambda k:dict(ml.entries(cls.data.sec[k])),Mission02)

    def setUp(self):
        self.sections = {k:dict(ml.entries(v)) for k,v in self.data.sec.items()
                         if not k.endswith(('Pack','Pack5'))}
        self.sec = self.sections.__getitem__

    def orders(self):
        verify_orders(self.data,self.sec,self.home,self.sea,Mission02)

    def test_registry(self):
        first,second = select(),select(mission=2)
        self.assertEqual((first.key,second.key),('large','default'))
        self.assertIsNot(first.cls,second.cls)
        self.assertIs(for_class(Mission02),second)
        self.assertNotEqual(first.out,second.out)
        self.assertEqual((first.filename,second.filename),('all01t.map','all02s.map'))
        with self.assertRaises(ValueError):
            select(mission=2,large=True)

    def test_more_waves_and_shifted_objectives(self):
        class LongOpening(Mission02):
            waves = tuple((180+35*i,wp,force) for i,(_,wp,force) in
                          enumerate((Mission02.waves*4)[:20]))

            def __init__(self):
                super().__init__()
                self.ids.claim(0,'reserved for a future prologue')

        with TemporaryDirectory() as folder:
            extended = checked_generate(Path(folder)/'long.map',LongOpening)
            triggers = dict(ml.entries(extended.sec['Triggers']))
            self.assertEqual(len(triggers),len(self.sec('Triggers'))+14)
            self.assertNotIn('01000000',triggers)

    def test_port_loss_and_victory(self):
        ac,ev = self.sec('Actions'),self.sec('Events')
        yard = next(f[6] for _,_,n,_,f in self.data.objects if n=='GAYARD')
        key = self.sec('Tags')[yard].split(',')[2]
        self.assertEqual(groups(ac[key],8)[0][0],'68')
        win = next(k for k,a in ac.items() if any(r[0]=='67' for r in groups(a,8)))
        ev[win] = ev[win].replace('36,0,3','36,0,4')
        with self.assertRaisesRegex(ValueError,'victory conditions'):
            self.orders()

    def test_reactors_cannot_stop_orders(self):
        actions = self.sec('Actions')
        orders = {k for k,a in actions.items() if any(r[0]=='53' for r in groups(a,8))}
        self.assertEqual(len(orders),10)
        for _,_,n,_,row in self.data.objects:
            if n=='NANRCT':
                k = self.sec('Tags')[row[6]].split(',')[2]
                self.assertEqual([r[0] for r in groups(actions[k],8)],['56','17'])
                count,tail = actions[k].split(',',1)
                old = actions[k]
                actions[k] = f'{int(count)+1},{tail},54,2,{min(orders)},0,0,0,0,A'
                with self.assertRaisesRegex(ValueError,'survive losses'):
                    self.orders()
                actions[k] = old

    def test_v3_siege_relaxes_targeting_but_power_raid_stays_restricted(self):
        teams = [self.sec(k) for k in self.sec('TeamTypes').values()]
        launchers = {t['Name']:t for t in teams if self.sec(t['TaskForce'])['0']=='2,V3'}
        self.assertEqual({name:(self.sec(t['Script'])['0'],t['OnlyTargetHouseEnemy'])
                          for name,t in launchers.items()},
                         {'Siege':('0,7','no'),'Cut power':('0,9','yes')})
        self.assertEqual({o.name for o in Mission02.production.assaults if not o.only_target_house_enemy},
                         {'Siege'})
        launchers['Siege']['OnlyTargetHouseEnemy'] = 'yes'
        with self.assertRaisesRegex(ValueError,'OnlyTargetHouseEnemy'):
            self.orders()

    def test_broken_factory_loop_and_escort(self):
        actions = self.sec('Actions')
        key = next(k for k,a in actions.items() if ',53,2,' in a)
        original = actions[key]
        loop = groups(original,8)[1][2]
        actions[key] = original.replace(loop,'01999999')
        with self.assertRaisesRegex(ValueError,'missing loop'):
            self.orders()
        actions[key] = original
        team = next(self.sec(t) for t in self.sec('TeamTypes').values()
                    if '1,HTK' in self.sec(self.sec(t)['TaskForce']).values())
        team['Full'] = 'yes'
        with self.assertRaisesRegex(ValueError,'Full=no'):
            self.orders()

    def test_sea_alarm_and_difficulty(self):
        cells = self.sec('CellTags')
        pos = next(p for p in cells if ml.cell(p) in self.sea)
        tag = cells.pop(pos)
        with self.assertRaisesRegex(ValueError,'alarm bypass'):
            self.orders()
        cells[pos] = tag
        self.sec('CAFARM01')['ProduceCashStartup'] = '0'
        with self.assertRaisesRegex(ValueError,'depot rules'):
            self.orders()

    def test_blocked_shipyard_and_land_ship(self):
        m = ml.Map(self.path)
        i = next(i for i,obj in enumerate(m.objects) if obj[2]=='DEST')
        kind,house,name,_,fields = m.objects[i]
        for site,reason in (((128,116),'blocked shipyard exit'),((119,153),'invalid surface')):
            with self.subTest(site=site),self.assertRaisesRegex(ValueError,reason):
                m.objects[i] = (kind,house,name,xy(*site,m.w),fields)
                verify_layout(m,self.sec,Mission02)

    def test_rebuild_order_and_placement(self):
        base = self.sec('Russians House')
        base['000'],base['002'] = base['002'],base['000']
        with self.assertRaisesRegex(ValueError,'rebuild plan'):
            verify_bases(self.data,self.sec,self.home,Mission02)
        class DryDock(Mission02):
            points = {**Mission02.points,7:(119,153)}

        with TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError,'open water'):
            generate(Path(folder)/'dry.map',DryDock)


if __name__=='__main__':
    unittest.main(verbosity=2)
