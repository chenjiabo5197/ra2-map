"""通用试验场 · 地面进攻与 V3"""

from dataclasses import replace

from missions.production import Assault
from missions.experiments.common import (
    Experiment, MINING_BUILDINGS, BRIDGE_TANKS, RHINO_ORDER, RHINO_OPEN_ORDER, RHINO_LOOP_ORDER,
    factory_setup, split_orders,
)


V3_CASES = ('v3','v3pair','v3strict','v3escort','v3follow')
SPLIT_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                '第二轮两队都接战后再看五秒即可退出。\n战役结束或开局满四分钟也可停止。')
RHINO_STEPS = ('北岸重工只生产一队四辆犀牛。','看四辆车到齐后是否主动驶向木桥。',
               '留意厂门附近是否有车一直不动。','看它们是攻击盟军，还是转向中立油井。')
RHINO_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                '与盟军交火十秒或四辆车全灭即可退出。\n若一直没交火，开局满两分钟即可结束。')
V3_ORDER = Assault('V3 siege',lane=1,first=60,period=None,force=((1,'V3'),),
                   target=7,limit=1,only_target_house_enemy=False)
V3_PAIR_ORDER = replace(V3_ORDER,force=((2,'V3'),))
V3_PAIR_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                  '首枚导弹落地后再看十五秒即可退出。\n两车全损或开局满一分钟也可停止。')
V3_ESCORT_ORDER = replace(V3_ORDER,force=(*V3_ORDER.force,(3,'HTNK')))
# In v3escort the third Rhino was in production around frame 2250 (timer 150).
V3_FOLLOW_ORDERS = (replace(V3_ORDER,name='Rhino vanguard',force=((3,'HTNK'),)),
                    replace(V3_ORDER,first=150))
SPLIT_FOOTER = '从盟军新战役开始。两队自行选敌，不指定路线。'
RHINO_FOOTER = '只下单一次，不指定行军路线，由小队自行选敌。'


ASSAULT = {
    'rhino4': Experiment('犀牛自主出击', MINING_BUILDINGS, RHINO_STEPS, RHINO_REPORT,
        factory_setup(RHINO_ORDER),
        subtitle='四辆犀牛 · 南湾原选敌设置',
        footer=RHINO_FOOTER),
    'rhino4open': Experiment('犀牛选敌对照', MINING_BUILDINGS, RHINO_STEPS, RHINO_REPORT,
        factory_setup(RHINO_OPEN_ORDER),
        subtitle='四辆犀牛 · 放宽选敌限制',
        footer=RHINO_FOOTER),
    'rhino5': Experiment('五辆犀牛循环出击', MINING_BUILDINGS,
        ('看第一队五辆犀牛能否一起出发。','首队接战后，北岸重工会再出车吗？',
         '留意第二、第三队能否接连上桥。','看有没有车留在厂门或转向中立油井。'),
        '保持上局速度，不建造、不调兵、不维修。\n第三队与盟军交火后即可退出。\n开局满五分钟也可结束，无需存档。',
        factory_setup(RHINO_LOOP_ORDER),
        subtitle='每队五辆 · 允许重新招募',
        footer='首单 60，循环 360。不指定路线，由车队自行选敌。'),
    'split5': Experiment('双基地犀牛循环出击', MINING_BUILDINGS,
        ('红、橙两家每轮各出五辆犀牛。','看两队能否自己找到木桥并接战。',
         '留意桥面停下的车能否继续前进。','第二轮两家都能再出车、上桥吗？'),
        SPLIT_REPORT, split_orders(RHINO_LOOP_ORDER),
        subtitle='红橙各五辆 · 共用一座桥',
        footer=SPLIT_FOOTER),
    'split5guard': Experiment('双基地进攻 · 南岸增防', MINING_BUILDINGS,
        ('红、橙两家每轮仍各出五辆犀牛。','桥头两侧各增四辆灰熊，后方保留八辆。',
         '看前排灰熊能否掩护光棱塔守住首轮。','第二轮红、橙两队能否再上桥接战？'),
        SPLIT_REPORT, dict(split_orders(RHINO_LOOP_ORDER),bridge_guards=BRIDGE_TANKS),
        subtitle='南岸桥头增派八辆灰熊',
        footer=SPLIT_FOOTER),
    'v3': Experiment('V3 单车攻坚', (*MINING_BUILDINGS,'NARADR'),
        ('北岸重工只接一单，生产一辆 V3。','看它驶出厂区后在哪儿停下。',
         '留意第一枚导弹飞向哪座建筑。','观察桥头碉堡和光棱塔的血量变化。'),
        '保持上局速度，不建造、不调兵、不维修。\n首次发射后再看十秒，V3 被毁也可退出。\n开局满一分钟即可停止，无需存档。',
        factory_setup(V3_ORDER),
        subtitle='单座重工 · 一辆 V3 · 优先攻击防御建筑',
        footer='南岸金圈标出四座防御建筑。V3 自行选择目标。'),
    'v3pair': Experiment('双 V3 同队攻坚', (*MINING_BUILDINGS,'NARADR'),
        ('北岸重工只接一单，生产两辆 V3。','两车会等齐出发，还是各自行动？',
         '留意两枚导弹是否打向同一座工事。','若工事被毁，看下一轮导弹飞向哪里。'),
        V3_PAIR_REPORT, factory_setup(V3_PAIR_ORDER),
        subtitle='单座重工 · 两辆 V3 · 同队出击',
        footer='金圈标出四座工事。观察受损工事能否在下轮前回满血。'),
    'v3strict': Experiment('双 V3 选敌对照', (*MINING_BUILDINGS,'NARADR'),
        ('北岸重工仍只接一单，生产两辆 V3。','两车到齐后会主动驶离厂区吗？',
         '留意导弹是否打向同一座工事。','若工事被毁，看两车能否继续转火。'),
        V3_PAIR_REPORT, factory_setup(replace(V3_PAIR_ORDER,only_target_house_enemy=True)),
        subtitle='两辆 V3 · 启用选敌限制',
        footer='南岸金圈标出四座工事。两车留在北岸也能远程攻击。'),
    'v3escort': Experiment('V3 与犀牛同队攻坚', (*MINING_BUILDINGS,'NARADR'),
        ('一座重工接一单，四辆车能否编成一队？','犀牛能否向桥头推进，V3 留在后方？',
         '留意导弹和炮火是否打向同一座工事。','看工事能否在回满血前再次受损。'),
        '保持上局速度，不建造、不调兵、不维修。\n桥头首次交火后再看十秒即可退出。\n四车全损或开局满一分钟也可停止。',
        factory_setup(V3_ESCORT_ORDER),
        subtitle='三辆犀牛 + 一辆 V3 · 同队出击',
        footer='南岸金圈标出四座工事。比较犀牛与 V3 的选敌。'),
    'v3follow': Experiment('犀牛先行，V3 分队跟进', (*MINING_BUILDINGS,'NARADR'),
        ('北岸同一座重工先接三辆犀牛的订单。','犀牛会等 V3，还是先向木桥推进？',
         '第一枚导弹落地时还剩几辆犀牛？','留意两队是否打向同一座工事。'),
        '保持上局速度，不建造、不调兵、不维修。\n首枚导弹落地后再看十秒即可退出。\n犀牛全损也先看 V3，开局满一分钟停止。',
        factory_setup(*V3_FOLLOW_ORDERS),
        subtitle='三辆犀牛 + 一辆 V3 · 分队出击',
        footer='金圈标出四座工事。犀牛和 V3 各自选择目标。'),
}
