"""Shared fixtures and cross-scenario assertions for the proving ground."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from missions.checks import sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure


class TrialTestCase(unittest.TestCase):
    feint_cases = ('bridgefeint','bridgehold','bridgepair')
    front_cases = ('bridgesentry','bridgefront')
    loss_cases = ('bridgeloss','bridgestay','bridgerelief','bridgeshared','bridgepriority','bridgelock',
                  'bridgefirst','bridgeequal')
    bridge_cases = ('flank','flankloop','flankguard','flankrelay','flankearly','flankrelief','flankrally','bridgewatch',
                    *loss_cases,*front_cases,*feint_cases)
    factory_cases = ('rebuild','powercombo','tempo','tempo40','trio','six','mixed','mixed6','heavy6','dual6','split4',
                     'rhino4','rhino4open','rhino5','split5','split5guard',
                     'v3','v3pair','v3strict','v3escort','v3follow','v3gather',
                     'branch2','branch2open','branch2split','branch2siege','branch2guard','branch2hold','branch2escort',
                     'kirov','kirovwp','kirovopen','kirovdirect','kirovloop','kirov3','kirov3loop','kirovlab',
                     'shared','sharedguard','splitair','airclock','bridgepost')

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder/LAB.filename

    def check_added_rhino_loop(self,baseline,combined):
        old,_,_ = checked_generate(self.path,configure(baseline))
        loop,_,_ = checked_generate(self.path,configure('rhino5'))
        trial = configure(combined)
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        self.assertEqual(trial.production,replace(configure(baseline).production,
                                                  assaults=configure('rhino5').production.assaults))
        for key in ('Infantry','Structures','Waypoints','General','Russians House','Alliance House'):
            self.assertEqual(m.sec[key],old.sec[key])
        self.assertEqual(m.sec.get('IQ'),old.sec.get('IQ'))
        # The additional production triggers move the loss tag on the original guard.
        def units(scene):
            if not trial.production.guards:
                return scene.sec['Units']
            tag, = [row[7] for _,_,name,_,row in scene.objects if name=='HTNK']
            sec = sections(scene)
            _,_,events,_,bound,modes = trigger_tables(sec)
            self.assertEqual((events[bound[tag]],modes[bound[tag]]),([('48','0','0')],'0'))
            return scene.sec['Units'].replace(tag,'<loss>')

        self.assertEqual(units(m),units(old))

        # Team numbers shift when a new order is inserted. Compare the referenced definitions.
        def teams(scene):
            sec = sections(scene)
            result = {}
            for key in sec('TeamTypes').values():
                data = dict(sec(key))
                result[data['Name']] = dict(data,Script=sec(data['Script']),TaskForce=sec(data['TaskForce']))
            return result

        self.assertEqual(teams(m),{**teams(old),**teams(loop)})
        return old,m

    def check_target_selection(self,restricted,relaxed):
        baseline,trial = configure(restricted),configure(relaxed)
        checked_generate(self.path,baseline)
        expected = self.path.read_bytes().splitlines()[1:]
        self.assertEqual(expected.count(b'OnlyTargetHouseEnemy=yes'),1)
        expected[expected.index(b'OnlyTargetHouseEnemy=yes')] = b'OnlyTargetHouseEnemy=no'
        with self.assertRaisesRegex(ValueError,'OnlyTargetHouseEnemy'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        with self.assertRaisesRegex(ValueError,'OnlyTargetHouseEnemy'):
            verify(self.path,baseline)
        sec = sections(m)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Aggressive'],'yes')
        with patch.dict(m.sec,{team:m.sec[team].replace('OnlyTargetHouseEnemy=no','')}):
            with self.assertRaisesRegex(ValueError,'OnlyTargetHouseEnemy'):
                trial.validator(m,LAB)
        self.assertEqual([(h,p) for _,h,n,p,_ in m.objects if n=='CAOILD'],[('Neutral House',(35,72))])
        m.objects = [(k,'Alliance House' if n=='CAOILD' else h,n,p,f) for k,h,n,p,f in m.objects]
        with self.assertRaisesRegex(ValueError,'oil well must start neutral'):
            trial.validator(m,LAB)

    def check_split_bases(self,case,period,*,orange_first=60,red_lab=False):
        trial = configure(case)
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        self.assertFalse(any(a[0] in ('7','32','54','80') for ops in actions.values() for a in ops))
        teams = {sec(k)['House']:k for k in sec('TeamTypes').values()}
        self.assertEqual(set(teams),{'Russians','Arabs'})
        for country,color,wp,origin in (('Russians','DarkRed',1,'36,49'),('Arabs','Orange',23,'42,55')):
            house = country+' House'
            data = sec(house)
            self.assertEqual((data['Color'],data['Credits'],data['NodeCount'],data['000']),
                             (color,'500','1','NAWEAP,'+origin))
            self.assertEqual(set(data['Allies'].split(',')),{'Russians House','Arabs House'})
            expected = ['NACNST','NANRCT','NAHAND','NAWEAP','NAREFN','HARV']
            if red_lab and country=='Russians':
                expected.append('NATECH')
            self.assertCountEqual([n for _,h,n,_,_ in m.objects if h==house],expected)
            self.assertEqual(sec(teams[country])['Waypoint'],chr(65+wp))
            first, = [k for k,a in actions.items() if a[0][:3]==('4','1',teams[country]) and modes[k]=='0']
            build,enable = actions[first]
            loop = enable[2]
            self.assertEqual((enable[0],modes[loop],actions[loop]),('53','2',[build]))
            start = orange_first if country=='Arabs' else 60
            self.assertEqual((events[first],events[loop]),([('13','0',str(start))],[('13','0',str(period))]))
            self.assertTrue(all(triggers[k].split(',')[0]==country for k in (first,loop)))
        with patch.dict(m.sec,{'Arabs House':m.sec['Arabs House'].replace('Russians House,','')}):
            with self.assertRaisesRegex(ValueError,'trial alliance'):
                trial.validator(m,LAB)
        for exit_cell in ((41,50),(47,56)):
            with patch.dict(m.terrain,{exit_cell:'TREE06'}):
                with self.assertRaisesRegex(ValueError,'blocked factory route'):
                    trial.validator(m,LAB)
        with self.assertRaisesRegex(ValueError,'second base'):
            configure(case,('NADEPT',))
        return trial,m,teams
