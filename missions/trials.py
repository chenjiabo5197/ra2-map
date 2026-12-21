"""One fixed proving ground. Only test equipment and orders vary."""
from dataclasses import dataclass, field, replace

from PIL import Image, ImageDraw
from ra2map.maplib import cell
from ra2map.render_minimap import pixels
from ra2map.terrain import box, uv, xy, wood_bridge
from ra2map.placement import FOUNDATIONS
from .briefing import font, INK, WHITE, GOLD, BLUE
from .checks import flood, require, sections
from .core import Campaign
from .objectives import Objectives
from .production import Production
from .settings import RED


# Permanent hardstands prevent paving, trees and ore moving when a building is added.
PADS = {
    'NAHAND': ('兵营',18,11), 'NAWEAP': ('重工',25,11), 'NAREFN': ('矿厂',32,11),
    'NARADR': ('雷达',11,17), 'NATECH': ('实验室',18,17), 'NADEPT': ('维修厂',25,17),
    'NAFLAK': ('防空炮',18,21), 'NALASR': ('碉堡',23,21), 'TESLA': ('磁暴线圈',28,21),
    'NAYARD': ('船厂',52,14),
}
AI = Production(iq=5,credits=400,miners_per_refinery=None)
CROSSING = (1,22,26,26)
WELL = (13,21)
MINERS = ((32,15),(35,15))
GOALS = Objectives(destroy=(('NANRCT',7,'End exercise'),),reveal_all=True)
BRIDGE_GUARD = (('GAPILL',24,31),('GAPILL',29,30),('ATESLA',23,33),('ATESLA',30,32))


@dataclass(frozen=True)
class Experiment:
    title: str
    buildings: tuple
    steps: tuple
    report: str
    settings: dict = field(default_factory=dict)


CASES = {
    'base': Experiment('基础布置', (),
        ('开局全图可见，矿车自动采矿。','两座机枪碉堡守住南岸桥头。',
         '两座光棱塔在后方提供火力。'), '当前没有测试订单，无需等待进攻。'),
    'miners': Experiment('矿车连续补造', ('NAHAND','NAWEAP','NAREFN'),
        ('首批两辆矿车将自动销毁。','观察重工出车、采矿和回厂卸矿。',
         '新车卸矿后，手动击毁新车并撤回。'), '第二轮有没有出车、卸矿并再次出发？',
        dict(miners=MINERS,miner_loss_time=60,goals=replace(GOALS,focus=4),
             production=replace(AI,miners_per_refinery=2))),
    'oil': Experiment('工程师占井', ('NAHAND',),
        ('开局保持部队原地待命。','看北侧兵营是否走出一名工程师。',
         '跟到左侧油井，观察归属变化。'), '工程师停在哪一步？油井是否变红？',
        dict(oil_targets={2:WELL},oil_rallies={2:0},oil_first=10,goals=replace(GOALS,focus=21))),
    'intercept': Experiment('桥头防守 · 分批增援', ('NAHAND','NAWEAP'),
        ('蓝方自动过桥，拦截流程保持不变。','先看南桥头，第一辆犀牛从这里出现。',
         '再看右侧雪地，第二辆犀牛向左行进。'), '两处各出现一辆吗？光棱塔分别开火了吗？',
        dict(alarm_lines=(CROSSING,),alarm_origins={1:3},alarm_sound='WarningAlarm',
             intercepts={1:(((3,'E2'),),False)},reserve=(15,20,((1,'MTNK'),)),
             # Separate one-tank teams. Keep the first drop at the original time and site.
             waves=((180,19,((1,'HTNK'),)),(270,22,((1,'HTNK'),))),
             approaches={20:(3,1,3,1,3),19:(3,),22:(3,)})),
}


class ProvingGround(Campaign):
    number, variant = 1, 'lab'
    width, height, local = 64,56,(5,6,54,44)
    credits = 160
    deck = wood_bridge((46,67),(57,67))
    seed = 731
    case = 'base'
    equipment = ()
    points = {
        0:(18,14), 1:(20,21), 2:WELL, 3:(29,34), 4:(30,16), 5:(11,33),
        6:(11,11), 7:(39,11), 8:(25,11), 9:(32,11), 10:(18,11),
        11:(52,14), 12:(52,26), 13:(52,42), 14:(18,43), 15:(34,43),
        16:MINERS[0], 17:MINERS[1], 18:(21,24), 19:(27,30),
        20:(30,38), 21:(16,17), 22:(36,31), 98:(24,27), 99:(25,28),
    }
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
        super().place_objects()

    @classmethod
    def validator(cls,m,spec):
        from .pipeline import standard_checks
        layout = standard_checks(m,cls)
        sec = sections(m)
        require(sec('General').get('CampaignMoneyDeltaEasy')==sec('General').get('CampaignMoneyDeltaHard')=='0',
                'difficulty changes trial funds')
        require(sec('SpecialFlags').get('DestroyableBridges')=='no','bridge must survive the exercise')
        banks = {p for p in layout.flat if m.kind(p)=='shore'}
        require(m.wp[1] not in flood((layout.land|banks)-cls.deck.keys(),m.wp[3],diagonal=True),
                'land route bypasses the bridge')
        require(m.wp[1] in flood(layout.land-layout.occupied,m.wp[20]),'bridge approach is blocked')
        water = flood({p for p in layout.flat if m.kind(p)=='water'},m.wp[12])
        require(any(uv(p,m.w)[0]<6 for p in water),'missing river or blocked river mouth')
        if cls.alarm_lines:
            require({cell(k) for k in sec('CellTags')}<=cls.deck.keys(),'alarm outside bridge')
            south = flood(layout.land-layout.occupied-cls.deck.keys(),m.wp[3])
            require(m.wp[20] in south and all(m.wp[start] in south for _,start,_ in cls.waves),
                    'blocked south bank deployment')
            x,y = m.wp[22]
            require(set(box(x-2,y-2,5,5))<=south-m.overlay.keys(),'blocked second tank deployment')
        allies = {(n,p) for k,h,n,p,_ in m.objects if k=='Structures' and h==cls.player+' House'}
        require(all((n,xy(u,v,m.w)) in allies for n,u,v in BRIDGE_GUARD) and
                sum(n=='GAPOWR' for n,p in allies)==4,'missing bridge defense or power')
        # Distinguish two setups even when both have no team orders.
        expected = set()
        for name,u,v in (*cls.defenses, ('NANRCT',*cls.points[7])):
            x,y = xy(u,v,m.w)
            w,h = FOUNDATIONS[name]
            expected.add((name,(x-(w-1)//2,y-(h-1)//2)))
        actual = {(n,p) for k,h,n,p,_ in m.objects if k=='Structures' and h==RED+' House'}
        require(actual==expected,'wrong AI equipment for this exercise')
        miners = {(p,h,f[6]) for _,h,n,p,f in m.objects if n=='HARV'}
        require(miners=={(xy(*p,m.w),RED+' House','Harvest') for p in cls.miners},'wrong starting miners')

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
    pads = tuple(n for n in PADS if n in requested)
    settings = dict(case=case, equipment=pads, **plan.settings,
                    defenses=(*ProvingGround.defenses,*((n,*PADS[n][1:]) for n in pads)),
                    header=f'; Allied proving ground | {case} | {",".join(pads) or "none"}\n\n')
    return type('ProvingGroundSetup',(ProvingGround,),settings)


def field_chart(m,cls,preview):
    """Print one setup sheet from the actual export, highlighting the occupied pads."""
    plan = CASES[cls.case]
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
    text(page.width-36,57,'试验配置    /    '+cls.case.upper(),19,GOLD,True,'rm')
    draw.line((x0,88,page.width-36,88),fill=line,width=2)
    structures = {n:p for k,_,n,p,_ in m.objects if k=='Structures'}
    for name,(label,*site) in PADS.items():
        x,y = pos(xy(*site,m.w))
        if name in structures:
            tag(x,y-(30 if name in ('NAFLAK','NALASR','TESLA') else 39),label,red)
        elif name=='NAYARD':
            draw.polygon([(x,y-33),(x+33,y),(x,y+33),(x-33,y)],outline=WHITE,width=2)
            text(x,y,label,14,WHITE,True,'mm')
        else:
            text(x,y,label,14,INK,True,'mm')
    for wp,label in ((6,'建造厂'),(7,'核电厂')):
        x,y = pos(m.wp[wp])
        tag(x,y-39,label,red)
    x,y = pos(m.wp[2])
    tag(x-37,y,'油井','#815627')
    x,y = pos(m.wp[98])
    active = 'CellTags' in m.sec
    draw.line((x-67,y,x-19,y),WHITE,2)
    tag(x-96,y,'木桥 · 警戒' if active else '木桥',red if active else '#76512c')
    if cls.case=='intercept':
        for (_,wp,_),label in zip(cls.waves,('1  桥头','2  雪地')):
            x,y = pos(m.wp[wp])
            draw.line((x,y,x+20,y-32,x+38,y-32),red,2)
            draw.ellipse((x-5,y-5,x+5,y+5),red,WHITE,2)
            tag(x+65,y-32,label,red)
    x,y = pos(xy(30,32,m.w))
    draw.line((x+11,y,x+25,y+14,x+42,y+14),blue,2)
    tag(x+85,y+14,'桥头防线',blue)
    for name,label in (('GACNST','建造厂'),('GAREFN','矿厂'),('GAWEAP','重工'),
                       ('GAAIRC','机场'),('GAYARD','船厂')):
        x,y = pos(structures[name])
        tag(x,y+53,label,blue)

    text(side,y0+17,'当前布置',18,BLUE,True)
    text(side,y0+67,plan.title,34,WHITE,True)
    added = [PADS[n][0] for n in PADS if n in structures]
    text(side,y0+119,'苏军加装',17,muted)
    for i in range(2):
        names = '、'.join(added[5*i:5*i+5])
        text(side+84,y0+119+i*26,names or ('无' if i==0 else ''),17,GOLD,True)
    draw.line((side,y0+175,page.width-36,y0+175),fill=line)
    for i,msg in enumerate(plan.steps):
        y = y0+222+55*i
        text(side,y,f'0{i+1}',19,BLUE,True)
        text(side+47,y,msg,20)
    draw.rectangle((side,y0+388,page.width-36,y0+h),fill='#153447')
    text(side+20,y0+427,'观察结果' if cls.case!='base' else '对照说明',17,BLUE,True)
    text(side+20,y0+475,plan.report,19,WHITE,True)
    sec = sections(m)
    for i,(country,label,color) in enumerate(((cls.player,'盟军',BLUE),(RED,'苏军','#ff9489'))):
        funds = 100*int(sec(country+' House')['Credits'])
        text(x0+205*i,y0+h+41,f'{label}    {funds:,}',20,color,True)
    text(x0+414,y0+h+41,'灰色空位供测试加装',16,muted)
    text(side,y0+h+41,'测试结束可直接退出，或摧毁右上方核电厂。',17,muted)
    return page
