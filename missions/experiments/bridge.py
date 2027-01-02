"""通用试验场 · 桥头拦截与联防"""

from missions.production import Assault
from missions.mechanics.defense import PerimeterPatrol
from missions.experiments.common import (
    Experiment, BRIDGE_SENTRY, BRIDGE_TANKS, FIELD_POINTS, MINING_BUILDINGS, RHINO_LOOP_ORDER, split_bases,
    bridge_crossing, bridge_alarm,
)


RELAY_DELAYS = {'flankrelay':660,'flankearly':15}
FLANK_CASES = ('flank','flankloop','flankguard','flankrelief','flankrally',*RELAY_DELAYS)
# Use different forces and scripts to identify which orange order actually ran.
# Cross either before the window (60) or between the first raid (420) and its repeat (780).
ORANGE_RAID = Assault('Orange miners raid',23,420,360,((3,'HTNK'),),target=3,limit=1,
                      only_target_house_enemy=False,handoff_on_breach=1)
BRIDGE_FEINT_CASES = ('bridgefeint','bridgehold')
BRIDGE_FRONT_CASES = ('bridgesentry','bridgefront')
# In flankguard the sentry had acquired the undamaged tank at XY (51,68).
FEINT_POINTS = {**FIELD_POINTS,24:(23,27)}
FEINT_ROUTE = (3,24,3)
FRONT_FOOTER = '金框标出红方驻军。桥上没有警报，两家均无进攻订单。'
FEINT_FOOTER = '金框标出犀牛原驻点。灰熊只跑一趟，桥上没有警报。'
FRONT_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                '灰熊首次上桥后旁观十五秒即可退出。\n没上桥时，开局满一分钟也可停止。')
FEINT_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                '灰熊上桥后旁观十五秒即可退出。\n没上桥时，开局满一分钟也可停止。')
FLANK_LOOP_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                     '从灰熊上桥起旁观三十秒即可退出。\n战役提前结束或开局满一分钟也可停止。')


def flank_setup(*orders,delay=15):
    """Keep the crossing and Orange response independent of Red's regular orders."""
    return dict(**split_bases(*orders,focus=98),**bridge_alarm(delay=delay),
                flank_responses={1:(23,9)},flank_only_target_house_enemy=False)


def relay_setup(case):
    return dict(flank_setup(ORANGE_RAID,delay=RELAY_DELAYS[case]),bridge_guards=BRIDGE_TANKS)


def relief_setup():
    """One crossing tests the two road crews and the opposite house's siege team."""
    plan = flank_setup()
    plan['partner_sites'] += (('NARADR',14,18),)
    plan.update(points={**FIELD_POINTS,24:(22,14),25:(20,19),26:(20,23),
                        27:(18,22),28:(23,21),29:(23,18)},
                intercepts={1:(((4,'HTNK'),),False)},intercept_routes={1:(25,26)},
                intercept_staging={1:(24,130)},
                perimeter_patrols={1:PerimeterPatrol(180,((3,'HTNK'),),(27,28,29))},
                flank_forces={1:((2,'V3'),(2,'HTNK'))},flank_clear_defenses=frozenset({1}))
    return plan


def with_bridge_sentry(setup,*,area_guard=True):
    """Add the same independent guard without changing any team or trigger."""
    return dict(setup,armor=(BRIDGE_SENTRY,),armor_recruitment={BRIDGE_SENTRY:(0,0)},
                armor_on_guard=() if area_guard else (BRIDGE_SENTRY,))


def flank_rally():
    """Use the bridgefront sentry and jointpush assembly cell on the original relief clock."""
    plan = with_bridge_sentry(relief_setup(),area_guard=False)
    # Keep 24 for the first intercept post. Neither defense team uses the deck.
    return dict(plan,points={**plan['points'],30:(23,26)},flank_assembly={1:30},trial_end=900)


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


BRIDGE = {
    'flankrelay': Experiment('越线后持续反扑', MINING_BUILDINGS,
        ('橙方先派三辆犀牛袭击矿车。','盟军灰熊自动过桥，红方步兵拦截。',
         '橙方改派四辆犀牛袭击电厂。','看后续批次是否继续出四辆犀牛。'),
        '不建造、不调兵、不维修。\n越线后第二批四车接战，再看十秒。\n战役结束或开局满四分钟也可退出。',
        relay_setup('flankrelay'),
        subtitle='橙方三车袭矿转四车袭电',
        footer='灰熊自动越线。金圈标出电厂，留意橙方重工。'),
    'flankearly': Experiment('提前越线 · 持续反扑', MINING_BUILDINGS,
        ('盟军灰熊开局自动过桥。','红方步兵拦截，橙方派四辆犀牛袭电。',
         '看橙方能否跳过原定的三车袭矿。','第二批能否仍派四辆犀牛上桥？'),
        '保持上局速度，不建造、不调兵、不维修。\n第二批四车接战后，再看十秒。\n战役结束或开局满两分钟也可退出。',
        relay_setup('flankearly'),
        subtitle='首批袭矿前越线 · 橙方连续袭电',
        footer='只提前灰熊出发时间。金圈标出电厂，全程旁观即可。'),
    'flank': Experiment('双基地联防 · 越线反扑', MINING_BUILDINGS,
        ('盟军灰熊会自动往返木桥。','首次越线，红方兵营请求三名动员兵。',
         '橙方重工能否响应，造齐四辆犀牛？','看犀牛是否过桥，向盟军电厂进攻。'),
        '保持上局速度，不建造、不调兵、不维修。\n灰熊上桥后旁观十五秒即可退出。\n没上桥时，开局满一分钟也可停止。',
        flank_setup(),
        subtitle='红方拦截 · 橙方袭电',
        footer='金圈标出盟军电厂。两家苏军均无定时进攻。'),
    'flankrelief': Experiment('双队协防与对岸反扑', MINING_BUILDINGS,
        ('灰熊自动过桥，触发两家苏军响应。','红方四辆犀牛先警戒一次，再往返巡逻。',
         '第二队三辆犀牛沿侧翼巡逻。','橙方双 V3 配两辆犀牛，先攻防线再袭电。'),
        '保持原速度，不建造、不调兵。\n开局两分钟即可退出。战役结束或报错也可停。',
        relief_setup(),subtitle='红方分路协防 · 橙方反扑',
        footer='金圈标出盟军电厂。红方只派两队，橙方只接一单。'),
    'flankrally': Experiment('桥头首防与反扑护航', MINING_BUILDINGS,
        ('灰熊自动上桥，驻守犀牛就地迎击。','看越线后两家重工能否同时响应。',
         '橙方两辆犀牛在桥上等两辆 V3。','四车合流后，观察护航和工事战损。'),
        '保持原速旁观，不调兵、不建造、不维修。\n自动结算后退出。报错、持续卡顿或满三分钟也可停。',
        flank_rally(),subtitle='红方守桥 · 橙方集合反扑',
        footer='金框是开局驻军，蓝圈是反扑集合点。观察出击时桥面是否畅通。'),
    'flankloop': Experiment('双基地联防 · 持续进攻', MINING_BUILDINGS,
        ('灰熊自动过桥，红方动员兵前往拦截。','橙方接报后派四辆犀牛袭击电厂。',
         '红方每批五辆犀牛，观察两队过桥。','看红方第二批能否出厂、过桥接战。'),
        FLANK_LOOP_REPORT,flank_setup(RHINO_LOOP_ORDER),
        subtitle='红方每批 5 辆 · 橙方反扑 4 辆',
        footer='金圈标出盟军电厂。红方循环进攻，橙方只接报一次。'),
    'bridgesentry': Experiment('北桥头 · 单车驻防', MINING_BUILDINGS,
        ('灰熊自动过桥，红方犀牛在北岸警戒。','看灰熊第一次北上时，犀牛能否迎击。',
         '灰熊若折返，犀牛会追到南岸吗？','交火后，观察犀牛是否留守北桥头。'),
        FRONT_REPORT,bridge_front(area_guard=True),
        subtitle='单车警戒 · 无增援',
        footer=FRONT_FOOTER),
    'flankguard': Experiment('桥头驻防 · 双基地联防', MINING_BUILDINGS,
        ('灰熊自动上桥，看驻军能否迎击。','越线后，红方是否派出三名动员兵？',
         '橙方四辆犀牛能否过桥袭击电厂？','看红方两批五车队能否通过桥口。'),
        FLANK_LOOP_REPORT,with_bridge_sentry(flank_setup(RHINO_LOOP_ORDER)),
        subtitle='驻军 1 辆 · 红方 5 辆 · 橙方 4 辆',
        footer='金框标出驻军，金圈标出电厂。观察车队能否绕过驻军。'),
    'bridgefeint': Experiment('桥面折返 · 追击与回防', MINING_BUILDINGS,
        ('灰熊自动上桥，计划在蓝点折返。','看红方犀牛是否出动迎击。',
         '灰熊南撤时，犀牛会追到哪里？','脱离交火后，犀牛会回北桥头吗？'),
        FEINT_REPORT,bridge_feint(area_guard=True),
        subtitle='单车警戒 · 只折返一次',
        footer=FEINT_FOOTER),
    'bridgehold': Experiment('桥面折返 · 普通警戒', MINING_BUILDINGS,
        ('灰熊沿上局路线，在桥面蓝点折返。','红方犀牛改用普通警戒（Guard）。',
         '灰熊南撤时，犀牛会追上桥吗？','看它会不会进入南岸工事的射程。'),
        FEINT_REPORT,bridge_feint(area_guard=False),
        subtitle='驻军任务 Guard · 只折返一次',
        footer=FEINT_FOOTER),
    'bridgefront': Experiment('直冲北岸 · 普通警戒', MINING_BUILDINGS,
        ('灰熊自动过桥，直冲北岸蓝点。','红方犀牛保持普通警戒（Guard）。',
         '第一次北上，灰熊能否冲过桥头？','交火后，观察犀牛是否留守北岸。'),
        FRONT_REPORT,bridge_front(area_guard=False),
        subtitle='驻军任务 Guard · 首次过桥拦截',
        footer=FRONT_FOOTER),
    'bridgepair': Experiment('桥头驻军 · 战后佯攻', MINING_BUILDINGS,
        ('第一辆灰熊直冲北岸，考验驻军。','第二辆稍后出发，到桥面蓝点折返。',
         '看同一辆犀牛会不会追上桥。','若追击，观察它在哪里停下。'),
        '保持上局速度，不建造、不调兵、不维修。\n第二辆灰熊上桥后旁观十五秒即可退出。\n没等到第二辆，开局满一分钟也可停止。',
        bridge_pair(),
        subtitle='同一辆犀牛 · 两次试探',
        footer='金框标出原驻点。两辆灰熊从同一处定时出发，桥上无警报。'),
}
