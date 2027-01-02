"""通用试验场 · 地面进攻与 V3"""

from dataclasses import replace

from missions.attack_branches import branch_orders
from missions.production import Assault
from missions.experiments.common import (
    Experiment, MINING_BUILDINGS, BRIDGE_TANKS, RHINO_ORDER, RHINO_OPEN_ORDER, RHINO_LOOP_ORDER,
    factory_setup, split_bases, split_orders,
)


V3_CASES = ('v3','v3pair','v3strict','v3escort','v3follow','v3gather')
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
V3_GATHER_ORDER = replace(V3_PAIR_ORDER,force=((2,'V3'),(2,'HTNK')),priority=6,
                          gather_before_attack=True)
# In v3escort the third Rhino was in production around frame 2250 (timer 150).
V3_FOLLOW_ORDERS = (replace(V3_ORDER,name='Rhino vanguard',force=((3,'HTNK'),)),
                    replace(V3_ORDER,first=150))
SPLIT_FOOTER = '从盟军新战役开始。两队自行选敌，不指定路线。'
RHINO_FOOTER = '只下单一次，不指定行军路线，由小队自行选敌。'


# Keep the proposed South Bay forces, spacing and follow-up delay. Only the
# first trip has a deliberately short clock. Both trips use the same rally.
BRANCH_ORDERS, BRANCH_ROUNDS = branch_orders(
    Assault('Tesla',1,60,720,((4,'TTNK'),),target=7),
    Assault('Heavy',1,420,720,((4,'APOC'),),target=6,limit=1,priority=6),
    replace(V3_PAIR_ORDER,priority=6),waypoint=1,timeouts=(2,160))
# A delayed copy of the first timeout request should expire before it can
# produce a red Rhino. The escort trial's intended Rhinos are orange.
LATE_RHINO = replace(RHINO_OPEN_ORDER,name='Late Rhino',first=1050,period=None,limit=1,
                     force=((1,'HTNK'),),after_timeout_of=BRANCH_ROUNDS[0].scout,
                     request_deadline=BRANCH_ROUNDS[0].deadline)
OPEN_BRANCH = (replace(BRANCH_ORDERS[0],only_target_house_enemy=False),*BRANCH_ORDERS[1:],LATE_RHINO)
SPLIT_BRANCH = tuple(replace(o,lane=23) if o.force==V3_PAIR_ORDER.force else o for o in OPEN_BRANCH)
# South Bay's West siege normally starts 45 ticks after North tesla, every 720.
ORANGE_SIEGE = replace(V3_PAIR_ORDER,name='Orange siege',lane=23,first=105,period=720,priority=6)
SIEGE_BRANCH = (*SPLIT_BRANCH,ORANGE_SIEGE)
# Match South Bay's West escort, including its 375-tick offset from West siege.
ORANGE_ESCORT = Assault('Orange escort',23,480,720,((3,'HTNK'),(1,'HTK')),target=7,limit=1)
BRANCH_CASES = {
    'branch2': (*BRANCH_ORDERS,LATE_RHINO),
    'branch2open': OPEN_BRANCH,
    'branch2split': SPLIT_BRANCH,
    'branch2siege': SIEGE_BRANCH,
    'branch2guard': SIEGE_BRANCH,
    'branch2hold': SIEGE_BRANCH,
    'branch2escort': (*SIEGE_BRANCH,ORANGE_ESCORT),
}
BRANCH_REPORT = ('不建造、不调兵、不维修。\n第四辆天启出厂后再看十秒即可退出。\n'
                 '战役结束或开局满四分钟也可停止。')
HOLD_REPORT = ('不建造、不调兵、不维修。\n第四辆天启出厂后再看十五秒。\n'
               '战役结束或开局满四分钟也可退出。')


def split_branch_setup(case):
    # Free Red's radar and lab pads without blocking the 5x5 scout rally.
    setup = split_bases(*BRANCH_CASES[case])
    moved = {'NACNST':(10,20),'NAHAND':(10,14)}
    sites = tuple((n,*moved.get(n,(u,v))) for n,u,v in setup['partner_sites'])
    setup['partner_sites'] = (*sites,('NARADR',14,18))
    if case in ('branch2guard','branch2hold','branch2escort'):
        setup['bridge_guards'] = BRIDGE_TANKS
    if case in ('branch2hold','branch2escort'):
        setup['target_conyard_strength'] = 30000
    return setup


ASSAULT = {
    'branch2': Experiment('两轮先遣 · 到位与超时', (*MINING_BUILDINGS,'NARADR','NATECH'),
        ('两轮各造四辆磁能坦克，前往金圈。','第一轮时限短，预计改派两辆 V3。',
         '第二轮时限长，预计跟进四辆天启。','留意第一轮的过期订单会不会造犀牛。'),
        BRANCH_REPORT, factory_setup(*BRANCH_CASES['branch2']),
        subtitle='磁能先遣 · 双 V3 或四辆天启',
        footer='两轮走同一条路，分别从先遣队出发时开始计时。'),
    'branch2open': Experiment('首队磁能坦克选敌对照', (*MINING_BUILDINGS,'NARADR','NATECH'),
        ('首队四辆磁能坦克到达北岸集结点。','看它们能否继续上桥，双 V3 能否跟进。',
         '留意重工是否再造一批磁能坦克。','第二队出发后，看天启能否跟进。'),
        BRANCH_REPORT, factory_setup(*BRANCH_CASES['branch2open']),
        subtitle='两轮先遣 · 只放宽首队选敌',
        footer='第二队的选敌、两轮时限和兵力均与上局相同。'),
    'branch2split': Experiment('两轮先遣 · 跨基地支援', (*MINING_BUILDINGS,'NARADR','NATECH'),
        ('红方两轮各派四辆磁能坦克。','首轮预计超时，看橙方能否出双 V3。',
         '次轮预计按时，看红方能否出四辆天启。','留意橙方会不会在第二轮多出一队。'),
        BRANCH_REPORT, split_branch_setup('branch2split'),
        subtitle='红方磁能与天启 · 橙方 V3 支援',
        footer='金圈标出两座重工和红方集结点。两轮均自动执行。'),
    'branch2siege': Experiment('常规攻坚与超时支援', (*MINING_BUILDINGS,'NARADR','NATECH'),
        ('红方仍派两轮磁能坦克。','橙方常规双 V3 能否赶上首轮接战？',
         '先遣超时后，橙方还会再派双 V3 吗？','第二轮看橙方续攻和红方天启出厂。'),
        BRANCH_REPORT, split_branch_setup('branch2siege'),
        subtitle='橙方重工兼顾常规攻坚与支援',
        footer='金圈标出两座重工和红方集结点。全程旁观即可。'),
    'branch2guard': Experiment('桥头布防与后续出击', (*MINING_BUILDINGS,'NARADR','NATECH'),
        ('桥头两侧各增加四辆灰熊。','红橙两家的进攻安排保持不变。',
         '第三批常规 V3 能否继续出厂？','若盟军还有地面目标，天启会上桥吗？'),
        BRANCH_REPORT, split_branch_setup('branch2guard'),
        subtitle='双 V3 续攻 · 天启过桥对照',
        footer='复用南桥头布防。全程旁观，无需操作。'),
    'branch2hold': Experiment('保留建造厂 · 后续出击', (*MINING_BUILDINGS,'NARADR','NATECH'),
        ('盟军建造厂耐久提高到 30000。','桥头布防和两家 AI 订单保持不变。',
         '第三批常规 V3 能否选敌接战？','四辆天启能否上桥攻击建造厂？'),
        HOLD_REPORT, split_branch_setup('branch2hold'),
        subtitle='保留地面目标 · V3 续攻与天启过桥',
        footer='仅本项提高盟军建造厂耐久。全程旁观即可。'),
    'branch2escort': Experiment('橙方护航与 V3 突破', (*MINING_BUILDINGS,'NARADR','NATECH'),
        ('橙方重工增派一支循环护航队。','每队三辆犀牛和一辆防空履带车。',
         '护航队能否牵制桥头右侧的灰熊？','双 V3 能否打到后方电厂？'),
        HOLD_REPORT, split_branch_setup('branch2escort'),
        subtitle='西岸护航 · 同厂生产与桥头接战',
        footer='沿用盟军建造厂 30000 耐久和两侧布防。全程旁观。'),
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
    'v3gather': Experiment('双 V3 与犀牛进攻前集合', (*MINING_BUILDINGS,'NARADR'),
        ('一座重工生产两辆 V3 和两辆犀牛。','四车同队，先在敌方基地附近集合。',
         '留意犀牛是否等到 V3 再向前推进。','看集合后能否自行转入攻击。'),
        '保持上局速度，不建造、不调兵、不维修。\n首枚导弹落地后再看十五秒。\n四车全损或开局满两分钟也可停止。',
        factory_setup(V3_GATHER_ORDER),
        subtitle='南湾西岸攻坚编制 · 原生集合指令',
        footer='集合地点由游戏选择。金圈标出南岸工事。'),
    'v3follow': Experiment('犀牛先行，V3 分队跟进', (*MINING_BUILDINGS,'NARADR'),
        ('北岸同一座重工先接三辆犀牛的订单。','犀牛会等 V3，还是先向木桥推进？',
         '第一枚导弹落地时还剩几辆犀牛？','留意两队是否打向同一座工事。'),
        '保持上局速度，不建造、不调兵、不维修。\n首枚导弹落地后再看十秒即可退出。\n犀牛全损也先看 V3，开局满一分钟停止。',
        factory_setup(*V3_FOLLOW_ORDERS),
        subtitle='三辆犀牛 + 一辆 V3 · 分队出击',
        footer='金圈标出四座工事。犀牛和 V3 各自选择目标。'),
}
