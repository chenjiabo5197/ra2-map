"""通用试验场 · 空袭与地空协同"""

from dataclasses import replace

from missions.production import Assault
from missions.experiments.common import (
    Experiment, MINING_BUILDINGS, RHINO_LOOP_ORDER, factory_setup, split_bases,
)


AIR_GROUND_CASES = ('shared','sharedguard','splitair')
KIROV_ORDER = Assault('Kirov sortie',lane=1,first=60,period=None,
                      force=((1,'ZEP'),),target=2,limit=1)
KIROV_WP_ORDER = replace(KIROV_ORDER,via=(1,))
KIROV_DIRECT_ORDER = replace(KIROV_ORDER,only_target_house_enemy=False)
KIROV_TRIO_ORDER = replace(KIROV_DIRECT_ORDER,force=((3,'ZEP'),))
KIROV_CASES = ('kirov','kirovwp','kirovopen','kirovdirect','kirovloop','kirov3','kirov3loop','kirovlab',*AIR_GROUND_CASES)
KIROV_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                '首次投弹后再看十秒，飞艇被击落也可退出。\n开局满两分钟即可结束，无需存档。')
KIROV_OPEN_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                     '盟军建筑遭轰炸后再看十秒即可退出。\n飞艇被击落或开局满两分钟也可结束。')


BRIDGE_AA = tuple(('FV',u,v) for u,v in ((26,32),(28,33),(29,33),(26,34),
                                         (29,29),(31,30),(30,31),(32,32)))
FLANK_AA = tuple(('FV',u,v) for u,v in ((22,32),(24,33),(22,35),(24,36),
                                        (31,34),(33,33),(29,36),(31,36)))
# The first three-airship sortie cost two vehicles on the left and three on the right.
TRIO_LOOP_AA = tuple(('FV',u,v) for u,v in ((23,31),(25,32),(30,30),(33,31),(32,33)))
# Keep the 22 existing IFVs in place. The old tank posts overlap their positions.
SHARED_TANKS = tuple(('MTNK',u,v) for u,v in ((25,31),(27,32),(27,33),(27,34),
                                               (31,31),(31,32),(31,33),(30,34)))
SHARED_AA = tuple(('FV',u,v) for u,v in ((21,33),(23,32),(24,34),(25,33),(22,33),(26,35)))
SHARED_GUARDS = BRIDGE_AA+FLANK_AA+TRIO_LOOP_AA+SHARED_TANKS+SHARED_AA
# Keep each vehicle on its original wing and in the same Units row for replay comparisons.
SCREENED_POSTS = (
    (24,34),(28,35),(27,36),(26,35), (31,32),(32,30),(30,34),(32,34),  # bridge IFVs
    (20,32),(22,33),(22,35),(24,36), (31,35),(33,33),(29,36),(34,32),  # flanks
    (24,38),(23,32), (34,30),(33,31),(35,31),                           # three-airship trial
    (25,31),(27,32),(26,32),(27,33), (31,31),(29,29),(30,31),(30,30),  # tank screen
    (19,33),(21,34),(22,37),(26,37),(20,35),(28,37),                    # extra left IFVs
)
SCREENED_GUARDS = tuple((name,u,v) for (name,_,_),(u,v) in zip(SHARED_GUARDS,SCREENED_POSTS,strict=True))
# Suggested placement on the briefing only. The player must acquire the lab in game.
LAB_SITE = (30,43)


def kirov_trio_loop(*,needs_lab=False,with_tanks=False):
    order = replace(KIROV_TRIO_ORDER,period=900,needs_lab=needs_lab)
    if with_tanks:
        ground = replace(RHINO_LOOP_ORDER,first=order.first,period=order.period)
        return dict(factory_setup(order,ground),bridge_guards=SHARED_GUARDS)
    return dict(factory_setup(order),bridge_guards=BRIDGE_AA+FLANK_AA+TRIO_LOOP_AA)


def split_air_ground():
    """Keep the sharedguard teams and screen, but let the two factories work in parallel."""
    air = replace(KIROV_TRIO_ORDER,period=900)
    # First damage after ~5000 frames for three airships vs ~3000 for five tanks.
    # Offset the tank orders by 140 timer units (2100 frames) on every cycle.
    ground = replace(RHINO_LOOP_ORDER,lane=23,first=air.first+140,period=air.period)
    # Red needs the lab pad that normally hosts Orange's barracks.
    return dict(split_bases(air,ground,barracks_pad='NAFLAK'),bridge_guards=SCREENED_GUARDS)


AIR = {
    'kirov': Experiment('基洛夫单艇出击', (*MINING_BUILDINGS,'NATECH'),
        ('先看北岸重工能否造出一艘基洛夫。','出厂后，它会主动飞离基地吗？',
         '看它飞向哪座建筑，途中有无停留。','留意第一次投弹和目标建筑的损伤。'),
        KIROV_REPORT, factory_setup(KIROV_ORDER),
        subtitle='单座重工 · 一次请求 · 一艘飞艇',
        footer='苏军已具备生产条件，盟军无需建造实验室。'),
    'kirovwp': Experiment('基洛夫先飞到北岸路点', (*MINING_BUILDINGS,'NATECH'),
        ('看飞艇升空后能否飞离重工。','留意它是否飞到木桥北端的路点 1。',
         '到点后，它会停下还是飞向盟军建筑？','观察首次投弹和目标建筑的损伤。'),
        KIROV_REPORT, factory_setup(KIROV_WP_ORDER),
        subtitle='单艘飞艇 · 先移动再攻击',
        footer='虚线标出新增的移动指令，实际航线以游戏为准。'),
    'kirovopen': Experiment('基洛夫选敌对照', (*MINING_BUILDINGS,'NATECH'),
        ('飞艇仍先飞向木桥北端的路点 1。','看它是否又停在桥头上空。',
         '留意它先飞向盟军还是左侧油井。','若先轰炸油井，继续看它是否转向盟军。'),
        KIROV_OPEN_REPORT, factory_setup(replace(KIROV_WP_ORDER,only_target_house_enemy=False)),
        subtitle='保留路点 · 放宽目标限制',
        footer='虚线只表示第一段移动，之后由飞艇自行选敌。'),
    'kirovdirect': Experiment('基洛夫自主出击', (*MINING_BUILDINGS,'NATECH'),
        ('看飞艇升空后能否自行飞离重工。','这次不指定航线，留意它飞向哪里。',
         '目标是盟军建筑还是左侧的中立油井？','若先轰炸油井，继续看它是否转向盟军。'),
        KIROV_OPEN_REPORT, factory_setup(KIROV_DIRECT_ORDER),
        subtitle='单艘飞艇 · 直接选敌',
        footer='保留上局的选敌设置，取消先飞往桥头的指令。'),
    'kirovloop': Experiment('基洛夫循环出击', (*MINING_BUILDINGS,'NATECH'),
        ('北岸重工每轮申请一艘基洛夫。','南桥头两侧各增四辆多功能步兵车。',
         '首艇被击落后，留意重工是否再出艇。','看第二艘能否自行离厂，飞向南岸。'),
        '保持上局速度，不建造、不调兵、不维修。\n第二艘被击落或投弹后再看五秒即可退出。\n战役结束或开局满四分钟也可停止。',
        dict(factory_setup(replace(KIROV_DIRECT_ORDER,period=360)),bridge_guards=BRIDGE_AA),
        subtitle='单艇循环 · 南岸增派八辆防空车',
        footer='首单 60，循环 360。飞艇自行选敌，无指定航线。'),
    'kirov3': Experiment('基洛夫三艇编队', (*MINING_BUILDINGS,'NATECH'),
        ('北岸重工只接一单，同一队三艘飞艇。','看前两艘是否等待第三艘出厂。',
         '三艘到齐后，能否一起飞向南岸？','留意哪一侧先接战，有没有飞艇掉队。'),
        '保持上局速度，不建造、不调兵、不维修。\n三艘全被击落，或最后一艘接战十秒后退出。\n战役结束或开局满四分钟也可停止。',
        dict(factory_setup(KIROV_TRIO_ORDER),bridge_guards=BRIDGE_AA+FLANK_AA),
        subtitle='三艘一队 · 盟军防空车 17 辆',
        footer='保留原有九辆防空车，金圈标出两翼新增的八辆。'),
    'kirov3loop': Experiment('基洛夫三艇循环出击', (*MINING_BUILDINGS,'NATECH'),
        ('南岸左侧增派两辆防空车，右侧三辆。','首队全灭后，等下一轮定时生产。',
         '看第二队能否造齐三艘，一同飞向南岸。','两翼防空能否挡住第二轮空袭？'),
        '保持上局速度，不建造、不调兵、不维修。\n第二队全灭或接战十秒后即可退出。\n战役结束或开局满两分钟也可停止。',
        kirov_trio_loop(),
        subtitle='每轮三艘 · 盟军防空车 22 辆',
        footer='首单 60，循环 900。金圈标出新增的五辆防空车。'),
    'kirovlab': Experiment('作战实验室与空袭', (*MINING_BUILDINGS,'NATECH'),
        ('开局先等十秒，观察北岸重工。','在南岸建造并放下一座盟军作战实验室。',
         '看苏军是否在放下后才开始造飞艇。','首队全灭后，继续等第二队三艘。'),
        '保持上局速度，只建实验室，不调兵。\n第二队全灭或接战十秒后即可退出。\n放下后满两分钟也可结束，无需存档。',
        kirov_trio_loop(needs_lab=True),
        subtitle='实验室触发 · 每轮三艘',
        footer='南岸金框为建议位置。保留上局的 22 辆防空车。'),
    'shared': Experiment('犀牛与基洛夫共用重工', (*MINING_BUILDINGS,'NATECH'),
        ('北岸只有一座重工，两队同时下单。','看重工先造哪种，另一种会不会停产。',
         '五辆犀牛和三艘飞艇能否各自满编出击？','再看第二轮，两队能否再次造齐并接战。'),
        '沿用上局后半段的速度，无需建实验室。\n第二轮车队和飞艇都接战后即可退出。\n战役结束或开局满两分钟也可停止。',
        kirov_trio_loop(with_tanks=True),
        subtitle='每轮 5 辆犀牛 + 3 艘基洛夫',
        footer='盟军共 16 辆灰熊、28 辆防空车。两队首单 60，循环 900。'),
    'sharedguard': Experiment('灰熊掩护后排防空车', (*MINING_BUILDINGS,'NATECH'),
        ('每轮仍是五辆犀牛和三艘基洛夫。','八辆灰熊守桥口，防空车分散在后方。',
         '上局两轮地面战共损失 11 辆防空车。','第二轮空袭后，左翼还能保住几辆？'),
        '保持上局速度，不建造、不调兵、不维修。\n第二轮三艘飞艇全部被击落后即可退出。\n战役结束或开局满两分钟也可停止。',
        dict(kirov_trio_loop(with_tanks=True),bridge_guards=SCREENED_GUARDS),
        subtitle='布防对照 · 仅调整站位',
        footer='灰熊 16 辆。防空车左翼 16 辆、右翼 11 辆、基地 1 辆。'),
    'splitair': Experiment('双基地 · 地空协同', (*MINING_BUILDINGS,'NATECH'),
        ('红方先造三艘基洛夫，橙方稍后造犀牛。','留意两座重工能否同时生产。',
         '犀牛过桥交火时，飞艇是否也在接战？','看第二轮能否再次从地面和空中夹击。'),
        '保持上局速度，不建造、不调兵、不维修。\n第二轮车队和飞艇都接战后再看五秒。\n战役结束或开局满两分钟也可停止。',
        split_air_ground(),
        subtitle='红方 3 艘基洛夫 · 橙方 5 辆犀牛',
        footer='首单计时  ·  飞艇 60，犀牛 200。循环间隔均为 900。'),
}
