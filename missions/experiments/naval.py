"""通用试验场 · 海军生产与出港"""

from dataclasses import replace

from missions.experiments.assault import V3_PAIR_ORDER
from missions.experiments.common import AI, FACTORY, FIELD_POINTS, GOALS, MINERS, PADS, RHINO_OPEN_ORDER, Experiment
from missions.production import Assault, Garrison
from missions.settings import RED
from ra2map.terrain import SHORE, box


# Point 11 is inside the yard. Use open water for both the team and its move order.
LAUNCH = Assault('Sea Scorpion launch',lane=12,first=60,period=None,force=((1,'HYD'),),
                 limit=1,via=(12,),only_target_house_enemy=False)
SHIP_LOOP = replace(LAUNCH,period=90)
PAIR_ORDER = replace(LAUNCH,force=((2,'HYD'),))
PICKUP = replace(LAUNCH,name='Rhino pickup',lane=24,force=((1,'SAPC'),(1,'HTNK')),
                 target=None,load_at_rally=True)
PICKUP_POINTS = {**FIELD_POINTS,24:(42,13)}
LANDING = replace(PICKUP,unload_at=25)
LAND_RAID = replace(LANDING,target=1)
TRIO = replace(LAND_RAID,force=((1,'SAPC'),(3,'HTNK')))
MIXED_LANDING = replace(LAND_RAID,name='Mixed landing',force=((1,'SAPC'),(2,'V3'),(2,'HTNK')),target=7)
MIXED_LOOP = replace(MIXED_LANDING,period=360,return_on_unload=True,recruitable=True)
LANDING_LOOP = replace(TRIO,period=360)
RETURN_LOOP = replace(LANDING_LOOP,return_on_unload=True)
REUSE_LOOP = replace(RETURN_LOOP,recruitable=True)
MIXED_FLEET = replace(LAUNCH,name='Mixed fleet',force=((2,'HYD'),(1,'SUB')),period=360)
ISLAND_ORDERS = (MIXED_FLEET,REUSE_LOOP)
CHECKED_LANDING = replace(REUSE_LOOP,needs_war_factory=True)
CHECKED_LANDING_ORDERS = (MIXED_FLEET,CHECKED_LANDING)
SHIPYARD = ('NAYARD',*PADS['NAYARD'][1:])
CONSTRUCTION_YARD = ('NACNST',*FIELD_POINTS[6])
LANDING_POINTS = {**PICKUP_POINTS,25:(42,33)}
SUB_ORDER = replace(LAUNCH,name='Submarine launch',force=((1,'SUB'),))
DREAD = replace(LAUNCH,name='Dreadnought launch',force=((1,'DRED'),))
COAST_POINTS = {**FIELD_POINTS,24:(49,36)}
COAST_TARGETS = {25:(40,43),26:(37,38)}
# Schedule bombardment independently of the dock's destruction and the mixed fleet.
COAST_RAID = replace(DREAD,name='Coast bombardment',first=720,period=960,via=(12,24),target=9)
COAST_POINT = replace(COAST_RAID,attack_waypoints=(25,26),target=1)
# Keep the transport's single-letter rally at 24 and its beach at 25.
COAST_LAND_POINTS = {**LANDING_POINTS,26:COAST_POINTS[24],27:COAST_TARGETS[25],28:COAST_TARGETS[26]}
LANDING_DREAD = replace(COAST_POINT,via=(12,26),attack_waypoints=(27,28))
COAST_LANDING = replace(CHECKED_LANDING,first=750)
POWER_LANDING = replace(COAST_LANDING,target=9)
PORT_FLEET = replace(MIXED_FLEET,stop_on_allied_yard_loss=True)
PORT_DREAD = replace(LANDING_DREAD,first=60,period=None,start_after_allied_yard_loss=True)
SIGNAL_LANDING = replace(POWER_LANDING,first=90,after_arrival_of=PORT_DREAD.name)
# Just outside the clear 5x5 around point 12, beside the observed submarine route.
DESTROYER = ('DEST',51,28)

# A transport under fire opens the same one-shot alarm as a South Bay cruiser.
# Send the patrol back north before it approaches the destroyers, leaving time
# to cut the yard after all three ships launch. A later order probes the gate.
PICKET = ('SAPC',52,36)
BLOCKADE = tuple(('DEST',u,v) for u,v in ((49,37),(51,38),(53,38),(55,37)))
PATROL_POINTS = {**FIELD_POINTS,24:(49,11),25:(51,34)}
PATROL = Garrison('Bay patrol',12,'NAYARD',MIXED_FLEET.force,on_attack=((RED,*PICKET),),
                   attack_base_threats=False,only_target_house_enemy=False,via=(24,25),
                   needs_shipyard=True,needs_radar=True,reinforce=False)
LATE_PATROL = replace(PATROL,name='Late yard check',on_attack=(),once_at=360)
PATROL_ARMOR = replace(RHINO_OPEN_ORDER,first=96,period=200)
PATROL_SIEGE = replace(PATROL_ARMOR,name='Coastal siege',first=196,force=((2,'V3'),(2,'HTNK')),
                       limit=1,target=7)


def timed_coast_orders(timeout):
    """Keep both follow-ups identical when comparing short and long crossing deadlines."""
    return (PORT_FLEET,replace(PORT_DREAD,arrival_timeout=timeout),SIGNAL_LANDING,
            replace(V3_PAIR_ORDER,after_timeout_of=PORT_DREAD.name,needs_war_factory=True))


SHIP_ORDERS = {
    'shipyard': (LAUNCH,),
    'shiploop': (SHIP_LOOP,),
    'shippair': (PAIR_ORDER,),
    'shipisle': (LAUNCH,),
    'islepair': (PAIR_ORDER,),
    'transport': (replace(LAUNCH,name='Empty transport',force=((1,'SAPC'),),target=None),),
    'embark': (PICKUP,),
    'landfall': (LANDING,),
    'landraid': (LAND_RAID,),
    'landraid3': (TRIO,),
    'landv3': (MIXED_LANDING,),
    'landv3loop': (MIXED_LOOP,),
    'landv3near': (MIXED_LOOP,),
    'searaid': (SHIP_LOOP,LANDING_LOOP),
    'seareturn': (SHIP_LOOP,RETURN_LOOP),
    'seareuse': (SHIP_LOOP,REUSE_LOOP),
    'isleraid': ISLAND_ORDERS,
    'yardrebuild': ISLAND_ORDERS,
    'yardcut': ISLAND_ORDERS,
    'yardclear': ISLAND_ORDERS,
    'yardpatrol': (PATROL_ARMOR,PATROL_SIEGE),
    'landcut': ISLAND_ORDERS,
    'landonce': (MIXED_FLEET,replace(REUSE_LOOP,period=None)),
    'landcheck': CHECKED_LANDING_ORDERS,
    'landresume': CHECKED_LANDING_ORDERS,
    'yardhold': CHECKED_LANDING_ORDERS,
    'submarine': (SUB_ORDER,),
    'asw': (SUB_ORDER,),
    'dread': (DREAD,),
    'coastraid': (MIXED_FLEET,COAST_RAID),
    'coastpoint': (MIXED_FLEET,COAST_POINT),
    'coastland': (MIXED_FLEET,LANDING_DREAD,COAST_LANDING),
    'coastpower': (MIXED_FLEET,LANDING_DREAD,POWER_LANDING),
    'coaststop': (PORT_FLEET,LANDING_DREAD,POWER_LANDING),
    'coastshift': (PORT_FLEET,PORT_DREAD,
                   replace(POWER_LANDING,first=90,start_after_allied_yard_loss=True)),
    'coastsignal': (PORT_FLEET,PORT_DREAD,SIGNAL_LANDING),
    # The crossing took 648 frames. Compare 300 and 900 frames on the same route.
    'coasttimeout': timed_coast_orders(20),
    'coastontime': timed_coast_orders(60),
}
SHIP_SITES = ('NAREFN','NARADR','NAYARD')


def island_tiles():
    """Replace complete water stamps across the observed (72,32) → (76,36) track."""
    # Same 2x2 wet-vertex masks as SnowTerrain.stamp_water. Keep the original
    # water RNG draws so ore and every tile outside the island stay identical.
    dry = set(box(36,17,2,2)) | set(box(37,18,2,2))
    for a,b in box(35,16,4,4):
        mask = sum(1<<i for i,p in enumerate(box(a,b,2,2)) if p not in dry)
        if mask==15:
            continue
        for sub,p in enumerate(box(2*a-1,2*b-1,2,2)):
            yield p, (SHORE[mask],sub) if mask else (713,0)


ISLAND = dict(island_tiles())


def shipyard_setup(case):
    return dict(goals=replace(GOALS,focus=11),miners=MINERS,
                production=replace(AI,credits=1000,assaults=SHIP_ORDERS[case]))


def island_raid(case):
    return dict(shipyard_setup(case),points=LANDING_POINTS,naval_island=ISLAND,naval_guards=(DESTROYER,))


def production_cut(case,site,*,guards=(),keep_conyard=False):
    losses = {site:405} if keep_conyard else {CONSTRUCTION_YARD:360,site:405}
    return dict(island_raid(case),naval_guards=guards,defense_loss_times=losses,rebuild_order=(site[0],))


def patrol_cut():
    setup = shipyard_setup('yardpatrol')
    return dict(setup,points=PATROL_POINTS,armor=(PICKET,),armor_on_guard=(PICKET,),
                armor_recruitment={PICKET:(0,0)},naval_guards=BLOCKADE,
                defense_loss_times={CONSTRUCTION_YARD:90,SHIPYARD:120},rebuild_order=('NAYARD',),
                production=replace(setup['production'],guards=(PATROL,LATE_PATROL)))


NAVAL = {
    'shipyard': Experiment('海蝎单舰出港', SHIP_SITES,
        ('开局看右上方的苏军船厂。','船厂只接一单，生产一艘海蝎。',
         '看海蝎能否驶离船厂，向南航行。','观察它能否到达河口外的金圈。'),
        '不建造、不调兵，保持上局速度。\n海蝎到达河口后再看五秒即可退出。\n若未到达，开局满一分钟也可结束。',
        shipyard_setup('shipyard'),
        subtitle='海军生产 · 单次订单',
        footer='虚线标出出港方向。抵达河口后无需等待交火。'),
    'shiploop': Experiment('海蝎连续出港', SHIP_SITES,
        ('看右上方的苏军船厂，每轮只造一艘。','首舰还在时，船厂会继续造船吗？',
         '看第二、第三艘能否依次驶出港口。','沿虚线向南，看它们能否抵达河口。'),
        '保持上局速度，不建造、不调兵。\n第三艘到达河口后再看五秒即可退出。\n若未到达，开局满两分钟也可结束。',
        shipyard_setup('shiploop'),
        subtitle='海军生产 · 循环订单',
        footer='只数新出港的海蝎。金圈标出河口，无需等到船厂被毁。'),
    'shippair': Experiment('海蝎双舰集结', SHIP_SITES,
        ('右上方船厂只接一单，要造两艘海蝎。','看首舰下水后会不会等第二艘。',
         '看第二艘能否顺利驶出港口。','沿虚线向南，看两艘能否都到达河口。'),
        '保持上局速度，不建造、不调兵。\n两艘都到过河口后再看五秒即可退出。\n若未到齐，开局满一分钟也可结束。',
        shipyard_setup('shippair'),
        subtitle='海军生产 · 一单两舰',
        footer='金圈标出河口。两艘可以先后通过，无需等待交火。'),
    'shipisle': Experiment('海蝎单舰绕岛', SHIP_SITES,
        ('看右上方苏军船厂造出一艘海蝎。','船厂和河口之间多了一座小岛。',
         '看海蝎从哪边绕行，是否在岸边停住。','观察它能否到达岛南侧的河口。'),
        '保持上局速度，不建造、不调兵。\n海蝎到达河口后再看五秒即可退出。\n若未到达，开局满一分钟也可结束。',
        dict(shipyard_setup('shipisle'),naval_island=ISLAND),
        subtitle='海军航行 · 自主绕岛',
        footer='金圈标出原来的河口路点。没有额外路点引导海蝎绕行。'),
    'islepair': Experiment('海蝎双舰绕岛', SHIP_SITES,
        ('右上方船厂只接一单，生产两艘海蝎。','看首舰会不会等第二艘一起出发。',
         '留意两艘走哪一侧，有没有在岛边停住。','看两艘能否都经过岛南侧的河口。'),
        '保持上局速度，不建造、不调兵。\n两艘都到过河口后再看五秒即可退出。\n若未到齐，开局满一分钟也可结束。',
        dict(shipyard_setup('islepair'),naval_island=ISLAND),
        subtitle='海军合测 · 集结与绕岛',
        footer='金圈标出河口。两舰可以先后到达，无需等待交火。'),
    'transport': Experiment('空载运输艇试航', SHIP_SITES,
        ('看右上方船厂能否造出一艘运输艇。','这次没有小岛，也没有乘员。',
         '看运输艇能否驶出港口，向南航行。','观察它能否到达金圈标出的河口。'),
        '保持上局速度，不建造、不调兵。\n运输艇到达河口后再看五秒即可退出。\n若未到达，开局满一分钟也可结束。',
        shipyard_setup('transport'),
        subtitle='海军运输 · 空载试航',
        footer='本局只发移动指令。无需等待装载、登陆或交火。'),
    'embark': Experiment('运输艇接载犀牛', (*SHIP_SITES,'NAWEAP'),
        ('看重工造一辆犀牛，船厂造一艘运输艇。','观察两者能否在北岸金圈会合。',
         '看坦克能否登艇，还是留在岸上。','看运输艇能否驶回水面，到达河口。'),
        '保持上局速度，不建造、不调兵。\n运输艇到达河口后再看五秒即可退出。\n若未到达，开局满两分钟也可结束。',
        dict(shipyard_setup('embark'),points=PICKUP_POINTS),
        subtitle='海军运输 · 单车接载',
        footer='① 北岸接载，② 河口观察。本轮不安排卸载或进攻。'),
    'landfall': Experiment('运输艇南岸卸车', (*SHIP_SITES,'NAWEAP'),
        ('看运输艇在北岸接上犀牛坦克。','跟随运输艇经过河口，驶向南岸。',
         '看运输艇能否在第三个金圈附近靠岸。','留意犀牛是否下艇，出现在南岸。'),
        '保持上局速度，不建造、不调兵。\n坦克下艇后再看五秒即可退出。\n若未下艇，开局满两分钟也可结束。',
        dict(shipyard_setup('landfall'),points=LANDING_POINTS),
        subtitle='海军运输 · 载车登陆',
        footer='① 北岸接载，② 经过河口，③ 南岸卸车。无需等待交火。'),
    'landraid': Experiment('犀牛登陆后接敌', (*SHIP_SITES,'NAWEAP'),
        ('看运输艇接上犀牛，经河口驶向南岸。','留意犀牛是否在第三个金圈附近下艇。',
         '看坦克下艇后驶向哪里，是否开火。','留意运输艇停在哪里，有没有跟随。'),
        '保持上局速度，不建造、不调兵。\n交火后再看五秒，坦克被毁即可退出。\n若未交火，开局满两分钟也可结束。',
        dict(shipyard_setup('landraid'),points=LANDING_POINTS),
        subtitle='海军登陆 · 单车进攻',
        footer='① 北岸接载，② 河口，③ 南岸卸车。看犀牛能否选敌。'),
    'landraid3': Experiment('三辆犀牛登陆进攻', (*SHIP_SITES,'NAWEAP'),
        ('看重工造三辆犀牛，船厂造一艘艇。','看运输艇是否等三辆都上艇才出发。',
         '过河口后，看南岸有几辆犀牛下艇。','看三辆车是否都向盟军目标进攻。'),
        '保持上局速度，不建造、不调兵。\n三车都接战后再看五秒，全灭可退出。\n未到齐或未接战，开局满两分钟结束。',
        dict(shipyard_setup('landraid3'),points=LANDING_POINTS),
        subtitle='海军登陆 · 一艇三车',
        footer='① 北岸接载，② 河口，③ 南岸卸车。记录器会跟踪每辆车。'),
    'landv3': Experiment('两辆犀牛与两辆 V3 登陆', (*SHIP_SITES,'NAWEAP'),
        ('看重工和船厂能否造齐四车一艇。','四辆车在北岸会合，再同艇过河。',
         '看四辆车能否全部在南岸卸下。','观察犀牛和 V3 如何攻击桥头工事。'),
        '保持上局速度，全程旁观。\n上岸后看十五秒，四车全损也可退出。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('landv3'),points=LANDING_POINTS),
        subtitle='海军登陆 · 混编满载',
        footer='金色虚线标出登陆路线。南岸四个金圈是桥头工事。'),
    'landv3loop': Experiment('同一艘艇运两批混编车队', (*SHIP_SITES,'NAWEAP'),
        ('每批两辆犀牛、两辆 V3。','首批卸车后，看空艇能否返回北岸。',
         '留意第一批 V3 是否继续在南岸作战。','看原艇能否再送四辆新车上岸接敌。'),
        '保持上局速度，全程旁观。\n第二批车上岸后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('landv3loop'),points=LANDING_POINTS),
        subtitle='海军登陆 · 混编车队连续增援',
        footer='金线标出航线。看第二批卸车时，首批 V3 还在何处。'),
    'landv3near': Experiment('放宽集结时的到位距离', (*SHIP_SITES,'NAWEAP'),
        ('每批两辆犀牛、两辆 V3。','看首艇卸车后能否返回北岸。',
         '在①处留意最后一辆 V3 能否上艇。','看原艇能否再运四辆新车登陆。'),
        '保持上局速度，不建造、不调兵、不维修。\n第二次登陆后再看五秒即可退出。\n开局满一分钟或战役结束也可停止。',
        dict(shipyard_setup('landv3near'),points=LANDING_POINTS,close_enough=3),
        subtitle='海军登陆 · 北岸集结对照',
        footer='金线标出航线。记录器会区分原艇和新艇。'),
    'searaid': Experiment('海蝎出击与两轮登陆', (*SHIP_SITES,'NAWEAP'),
        ('看同一座船厂能否连续派出海蝎。','看首批三辆犀牛能否渡河并进攻。',
         '留意空艇是否返回北岸接第二批车。','看第二批能否在南岸卸车并参战。'),
        '保持上局速度，不建造、不调兵。\n第二批接战后再看五秒即可退出。\n若未接战，开局满两分钟也可结束。',
        dict(shipyard_setup('searaid'),points=LANDING_POINTS),
        subtitle='海军合测 · 共用船厂',
        footer='金色虚线标出登陆路线。青色箭头指向海蝎经过的河口。'),
    'seareturn': Experiment('运输艇返航再接车', (*SHIP_SITES,'NAWEAP'),
        ('首批三车登陆后，跟着空艇看。','看它是否回到北岸第一个金圈。',
         '第二批三车上哪艘艇，是否等齐？','看第二批能否渡河并在南岸接战。'),
        '保持上局速度，不建造、不调兵。\n第二批接战后再看五秒即可退出。\n若未接战，开局满两分钟也可结束。',
        dict(shipyard_setup('seareturn'),points=LANDING_POINTS),
        subtitle='海军登陆 · 返航对照',
        footer='只开启卸车后返航。海蝎照常出击，留意运输艇的去向。'),
    'seareuse': Experiment('返航空艇能否再出发', (*SHIP_SITES,'NAWEAP'),
        ('看首批三辆犀牛下艇后是否进攻。','跟着空艇返回北岸第一个金圈。',
         '留意第二批坐原艇还是新艇渡河。','看第二批能否在南岸卸车并参战。'),
        '保持上局速度，不建造、不调兵。\n第二批接战后再看五秒即可退出。\n若未接战，开局满两分钟也可结束。',
        dict(shipyard_setup('seareuse'),points=LANDING_POINTS),
        subtitle='海军登陆 · 招募对照',
        footer='允许其他小队招募登陆队成员。记录器会核对艇号和车号。'),
    'isleraid': Experiment('混编舰队与循环登陆', (*SHIP_SITES,'NAWEAP'),
        ('看两艘海蝎和一艘潜艇能否绕岛。','河口的盟军驱逐舰会先攻击谁？',
         '看运输艇能否载三辆犀牛上岸。','留意它能否返航，再送第二批参战。'),
        '保持上局速度，不建造、不调兵。\n第二批坦克接战后再看五秒即可退出。\n若未接战，开局满两分钟也可结束。',
        island_raid('isleraid'),
        subtitle='海军合测 · 绕岛与登陆',
        footer='金圈标出登陆路点，蓝圈是驱逐舰。实际航线由部队自选。'),
    'yardrebuild': Experiment('船厂重建与复产', (*SHIP_SITES,'NAWEAP'),
        ('开局看右上方苏军船厂出舰。','原船厂会定时自毁，看能否原址重建。',
         '看新船厂能否造出潜艇和两艘海蝎。','留意原运输艇能否再送一批坦克。'),
        '保持上局速度，不建造、不调兵。\n新舰队出港且第二批登陆后再看五秒。\n开局满两分钟或战役结束即可停止。',
        production_cut('yardrebuild',SHIPYARD,guards=(DESTROYER,),keep_conyard=True),
        subtitle='海军合测 · 船厂复产',
        footer='只数新船厂造出的军舰。旧舰返修和运输艇返航另记。'),
    'yardcut': Experiment('失去建造厂后能否造舰', (*SHIP_SITES,'NAWEAP'),
        ('首批出港后，左上建造厂先自毁。','右上船厂随后自毁，留意原址。',
         '看船厂能否重建，有没有新舰出港。','看原艇能否再送三辆犀牛上岸。'),
        '保持上局速度，不建造、不调兵。\n第二批坦克登陆后再看十秒即可退出。\n开局满两分钟或战役结束即可停止。',
        production_cut('yardcut',SHIPYARD,guards=(DESTROYER,)),
        subtitle='海军合测 · 拆厂对照',
        footer='两座建筑自动依次摧毁。已出港的舰艇仍可继续行动。'),
    'yardclear': Experiment('船厂被毁后旧艇再接车', (*SHIP_SITES,'NAWEAP'),
        ('河口撤掉驱逐舰，观察首艇返航。','建造厂和船厂仍会依次自毁。',
         '看旧艇能否回北岸接第二批坦克。','留意南岸能否再卸下三辆犀牛。'),
        '保持上局速度，不建造、不调兵。\n第二批坦克上岸后再看五秒即可退出。\n开局满两分钟或战役结束即可停止。',
        production_cut('yardclear',SHIPYARD),
        subtitle='海军合测 · 撤走驱逐舰',
        footer='金圈标出接载点和登陆点。记录器会跟踪艇号、位置和血量。'),
    'yardpatrol': Experiment('船厂被毁后重工能否续产', (*SHIP_SITES,'NAWEAP'),
        ('驱逐舰攻击运输艇，触发造舰警报。','苏军建造厂和船厂依次自毁。',
         '巡逻舰南下，接近盟军驱逐舰。','看海战后两座重工是否继续出车。'),
        '保持原速度，不建造、不调兵。\n从开局起旁观两分钟即可退出。\n战役提前结束或报错也可停止。',
        patrol_cut(),extra_sites=(('NAWEAP','NADEPT'),),
        subtitle='海陆生产 · 战损后续产',
        footer='不必数车。日志会区分拆厂时在造的车辆和战损后的新订单。'),
    'landcut': Experiment('重工被毁后舰队能否出港', (*SHIP_SITES,'NAWEAP'),
        ('先看首批三辆犀牛乘艇登陆。','建造厂和重工依次自毁，船厂保留。',
         '留意北岸还有没有新坦克上艇。','看船厂能否再派出两艘海蝎和潜艇。'),
        '保持上局速度，不建造、不调兵。\n第二批海蝎出港后再看十秒即可退出。\n开局满两分钟或战役结束即可停止。',
        production_cut('landcut',FACTORY),
        subtitle='海军合测 · 切断坦克补给',
        footer='潜艇可能隐身。只看船厂新造的海蝎，旧运输艇返航另记。'),
    'landonce': Experiment('单次登陆后能否继续造舰', (*SHIP_SITES,'NAWEAP'),
        ('首艇仍运三辆犀牛登陆并返航。','建造厂和重工仍会依次自毁。',
         '此后只请求舰队，不再请求登陆。','看右上船厂能否再造两艘海蝎。'),
        '保持上局速度，不建造、不调兵。\n第二批海蝎出港后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        production_cut('landonce',FACTORY),
        subtitle='海军合测 · 取消后续登陆',
        footer='只数重工被毁后出港的新舰。潜艇可能隐身，记录器会核对。'),
    'landcheck': Experiment('重工被毁后只停登陆吗？', (*SHIP_SITES,'NAWEAP'),
        ('看首艇能否运三辆犀牛上岸。','建造厂和重工仍会依次自毁。',
         '登陆队每次下单前都要检查重工。','看船厂能否再派出两艘海蝎。'),
        '保持上局速度，不建造、不调兵。\n第二批海蝎出港后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        production_cut('landcheck',FACTORY),
        subtitle='海军合测 · 登陆前检查重工',
        footer='只数重工被毁后出港的新舰。记录器会核对旧艇是否再次入队。'),
    'landresume': Experiment('重工重建后能否恢复登陆', (*SHIP_SITES,'NAWEAP','NAHAND'),
        ('先看首批登陆，重工会定时自毁。','建造厂保留，看重工能否原址重建。',
         '留意右上船厂是否继续出舰。','看旧艇能否再送三辆新车上岸。'),
        '保持上局速度，不建造、不调兵。\n第二批坦克上岸后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        production_cut('landresume',FACTORY,keep_conyard=True),
        subtitle='海军合测 · 重建后恢复登陆',
        footer='海蝎出港后继续看，等第二批坦克上岸。'),
    'yardhold': Experiment('第三批舰队能否出港', (*SHIP_SITES,'NAWEAP','NAHAND'),
        ('右下盟军船厂的血量提高到 6000。','重工仍会自毁，登陆订单保持不变。',
         '看右上苏军船厂，每批有两艘海蝎。','第三批出港时，盟军船厂还在吗？'),
        '保持上局速度，不建造、不调兵。\n第三批海蝎出港后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        dict(production_cut('yardhold',FACTORY,keep_conyard=True),target_yard_strength=6000),
        subtitle='海军合测 · 延长目标存活时间',
        footer='只数新出港的海蝎。运输艇会多次返航，潜艇由记录器跟踪。'),
    'submarine': Experiment('潜艇出港与接敌', SHIP_SITES,
        ('右上方的苏军船厂只造一艘潜艇。','潜艇下潜后，留意右下方的盟军船厂。',
         '看海面有没有鱼雷航迹。','观察盟军船厂是否受损。'),
        '保持上局速度，不造船、不调兵、不维修。\n船厂受损后再看十秒，被毁即可退出。\n若未受损，开局满一分钟也可结束。',
        shipyard_setup('submarine'),
        subtitle='海军生产 · 单艇试航',
        footer='潜艇可能隐身。记录器会跟踪航迹，无需派兵侦察。'),
    'asw': Experiment('驱逐舰自动反潜', SHIP_SITES,
        ('河口旁的盟军驱逐舰原地警戒。','苏军船厂仍然只造一艘潜艇。',
         '看潜艇接近时，反潜机会不会起飞。','留意驱逐舰与盟军船厂是否受损。'),
        '全程旁观，不点选目标，不维修。\n反潜机起飞后再看十秒即可退出。\n任一舰沉没或开局满一分钟也可结束。',
        dict(shipyard_setup('asw'),naval_guards=(DESTROYER,)),
        subtitle='河口警戒 · 一舰对一艇',
        footer='蓝圈标出驱逐舰。潜艇可能隐身，无需手动追击。'),
    'dread': Experiment('无畏舰远程攻坚', (*SHIP_SITES,'NATECH'),
        ('看右上方船厂能否造出一艘无畏舰。','观察它驶到河口后在哪里停下。',
         '看第一轮导弹飞向哪座建筑。','留意目标受损后是否再次遭到攻击。'),
        '不建造、不调兵、不维修。\n首轮导弹落地后再看十秒即可退出。\n若未命中，开局满两分钟也可结束。',
        shipyard_setup('dread'),
        subtitle='海军攻坚 · 单舰试射',
        footer='金圈标出河口和盟军船厂。目标由无畏舰自行选择。'),
    'coastraid': Experiment('舰队攻港与无畏舰对岸打击', (*SHIP_SITES,'NATECH'),
        ('先看混编舰队绕岛进攻盟军船厂。','稍后苏军会单独下单造无畏舰。',
         '看无畏舰能否经过河口驶到近岸。','留意导弹落点和两座沿岸电厂。'),
        '保持上局速度，不建造、不调兵。\n首轮导弹落地后再看十秒即可退出。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('coastraid'),points=COAST_POINTS,naval_island=ISLAND),
        subtitle='海军合测 · 从海上攻击电厂',
        footer='盟军船厂被毁后继续看。此局没有登陆部队，无需调兵。'),
    'coastpoint': Experiment('无畏舰定点攻击两座电厂', (*SHIP_SITES,'NATECH'),
        ('混编舰队仍会先绕岛进攻盟军船厂。','无畏舰仍沿原航线驶到近岸路点。',
         '看第一轮导弹是否命中 ① 号电厂。','若它被毁，留意是否转攻 ② 号。'),
        '保持上局速度，不建造、不调兵。\n首轮导弹落地后再看十秒即可退出。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('coastpoint'),points={**COAST_POINTS,**COAST_TARGETS},naval_island=ISLAND),
        subtitle='海军对照 · 指定攻击路点',
        footer='盟军船厂被毁后继续看。① 和 ② 标出两处攻击路点。'),
    'coastland': Experiment('攻港、打击电厂与两轮登陆', (*SHIP_SITES,'NATECH','NAWEAP'),
        ('混编舰队先绕岛进攻盟军船厂。','看无畏舰能否依次摧毁两座电厂。',
         '留意运输艇接三辆犀牛到南岸。','看原艇能否再运三辆新车上岸接战。'),
        '保持上局速度，全程旁观。\n第二批车上岸后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('coastland'),points=COAST_LAND_POINTS,naval_island=ISLAND),
        subtitle='海陆合测 · 三种订单共用船厂',
        footer='电厂被毁后继续看。金线为登陆路线，青线通往近岸。'),
    'coastpower': Experiment('登陆坦克能否切断盟军供电', (*SHIP_SITES,'NATECH','NAWEAP'),
        ('先看无畏舰打击两座沿岸电厂。','犀牛上岸后将优先寻找电厂。',
         '留意内陆两座电厂和盟军电力条。','看第二批车上岸时光棱塔是否开火。'),
        '保持上局速度，不调兵、不维修。\n第二批车上岸后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('coastpower'),points=COAST_LAND_POINTS,naval_island=ISLAND),
        subtitle='海陆协同 · 登陆后优先攻击电厂',
        footer='金圈标出无畏舰目标，红圈标出两座内陆电厂。'),
    'coaststop': Experiment('攻港结束后停止增派舰队', (*SHIP_SITES,'NATECH','NAWEAP'),
        ('混编舰队先攻右下角的盟军船厂。','船厂被毁后，观察苏军是否还造海蝎。',
         '无畏舰和运输艇仍按原计划出港。','看同一艘艇能否运三批犀牛上岸。'),
        '保持上局速度，不建造、不维修。\n第三批车上岸后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('coaststop'),points=COAST_LAND_POINTS,naval_island=ISLAND),
        subtitle='海陆协同 · 按目标存续调整订单',
        footer='只检查新造的海蝎和潜艇。旧舰会留在海面上。'),
    'coastshift': Experiment('攻下船厂后转入登陆作战', (*SHIP_SITES,'NATECH','NAWEAP'),
        ('先看混编舰队能否摧毁盟军船厂。','船厂被毁后才开始造无畏舰和坦克。',
         '看无畏舰能否先击毁沿岸电厂。','观察首批坦克上岸后能否继续增援。'),
        '保持上局速度，全程旁观。\n第二批车上岸后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('coastshift'),points=COAST_LAND_POINTS,naval_island=ISLAND),
        subtitle='海陆协同 · 按攻港结果切换任务',
        footer='无畏舰只派一艘。运输艇返航后继续接载坦克。'),
    'coastsignal': Experiment('无畏舰到位后再派登陆队', (*SHIP_SITES,'NATECH','NAWEAP'),
        ('盟军船厂被毁后，苏军造一艘无畏舰。','无畏舰经过河口，到近岸发出信号。',
         '看苏军重工何时造出第一辆犀牛。','观察原艇能否运两批新车上岸接战。'),
        '保持上局速度，全程旁观。\n第二批车上岸后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('coastsignal'),points=COAST_LAND_POINTS,naval_island=ISLAND),
        subtitle='海陆协同 · 先遣舰报告到位',
        footer='青圈是发信号的位置。金线是运输艇的登陆路线。'),
    'coasttimeout': Experiment('无畏舰迟到，改派双 V3', (*SHIP_SITES,'NATECH','NAWEAP'),
        ('攻下盟军船厂后，苏军造一艘无畏舰。','从无畏舰出发起，只等 300 帧。',
         '超时后，看重工能否派两辆 V3 攻坚。','无畏舰迟到后，留意是否仍有登陆队。'),
        '保持上局速度，全程旁观。\nV3 首枚导弹落地后再看十五秒。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('coasttimeout'),points=COAST_LAND_POINTS,naval_island=ISLAND),
        subtitle='海陆协同 · 超时切换攻势',
        footer='青圈是无畏舰到位点。桥头四个金圈是 V3 的目标。'),
    'coastontime': Experiment('无畏舰按时到位，派兵登陆', (*SHIP_SITES,'NATECH','NAWEAP'),
        ('攻下盟军船厂后，观察无畏舰出港。','本局限时 900 帧，目标仍是青圈。',
         '看重工先造犀牛还是 V3。','留意首批三辆犀牛能否上岸接战。'),
        '保持上局速度，全程旁观。\n首批坦克上岸后再看五秒即可退出。\n开局满一分钟或战役结束即可停止。',
        dict(shipyard_setup('coastontime'),points=COAST_LAND_POINTS,naval_island=ISLAND),
        subtitle='海陆协同 · 按时到位对照',
        footer='金线是登陆路线。按时到位后，重工应只造犀牛。'),
}
