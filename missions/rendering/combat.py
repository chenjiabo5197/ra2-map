"""Render combined assault, air screen and placement comparisons."""
from collections import Counter
from PIL import Image, ImageDraw
from missions.rendering.briefing import font


def combat_chart(m,stats,results,cls=None):
    """Show independently exposed guns, never a summed kill count for one sortie."""
    from missions.simulation.air import LANES, front, lane, network, screen

    ink, panel, blue = '#091c2a','#102c3f','#1e4155'
    white, gray, mint, gold = '#eff8fc','#b1ceda','#57debf','#ffd187'
    page = Image.new('RGB',(1520,1030),ink)
    d = ImageDraw.Draw(page)

    def label(x,y,msg,size=22,color=white,bold=False,anchor='lm'):
        d.text((x,y),str(msg),font=font(size,bold),fill=color,anchor=anchor)

    sites = network(m)
    ships,tracks = screen(m,sites)
    guns = front(m,sites)
    lanes = Counter(lane(m,p) for p in guns)
    title = cls.title if cls and cls.variant!='rich-start' else "AI 富资金版"
    label(48,59,'南湾防线    /    集群攻坚推演',43,white,True)
    label(1470,60,title+'     ·     开局满电     ·     离线模型',23,mint,True,'rm')
    sample = f"常规组共 {stats['routes']:,} 条航线。" if 'routes' in stats else ''
    label(49,118,f'海陆屏障有 {len(ships)} 艘神盾巡洋舰、{len(tracks)} 辆防空履带车。三路共 {len(guns)} 门前沿巨炮。{sample}',24,gray)
    d.rectangle((46,162,936,591),panel)
    label(73,205,'黑鹰集中攻击一门满血巨炮',27,white,True)
    label(907,206,'存在可拆航线的炮位数',20,gray,False,'rm')
    colors = ('#ffc87c','#83c1fa','#ed9685')
    for i,name in enumerate(LANES):
        label(325+i*195,258,name,20,colors[i],True,'mm')
    label(875,258,'合计',20,gray,True,'mm')
    rows = [('撤舰车 · 8 架',stats['撤去神盾和前沿履带车']), ('常规 · 8 架',stats[8]),
            ('常规 · 16 架',stats[16]), ('常规 · 32 架',stats[32]), ('连续两轮各 8 架',stats['x2']),
            ('先攻地再出 8 架',[item[3] for item in results])]
    if 'stress' in stats:
        rows[4] = ('同帧 · 16 架',stats['tight16'])
    for j,(title,counts) in enumerate(rows):
        y = 306+j*49
        label(73,y,title,20,mint if j==1 else white,j==1)
        for i,n in enumerate(counts):
            x = 247+i*195
            step = min(11,130/max(1,lanes[i]))
            for k in range(lanes[i]):
                a = x+round(k*step)
                d.rectangle((a,y-10,a+round(step*.65),y+10),colors[i] if k<n else blue)
            label(x+151,y,n,20,colors[i] if n else mint,True,'mm')
        label(877,y,f'{sum(counts)} / {len(guns)}',21,mint if not sum(counts) else white,True,'mm')
    if 'stress' in stats:
        label(979,201,'八机能投弹的炮位数',27,white,True)
        pairs = [('常规编队','八机'),('同时进入射程','同时进入'),('撤去全部神盾','撤去神盾'),
                 ('撤去前沿防空车','撤去前沿履带车'),('失去两处主力防空','移除两处主力防空')]
        counts = stats['stress']
    else:
        label(979,201,'8 架黑鹰能拆多少炮位',27,white,True)
        pairs = [('仅增配履带车','只加车辆'),('仅增配神盾','只加舰艇'),
                 ('海陆协同',8),('协同，首击延迟增加','慢速防空'),('协同，机间距减半','密集编队')]
        counts = {key:sum(stats[key]) for _,key in pairs}
    for j,(title,key) in enumerate(pairs):
        y = 266+j*54
        n = counts[key]
        label(980,y,title,21,gray)
        d.rectangle((1207,y-7,1404,y+7),blue)
        if n:
            d.rectangle((1207,y-7,1207+round(n*197/len(guns)),y+7),gold)
        label(1463,y,n,24,mint if not n else gold,True,'rm')
    label(980,543,'各炮位单独测试，取进攻方最有利航线。',20,gray)
    note = (f"同帧与右表共测 {stats['stress_samples']:,} 组。投弹未必能拆炮。"
            if 'stress' in stats else '地空配合先用 10 辆光棱坦克清防空车。')
    label(980,576,note,20,gray)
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
    label(48,953,'推演假设    黑鹰每架按一次有效命中计算，常规间隔 6 帧。光棱坦克射程 10 格，巨炮射程 15 格，近身 3 格为盲区。',20,gray)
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
