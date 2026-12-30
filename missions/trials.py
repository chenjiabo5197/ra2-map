"""One fixed proving ground. Only test equipment and orders vary."""
from dataclasses import dataclass, field, replace

from PIL import Image, ImageDraw
from ra2map.maplib import cell
from ra2map.render_minimap import center, pixels
from ra2map.terrain import box, uv, xy, wood_bridge
from ra2map.placement import FOUNDATIONS
from .briefing import font, INK, WHITE, GOLD, BLUE
from .checks import flood, nearby, require, sections
from .core import Campaign
from .objectives import Objectives
from .production import Assault, Garrison, MinerRestock, Production
from .settings import GRAY, RED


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
MINE_RAIDS = ('mineguard','minesentry','minecombo','minezero','mineshared')
MINING_BUILDINGS = ('NAHAND','NAWEAP','NAREFN')
ORANGE = 'Arabs'
MIXED_FORCE = ((3,'HTNK'),(1,'HTK'))
MIXED_LABEL = ('3 辆犀牛 + 1 辆防空履带车','3 辆犀牛和 1 辆防空履带车')
HEAVY_FORCE = ((2,'APOC'),(3,'HTNK'),(1,'HTK'))
HEAVY_LABEL = ('2 天启 + 3 犀牛 + 1 防空履带车','2 天启、3 犀牛、1 防空车')
# Briefing heading and composition for each factory team using the north rally.
TANK_GROUPS = {
    'trio': ('犀牛坦克 · 三辆一队','三辆犀牛'),
    'six': ('犀牛坦克 · 六辆一队','六辆犀牛'),
    'mixed': MIXED_LABEL,
    'split4': MIXED_LABEL,
    'mixed6': ('4 辆犀牛 + 2 辆防空履带车','4 辆犀牛和 2 辆防空履带车'),
    'heavy6': HEAVY_LABEL,
    'dual6': HEAVY_LABEL,
}
GROUP_OBSERVATION = '保持上局速度，不建造、不调兵、不维修。\n第二队上桥后再看十秒即可退出。\n'
GROUP_REPORT = GROUP_OBSERVATION + '开局满三分钟也可结束，无需存档。'
HEAVY_REPORT = GROUP_OBSERVATION + '开局满三分半也可结束，无需存档。'
# Start with one South Bay armor team, then keep open targeting for the recurring trial.
RHINO_ORDER = Assault('Rhino assault',lane=1,first=60,period=None,force=((4,'HTNK'),))
RHINO_OPEN_ORDER = replace(RHINO_ORDER,only_target_house_enemy=False)
RHINO_LOOP_ORDER = replace(RHINO_OPEN_ORDER,force=((5,'HTNK'),),period=360,recruitable=True)
# Start around frame 1950 so the sentry loss (~2230) falls during the first build (~540 frames).
BRIDGE_FIRST_ORDER = replace(RHINO_LOOP_ORDER,first=130)
BRIDGE_FIRST_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                       '首批五辆犀牛上桥后再看五秒即可退出。\n战役提前结束或开局满一分钟也可停止。')
FLANK_CASES = ('flank','flankloop','flankguard')
BRIDGE_FEINT_CASES = ('bridgefeint','bridgehold')
BRIDGE_FRONT_CASES = ('bridgesentry','bridgefront')
BRIDGE_SENTRY_CASES = (*BRIDGE_FRONT_CASES,*BRIDGE_FEINT_CASES,'flankguard','bridgepair',*BRIDGE_LOSS_CASES)
NORMAL_GUARD_CASES = ('bridgehold','bridgefront','bridgepair',*BRIDGE_LOSS_CASES)
BRIDGE_LOSS_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                      '第三辆灰熊上桥后再看十五秒即可退出。\n开局满一分钟也可停止，无需拆厂。')
# In flankguard the sentry had acquired the undamaged tank at XY (51,68).
FEINT_POINTS = {**FIELD_POINTS,24:(23,27)}
FEINT_ROUTE = (3,24,3)
FRONT_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                '灰熊首次上桥后旁观十五秒即可退出。\n没上桥时，开局满一分钟也可停止。')
FEINT_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                '灰熊上桥后旁观十五秒即可退出。\n没上桥时，开局满一分钟也可停止。')
FLANK_LOOP_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                     '从灰熊上桥起旁观三十秒即可退出。\n战役提前结束或开局满一分钟也可停止。')
AIR_GROUND_CASES = ('shared','sharedguard','splitair')
RHINO_CASES = ('rhino4','rhino4open','rhino5','split5','split5guard','mineshared',*BRIDGE_SHARED_CASES,*AIR_GROUND_CASES)
V3_CASES = ('v3','v3pair','v3strict','v3escort','v3follow')
GROUND_ATTACK_CASES = (*RHINO_CASES,*V3_CASES)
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
MANUAL_STEPS = ('坦克过桥，只击毁一辆开局矿车。','撤回南岸，观察重工是否出车。',
                '再击毁另一辆开局矿车并撤回。','看重工能否再出车，新车能否卸矿。')
GOALS = Objectives(destroy=(('NANRCT',7,'End exercise'),),reveal_all=True)
POWER_GOALS = replace(GOALS,destroy=(('NACNST',6,'End exercise'),),focus=7)
REACTOR = ('NANRCT',*FIELD_POINTS[7])
FACTORY = ('NAWEAP',*PADS['NAWEAP'][1:])
ORDER_SETTINGS = dict(miners=MINERS,scripted_miners=True,miner_rally=4,goals=replace(GOALS,focus=4))
BRIDGE_GUARD = (('GAPILL',24,31),('GAPILL',29,30),('ATESLA',23,33),('ATESLA',30,32))
# Four vehicles on each flank. Leave all three lanes clear beyond the south exit.
BRIDGE_TANKS = tuple(('MTNK',u,v) for u,v in ((26,32),(27,33),(28,34),(28,33),
                                               (29,29),(30,30),(31,31),(30,31)))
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


@dataclass(frozen=True)
class Experiment:
    title: str
    buildings: tuple
    steps: tuple
    report: str
    settings: dict = field(default_factory=dict)
    # Additional (building, existing pad) pairs, without repaving the field.
    extra_sites: tuple = ()


def oil_order():
    return dict(oil_targets={2:WELL},oil_rallies={2:0},oil_first=10)


def mining(loss_time, assaults=(), restock=None, guards=()):
    # Only the original pair gets a loss timer. Use a single replacement policy.
    return dict(miners=MINERS,miner_loss_time=loss_time,
                production=replace(AI,miners_per_refinery=None if restock else 2,
                                   miner_restock=restock,assaults=assaults,guards=guards))


def mine_raid(*,sentry,relief):
    """Vary the two defenses independently without changing the raider or economy."""
    setup = dict(goals=replace(GOALS,focus=4),miners=MINERS,production=replace(AI,miners_per_refinery=2),
                 reserve=(60,23,((1,'MTNK'),)),approaches={23:()},reserve_target=3)
    if sentry:
        setup['armor'] = (('HTNK',*MINE_RALLY),)
    if relief:
        # Only the raider is timed. The same mine_posts as South Bay control the factory.
        setup.update(mine_posts={4:(MINE_RALLY,MINERS)},alarm_sound='WarningAlarm')
    return setup


def guarded_mine(*assaults):
    """Keep minezero's post and alarm independent of any regular factory orders."""
    setup = mine_raid(sentry=True,relief=True)
    setup['armor_recruitment'] = {('HTNK',*MINE_RALLY):(0,0)}
    setup['production'] = replace(setup['production'],assaults=assaults)
    return setup


def bridge_attack(first,period,*,force=((1,'HTNK'),)):
    return Assault('Bridge assault',lane=1,first=first,period=period,force=force,via=(1,19))


def factory_setup(order,*others):
    # Independent teams can request different products from the same factory.
    return dict(goals=replace(GOALS,focus=8),miners=MINERS,rebuild_order=('NAWEAP',),
                production=replace(AI,credits=1000,assaults=(order,*others)))


def factory_orders(period,*,force=((1,'HTNK'),)):
    return factory_setup(bridge_attack(60,period,force=force))


def kirov_trio_loop(*,needs_lab=False,with_tanks=False):
    order = replace(KIROV_TRIO_ORDER,period=900,needs_lab=needs_lab)
    if with_tanks:
        ground = replace(RHINO_LOOP_ORDER,first=order.first,period=order.period)
        return dict(factory_setup(order,ground),bridge_guards=SHARED_GUARDS)
    return dict(factory_setup(order),bridge_guards=BRIDGE_AA+FLANK_AA+TRIO_LOOP_AA)


def split_bases(*orders,focus=8,guards=(),barracks_pad='NATECH'):
    """The same two allies, each with a factory, refinery and one starting miner."""
    return dict(enemy_countries=(RED,ORANGE),goals=replace(GOALS,focus=focus),
                miners=MINERS[1:],partner_miners=MINERS[:1],rebuild_order=('NAWEAP',),
                partner_sites=(('NACNST',11,17),('NANRCT',15,14),('NAHAND',*PADS[barracks_pad][1:]),
                               ('NAWEAP',25,17),('NAREFN',29,15)),
                production=replace(AI,credits=500,assaults=orders,guards=guards))


def split_air_ground():
    """Keep the sharedguard teams and screen, but let the two factories work in parallel."""
    air = replace(KIROV_TRIO_ORDER,period=900)
    # First damage after ~5000 frames for three airships vs ~3000 for five tanks.
    # Offset the tank orders by 140 timer units (2100 frames) on every cycle.
    ground = replace(RHINO_LOOP_ORDER,lane=23,first=air.first+140,period=air.period)
    # Red needs the lab pad that normally hosts Orange's barracks.
    return dict(split_bases(air,ground,barracks_pad='NAFLAK'),bridge_guards=SCREENED_GUARDS)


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


def bridge_alarm(*drops):
    return dict(**bridge_crossing(*drops),alarm_lines=(CROSSING,),alarm_origins={1:3},
                alarm_sound='WarningAlarm',intercepts={1:(((3,'E2'),),False)})


def flank_setup(*orders):
    """Keep the crossing and Orange response independent of Red's regular orders."""
    return dict(**split_bases(*orders,focus=98),**bridge_alarm(),
                flank_responses={1:(23,9)},flank_only_target_house_enemy=False)


def with_bridge_sentry(setup,*,area_guard=True):
    """Add the same independent guard without changing any team or trigger."""
    return dict(setup,armor=(BRIDGE_SENTRY,),armor_recruitment={BRIDGE_SENTRY:(0,0)},
                armor_on_guard=() if area_guard else (BRIDGE_SENTRY,))


def bridge_front(*,area_guard):
    """Run the same north-bank crossing for both sentry missions."""
    return with_bridge_sentry(dict(**split_bases(focus=98),**bridge_crossing()),area_guard=area_guard)


def bridge_feint(*,area_guard):
    setup = dict(**split_bases(focus=98),**bridge_crossing(route=FEINT_ROUTE),points=FEINT_POINTS)
    return with_bridge_sentry(setup,area_guard=area_guard)


def bridge_pair():
    """Follow the straight run with an independently timed feint at the same post."""
    first = bridge_front(area_guard=False)
    _,start,force = first['reserve']
    return dict(first,points=FEINT_POINTS,extra_reserves=((120,start,force,FEINT_ROUTE),))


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


# Keep the tested factory schedule and all other orders identical in the pair.
RECOVERY_SETTINGS = dict(**oil_order(),goals=replace(GOALS,focus=4),
    **mining(120,assaults=(bridge_attack(360,180),),restock=MinerRestock(rally=4),
             guards=(Garrison('Bridge sentries',23,'NAHAND',((3,'E2'),),period=240),)))


CASES = {
    'base': Experiment('基础布置', (),
        ('开局全图可见，矿车自动采矿。','两座机枪碉堡守住南岸桥头。',
         '两座光棱塔在后方提供火力。'), '当前没有测试订单，无需等待进攻。'),
    'power': Experiment('断电与供电恢复', ('NATECH',),
        ('开局看北岸金圈内的核电厂。','核电厂定时自毁，建造厂和实验室留守。',
         '观察原址能否出现新的核电厂。','记录器会核对苏军断电和恢复供电的时刻。'),
        '保持上局速度，不建造、不调兵、不开火。\n新核电厂建成后再看十秒即可退出。\n未重建时，开局满一分钟也可停止。',
        dict(goals=POWER_GOALS,
             defense_loss_times={REACTOR:180},rebuild_order=('NANRCT',),
             production=replace(AI,credits=1000))),
    'rebuild': Experiment('重工重建与复产', MINING_BUILDINGS,
        ('先看北岸重工能否开出犀牛。','原重工定时自毁，无需过桥。',
         '观察苏军是否在原址重建重工。','盯住新厂门，数一数开出的犀牛。'),
        '只数新厂开出的犀牛，忽略桥上的旧车。\n看到第二辆出厂即可结束。\n自毁后三分钟仍不足两辆，记下进展。',
        dict(**factory_orders(180),defense_loss_times={FACTORY:180})),
    'powercombo': Experiment('断电与重工复产', (*MINING_BUILDINGS,'NATECH'),
        ('先看北岸重工能否开出第一辆犀牛。','金圈内的重工和核电厂将同时自毁。',
         '观察哪座先重建，记录器会核对供电。','再看新重工能否连续开出两辆犀牛。'),
        '保持上局速度，不建造、不调兵、不开火。\n新重工开出第二辆犀牛后即可退出。\n开局满两分钟也可结束，无需存档。',
        dict(factory_orders(180),goals=replace(POWER_GOALS,focus=8),
             defense_loss_times={REACTOR:180,FACTORY:180},rebuild_order=('NANRCT','NAWEAP'))),
    'tempo': Experiment('单重工连续生产', MINING_BUILDINGS,
        ('全程旁观，北岸重工不会自毁。','看犀牛能否一辆接一辆开出。',
         '留意厂门和木桥有没有堵车。','看犀牛是否过桥并向南岸开火。'),
        '尽量保持同一游戏速度。\n第六辆犀牛驶离厂门后即可退出。\n开局满三分钟也可结束，无需存档。',
        factory_orders(60)),
    'tempo40': Experiment('单重工高频生产', MINING_BUILDINGS,
        ('全程旁观，保持上局的游戏速度。','先看北岸重工能否连续出车。',
         '留意厂门前是否有坦克排队。','前车停在桥上时，看后车能否绕过。'),
        '不用数车，也不用操作部队。\n即使中途停产，也请继续旁观。\n从进图起约两分半即可退出，无需存档。',
        factory_orders(40)),
    'trio': Experiment('三车集结过桥', MINING_BUILDINGS,
        ('看北岸重工能否连续造出三辆犀牛。','前两辆会等第三辆，还是先上桥？',
         '看三辆车能否先会合，再接连上桥。','再看下一队能否重复这一过程。'),
        '保持上局速度，不造兵、不补防、不调兵。\n即使车辆停在原地，也请继续旁观。\n进图约两分半后即可退出，无需存档。',
        factory_orders(120,force=((3,'HTNK'),))),
    'six': Experiment('六车集结过桥', MINING_BUILDINGS,
        ('看重工出口是否始终畅通。','前五辆会等第六辆，还是先上桥？',
         '看六辆车能否在北岸会合、接连上桥。','再看第二队能否集结，有没有车掉队。'),
        GROUP_REPORT, factory_orders(240,force=((6,'HTNK'),))),
    'mixed': Experiment('混编车队集结过桥', MINING_BUILDINGS,
        ('看北岸重工能否造出两种车。','先出厂的车会等齐四辆再出发吗？',
         '看防空车和犀牛能否会合、一起上桥。','再看第二队，有没有车滞留在厂门。'),
        GROUP_REPORT, factory_orders(160,force=MIXED_FORCE)),
    'mixed6': Experiment('六车混编过桥', MINING_BUILDINGS,
        ('看北岸重工能否造齐两种车。','六辆车会在北岸会合后一起上桥吗？',
         '两辆防空车会抢在犀牛前面到岸吗？','再看第二队能否跟上，有没有车掉队。'),
        GROUP_REPORT, factory_orders(240,force=((4,'HTNK'),(2,'HTK')))),
    'heavy6': Experiment('天启混编过桥', (*MINING_BUILDINGS,'NATECH'),
        ('看同一座重工能否造齐三种车。','六辆车会等齐两辆天启再出发吗？',
         '防空车到南岸时，两辆天启在哪里？','再看第二队，留意厂门和桥头有无堵车。'),
        HEAVY_REPORT, factory_orders(240,force=HEAVY_FORCE)),
    'dual6': Experiment('双重工混编出击', (*MINING_BUILDINGS,'NATECH'),
        ('两座重工都归北岸苏军。','看车从哪座厂开出，两边会同时出车吗？',
         '首队能否等齐六辆车再上桥？','再看第二队，留意两个厂门有无堵车。'),
        HEAVY_REPORT, factory_orders(240,force=HEAVY_FORCE),
        extra_sites=(('NAWEAP','NADEPT'),)),
    'split4': Experiment('双基地同步出击', MINING_BUILDINGS,
        ('红、橙两家各有一座重工。','看两家能否各自组齐四辆车。',
         '两队先分开集结，再走同一座桥。','第二轮两家都能继续出车、上桥吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n两家第二轮都上桥后再看十秒即可退出。\n开局满两分半也可结束，无需存档。',
        split_orders(bridge_attack(60,160,force=MIXED_FORCE))),
    'rhino4': Experiment('犀牛自主出击', MINING_BUILDINGS, RHINO_STEPS, RHINO_REPORT,
        factory_setup(RHINO_ORDER)),
    'rhino4open': Experiment('犀牛选敌对照', MINING_BUILDINGS, RHINO_STEPS, RHINO_REPORT,
        factory_setup(RHINO_OPEN_ORDER)),
    'rhino5': Experiment('五辆犀牛循环出击', MINING_BUILDINGS,
        ('看第一队五辆犀牛能否一起出发。','首队接战后，北岸重工会再出车吗？',
         '留意第二、第三队能否接连上桥。','看有没有车留在厂门或转向中立油井。'),
        '保持上局速度，不建造、不调兵、不维修。\n第三队与盟军交火后即可退出。\n开局满五分钟也可结束，无需存档。',
        factory_setup(RHINO_LOOP_ORDER)),
    'split5': Experiment('双基地犀牛循环出击', MINING_BUILDINGS,
        ('红、橙两家每轮各出五辆犀牛。','看两队能否自己找到木桥并接战。',
         '留意桥面停下的车能否继续前进。','第二轮两家都能再出车、上桥吗？'),
        SPLIT_REPORT, split_orders(RHINO_LOOP_ORDER)),
    'split5guard': Experiment('双基地进攻 · 南岸增防', MINING_BUILDINGS,
        ('红、橙两家每轮仍各出五辆犀牛。','桥头两侧各增四辆灰熊，后方保留八辆。',
         '看前排灰熊能否掩护光棱塔守住首轮。','第二轮红、橙两队能否再上桥接战？'),
        SPLIT_REPORT, dict(split_orders(RHINO_LOOP_ORDER),bridge_guards=BRIDGE_TANKS)),
    'v3': Experiment('V3 单车攻坚', (*MINING_BUILDINGS,'NARADR'),
        ('北岸重工只接一单，生产一辆 V3。','看它驶出厂区后在哪儿停下。',
         '留意第一枚导弹飞向哪座建筑。','观察桥头碉堡和光棱塔的血量变化。'),
        '保持上局速度，不建造、不调兵、不维修。\n首次发射后再看十秒，V3 被毁也可退出。\n开局满一分钟即可停止，无需存档。',
        factory_setup(V3_ORDER)),
    'v3pair': Experiment('双 V3 同队攻坚', (*MINING_BUILDINGS,'NARADR'),
        ('北岸重工只接一单，生产两辆 V3。','两车会等齐出发，还是各自行动？',
         '留意两枚导弹是否打向同一座工事。','若工事被毁，看下一轮导弹飞向哪里。'),
        V3_PAIR_REPORT, factory_setup(V3_PAIR_ORDER)),
    'v3strict': Experiment('双 V3 选敌对照', (*MINING_BUILDINGS,'NARADR'),
        ('北岸重工仍只接一单，生产两辆 V3。','两车到齐后会主动驶离厂区吗？',
         '留意导弹是否打向同一座工事。','若工事被毁，看两车能否继续转火。'),
        V3_PAIR_REPORT, factory_setup(replace(V3_PAIR_ORDER,only_target_house_enemy=True))),
    'v3escort': Experiment('V3 与犀牛同队攻坚', (*MINING_BUILDINGS,'NARADR'),
        ('一座重工接一单，四辆车能否编成一队？','犀牛能否向桥头推进，V3 留在后方？',
         '留意导弹和炮火是否打向同一座工事。','看工事能否在回满血前再次受损。'),
        '保持上局速度，不建造、不调兵、不维修。\n桥头首次交火后再看十秒即可退出。\n四车全损或开局满一分钟也可停止。',
        factory_setup(V3_ESCORT_ORDER)),
    'v3follow': Experiment('犀牛先行，V3 分队跟进', (*MINING_BUILDINGS,'NARADR'),
        ('北岸同一座重工先接三辆犀牛的订单。','犀牛会等 V3，还是先向木桥推进？',
         '第一枚导弹落地时还剩几辆犀牛？','留意两队是否打向同一座工事。'),
        '保持上局速度，不建造、不调兵、不维修。\n首枚导弹落地后再看十秒即可退出。\n犀牛全损也先看 V3，开局满一分钟停止。',
        factory_setup(*V3_FOLLOW_ORDERS)),
    'kirov': Experiment('基洛夫单艇出击', (*MINING_BUILDINGS,'NATECH'),
        ('先看北岸重工能否造出一艘基洛夫。','出厂后，它会主动飞离基地吗？',
         '看它飞向哪座建筑，途中有无停留。','留意第一次投弹和目标建筑的损伤。'),
        KIROV_REPORT, factory_setup(KIROV_ORDER)),
    'kirovwp': Experiment('基洛夫先飞到北岸路点', (*MINING_BUILDINGS,'NATECH'),
        ('看飞艇升空后能否飞离重工。','留意它是否飞到木桥北端的路点 1。',
         '到点后，它会停下还是飞向盟军建筑？','观察首次投弹和目标建筑的损伤。'),
        KIROV_REPORT, factory_setup(KIROV_WP_ORDER)),
    'kirovopen': Experiment('基洛夫选敌对照', (*MINING_BUILDINGS,'NATECH'),
        ('飞艇仍先飞向木桥北端的路点 1。','看它是否又停在桥头上空。',
         '留意它先飞向盟军还是左侧油井。','若先轰炸油井，继续看它是否转向盟军。'),
        KIROV_OPEN_REPORT, factory_setup(replace(KIROV_WP_ORDER,only_target_house_enemy=False))),
    'kirovdirect': Experiment('基洛夫自主出击', (*MINING_BUILDINGS,'NATECH'),
        ('看飞艇升空后能否自行飞离重工。','这次不指定航线，留意它飞向哪里。',
         '目标是盟军建筑还是左侧的中立油井？','若先轰炸油井，继续看它是否转向盟军。'),
        KIROV_OPEN_REPORT, factory_setup(KIROV_DIRECT_ORDER)),
    'kirovloop': Experiment('基洛夫循环出击', (*MINING_BUILDINGS,'NATECH'),
        ('北岸重工每轮申请一艘基洛夫。','南桥头两侧各增四辆多功能步兵车。',
         '首艇被击落后，留意重工是否再出艇。','看第二艘能否自行离厂，飞向南岸。'),
        '保持上局速度，不建造、不调兵、不维修。\n第二艘被击落或投弹后再看五秒即可退出。\n战役结束或开局满四分钟也可停止。',
        dict(factory_setup(replace(KIROV_DIRECT_ORDER,period=360)),bridge_guards=BRIDGE_AA)),
    'kirov3': Experiment('基洛夫三艇编队', (*MINING_BUILDINGS,'NATECH'),
        ('北岸重工只接一单，同一队三艘飞艇。','看前两艘是否等待第三艘出厂。',
         '三艘到齐后，能否一起飞向南岸？','留意哪一侧先接战，有没有飞艇掉队。'),
        '保持上局速度，不建造、不调兵、不维修。\n三艘全被击落，或最后一艘接战十秒后退出。\n战役结束或开局满四分钟也可停止。',
        dict(factory_setup(KIROV_TRIO_ORDER),bridge_guards=BRIDGE_AA+FLANK_AA)),
    'kirov3loop': Experiment('基洛夫三艇循环出击', (*MINING_BUILDINGS,'NATECH'),
        ('南岸左侧增派两辆防空车，右侧三辆。','首队全灭后，等下一轮定时生产。',
         '看第二队能否造齐三艘，一同飞向南岸。','两翼防空能否挡住第二轮空袭？'),
        '保持上局速度，不建造、不调兵、不维修。\n第二队全灭或接战十秒后即可退出。\n战役结束或开局满两分钟也可停止。',
        kirov_trio_loop()),
    'kirovlab': Experiment('作战实验室与空袭', (*MINING_BUILDINGS,'NATECH'),
        ('开局先等十秒，观察北岸重工。','在南岸建造并放下一座盟军作战实验室。',
         '看苏军是否在放下后才开始造飞艇。','首队全灭后，继续等第二队三艘。'),
        '保持上局速度，只建实验室，不调兵。\n第二队全灭或接战十秒后即可退出。\n放下后满两分钟也可结束，无需存档。',
        kirov_trio_loop(needs_lab=True)),
    'shared': Experiment('犀牛与基洛夫共用重工', (*MINING_BUILDINGS,'NATECH'),
        ('北岸只有一座重工，两队同时下单。','看重工先造哪种，另一种会不会停产。',
         '五辆犀牛和三艘飞艇能否各自满编出击？','再看第二轮，两队能否再次造齐并接战。'),
        '沿用上局后半段的速度，无需建实验室。\n第二轮车队和飞艇都接战后即可退出。\n战役结束或开局满两分钟也可停止。',
        kirov_trio_loop(with_tanks=True)),
    'sharedguard': Experiment('灰熊掩护后排防空车', (*MINING_BUILDINGS,'NATECH'),
        ('每轮仍是五辆犀牛和三艘基洛夫。','八辆灰熊守桥口，防空车分散在后方。',
         '上局两轮地面战共损失 11 辆防空车。','第二轮空袭后，左翼还能保住几辆？'),
        '保持上局速度，不建造、不调兵、不维修。\n第二轮三艘飞艇全部被击落后即可退出。\n战役结束或开局满两分钟也可停止。',
        dict(kirov_trio_loop(with_tanks=True),bridge_guards=SCREENED_GUARDS)),
    'splitair': Experiment('双基地 · 地空协同', (*MINING_BUILDINGS,'NATECH'),
        ('红方先造三艘基洛夫，橙方稍后造犀牛。','留意两座重工能否同时生产。',
         '犀牛过桥交火时，飞艇是否也在接战？','看第二轮能否再次从地面和空中夹击。'),
        '保持上局速度，不建造、不调兵、不维修。\n第二轮车队和飞艇都接战后再看五秒。\n战役结束或开局满两分钟也可停止。',
        split_air_ground()),
    'mineguard': Experiment('矿车遇袭 · 重工驰援', MINING_BUILDINGS,
        ('一辆灰熊将从北岸蓝圈出发。','灰熊攻击矿车时，留意警报声。',
         '苏军重工会造出三辆犀牛吗？','护卫能赶上交火，保住矿车吗？'),
        '灰熊若先被击毁，继续观察重工。\n三辆犀牛到矿区后再看十秒即可退出。\n开局满两分钟也可结束，无需存档。',
        mine_raid(sentry=False,relief=True)),
    'minesentry': Experiment('矿区驻防 · 单车拦截', MINING_BUILDINGS,
        ('金框处已有一辆犀牛驻守。','灰熊仍从蓝圈出发，自动寻找矿车。',
         '犀牛能否及时拦截，保住两辆矿车？','战后看犀牛去向和矿车回厂情况。'),
        '保持上局速度，不用调兵。\n灰熊消失后再看十五秒即可退出。\n开局满一分钟也可结束，无需存档。',
        mine_raid(sentry=True,relief=False)),
    'minecombo': Experiment('矿区留守 · 过桥反扑', MINING_BUILDINGS,
        ('蓝圈出发的灰熊会自动袭矿。','看金框里的犀牛能否保住两辆矿车。',
         '矿车受击后，重工会新造几辆犀牛？','反攻队上桥时，矿区还有犀牛吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n苏军上桥后再看十秒即可退出。\n开局满两分钟或战役结束也可停止。',
        mine_raid(sentry=True,relief=True)),
    'minezero': Experiment('护矿反扑 · 第三辆犀牛', MINING_BUILDINGS,
        ('蓝圈出发的灰熊仍会自动袭矿。','上局重工只造了两辆犀牛。',
         '这次能造出第三辆，凑齐反攻队吗？','三辆新车上桥时，原驻军还在吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n苏军上桥后再看十秒即可退出。\n开局满两分钟或战役结束也可停止。',
        guarded_mine()),
    'mineshared': Experiment('进攻与护矿共用重工', MINING_BUILDINGS,
        ('常规进攻每轮请求五辆犀牛。','灰熊袭矿，矿车受击再请求三辆。',
         '两队能否分别凑齐、上桥接战？','反扑后，下一轮进攻还能继续吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n灰熊出发后旁观三十秒即可退出。\n战役提前结束也可停止，无需存档。',
        guarded_mine(RHINO_LOOP_ORDER)),
    'miners': Experiment('矿车连续补造', MINING_BUILDINGS,
        ('首批两辆矿车将自动销毁。','观察重工出车、采矿和回厂卸矿。',
         '新车卸矿后，手动击毁新车并撤回。'), '第二轮有没有出车、卸矿并再次出发？',
        dict(**mining(60),goals=replace(GOALS,focus=4))),
    'staggered': Experiment('矿车分批损失对照', MINING_BUILDINGS,
        ('先看北岸，第一辆矿车会自动销毁。','看重工是否补车，矿车能否恢复到两辆。',
         '另一辆初始矿车稍后也会自动销毁。','再看重工是否出车、新车是否卸矿。'),
        '全程旁观，不用开火或存档。\n两次损失后，重工分别补了几辆？\n第二辆初始矿车消失后再观察两分钟。',
        dict(**mining((60,360)),goals=replace(GOALS,focus=4))),
    'manual': Experiment('手动截矿 · 原生补车', MINING_BUILDINGS, MANUAL_STEPS,
        '两辆初始矿车都不会自爆。\n只观察原生补车，地图不请求组队。\n保留矿厂和重工，不要误打补造的新车。',
        dict(**mining(None),goals=replace(GOALS,focus=4))),
    'orders': Experiment('手动截矿 · 重工补车', MINING_BUILDINGS, MANUAL_STEPS,
        '每辆初始矿车被击毁时，申请补一辆。\n保留矿厂和重工，观察两次生产。\n补造的新车没有标签，第二次要打原车。',
        ORDER_SETTINGS),
    'unload': Experiment('补造矿车 · 回厂卸矿', MINING_BUILDINGS,
        ('用坦克击毁一辆初始矿车，立即撤回。','让新车先跑两趟，观察卸矿和再出发。',
         '确认能卸矿后，再轻伤这辆新车。','撤回南岸，看它还能否回厂卸矿。'),
        '不打矿厂，不堵入口，不拆重工。\n若未受伤就卡住，先别再开火。\n留出一分钟观察，再查看记录。',
        dict(ORDER_SETTINGS,miner_script=('58,15',))),
    'single': Experiment('无损失 · 单次补车请求', MINING_BUILDINGS,
        ('从盟军新战役开始，全程不开火。','保留两辆开局矿车，让它们采矿。',
         '地图定时请求一辆矿车。','旁观北岸重工两分钟，然后暂停。'),
        '只看重工实际开出几辆矿车。\n不用指挥部队，也不用存档。\n打掉第二辆原车会触发额外请求。',
        dict(ORDER_SETTINGS,miner_script=('58,15',),first_miner_order_delay=60)),
    'oil': Experiment('工程师占井', ('NAHAND',),
        ('开局保持部队原地待命。','看北侧兵营是否走出一名工程师。',
         '跟到左侧油井，观察归属变化。'), '工程师停在哪一步？油井是否变红？',
        dict(**oil_order(),goals=replace(GOALS,focus=21))),
    'intercept': Experiment('桥头防守 · 分批增援', ('NAHAND','NAWEAP'),
        ('蓝方自动过桥，拦截流程保持不变。','先看南桥头，第一辆犀牛从这里出现。',
         '再看右侧雪地，第二辆犀牛向左行进。'), '两处各出现一辆吗？光棱塔分别开火了吗？',
        bridge_alarm((180,19,((1,'HTNK'),)),(270,22,((1,'HTNK'),)))),
    'flank': Experiment('双基地联防 · 越线反扑', MINING_BUILDINGS,
        ('盟军灰熊会自动往返木桥。','首次越线，红方兵营请求三名动员兵。',
         '橙方重工能否响应，造齐四辆犀牛？','看犀牛是否过桥，向盟军电厂进攻。'),
        '保持上局速度，不建造、不调兵、不维修。\n灰熊上桥后旁观十五秒即可退出。\n没上桥时，开局满一分钟也可停止。',
        flank_setup()),
    'flankloop': Experiment('双基地联防 · 持续进攻', MINING_BUILDINGS,
        ('灰熊自动过桥，红方动员兵前往拦截。','橙方接报后派四辆犀牛袭击电厂。',
         '红方每批五辆犀牛，观察两队过桥。','看红方第二批能否出厂、过桥接战。'),
        FLANK_LOOP_REPORT,flank_setup(RHINO_LOOP_ORDER)),
    'bridgesentry': Experiment('北桥头 · 单车驻防', MINING_BUILDINGS,
        ('灰熊自动过桥，红方犀牛在北岸警戒。','看灰熊第一次北上时，犀牛能否迎击。',
         '灰熊若折返，犀牛会追到南岸吗？','交火后，观察犀牛是否留守北桥头。'),
        FRONT_REPORT,bridge_front(area_guard=True)),
    'flankguard': Experiment('桥头驻防 · 双基地联防', MINING_BUILDINGS,
        ('灰熊自动上桥，看驻军能否迎击。','越线后，红方是否派出三名动员兵？',
         '橙方四辆犀牛能否过桥袭击电厂？','看红方两批五车队能否通过桥口。'),
        FLANK_LOOP_REPORT,with_bridge_sentry(flank_setup(RHINO_LOOP_ORDER))),
    'bridgefeint': Experiment('桥面折返 · 追击与回防', MINING_BUILDINGS,
        ('灰熊自动上桥，计划在蓝点折返。','看红方犀牛是否出动迎击。',
         '灰熊南撤时，犀牛会追到哪里？','脱离交火后，犀牛会回北桥头吗？'),
        FEINT_REPORT,bridge_feint(area_guard=True)),
    'bridgehold': Experiment('桥面折返 · 普通警戒', MINING_BUILDINGS,
        ('灰熊沿上局路线，在桥面蓝点折返。','红方犀牛改用普通警戒（Guard）。',
         '灰熊南撤时，犀牛会追上桥吗？','看它会不会进入南岸工事的射程。'),
        FEINT_REPORT,bridge_feint(area_guard=False)),
    'bridgefront': Experiment('直冲北岸 · 普通警戒', MINING_BUILDINGS,
        ('灰熊自动过桥，直冲北岸蓝点。','红方犀牛保持普通警戒（Guard）。',
         '第一次北上，灰熊能否冲过桥头？','交火后，观察犀牛是否留守北岸。'),
        FRONT_REPORT,bridge_front(area_guard=False)),
    'bridgepair': Experiment('桥头驻军 · 战后佯攻', MINING_BUILDINGS,
        ('第一辆灰熊直冲北岸，考验驻军。','第二辆稍后出发，到桥面蓝点折返。',
         '看同一辆犀牛会不会追上桥。','若追击，观察它在哪里停下。'),
        '保持上局速度，不建造、不调兵、不维修。\n第二辆灰熊上桥后旁观十五秒即可退出。\n没等到第二辆，开局满一分钟也可停止。',
        bridge_pair()),
    'bridgepost': Experiment('北桥头 · 重工补防', MINING_BUILDINGS,
        ('开局没有驻军，两家照常采矿。','红方重工定时接到单车驻防请求。',
         '看新造的犀牛能否到金框处留守。','首车还在时，重工会再造犀牛吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n首辆犀牛出厂后再看二十秒即可退出。\n开局满一分钟也可停止，无需拆厂。',
        dict(**split_bases(guards=(BRIDGE_POST,)),points={**FIELD_POINTS,25:BRIDGE_SENTRY[1:]})),
    'bridgeloss': Experiment('北桥头 · 战损补位', MINING_BUILDINGS,
        ('三辆灰熊先后自动进攻北桥头。','原车还在时，红方重工应当不造犀牛。',
         '守军阵亡后，看重工是否只造一辆。','观察新车能否回到金框内留守。'),
        BRIDGE_LOSS_REPORT,bridge_loss()),
    'bridgestay': Experiment('北桥头 · 战后留守', MINING_BUILDINGS,
        ('三辆灰熊沿上局路线先后进攻。','原车阵亡后，红方请求一辆犀牛补位。',
         '看新车能否在金框处迎击灰熊。','清敌后，它会留守还是过桥攻击工事？'),
        BRIDGE_LOSS_REPORT,bridge_loss(BRIDGE_STAY)),
    'bridgewatch': Experiment('北桥头 · 新车迎击', MINING_BUILDINGS,
        ('开局桥头空岗，红方重工只接一单。','看犀牛能否先到金框内驻守。',
         '一辆灰熊稍后直冲北岸，观察交火。','清敌后，犀牛会留守还是上桥？'),
        '保持上局速度，不建造、不调兵、不维修。\n灰熊上桥后再看十五秒即可退出。\n开局满一分钟也可停止，无需拆厂。',
        dict(**split_bases(focus=98,guards=(BRIDGE_WATCH,)),**bridge_crossing(delay=225),
             points={**FIELD_POINTS,25:BRIDGE_SENTRY[1:]})),
    'bridgerelief': Experiment('北桥头 · 战损接防', MINING_BUILDINGS,
        ('金框内的犀牛开局已受损。','三辆灰熊依次直冲、佯攻、再直冲。',
         '原车阵亡后，重工是否只补一辆？','新车清敌后会留守，还是冲向南岸？'),
        BRIDGE_LOSS_REPORT,bridge_relief()),
    'bridgeshared': Experiment('北桥头 · 攻防共用重工', MINING_BUILDINGS,
        ('三辆灰熊依次出发，试探受损驻军。','红方重工每轮要造五辆犀牛进攻。',
         '原车阵亡后，补防车能及时到位吗？','两轮车队过桥时，谁还守着金框？'),
        '保持上局速度，不建造、不调兵、不维修。\n第三辆灰熊上桥后再看二十秒即可退出。\n战役提前结束或开局满一分钟也可停止。',
        bridge_relief(RHINO_LOOP_ORDER)),
    'bridgepriority': Experiment('北桥头 · 补防优先级对照', MINING_BUILDINGS,
        ('原驻军受损，三辆灰熊依次来袭。','红方重工仍要组建五车进攻队。',
         '补防车能赶在第三辆灰熊前到岗吗？','第二队上桥时，金框里还有守军吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n第二批五辆犀牛上桥后再看五秒即可退出。\n战役提前结束或开局满一分钟也可停止。',
        bridge_relief(RHINO_LOOP_ORDER,guard=BRIDGE_PRIORITY)),
    'bridgefirst': Experiment('北桥头 · 首辆犀牛归属', MINING_BUILDINGS,
        ('红方推迟了首批进攻的生产时间。','驻军阵亡时，首辆犀牛还在造吗？',
         '新车先去补防，还是加入进攻队？','第三辆灰熊能否冲过北桥头？'),
        BRIDGE_FIRST_REPORT,bridge_relief(BRIDGE_FIRST_ORDER,guard=BRIDGE_PRIORITY)),
    'bridgeequal': Experiment('北桥头 · 同级首车归属', MINING_BUILDINGS,
        ('红方进攻队和补防队的优先级都是 5。','驻军阵亡时，首辆犀牛还在造吗？',
         '首车会去守桥，还是加入进攻队？','补防车能赶上第三辆灰熊吗？'),
        BRIDGE_FIRST_REPORT,bridge_relief(BRIDGE_FIRST_ORDER)),
    'economy': Experiment('AI 经济与自主生产', MINING_BUILDINGS,
        ('工程师进入左侧油井，油井变红。','两辆矿车采矿，回到矿厂卸矿。',
         '首批车自动销毁后，新矿车能否卸矿？','重工能否先后造出至少两辆犀牛？',
         '犀牛能否离厂、过桥并攻击南岸？'),
        '无需指挥部队。若有异常，记下编号和位置。',
        # Allow the refinery and replacement miners to run before ordering tanks.
        dict(**oil_order(),goals=replace(GOALS,focus=1),
             **mining(360,assaults=(bridge_attack(1080,360),)))),
    'recovery': Experiment('补车、补防与切断生产', MINING_BUILDINGS,
        ('两轮损失后，矿车都能补回并卸矿吗？','犀牛出厂和过桥的间隔合适吗？',
         '矿车补到两辆后，会停止加造吗？','过桥时，北岸守军会主动迎击吗？',
         '全歼守军后，兵营会再派三人吗？','拆掉重工后，犀牛会停止生产吗？'),
        '首批矿车自动销毁。等新车卸矿、守军到位。\n过桥消灭守军和新矿车，保留兵营、矿厂。\n观察补车和补兵，最后再拆重工。',
        RECOVERY_SETTINGS),
    'restock': Experiment('矿车补造对照', MINING_BUILDINGS,
        ('首批矿车消失后，先出矿车还是犀牛？','补了几辆？能否卸矿后再出发？',
         '补足两辆后，会停止加造吗？','打掉这批新车后，能否再次补足两辆？'),
        '先旁观。若连出三辆犀牛仍无矿车，可退出。\n有新车就等它卸矿，再打掉这批矿车并撤回。\n保留重工和矿厂，无需再测守军。',
        dict(RECOVERY_SETTINGS,skip_min_defense=True)),
}


class ProvingGround(Campaign):
    number, variant = 1, 'lab'
    width, height, local = 64,56,(5,6,54,44)
    credits = 160
    deck = wood_bridge((46,67),(57,67))
    seed = 731
    case = 'base'
    skip_min_defense = False
    equipment = ()
    partner_sites = partner_miners = ()
    bridge_guards = ()
    points = FIELD_POINTS
    goals = GOALS
    defenses = (('NACNST',*points[6]),)
    neutral = (('CAOILD',*WELL),)
    base = (('GACNST',11,43),('GAPOWR',10,38),('GAREFN',18,43),
            ('GAPILE',17,38),('GAWEAP',25,43),('GAAIRC',34,43),('GAYARD',52,42),
            ('GAPOWR',21,40),('GAPOWR',37,38),('GAPOWR',40,43),*BRIDGE_GUARD)
    vehicles = (('CMIN',15,39),('FV',33,35),
                *(('MTNK',u,v) for u in (21,23,25,27) for v in (35,37)))
    infantry = (('ENGINEER',19,36),('SPY',20,36))
    deposits = ((34,20,5,False),(11,33,4,False))
    rebuild_order = ()
    production = AI

    @classmethod
    def command_for(cls, waypoint):
        return ORANGE if cls.partner_sites and waypoint==23 else RED

    def configure_enemy(self, country, data):
        super().configure_enemy(country,data)
        if self.partner_sites:
            data.update(Color='Orange' if country==ORANGE else 'DarkRed',
                        Allies=','.join(c+' House' for c in self.enemy_countries))

    def landscape(self):
        # The 2x2 shore tiles meet at (2a-1,2b-1). Straight banks at the bridge.
        def wet(a,b):
            u,v = uv((2*a-1,2*b-1),self.width)
            center = 26.75+max(-1,min(1,b-34))
            return u>=45 or abs(v-center)<2
        span = (self.width+self.height)//2+2
        self.stamp_water({p for p in box(0,0,span,span) if wet(*p)})
        for name,(_,u,v) in PADS.items():
            if name=='NAYARD':
                continue
            x,y,w,h = self.foundation(name,u,v)
            for p in box(x-1,y-1,w+2,h+2):
                self.set_tile(p,734)
        for u,v in ((7,15),(7,16),(8,16),(7,18),(8,19),(7,22),(8,22),
                    (39,15),(40,16),(41,16),(40,17),(40,31),(41,31),
                    (40,32),(39,32),(38,37),(39,38),(40,38),(41,40),
                    (7,46),(8,47),(9,47),(28,47),(29,47),(30,46)):
            self.trees[xy(u,v,self.width)] = 'TREE06'

    def place_objects(self):
        self.sections['General'] = 'CampaignMoneyDeltaEasy=0\nCampaignMoneyDeltaHard=0'
        if self.skip_min_defense:
            # Timed garrisons are not marked IsBaseDefense. Test the AI
            # prerequisite without changing the squad or the factory queue.
            self.sections['General'] += '\nUseMinDefenseRule=no'
        if self.scripted_miners:
            # Use the same native harvesting threshold across scripted order trials.
            self.sections['IQ'] = f'Harvester={self.production.iq+1}'
        super().place_objects()
        # Add the partner without changing the common ground or ore layout.
        for site in self.partner_sites:
            self.structure(ORANGE,*site,pave=False)
        for u,v in self.partner_miners:
            self.unit(ORANGE,'HARV',u,v,task='Harvest')
        for site in self.bridge_guards:
            self.unit(self.player,*site,task='Guard')

    @classmethod
    def validator(cls,m,spec):
        from .pipeline import standard_checks
        if cls.case=='kirovlab':
            require(not any(n=='GATECH' for _,_,n,_,_ in m.objects),'preplaced Allied lab')
        layout = standard_checks(m,cls)
        sec = sections(m)
        require(sec('General').get('CampaignMoneyDeltaEasy')==sec('General').get('CampaignMoneyDeltaHard')=='0',
                'difficulty changes trial funds')
        require(sec('General').get('UseMinDefenseRule')==('no' if cls.skip_min_defense else None)
                and 'MinimumAIDefensiveTeams' not in sec('General'),
                'wrong minimum defense rule for this exercise')
        require(sec('SpecialFlags').get('DestroyableBridges')=='no','bridge must survive the exercise')
        banks = {p for p in layout.flat if m.kind(p)=='shore'}
        require(m.wp[1] not in flood((layout.land|banks)-cls.deck.keys(),m.wp[3],diagonal=True),
                'land route bypasses the bridge')
        require(m.wp[1] in flood(layout.land-layout.occupied,m.wp[20]),'bridge approach is blocked')
        water = flood({p for p in layout.flat if m.kind(p)=='water'},m.wp[12])
        require(any(uv(p,m.w)[0]<6 for p in water),'missing river or blocked river mouth')
        bridge_sentry = cls.case in BRIDGE_SENTRY_CASES
        bridge_post = cls.case in BRIDGE_POST_CASES
        loss = cls.case in BRIDGE_LOSS_CASES
        watch = cls.case=='bridgewatch'
        if cls.alarm_lines or bridge_sentry or watch:
            south = flood(layout.land-layout.occupied-cls.deck.keys(),m.wp[3])
            require(m.wp[20] in south and all(m.wp[start] in south for _,start,_ in cls.waves),
                    'blocked south bank deployment')
        if cls.alarm_lines:
            require({cell(k) for k in sec('CellTags')}<=cls.deck.keys(),'alarm outside bridge')
            if cls.waves:
                x,y = m.wp[22]
                require(set(box(x-2,y-2,5,5))<=south-m.overlay.keys(),'blocked second tank deployment')
        allies = {(n,p) for k,h,n,p,_ in m.objects if k=='Structures' and h==cls.player+' House'}
        require(all((n,xy(u,v,m.w)) in allies for n,u,v in BRIDGE_GUARD) and
                sum(n=='GAPOWR' for n,p in allies)==4,'missing bridge defense or power')
        if cls.case=='kirovlab':
            buildings = {n for n,_ in allies}
            require({'GACNST','GAPILE','GAREFN','GAWEAP','GAAIRC'}<=buildings and
                    sec(cls.player+' House')['TechLevel']=='10',
                    'wrong starting tech for Allied lab trial')
            x,y = xy(*LAB_SITE,m.w)
            site = set(box(x-1,y-1,3,3))
            require(site<=layout.land-layout.occupied-m.overlay.keys() and
                    all(m.kind(p) in cls.foundation_surfaces for p in site),'blocked Allied lab site')
        for name,label in (('MTNK','tank'),('FV','air')):
            expected = {(xy(u,v,m.w),'256','Guard') for n,u,v in (*cls.vehicles,*cls.bridge_guards)
                        if n==name}
            guards = {(p,f[2],f[6]) for k,h,n,p,f in m.objects
                      if k=='Units' and h==cls.player+' House' and n==name}
            require(guards==expected,f'wrong Allied {label} defense')
        x,y = m.wp[19]
        require(set(box(x,y-1,5,3))<=layout.land-layout.occupied,'blocked south bridge exit')
        oil_points = (2,) if cls.case in KIROV_CASES + GROUND_ATTACK_CASES + FLANK_CASES else cls.oil_targets
        if oil_points:
            wells = {p for _,h,n,p,_ in m.objects if n=='CAOILD' and h==GRAY+' House'}
            require(all(m.wp[wp] in wells for wp in oil_points),'oil well must start neutral')
        # Check sites per owner. A correct total can conceal a swapped factory.
        objectives = tuple((n,*cls.points[wp]) for n,wp,_ in cls.goals.targets)
        setups = {RED+' House':((*cls.defenses,*objectives),cls.miners)}
        if cls.case in ('power','powercombo'):
            require(any(n=='NATECH' and h==RED+' House' for _,h,n,_,_ in m.objects),
                    'power trial needs a Soviet lab')
            require(all('Power' not in sec(n) and 'Prerequisite' not in sec(n)
                        for n,_,_ in setups[RED+' House'][0] if n in m.sec),
                    'unexpected power trial rule override')
            if cls.case=='power':
                require(not cls.waves and not sec('TeamTypes'),'unexpected combat orders')
            else:
                require(cls.defense_loss_times=={REACTOR:180,FACTORY:180} and
                        cls.rebuild_order==('NANRCT','NAWEAP'),'expected simultaneous loss and power first')
                require(not cls.waves and len(sec('TeamTypes'))==1 and
                        cls.production.assaults==(bridge_attack(60,180),),'expected one recurring Rhino order')
        if cls.partner_sites:
            setups[ORANGE+' House'] = (cls.partner_sites,cls.partner_miners)
            for country,color in ((RED,'DarkRed'),(ORANGE,'Orange')):
                house = sec(country+' House')
                require(house['Country']==country and house['Color']==color and
                        set(house['Allies'].split(','))==set(setups),'wrong trial alliance or color')
            require(sec(cls.player+' House')['Allies']==cls.player+' House','wrong player alliance')
        sentry = bridge_sentry or (cls.case in MINE_RAIDS and bool(cls.armor))
        station = xy(*BRIDGE_SENTRY[1:],m.w) if bridge_sentry or bridge_post else m.wp[4]
        for house,(sites,starts) in setups.items():
            expected = set()
            for name,u,v in sites:
                x,y = xy(u,v,m.w)
                w,h = FOUNDATIONS[name]
                expected.add((name,(x-(w-1)//2,y-(h-1)//2)))
            actual = {(n,p) for k,h,n,p,_ in m.objects if k=='Structures' and h==house}
            require(actual==expected,'wrong AI equipment for this exercise')
            if starts:
                # The bridge is also an overlay, but never counts as nearby ore.
                # Treat the sentry as a fixed obstruction when checking the mining route.
                post = {station} if sentry else set()
                north = flood(layout.land-cls.deck.keys()-post,m.wp[1])
                refinery, = [cells for n,_,cells,_,h in layout.objects if n=='NAREFN' and h==house]
                area = nearby(refinery,north,16)
                require(len(area & m.overlay.keys())>=20 and all(xy(*p,m.w) in area for p in starts),
                        'no short mining route on the north bank')
        miners = {(p,h,f[6]) for _,h,n,p,f in m.objects if n=='HARV'}
        require(miners=={(xy(*p,m.w),h,'Harvest') for h,(_,starts) in setups.items() for p in starts},
                'wrong starting miners')
        if cls.scripted_miners:
            require(sec('IQ').get('Harvester')==str(cls.production.iq+1)
                    and 'HarvestersPerRefinery' not in sec('General'),
                    'scripted miner requests must be isolated from native replacement')
        if cls.case=='manual' or cls.scripted_miners:
            require('AITriggerTypes' not in m.sec and 'AITriggerTypesEnable' not in m.sec,
                    'unexpected miner stock rule')
            if not cls.scripted_miners:
                require(all(f[7]=='None' for _,_,n,_,f in m.objects if n=='HARV'),
                        'unexpected manual miner tag')
        moves = layout.land-layout.occupied
        if cls.case in MINE_RAIDS or bridge_sentry:
            defenders = [f for k,h,n,_,f in m.objects
                         if k!='Structures' and n!='HARV' and (h in setups or n=='HTNK')]
            if sentry:
                x,y = station
                flags = ['0','0'] if bridge_sentry or cls.case in ('minezero','mineshared') else ['1','0']
                task = 'Guard' if cls.case in NORMAL_GUARD_CASES else 'Area Guard'
                # verify_factories checks the exact vehicle bound to the loss trigger.
                tag = defenders[0][7] if loss and defenders else 'None'
                health = BRIDGE_RELIEF_HEALTH if cls.case in BRIDGE_RELIEF_CASES else 256
                require(defenders==[[RED+' House','HTNK',str(health),str(x),str(y),'144',task,
                                     tag,'0','-1','0','-1',*flags]],
                        f'expected one {task.lower()} at {station} with recruitment '+','.join(flags))
            else:
                require(not defenders,'mine relief must come from the factory')
            if cls.mine_posts:
                require(len(sec('TeamTypes'))==2+len(cls.production.assaults) and 'CellTags' not in m.sec,
                        'expected the raider, mine relief and configured assaults only')
            else:
                require(all(f[7]=='None' for _,_,n,_,f in m.objects if n=='HARV'),
                        'unexpected miner tag in sentry trial')
                if cls.case not in FLANK_CASES and not loss:
                    teams = list(sec('TeamTypes').values())
                    require(len(teams)==(2 if cls.case=='bridgepair' else 1)
                            and all(sec(t)['House']==cls.player for t in teams) and 'CellTags' not in m.sec,
                            'only the Allied raiders may have teams in the sentry trial')
        if bridge_sentry or watch:
            # Leave a clear apron from the north turn to the full width of the bridge.
            x,y = m.wp[18]
            require(set(box(x-3,y-1,3,3))<=flood(moves-cls.deck.keys(),m.wp[1])-m.overlay.keys(),
                    'blocked north bridge entrance')
            if cls.case in BRIDGE_FEINT_CASES or cls.case=='bridgepair' or loss:
                require(m.wp[24] in cls.deck and m.wp[24] in flood(south | (moves & cls.deck.keys()),m.wp[3]),
                        'unreachable turn on the bridge')
            if cls.case in BRIDGE_FEINT_CASES:
                require(cls.approaches[20]==(3,24,3),'expected one retreat from the bridge')
            if cls.case in BRIDGE_FRONT_CASES or watch:
                require(24 not in m.wp and cls.approaches[20]==(3,1,3,1,3),
                        'expected two runs to the north bank')
            if watch:
                require(tuple(cls.reserve_orders())==((225,20,((1,'MTNK'),),(3,1,3,1,3)),)
                        and cls.reserve_target is None,'expected one delayed Allied crossing')
            if cls.case=='bridgepair' or loss:
                tank = ((1,'MTNK'),)
                runs = ((15,20,tank,(3,1,3,1,3)),(120,20,tank,(3,24,3)))
                if loss:
                    runs += ((225,20,tank,(3,1,3,1,3)),)
                require(tuple(cls.reserve_orders())==runs and cls.reserve_target is None,
                        'expected a straight run followed by a timed feint and configured follow-up')
        if cls.case in MINE_RAIDS:
            north = flood(moves-cls.deck.keys(),m.wp[1])
            clear = north-m.overlay.keys()
            for wp,radius in ((cls.reserve[1],2),(4,1)):
                x,y = m.wp[wp]
                site = set(box(x-radius,y-radius,2*radius+1,2*radius+1))
                if sentry and wp==4:
                    site.remove(m.wp[4])
                require(site<=clear,f'blocked mine defense waypoint {wp}')
            for name,(x,y),_,_,house in layout.objects:
                if name=='NAWEAP' and house in setups:
                    require((x+4,y+1) in clear,'blocked factory route to mine')
        # Reserve space for a full post before checking through traffic.
        for guard in cls.production.guards:
            x,y = m.wp[guard.rally]
            post = set(box(x-1,y-1,3,3))
            # The original guard vacates exactly one cell before its replacement is requested.
            vacant = moves | {station} if loss else moves
            require(post<=flood(vacant-cls.deck.keys(),m.wp[1])-m.overlay.keys(),
                    'garrison needs clear ground on the north bank')
            moves -= post
        if bridge_post:
            expected = BRIDGE_POST_CASES[cls.case]
            teams = list(sec('TeamTypes').values())
            raiders = 3 if loss else int(watch)
            order = BRIDGE_FIRST_ORDER if cls.case in BRIDGE_FIRST_CASES else RHINO_LOOP_ORDER
            attacks = (order,) if cls.case in BRIDGE_SHARED_CASES else ()
            require(cls.production.guards==(expected,) and m.wp[25]==station and cls.production.assaults==attacks
                    and len(teams)==1+raiders+len(attacks) and 'CellTags' not in m.sec,
                    'wrong north bridge post or attack orders')
            if attacks:
                require(sum(h==RED+' House' and n=='NAWEAP' for _,h,n,_,_ in m.objects)==1,
                        'bridge relief and assaults must share one red factory')
            if watch:
                require(all(f[7]=='None' for _,_,n,_,f in m.objects if n=='HARV'),
                        'unexpected miner tag in bridge watch')
            key, = [t for t in teams if sec(t)['House']==RED and sec(t)['Reinforce']=='yes']
            team = sec(key)
            require(team['House']==RED and team.get('Recruiter')=='no' and team.get('Prebuild')=='no'
                    and team.get('Group')==sec(team['TaskForce']).get('Group')=='-1',
                    'wrong bridge post recruitment')
            require(m.wp[19] in flood(moves,m.wp[1]),'bridge post blocks the crossing')
        if cls.production.miner_restock:
            require(all(sec(key).get('IsBaseDefense','no')=='no' for key in sec('TeamTypes').values()),
                    'unexpected base defense team in miner comparison')
        if cls.production.assaults or cls.case in FLANK_CASES or bridge_post:
            if cls.case=='mineshared':
                # The single preplaced sentry was checked above. Both orders use this same factory.
                require(cls.production.assaults==(RHINO_LOOP_ORDER,) and
                        sum(n=='NAWEAP' and h in setups for _,h,n,_,_ in m.objects)==1,
                    'expected one factory shared by mine relief and the five-tank loop')
            if sentry:
                trial = 'bridge sentry' if bridge_sentry else 'shared mine factory'
                for key in sec('TeamTypes').values():
                    team = sec(key)
                    if team['House'] in cls.enemy_countries:
                        require(team.get('Group')==sec(team['TaskForce']).get('Group')=='-1'
                                and team.get('Recruiter')=='no' and team.get('Prebuild')=='no',
                                f'wrong recruitment settings for {trial}')
            else:
                require(all(n=='HARV' for k,h,n,_,_ in m.objects if h in setups and k!='Structures'),
                        'only miners may be preplaced for the production trial')
            if cls.case in V3_CASES:
                expected_teams = 2 if cls.case=='v3follow' else 1
                require(not cls.waves and len(sec('TeamTypes'))==expected_teams and
                        sum(n=='NAWEAP' and h in setups for _,h,n,_,_ in m.objects)==1,
                        'wrong factory or team count in V3 trial')
                require(not {'V3','V3Launcher','V3ROCKET'} & m.sec.keys(),
                        'unexpected V3 rule override')
            if cls.case in KIROV_CASES:
                require(sec('ZEP').get('CanPassiveAquire')==sec('ZEP').get('OpportunityFire')=='yes',
                        'wrong Kirov attack settings')
            if cls.case in FLANK_CASES or any(unit!='ZEP' for order in cls.production.assaults for _,unit in order.force):
                require(m.wp[19] in flood(moves,m.wp[1]),
                        'blocked tank route to the south bank')
        if cls.case in FLANK_CASES:
            orders = () if cls.case=='flank' else (RHINO_LOOP_ORDER,)
            require(not cls.waves and cls.production.assaults==orders and len(sec('TeamTypes'))==3+len(orders),
                    'unexpected order in bridge response trial')
            north = flood(moves-cls.deck.keys(),m.wp[1])
            barracks, = [cells for n,_,cells,_,h in layout.objects if n=='NAHAND' and h==RED+' House']
            require(nearby(barracks,north,1) & north and m.wp[23] in north,
                    'blocked bridge response route')
            if bridge_sentry:
                # In bridgesentry the guard stopped on the first plank at (46,66).
                # Check each of the two remaining lanes independently.
                exits = {(x+4,y+1) for name,(x,y),_,_,h in layout.objects if name=='NAWEAP' and h in setups}
                for lane in (67,68):
                    route = (moves | {station}) - {p for p in cls.deck if p[1]!=lane}
                    require(exits | {m.wp[1],m.wp[23]} <= flood(route,m.wp[19]),
                            f'blocked bridge lane {lane} after interception')
        if cls.case in TANK_GROUPS or cls.case in GROUND_ATTACK_CASES + FLANK_CASES or bridge_post:
            clear = flood(moves-cls.deck.keys(),m.wp[1])-m.overlay.keys()
            for order in cls.production.assaults:
                if not order.via:
                    continue
                x,y = m.wp[order.lane]
                # Shift the second 5x5 area one cell away from the factory and ore.
                dx,dy = (-3,-1) if order.lane==23 else (-2,-2)
                require(set(box(x+dx,y+dy,5,5))<=clear,'tank team needs clear space at the north rally')
            # In heavy6 every tank left the 4x4 footprint past (x+4, y+1).
            for name,(x,y),_,_,house in layout.objects:
                if name=='NAWEAP' and house in setups:
                    require((x+4,y+1) in clear,f'blocked factory route to bridge at {(x,y)}')

    @classmethod
    def charts(cls,spec,m,preview,paths,times):
        yield '作战简报.png', field_chart(m,cls,preview)


def configure(case='base', extra=()):
    """Use an isolated class config for the common pipeline, never mutate the shared field."""
    plan = CASES[case]
    requested = set(plan.buildings).union(extra)
    unknown = requested.difference(PADS)
    if unknown:
        raise ValueError(f'unknown AI buildings: {sorted(unknown)}')
    for building,pad in plan.extra_sites:
        if pad in requested:
            raise ValueError(f'{case} uses the {pad} pad for {building}')
    partner = plan.settings.get('partner_sites',())
    for name in requested:
        if any(PADS[name][1:]==site[1:] for site in partner):
            raise ValueError(f'{case} uses the {name} pad for the second base')
    sites = tuple((n,n) for n in PADS if n in requested) + plan.extra_sites
    equipment = tuple(n for n,_ in sites) + tuple(n for n,_,_ in partner)
    # The normal victory target is the reactor. Its timed loss must leave the trial running.
    fixed = (REACTOR,) if REACTOR in plan.settings.get('defense_loss_times',{}) else ProvingGround.defenses
    settings = dict(case=case, equipment=equipment, **plan.settings,
                    defenses=(*fixed,*((n,*PADS[pad][1:]) for n,pad in sites)),
                    header=f'; Allied proving ground | {case} | {",".join(equipment) or "none"}\n\n')
    return type('ProvingGroundSetup',(ProvingGround,),settings)


def field_chart(m,cls,preview):
    """Print one setup sheet from the actual export, highlighting the occupied pads."""
    plan = CASES[cls.case]
    economy = cls.case=='economy'
    recovery = cls.case=='recovery'
    restock = cls.case=='restock'
    mine_raid_trial = cls.case in MINE_RAIDS
    flank = cls.case in FLANK_CASES
    bridge_sentry = cls.case in BRIDGE_SENTRY_CASES
    bridge_post = cls.case in BRIDGE_POST_CASES
    sentry = mine_raid_trial and bool(cls.armor)
    split = bool(cls.partner_sites)
    tempo = cls.case in ('tempo','tempo40')
    group = TANK_GROUPS.get(cls.case)
    kirov = cls.case in KIROV_CASES
    ground = cls.case in GROUND_ATTACK_CASES
    power_loss = REACTOR in cls.defense_loss_times
    watch_factory = FACTORY in cls.defense_loss_times or bool(cls.mine_posts) or kirov or ground or tempo or group is not None
    mark_miners = recovery or cls.scripted_miners or cls.case in ('staggered','manual')
    factory_trial = bool(cls.production.assaults) or mark_miners or mine_raid_trial
    show_equipment = factory_trial or power_loss
    w,h = preview.size
    x0,y0 = 36,108
    side = x0+w+38
    page = Image.new('RGB',(side+486,y0+h+88),INK)
    page.paste(preview,(x0,y0))
    draw = ImageDraw.Draw(page)
    muted,line = '#9bb6c7','#335464'

    def text(x,y,value,size,fill=WHITE,bold=False,anchor='lm'):
        draw.text((x,y),value,fill=fill,font=font(size,bold),anchor=anchor)

    def pos(p):
        x,y = pixels(m,p,12,True)
        return x0+x,y0+y

    def tag(x,y,value,bg):
        r = round(draw.textlength(value,font=font(14,True))/2)+5
        draw.rounded_rectangle((x-r,y-12,x+r,y+12),4,fill=bg)
        text(x,y,value,14,WHITE,True,'mm')

    red,blue = '#943537','#105687'
    text(x0,54,'通用试验场',39,WHITE,True)
    text(x0+224,60,'雪地    64 × 56     /     开局全图可见',18,muted)
    round_name = {'rebuild':'全程旁观 · 无需开火','tempo':'犀牛坦克 · 单车循环','tempo40':'首单 60 · 循环 40',
                  'power':'核电厂原址重建 · 无出兵订单',
                  'powercombo':'两厂同时自毁 · 犀牛订单继续',
                  'economy':'第二轮','recovery':'第三轮 · 六项合测','restock':'第四轮 · 犀牛订单不变',
                  'staggered':'原生补车 · 分批损失','manual':'手动截矿 · 原生补车',
                  'orders':'手动截矿 · 组队请求','unload':'手动截矿 · 回厂对照',
                  'rhino4':'四辆犀牛 · 南湾原选敌设置',
                  'rhino4open':'四辆犀牛 · 放宽选敌限制',
                  'rhino5':'每队五辆 · 允许重新招募',
                  'v3':'单座重工 · 一辆 V3 · 优先攻击防御建筑',
                  'v3pair':'单座重工 · 两辆 V3 · 同队出击',
                  'v3strict':'两辆 V3 · 启用选敌限制',
                  'v3escort':'三辆犀牛 + 一辆 V3 · 同队出击',
                  'v3follow':'三辆犀牛 + 一辆 V3 · 分队出击',
                  'split5':'红橙各五辆 · 共用一座桥',
                  'split5guard':'南岸桥头增派八辆灰熊',
                  'kirov':'单座重工 · 一次请求 · 一艘飞艇',
                  'kirovwp':'单艘飞艇 · 先移动再攻击',
                  'kirovopen':'保留路点 · 放宽目标限制',
                  'kirovdirect':'单艘飞艇 · 直接选敌',
                  'kirovloop':'单艇循环 · 南岸增派八辆防空车',
                  'kirov3':'三艘一队 · 盟军防空车 17 辆',
                  'kirov3loop':'每轮三艘 · 盟军防空车 22 辆',
                  'kirovlab':'实验室触发 · 每轮三艘',
                  'shared':'每轮 5 辆犀牛 + 3 艘基洛夫',
                  'sharedguard':'布防对照 · 仅调整站位',
                  'splitair':'红方 3 艘基洛夫 · 橙方 5 辆犀牛',
                  'mineguard':'自动袭矿 · 一次警报',
                  'minesentry':'自动袭矿 · 一辆犀牛驻防',
                  'minecombo':'一辆驻防 · 受击请求三辆犀牛',
                  'minezero':'驻军招募标志 1,0 → 0,0',
                  'mineshared':'常规进攻 5 辆 · 护矿反扑 3 辆',
                  'flank':'红方拦截 · 橙方袭电',
                  'flankloop':'红方每批 5 辆 · 橙方反扑 4 辆',
                  'bridgesentry':'单车警戒 · 无增援',
                  'flankguard':'驻军 1 辆 · 红方 5 辆 · 橙方 4 辆',
                  'bridgefeint':'单车警戒 · 只折返一次',
                  'bridgehold':'驻军任务 Guard · 只折返一次',
                  'bridgefront':'驻军任务 Guard · 首次过桥拦截',
                  'bridgepair':'同一辆犀牛 · 两次试探',
                  'bridgepost':'红方重工 · 每轮请求 1 辆犀牛',
                  'bridgeloss':'原车阵亡后请求补防 · 仅一次',
                  'bridgestay':'新车到位后就地警戒',
                  'bridgewatch':'重工单次驻防 · 一辆灰熊来袭',
                  'bridgerelief':'受损驻军 · 战损后补一辆',
                  'bridgeshared':'五车循环进攻 · 战损后补一辆',
                  'bridgepriority':'补防优先级 9 · 进攻优先级 5',
                  'bridgefirst':'进攻首单 60 → 130 · 补防优先级 9',
                  'bridgeequal':'进攻首单 130 · 补防优先级 9 → 5',
                  'single':'原车保留 · 定时请求'}.get(cls.case,'试验配置')
    if group:
        round_name = ('每家 ' if split else '') + group[0]
    text(page.width-36,57,round_name+'    /    '+cls.case.upper(),19,GOLD,True,'rm')
    draw.line((x0,88,page.width-36,88),fill=line,width=2)
    structures = {n:p for k,_,n,p,_ in m.objects if k=='Structures'}
    factories = [(h,p) for k,h,n,p,_ in m.objects if k=='Structures' and n=='NAWEAP']
    sides = {RED+' House':('红方',red), ORANGE+' House':('橙方','#a95005')}
    for name,(label,*site) in ({} if flank or bridge_sentry or bridge_post else PADS).items():
        x,y = pos(xy(*site,m.w))
        if name in structures:
            if watch_factory and name=='NAWEAP':
                for i,(owner,origin) in enumerate(factories,1):
                    x,y = pos(center(origin,name))
                    r = 27 if len(factories)==1 else 22
                    draw.ellipse((x-r,y-r,x+r,y+r),outline=INK,width=5)
                    draw.ellipse((x-r+1,y-r+1,x+r-1,y+r-1),outline=GOLD,width=3)
                    if split:
                        side_name,bg = sides[owner]
                        tag(x,y-(42 if owner==RED+' House' else 36),side_name+'重工',bg)
                    else:
                        tag(x,y-(42 if i==1 else 36),'观察重工' if len(factories)==1 else f'重工 {i}','#875616')
                continue
            if economy and name=='NAWEAP':
                label = '03/04 重工'
            if recovery:
                label = {'NAHAND':'05 兵营','NAWEAP':'06 重工'}.get(name,label)
            if restock and name=='NAWEAP':
                label = '01 重工'
            tag(x,y-(30 if name in ('NAFLAK','NALASR','TESLA') else 39),label,red)
        elif show_equipment:
            continue
        elif name=='NAYARD':
            draw.polygon([(x,y-33),(x+33,y),(x,y+33),(x-33,y)],outline=WHITE,width=2)
            text(x,y,label,14,WHITE,True,'mm')
        else:
            text(x,y,label,14,INK,True,'mm')
    for wp,label in ((6,'建造厂'),(7,'核电厂')):
        x,y = pos(m.wp[wp])
        if wp==7 and power_loss:
            draw.ellipse((x-27,y-27,x+27,y+27),outline=INK,width=5)
            draw.ellipse((x-26,y-26,x+26,y+26),outline=GOLD,width=3)
            tag(x,y-42,label,'#875616')
        else:
            tag(x,y-39,label,red)
    x,y = pos(m.wp[2])
    if ground or (kirov and not cls.production.assaults[0].only_target_house_enemy):
        draw.ellipse((x-13,y-13,x+13,y+13),outline=INK,width=5)
        draw.ellipse((x-12,y-12,x+12,y+12),outline=GOLD,width=3)
        tag(x-55,y,'中立油井','#815627')
    else:
        tag(x-48 if economy else x-37,y,'01 油井' if economy else '油井','#815627')
    if flank:
        sources = {(RED+' House','NAHAND'):'红方兵营',(ORANGE+' House','NAWEAP'):'橙方重工'}
        if cls.production.assaults:
            sources[RED+' House','NAWEAP'] = '红方重工'
        for kind,owner,name,p,_ in m.objects:
            if kind!='Structures':
                continue
            x,y = pos(center(p,name))
            if name=='GAPOWR':
                draw.ellipse((x-14,y-14,x+14,y+14),outline=INK,width=4)
                draw.ellipse((x-13,y-13,x+13,y+13),outline=GOLD,width=2)
            elif (owner,name) in sources:
                label,bg = sources[owner,name],sides[owner][1]
                draw.ellipse((x-21,y-21,x+21,y+21),outline=WHITE,width=5)
                draw.ellipse((x-20,y-20,x+20,y+20),outline=bg,width=3)
                if owner==RED+' House':
                    tag(x,132,label,bg)
                else:
                    draw.line((x+18,y+10,x+38,y+30,x+62,y+30),bg,2)
                    tag(x+91,y+30,label,bg)
        for key in sections(m)('CellTags'):
            x,y = pos(cell(key))
            draw.polygon(((x,y-6),(x+6,y),(x,y+6),(x-6,y)),outline=GOLD,width=2)
    if bridge_post:
        owner,origin = next((h,p) for h,p in factories if h==RED+' House')
        x,y = pos(center(origin,'NAWEAP'))
        draw.ellipse((x-23,y-23,x+23,y+23),outline=INK,width=5)
        draw.ellipse((x-22,y-22,x+22,y+22),outline=GOLD,width=3)
        tag(x,y-42,'① 红方重工',sides[owner][1])
        x,y = pos(m.wp[cls.production.guards[0].rally])
        draw.rectangle((x-9,y-9,x+9,y+9),outline=INK,width=5)
        draw.rectangle((x-8,y-8,x+8,y+8),outline=GOLD,width=3)
        draw.line((x+9,y,x+54,y),'#875616',2)
        tag(x+95,y,'② 驻防点','#875616')
    if bridge_sentry and not bridge_post:
        guard, = [p for _,h,n,p,_ in m.objects if h==RED+' House' and n=='HTNK']
        x,y = pos(guard)
        draw.rectangle((x-8,y-8,x+8,y+8),outline=INK,width=4)
        draw.rectangle((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
        draw.line((x+8,y,x+51,y),red,2)
        tag(x+82,y,'普通警戒' if cls.case in NORMAL_GUARD_CASES else '常驻犀牛',red)
        if cls.case=='bridgepair':
            turns = ((1,'① 直冲北岸',-1,33),(24,'② 桥面折返',-1,-5),(3,'撤回南岸',1,-10))
        elif cls.case in BRIDGE_FEINT_CASES:
            turns = ((24,'桥面折返',-1,-13),(3,'撤回南岸',1,-10))
        else:
            turns = ((1,'北岸折返',-1,29),(3,'南岸折返',1,-10))
        for wp,caption,sign,dy in turns:
            x,y = pos(m.wp[wp])
            draw.ellipse((x-5,y-5,x+5,y+5),blue,WHITE,2)
            draw.line((x+5*sign,y,x+34*sign,y+dy,x+62*sign,y+dy),blue,2)
            tag(x+94*sign,y+dy,caption,blue)
    if flank or bridge_sentry or cls.case=='bridgewatch':
        x,y = pos(m.wp[cls.reserve[1]])
        draw.ellipse((x-9,y-9,x+9,y+9),outline=blue,width=3)
        draw.line((x+7,y-7,x+28,y-28,x+52,y-28),blue,2)
        tag(x+82,y-28,'灰熊出发',blue)
    elif mine_raid_trial:
        x,y = pos(m.wp[cls.reserve[1]])
        draw.ellipse((x-10,y-10,x+10,y+10),outline=blue,width=3)
        draw.line((x-10,y,x-33,y,x-46,y-13),blue,2)
        tag(x-88,y-13,'灰熊出发',blue)
        for _,_,name,p,_ in m.objects:
            if name=='HARV':
                x,y = pos(p)
                draw.ellipse((x-10,y-10,x+10,y+10),outline=red,width=3)
        x,y = pos(m.wp[17])
        draw.line((x+10,y,x+40,y),red,2)
        tag(x+91,y,'矿车共用警报' if cls.mine_posts else '两辆矿车',red)
        x,y = pos(m.wp[4])
        draw.rectangle((x-8,y-8,x+8,y+8),outline=INK,width=4)
        draw.rectangle((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
        draw.line((x-8,y,x-36,y),'#875616',2)
        tag(x-70,y,'常驻犀牛' if sentry else '护卫集结','#875616')
    elif split and group:
        for order in cls.production.assaults:
            label,bg = sides[cls.command_for(order.lane)+' House']
            x,y = pos(m.wp[order.lane])
            sign = -1 if order.lane==1 else 1
            draw.ellipse((x-11,y-11,x+11,y+11),outline=INK,width=4)
            draw.ellipse((x-10,y-10,x+10,y+10),outline=bg,width=3)
            draw.line((x+8*sign,y+7,x+29*sign,322),bg,2)
            tag(x+55*sign,322,label+'集结',bg)
    elif kirov and cls.production.assaults[0].via:
        wp, = cls.production.assaults[0].via
        x,y = pos(m.wp[wp])
        fx,fy = pos(center(structures['NAWEAP'],'NAWEAP'))
        # Mark only the scripted leg. The engine chooses the attack target.
        for i in range(4,13,2):
            segment = [(fx+(x-fx)*t/15,fy+(y-fy)*t/15) for t in (i,i+1)]
            draw.line(segment,INK,5)
            draw.line(segment,GOLD,2)
        draw.ellipse((x-13,y-13,x+13,y+13),outline=INK,width=5)
        draw.ellipse((x-12,y-12,x+12,y+12),outline=GOLD,width=3)
        draw.line((x+13,y,x+36,y),'#875616',2)
        tag(x+78,y,f'北岸路点 {wp}','#875616')
    elif group:
        x,y = pos(m.wp[1])
        draw.ellipse((x-16,y-16,x+16,y+16),outline=INK,width=4)
        draw.ellipse((x-15,y-15,x+15,y+15),outline=GOLD,width=2)
        if len(factories)>1:
            draw.line((x+15,y,x+40,y),'#875616',2)
            tag(x+81,y,'北岸集结点','#875616')
        else:
            draw.line((x+11,y-11,x+30,y-32,x+40,y-32),'#875616',2)
            tag(x+81,y-32,'北岸集结点','#875616')
    if factory_trial and not watch_factory and not sentry and not flank:
        x,y = pos(m.wp[17])
        draw.line((x+9,y,x+18,y-11,x+30,y-11),red,2)
        tag(x+68,y-11,'02 矿车' if cls.case=='single' or not mark_miners else '01 / 03 矿车',red)
    if recovery:
        x,y = pos(m.wp[cls.production.guards[0].rally])
        draw.ellipse((x-7,y-7,x+7,y+7),red,WHITE,2)
        draw.line((x-7,y,x-30,y-14,x-47,y-14),red,2)
        tag(x-92,y-14,'04 守军集结',red)
    if cls.case not in BRIDGE_FEINT_CASES and cls.case!='bridgepair':
        x,y = pos(m.wp[98])
        active = 'CellTags' in m.sec
        draw.line((x-67,y,x-19,y),WHITE,2)
        bridge = '木桥 · 警戒' if active else {'economy':'05 木桥','recovery':'02 木桥'}.get(cls.case,'木桥')
        tag(x-96,y,bridge,red if active else '#76512c')
    if cls.case=='intercept':
        for (_,wp,_),label in zip(cls.waves,('1  桥头','2  雪地')):
            x,y = pos(m.wp[wp])
            draw.line((x,y,x+20,y-32,x+38,y-32),red,2)
            draw.ellipse((x-5,y-5,x+5,y+5),red,WHITE,2)
            tag(x+65,y-32,label,red)
    if cls.case=='kirovlab':
        x,y = pos(xy(*LAB_SITE,m.w))
        diamond = [(x,y-18),(x+18,y),(x,y+18),(x-18,y),(x,y-18)]
        draw.line(diamond,INK,5)
        draw.line(diamond,GOLD,3)
        draw.line((x,y-18,x,y-39),blue,2)
        tag(x,y-50,'建议放实验室',blue)
    elif cls.case in AIR_GROUND_CASES:
        if cls.case in ('sharedguard','splitair'):
            marked = cls.bridge_guards
            labels = ((20,32,-1,-32,'防空车后撤'),(30,30,1,-32,'灰熊守桥'))
        else:
            marked = SHARED_AA+SHARED_TANKS
            labels = ((21,33,-1,-32,'防空车 +6'),(31,31,1,-36,'灰熊每侧 +4'))
        for name,u,v in marked:
            x,y = pos(xy(u,v,m.w))
            if name=='FV':
                draw.ellipse((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
            else:
                draw.rectangle((x-6,y-6,x+6,y+6),outline=blue,width=2)
        for u,v,sign,dy,label in labels:
            x,y = pos(xy(u,v,m.w))
            draw.line((x+9*sign,y,x+35*sign,y+dy,x+55*sign,y+dy),blue,2)
            tag(x+98*sign,y+dy,label,blue)
    elif cls.bridge_guards:
        if cls.case=='kirov3loop':
            marked = TRIO_LOOP_AA
            labels = ((23,31,-1,-16,2),(33,31,1,-24,3))
        elif cls.case=='kirov3':
            marked = FLANK_AA
            labels = ((22,32,-1,-32,4),(33,33,1,0,4))
        else:
            marked = cls.bridge_guards
            right = (32,32) if kirov else (31,31)
            labels = ((26,32,-1,0,4),(*right,1,-24,4))
        caption = '增防' if cls.case in ('kirov3','kirov3loop') else ('防空车' if kirov else '灰熊')
        for _,u,v in marked:
            x,y = pos(xy(u,v,m.w))
            draw.ellipse((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
        for u,v,sign,dy,count in labels:
            x,y = pos(xy(u,v,m.w))
            draw.line((x+9*sign,y,x+35*sign,y+dy,x+54*sign,y+dy),blue,2)
            tag(x+96*sign,y+dy,f'{caption} × {count}',blue)
    elif cls.case in V3_CASES:
        for _,u,v in BRIDGE_GUARD:
            x,y = pos(xy(u,v,m.w))
            draw.ellipse((x-10,y-10,x+10,y+10),outline=INK,width=4)
            draw.ellipse((x-9,y-9,x+9,y+9),outline=GOLD,width=2)
    elif not bridge_sentry and cls.case!='bridgewatch':
        x,y = pos(xy(30,32,m.w))
        draw.line((x+11,y,x+25,y+14,x+42,y+14),blue,2)
        tag(x+85,y+14,'桥头防线',blue)
    for name,label in (('GACNST','建造厂'),('GAREFN','矿厂'),('GAWEAP','重工'),
                       ('GAAIRC','机场'),('GAYARD','船厂')):
        x,y = pos(structures[name])
        tag(x,y+53,label,blue)

    text(side,y0+17,'当前布置',18,BLUE,True)
    text(side,y0+67,plan.title,34,WHITE,True)
    added = ['重工 × 2' if n=='NAWEAP' and len(factories)==2 else PADS[n][0]
             for n in PADS if n in structures]
    if split:
        extra = [PADS[n][0] for n in PADS if n in structures and n not in MINING_BUILDINGS]
        if bridge_sentry:
            extra.append('驻防犀牛 × 1')
        added = ['建造厂','核电厂','兵营','重工','矿厂','武装采矿车 × 1']
        if extra:
            added.append('红方另加'+'、'.join(extra))
    text(side,y0+119,'每家配置' if split else '苏军加装',17,muted)
    for i in range(2):
        names = '、'.join(added[5*i:5*i+5])
        text(side+84,y0+119+i*26,names or ('无' if i==0 else ''),17,GOLD,True)
    draw.line((side,y0+175,page.width-36,y0+175),fill=line)
    step = min(55,168//max(1,len(plan.steps)-1))
    for i,msg in enumerate(plan.steps):
        y = y0+281+round((i-(len(plan.steps)-1)/2)*step)
        text(side,y,f'{i+1:02}',19,BLUE,True)
        text(side+47,y,msg,20)
    draw.rectangle((side,y0+389,page.width-36,y0+h),fill='#153447')
    note = {'base':'对照说明','rebuild':'从自毁开始计时','economy':'实测提示','recovery':'操作顺序 · 只需过桥一次',
            'restock':'操作顺序 · 只看北岸重工和矿厂'}.get(cls.case,'何时结束' if tempo else '观察结果')
    if group or kirov or ground or mine_raid_trial or flank or bridge_sentry or bridge_post or power_loss:
        note = '全程旁观'
    if cls.case=='kirovlab':
        note = '只需建一座作战实验室'
    rows = plan.report.splitlines()
    text(side+20,y0+(413 if len(rows)>1 else 427),note,17,BLUE,True)
    for i,row in enumerate(rows):
        y = y0+475+round((i-(len(rows)-1)/2)*29)
        text(side+20,y,row,18 if len(rows)>1 else 19,GOLD if len(rows)>1 and i==len(rows)-1 else WHITE,True)
    sec = sections(m)
    balances = [(cls.player,'盟军',BLUE),(RED,'红方' if split else '苏军','#ff9489')]
    if split:
        balances.append((ORANGE,'橙方','#ffb758'))
    for i,(country,label,color) in enumerate(balances):
        funds = 100*int(sec(country+' House')['Credits'])
        text(x0+205*i,y0+h+41,f'{label}    {funds:,}',20,color,True)
    if not split:
        text(x0+414,y0+h+41,'从盟军新战役开始' if show_equipment else '灰色空位供测试加装',16,muted)
    footer = '每轮请求一辆犀牛，全部由北岸重工生产。' if tempo else '测试结束可直接退出，或摧毁右上方核电厂。'
    if cls.case=='powercombo':
        footer = '只数从新重工开出的犀牛，忽略桥上的旧车和采矿车。'
    elif cls.case=='power':
        footer = '核电厂自毁后试验继续。请保留左上方的苏军建造厂。'
    elif cls.case in BRIDGE_SHARED_CASES:
        footer = '金圈是共用的红方重工。金框内的驻军单独计数。'
    elif cls.case=='bridgerelief':
        footer = '金框是驻点，金圈是红方重工。开局补造的矿车另计。'
    elif cls.case=='bridgewatch':
        footer = '金框是驻点。灰熊按计时出发，观察双方抵达的先后。'
    elif cls.case=='bridgestay':
        footer = '金框标出原驻点。本轮只去掉新车的主动选敌指令。'
    elif cls.case=='bridgeloss':
        footer = '金框为原驻点。只看红方重工新造的犀牛，矿车另计。'
    elif bridge_post:
        footer = '金圈标出红方重工。只看犀牛，开局补造的矿车不计入驻军。'
    elif bridge_sentry and flank:
        footer = '金框标出驻军，金圈标出电厂。观察车队能否绕过驻军。'
    elif cls.case=='bridgepair':
        footer = '金框标出原驻点。两辆灰熊从同一处定时出发，桥上无警报。'
    elif cls.case in BRIDGE_FEINT_CASES:
        footer = '金框标出犀牛原驻点。灰熊只跑一趟，桥上没有警报。'
    elif bridge_sentry:
        footer = '金框标出红方驻军。桥上没有警报，两家均无进攻订单。'
    elif cls.case=='flankloop':
        footer = '金圈标出盟军电厂。红方循环进攻，橙方只接报一次。'
    elif flank:
        footer = '金圈标出盟军电厂。两家苏军均无定时进攻。'
    elif cls.case=='mineshared':
        footer = '金框内的犀牛仍独立守矿。两队均向北岸重工要车。'
    elif cls.case=='minezero':
        footer = '只改金框内犀牛的招募标志。受击仍请求三辆犀牛。'
    elif cls.case=='minecombo':
        footer = '金框也是反攻队集结点。两辆矿车共用一次警报。'
    elif sentry:
        footer = '本轮关闭遇袭警报和重工增援，保留正常采矿与补车。'
    elif mine_raid_trial:
        footer = '只有灰熊定时出现。苏军护卫由矿车遇袭触发。'
    elif cls.case=='splitair':
        footer = '首单计时  ·  飞艇 60，犀牛 200。循环间隔均为 900。'
    elif cls.case=='sharedguard':
        footer = '灰熊 16 辆。防空车左翼 16 辆、右翼 11 辆、基地 1 辆。'
    elif cls.case=='shared':
        footer = '盟军共 16 辆灰熊、28 辆防空车。两队首单 60，循环 900。'
    elif cls.case=='v3strict':
        footer = '南岸金圈标出四座工事。两车留在北岸也能远程攻击。'
    elif cls.case=='v3pair':
        footer = '金圈标出四座工事。观察受损工事能否在下轮前回满血。'
    elif cls.case=='v3follow':
        footer = '金圈标出四座工事。犀牛和 V3 各自选择目标。'
    elif cls.case=='v3escort':
        footer = '南岸金圈标出四座工事。比较犀牛与 V3 的选敌。'
    elif cls.case=='v3':
        footer = '南岸金圈标出四座防御建筑。V3 自行选择目标。'
    elif split and ground:
        footer = '从盟军新战役开始。两队自行选敌，不指定路线。'
    elif cls.case=='rhino5':
        footer = '首单 60，循环 360。不指定路线，由车队自行选敌。'
    elif ground:
        footer = '只下单一次，不指定行军路线，由小队自行选敌。'
    elif cls.case=='kirovdirect':
        footer = '保留上局的选敌设置，取消先飞往桥头的指令。'
    elif cls.case=='kirovloop':
        footer = '首单 60，循环 360。飞艇自行选敌，无指定航线。'
    elif cls.case=='kirov3':
        footer = '保留原有九辆防空车，金圈标出两翼新增的八辆。'
    elif cls.case=='kirov3loop':
        footer = '首单 60，循环 900。金圈标出新增的五辆防空车。'
    elif cls.case=='kirovlab':
        footer = '南岸金框为建议位置。保留上局的 22 辆防空车。'
    elif cls.case=='kirovopen':
        footer = '虚线只表示第一段移动，之后由飞艇自行选敌。'
    elif cls.case=='kirovwp':
        footer = '虚线标出新增的移动指令，实际航线以游戏为准。'
    elif kirov:
        footer = '苏军已具备生产条件，盟军无需建造实验室。'
    elif split:
        footer = '从盟军新战役开始。每轮红、橙各出一队。'
    elif group and len(factories)>1:
        footer = '两厂同属一方，每轮只请求一支六车小队。'
    elif group:
        footer = f'每轮向同一座重工请求一队{group[1]}。'
    text(side,y0+h+41,footer,17,muted)
    return page
