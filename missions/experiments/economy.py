"""通用试验场 · 经济与补车"""

from dataclasses import replace

from missions.production import Garrison, MinerRestock
from missions.experiments.common import (
    Experiment, AI, WELL, MINERS, MINING_BUILDINGS, GOALS, bridge_attack,
)


MANUAL_STEPS = ('坦克过桥，只击毁一辆开局矿车。','撤回南岸，观察重工是否出车。',
                '再击毁另一辆开局矿车并撤回。','看重工能否再出车，新车能否卸矿。')
ORDER_SETTINGS = dict(miners=MINERS,scripted_miners=True,miner_rally=4,goals=replace(GOALS,focus=4))


def oil_order():
    return dict(oil_targets={2:WELL},oil_rallies={2:0},oil_first=10)


def mining(loss_time, assaults=(), restock=None, guards=()):
    # Only the original pair gets a loss timer. Use a single replacement policy.
    return dict(miners=MINERS,miner_loss_time=loss_time,
                production=replace(AI,miners_per_refinery=None if restock else 2,
                                   miner_restock=restock,assaults=assaults,guards=guards))


# Keep the tested factory schedule and all other orders identical in the pair.
RECOVERY_SETTINGS = dict(**oil_order(),goals=replace(GOALS,focus=4),
    **mining(120,assaults=(bridge_attack(360,180),),restock=MinerRestock(rally=4),
             guards=(Garrison('Bridge sentries',23,'NAHAND',((3,'E2'),),period=240),)))


MINERS_AND_OIL = {
    'miners': Experiment('矿车连续补造', MINING_BUILDINGS,
        ('首批两辆矿车将自动销毁。','观察重工出车、采矿和回厂卸矿。',
         '新车卸矿后，手动击毁新车并撤回。'), '第二轮有没有出车、卸矿并再次出发？',
        dict(**mining(60),goals=replace(GOALS,focus=4))),
    'staggered': Experiment('矿车分批损失对照', MINING_BUILDINGS,
        ('先看北岸，第一辆矿车会自动销毁。','看重工是否补车，矿车能否恢复到两辆。',
         '另一辆初始矿车稍后也会自动销毁。','再看重工是否出车、新车是否卸矿。'),
        '全程旁观，不用开火或存档。\n两次损失后，重工分别补了几辆？\n第二辆初始矿车消失后再观察两分钟。',
        dict(**mining((60,360)),goals=replace(GOALS,focus=4)),
        subtitle='原生补车 · 分批损失'),
    'manual': Experiment('手动截矿 · 原生补车', MINING_BUILDINGS, MANUAL_STEPS,
        '两辆初始矿车都不会自爆。\n只观察原生补车，地图不请求组队。\n保留矿厂和重工，不要误打补造的新车。',
        dict(**mining(None),goals=replace(GOALS,focus=4)),
        subtitle='手动截矿 · 原生补车'),
    'orders': Experiment('手动截矿 · 重工补车', MINING_BUILDINGS, MANUAL_STEPS,
        '每辆初始矿车被击毁时，申请补一辆。\n保留矿厂和重工，观察两次生产。\n补造的新车没有标签，第二次要打原车。',
        ORDER_SETTINGS,
        subtitle='手动截矿 · 组队请求'),
    'unload': Experiment('补造矿车 · 回厂卸矿', MINING_BUILDINGS,
        ('用坦克击毁一辆初始矿车，立即撤回。','让新车先跑两趟，观察卸矿和再出发。',
         '确认能卸矿后，再轻伤这辆新车。','撤回南岸，看它还能否回厂卸矿。'),
        '不打矿厂，不堵入口，不拆重工。\n若未受伤就卡住，先别再开火。\n留出一分钟观察，再查看记录。',
        dict(ORDER_SETTINGS,miner_script=('58,15',)),
        subtitle='手动截矿 · 回厂对照'),
    'single': Experiment('无损失 · 单次补车请求', MINING_BUILDINGS,
        ('从盟军新战役开始，全程不开火。','保留两辆开局矿车，让它们采矿。',
         '地图定时请求一辆矿车。','旁观北岸重工两分钟，然后暂停。'),
        '只看重工实际开出几辆矿车。\n不用指挥部队，也不用存档。\n打掉第二辆原车会触发额外请求。',
        dict(ORDER_SETTINGS,miner_script=('58,15',),first_miner_order_delay=60),
        subtitle='原车保留 · 定时请求'),
    'oil': Experiment('工程师占井', ('NAHAND',),
        ('开局保持部队原地待命。','看北侧兵营是否走出一名工程师。',
         '跟到左侧油井，观察归属变化。'), '工程师停在哪一步？油井是否变红？',
        dict(**oil_order(),goals=replace(GOALS,focus=21))),
}


ECONOMY = {
    'economy': Experiment('AI 经济与自主生产', MINING_BUILDINGS,
        ('工程师进入左侧油井，油井变红。','两辆矿车采矿，回到矿厂卸矿。',
         '首批车自动销毁后，新矿车能否卸矿？','重工能否先后造出至少两辆犀牛？',
         '犀牛能否离厂、过桥并攻击南岸？'),
        '无需指挥部队。若有异常，记下编号和位置。',
        # Allow the refinery and replacement miners to run before ordering tanks.
        dict(**oil_order(),goals=replace(GOALS,focus=1),
             **mining(360,assaults=(bridge_attack(1080,360),))),
        subtitle='第二轮'),
    'recovery': Experiment('补车、补防与切断生产', MINING_BUILDINGS,
        ('两轮损失后，矿车都能补回并卸矿吗？','犀牛出厂和过桥的间隔合适吗？',
         '矿车补到两辆后，会停止加造吗？','过桥时，北岸守军会主动迎击吗？',
         '全歼守军后，兵营会再派三人吗？','拆掉重工后，犀牛会停止生产吗？'),
        '首批矿车自动销毁。等新车卸矿、守军到位。\n过桥消灭守军和新矿车，保留兵营、矿厂。\n观察补车和补兵，最后再拆重工。',
        RECOVERY_SETTINGS,
        subtitle='第三轮 · 六项合测'),
    'restock': Experiment('矿车补造对照', MINING_BUILDINGS,
        ('首批矿车消失后，先出矿车还是犀牛？','补了几辆？能否卸矿后再出发？',
         '补足两辆后，会停止加造吗？','打掉这批新车后，能否再次补足两辆？'),
        '先旁观。若连出三辆犀牛仍无矿车，可退出。\n有新车就等它卸矿，再打掉这批矿车并撤回。\n保留重工和矿厂，无需再测守军。',
        dict(RECOVERY_SETTINGS,skip_min_defense=True),
        subtitle='第四轮 · 犀牛订单不变'),
}
