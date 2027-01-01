"""Operations sheet and opening defenses read from the actual campaign export."""
from collections import Counter
from math import sqrt
from PIL import Image, ImageDraw

from ra2map.maplib import cell, project
from ra2map.render_minimap import center, pixels
from missions.defense_audit import AIR, GROUND, MIN_RANGE, audit, power, stress
from missions.levels.rich_start import EAST, NORTH, WEST
from missions.rendering.briefing import font
from missions.validators.common import sections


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
    text(240,56,cls.title,25,gold,True)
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
    outer = {k for k,row in sec('Tags').items() if row.split(',')[1] in ('Intercept 14 1','Intercept 15 1')}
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
    if cls.perimeter_patrols:
        mark(m.wp[26],'上局抢修点',mint,False)
        reactor = next(p for _,_,n,p,_ in m.objects if n=='NAPOWR' and p==(93,194))
        mark(center(reactor,'NAPOWR'),'电厂与爱国者',mint)
    else:
        mark(m.wp[cls.rounds[0].waypoint],'先遣汇合点',mint,False)
    d.line((40,812,72,812),mint,4)
    text(83,812,'两岸外线',18,mint,True)
    text(205,812,'穿过标线会引发本地拦截和对岸反扑。',18,muted)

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
    if cls.perimeter_patrols:
        guns = sum(n=='GTGCAN' for _,_,n,_,_ in m.objects)
        topics = (
            ('先用间谍探路','越过外线会启动装甲巡逻。内圈还有警犬，',
             '清掉第一队后，当地工厂仍会接到补防订单。'),
            ('沿西岸推进',f'三路共 {guns} 门巨炮。试用闪电风暴打开缺口，',
             '带维修车和光棱坦克，观察在老位置能否安全抢修。'),
            ('复查上局中断位置','如能进入西岸腹地，连续拆掉标出的电厂和爱国者，',
             '再交战 30 秒，观察游戏能否继续运行。'),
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
    if cls.perimeter_patrols:
        note = '若车队被拦住或游戏报错，可提前结束本次测试。'
    text(x,812,note,19,mint)
    return page


def defense_chart(m, cls):
    """Plot the northern half at the actual UV positions, including perimeter tags."""
    ink, white, muted, gold, cyan = '#0a1c2d','#f5f8fc','#acbfd2','#ffcf7a','#62e5d1'
    page = Image.new('RGB',(1680,1210),ink)
    d = ImageDraw.Draw(page)

    def text(x,y,msg,size=22,color=white,bold=False,anchor='la'):
        d.text((x,y),msg,font=font(size,bold),fill=color,anchor=anchor)

    text(38,23,'南湾防线    /    三路炮群与纵深防御',42,white,True)
    version = cls.title if cls.variant in ('rich-assault','rich-sortie','rich-defense') else 'AI 富资金版'
    text(1640,40,version+'     ·     开局满电     ·     离线检查',23,cyan,True,'ra')
    text(40,92,'金色区域为前沿巨炮射程，颜色越浓，覆盖越多。法国与当地苏军分开供电，共同守住三路。',23,muted)
    scale = 16
    chart = Image.new('RGB',(156*scale,101*scale),'#102b49')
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
                role = 'AEGIS' if n=='AEGIS' else row[6]
                roles[role] += 1
                x,y = pt(p)
                if role=='AEGIS':
                    pen.polygon(((x-12,y),(x,y-7),(x+12,y),(x+6,y+7),(x-6,y+7)),
                                '#61ffd0',ink,width=2)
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
        pen.text((x,1500),f'{label}   {lanes[h]} 门',fill=gold,font=font(36,True),anchor='mm',stroke_width=7,stroke_fill=ink)
    for wp,label in [(7,'西岸核电'),(8,'东岸核电'),(9,'北岭核电'),(10,'实验室')]:
        x,y = pt(m.wp[wp])
        pen.ellipse((x-13,y-13,x+13,y+13),gold,ink,width=4)
        pen.text((x,y-22),label,fill=white,font=font(34,True),anchor='mb',stroke_width=6,stroke_fill=ink)
    page.paste(chart.resize((1248,808),Image.Resampling.LANCZOS),(40,130))
    d.rectangle((40,130,1287,937),outline='#496576',width=2)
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


def combat_chart(m,stats,results):
    """Show independently exposed guns, never a summed kill count for one sortie."""
    from missions.combat_audit import LANES, network, screen

    ink, panel, blue = '#091c2a','#102c3f','#1e4155'
    white, gray, mint, gold = '#eff8fc','#b1ceda','#57debf','#ffd187'
    page = Image.new('RGB',(1520,1030),ink)
    d = ImageDraw.Draw(page)

    def label(x,y,msg,size=22,color=white,bold=False,anchor='lm'):
        d.text((x,y),str(msg),font=font(size,bold),fill=color,anchor=anchor)

    ships,tracks = screen(m,network(m))
    label(48,59,'南湾防线    /    集群攻坚推演',43,white,True)
    label(1470,60,'AI 富资金版     ·     开局满电     ·     离线模型',23,mint,True,'rm')
    label(49,118,f'新增 {len(ships)} 艘神盾巡洋舰、{len(tracks)} 辆防空履带车。每路 12 门前沿巨炮，每门分别测试 37 条航线。',24,gray)
    d.rectangle((46,162,936,591),panel)
    label(73,205,'黑鹰集中攻击一门满血巨炮',27,white,True)
    label(907,206,'存在可拆航线的炮位数',20,gray,False,'rm')
    colors = ('#ffc87c','#83c1fa','#ed9685')
    for i,name in enumerate(LANES):
        label(325+i*195,258,name,20,colors[i],True,'mm')
    label(875,258,'合计',20,gray,True,'mm')
    rows = [('改前 · 8 架',stats['原布防']), ('本版 · 8 架',stats[8]),
            ('16 架',stats[16]), ('32 架',stats[32]), ('连续两轮各 8 架',stats['x2']),
            ('先攻地再出 8 架',[item[3] for item in results])]
    for j,(title,counts) in enumerate(rows):
        y = 306+j*49
        label(73,y,title,20,mint if j==1 else white,j==1)
        for i,n in enumerate(counts):
            x = 247+i*195
            for k in range(12):
                a = x+k*11
                d.rectangle((a,y-10,a+7,y+10),colors[i] if k<n else blue)
            label(x+151,y,n,20,colors[i] if n else mint,True,'mm')
        label(877,y,f'{sum(counts)} / 36',21,mint if not sum(counts) else white,True,'mm')
    label(979,201,'8 架黑鹰能拆多少炮位',27,white,True)
    pairs = [('仅增配履带车','只加车辆'),('仅增配神盾','只加舰艇'),
             ('海陆协同',8),('协同，首击延迟增加','慢速防空'),('协同，机间距减半','密集编队')]
    for j,(title,key) in enumerate(pairs):
        y = 266+j*54
        n = sum(stats[key])
        label(980,y,title,21,gray)
        d.rectangle((1207,y-7,1404,y+7),blue)
        if n:
            d.rectangle((1207,y-7,1207+round(n*197/36),y+7),gold)
        label(1463,y,n,24,mint if not n else gold,True,'rm')
    label(980,543,'各炮位单独测试，取进攻方最有利航线。',20,gray)
    label(980,576,'地空配合先用 10 辆光棱坦克清防空车。',20,gray)
    d.line((46,626,1474,626),fill='#35576b',width=2)
    label(49,676,'光棱坦克连续推进',29,white,True)
    label(1470,676,'各路独立测试    /    连攻三波保留战损    /    不计补兵与重建',21,gray,False,'rm')
    headers = [(96,'路线'),(330,'10 辆拆掉防空车'),(623,'30 辆首轮拆炮'),(920,'3 波各 30 辆累计拆炮'),(1280,'最近距核电厂中心')]
    for x,msg in headers:
        label(x,735,msg,21,gray,False,'mm')
    for i,(_,ten,chain,_) in enumerate(results):
        y = 787+i*52
        d.rectangle((46,y-22,1474,y+22),panel)
        row = [LANES[i],str(ten.destroyed['HTK'])+' 辆',str(chain[0].destroyed['GTGCAN'])+' 门',
               str(sum(w.destroyed['GTGCAN'] for w in chain))+' 门',f'{min(w.closest for w in chain):.1f} 格']
        for j,((x,_),msg) in enumerate(zip(headers,row)):
            label(x,y,msg,23,colors[i] if not j else white,True,'mm')
    label(48,953,'推演假设    黑鹰每架按一次有效命中计算，间隔 6 帧。光棱坦克射程 10 格，巨炮射程 15 格，近身 3 格为盲区。',20,gray)
    label(48,992,'待实机确认    舰艇选敌、巨炮转向与命中、预备队出动、补防速度，以及密集交战时的流畅性。',20,gold)
    return page


def screen_chart(m, results):
    """UV positions and independent two-ship loss scenarios, no map writes."""
    from itertools import combinations
    from ra2map.terrain import uv

    navy,card,muted,white = '#0b2031','#122f42','#a5c1cf','#f0f6fa'
    aqua,gold = '#61dfc8','#ffd080'
    page = Image.new('RGB',(1320,805),navy)
    d = ImageDraw.Draw(page)

    def text(x,y,msg,sz=20,color=white,bold=False,anchor='lm'):
        d.text((x,y),msg,fill=color,font=font(sz,bold),anchor=anchor)

    text(42,51,'南湾东岸   /   神盾舰位对照',36,white,True)
    text(1274,53,'富资金版   ·   离线推演',22,aqua,True,'rm')
    text(44,104,'四舰中任选两艘失守。表内数字为 8 架黑鹰集中攻击时，一轮能拆掉的巨炮候选数。每个目标独立推演。',21,muted)
    for left,right in ((40,548),(566,1280)):
        d.rounded_rectangle((left,150,right,665),16,card)
    text(65,190,'双舰调位示意',25,white,True)
    text(520,190,'预览坐标 UV',18,muted,False,'rm')

    def point(u,v):
        return 101+57*(u-130),258+39*(v-81)

    for u in range(130,138):
        x,_ = point(u,81)
        d.line((x,244,x,553),'#234657')
        text(x,577,str(u),16,muted,False,'mm')
    for v in range(81,89):
        _,y = point(130,v)
        d.line((85,y,515,y),'#234657')
        text(67,y,str(v),16,muted,False,'mm')
    orig,new = results[0][0],results[-1][0]
    for i,(p,q) in enumerate(zip(orig,new)):
        x,y = point(*uv(p,m.w))
        a,b = point(*uv(q,m.w))
        if p!=q:
            d.line((x,y,a,b),gold,3)
            d.ellipse((x-17,y-17,x+17,y+17),card,outline=gold,width=2)
            text(x,y,'ABCD'[i],18,gold,True,'mm')
        d.ellipse((a-18,b-18,a+18,b+18),aqua if p==q else gold)
        text(a,b,'ABCD'[i],19,navy,True,'mm')
    text(65,625,'A、B 不动',19,aqua,True)
    text(195,625,'C、D 从空心点移至实心点',19,gold)
    text(591,190,'按损失舰艇分组',25,white,True)
    text(1252,190,'每列为一种假设',18,muted,False,'rm')
    for j,key in enumerate(combinations('ABCD',2)):
        text(787+j*83,241,'+'.join(key),18,muted,True,'mm')
    for k,title in enumerate(('原航线','新航线')):
        for i,(four,standard,extra) in enumerate(results):
            y = 290+k*181+i*53
            text(592,y,title if i==0 else '',17,muted)
            text(676,y,('原位','调一艘','调两艘')[i],18,white,i==2)
            for j,lost in enumerate(combinations(four,2)):
                x = 787+j*83
                n = len((standard,extra)[k][lost])
                d.rounded_rectangle((x-37,y-22,x+37,y+22),6,'#154949' if not n else '#754330' if n>=3 else '#524438')
                text(x,y,str(n),23,gold if n else aqua,True,'mm')
    text(591,630,'调一艘时仅将 C 移到 (134, 88)，D 保持原位。',18,muted)
    text(43,712,'原航线按 3,730 组目标与路线组合计算，另用 4,365 组新航线复核。零表示单轮不能拆炮，巨炮仍可能受伤。',20,white)
    text(43,757,'假定剩余舰艇驻守原位，防空首伤延迟 52 帧。连续袭舰、地面拆防空车和实际转火会改变结果。',19,muted)
    return page



def candidate_chart(m,rows,total,tracks,flak,moves,cruiser):
    """Show the front and the held-out routes. Coordinates are projected UV."""
    from ra2map.terrain import uv

    navy,card,muted,white = '#0b2031','#122f42','#a5c1cf','#f0f6fa'
    aqua,gold,rose = '#69efcb','#ffcf68','#ff8670'
    page = Image.new('RGB',(1320,970),navy)
    d = ImageDraw.Draw(page)

    def text(x,y,msg,sz=20,color=white,bold=False,anchor='lm'):
        d.text((x,y),msg,fill=color,font=font(sz,bold),anchor=anchor)

    def point(u,v):
        return round(23+u*8),round(148+(v-60)*8)

    text(42,50,'南湾防线   /   八机突入对照',36,white,True)
    text(1276,52,'富资金版   ·   离线候选，未替换正式图',22,aqua,True,'rm')
    text(43,105,'防线局部',22,white,True)
    text(212,105,'■  新增防空炮 × 5',19,gold,True)
    text(437,105,'●  新增防空车 × 9',19,aqua,True)
    text(660,105,'◆  神盾增设 1 艘，调动 2 艘',19,rose,True)
    text(1277,105,'浅色小点为原有防空，空心方块为巨炮',17,muted,False,'rm')
    d.rectangle((40,145,1280,546),'#10364e')
    for p in m.tiles:
        u,v = uv(p,m.w)
        if 2.5<=u<=156.5 and 60<=v<=109 and m.kind(p)!='water':
            x,y = point(u,v)
            d.polygon([(x-4,y),(x,y-4),(x+4,y),(x,y+4)],'#305255')
    for k,h,n,p,_ in m.objects:
        if n not in ('NAFLAK','NASAM','HTK','AEGIS','GTGCAN'):
            continue
        u,v = uv(p,m.w)
        if 60<=v<=109:
            x,y = point(u,v)
            if n=='GTGCAN':
                d.rectangle((x-3,y-3,x+3,y+3),outline='#b3bdc2')
            else:
                d.ellipse((x-2,y-2,x+2,y+2),'#90afb8')
    for u,v in tracks:
        x,y = point(u,v)
        d.ellipse((x-7,y-7,x+7,y+7),aqua,navy,2)
    for u,v in flak:
        x,y = point(u,v)
        d.rectangle((x-7,y-7,x+7,y+7),gold,navy,2)
    for old,new in moves.items():
        x,y = point(*old)
        d.line((x,y,*point(*new)),rose,3)
        d.ellipse((x-5,y-5,x+5,y+5),navy,rose,2)
    for post in (*moves.values(),cruiser):
        x,y = point(*post)
        d.polygon([(x-9,y),(x,y-9),(x+9,y),(x,y+9)],rose,navy,width=2)
    for u,label in ((31,'西岸'),(80,'北岭'),(124,'东岸')):
        x,y = point(u,64)
        d.rounded_rectangle((x-39,y-18,x+39,y+18),7,navy)
        text(x,y,label,18,white,True,'mm')

    text(42,587,'可被八架黑鹰一轮拆除的目标数',25,white,True)
    text(1277,587,f'独立复核   /   {total:,} 组目标与航线',19,muted,False,'rm')
    d.rounded_rectangle((40,620,1280,852),14,card)
    text(66,649,'开局布防',19,muted)
    for j in range(5):
        text(491+168*j,649,f'间隔 {j+2} 帧',18,muted,True,'mm')
    for i,title in enumerate(('当前正式图','调舰、增舰和增设防空车','再加五座固定防空炮')):
        y = 700+55*i
        text(65,y,title,21,white,i==2)
        for j,n in enumerate(rows[i]):
            x = 491+168*j
            d.rounded_rectangle((x-74,y-22,x+74,y+22),6,'#154949' if not n else '#583f35')
            text(x,y,str(n),24,aqua if not n else gold,True,'mm')
    text(43,891,'逐个检查 60 门巨炮和 3 座核电厂。每个目标独立推演，包含东岸四舰损失 0 至 2 艘的情况。',20,white)
    text(43,930,'防空首伤按 52 帧，换靶按 12 帧估算。零表示未找到一轮拆除路线，仍可能投弹或在连续进攻后攻破。',19,muted)
    return page
