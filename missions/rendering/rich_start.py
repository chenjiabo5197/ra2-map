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
    if cls.perimeter_patrols:
        # Use the same cannon for the overview and the close-up. Its twin
        # to the east is only two UV columns away.
        target = next(center(p,n) for _,_,n,p,_ in m.objects
                      if n=='GTGCAN' and project(*p,m.w)==(78,97))
        mark(m.wp[26],'西岸前哨',mint,False)
        mark(target,'空袭目标',gold,False)
        mark(m.wp[30],'东岸前哨',mint)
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
    if cls.perimeter_patrols:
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
        note = '本轮到此即可结束，无需通关。若报错或持续卡顿可提前停止。'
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
