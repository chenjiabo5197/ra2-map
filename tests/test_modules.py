"""A temporary new level exercises reusable features without importing either shipped map."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
from missions.build import main
from missions.checks import sections
from missions.core import Campaign
from missions.objectives import Objectives
from missions.pipeline import checked_generate
from missions.production import Assault, Garrison, Production
from missions.registry import MISSIONS, Variant


class Outpost(Campaign):
    number = 90
    title = '哨站测试'
    labels = {'NALASR':'机枪碉堡'}
    width, height, local = 44,48,(3,5,38,38)
    points = {0:(20,18),1:(20,27),7:(30,14),8:(14,18),98:(21,35),99:(22,35)}
    goals = Objectives(destroy=(('NALASR',7,'PostLost'),))
    base = (('GACNST',16,35),)
    defenses = (('NACNST',10,10),('NAWEAP',17,10),('NAHAND',24,10))
    scattered = 0


class ModulesTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.entry = Variant('default',Outpost,self.folder,filename='trial.map')
        registry = patch.dict(MISSIONS,{Outpost.number:{'default':self.entry}})
        registry.start()
        self.addCleanup(registry.stop)

    def export(self,cls):
        m,_,_ = checked_generate(self.folder/'test.map',cls)
        return m,sections(m)

    def test_one_file_level_and_commands(self):
        with redirect_stdout(StringIO()):
            main(['90','--probe'])
            main(['90','--suggest','NAFLAK','12','13'])
            main(['90','--add','NAFLAK','12','13'])
            self.assertFalse(list(self.folder.iterdir()))
            main(['90'])
            paths = {p.name:p.read_bytes() for p in self.folder.iterdir()}
            main(['90','--verify'])
            self.assertEqual(paths,{p.name:p.read_bytes() for p in self.folder.iterdir()})
        self.assertEqual(set(paths),{'trial.map','作战简报.png','preview.png','完整地图.png','地形与资源.png'})
        self.assertTrue(paths['trial.map'].startswith(Outpost.header.encode('ascii')))
        for p in self.folder.glob('*.png'):
            with Image.open(p) as im:
                im.verify()

    def test_new_level_has_no_implicit_teams_or_economy(self):
        m,sec = self.export(Outpost)
        self.assertEqual(sec('VariableNames'),{'0':'PostLost,0'})
        self.assertFalse(sec('TeamTypes'))
        self.assertTrue({'CellTags','ZEP','IQ','General'}.isdisjoint(m.sec))
        self.assertEqual(sec('Russians House')['NodeCount'],'0')

    def test_mine_guards_without_depots_or_alarms(self):
        class Mines(Outpost):
            production = Production(miners_per_refinery=2)
            mine_posts = {8:(Outpost.points[8],((13,15),(14,15)))}
        m,sec = self.export(Mines)
        self.assertNotIn('CellTags',m.sec)
        self.assertNotIn('ZEP',m.sec)
        self.assertEqual(sec('General'),{'HarvestersPerRefinery':'2'})
        self.assertEqual(sec('IQ')['Harvester'],'1')
        self.assertEqual(len(sec('TeamTypes')),1)
        self.assertIn('1,44,0,1',sec('Events').values())

    def test_scripted_replacement_without_other_support(self):
        class Replace(Outpost):
            production = Production(miners_per_refinery=None)
            scripted_miners = True
            miner_rally = 8
            miners = ((13,15),(14,15))
        m,sec = self.export(Replace)
        self.assertTrue({'General','IQ','CellTags','ZEP'}.isdisjoint(m.sec))
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Waypoint'],'I')
        self.assertEqual(sec(sec(team)['Script'])['0'],'11,10')
        self.assertEqual(sum(team in row for row in sec('Actions').values()),2)

    def test_conditional_air_order_without_alarms(self):
        class Air(Outpost):
            air_alert = 8
            defenses = (*Outpost.defenses,('NATECH',33,9))
            production = Production(assaults=(
                Assault('Air',0,500,700,((1,'ZEP'),),needs_lab=True),
            ))
        m,sec = self.export(Air)
        self.assertNotIn('CellTags',m.sec)
        self.assertIn('ZEP',m.sec)
        self.assertEqual(sec('VariableNames')['1'],'AlliedLabSeen,0')
        self.assertIn('2,13,0,500,36,0,1',sec('Events').values())

    def test_guard_and_intercept_without_mining(self):
        class Land(Outpost):
            production = Production(guards=(Garrison('Post',0,'NAHAND',((3,'E2'),)),),
                                    miners_per_refinery=None)
            alarm_lines = ((0,3,40.5,24),)
            alarm_origins = {0:98}
            intercepts = {0:(((2,'HTNK'),),False)}
        m,sec = self.export(Land)
        self.assertTrue(sec('CellTags'))
        self.assertNotIn('IQ',m.sec)
        self.assertEqual(len(sec('TeamTypes')),2)

    def test_oil_without_alarm_lines(self):
        class Oil(Outpost):
            production = Production()
            neutral = (('CAOILD',30,24),)
            oil_targets = {9:(30,24)}
            oil_rallies = {9:8}
        m,sec = self.export(Oil)
        self.assertNotIn('CellTags',m.sec)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Waypoint'],'I')
        self.assertEqual(sec(sec(team)['Script'])['0'],'1,9')

    def test_missing_production_building(self):
        class Unsupported(Outpost):
            defenses = (('NACNST',10,10),)
            production = Production(assaults=(Assault('Tank',0,240,360,((2,'HTNK'),)),))
        with self.assertRaisesRegex(ValueError,'lacks NAWEAP'):
            self.export(Unsupported)

    def test_depots_without_assaults_or_alarms(self):
        class Income(Outpost):
            production = Production(credits=200,depots=tuple((u,24) for u in range(7,31,3)))
        m,sec = self.export(Income)
        self.assertNotIn('CellTags',m.sec)
        self.assertEqual(sec('General')['PurifierBonus'],'25%')
        self.assertEqual(sum('Ore depot' in s for s in sec('Triggers').values()),6)
        self.assertFalse(sec('TeamTypes'))

    def test_miner_replacement_requires_a_factory(self):
        class Unsupported(Outpost):
            defenses = (('NACNST',10,10),)
            production = Production(miners_per_refinery=None)
            scripted_miners = True
            miners = ((13,15),)
            miner_rally = 8
        with self.assertRaisesRegex(ValueError,'lacks NAWEAP'):
            self.export(Unsupported)

    def test_invalid_team_waypoint_is_rejected(self):
        class BadLane(Outpost):
            points = {**Outpost.points,26:(13,16)}
            waves = ((180,26,((2,'HTNK'),)),)
            approaches = {26:(1,)}
        with self.assertRaisesRegex(ValueError,'team waypoint'):
            self.export(BadLane)

    def test_simultaneous_waves_on_separate_lanes(self):
        class Split(Outpost):
            waves = ((180,0,((2,'HTNK'),)),(180,8,((3,'E2'),)))
            approaches = {0:(1,),8:(1,)}
        _,sec = self.export(Split)
        self.assertEqual({sec(k)['Waypoint'] for k in sec('TeamTypes').values()},{'A','I'})

    def test_waves_without_reserve_or_production(self):
        class Waves(Outpost):
            waves = ((180,0,((2,'HTNK'),(1,'HTK'))),)
            approaches = {0:(1,)}
        _,sec = self.export(Waves)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Full'],'no')
        self.assertEqual(sec(sec(team)['Script'])['0'],'3,1')
