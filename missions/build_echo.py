"""Build and verify the standalone mission and draw its briefing from the exported file."""
import heapq
import os
import tempfile
from collections import Counter
from copy import copy
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from ra2map import maplib as ml, render_minimap as rm
from .snow_echo import FOUNDATIONS, Mission, box
from .registry import add_modes, select
from .verify_echo import checked_generate, around, wide_track

INK = '#102637'
MUTED = '#abc3d0'
WHITE = '#f2f7f9'
BLUE = '#0c609c'
RED = '#ac292e'
GOLD = '#ffcb73'
FONT = Path(os.environ.get('WINDIR','C:/Windows')) / 'Fonts'


@lru_cache(maxsize=40)
def font(size, bold=False):
    return ImageFont.truetype(str(FONT/('msyhbd.ttc' if bold else 'msyh.ttc')),size)


def road_path(m, nodes):
    # These polylines illustrate the waypoints. They do not predict the game AI.
    blocked = set(m.terrain)
    for section,_,name,p,_ in m.objects:
        if section=='Structures':
            blocked.update(box(*p,*FOUNDATIONS[name]))
    legal = {p for p in m.tiles if m.inside(p) and m.tiles[p]['level']==0
             and m.kind(p) not in ('cliff','shore','water')} - blocked
    wide = wide_track(legal) if m.w > Mission.width else legal
    path = []
    for a,b in zip(nodes,nodes[1:]):
        start,goal = m.wp[a],m.wp[b]
        corridor = wide if start in wide and goal in wide else legal
        q = [(0,start)]
        via,cost = {start:None},{start:0}
        while q:
            d,p = heapq.heappop(q)
            if p==goal:
                break
            if d>cost[p]:
                continue
            for n in around(p):
                if n not in corridor:
                    continue
                score = d + (7 if m.kind(n)=='road' else 10)
                if m.w > Mission.width:
                    # Break ties in favour of a straighter route between waypoints.
                    dx,dy = goal[0]-start[0],goal[1]-start[1]
                    score += abs((n[0]-start[0])*dy-(n[1]-start[1])*dx) / (abs(dx)+abs(dy))
                if score<cost.get(n,float('inf')):
                    cost[n]=score
                    via[n]=p
                    heapq.heappush(q,(score,n))
        segment = []
        p = goal
        while p!=start:
            segment.append(p)
            p = via[p]
        if not path:
            path.append(start)
        path.extend(reversed(segment))
    return path


def trial_label(m):
    # Read the switch from the artifact that is being drawn.
    basic = dict(ml.entries(m.sec['Basic']))
    if 'Breach14,0' in m.sec['VariableNames']:
        return '三线反击  C    /    两岸协同攻坚'
    if basic['IgnoreGlobalAITriggers']=='yes':
        return '三线反击  A    /    屏蔽全局 AI 触发器'
    return '三线反击  B    /    允许全局 AI 触发器'


def board(m, paths, times, *, defense=False, fronts=None):
    scale=1092//m.local[2]
    large = m.w > Mission.width
    terrain = rm.render(m,scale,local=True)
    w,h = terrain.size
    ox,oy = 36,128
    right = ox+w
    left = right+38
    page = Image.new('RGB',(right+440,oy+h+66),INK)
    d = ImageDraw.Draw(page)
    def label(x,y,msg,size,fill=WHITE,bold=False,anchor='lt'):
        d.text((x,y),msg,fill=fill,font=font(size,bold),anchor=anchor)
    def line(x1,y1,x2,y2,c,width=1):
        d.line((x1,y1,x2,y2),c,width)
    def pt(p):
        x,y = rm.pixels(m,p,scale,True)
        return x+ox,y+oy
    d.rectangle((ox,38,ox+7,94),fill='#79d1dc')
    label(ox+26,38,'雪原回声',52,WHITE,True)
    label(ox+278,46,'盟军第 01 关    /    南湾防线' if defense else '盟军战役    /    第 01 关',23,'#bcdae6',True)
    subtitle = '防守反击版    ·    SOUTH BAY' if defense else 'OPERATION   SNOW ECHO'
    if large:
        subtitle = trial_label(m) if fronts else '大地图防守反击版    ·    SOUTH BAY'
    label(ox+278,80,subtitle,15,'#7eb9cb',True)
    label(right,48,'北  ↑',23,WHITE,True,'rt')
    label(right,82,f'SNOW     /     {m.w} × {m.h}',15,MUTED,True,'rt')
    page.paste(terrain,(ox,oy))
    d.rectangle((ox-1,oy-1,right,oy+h),outline='#8aafbc',width=2)
    # Sparse grid ticks give a scale without hiding individual troops.
    for i in range(0,m.local[2],5):
        x=ox+i*scale
        for y in [oy,oy+h-8]:
            line(x,y,x,y+8,'#7a919d',2)
    for i in range(0,m.local[3],5):
        y=oy+i*scale
        for x in [ox,right-8]:
            line(x,y,x+8,y,'#7a919d',2)

    for nodes in sorted(set(map(tuple,paths))):
        route=road_path(m,nodes)
        coords=[pt(p) for p in route]
        for i in range(0,len(coords)-1,3):
            seg=coords[i:min(i+3,len(coords))]
            d.line(seg,'#fff6ef',6,joint='curve')
            d.line(seg,'#be3330',3,joint='curve')
        for mark in nodes[1:-1]:
            j=route.index(m.wp[mark])
            a,b=coords[j-2],coords[j+2]
            if large and mark==11:
                a=coords[j]
            dx,dy=b[0]-a[0],b[1]-a[1]
            length=(dx*dx+dy*dy)**.5
            dx,dy=dx/length,dy/length
            x,y=coords[j]
            d.polygon([(x+dx*14,y+dy*14),(x-dx*12+dy*11,y-dy*12-dx*11),
                       (x-dx*7,y-dy*7),(x-dx*12-dy*11,y-dy*12+dx*11)],
                       '#b72a2b',WHITE,2)

    def callout(p,dx,dy,text,fill):
        x,y=pt(p)
        tx,ty=x+dx,y+dy
        width=round(d.textlength(text,font=font(20,True)))+24
        end=tx if dx>=0 else tx+width
        line(x,y,end,ty+20,WHITE,5)
        line(x,y,end,ty+20,fill,2)
        d.rounded_rectangle((tx,ty,tx+width,ty+40),7,fill,WHITE,2)
        label(tx+12,ty+19,text,20,WHITE,True,'lm')

    objectives={fields[6]:rm.center(p,name) for kind,house,name,p,fields in m.objects
                if kind=='Structures' and fields[6]!='None'}
    callout(objectives['02000000'],-167 if large else -194,-83,'01  西岸反应堆','#a8540a' if fronts else RED)
    callout(objectives['02000001'],-28,-105,'02  东岸反应堆','#823d98' if fronts else RED)
    callout(objectives['02000002'],-206,-57,'03  北岭反应堆',RED)
    callout(objectives['02000003'],34,-80,'04  作战实验室',RED if fronts else '#694081')
    if defense:
        callout(m.wp[6],-228,-30,'唯一陆路入口',BLUE)
        callout(m.wp[12],116 if large else 162,20 if large else 1,'反击援军','#00665d')
        callout(m.wp[98],137,-60,'南湾基地',BLUE)
    else:
        for typ,offset,name,col in [('GACNST',(120,-9),'盟军前哨',BLUE),('CAAIRP',(-80,-112),'中立机场','#815624')]:
            pos, = [rm.center(p,n) for k,_,n,p,_ in m.objects if n==typ]
            callout(pos,*offset,name,col)

    line(right+18,oy,right+18,oy+h,'#345367')
    def section(y,no,title):
        label(left,y,no,17,'#7bd0db',True)
        label(left+43,y-6,title,27,WHITE,True)
        line(left,y+41,page.width-34,y+41,'#375567')
    label(left,42,'战术简报',30,WHITE,True)
    label(left,84,'ALL01T    /    部署预览',16,MUTED,True)
    if defense:
        section(oy+8,'01','守住南湾')
        label(left,oy+73,'两路来敌，只守一个入口',23,GOLD,True)
        label(left,oy+117,'碉堡挡步兵，光棱塔打装甲。',20)
        label(left,oy+151,'让坦克留在塔后，保持通道畅通。',20)
        label(left,oy+207,'双矿厂开局，重工可直接造车',22,GOLD,True)
        if large:
            label(left,oy+249,'后方有三座油井和两片扩建平地。',20)
            label(left,oy+283,'建实验室前，先准备防空力量。',20)
        else:
            label(left,oy+249,'派工程师占领西南油井，',20)
            label(left,oy+283,'在后方采矿、补电、集结坦克。',20)
        section(oy+360,'02','转入反击')
        if fronts=='C':
            label(left,oy+427,f'第 {len(times)} 波后，提防两岸同时进攻',21,WHITE,True)
            label(left,oy+472,'V3 优先打防线，留机动部队出击。',20)
            label(left,oy+506,'攻西岸要护电厂，攻东岸要护矿车。',20)
            label(left,oy+540,'中路首次越线有两辆天启拦截。',20)
        elif fronts:
            label(left,oy+427,f'守住 {len(times)} 波，留意两翼装甲',21,WHITE,True)
            label(left,oy+472,'中路首次越线，会引来两辆天启。',20)
            label(left,oy+506,'拆北岭重工可削弱后续空袭。',20)
            label(left,oy+540,'反应堆可重建，摧毁记录保留。',20)
        elif large:
            label(left,oy+427,f'守住 {len(times)} 波后，迎击步兵和重装甲',21,WHITE,True)
            label(left,oy+472,'光棱和灰熊从南侧增援，趁机出击。',20)
            label(left,oy+506,'截矿、拆重工，拖慢敌军补给。',20)
            label(left,oy+540,'反应堆可重建，摧毁记录保留。',20)
        else:
            label(left,oy+427,f'敌军最多 {len(times)} 波，东西交替进攻。',21,WHITE,True)
            label(left,oy+472,'末波后，南侧增援两辆光棱坦克',20)
            label(left,oy+506,'和两辆灰熊。也可提前炸掉一侧的',20)
            label(left,oy+540,'反应堆，阻止该路后续增援。',20)
        label(left,oy+594,'摧毁三座反应堆，占领实验室。',21,GOLD,True)
        label(left,oy+635,'实验室被毁或我方全灭即失败。',19,MUTED)
    else:
        section(oy+8,'01','任务目标')
        label(left,oy+73,'摧毁三座核反应堆',23,GOLD,True)
        label(left,oy+113,'三处可按任意顺序进攻。断电后，',20)
        label(left,oy+147,'实验室外围的磁暴线圈将失去供电。',20)
        label(left,oy+204,'让工程师占领作战实验室',23,GOLD,True)
        label(left,oy+244,'保住实验室。它一旦被摧毁，',20)
        label(left,oy+278,'或我方全军覆没，任务即告失败。',20)
        section(oy+360,'02','战场判断')
        label(left,oy+425,f'敌军分两路发动 {len(times)} 波进攻。',21,WHITE,True)
        label(left,oy+470,'西侧公路离基地近，先守住农舍。',20)
        label(left,oy+504,'东侧可沿公路推进，也可抢占机场。',20)
        label(left,oy+538,'湖心小路有宝石，适合小队绕行。',20)
        label(left,oy+599,'开局有两名工程师，留一名给实验室。',19,MUTED)
    section(oy+693,'03','地图图例')
    def key(col,row,fill,text,shape):
        x,y=left+14+col*188,oy+774+row*58
        if shape=='diamond':
            d.polygon([(x-13,y),(x,y-13),(x+13,y),(x,y+13)],fill,WHITE,1)
        elif shape=='allies':
            for dx,house in [(-10,'Arabs'),(0,'Russians'),(10,'Confederation')]:
                d.ellipse((x+dx-7,y-7,x+dx+7,y+7),rm.HOUSES[house],WHITE,1)
        elif shape=='circle':
            d.ellipse((x-10,y-10,x+10,y+10),fill,WHITE,2)
        elif shape=='pine':
            d.polygon([(x-12,y+10),(x,y-14),(x+12,y+10)],fill)
        else:
            d.rectangle((x-12,y-10,x+12,y+10),fill)
        label(x+26,y-1,text,20,WHITE,False,'lm')
    for n,(fill,text,shape) in enumerate([
            ('#087fce','盟军','circle'),('#d43934','苏军','allies' if fronts else 'circle'),
            ('#b6701f','科技建筑','diamond'),('#766b62','民房','diamond'),
            ('#edb12a','金矿','diamond'),('#b746ab','宝石','diamond'),
            ('#61808e','高地崖壁','box'),('#56a890','树林','pine'),
            ('#287ca8','水面','box'),('#80b5c9','岸线','box')]):
        key(n%2,n//2,fill,text,shape)
    note = '西岸为橙，东岸为紫，北岭为红。' if fronts else '红色虚线按增援路点示意进攻方向。'
    label(left,oy+1077,note,19,MUTED)
    label(ox,oy+h+26,f'可玩范围  {m.local[2]} × {m.local[3]}     /     位置来自地图文件，图标和地貌配色为示意。',17,MUTED)
    label(page.width-34,oy+h+26,'静态预览    /    待游戏实测',17,MUTED,True,'rt')
    return page


def defense_detail(m):
    """Enlarge the actual southern deployment and mark the firing line and rally point."""
    large = m.w > Mission.width
    scale = 20 if large else 26
    detail = copy(m)
    detail.local = (50,109,70,51) if large else (10,53,52,32)
    area = rm.render(detail,scale,local=True)
    w,h = area.size
    page = Image.new('RGB',(w+48,h+176),INK)
    page.paste(area,(24,106))
    draw = ImageDraw.Draw(page)

    def pos(p):
        x,y = rm.pixels(detail,p,scale,True)
        return x+24,y+106

    def caption(x,y,msg,size,c=WHITE,bold=False,anchor='lt'):
        draw.text((x,y),msg,font=font(size,bold),fill=c,anchor=anchor)

    def marker(points, x,y,name,col=BLUE):
        width = round(draw.textlength(name,font=font(21,True)))+30
        for p in points:
            px,py = pos(p)
            dx = min(max(x+5,px),x+width-5)
            dy = min(max(y+5,py),y+40)
            for shade,stroke in [(WHITE,6),(col,3)]:
                draw.line((px,py,dx,dy),shade,stroke)
            draw.ellipse((px-5,py-5,px+5,py+5),col,WHITE,2)
        draw.rounded_rectangle((x,y,x+width,y+45),7,col,WHITE,2)
        caption(x+15,y+21,name,21,WHITE,True,'lm')

    def buildings(name):
        return sorted((rm.center(p,n) for k,_,n,p,_ in m.objects if n==name),
                      key=lambda p:pos(p)[0])

    caption(30,28,'南湾防线',43,WHITE,True)
    caption(248,42,'大地图    /    基地近景' if large else '盟军第 01 关    /    基地近景',22,'#a7cfdc',True)
    caption(w+15,43,'防守反击    ·    先守入口，再向北推进',21,GOLD,True,'rt')
    gx,gy=pos(m.wp[6])
    for a in (-1,1):
        x = gx + a*148
        y = gy-178
        dx,dy = gx+a*28,gy-72
        draw.line((x,y,dx,dy),WHITE,9)
        draw.line((x,y,dx,dy),'#b83234',5)
        draw.polygon([(dx,dy),(dx+a*27,dy-7),(dx+a*6,dy-26)],'#b83234',WHITE,2)
        tx = x + a*40
        draw.rounded_rectangle((tx-56,y+30,tx+56,y+68),6,RED,WHITE,2)
        caption(tx,y+48,'西路来敌' if a==-1 else '东路来敌',20,WHITE,True,'mm')
    marker(buildings('GAPILL')[:1],330,gy-33,'机枪碉堡 × 2')
    marker(buildings('ATESLA')[1:],826,gy+48,'光棱塔 × 2')
    refineries=buildings('GAREFN')
    marker(refineries[:1],240,gy+97,'西矿厂')
    marker(refineries[1:],1046,gy+103,'东矿厂')
    marker(buildings('GAWEAP'),895,gy+172,'战车工厂')
    marker(buildings('GACNST'),600,gy+400,'建造厂')
    marker(buildings('GAAIRC'),361,gy+(445 if large else 518),'空指部')
    marker([m.wp[12]],740 if large else 668,gy+(690 if large else 479),'反击援军','#00665d')
    oil=[p for p in buildings('CAOILD') if pos(p)[1]>gy and detail.inside(p)]
    marker(oil,115,gy+438,'可占领油井','#85501b')
    if large:
        from .grand_bay import GrandBay
        for left,right,top,bottom in GrandBay.expansion_plots:
            x=24+(left-detail.local[0])*scale
            y=106+(top-detail.local[1])*scale
            x2=x+(right-left+1)*scale
            y2=y+(bottom-top+.5)*scale
            draw.rounded_rectangle((x,y,x2,y2),9,outline='#448980',width=2)
            caption((x+x2)/2,(y+y2)/2,'预留扩建区',21,'#1d6662',True,'mm')
    caption(27,h+130,'蓝色为盟军，金色与紫色为资源。红色箭头指示来敌方向。',19,MUTED)
    caption(w+18,h+130,'南侧增援    /    光棱坦克 × 2    灰熊坦克 × 2',19,WHITE,True,'rt')
    return page


def enemy_detail(m, *, fronts=None):
    """Show every northern Soviet structure. Counts and positions come from the saved map."""
    keys = {
        'NANRCT':('核','反应堆'), 'NATECH':('研','实验室'), 'NACNST':('建','建造厂'),
        'NAWEAP':('工','战车工厂'), 'NAHAND':('兵','兵营'), 'NAREFN':('矿','矿石精炼厂'),
        'NADEPT':('修','维修厂'), 'NARADR':('雷','雷达'), 'NALASR':('哨','哨戒炮'),
        'NAFLAK':('空','防空炮'), 'TESLA':('磁','磁暴线圈'), 'CAFARM02':('仓','精炼仓'),
    }
    colors = {'Arabs House':'#a8540a','Russians House':'#ac292e','Confederation House':'#823d98'}
    def icon(name):
        return 'CAFARM02' if fronts and name=='CAFARM01' else name
    posts = [(icon(n),rm.center(p,n),h) for k,h,n,p,_ in m.objects
             if k=='Structures' and h in colors]
    conditional = [(icon(n),rm.center(p,n)) for k,h,n,p,_ in m.objects
                   if k=='Structures' and h=='Neutral House' and icon(n)=='CAFARM02']
    counts = Counter(name for name,p,h in posts)
    miners = [p for _,house,name,p,_ in m.objects if house in colors and name=='HARV']
    drills = [p for p,n in m.terrain.items() if n=='TIBTRE01']
    rallies = [m.wp[i] for i in (14,15,16,17)]
    north = copy(m)
    left,top,width,_ = m.local
    oil_sites = {p for _,_,n,p,_ in m.objects if n=='CAOILD'}
    derricks = [m.wp[i] for i in (18,19,20) if m.wp.get(i) in oil_sites]
    alarms = [ml.cell(cell) for cell,_ in ml.entries(m.sec['CellTags'])]
    visible = [p for _,p,_ in posts]+derricks+alarms
    bottom = int(max(ml.project(*p,m.w)[1] for p in visible))+5
    north.local = left,top,width,bottom-top
    scale = 11
    area = rm.render(north,scale,local=True)
    w,h = area.size
    coordinated = fronts=='C'
    page = Image.new('RGB',(w+64,h+(700 if coordinated else 536)),INK)
    page.paste(area,(32,110))
    draw = ImageDraw.Draw(page)
    draw.text((34,28),'北部苏军据点',WHITE,font(42,True))
    title = trial_label(m) if fronts else '雪原回声    /    南湾防线    ·    机动反击测试版'
    draw.text((353,51),title,MUTED,font(21,True))
    draw.text((w+30,49),f'固定苏军建筑  {len(posts)} 座     /     武装矿车  {len(miners)} 辆     /     补防点  {len(rallies)} 处',
              GOLD,font(24,True),anchor='rt')

    def badge(name,x,y,optional=False,owner=None):
        c = ('#637b89' if optional else '#156457' if name=='CAFARM02' else
             '#973266' if name=='NATECH' else '#a32b26' if name=='NANRCT' else
             '#733434' if name in rm.DEFENSE else '#b63f31')
        if fronts and owner and name!='CAFARM02':
            c = colors[owner]
        r = 10 if name in rm.DEFENSE or name=='CAFARM02' else 14
        draw.rounded_rectangle((x-r,y-r,x+r,y+r),5,c,WHITE,2)
        draw.text((x,y-1),keys[name][0],WHITE,font(14 if r==10 else 19,True),anchor='mm')

    for p in alarms:
        x,y = rm.pixels(north,p,scale,True)
        x,y = x+32,y+110
        draw.polygon([(x-6,y),(x,y-3),(x+6,y),(x,y+3)],'#ff9633','#a84e0c')
    for p in derricks:
        x,y = rm.pixels(north,p,scale,True)
        x,y = x+32,y+110
        draw.ellipse((x-14,y-14,x+14,y+14),GOLD,INK,2)
        draw.text((x,y-1),'井',INK,font(19,True),anchor='mm')
    for name,p,owner in posts:
        x,y = rm.pixels(north,p,scale,True)
        badge(name,x+32,y+110,owner=owner)
    for name,p in conditional:
        x,y = rm.pixels(north,p,scale,True)
        badge(name,x+32,y+110,optional=True)
    for i,(name,(_,title)) in enumerate(keys.items()):
        x,y = 51+(i%6)*(w//6),h+156+(i//6)*58
        badge(name,x,y)
        extra = f'  +  {len(conditional)} 处可启用' if name=='CAFARM02' else ''
        draw.text((x+26,y-1),f'{title}  ×  {counts[name]}{extra}',WHITE,font(20),anchor='lm')
    def symbol(x,y,fill,r,outline):
        draw.ellipse((x-r,y-r,x+r,y+r),fill,outline,2)
        draw.ellipse((x-2,y-2,x+2,y+2),outline)

    draw.line((32,h+251,w+32,h+251),'#36556a',2)
    for i,(sites,title,col,radius,outline) in enumerate([
            (miners,'武装矿车','#ffcf52' if fronts else '#9e5900',6,INK if fronts else WHITE),
            (drills,'采矿钻井','#176754',9,WHITE), (rallies,'补防集结点','#373494',11,WHITE)]):
        for p in sites:
            x,y = rm.pixels(north,p,scale,True)
            symbol(x+32,y+110,col,radius,outline)
        x = 51+i*(w//6)
        symbol(x,h+291,col,11,outline)
        draw.text((x+26,h+290),f'{title}  ×  {len(sites)}',WHITE,font(21),anchor='lm')
    if coordinated:
        relief = []
        for _,key in ml.entries(m.sec['TeamTypes']):
            team = dict(ml.entries(m.sec[key]))
            if team['Name'].startswith('Mine relief '):
                relief.append(m.wp[ord(team['Waypoint'])-65])
        for p in relief:
            x,y = rm.pixels(north,p,scale,True)
            draw.ellipse((x+24,y+102,x+40,y+118),INK,WHITE,1)
            draw.ellipse((x+27,y+105,x+37,y+115),outline='#4ce2db',width=3)
    legend = ('橙色网格为警戒线    /    绿仓固定启用    /    灰仓按难度转交' if fronts else
              '金色「井」为占领目标    /    橙色为警戒线    /    灰仓按难度转交')
    if coordinated:
        legend = f'青色圆环为护矿点  ×  {len(relief)}    /    橙色为警戒线    /    灰仓按难度转交'
    draw.text((w+27,h+290),legend,GOLD,font(21,True),anchor='rm')
    columns = [
        ('01    北岸警戒', '三路设防，工程师争夺油井', '首次越过每段橙线，苏军请求两辆天启拦截。',
         '反应堆可重建，摧毁后仍会下达进攻指令。'),
        ('02    后期攻势', '磁能坦克攻防线，天启攻工厂', '拖入持久战后，留意矿车和电厂遇袭。',
         '建盟军实验室后，最早在计时 1890 请求空袭。'),
        ('03    经济目标', '简单  /  中等  /  困难', '苏军启动金     20,000   /   30,000   /   50,000',
         '交矿倍率         1.5 倍    /    2 倍    /    3 倍   ·   待实测'),
    ]
    if fronts:
        def industry(owner):
            names = Counter(n for _,h,n,p,_ in m.objects if h==owner)
            return f"重工  {names['NAWEAP']}    /    矿厂  {names['NAREFN']}    /    武装矿车  {names['HARV']}"
        columns = [
            ('01    西岸    /    橙色', '装甲突击与截矿', industry('Arabs House'),
             '犀牛与防空步兵出击，后期袭击矿车。'),
            ('02    北岭    /    红色', '重装与空袭', industry('Russians House'),
             '建盟军实验室后，最早在计时 1890 请求两艘基洛夫。'),
            ('03    东岸    /    紫色', '磁爆步兵与装甲护航', industry('Confederation House'),
             '越线时请求犀牛拦截，后期袭击电厂。'),
        ]
        if coordinated:
            columns = [
                ('01    西岸    /    橙色', '犀牛突击与截矿', industry('Arabs House'),
                 '你从东岸突破时，西岸会调犀牛袭击你的矿车。'),
                ('02    北岭    /    红色', '重装与空袭', industry('Russians House'),
                 '建盟军实验室后，最早在计时 1890 请求三艘基洛夫。'),
                ('03    东岸    /    紫色', '远程攻坚与袭电', industry('Confederation House'),
                 '你从西岸突破时，东岸会调犀牛袭击你的电厂。'),
            ]
    for i,(heading,subhead,one,two) in enumerate(columns):
        x,y = 32+i*(w+12)//3,h+330
        draw.rounded_rectangle((x,y,x+(w-24)//3,y+174),10,'#19394b')
        draw.text((x+22,y+19),heading,'#7bd0db',font(20,True),anchor='lt')
        draw.text((x+22,y+54),subhead,WHITE,font(25,True),anchor='lt')
        draw.text((x+22,y+98),one,WHITE,font(20),anchor='lt')
        draw.text((x+22,y+131),two,MUTED,font(20),anchor='lt')
    if coordinated:
        y = h+535
        draw.text((36,y),'主攻时间表',WHITE,font(24,True),anchor='lt')
        draw.text((w+26,y+3),'按地图计时列出首轮请求，实际出厂与到达时间受生产和路线影响。',MUTED,font(19),anchor='rt')
        draw.line((43,y+61,w+20,y+61),'#426477',3)
        events = dict(ml.entries(m.sec['Events']))
        first = {v.split(',')[2]:events[k].split(',')[3] for k,v in ml.entries(m.sec['Triggers'])
                 if events[k].startswith('1,13,0,')}
        for i,(name,title) in enumerate([
                ('West armor','两岸各 5 辆犀牛'),('North tesla','磁能坦克配合装甲'),
                ('West siege','两岸各 2 辆 V3'),('North heavy','天启攻击工厂'),
                ('West escort','防空车伴随犀牛'),('West miners raid','袭矿与袭电并发')]):
            x = 44+i*(w//6)
            draw.ellipse((x-6,y+55,x+6,y+67),GOLD)
            draw.text((x,y+79),first[name],GOLD,font(21,True),anchor='lt')
            draw.text((x,y+112),title,WHITE,font(19),anchor='lt')
    return page


def build(*, defense=False, large=False, fronts=None):
    spec = select(large=large, defense=defense, fronts=fronts)
    folder, variant = spec.out, spec.cls
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        tmp = Path(temp)
        path = tmp/'all01t.map'
        data,paths,times = checked_generate(path,variant)
        board(data,paths,times,defense=spec.defense,fronts=fronts).save(tmp/'作战简报.png')
        if spec.defense:
            defense_detail(data).save(tmp/'南湾防线.png')
        if spec.large:
            enemy_detail(data,fronts=fronts).save(tmp/'苏军据点.png')
        rm.render(data,12,True).save(tmp/'preview.png')
        rm.render(data,12,True,terrain_only=True).save(tmp/'地形与资源.png')
        rm.render(data,6).save(tmp/'完整地图.png')
        for src in tmp.iterdir():
            src.replace(folder/src.name)
    print(f'{folder}  |  {len(data.tiles)} tiles, {len(data.terrain)} terrain objects, '
          f'{len(data.overlay)} resources, {len(data.objects)} objects, {len(paths)} scripted waves')


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    add_modes(parser)
    build(**vars(parser.parse_args()))
