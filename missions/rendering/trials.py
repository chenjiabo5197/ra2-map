"""通用试验场 · 地图标记和试验简报"""
from PIL import Image, ImageDraw
from ra2map.maplib import cell
from ra2map.render_minimap import center, pixels
from ra2map.terrain import xy
from missions.briefing import font, INK, WHITE, GOLD, BLUE
from missions.checks import sections
from missions.settings import RED
from missions.experiments.common import PADS, ORANGE, REACTOR, FACTORY, BRIDGE_GUARD
from missions.experiments.production import TANK_GROUPS
from missions.experiments.assault import V3_CASES
from missions.experiments.air import (
    EAGLE_GROUP_CASES, AIR_GROUND_CASES, EAGLE_CASES, KIROV_CASES, FLANK_AA, TRIO_LOOP_AA,
    SHARED_TANKS, SHARED_AA, LAB_SITE,
)
from missions.experiments.mines import MINE_RAIDS
from missions.experiments.naval import CONSTRUCTION_YARD, SHIP_ORDERS, SHIPYARD
from missions.experiments.bridge import FLANK_CASES, BRIDGE_FEINT_CASES
from missions.experiments.joint import RELIEF_CASES, SPREAD_CASES
from missions.experiments.garrison import (
    BASE_ARMOR, BRIDGE_POST_CASES, BRIDGE_SENTRY_CASES, FORT_CASES, FORT_TURNS, NORMAL_GUARD_CASES,
)
from missions.experiments import CASES, GROUND_ATTACK_CASES
from . import trial_routes


def field_chart(m,cls,preview):
    """Draw the occupied pads and instructions for the selected trial."""
    return _TrialSheet(m,cls,preview,CASES[cls.case]).render()


class _TrialSheet:
    def __init__(self,m,cls,preview,plan):
        self.m = m
        self.trial = cls
        self.plan = plan
        self.recovery = cls.case=='recovery'
        self.shipyard = cls.case in SHIP_ORDERS
        self.mine_raid_trial = cls.case in MINE_RAIDS
        self.flank = cls.case in FLANK_CASES or cls.case in RELIEF_CASES
        self.bridge_sentry = cls.case in BRIDGE_SENTRY_CASES
        self.bridge_post = cls.case in BRIDGE_POST_CASES
        self.base_defense = cls.case in BASE_ARMOR
        self.fort = cls.case in FORT_CASES
        self.sentry = self.mine_raid_trial and bool(cls.armor)
        self.split = bool(cls.partner_sites)
        self.tempo = cls.case in ('tempo','tempo40')
        self.group = TANK_GROUPS.get(cls.case)
        self.kirov = cls.case in KIROV_CASES
        self.airguard = cls.case in EAGLE_CASES
        if self.airguard:
            self.flak_positions = [p for _,_,n,p,_ in m.objects if n=='NAFLAK']
            self.flak_label = f'防空炮 × {len(self.flak_positions)}'
        self.ground = cls.case in GROUND_ATTACK_CASES
        self.power_loss = REACTOR in cls.defense_loss_times
        self.watch_factory = (FACTORY in cls.defense_loss_times or bool(cls.mine_posts) or self.base_defense
                              or self.kirov or self.ground or self.tempo or self.group is not None
                              or cls.case in ('yardpatrol','jointpush'))
        self.mark_miners = self.recovery or cls.scripted_miners or cls.case in ('staggered','manual')
        self.factory_trial = bool(cls.production.assaults) or self.mark_miners or self.mine_raid_trial
        self.show_equipment = self.factory_trial or self.power_loss or self.base_defense or self.airguard
        w,h = preview.size
        self.height = h
        self.x0,self.y0 = 36,108
        self.side = self.x0+w+38
        self.page = Image.new('RGB',(self.side+486,self.y0+h+88),INK)
        self.page.paste(preview,(self.x0,self.y0))
        self.draw = ImageDraw.Draw(self.page)
        self.muted,self.line = '#9bb6c7','#335464'
        self.red,self.blue = '#943537','#105687'
        self.structures = {n:p for k,_,n,p,_ in m.objects if k=='Structures'}
        self.factories = [(h,p) for k,h,n,p,_ in m.objects if k=='Structures' and n=='NAWEAP']
        self.sides = {RED+' House':('红方',self.red), ORANGE+' House':('橙方','#a95005')}

    def render(self):
        self.header()
        self.north_bank()
        self.flank_markers()
        self.garrison()
        self.departures_and_routes()
        self.miners_and_crossing()
        self.south_bank()
        self.observation_panel()
        self.balances_and_footer()
        return self.page

    def text(self,x,y,value,size,fill=WHITE,bold=False,anchor='lm'):
        self.draw.text((x,y),value,fill=fill,font=font(size,bold),anchor=anchor)

    def pos(self,p):
        x,y = pixels(self.m,p,12,True)
        return self.x0+x,self.y0+y

    def tag(self,x,y,value,bg):
        r = round(self.draw.textlength(value,font=font(14,True))/2)+5
        self.draw.rounded_rectangle((x-r,y-12,x+r,y+12),4,fill=bg)
        self.text(x,y,value,14,WHITE,True,'mm')

    def header(self):
        cls, x0, page = self.trial, self.x0, self.page
        self.text(x0,54,'通用试验场',39,WHITE,True)
        self.text(x0+224,60,'雪地    64 × 56     /     开局全图可见',18,self.muted)
        round_name = self.plan.subtitle
        if self.group:
            round_name = ('每家 ' if self.split else '') + self.group[0]
        self.text(page.width-36,57,round_name+'    /    '+cls.case.upper(),19,GOLD,True,'rm')
        self.draw.line((x0,88,page.width-36,88),fill=self.line,width=2)

    def north_bank(self):
        m, cls, draw = self.m, self.trial, self.draw
        if cls.case=='jointpush':
            for owner,origin in self.factories:
                x,y = self.pos(center(origin,'NAWEAP'))
                draw.ellipse((x-20,y-20,x+20,y+20),outline=INK,width=5)
                draw.ellipse((x-19,y-19,x+19,y+19),outline=GOLD,width=3)
            for u,v,label,bg in ((22,8,'红方 · 三重工',self.red),(14,23,'橙方 · 双重工','#a95005')):
                self.tag(*self.pos(xy(u,v,m.w)),label,bg)
            x,y = self.pos(m.wp[24])
            draw.ellipse((x-7,y-7,x+7,y+7),fill=GOLD,outline=INK,width=2)
            draw.line((x+7,y-3,x+40,y-30,x+78,y-30),INK,2)
            self.tag(x+105,y-30,'攻坚集合点','#875616')
            return
        economy = cls.case=='economy'
        yard_cut = CONSTRUCTION_YARD in cls.defense_loss_times
        pads = {} if self.flank or self.bridge_sentry or self.bridge_post else PADS
        for name,(label,*site) in pads.items():
            if self.airguard and name=='NAFLAK':
                continue  # The guns use field sites instead of the standard hardstand.
            if self.fort and name in ('NAFLAK','NALASR','TESLA'):
                continue  # Both coils are marked from actual positions in garrison().
            x,y = self.pos(xy(*site,m.w))
            if name in self.structures:
                if self.shipyard and name=='NARADR':
                    self.tag(x+43,y,label,self.red)
                    continue
                if name=='NAYARD' and SHIPYARD in cls.defense_loss_times:
                    draw.ellipse((x-27,y-27,x+27,y+27),outline=INK,width=5)
                    draw.ellipse((x-26,y-26,x+26,y+26),outline=GOLD,width=3)
                    dx = 19 if cls.case=='yardpatrol' else 0
                    self.tag(x+dx,y-42,'船厂后毁' if yard_cut else '观察船厂','#875616')
                    continue
                if self.watch_factory and name=='NAWEAP':
                    for i,(owner,origin) in enumerate(self.factories,1):
                        x,y = self.pos(center(origin,name))
                        r = 27 if len(self.factories)==1 else 22
                        draw.ellipse((x-r,y-r,x+r,y+r),outline=INK,width=5)
                        draw.ellipse((x-r+1,y-r+1,x+r-1,y+r-1),outline=GOLD,width=3)
                        if self.fort:
                            if i==1:
                                self.tag(x,y-42,'双重工','#875616')
                        elif self.split:
                            side_name,bg = self.sides[owner]
                            self.tag(x,y-(42 if owner==RED+' House' else 36),side_name+'重工',bg)
                        elif cls.case=='yardpatrol':
                            if i==1:
                                self.tag(x,y-39,'观察双重工','#875616')
                        elif yard_cut:
                            self.tag(x,y-42,'重工后毁','#875616')
                        else:
                            self.tag(x,y-(42 if i==1 else 36),'观察重工' if len(self.factories)==1 else f'重工 {i}','#875616')
                    continue
                if economy and name=='NAWEAP':
                    label = '03/04 重工'
                if self.recovery:
                    label = {'NAHAND':'05 兵营','NAWEAP':'06 重工'}.get(name,label)
                if cls.case=='restock' and name=='NAWEAP':
                    label = '01 重工'
                self.tag(x,y-(30 if name in ('NAFLAK','NALASR','TESLA') else 39),label,self.red)
            elif self.show_equipment:
                continue
            elif name=='NAYARD':
                draw.polygon([(x,y-33),(x+33,y),(x,y+33),(x-33,y)],outline=WHITE,width=2)
                self.text(x,y,label,14,WHITE,True,'mm')
            else:
                self.text(x,y,label,14,INK,True,'mm')
        for wp,label in ((6,'建造厂'),(7,'核电厂')):
            x,y = self.pos(m.wp[wp])
            if (wp==7 and self.power_loss) or (wp==6 and yard_cut):
                draw.ellipse((x-27,y-27,x+27,y+27),outline=INK,width=5)
                draw.ellipse((x-26,y-26,x+26,y+26),outline=GOLD,width=3)
                self.tag(x,y-42,'建造厂先毁' if wp==6 else label,'#875616')
            else:
                self.tag(x,y-39,label,self.red)
        x,y = self.pos(m.wp[2])
        if self.ground or (self.kirov and not cls.production.assaults[0].only_target_house_enemy):
            draw.ellipse((x-13,y-13,x+13,y+13),outline=INK,width=5)
            draw.ellipse((x-12,y-12,x+12,y+12),outline=GOLD,width=3)
            self.tag(x-55,y,'中立油井','#815627')
        else:
            self.tag(x-48 if economy else x-37,y,'01 油井' if economy else '油井','#815627')

    def flank_markers(self):
        m, cls, draw = self.m, self.trial, self.draw
        if not self.flank:
            return
        sources = {(RED+' House','NAHAND'):'红方兵营',(ORANGE+' House','NAWEAP'):'橙方重工'}
        if cls.intercept_staging:
            del sources[RED+' House','NAHAND']
            sources[RED+' House','NAWEAP'] = '红方重工'
        if any(cls.command_for(o.lane)==RED for o in cls.production.assaults):
            sources[RED+' House','NAWEAP'] = '红方重工'
        for kind,owner,name,p,_ in m.objects:
            if kind!='Structures':
                continue
            x,y = self.pos(center(p,name))
            if name=='GAPOWR':
                draw.ellipse((x-14,y-14,x+14,y+14),outline=INK,width=4)
                draw.ellipse((x-13,y-13,x+13,y+13),outline=GOLD,width=2)
            elif (owner,name) in sources:
                label,bg = sources[owner,name],self.sides[owner][1]
                draw.ellipse((x-21,y-21,x+21,y+21),outline=WHITE,width=5)
                draw.ellipse((x-20,y-20,x+20,y+20),outline=bg,width=3)
                if owner==RED+' House':
                    self.tag(x,132,label,bg)
                else:
                    draw.line((x+18,y+10,x+38,y+30,x+62,y+30),bg,2)
                    self.tag(x+91,y+30,label,bg)
        for key in sections(m)('CellTags'):
            x,y = self.pos(cell(key))
            draw.polygon(((x,y-6),(x+6,y),(x,y+6),(x-6,y)),outline=GOLD,width=2)
        if cls.case in RELIEF_CASES:
            r = 7 if cls.case in SPREAD_CASES else 13
            for _,wp,force,_ in cls.reserve_orders():
                if force[0][1] in ('CARRIER','DEST'):
                    x,y = self.pos(m.wp[wp])
                    draw.ellipse((x-r,y-r,x+r,y+r),outline=WHITE,width=2)
            for wp,label,dy in ((11,'驱逐舰 × 3',-48),(12,'航母 × 2',48)):
                x,y = self.pos(m.wp[wp])
                self.tag(x,y+dy,label,self.blue)
            x,y = self.pos(m.wp[30])
            draw.ellipse((x-10,y-10,x+10,y+10),outline=GOLD,width=2)
            self.tag(x-62,y,'岸防目标',self.red)
            if cls.case=='jointcover':
                for _,_,name,p,_ in m.objects:
                    if name=='HYD':
                        x,y = self.pos(p)
                        draw.polygon(((x,y-9),(x+9,y),(x,y+9),(x-9,y)),fill='#e8a5ff',outline=INK,width=2)
            for wp in (0,10,14,15):
                x,y = self.pos(m.wp[wp])
                draw.rectangle((x-5,y-5,x+5,y+5),fill=self.blue,outline=WHITE,width=1)
            draw.line((x+4,y+5,x+23,y+30,x+52,y+30),self.blue,2)
            self.tag(x+55,y+30,'光棱出发',self.blue)

    def garrison(self):
        m, cls, draw = self.m, self.trial, self.draw
        if self.base_defense:
            for _,_,name,p,row in m.objects:
                if name!='HTNK':
                    continue
                x,y = self.pos(p)
                if row[6]=='Guard':
                    draw.rectangle((x-8,y-8,x+8,y+8),outline=INK,width=4)
                    draw.rectangle((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
                else:
                    draw.ellipse((x-8,y-8,x+8,y+8),outline=WHITE,width=4)
                    draw.ellipse((x-7,y-7,x+7,y+7),outline=self.red,width=2)
            for _,wp,force,_ in cls.reserve_orders():
                x,y = self.pos(m.wp[wp])
                if force==((1,'SREF'),):
                    draw.polygon(((x,y-8),(x+8,y),(x,y+8),(x-8,y)),fill=self.blue,outline=WHITE,width=2)
                    continue
                draw.ellipse((x-8,y-8,x+8,y+8),outline=WHITE,width=4)
                draw.ellipse((x-7,y-7,x+7,y+7),outline=self.blue,width=3)
            if cls.case=='guard8mine' or self.fort:
                x,y = self.pos(m.wp[4])
                draw.line((x+8,y,x+34,y+13,x+115,y+13),self.red,2)
                self.tag(x+146,y+13,'护矿 × 2',self.red)
            if self.fort:
                self.fort_markers()
                return
            rear = '后卫 × 1' if cls.case=='guard8mine' else '后卫 × 3'
            for p,label,bg in ((xy(21,18,m.w),rear,self.red),
                               (m.wp[25],'前哨 × 2','#875616'),(m.wp[23],'灰熊出发 × 8',self.blue)):
                x,y = self.pos(p)
                draw.line((x+8,y,x+55,y),bg,2)
                self.tag(x+91,y,label,bg)
        if self.bridge_post:
            owner,origin = next((h,p) for h,p in self.factories if h==RED+' House')
            x,y = self.pos(center(origin,'NAWEAP'))
            draw.ellipse((x-23,y-23,x+23,y+23),outline=INK,width=5)
            draw.ellipse((x-22,y-22,x+22,y+22),outline=GOLD,width=3)
            self.tag(x,y-42,'① 红方重工',self.sides[owner][1])
            x,y = self.pos(m.wp[cls.production.guards[0].rally])
            draw.rectangle((x-9,y-9,x+9,y+9),outline=INK,width=5)
            draw.rectangle((x-8,y-8,x+8,y+8),outline=GOLD,width=3)
            draw.line((x+9,y,x+54,y),'#875616',2)
            self.tag(x+95,y,'② 驻防点','#875616')
        if self.bridge_sentry and not self.bridge_post:
            guard, = [p for _,h,n,p,_ in m.objects if h==RED+' House' and n=='HTNK']
            x,y = self.pos(guard)
            draw.rectangle((x-8,y-8,x+8,y+8),outline=INK,width=4)
            draw.rectangle((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
            draw.line((x+8,y,x+51,y),self.red,2)
            self.tag(x+82,y,'普通警戒' if cls.case in NORMAL_GUARD_CASES else '常驻犀牛',self.red)
            if cls.case=='flankrally':
                x,y = self.pos(m.wp[cls.flank_assembly[1]])
                draw.ellipse((x-9,y-9,x+9,y+9),outline=WHITE,width=4)
                draw.ellipse((x-9,y-9,x+9,y+9),outline=self.blue,width=2)
                draw.line((x+8,y,x+50,y-18,x+90,y-18),self.blue,2)
                self.tag(x+118,y-18,'四车集合',self.blue)
                turns = ()
            elif cls.case=='bridgepair':
                turns = ((1,'① 直冲北岸',-1,33),(24,'② 桥面折返',-1,-5),(3,'撤回南岸',1,-10))
            elif cls.case in BRIDGE_FEINT_CASES:
                turns = ((24,'桥面折返',-1,-13),(3,'撤回南岸',1,-10))
            else:
                turns = ((1,'北岸折返',-1,29),(3,'南岸折返',1,-10))
            for wp,caption,sign,dy in turns:
                x,y = self.pos(m.wp[wp])
                draw.ellipse((x-5,y-5,x+5,y+5),self.blue,WHITE,2)
                draw.line((x+5*sign,y,x+34*sign,y+dy,x+62*sign,y+dy),self.blue,2)
                self.tag(x+94*sign,y+dy,caption,self.blue)

    def fort_markers(self):
        m, draw = self.m, self.draw
        feint = self.trial.case in FORT_TURNS
        if self.trial.case=='guardlimit':
            for wp in (28,29,30):
                x,y = self.pos(m.wp[wp])
                draw.polygon(((x,y-8),(x+8,y),(x,y+8),(x-8,y)),fill=GOLD,outline=INK,width=2)
        for kind,_,name,p,_ in m.objects:
            if kind!='Structures' or name not in ('NAFLAK','NALASR','TESLA'):
                continue
            x,y = self.pos(p)
            dx,dy = {'NAFLAK':(-42,38),'NALASR':(53,33),
                     'TESLA':(-20,-34) if x<self.pos(m.wp[1])[0] else (91,5)}[name]
            moved = name=='TESLA' and p==(46,63)
            if moved:
                dx,dy = (130,22) if feint else (130,52)
            elif self.trial.case!='guardfort' and name=='NALASR':
                dx,dy = -90,-42
            draw.line((x,y,x+dx,y+dy),self.red,2)
            draw.ellipse((x-9,y-9,x+9,y+9),outline=INK,width=4)
            draw.ellipse((x-8,y-8,x+8,y+8),outline=GOLD,width=2)
            self.tag(x+dx,y+dy,'前移线圈' if moved else PADS[name][0], '#875616' if moved else self.red)
        if feint:
            for wp in (20,21):
                x,y = self.pos(m.wp[wp])
                draw.ellipse((x-10,y-10,x+10,y+10),outline='#875616',width=3)
            turn = ('① 深入折返',-18,55) if m.wp[26]==(47,68) else ('① 佯攻折返',-106,42)
            for wp,label,dx,dy in ((26,*turn),(27,'② 主力袭矿',155,19)):
                x,y = self.pos(m.wp[wp])
                color = '#875616' if wp==26 else self.blue
                draw.line((x,y,x+dx,y+dy),color,2)
                draw.ellipse((x-6,y-6,x+6,y+6),color,WHITE,2)
                self.tag(x+dx,y+dy,label,color)
        for wp,label,dx,dy in ((10,'主攻灰熊 × 4' if feint else '灰熊 × 6',98,-9),(15,'光棱坦克 × 4',136,-3)):
            x,y = self.pos(m.wp[wp])
            draw.line((x+7,y-5,x+16,y-9,x+dx//2,y-9,x+dx,y+dy),self.blue,2)
            self.tag(x+dx,y+dy,label,self.blue)

    def departures_and_routes(self):
        if self.airguard:
            trial_routes.air_route(self)
        elif self.shipyard:
            trial_routes.naval_route(self)
        else:
            trial_routes.ground_route(self)

    def miners_and_crossing(self):
        m, cls, draw = self.m, self.trial, self.draw
        if (self.factory_trial and not self.watch_factory and not self.sentry and not self.flank
                and not self.shipyard):
            x,y = self.pos(m.wp[17])
            draw.line((x+9,y,x+18,y-11,x+30,y-11),self.red,2)
            self.tag(x+68,y-11,'02 矿车' if cls.case=='single' or not self.mark_miners else '01 / 03 矿车',self.red)
        if self.recovery:
            x,y = self.pos(m.wp[cls.production.guards[0].rally])
            draw.ellipse((x-7,y-7,x+7,y+7),self.red,WHITE,2)
            draw.line((x-7,y,x-30,y-14,x-47,y-14),self.red,2)
            self.tag(x-92,y-14,'04 守军集结',self.red)
        if cls.case not in BRIDGE_FEINT_CASES and cls.case!='bridgepair':
            x,y = self.pos(m.wp[98])
            active = 'CellTags' in m.sec
            draw.line((x-67,y,x-19,y),WHITE,2)
            bridge = '木桥 · 警戒' if active else {'economy':'05 木桥','recovery':'02 木桥'}.get(cls.case,'木桥')
            self.tag(x-96,y,bridge,self.red if active else '#76512c')
        if cls.case=='intercept':
            for (_,wp,_),label in zip(cls.waves,('1  桥头','2  雪地')):
                x,y = self.pos(m.wp[wp])
                draw.line((x,y,x+20,y-32,x+38,y-32),self.red,2)
                draw.ellipse((x-5,y-5,x+5,y+5),self.red,WHITE,2)
                self.tag(x+65,y-32,label,self.red)

    def south_bank(self):
        m, cls, draw = self.m, self.trial, self.draw
        if cls.case in ('kirovlab','airclock'):
            x,y = self.pos(xy(*LAB_SITE,m.w))
            diamond = [(x,y-18),(x+18,y),(x,y+18),(x-18,y),(x,y-18)]
            draw.line(diamond,INK,5)
            draw.line(diamond,GOLD,3)
            draw.line((x,y-18,x,y-39),self.blue,2)
            self.tag(x,y-50,'建议放实验室',self.blue)
        elif cls.case in AIR_GROUND_CASES or cls.case=='jointpush':
            if cls.case in ('sharedguard','splitair','jointpush'):
                marked = cls.bridge_guards
                labels = ((20,32,-1,-32,'防空车后撤'),(30,30,1,-32,'灰熊守桥'))
            else:
                marked = SHARED_AA+SHARED_TANKS
                labels = ((21,33,-1,-32,'防空车 +6'),(31,31,1,-36,'灰熊每侧 +4'))
            for name,u,v in marked:
                x,y = self.pos(xy(u,v,m.w))
                if name=='FV':
                    draw.ellipse((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
                else:
                    draw.rectangle((x-6,y-6,x+6,y+6),outline=self.blue,width=2)
            for u,v,sign,dy,label in labels:
                x,y = self.pos(xy(u,v,m.w))
                draw.line((x+9*sign,y,x+35*sign,y+dy,x+55*sign,y+dy),self.blue,2)
                self.tag(x+98*sign,y+dy,label,self.blue)
        elif cls.bridge_guards:
            if cls.case=='kirov3loop':
                marked = TRIO_LOOP_AA
                labels = ((23,31,-1,-16,2),(33,31,1,-24,3))
            elif cls.case=='kirov3':
                marked = FLANK_AA
                labels = ((22,32,-1,-32,4),(33,33,1,0,4))
            else:
                marked = cls.bridge_guards
                right = (32,32) if self.kirov else (31,31)
                labels = ((26,32,-1,0,4),(*right,1,-24,4))
            caption = '增防' if cls.case in ('kirov3','kirov3loop') else ('防空车' if self.kirov else '灰熊')
            for _,u,v in marked:
                x,y = self.pos(xy(u,v,m.w))
                draw.ellipse((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
            for u,v,sign,dy,count in labels:
                x,y = self.pos(xy(u,v,m.w))
                draw.line((x+9*sign,y,x+35*sign,y+dy,x+54*sign,y+dy),self.blue,2)
                self.tag(x+96*sign,y+dy,f'{caption} × {count}',self.blue)
        elif cls.case in V3_CASES or cls.case in ('coasttimeout','landv3','landv3loop','landv3near'):
            for _,u,v in BRIDGE_GUARD:
                x,y = self.pos(xy(u,v,m.w))
                draw.ellipse((x-10,y-10,x+10,y+10),outline=INK,width=4)
                draw.ellipse((x-9,y-9,x+9,y+9),outline=GOLD,width=2)
        elif not self.bridge_sentry and cls.case!='bridgewatch' and not self.airguard:
            x,y = self.pos(xy(30,32,m.w))
            draw.line((x+11,y,x+25,y+14,x+42,y+14),self.blue,2)
            self.tag(x+85,y+14,'桥头防线',self.blue)
        port_switch = cls.case in ('coastshift','coastsignal','coasttimeout','coastontime')
        for name,label in (('GACNST','建造厂'),('GAREFN','矿厂'),('GAWEAP','重工'),
                           ('GAAIRC','机场'),('GAYARD','船厂')):
            if name=='GAYARD' and (port_switch or cls.case in ('submarine','asw','dread','yardhold','coaststop')):
                x,y = self.pos(m.wp[13])
                draw.ellipse((x-30,y-30,x+30,y+30),outline=INK,width=6)
                draw.ellipse((x-29,y-29,x+29,y+29),outline=GOLD,width=3)
                caption = f'船厂 {cls.target_yard_strength} 血' if cls.target_yard_strength else '观察盟军船厂'
                if cls.case=='coaststop':
                    caption = '攻港目标'
                elif port_switch:
                    caption = '失守后转攻'
                self.tag(x,y+46,caption,self.blue)
                continue
            x,y = self.pos(self.structures[name])
            if name=='GACNST' and cls.target_conyard_strength:
                cx,cy = self.pos(center(self.structures[name],name))
                draw.ellipse((cx-23,cy-23,cx+23,cy+23),outline=INK,width=5)
                draw.ellipse((cx-22,cy-22,cx+22,cy+22),outline=GOLD,width=3)
            self.tag(x,y+53,label,self.blue)

    def observation_panel(self):
        cls, plan, side, y0, text = self.trial, self.plan, self.side, self.y0, self.text
        text(side,y0+17,'当前布置',18,BLUE,True)
        text(side,y0+67,plan.title,34,WHITE,True)
        added = ['重工 × 2' if n=='NAWEAP' and len(self.factories)==2 else PADS[n][0]
                 for n in PADS if n in self.structures]
        if self.split:
            partner = {n for n,_,_ in cls.partner_sites}
            extra = [PADS[n][0] for n in PADS if n in self.structures and n not in partner]
            if self.bridge_sentry:
                extra.append('驻防犀牛 × 1')
            added = ['建造厂','核电厂','兵营','重工','矿厂']
            if 'NARADR' in partner:
                added.append('雷达')
            added.append('武装采矿车 × 1')
            if extra:
                added.append('红方另加'+'、'.join(extra))
        if cls.case=='jointpush':
            added = ['红方三座重工，负责飞艇和磁能坦克']
        elif cls.case=='flankrally':
            added = ['红方驻军 1 辆，重工分两队补防']
        elif cls.case in RELIEF_CASES:
            added = ['红方守桥，橙方反扑，两家各一座重工']
        elif self.fort:
            added = ['双重工','兵营','雷达','矿厂','矿车 × 2','犀牛 × 5','碉堡','防空炮','磁暴线圈 × 2']
        elif self.airguard:
            added = [self.flak_label]
            if cls.case in EAGLE_GROUP_CASES:
                added.append('神盾 × 1')
        elif self.base_defense:
            added.extend(['矿车 × 2','犀牛 × 5'])
        text(side,y0+119,'分工' if cls.trial_end else '每家配置' if self.split else '苏军加装',17,self.muted)
        for i in range(2):
            names = '、'.join(added[5*i:5*i+5])
            if i and cls.trial_end:
                names = ('橙方两座重工，负责犀牛和 V3' if cls.case=='jointpush'
                         else '橙方重工出两辆犀牛、两辆 V3' if cls.case=='flankrally'
                         else '东侧守舰为 4 艘潜艇、2 艘驱逐舰、2 艘海蝎')
            text(side+84,y0+119+i*26,names or ('无' if i==0 else ''),17,GOLD,True)
        self.draw.line((side,y0+175,self.page.width-36,y0+175),fill=self.line)
        step = min(55,168//max(1,len(plan.steps)-1))
        for i,msg in enumerate(plan.steps):
            y = y0+281+round((i-(len(plan.steps)-1)/2)*step)
            text(side,y,f'{i+1:02}',19,BLUE,True)
            text(side+47,y,msg,20)
        self.draw.rectangle((side,y0+389,self.page.width-36,y0+self.height),fill='#153447')
        note = {'base':'对照说明','rebuild':'从自毁开始计时','economy':'实测提示','recovery':'操作顺序 · 只需过桥一次',
                'restock':'操作顺序 · 只看北岸重工和矿厂'}.get(cls.case,'何时结束' if self.tempo else '观察结果')
        if (self.group or self.kirov or self.ground or self.mine_raid_trial or self.base_defense
                or self.flank or self.bridge_sentry or self.bridge_post or self.power_loss or self.shipyard or self.airguard
                or cls.trial_end):
            note = '全程旁观'
        if cls.case in ('kirovlab','airclock'):
            note = '只需建一座作战实验室'
        rows = plan.report.splitlines()
        text(side+20,y0+(413 if len(rows)>1 else 427),note,17,BLUE,True)
        for i,row in enumerate(rows):
            y = y0+475+round((i-(len(rows)-1)/2)*29)
            text(side+20,y,row,18 if len(rows)>1 else 19,GOLD if len(rows)>1 and i==len(rows)-1 else WHITE,True)

    def balances_and_footer(self):
        m, cls, x0, y0, text = self.m, self.trial, self.x0, self.y0, self.text
        sec = sections(m)
        balances = [(cls.player,'盟军',BLUE),(RED,'红方' if self.split else '苏军','#ff9489')]
        if self.split:
            balances.append((ORANGE,'橙方','#ffb758'))
        for i,(country,label,color) in enumerate(balances):
            funds = 100*int(sec(country+' House')['Credits'])
            text(x0+205*i,y0+self.height+41,f'{label}    {funds:,}',20,color,True)
        if not self.split:
            text(x0+414,y0+self.height+41,'从盟军新战役开始' if self.show_equipment else '灰色空位供测试加装',16,self.muted)
        text(self.side,y0+self.height+41,self.footer_text(),17,self.muted)

    def footer_text(self):
        if self.plan.footer:
            return self.plan.footer
        if self.split:
            return '从盟军新战役开始。每轮红、橙各出一队。'
        if self.group and len(self.factories)>1:
            return '两厂同属一方，每轮只请求一支六车小队。'
        if self.group:
            return f'每轮向同一座重工请求一队{self.group[1]}。'
        return '测试结束可直接退出，或摧毁右上方核电厂。'
