"""Operations sheet and opening defenses read from the actual campaign export."""
from collections import Counter
from math import sqrt
from PIL import Image, ImageDraw
from ra2map.maplib import cell, project
from ra2map.render_minimap import center, pixels
from missions.simulation.defense import AIR, GROUND, MIN_RANGE, audit, power, stress
from missions.levels.rich_start import EAST, NORTH, WEST
from missions.rendering.briefing import font
from missions.validators.common import sections
from missions.rendering.combat import (
    combat_chart, screen_chart, candidate_chart,
)


def briefing(data, cls):
    sec = sections(data)
    funds = [int(sec(c+' House')['Credits'])*100 for c in cls.enemy_countries]
    north,west,east,france = funds
    player = int(sec('Alliance House')['Credits'])*100
    page = Image.new('RGB', (1160, 720), '#102637')
    d = ImageDraw.Draw(page)
    d.text((36, 24), '南湾防线', fill='#f2f7f9', font=font(42, True))
    d.text((244, 44), 'AI 富资金版  /  三路苏军与法国炮兵基地', fill='#7eb9cb', font=font(22, True))
    d.line((36, 96, 1124, 96), fill='#2f5064', width=2)
    d.text((36, 118), '开局资金', fill='#ffcb73', font=font(24, True))
    d.text((36, 158), f'四家敌军各有 {north:,} 启动金，玩家有 {player:,}。三条通道都由当地苏军和法国炮群协防。',
           fill='#f2f7f9', font=font(20))
    d.text((36, 196), '先守住南湾，再分别摧毁三座核电厂并占领北岭实验室。实验室被毁会导致任务失败。',
           fill='#a9c6d4', font=font(19))
    steps = [
        '1  从盟军新战役开始，选中等难度。按自己的节奏发展和布防。',
        '2  开局六波后仍有工厂持续出兵。留意我方两辆光棱坦克和两辆灰熊增援，以及两岸的 V3。',
        '3  巨炮射程比光棱坦克远 5 格。法军与苏军分别供电，单拆核电厂仍会遭到两方炮击。',
        '4  巨炮近身有盲区，但有邻炮和近防掩护。拆掉的前沿炮位不列入重建计划，核电厂重建不清除进度。',
    ]
    for i, line in enumerate(steps):
        d.text((36, 258 + i * 46), line, fill='#dceaf0', font=font(19))
    d.line((36, 470, 1124, 470), fill='#2f5064', width=2)
    d.text((36, 490), '配置核对（读自地图文件）', fill='#ffcb73', font=font(22, True))
    rows = [
        f'敌方启动金   西 {west:,}    东 {east:,}    北 {north:,}    法国 {france:,}',
        f'固定防御   {sum(k=="Structures" and (n in GROUND or n in AIR) and h!=cls.player+" House" for k,h,n,p,r in data.objects)} 座'
        f'       周期驻防   {len(cls.production.guards)} 组       警戒区   {len(cls.alarm_lines)} 处',
        f"每座苏军精炼仓交矿加成   {sec('General')['PurifierBonus']}，按难度转交精炼仓。法国正常采矿。",
        f'循环进攻订单   {len(cls.production.assaults)} 组       法国神盾巡洋舰   '
        f'{sum(n=="AEGIS" for _,_,n,_,_ in data.objects)} 艘       防空履带车和舰艇在炮线外围驻守。',
    ]
    for i, row in enumerate(rows):
        d.text((36, 530 + i * 32), row, fill='#a9c6d4', font=font(18))
    d.text((1124, 690), '静态预览  /  待游戏实测', fill='#7a94a3', font=font(16), anchor='ra')
    return page


def assault_chart(m, cls, preview):
    """Locate the actual objective buildings, outer alarms and scout rendezvous."""
    ink,white,muted = '#0b1e2e','#eff6f8','#a8bfcc'
    gold,mint,blue = '#ffd079','#73e4ce','#80ceff'
    page = Image.new('RGB',(1360,870),ink)
    d = ImageDraw.Draw(page)

    def text(x,y,value,size=20,color=white,bold=False,anchor='lm'):
        d.text((x,y),value,font=font(size,bold),fill=color,anchor=anchor)

    text(38,52,'南湾防线',42,white,True)
    subtitle = cls.title.removeprefix('南湾防线 · ')+'版 · 地空协同' if cls.flank_assembly else cls.title
    watch = bool(getattr(cls,'watch_posts',()))
    lake_screen = cls.variant=='rich-sector-screen'
    if lake_screen:
        subtitle = '内湖联防版 · 海空协同'
    elif watch:
        subtitle = '西岸接防版 · 反扑护航'
    text(240,56,subtitle,25,gold,True)
    text(1320,55,'盟军战役   /   01      ·      雪地   168 × 180      ·      静态简报',20,muted,False,'rm')
    d.line((38,98,1322,98),'#365368',2)
    scale = 4
    x0,y0 = 38,130
    size = tuple(n*scale for n in m.local[2:])
    page.paste(preview.resize(size,Image.Resampling.LANCZOS),(x0,y0))

    def pos(p):
        x,y = pixels(m,p,scale,True)
        return x0+x,y0+y

    def mark(p,value,color,right=True):
        x,y = pos(p)
        side = 1 if right else -1
        end = x+side*24
        width = round(d.textlength(value,font=font(17,True)))+18
        d.line((x,y,end,y),ink,5)
        d.line((x,y,end,y),color,2)
        d.ellipse((x-9,y-9,x+9,y+9),ink,color,3)
        d.ellipse((x-2,y-2,x+2,y+2),color)
        left = min(end,end+side*width)
        d.rounded_rectangle((left,y-15,left+width,y+15),4,ink)
        text(left+9,y,value,17,color,True)

    sec = sections(m)
    lines = (14,15,17) if cls.perimeter_patrols else (14,15)
    labels = {f'Intercept {wp} 1' for wp in lines}
    outer = {k for k,row in sec('Tags').items() if row.split(',')[1] in labels}
    for key,tag in sec('CellTags').items():
        if tag in outer:
            x,y = pos(cell(key))
            d.rectangle((x-2,y-2,x+2,y+2),mint,ink)
    names = {NORTH:'北岭核电',WEST:'西岸核电',EAST:'东岸核电'}
    for _,owner,name,p,_ in m.objects:
        if name=='NANRCT':
            country = owner.removesuffix(' House')
            mark(center(p,name),names[country],gold,country!=EAST)
        elif name=='NATECH':
            mark(center(p,name),'占领实验室',gold,False)
        elif name=='GACNST' and owner==cls.player+' House':
            mark(center(p,name),'盟军基地',blue)
    air_test = cls.variant=='rich-defense'
    intercept_test = cls.variant=='rich-intercept'
    fleet_test = cls.variant=='rich-fleet'
    rally_test = bool(cls.flank_assembly)
    lake_test = cls.variant=='rich-sector-lakes' or rally_test
    sector = bool(getattr(cls,'shipyards',None))
    if air_test:
        # Use the same cannon for the overview and the close-up. Its twin
        # to the east is only two UV columns away.
        target = next(center(p,n) for _,_,n,p,_ in m.objects
                      if n=='GTGCAN' and project(*p,m.w)==(78,97))
        mark(m.wp[26],'西岸前哨',mint,False)
        mark(target,'空袭目标',gold,False)
        mark(m.wp[30],'东岸前哨',mint)
    elif intercept_test:
        mark(m.wp[26],'西岸矿区',mint)
        mark(m.wp[60],'南缘巡逻区',gold,False)
    elif fleet_test:
        from ra2map.terrain import xy
        mark(xy(12,72,m.w),'西岸内湖',gold)
        mark(xy(49,121,m.w),'西湾集结区',blue,False)
        mark(xy(110,116,m.w),'东湾神盾',mint)
    elif sector:
        if lake_screen:
            from ra2map.terrain import xy
            mark(xy(19,73,m.w),'西岸内湖',gold)
        elif watch:
            mark(m.wp[57],'西岸接防',mint,False)
        elif lake_test:
            from ra2map.terrain import xy
            mark(xy(19,73,m.w),'西岸内湖',gold)
        else:
            mark(m.wp[28],'西岸炮群',mint,False)
        mark(m.wp[32],'中路防空',gold)
        for _,house,name,p,_ in m.objects:
            if name=='NAYARD':
                mark(center(p,name),'西湾船厂' if house==WEST+' House' else '东湾船厂',mint,
                     house==WEST+' House')
        if rally_test:
            for siege,raid,side,caption in ((90,93,-1,'西岸集合区'),(91,92,1,'东岸集合区')):
                x,y = pos(m.wp[siege])
                x2,y2 = pos(m.wp[raid])
                end = x+side*52
                for color,width in ((ink,5),(gold,2)):
                    d.line((x2,y2,x,y,x+side*22,y+54,end,y+54),color,width)
                for a,b in ((x,y),(x2,y2)):
                    d.ellipse((a-6,b-6,a+6,b+6),ink,gold,2)
                left = end if side>0 else end-104
                d.rounded_rectangle((left,y+39,left+104,y+69),4,ink)
                text(left+9,y+54,caption,17,gold,True)
    else:
        mark(m.wp[cls.rounds[0].waypoint],'先遣汇合点',mint,False)
    d.line((40,812,72,812),mint,4)
    text(83,812,'三路外线' if cls.perimeter_patrols else '两岸外线',18,mint,True)
    text(205,812,'越线会引发拦截，从东西岸突破还会引发对岸反扑。',17,muted)

    x = 705
    text(x,151,'守住南湾，夺取北岭实验室',31,white,True)
    text(x,203,'分别摧毁三座核电厂，再派工程师占领实验室。',21)
    text(x,237,'核电厂重建后仍保留进度。实验室被毁则任务失败。',20,muted)
    player = int(sec(cls.player+' House')['Credits'])*100
    funds = int(sec(cls.enemy_countries[0]+' House')['Credits'])*100
    text(x,289,f'我军资金  {player:,}      敌军每家  {funds:,}      开局  {len(cls.waves)} 波',21,gold,True)
    topics = (
        ('北岭先遣决定后援','前两轮各派四辆磁能坦克。按时抵达汇合点，',
         '北岭跟进四辆天启。行军超时，西岸改派双 V3。'),
        ('地面与空中协同','两岸重工持续组建装甲队。我军建成作战实验室后，',
         '北岭按装甲进攻的节奏安排基洛夫空袭。'),
        ('越线后对岸反扑','突破西岸，东岸派犀牛袭击电厂。突破东岸，',
         '西岸派犀牛袭击矿车。反扑接替该方向的定时袭击。'),
    )
    if getattr(cls,'player_oil',()):
        wells = sorted((p for _,_,n,p,_ in m.objects if n=='CAOILD' and project(*p,m.w) in cls.player_oil),
                       key=lambda p:project(*p,m.w)[0])
        for group,right in ((wells[:4],False),(wells[4:],True)):
            mark(center(group[-1 if right else 0],'CAOILD'),f'中立油井 × {len(group)}',gold,right)
    if cls.variant=='rich-escort':
        topics = (
            ('新开盟军战役，选中等难度',f'后方新增 {len(wells)} 座中立油井，可按需派工程师占领。',
             '正常发展布防，先别打敌方重工、矿区和电厂。'),
            ('两岸护航能否各自出发','每队需要三辆犀牛和一辆防空履带车。',
             '看前两队能否各自配齐，留意两岸的进攻间隔。'),
            ('北岭天启能否分两轮跟进','磁能坦克按时到位，北岭才请求天启。',
             '超时由西岸双 V3 支援，日志会区分两种情况。'),
        )
    if intercept_test:
        topics = (
            ('先守住南岸','敌军有多座重工，开局六波之后还会继续出兵。',
             '稳住基地后，自选兵种和突破方向。'),
            ('利用守军调动的时机','西岸外线遇袭会派出巡逻队，前哨损失还会引来增援。',
             '可以在一侧佯攻，趁守军离开时转向另一侧。'),
            ('把突破口变成落脚点','被摧毁的前沿巨炮不会重建，适合在清出的空地整队维修。',
             '打击重工能暂时削弱补防，留意敌军重建。'),
        )
    if fleet_test:
        topics = (
            ('先守住南岸','盟军新战役，选中等。后方新油井可派工程师占领。',
             '正常发展布防。先保留敌方重工和电厂。'),
            ('海豚试探外围神盾','从船厂派一只海豚，沿岸攻击神盾。',
             '看能否连续清场，留意驱逐舰是否接敌。'),
            ('航母突入西岸内湖','尽量从西湾把一批航母传到金圈附近。',
             '尝试攻击巨炮。舰队被拦在途中也算结果。'),
        )
    if sector:
        local_alarm = getattr(cls,'escort_alarm',False)
        gather = rally_test or any(o.gather_before_attack for o in cls.production.assaults)
        one_batch = all(not g.reinforce for g in cls.production.guards if g.factory=='NAYARD')
        topics = (
            ('守住南岸，留出机动兵力',
             '派工程师占领后方的中立油井。两岸的犀牛和 V3 将尝试集合。' if gather else
             '后方两组中立油井可派工程师占领。留意两岸的犀牛和 V3，',
             '留意北岭的磁能坦克。建成作战实验室后，还要防备飞艇。' if gather else
             '西岸攻坚队配合北岭磁能坦克，东岸攻坚队配合天启。'),
            ('牵制西岸守军，留意东岸反扑','西岸越线后，两队犀牛会赶往前沿炮群。',
             '东岸双 V3 和犀牛会进攻防线，留意电厂。攻东岸时要保护矿车。')
            if 14 in cls.flank_clear_defenses else
            ('牵制炮群守军，留意对岸反扑','攻西岸时，东岸会派犀牛和 V3 打电厂。攻东岸时，',
             '西岸会派犀牛打矿车。也可先打海上神盾，为空袭开路。'),
            ('突破内湖护航圈','四座内湖都有潜艇、驱逐舰和海蝎，外湾船厂无法向湖里补船。',
             '可先传驱逐舰清潜艇，再用航母压制防空、轰击巨炮。')
            if lake_test else
            ('利用海上和陆上的缺口',
             '海湾护卫舰也能报警。当地有船厂和雷达时，可增派潜艇和海蝎。' if local_alarm else
             '外围神盾遇袭，当地船厂会接到潜艇和海蝎的巡逻订单。',
             '每湾只造一批巡逻舰。要压低陆路攻势，可优先拆重工。' if one_batch
             else '拆船厂或重工可拖慢补防。前沿巨炮被毁后不会重建。'),
        )
    if air_test:
        topics = (
            ('新开盟军战役，选中等难度','正常守住南岸。开局已有一座机场，再建一座，',
             '造齐八架黑鹰。保留敌方电力、舰艇和前沿防空。'),
            ('瞄准中路前沿的左炮','找中路正面偏左、并排的两门巨炮。',
             '打金圈里的左炮，先别用航母清场。'),
            ('八架同时直飞，只打一轮','选中八架满弹黑鹰，直接点同一门巨炮。留意是否投弹、',
             '炮有没有掉血、几架返航。返航或全灭后再等约 10 秒。'),
        )
        # The preview uses 12 pixels per UV column in the export pipeline.
        sx,sy = pixels(m,target,preview.width//m.local[2],True)
        page.paste(preview.crop((sx-72,sy-56,sx+128,sy+62)), (1120,490))
        d.rectangle((1120,490,1319,607),outline=muted,width=1)
        for radius,color,width in ((13,ink,5),(13,gold,3)):
            d.ellipse((1192-radius,546-radius,1192+radius,546+radius),outline=color,width=width)
        d.polygon([(1185,522),(1199,522),(1192,532)],fill=gold,outline=ink)
    if lake_screen:
        topics = (
            ('守住南岸，准备超时空传送','派工程师占领中立油井。留意两岸集合的犀牛和 V3，',
             '建成作战实验室后还要防备飞艇。'),
            ('先用驱逐舰试探内湖','四座内湖任选一座。部分潜艇会出击，海蝎会拦截反潜机。',
             '外湾船厂无法向湖内补船，可以分批消耗守军。'),
            ('再传航母，试打岸边巨炮','尝试先清神盾，或直接攻击巨炮。留意舰载机起飞后，',
             '近处海蝎是否转打船体，远处海蝎能否继续对空。'),
        )
    elif watch:
        topics = (
            ('先守住南岸入口','自行占井、建作战实验室，观察两轮飞艇和正面装甲。',
             '金圈是集合点。留意犀牛能否等到 V3 再进攻。'),
            ('从西岸试探炮群','沿自选路线进攻，留意开局驻军和常备队如何接战。',
             '可以佯攻、绕行或撤回维修，观察守军是否离岗。'),
            ('留意东岸反扑','越线后，东岸会派两辆犀牛和两辆 V3 集合。',
             '保留敌方重工。有余力再越过东岸，观察西岸袭矿。'),
        )
    elif rally_test:
        topics = (
            ('先守住南岸入口','派工程师占领后方油井。金圈标出敌军的集合点。',
             '建成作战实验室后，留意飞艇是否和正面犀牛一起接战。'),
            ('再向两岸试探','越过西岸防线，观察东岸双 V3 和犀牛能否一起抵近入口。',
             '越过东岸防线后，西岸会集结四辆犀牛反扑矿区。'),
            ('保留观察时间','先保留敌方重工，等两轮空袭和两岸反扑队接战。',
             '两处越线可分开进行。无需拆掉基地或通关。'),
        )
    for i,(heading,one,two) in enumerate(topics):
        y = 332+i*145
        d.line((x,y,1320,y),'#304d60',2)
        text(x,y+36,f'0{i+1}',21,mint,True)
        text(x+48,y+36,heading,24,white,True)
        text(x,y+81,one,20,muted)
        text(x,y+114,two,20,muted)
    note = ('28 辆原驻军保留警戒，观察天启和护航队能否更早出击。'
            if cls.variant=='rich-sortie' else '工厂下单后还需生产和行军，实际接战时间待验证。')
    if cls.variant=='rich-escort':
        note = '按上局速度约 18 分钟即可停。提前战败、报错或持续卡顿也可停。'
    if air_test:
        note = '本轮到此即可结束，无需通关。若报错或持续卡顿可提前停止。'
    if fleet_test:
        note = '航母接战后再看半分钟。全灭、受阻或满 18 分钟即可停。'
    if intercept_test:
        note = '图上标出的是敌方活动区域，进攻路线由你选择。'
    if sector:
        note = ('接战后可停。满 18 分钟、战败、持续卡顿或报错也可停。' if rally_test else
                '敌方基地各自生产。佯攻、换线和撤回维修都可以灵活使用。')
    if lake_screen:
        note = '首轮舰载机返航后再看 15 秒。舰队受阻或本局满 18 分钟也可停。'
    text(x,812,note,19,mint)
    return page


def intercept_chart(m, cls, preview):
    """Project the observed IFV stops and the two candidate patrols on one grid."""
    from ra2map.terrain import xy
    from missions.levels.bay_patrols import PATROL_POINTS
    from missions.simulation.ground import route
    from missions.validators.common import inspect_layout

    ink,white,muted = '#0b1e2e','#f2f8ff','#b2c8d6'
    mint,gold,old = '#57ffcd','#ffca62','#b2bad6'
    page = Image.new('RGB',(1360,842),ink)
    d = ImageDraw.Draw(page)
    def text(x,y,value,size=20,color=white,bold=False,anchor='lm'):
        d.text((x,y),value,font=font(size,bold),fill=color,anchor=anchor)

    text(38,52,'西岸截击',40,white,True)
    text(246,57,'南湾防线    /    光棱车队的抢修位置',25,muted)
    text(1320,56,'旧局观测   ×   新版离线寻路',21,mint,True,'rm')
    d.line((38,103,1320,103),'#365368',2)
    left,top = 38,132
    scale = preview.width//m.local[2]
    x0,y0 = pixels(m,xy(23,78,m.w),scale,True)
    crop = preview.crop((x0,y0,x0+43*scale,y0+34*scale)).resize((860,680),Image.Resampling.LANCZOS)
    page.paste(Image.blend(crop,Image.new(crop.mode,crop.size,ink),.4),(left,top))
    def pos(p):
        u,v = project(*p,m.w)
        return left+round((u-23)*20),top+round((v-78)*20)

    layout = inspect_layout(m,sections(m),cls)
    clear = layout.land-layout.occupied
    reserve = next(g for g in cls.production.guards if g.destination==60)
    primary = cls.perimeter_patrols[14].route
    tracks = [(old,[xy(*PATROL_POINTS[i],m.w) for i in primary]),
              (mint,[m.wp[i] for i in primary]),
              (gold,[m.wp[i] for i in (reserve.destination,*reserve.via)])]
    for color,points in tracks:
        for a,b in zip(points,points[1:]+points[:1]):
            line = [pos(p) for p in route(clear,a,b,0)]
            d.line(line,ink,8,joint='curve')
            d.line(line,color,4,joint='curve')
        for point in points:
            x,y = pos(point)
            d.ellipse((x-8,y-8,x+8,y+8),color,ink,3)
    x,y = pos(xy(*reserve.on_loss[1:],m.w))
    d.polygon([(x,y-13),(x+13,y),(x,y+13),(x-13,y)],gold,ink,3)
    # Same western IFV, three distinct cells in RA2-20270102-015350-470397.
    for label,u,v in [('A',57,94),('B',51.5,101.5),('C',56,105)]:
        x,y = pos(xy(u,v,m.w))
        d.ellipse((x-15,y-15,x+15,y+15),white,ink,2)
        text(x,y,label,18,ink,True,'mm')

    x = 937
    text(x,154,'两路守军从哪里来',26,white,True)
    for i,(color,heading,detail) in enumerate([
            (old,'原外线巡逻','车队停在矿区时，犀牛已转向西北。'),
            (mint,'矿区巡逻','外线首次越界后，三辆犀牛沿矿区折返。'),
            (gold,'南缘预备队','金色菱形处的原哨车损失后，重工接单。')]):
        y = 217+i*95
        d.line((x,y,x+36,y),color,4)
        text(x+52,y,heading,22,color,True)
        text(x,y+36,detail,18,muted)
    d.line((x,486,1320,486),'#365368',2)
    text(x,529,'上局三处停车，七次修满',25,white,True)
    for i,line in enumerate(('A    连修四辆，未见维修车掉血。','B    两辆光棱抢修时各掉了 45 血。',
                             'C    最后一次抢修前，原巡逻队已消失。')):
        text(x,586+i*40,line,19,white)
    text(x,744,'圆点是巡逻停点。路线按开局通行格估算，',18,muted)
    text(x,780,'字母标记仅记录旧局，实战可自由选路。',18,muted)
    return page


def defense_chart(m, cls):
    """Plot the northern half at the actual UV positions, including perimeter tags."""
    ink, white, muted, gold, cyan = '#0a1c2d','#f5f8fc','#acbfd2','#ffcf7a','#62e5d1'
    page = Image.new('RGB',(1680,1210),ink)
    d = ImageDraw.Draw(page)

    def text(x,y,msg,size=22,color=white,bold=False,anchor='la'):
        d.text((x,y),msg,font=font(size,bold),fill=color,anchor=anchor)

    text(38,23,'南湾防线    /    三路炮群与纵深防御',42,white,True)
    version = cls.title if getattr(cls,'rounds',None) else 'AI 富资金版'
    text(1640,40,version+'     ·     开局满电     ·     离线检查',23,cyan,True,'ra')
    text(40,92,'金色区域为前沿巨炮射程，颜色越浓，覆盖越多。法国与当地苏军分开供电，共同守住三路。',23,muted)
    scale = 16
    rows = 112 if cls.perimeter_patrols else 101
    chart = Image.new('RGB',(156*scale,rows*scale),'#102b49')
    pen = ImageDraw.Draw(chart)
    pt = lambda p: pixels(m,p,scale,True)
    colors = {'NALASR':'#ffab6d','TESLA':'#ff536b','NAFLAK':'#bda0ff','NAPOWR':cyan,
              'GTGCAN':'#ffda55','NASAM':'#76daff','GAPOWR':cyan,'ATESLA':'#f4a9ee'}
    for p,t in m.tiles.items():
        x,y = pt(p)
        if y>chart.height+8 or m.kind(p)=='water':
            continue
        fill = '#28435a' if t['level'] or m.kind(p) in ('cliff','shore') else '#3e5a70'
        if m.kind(p)=='road':
            fill = '#7494a9'
        pen.polygon(((x-8,y),(x,y-8),(x+8,y),(x,y+8)),fill)
    for p in m.overlay:
        x,y = pt(p)
        pen.ellipse((x-4,y-4,x+4,y+4),'#91866f')
    for key in sections(m)('CellTags'):
        x,y = pt(cell(key))
        pen.ellipse((x-4,y-4,x+4,y+4),'#ffdf7c')
    houses = {h+' House' for h in cls.enemy_countries}
    r = round(GROUND['GTGCAN']*scale/sqrt(2))
    blind = round(MIN_RANGE['GTGCAN']*scale/sqrt(2))
    ring = Image.new('L',(2*r+1,2*r+1))
    brush = ImageDraw.Draw(ring)
    brush.ellipse((0,0,2*r,2*r),fill=19,outline=95,width=2)
    brush.ellipse((r-blind,r-blind,r+blind,r+blind),fill=0)
    lanes = Counter()
    for _,h,n,p,_ in m.objects:
        if h in houses and n=='GTGCAN':
            u,v = project(*p,m.w)
            if v>=70:
                lanes[cls.owner_at('Russians',u)] += 1
                x,y = pt(center(p,n))
                chart.paste(colors[n],(x-r,y-r,x+r+1,y+r+1),ring)
    count,roles = Counter(),Counter()
    for kind,h,n,p,row in sorted(m.objects,key=lambda row:row[2]=='GTGCAN'):
        if h not in houses:
            continue
        if kind!='Structures':
            if row[-2:]==['0','0']:
                role = n if n in ('AEGIS','SUB','DEST','HYD') else row[6]
                roles[role] += 1
                x,y = pt(p)
                if role=='AEGIS':
                    pen.polygon(((x-12,y),(x,y-7),(x+12,y),(x+6,y+7),(x-6,y+7)),
                                '#61ffd0',ink,width=2)
                elif role=='HYD':
                    pen.polygon(((x,y-10),(x+9,y),(x,y+10),(x-9,y)),'#e8a5ff',ink,width=2)
                elif role in ('SUB','DEST'):
                    color = '#ff9966' if role=='SUB' else '#eced99'
                    pen.ellipse((x-8,y-8,x+8,y+8),color,ink,width=2)
                elif role=='Area Guard':
                    pen.polygon(((x-9,y-8),(x+9,y-8),(x,y+10)),'#86ddff',ink,width=2)
                else:
                    pen.rectangle((x-5,y-5,x+5,y+5),white,ink,width=2)
            continue
        count[n] += 1
        x,y = pt(center(p,n))
        r = {'TESLA':10,'ATESLA':10,'NAFLAK':8,'NASAM':9,'NAPOWR':6,'GAPOWR':6,'NALASR':5}.get(n,12)
        bounds = (x-r,y-r,x+r,y+r)
        if n=='GTGCAN':
            pen.ellipse((x-13,y-13,x+13,y+13),colors[n],ink,width=3)
            pen.line((x,y,x-4,y+16),ink,width=6)
        elif n in ('TESLA','ATESLA'):
            pen.polygon(((x-r,y),(x,y-r),(x+r,y),(x,y+r)),colors[n],ink,width=2)
        elif n in ('NALASR','NAFLAK','NASAM'):
            pen.ellipse(bounds,colors[n],ink,width=2)
        else:
            pen.rectangle(bounds,colors.get(n,gold if h=='French House' else '#1b3146'),ink,width=2)
    for _,h,n,p,_ in m.objects:
        if h=='French House' and n=='GACNST':
            x,y = pt(center(p,n))
            pen.text((x,y-24),'法国建造厂',fill=gold,font=font(32,True),anchor='mb',stroke_width=6,stroke_fill=ink)
    for x,h,label in ((490,'Arabs','西路'),(1250,'Russians','中路'),(1860,'Confederation','东路')):
        pen.text((x,chart.height-116),f'{label}   {lanes[h]} 门',fill=gold,font=font(36,True),anchor='mm',stroke_width=7,stroke_fill=ink)
    for wp,label in [(7,'西岸核电'),(8,'东岸核电'),(9,'北岭核电'),(10,'实验室')]:
        x,y = pt(m.wp[wp])
        pen.ellipse((x-13,y-13,x+13,y+13),gold,ink,width=4)
        pen.text((x,y-22),label,fill=white,font=font(34,True),anchor='mb',stroke_width=6,stroke_fill=ink)
    width = round(808*156/rows)
    left = 40+(1248-width)//2
    page.paste(chart.resize((width,808),Image.Resampling.LANCZOS),(left,130))
    d.rectangle((left,130,left+width-1,937),outline='#496576',width=2)
    x = 1320
    text(x,150,'固定工事',24,muted,True)
    text(x,190,str(sum(count[n] for n in GROUND|AIR))+' 座',42,white,True)
    for i,(n,label) in enumerate([('GTGCAN','巨炮'),('ATESLA','光棱塔'),('TESLA','磁暴线圈'),
                                  ('NALASR','哨戒炮'),('NASAM','爱国者'),('NAFLAK','防空炮')]):
        y = 250+i*35
        color = colors[n]
        d.ellipse((x,y+8,x+16,y+24),color)
        text(x+32,y,label,22)
        text(1640,y,str(count[n]),23,color,True,'ra')
    text(x,472,'黄色点线为警戒区',21,gold)
    d.rectangle((x+2,521,x+14,533),white)
    d.polygon(((x,557),(x+16,557),(x+8,571)),'#86ddff')
    text(x+32,511,'新增常驻    '+str(roles['Guard'])+' 个单位',21,muted)
    text(x+32,547,'新增预备    '+str(roles['Area Guard'])+' 个单位',21,muted)
    d.ellipse((x,592,x+16,604),'#61ffd0')
    text(x+32,582,'神盾巡洋舰    '+str(roles['AEGIS'])+' 艘',21,muted)
    text(x,622,'开局电力余量',24,white,True)
    supply = {h:total-load for h,load,total in power(m,cls)}
    names = [('Arabs','西岸'),('Confederation','东岸'),('Russians','北岭'),('French','法国')]
    for i,(h,label) in enumerate(names):
        y = 658+i*46
        text(x,y,label,21,muted)
        d.rectangle((x+67,y+10,x+204,y+21),'#193e53')
        d.rectangle((x+67,y+10,x+67+round(137*max(0,supply[h])/max(1,*supply.values())),y+21),cyan)
        text(1640,y,f'+{supply[h]}',22,cyan,True,'ra')
    if roles['SUB']:
        text(x,854,f'橙色潜艇 {roles["SUB"]} 艘    黄点驱逐舰 {roles["DEST"]} 艘',18,muted)
        if roles['HYD']:
            text(x,887,f'紫色菱形为常驻海蝎，共 {roles["HYD"]} 艘',18,'#e8a5ff')
    else:
        text(x,854,'青色方块为普通电厂',19,muted)
    tank,flight,direct = audit(m,cls)
    result = stress(m,cls)
    double,triple = result['prism loss 2'],result['prism loss 3']
    offline = max(result[h+' offline']['prism'] for h,_ in names)
    d.line((40,954,1640,954),fill='#345165',width=2)
    for i,(title,subtitle) in enumerate([
            ('光棱坦克可避开火力攻击的工事',f"满电 {result['prism after road alarm'].total()} 座     任一家停电最多 {offline} 座"),
            ('出现光棱突破口的拆炮组合',f"拆两门 {double['breaches']} / {double['tested']:,}    拆三门 {triple['breaches']} / {triple['tested']:,}"),
            ('可避开火力的工业与核电目标',f"灰熊 {result['intact']['tank']} / {len(tank)}    黑鹰绕飞 {result['intact']['air']} / {len(flight)}")]):
        x = (40,620,1110)[i]
        text(x,968,title,24,gold,True)
        text(x,1017,subtitle,21,white,True)
    text(40,1092,f"黑鹰攻击任一巨炮，投弹位置至少有 {result['GTGCAN']['min_release']} 座防空设施同时覆盖。直飞矿厂、重工或核电厂沿途至少进入 {min(direct.values())} 座防空设施射程。",22,muted)
    text(40,1138,'仅计算开局固定火力和可通行地格。转向、射击时机、机动部队、重建和实际战损待实机确认。',21,muted)
    return page
