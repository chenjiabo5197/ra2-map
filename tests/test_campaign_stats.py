"""Campaign comparisons use tiny synthetic INI rows, never a local game installation."""
from types import SimpleNamespace
import unittest

from ra2map.campaign_stats import measure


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
