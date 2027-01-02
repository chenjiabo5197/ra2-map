"""South Bay attack changes against the recorded cover edition."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from missions.experiments.assault import V3_GATHER_ORDER
from missions.levels.bay_fleet import RichSectorCover
from missions.levels.bay_push import RichSectorPush
from missions.levels.rich_start import NORTH
from missions.pipeline import checked_generate
from missions.simulation.combined_arms import scenarios
from missions.simulation.factories import factories, production_queue
from missions.simulation.orders import read_orders, times
from missions.simulation.timing import overlaps
from missions.validators.common import sections


class PushTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'all01t.map'
            cls.before,_,_ = checked_generate(path,RichSectorCover)
            cls.after,_,_ = checked_generate(path,RichSectorPush)

    def test_only_regular_siege_orders_gather_and_scout_branches_are_unchanged(self):
        before = {o.name:o for o in read_orders(self.before,RichSectorCover,600)}
        after = {o.name:o for o in read_orders(self.after,RichSectorPush,600)}
        self.assertEqual(after.keys()-before.keys(),{'North tesla support'})
        self.assertEqual({k for k in before if before[k]!=after[k]},
                         {'West siege','East siege','North tesla','North air','North air phase 2'})
        for name,target in [('West siege',7),('East siege',6)]:
            self.assertEqual(after[name].script,('53,0',f'0,{target}','0,1'))
            self.assertEqual(after[name].force,('2,V3','2,HTNK'))
            self.assertFalse(after[name].restricted)
        west = next(o for o in RichSectorPush.production.assaults if o.name=='West siege')
        self.assertEqual((west.force,west.priority,west.limit,west.target,west.gather_before_attack),
                         (V3_GATHER_ORDER.force,V3_GATHER_ORDER.priority,V3_GATHER_ORDER.limit,
                          V3_GATHER_ORDER.target,V3_GATHER_ORDER.gather_before_attack))
        self.assertEqual(RichSectorPush.production.guards,RichSectorCover.production.guards)
        for k in ('Waypoints','CellTags','Terrain','General','Alliance House','IsoMapPack5','OverlayPack'):
            self.assertEqual(self.before.sec[k],self.after.sec[k],k)

        def placements(m):
            # The extra order changes tag IDs. Compare the actual named alarm on every object.
            tags = sections(m)('Tags')
            for kind,house,name,p,row in m.objects:
                yield kind,house,name,p,tuple(tags[v].split(',')[1] if v in tags else v for v in row)
        self.assertEqual(list(placements(self.before)),list(placements(self.after)))

    def test_tesla_load_is_four_factory_triplets_per_three_cycles(self):
        orders = {o.name:o for o in read_orders(self.after,RichSectorPush,600)}
        main,extra = orders['North tesla'],orders['North tesla support']
        for order in (main,extra):
            self.assertEqual((order.owner,order.force,order.script),(NORTH,('3,TTNK',),('0,7','0,1')))
        self.assertEqual((main.first,main.period,extra.first,extra.period),(2850,720,4026,2160))
        for start in range(2850,10800,2160):
            self.assertEqual(sum(3 for o in (main,extra) for tick in times(o,start+2159) if tick>=start),12)

    def test_no_lab_phase_ever_moves_an_air_request_earlier(self):
        old,new = (c.production.air_clock for c in (RichSectorCover,RichSectorPush))
        self.assertEqual((old.step,old.cycle,old.offsets),(new.step,new.cycle,new.offsets))
        for lab in range(2*old.cycle):
            self.assertEqual(tuple(new.starts(lab)),tuple(t+75 for t in old.starts(lab)))

    def test_known_clocks_and_full_northern_factories(self):
        def schedule(plan):
            return {(o.name,request):end for o,request,_,end in
                    production_queue(factories(plan)[NORTH],10800,dual=False,triple=True)
                    if not o.name.startswith('North air')}
        plans = zip(scenarios(self.before,RichSectorCover),scenarios(self.after,RichSectorPush),strict=True)
        for before,after in plans:
            self.assertFalse(list(overlaps(after)))
            new = schedule(after)
            for key,end in schedule(before).items():
                self.assertLessEqual(new[key],end,key)
