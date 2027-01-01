"""通用试验场 · 底图参数、共用订单及基础配置"""

from dataclasses import dataclass, field, replace

from missions.objectives import Objectives
from missions.production import Assault, Production
from missions.settings import RED


@dataclass(frozen=True)
class Experiment:
    title: str
    buildings: tuple
    steps: tuple
    report: str
    settings: dict = field(default_factory=dict)
    # Additional (building, existing pad) pairs, without repaving the field.
    extra_sites: tuple = ()
    subtitle: str = '试验配置'
    footer: str = ''


# Permanent hardstands prevent paving, trees and ore moving when a building is added.
PADS = {
    'NAHAND': ('兵营',18,11), 'NAWEAP': ('重工',25,11), 'NAREFN': ('矿厂',32,11),
    'NARADR': ('雷达',11,17), 'NATECH': ('实验室',18,17), 'NADEPT': ('维修厂',25,17),
    'NAFLAK': ('防空炮',18,21), 'NALASR': ('碉堡',23,21), 'TESLA': ('磁暴线圈',28,21),
    'NAYARD': ('船厂',52,14),
}
AI = Production(iq=5,credits=400,miners_per_refinery=None)
CROSSING = (1,22,26,26)
BRIDGE_SENTRY = ('HTNK',21,22)  # XY (44,65), beside the three approach lanes.
WELL = (13,21)
MINERS = ((32,15),(35,15))
MINE_RALLY = (30,16)
FIELD_POINTS = {
    0:(18,14), 1:(20,21), 2:WELL, 3:(29,34), 4:MINE_RALLY, 5:(11,33),
    6:(11,11), 7:(39,11), 8:(25,11), 9:(32,11), 10:(18,11),
    11:(52,14), 12:(52,26), 13:(52,42), 14:(18,43), 15:(34,43),
    16:MINERS[0], 17:MINERS[1], 18:(21,24), 19:(27,30),
    20:(30,38), 21:(16,17), 22:(36,31), 23:(24,20), 98:(24,27), 99:(25,28),
}
MINING_BUILDINGS = ('NAHAND','NAWEAP','NAREFN')
ORANGE = 'Arabs'
GOALS = Objectives(destroy=(('NANRCT',7,'End exercise'),),reveal_all=True)
POWER_GOALS = replace(GOALS,destroy=(('NACNST',6,'End exercise'),),focus=7)
REACTOR = ('NANRCT',*FIELD_POINTS[7])
FACTORY = ('NAWEAP',*PADS['NAWEAP'][1:])
BRIDGE_GUARD = (('GAPILL',24,31),('GAPILL',29,30),('ATESLA',23,33),('ATESLA',30,32))
# Four vehicles on each flank. Leave all three lanes clear beyond the south exit.
BRIDGE_TANKS = tuple(('MTNK',u,v) for u,v in ((26,32),(27,33),(28,34),(28,33),
                                               (29,29),(30,30),(31,31),(30,31)))


# Start with one South Bay armor team, then keep open targeting for the recurring trial.
RHINO_ORDER = Assault('Rhino assault',lane=1,first=60,period=None,force=((4,'HTNK'),))
RHINO_OPEN_ORDER = replace(RHINO_ORDER,only_target_house_enemy=False)
RHINO_LOOP_ORDER = replace(RHINO_OPEN_ORDER,force=((5,'HTNK'),),period=360,recruitable=True)


def bridge_attack(first,period,*,force=((1,'HTNK'),)):
    return Assault('Bridge assault',lane=1,first=first,period=period,force=force,via=(1,19))


def factory_setup(order,*others):
    # Independent teams can request different products from the same factory.
    return dict(goals=replace(GOALS,focus=8),miners=MINERS,rebuild_order=('NAWEAP',),
                production=replace(AI,credits=1000,assaults=(order,*others)))


def factory_orders(period,*,force=((1,'HTNK'),)):
    return factory_setup(bridge_attack(60,period,force=force))


def split_bases(*orders,focus=8,guards=(),barracks_pad='NATECH'):
    """The same two allies, each with a factory, refinery and one starting miner."""
    return dict(enemy_countries=(RED,ORANGE),goals=replace(GOALS,focus=focus),
                miners=MINERS[1:],partner_miners=MINERS[:1],rebuild_order=('NAWEAP',),
                partner_sites=(('NACNST',11,17),('NANRCT',15,14),('NAHAND',*PADS[barracks_pad][1:]),
                               ('NAWEAP',25,17),('NAREFN',29,15)),
                production=replace(AI,credits=500,assaults=orders,guards=guards))


def split_orders(red):
    """Give both houses the same order, preserving direct attacks without a rally."""
    orange = replace(red,name='Orange '+red.name.lower(),lane=23,
                     via=tuple(23 if wp==red.lane else wp for wp in red.via))
    return split_bases(red,orange)


def bridge_crossing(*drops,route=(3,1,3,1,3),delay=15):
    """Send the Allied tank back and forth even when the bridge has no alarm."""
    approaches = {20:route}
    approaches.update({wp:(3,) for _,wp,_ in drops})
    return dict(reserve=(delay,20,((1,'MTNK'),)),waves=drops,approaches=approaches)


def bridge_alarm(*drops,delay=15):
    return dict(**bridge_crossing(*drops,delay=delay),alarm_lines=(CROSSING,),alarm_origins={1:3},
                alarm_sound='WarningAlarm',intercepts={1:(((3,'E2'),),False)})


BASE = {
    'base': Experiment('基础布置', (),
        ('开局全图可见，矿车自动采矿。','两座机枪碉堡守住南岸桥头。',
         '两座光棱塔在后方提供火力。'), '当前没有测试订单，无需等待进攻。'),
}


INTERCEPT = {
    'intercept': Experiment('桥头防守 · 分批增援', ('NAHAND','NAWEAP'),
        ('蓝方自动过桥，拦截流程保持不变。','先看南桥头，第一辆犀牛从这里出现。',
         '再看右侧雪地，第二辆犀牛向左行进。'), '两处各出现一辆吗？光棱塔分别开火了吗？',
        bridge_alarm((180,19,((1,'HTNK'),)),(270,22,((1,'HTNK'),)))),
}
