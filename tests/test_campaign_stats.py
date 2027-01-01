"""Campaign comparisons use tiny synthetic INI rows, never a local game installation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from ra2map.campaign_stats import compare, measure


class CampaignStatsTest(unittest.TestCase):
    def setUp(self):
        self.m = SimpleNamespace(local=(4, 5, 72, 60), terrain={}, sec={
            'Basic': 'Player=Blue House\nIgnoreGlobalAITriggers=yes',
            'Countries': '1=Blue\n6=Green\n8=Red',
            'Houses': '1=Blue House\n6=Green House\n8=Red House\n11=Neutral House',
            'Blue House': 'Country=Blue\nAllies=Blue House\nCredits=80',
            'Green House': 'Country=Green\nCredits=9999\nIQ=5\nNodeCount=21',
            'Red House': 'Country=Red\nCredits=200\nIQ=4\nNodeCount=0\n000=NAWEAP,2,3',
            'Neutral House': 'Country=Neutral',
            'Triggers': 'a=Green,<none>,transfer,0,1,1,1,0\nb=Blue,<none>,air,0,0,1,1,0',
            'Tags': 't=0,deliver,a',
            'CellTags': '12011=t',
            'Events': 'a=1,1,0,1\nb=1,32,0,10',
            'Actions': ('a=2,36,0,1,0,0,0,0,A,80,1,team,0,0,0,0,A\n'
                        'b=2,4,1,team,0,0,0,0,A,4,1,team,0,0,0,0,A'),
            'team': 'House=Red\nTaskForce=squad',
            'squad': '0=3,ZEP\nName=raid',
        }, objects=[('Structures', side+' House', 'NAWEAP', None, [])
                    for side in ('Red', 'Green', 'Blue', 'Neutral')])

    def test_transfer_and_credits(self):
        r = measure(self.m)
        self.assertEqual(r['玩家开局资金'], 8000)
        self.assertEqual(r['初始非友军建筑含围墙'], 2)
        self.assertEqual(r['重工'], 1)
        self.assertEqual(r['重工方最高Credits原值'], 200)
        self.assertEqual(r['重工方NodeCount合计'], 0)

    def test_fixed_defenses_exclude_transfers_walls_and_factories(self):
        self.m.objects.extend(('Structures', side+' House', name, None, [])
                              for side in ('Red', 'Green', 'Blue', 'Neutral')
                              for name in ('NAWALL', 'GAPILL', 'GTGCAN', 'NALASR',
                                           'TESLA', 'ATESLA', 'NASAM', 'NAFLAK'))
        result = measure(self.m)
        self.assertEqual(result['对地固定防御'], 5)
        self.assertEqual(result['防空炮及爱国者'], 2)

    def test_count_triggers_once_by_team_owner(self):
        r = measure(self.m)
        self.assertEqual(r['非友军调兵触发'], 2)
        self.assertEqual(r['其中玩家拥有建筑'], 1)
        self.assertEqual(r['其中玩家进入区域'], 1)
        self.assertEqual(r['调兵涉及空中单位'], 1)
        self.assertEqual(r['限制难度的触发器'], 1)
        self.m.sec['team'] = 'House=Blue\nTaskForce=squad'
        self.assertEqual(measure(self.m)['非友军调兵触发'], 0)

    def test_ally_and_unattached_event(self):
        self.m.sec['Blue House'] += '\nAllies=Blue House, Red House'
        self.assertEqual(measure(self.m)['非友军调兵触发'], 0)
        self.assertEqual(measure(self.m)['重工'], 0)
        self.m.sec['team'] = 'House=Green\nTaskForce=squad'
        self.m.sec['CellTags'] = ''
        self.assertEqual(measure(self.m)['其中玩家进入区域'], 0)

    def test_invalid_action(self):
        self.m.sec['Actions'] = 'a=1,80,1,team'
        with self.assertRaisesRegex(ValueError, 'Bad action count'):
            measure(self.m)

    def test_empty_editor_slot_must_be_unused(self):
        self.m.sec['Houses'] += '\n13=House'
        self.m.sec['Countries'] += '\n13='
        self.m.sec['House'] = 'NodeCount='
        self.assertEqual(measure(self.m)['重工'], 1)
        self.m.objects.append(('Units', 'House', 'HTNK', None, []))
        with self.assertRaisesRegex(ValueError, 'country at House'):
            measure(self.m)

    def test_recurring_team_vs_reinforcement(self):
        self.m.sec['Tags'] = 't=2,deliver,a\nu=2,raid,b'
        self.m.sec['Events'] = 'a=2,13,0,300,13,0,400\nb=1,13,0,200'
        r = measure(self.m)
        self.assertEqual(r['循环调兵触发'], 2)
        self.assertEqual(r['循环增援触发'], 1)
        self.assertEqual(r['循环组队触发'], 1)
        self.assertEqual(r['循环调兵兵种数'], 1)
        self.assertEqual(r['循环含空中单位'], 1)
        self.assertEqual(r['其中计时'], 1)

    def test_starting_mcv_and_campaign_modifiers(self):
        self.m.sec['General'] = 'CampaignMoneyDeltaEasy=5000\nCampaignMoneyDeltaHard=-5000'
        self.m.objects.append(('Structures', 'Blue House', 'GACNST', None, []))
        self.m.sec['team'] = 'House=Blue\nTaskForce=squad'
        self.m.sec['squad'] = '0=1,SMCV'
        self.m.sec['Events'] = 'a=1,13,0,0\nb=1,32,0,10'
        r = measure(self.m)
        self.assertEqual(r['玩家开局双阵营建造厂或基地车'], 1)
        self.assertEqual(r['玩家开局资金'], 8000)
        self.assertEqual(r['困难资金修正字段'], -5000)
        self.m.sec['Events'] = 'a=1,13,0,100\nb=1,32,0,10'
        self.assertEqual(measure(self.m)['玩家开局双阵营建造厂或基地车'], 0)

    def test_quick_comparison_keeps_same_filename_in_each_pack(self):
        self.m.sec['Map'] = 'Size=0,0,80,70\nLocalSize=4,5,72,60\nTheater=SNOW'
        self.m.sec['Structures'] = '0=Red House,NAWEAP,256,30,66'
        text = '\n'.join(f'[{k}]\n{v}' for k, v in self.m.sec.items())
        with TemporaryDirectory() as temp:
            first, second = Path(temp)/'first', Path(temp)/'second'
            for folder in (first, second):
                folder.mkdir()
                (folder/'all01t.map').write_bytes(text.encode('ascii'))
            rows = list(compare(first, more=[second], quick=True))
        self.assertEqual([r['分组'] for r in rows], ['first', 'second'])
        self.assertEqual([r['重工'] for r in rows], [1, 1])
