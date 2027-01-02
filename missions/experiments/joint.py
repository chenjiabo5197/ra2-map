"""Unattended exercises on the shared field. Keep the two bridge directions separate."""

from dataclasses import replace

from missions.experiments.air import KIROV_TRIO_ORDER, SCREENED_GUARDS
from missions.experiments.assault import V3_GATHER_ORDER, split_branch_setup
from missions.experiments.bridge import relief_setup
from missions.experiments.common import Experiment, FIELD_POINTS, MINING_BUILDINGS, RHINO_OPEN_ORDER
from missions.experiments.garrison import FORT_PRISMS
from missions.production import Assault


# Trial clocks are absolute. The earlier airclock run covered delayed lab placement.
# One clean air/armor contact before the siege. A second pass checks the changed front.
AIR = replace(KIROV_TRIO_ORDER,first=90,period=1080,priority=7)
ARMOR = replace(RHINO_OPEN_ORDER,lane=23,first=AIR.first+65,period=AIR.period)
SIEGE = replace(V3_GATHER_ORDER,lane=23,first=310,via=(24,),gather_before_attack=False)
TESLA = Assault('Tesla column',1,600,720,((3,'TTNK'),),target=7)
SUPPORT = replace(TESLA,name='Tesla support',first=TESLA.first+1176,period=2160,limit=1)
PUSH = (AIR,ARMOR,SIEGE,TESLA,SUPPORT)


def joint_push():
    # Same two mining sites as branch2split. Extra plants are on ore-free ground.
    setup = split_branch_setup('branch2split')
    setup.update(points={**FIELD_POINTS,24:(23,26)},bridge_guards=SCREENED_GUARDS,
                 field_sites=(('NAWEAP',19,13),('NAWEAP',23,13)),
                 partner_sites=(*setup['partner_sites'],('NAWEAP',16,19)),
                 production=replace(setup['production'],assaults=PUSH),
                 target_conyard_strength=30000,trial_end=2180)
    return setup


# Two distinct drop areas on the eastern water. Only the first sub can leave its post.
SCREEN = (('SUB',49,14),('SUB',55,13),('DEST',56,16),('HYD',49,18),
          ('SUB',49,22),('SUB',56,25),('DEST',56,29),('HYD',49,26))
# In jointspread this Scorpion targeted the carrier throughout the first strike.
# Keep the ingress in AA range but clear the surface gun of the arriving ships.
COVER_SCREEN = (*SCREEN[:-1],('HYD',52,21))
SHORE = ('NAFLAK',42,17)
# Keep the scout's return route. Use four separate cells for the later prism attack.
PRISMS = {k:v for k,v in zip((0,10,14,15),FORT_PRISMS.values(),strict=True)}
PRISM_RUNS = tuple((430,wp,((1,'SREF'),),(3,18)) for wp in PRISMS)
# The raid has already chosen its first target by then in the reference run.
# Start both waves before a successful prism attack could take the northern reactor.
FLEET = ((360,11,((3,'DEST'),),()),(420,12,((2,'CARRIER'),),()))
# In the original replay every ship in a reserve stayed on the same cell.
# Retain that control and both arrival times. Give each hull its own action 80.
SPREAD_POINTS = {13:(53,12),21:(54,15),22:(55,27)}
SPREAD_FLEET = tuple((time,wp,((1,ship),),()) for time,ship,starts in (
    (360,'DEST',(11,13,21)),(420,'CARRIER',(12,22))) for wp in starts)
SPREAD_CASES = ('jointspread','jointcover')
RELIEF_CASES = ('jointrelief',*SPREAD_CASES)


def joint_relief(*,spread=False,screen=SCREEN):
    setup = relief_setup()
    # The recheck retains South Bay's defense-first raid under the same prism attack.
    if not spread:
        setup['flank_clear_defenses'] = frozenset()
    fleet = SPREAD_FLEET if spread else FLEET
    tasks = {wp:(None,30) if force[0][1]=='CARRIER' else (1,None) for _,wp,force,_ in fleet}
    setup.update(points={**setup['points'],**PRISMS,30:SHORE[1:],**(SPREAD_POINTS if spread else {})},
                 extra_reserves=(*PRISM_RUNS,*fleet),
                 reserve_tasks={**dict.fromkeys(PRISMS,(1,None)),**tasks},
                 armor=screen,armor_on_guard=screen[1:],armor_recruitment=dict.fromkeys(screen,(0,0)),
                 field_sites=(SHORE,),target_conyard_strength=30000,trial_end=1100)
    return setup


JOINT = {
    'jointpush': Experiment('三厂出击与地空协同', (*MINING_BUILDINGS,'NARADR','NATECH'),
        ('红方先造三艘飞艇，橙方随后造四辆犀牛。',
         '双 V3 与两辆犀牛先到桥上，再选敌。',
         '磁能坦克每队三辆，另派一队支援。',
         '后半程再来一轮飞艇与犀牛。'),
        '保持原速度，不建造、不调兵、不维修。\n等演示自动结束，结算后退出。\n五分钟仍未结束或持续卡顿也可退出。',
        joint_push(),subtitle='第一局  ·  进攻协同',
        footer='金圈标出五座重工。桥上金点是攻坚队的集合路点。'),
    'jointrelief': Experiment('双队协防与海陆反击', MINING_BUILDINGS,
        ('灰熊自动过桥，红方派两队犀牛协防。',
         '橙方双 V3 和犀牛直接寻找电厂。',
         '东侧水域先到驱逐舰，再到航母。',
         '四辆光棱坦克随后自动进攻北岸。'),
        '保持原速度，不建造、不调兵、不维修。\n等演示自动结束，结算后退出。\n三分钟仍未结束或持续卡顿也可退出。',
        joint_relief(),subtitle='第二局  ·  陆地协防与舰队拦截',
        footer='金圈标出电厂。两批盟军舰艇定时抵达，航母攻击岸边防空炮。'),
    'jointspread': Experiment('分散来舰与反扑袭电', MINING_BUILDINGS,
        ('灰熊过桥，橙方派出双 V3 和两辆犀牛。',
         '橙方先压制工事，再尝试袭击电厂。',
         '三艘驱逐舰、两艘航母分两批到达。',
         '四辆光棱坦克随后自动进攻北岸。'),
        '保持原速度，不建造、不调兵、不维修。\n等演示自动结束，结算后退出。\n三分钟仍未结束或持续卡顿也可退出。',
        joint_relief(spread=True),subtitle='合并复验  ·  海上拦截与陆上反扑',
        footer='白圈标出五处来舰落点。航母攻击岸边防空炮，金圈标出电厂。'),
    'jointcover': Experiment('两艘海蝎掩护岸防炮', MINING_BUILDINGS,
        ('驱逐舰先到，两艘航母随后放飞舰载机。',
         '第二艘海蝎移到航线中段，避开航母船体。',
         '观察两艘海蝎能否同时拦截来袭飞机。',
         '对照上局，岸防炮当时只剩 180 点生命。'),
        '全程旁观，不建造、不调兵、不维修。\n等演示自动结束，结算后退出。\n三分钟仍未结束或持续卡顿也可退出。',
        joint_relief(spread=True,screen=COVER_SCREEN),subtitle='内湖防空  ·  海蝎站位对照',
        footer='紫菱形是两艘海蝎，白圈是来舰落点。航母攻击岸边防空炮。'),
}
