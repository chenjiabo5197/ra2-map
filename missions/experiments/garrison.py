"""通用试验场 · 驻防与补位"""

from dataclasses import replace

from missions.production import Garrison
from missions.mechanics.defense import PerimeterPatrol
from missions.experiments.common import (
    Experiment, AI, BRIDGE_SENTRY, CROSSING, FIELD_POINTS, MINERS, MINE_RALLY, MINING_BUILDINGS,
    RHINO_LOOP_ORDER, split_bases, bridge_crossing,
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
BRIDGE_SHARED_CASES = ('bridgeshared','bridgepriority','bridgelock',*BRIDGE_FIRST_CASES)
BRIDGE_RELIEF_CASES = ('bridgerelief',*BRIDGE_SHARED_CASES)
BRIDGE_LOSS_CASES = {'bridgeloss':BRIDGE_LOSS,'bridgestay':BRIDGE_STAY,
                     'bridgerelief':BRIDGE_STAY,'bridgeshared':BRIDGE_STAY,
                     'bridgepriority':BRIDGE_PRIORITY,'bridgelock':BRIDGE_PRIORITY,
                     'bridgefirst':BRIDGE_PRIORITY,'bridgeequal':BRIDGE_STAY}
BRIDGE_POST_CASES = {'bridgepost':BRIDGE_POST,'bridgewatch':BRIDGE_WATCH,**BRIDGE_LOSS_CASES}
# Start around frame 1950 so the sentry loss (~2230) falls during the first build (~540 frames).
BRIDGE_FIRST_ORDER = replace(RHINO_LOOP_ORDER,first=130)
BRIDGE_LOCK_ORDER = replace(RHINO_LOOP_ORDER,recruitable=False)
BRIDGE_FIRST_REPORT = ('保持上局速度，不建造、不调兵、不维修。\n'
                       '首批五辆犀牛上桥后再看五秒即可退出。\n战役提前结束或开局满一分钟也可停止。')
BRIDGE_SENTRY_CASES = (*BRIDGE_FRONT_CASES,*BRIDGE_FEINT_CASES,'flankguard','flankrally','bridgepair',*BRIDGE_LOSS_CASES)
NORMAL_GUARD_CASES = ('bridgehold','bridgefront','bridgepair','flankrally',*BRIDGE_LOSS_CASES)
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

# Keep the eight original Allied tanks at home. Independent, simultaneous arrivals
# give each attacking tank a distinct start and team to follow in the replay.
# Preserve waypoint 5, which keeps a free cell in the southern ore field.
RAID_STARTS = {20:(29,36),21:(31,36),22:(33,36),23:(35,36),
               0:(29,38),10:(31,38),14:(33,38),15:(35,38)}
FORT_FRONT = {20:(29,36),21:(31,36),22:(33,36),23:(35,36),0:(37,36),10:(39,36)}
FORT_PRISMS = {11:(29,38),13:(31,38),14:(33,38),15:(35,38)}
FORT_ATTACK = replace(RHINO_LOOP_ORDER,force=((6,'HTNK'),),period=240)
FORT_GUARD = replace(BRIDGE_WATCH,name='Inner guard',rally=9,force=((2,'HTNK'),),once_at=10,priority=9)
# Keep both phases of a raid 12 timer units apart, including the delayed third raid.
FORT_RAID_STARTS = {'guardthree':(60,150,240), 'guardlate':(60,150,335), 'guardlimit':(60,150,240)}
FORT_TURNS = {'guardfeint':FEINT_POINTS[24], **dict.fromkeys(('guarddeep','guardopen',*FORT_RAID_STARTS),(21,25))}
FORT_CASES = ('guardfort','guardcoil',*FORT_TURNS)
FORWARD_COIL = (('TESLA',23,22),)
FORT_BUILDINGS = (*MINING_BUILDINGS,'NARADR','NAFLAK','NALASR','TESLA')
FORT_REPORT = ('全程不用调兵、建造或维修。\n盟军坦克首次上桥后再看 45 秒即可。\n'
               '开局满 1 分钟或战役结束也可退出。')
FRONT_POSTS = {25:BRIDGE_SENTRY,24:('HTNK',18,23)}
# Preserve the unit order across the two starts. Only the two outer rear positions move.
MINE_ARMOR = (*FRONT_POSTS.values(),('HTNK',28,16),('HTNK',21,18),('HTNK',*MINE_RALLY))
BASE_ARMOR = {
    'guard8': (*FRONT_POSTS.values(),('HTNK',19,19),('HTNK',21,18),('HTNK',18,17)),
    'guard8mine': MINE_ARMOR,
    **dict.fromkeys(FORT_CASES,MINE_ARMOR),
}


def base_defense(case):
    guards = tuple(replace(BRIDGE_PRIORITY,name=f'Bridge post {wp}',rally=wp,on_loss=site)
                   for wp,site in FRONT_POSTS.items())
    fortified = case in FORT_CASES
    front = FORT_FRONT if fortified else RAID_STARTS
    prisms = FORT_PRISMS if fortified else {}
    points = {**FIELD_POINTS,**front,**prisms,**{wp:s[1:] for wp,s in FRONT_POSTS.items()}}
    if fortified:
        points[FORT_GUARD.rally] = (20,19)
        guards += (FORT_GUARD,)
    raids = tuple((60,wp,((1,unit),),()) for unit,starts in (('MTNK',front),('SREF',prisms))
                  for wp in starts)
    if case in FORT_TURNS:
        # 24/25 belong to the sentries. Only movement scripts use the new waypoints.
        points.update({26:FORT_TURNS[case],27:(24,26)})
        raids = tuple((t,wp,force,(3,26,3)) if wp in (20,21) else (t+12,wp,force,(27,))
                      for t in FORT_RAID_STARTS.get(case,(60,)) for _,wp,force,_ in raids)
    return dict(points=points,miners=MINERS,
                production=replace(AI,credits=500,guards=guards,assaults=(FORT_ATTACK,) if fortified else ()),
                armor=BASE_ARMOR[case],armor_on_guard=tuple(FRONT_POSTS.values()),
                armor_recruitment={site:(0,0) for site in BASE_ARMOR[case]},
                reserve=raids[0][:3],approaches={20:raids[0][3]},extra_reserves=raids[1:],
                reserve_target=3 if case in FORT_TURNS else 1,
                alarm_lines=(CROSSING,),alarm_origins={1:3},alarm_sound='WarningAlarm',
                intercepts={1:(((4,'HTNK'),),False)})


LIMIT_POINTS = {28:(15,15),29:(22,14),30:(16,19),31:(20,23),32:(25,21),33:(23,18)}
LIMIT_GUARDS = tuple(Garrison(f'Post {wp}',1,'NAHAND',((4,'E2'),(2,'FLAKT')),
                              once_at=delay,station=wp,attack_base_threats=False)
                     for wp,delay in ((28,15),(29,90),(30,165)))
LIMIT_PATROL = PerimeterPatrol(90,((3,'HTNK'),),(31,32,33))


def limited_defense():
    plan = base_defense('guardlimit')
    plan['points'].update(LIMIT_POINTS)
    base = plan['production']
    return dict(plan,field_sites=FORWARD_COIL,intercept_only_target_house_enemy=False,
                perimeter_patrols={1:LIMIT_PATROL},
                production=replace(base,guards=base.guards+LIMIT_GUARDS,
                                   assaults=(replace(FORT_ATTACK,recruitable=False),)))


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
    'bridgelock': Experiment('北桥头 · 攻防分别组队', MINING_BUILDINGS,
        ('五辆犀牛进攻，受损驻军阵亡后补一辆。','进攻队保留队员，补防队仍有较高优先级。',
         '补防车来自新造车辆还是进攻队？','进攻队能否满编过桥，驻军能否到岗？'),
        '全程旁观，不建造、不调兵、不维修。\n第二批犀牛上桥后再看五秒即可退出。\n战役提前结束或开局满一分钟也可停止。',
        bridge_relief(BRIDGE_LOCK_ORDER,guard=BRIDGE_PRIORITY),
        subtitle='进攻队保留成员 · 优先级仍为 5 和 9',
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
    'guard8': Experiment('八辆灰熊进攻北岸', MINING_BUILDINGS,
        ('蓝圈处同时增援八辆灰熊，自动进攻。','两辆犀牛守桥，另三辆在后方警戒。',
         '首次越线，重工接到四辆犀牛的订单。','前哨战损后，补位车能否及时赶到？'),
        '不用调兵、建造或维修。\n灰熊首次上桥后再看 20 秒即可退出。\n开局满 1 分钟或战役结束也可停止。',
        base_defense('guard8'),subtitle='基地防守 · 装甲集群突击',
        footer='只看蓝圈出发的车。南岸原有的八辆灰熊留作对照。'),
    'guard8mine': Experiment('两辆犀牛改守矿区', MINING_BUILDINGS,
        ('八辆灰熊从蓝圈出发，自动进攻。','桥头留两辆前哨和一辆后卫。',
         '另两辆后卫改守矿厂前的通道。','看能否保住矿厂和核电厂。'),
        '不用调兵、建造或维修。\n灰熊首次上桥后再看 30 秒即可退出。\n开局满 1 分钟或战役结束也可停止。',
        base_defense('guard8mine'),subtitle='基地防守 · 护矿站位对照',
        footer='苏军仍有五辆犀牛。只改两辆后卫的位置。'),
    'guardfort': Experiment('双重工守桥与反攻', FORT_BUILDINGS,
        ('苏军先下单生产两辆驻防犀牛。','六辆灰熊和四辆光棱坦克自动进攻。',
         '看工事和护矿车能否保住北岸。','六车进攻队能否打到南岸？'),
        FORT_REPORT,
        base_defense('guardfort'),extra_sites=(('NAWEAP','NADEPT'),('TESLA','NATECH')),
        subtitle='基地防守 · 光棱坦克与灰熊',
        footer='苏军另有四车越线拦截队，和六车进攻队分开统计。'),
    'guardcoil': Experiment('磁暴线圈前移守桥', FORT_BUILDINGS,
        ('六辆灰熊和四辆光棱坦克照常突击。','只把后排线圈前移到北岸桥口。',
         '看前移的线圈能否打到桥上来车。','观察矿厂战损和犀牛反攻。'),
        FORT_REPORT,
        dict(base_defense('guardcoil'),field_sites=FORWARD_COIL),
        extra_sites=(('NAWEAP','NADEPT'),),
        subtitle='基地防守 · 磁暴线圈站位对照',
        footer='两座线圈、双重工和双方兵力均与上局相同。'),
    'guardfeint': Experiment('桥头佯攻与矿区突击', FORT_BUILDINGS,
        ('两辆灰熊先从木桥左侧佯攻折返。','四辆灰熊和四辆光棱坦克从右侧袭矿。',
         '看桥头守军会不会追出阵地。','观察护矿车能否保住矿车和矿厂。'),
        FORT_REPORT,
        dict(base_defense('guardfeint'),field_sites=FORWARD_COIL),
        extra_sites=(('NAWEAP','NADEPT'),),
        subtitle='基地防守 · 佯攻后转向矿区',
        footer='同一座桥分两侧通行。佯攻车撤回后也会寻找矿车。'),
    'guarddeep': Experiment('灰熊深入桥头再折返', FORT_BUILDINGS,
        ('两辆灰熊比上局多走四格再折返。','看线圈和前哨是否提前迎击。',
         '后八辆车照常从桥右侧袭矿。','观察矿车战损和犀牛反攻。'),
        FORT_REPORT,
        dict(base_defense('guarddeep'),field_sites=FORWARD_COIL),
        extra_sites=(('NAWEAP','NADEPT'),),
        subtitle='基地防守 · 佯攻距离对照',
        footer='只移动佯攻折返点。双方兵力、出发时间和矿区路线不变。'),
    'guardopen': Experiment('放宽四车拦截队选敌', FORT_BUILDINGS,
        ('两辆灰熊仍深入桥头，后八辆袭矿。','来袭车被消灭后，留意北岸桥头。',
         '看四辆拦截犀牛能否主动过桥。','观察双重工和六车进攻队的动向。'),
        FORT_REPORT,
        dict(base_defense('guardopen'),field_sites=FORWARD_COIL,intercept_only_target_house_enemy=False),
        extra_sites=(('NAWEAP','NADEPT'),),
        subtitle='基地防守 · 拦截队选敌对照',
        footer='只放宽四车拦截队的选敌限制。双方兵力、出发时间和路线不变。'),
    'guardthree': Experiment('连续三轮袭矿', FORT_BUILDINGS,
        ('每轮先派两辆灰熊深入桥头。','随后四辆灰熊和四辆光棱坦克袭矿。',
         '看犀牛反攻时，北岸能否继续守矿。','观察双重工能否持续补足进攻队。'),
        '全程不用调兵、建造或维修。\n第三轮主力出发后再看 20 秒。\n开局满 1 分钟或战役结束也可退出。',
        dict(base_defense('guardthree'),field_sites=FORWARD_COIL,intercept_only_target_house_enemy=False),
        extra_sites=(('NAWEAP','NADEPT'),),
        subtitle='基地防守 · 连续突击',
        footer='三轮共 30 辆车，重复使用图中出发点。苏军守军和工事不变。'),
    'guardlimit': Experiment('分区补防与巡逻', FORT_BUILDINGS,
        ('盟军自动发起三轮袭矿。','苏军分三批派步兵，各守一个岗点。',
         '越线后只组一支三车巡逻队。','六车进攻队仍应持续出击。'),
        '不用操作，保持上局速度。\n从开局起观察约 2 分钟即可。\n明显卡顿、战役结束或报错可提前停止。',
        limited_defense(),extra_sites=(('NAWEAP','NADEPT'),),
        subtitle='基地防守 · 驻军分流与持续反击',
        footer='三处步兵岗各一队。前哨阵亡才请求补位，巡逻队重复走路线。'),
    'guardlate': Experiment('主力南下后再袭矿', FORT_BUILDINGS,
        ('前两轮仍各派十辆车袭矿。','第三轮推迟，给犀牛时间深入南岸。',
         '看第三轮有多少辆车能上桥。','留意北岸守军和两辆矿车的战损。'),
        '全程不用调兵、建造或维修。\n第三轮主力出发后再看 20 秒。\n开局满 1 分钟或战役结束也可退出。',
        dict(base_defense('guardlate'),field_sites=FORWARD_COIL,intercept_only_target_house_enemy=False),
        extra_sites=(('NAWEAP','NADEPT'),),
        subtitle='基地防守 · 第三轮出发时间对照',
        footer='只推迟第三轮。每轮仍有六辆灰熊和四辆光棱坦克，路线不变。'),
}
