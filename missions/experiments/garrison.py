"""通用试验场 · 驻防与补位"""

from dataclasses import replace

from missions.production import Garrison
from missions.experiments.common import (
    Experiment, BRIDGE_SENTRY, FIELD_POINTS, MINING_BUILDINGS, RHINO_LOOP_ORDER, split_bases,
    bridge_crossing,
)
from missions.experiments.bridge import (
    BRIDGE_FEINT_CASES, BRIDGE_FRONT_CASES, FEINT_POINTS, bridge_pair,
)


BRIDGE_POST = Garrison('North bridge post',25,'NAWEAP',((1,'HTNK'),),period=90)
BRIDGE_LOSS = replace(BRIDGE_POST,period=None,on_loss=BRIDGE_SENTRY)
BRIDGE_STAY = replace(BRIDGE_LOSS,attack_base_threats=False)
BRIDGE_WATCH = replace(BRIDGE_STAY,on_loss=None,once_at=90)
# The first duel cost 195 HP in both full-strength trials. Aim for about 230/400.
BRIDGE_RELIEF_HEALTH = 147
BRIDGE_PRIORITY = replace(BRIDGE_STAY,priority=9)
BRIDGE_FIRST_CASES = ('bridgefirst','bridgeequal')
BRIDGE_SHARED_CASES = ('bridgeshared','bridgepriority',*BRIDGE_FIRST_CASES)
BRIDGE_RELIEF_CASES = ('bridgerelief',*BRIDGE_SHARED_CASES)
BRIDGE_LOSS_CASES = {'bridgeloss':BRIDGE_LOSS,'bridgestay':BRIDGE_STAY,
                     'bridgerelief':BRIDGE_STAY,'bridgeshared':BRIDGE_STAY,
                     'bridgepriority':BRIDGE_PRIORITY,'bridgefirst':BRIDGE_PRIORITY,'bridgeequal':BRIDGE_STAY}
BRIDGE_POST_CASES = {'bridgepost':BRIDGE_POST,'bridgewatch':BRIDGE_WATCH,**BRIDGE_LOSS_CASES}
# Start around frame 1950 so the sentry loss (~2230) falls during the first build (~540 frames).
BRIDGE_FIRST_ORDER = replace(RHINO_LOOP_ORDER,first=130)
BRIDGE_FIRST_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                       '首批五辆犀牛上桥后再看五秒即可退出。\n战役提前结束或开局满一分钟也可停止。')
BRIDGE_SENTRY_CASES = (*BRIDGE_FRONT_CASES,*BRIDGE_FEINT_CASES,'flankguard','bridgepair',*BRIDGE_LOSS_CASES)
NORMAL_GUARD_CASES = ('bridgehold','bridgefront','bridgepair',*BRIDGE_LOSS_CASES)
BRIDGE_LOSS_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                      '第三辆灰熊上桥后再看十五秒即可退出。\n开局满一分钟也可停止，无需拆厂。')


def bridge_loss(guard=BRIDGE_LOSS):
    """Repeat the two observed attacks, then send one more tank against the survivor."""
    pair = bridge_pair()
    _,start,force = pair['reserve']
    third = (225,start,force,pair['approaches'][start])
    return dict(pair,points={**FEINT_POINTS,25:BRIDGE_SENTRY[1:]},
                extra_reserves=(*pair['extra_reserves'],third),
                production=replace(pair['production'],guards=(guard,)))


def bridge_relief(*assaults,guard=BRIDGE_STAY):
    """Keep the same damaged sentry and three raids when adding regular attacks."""
    setup = bridge_loss(guard)
    return dict(setup,armor_health={BRIDGE_SENTRY:BRIDGE_RELIEF_HEALTH},
                production=replace(setup['production'],assaults=assaults))


SHARED_FOOTER = '金圈是共用的红方重工。金框内的驻军单独计数。'


GARRISON = {
    'bridgepost': Experiment('北桥头 · 重工补防', MINING_BUILDINGS,
        ('开局没有驻军，两家照常采矿。','红方重工定时接到单车驻防请求。',
         '看新造的犀牛能否到金框处留守。','首车还在时，重工会再造犀牛吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n首辆犀牛出厂后再看二十秒即可退出。\n开局满一分钟也可停止，无需拆厂。',
        dict(**split_bases(guards=(BRIDGE_POST,)),points={**FIELD_POINTS,25:BRIDGE_SENTRY[1:]}),
        subtitle='红方重工 · 每轮请求 1 辆犀牛',
        footer='金圈标出红方重工。只看犀牛，开局补造的矿车不计入驻军。'),
    'bridgeloss': Experiment('北桥头 · 战损补位', MINING_BUILDINGS,
        ('三辆灰熊先后自动进攻北桥头。','原车还在时，红方重工应当不造犀牛。',
         '守军阵亡后，看重工是否只造一辆。','观察新车能否回到金框内留守。'),
        BRIDGE_LOSS_REPORT,bridge_loss(),
        subtitle='原车阵亡后请求补防 · 仅一次',
        footer='金框为原驻点。只看红方重工新造的犀牛，矿车另计。'),
    'bridgestay': Experiment('北桥头 · 战后留守', MINING_BUILDINGS,
        ('三辆灰熊沿上局路线先后进攻。','原车阵亡后，红方请求一辆犀牛补位。',
         '看新车能否在金框处迎击灰熊。','清敌后，它会留守还是过桥攻击工事？'),
        BRIDGE_LOSS_REPORT,bridge_loss(BRIDGE_STAY),
        subtitle='新车到位后就地警戒',
        footer='金框标出原驻点。本轮只去掉新车的主动选敌指令。'),
    'bridgewatch': Experiment('北桥头 · 新车迎击', MINING_BUILDINGS,
        ('开局桥头空岗，红方重工只接一单。','看犀牛能否先到金框内驻守。',
         '一辆灰熊稍后直冲北岸，观察交火。','清敌后，犀牛会留守还是上桥？'),
        '保持上局速度，不建造、不调兵、不维修。\n灰熊上桥后再看十五秒即可退出。\n开局满一分钟也可停止，无需拆厂。',
        dict(**split_bases(focus=98,guards=(BRIDGE_WATCH,)),**bridge_crossing(delay=225),
             points={**FIELD_POINTS,25:BRIDGE_SENTRY[1:]}),
        subtitle='重工单次驻防 · 一辆灰熊来袭',
        footer='金框是驻点。灰熊按计时出发，观察双方抵达的先后。'),
    'bridgerelief': Experiment('北桥头 · 战损接防', MINING_BUILDINGS,
        ('金框内的犀牛开局已受损。','三辆灰熊依次直冲、佯攻、再直冲。',
         '原车阵亡后，重工是否只补一辆？','新车清敌后会留守，还是冲向南岸？'),
        BRIDGE_LOSS_REPORT,bridge_relief(),
        subtitle='受损驻军 · 战损后补一辆',
        footer='金框是驻点，金圈是红方重工。开局补造的矿车另计。'),
    'bridgeshared': Experiment('北桥头 · 攻防共用重工', MINING_BUILDINGS,
        ('三辆灰熊依次出发，试探受损驻军。','红方重工每轮要造五辆犀牛进攻。',
         '原车阵亡后，补防车能及时到位吗？','两轮车队过桥时，谁还守着金框？'),
        '保持上局速度，不建造、不调兵、不维修。\n第三辆灰熊上桥后再看二十秒即可退出。\n战役提前结束或开局满一分钟也可停止。',
        bridge_relief(RHINO_LOOP_ORDER),
        subtitle='五车循环进攻 · 战损后补一辆',
        footer=SHARED_FOOTER),
    'bridgepriority': Experiment('北桥头 · 补防优先级对照', MINING_BUILDINGS,
        ('原驻军受损，三辆灰熊依次来袭。','红方重工仍要组建五车进攻队。',
         '补防车能赶在第三辆灰熊前到岗吗？','第二队上桥时，金框里还有守军吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n第二批五辆犀牛上桥后再看五秒即可退出。\n战役提前结束或开局满一分钟也可停止。',
        bridge_relief(RHINO_LOOP_ORDER,guard=BRIDGE_PRIORITY),
        subtitle='补防优先级 9 · 进攻优先级 5',
        footer=SHARED_FOOTER),
    'bridgefirst': Experiment('北桥头 · 首辆犀牛归属', MINING_BUILDINGS,
        ('红方推迟了首批进攻的生产时间。','驻军阵亡时，首辆犀牛还在造吗？',
         '新车先去补防，还是加入进攻队？','第三辆灰熊能否冲过北桥头？'),
        BRIDGE_FIRST_REPORT,bridge_relief(BRIDGE_FIRST_ORDER,guard=BRIDGE_PRIORITY),
        subtitle='进攻首单 60 → 130 · 补防优先级 9',
        footer=SHARED_FOOTER),
    'bridgeequal': Experiment('北桥头 · 同级首车归属', MINING_BUILDINGS,
        ('红方进攻队和补防队的优先级都是 5。','驻军阵亡时，首辆犀牛还在造吗？',
         '首车会去守桥，还是加入进攻队？','补防车能赶上第三辆灰熊吗？'),
        BRIDGE_FIRST_REPORT,bridge_relief(BRIDGE_FIRST_ORDER),
        subtitle='进攻首单 130 · 补防优先级 9 → 5',
        footer=SHARED_FOOTER),
}
