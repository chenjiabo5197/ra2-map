"""通用试验场 · 地图标记和试验简报"""

from math import dist

from PIL import Image, ImageDraw
from ra2map.maplib import cell
from ra2map.render_minimap import center, pixels
from ra2map.terrain import xy
from missions.briefing import font, INK, WHITE, GOLD, BLUE
from missions.checks import sections
from missions.settings import RED
from missions.experiments.common import PADS, ORANGE, REACTOR, FACTORY, BRIDGE_GUARD
from missions.experiments.production import TANK_GROUPS
from missions.experiments.assault import BRANCH_CASES, V3_CASES
from missions.experiments.air import (
    EAGLE_COAST_CASES, EAGLE_GROUP_CASES, EAGLE_TEN_CASES, MORE_FLAK,
    AIR_GROUND_CASES, EAGLE_CASES, EAST_FLAK, KIROV_CASES, FLANK_AA, TRIO_LOOP_AA, SHARED_TANKS, SHARED_AA, LAB_SITE,
)
from missions.experiments.mines import MINE_RAIDS
from missions.experiments.naval import CONSTRUCTION_YARD, SHIP_ORDERS, SHIPYARD
from missions.experiments.bridge import FLANK_CASES, BRIDGE_FEINT_CASES
from missions.experiments.garrison import (
    BASE_ARMOR, BRIDGE_POST_CASES, BRIDGE_SENTRY_CASES, FORT_CASES, FORT_TURNS, NORMAL_GUARD_CASES,
)
from missions.experiments import CASES, GROUND_ATTACK_CASES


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
        self.flank = cls.case in FLANK_CASES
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
                              or self.kirov or self.ground or self.tempo or self.group is not None)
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
                    self.tag(x,y-42,'船厂后毁' if yard_cut else '观察船厂','#875616')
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
            if cls.case=='bridgepair':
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
        m, cls, draw = self.m, self.trial, self.draw
        if self.airguard:
            x,y = self.pos(m.wp[cls.reserve[1]])
            tx,ty = self.pos(m.wp[cls.reserve_strike])
            turns = [self.pos(m.wp[k]) for k in cls.approaches[cls.reserve[1]]]
            route = [(x,y),*turns,(tx,ty)]
            for (ax,ay),(bx,by) in zip(route,route[1:]):
                steps = max(6,2*round(dist((ax,ay),(bx,by))/28))
                for i in range(1,steps-1,2):
                    line = [(ax+(bx-ax)*t/steps,ay+(by-ay)*t/steps) for t in (i,i+1)]
                    draw.line(line,INK,5)
                    draw.line(line,GOLD,3)
            for index,(a,b) in enumerate(turns,1):
                draw.ellipse((a-12,b-12,a+12,b+12),self.blue,GOLD,2)
                self.text(a,b,str(index),14,WHITE,True,'mm')
            coast = {xy(u,v,m.w) for _,u,v in EAST_FLAK} if cls.case in EAGLE_COAST_CASES else set()
            if cls.case in EAGLE_TEN_CASES:
                coast.update(xy(u,v,m.w) for _,u,v in MORE_FLAK)
            for p in self.flak_positions:
                a,b = self.pos(p)
                radius = 5 if p in coast else 8
                draw.ellipse((a-radius-1,b-radius-1,a+radius+1,b+radius+1),outline=INK,width=4)
                draw.ellipse((a-radius,b-radius,a+radius,b+radius),outline=GOLD,width=2)
            if coast and cls.case in EAGLE_GROUP_CASES:
                a,b = self.pos(max(coast))
                draw.line((a-5,b+5,a-32,b+32,a-54,b+32),self.red,2)
                self.tag(a-88,b+32,f'东岸 × {len(coast)}',self.red)
            elif coast:
                a,b = self.pos(min(coast))
                draw.line((a+5,b-5,a+35,b-35,a+56,b-35),self.red,2)
                self.tag(a+99,b-35,f'东岸 × {len(coast)}',self.red)
            river = set(self.flak_positions)-coast
            a,b = self.pos(min(river))
            side = 1 if len(self.flak_positions)==1 else -1
            draw.line((a+9*side,b,a+38*side,b,a+50*side,b-12),self.red,2)
            self.tag(a+94*side,b-12,f'矿区 × {len(river)}' if coast else self.flak_label,self.red)
            if cls.case in EAGLE_GROUP_CASES:
                ship, = [p for _,_,n,p,_ in m.objects if n=='AEGIS']
                sx,sy = self.pos(ship)
                draw.ellipse((sx-10,sy-10,sx+10,sy+10),outline=GOLD,width=3)
                draw.line((sx+10,sy,sx+28,sy),GOLD,2)
                self.tag(sx+48,sy,'神盾',self.red)
            draw.ellipse((x-9,y-9,x+9,y+9),self.blue,WHITE,3)
            if x+150 > self.side-38:
                draw.line((x,y+9,x,y+34),self.blue,2)
                self.tag(x,y+46,'黑鹰增援点',self.blue)
            else:
                draw.line((x+9,y,x+48,y),self.blue,2)
                self.tag(x+96,y,'黑鹰增援点',self.blue)
            draw.ellipse((tx-21,ty-21,tx+21,ty+21),outline=GOLD,width=3)
            return
        if self.shipyard:
            x,y = self.pos(m.wp[12])
            orders = cls.production.assaults
            pickup = next((o for o in orders if o.load_at_rally),None)
            dread = next((o for o in orders if o.force==((1,'DRED'),)),None)
            def leg(ax,ay,wx,wy,color=GOLD):
                for i in range(2,13,2):
                    dash = [(ax+(wx-ax)*t/16,ay+(wy-ay)*t/16) for t in (i,i+1)]
                    draw.line(dash,INK,5)
                    draw.line(dash,color,3)
            if pickup and cls.case!='coasttimeout':
                sx,sy = self.pos(m.wp[pickup.lane])
                leg(sx,sy,*self.pos(m.wp[11]))
                if cls.naval_island:
                    # Mark the boarding and river-mouth waypoints without drawing through the island.
                    leg(sx,sy,x-69,y-44)
                    leg(x-69,y-44,x,y)
                else:
                    leg(sx,sy,x,y)
                draw.ellipse((sx-14,sy-14,sx+14,sy+14),outline=INK,width=6)
                draw.ellipse((sx-13,sy-13,sx+13,sy+13),outline=GOLD,width=3)
                draw.line((sx+7,sy-12,sx+33,sy-42),'#875616',2)
                self.tag(sx+42,sy-52,'① 北岸接载','#875616')
                if pickup.unload_at is not None:
                    tx,ty = self.pos(m.wp[pickup.unload_at])
                    leg(tx,ty,x,y)
                    draw.ellipse((tx-14,ty-14,tx+14,ty+14),outline=INK,width=6)
                    draw.ellipse((tx-13,ty-13,tx+13,ty+13),outline=GOLD,width=3)
                    if dread:
                        draw.line((tx,ty+14,tx,ty+24),'#875616',2)
                        self.tag(tx,ty+33,'③ 南岸卸车','#875616')
                    else:
                        draw.line((tx+11,ty+9,tx+38,ty+28),'#875616',2)
                        self.tag(tx+81,ty+28,'③ 南岸卸车','#875616')
            if cls.naval_island:
                sx,sy = self.pos((73,35))
                start,end = (12,40) if pickup else (-12,-52)
                draw.line((sx+start,sy,sx+end,sy),'#875616',2)
                self.tag(sx+end+(23 if pickup else -23),sy,'小岛','#875616')
            if not cls.naval_island and any(not o.load_at_rally for o in orders):
                _,start = self.pos(m.wp[11])
                color = '#74e5ee' if pickup else GOLD
                for offset in range(start+30,y-24,14):
                    draw.line((x,offset,x,offset+8),INK,5)
                    draw.line((x,offset,x,offset+8),color,3)
                draw.polygon(((x-7,y-28),(x+7,y-28),(x,y-17)),color)
            if dread and len(dread.via)>1:
                firing_point = m.wp[dread.via[-1]]
                tx,ty = self.pos(firing_point)
                color = '#74e5ee' if pickup else GOLD
                leg(x,y,tx,ty,color)
                draw.ellipse((tx-13,ty-13,tx+13,ty+13),outline=INK,width=6)
                draw.ellipse((tx-12,ty-12,tx+12,ty+12),outline=color,width=3)
                draw.line((tx+8,ty-10,tx+30,ty-32),'#875616',2)
                report = pickup and pickup.after_arrival_of==dread.name
                self.tag(tx+60,ty-42,'到位信号' if report else '近岸路点','#875616')
                for _,h,name,p,_ in m.objects:
                    if name!='GAPOWR' or h!=cls.player+' House':
                        continue
                    px,py = self.pos(center(p,name))
                    if 8<=dist(firing_point,center(p,name))<=25:
                        draw.ellipse((px-18,py-18,px+18,py+18),outline=GOLD,width=3)
                        if dread.attack_waypoints:
                            labels = ('首攻电厂','次攻电厂') if pickup else ('① 电厂','② 电厂')
                            self.tag(px+55,py,labels[0] if p==m.wp[dread.attack_waypoints[0]] else labels[1],self.blue)
                        else:
                            self.tag(px+45,py,'电厂',self.blue)
                    elif pickup and pickup.target==9 and cls.case!='coasttimeout':
                        draw.ellipse((px-18,py-18,px+18,py+18),outline=self.red,width=3)
                        # Keep the southern label off the row of Grizzlies.
                        dx,dy = (58,-8) if py>self.y0+400 else (0,-36)
                        self.tag(px+dx,py+dy,'内陆电厂',self.red)
            draw.ellipse((x-14,y-14,x+14,y+14),outline=INK,width=6)
            draw.ellipse((x-13,y-13,x+13,y+13),outline=GOLD,width=3)
            draw.line((x-14,y,x-36,y),'#875616',2)
            self.tag(x-82,y,'经过河口' if cls.case=='coasttimeout' else
                     '② 经过河口' if pickup and pickup.unload_at is not None else
                     '② 河口观察' if pickup else '河口路点 12','#875616')
            for _,u,v in cls.naval_guards:
                sx,sy = self.pos(xy(u,v,m.w))
                draw.ellipse((sx-11,sy-11,sx+11,sy+11),outline=WHITE,width=4)
                draw.ellipse((sx-10,sy-10,sx+10,sy+10),outline=BLUE,width=3)
                if pickup:
                    draw.line((sx,sy+10,sx,sy+32),self.blue,3)
                    self.tag(sx,sy+42,'警戒驱逐舰',self.blue)
                else:
                    draw.line((sx-9,sy+6,sx-30,sy+26,sx-51,sy+26),self.blue,3)
                    self.tag(sx-92,sy+26,'警戒驱逐舰',self.blue)
        elif self.flank or self.bridge_sentry or cls.case=='bridgewatch':
            x,y = self.pos(m.wp[cls.reserve[1]])
            draw.ellipse((x-9,y-9,x+9,y+9),outline=self.blue,width=3)
            draw.line((x+7,y-7,x+28,y-28,x+52,y-28),self.blue,2)
            self.tag(x+82,y-28,'灰熊出发',self.blue)
        elif self.mine_raid_trial:
            x,y = self.pos(m.wp[cls.reserve[1]])
            draw.ellipse((x-10,y-10,x+10,y+10),outline=self.blue,width=3)
            draw.line((x-10,y,x-33,y,x-46,y-13),self.blue,2)
            self.tag(x-88,y-13,'灰熊出发',self.blue)
            for _,_,name,p,_ in m.objects:
                if name=='HARV':
                    x,y = self.pos(p)
                    draw.ellipse((x-10,y-10,x+10,y+10),outline=self.red,width=3)
            x,y = self.pos(m.wp[17])
            draw.line((x+10,y,x+40,y),self.red,2)
            self.tag(x+91,y,'矿车共用警报' if cls.mine_posts else '两辆矿车',self.red)
            x,y = self.pos(m.wp[4])
            draw.rectangle((x-8,y-8,x+8,y+8),outline=INK,width=4)
            draw.rectangle((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
            draw.line((x-8,y,x-36,y),'#875616',2)
            self.tag(x-70,y,'常驻犀牛' if self.sentry else '护卫集结','#875616')
        elif self.split and self.group:
            for order in cls.production.assaults:
                label,bg = self.sides[cls.command_for(order.lane)+' House']
                x,y = self.pos(m.wp[order.lane])
                sign = -1 if order.lane==1 else 1
                draw.ellipse((x-11,y-11,x+11,y+11),outline=INK,width=4)
                draw.ellipse((x-10,y-10,x+10,y+10),outline=bg,width=3)
                draw.line((x+8*sign,y+7,x+29*sign,322),bg,2)
                self.tag(x+55*sign,322,label+'集结',bg)
        elif self.kirov and cls.production.assaults[0].via:
            wp, = cls.production.assaults[0].via
            x,y = self.pos(m.wp[wp])
            fx,fy = self.pos(center(self.structures['NAWEAP'],'NAWEAP'))
            # Mark only the scripted leg. The engine chooses the attack target.
            for i in range(4,13,2):
                segment = [(fx+(x-fx)*t/15,fy+(y-fy)*t/15) for t in (i,i+1)]
                draw.line(segment,INK,5)
                draw.line(segment,GOLD,2)
            draw.ellipse((x-13,y-13,x+13,y+13),outline=INK,width=5)
            draw.ellipse((x-12,y-12,x+12,y+12),outline=GOLD,width=3)
            draw.line((x+13,y,x+36,y),'#875616',2)
            self.tag(x+78,y,f'北岸路点 {wp}','#875616')
        elif self.group or cls.case in BRANCH_CASES:
            x,y = self.pos(m.wp[1])
            draw.ellipse((x-16,y-16,x+16,y+16),outline=INK,width=4)
            draw.ellipse((x-15,y-15,x+15,y+15),outline=GOLD,width=2)
            if len(self.factories)>1:
                draw.line((x+15,y,x+40,y),'#875616',2)
                self.tag(x+81,y,'北岸集结点','#875616')
            else:
                draw.line((x+11,y-11,x+30,y-32,x+40,y-32),'#875616',2)
                self.tag(x+81,y-32,'北岸集结点','#875616')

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
        elif cls.case in AIR_GROUND_CASES:
            if cls.case in ('sharedguard','splitair'):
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
        if self.fort:
            added = ['双重工','兵营','雷达','矿厂','矿车 × 2','犀牛 × 5','碉堡','防空炮','磁暴线圈 × 2']
        elif self.airguard:
            added = [self.flak_label]
            if cls.case in EAGLE_GROUP_CASES:
                added.append('神盾 × 1')
        elif self.base_defense:
            added.extend(['矿车 × 2','犀牛 × 5'])
        text(side,y0+119,'每家配置' if self.split else '苏军加装',17,self.muted)
        for i in range(2):
            names = '、'.join(added[5*i:5*i+5])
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
                or self.flank or self.bridge_sentry or self.bridge_post or self.power_loss or self.shipyard or self.airguard):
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
