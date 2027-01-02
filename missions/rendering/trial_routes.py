"""Draw routes over the proving ground, using the sheet projection and palette."""
from math import dist
from ra2map.render_minimap import center
from ra2map.terrain import xy
from missions.briefing import INK, WHITE, GOLD, BLUE
from missions.experiments.assault import BRANCH_CASES
from missions.experiments.air import (
    EAGLE_COAST_CASES, EAGLE_GROUP_CASES, EAGLE_TEN_CASES, MORE_FLAK, EAST_FLAK,
)


def air_route(sheet):
    m, cls, draw = sheet.m, sheet.trial, sheet.draw
    x,y = sheet.pos(m.wp[cls.reserve[1]])
    tx,ty = sheet.pos(m.wp[cls.reserve_strike])
    turns = [sheet.pos(m.wp[k]) for k in cls.approaches[cls.reserve[1]]]
    route = [(x,y),*turns,(tx,ty)]
    for (ax,ay),(bx,by) in zip(route,route[1:]):
        steps = max(6,2*round(dist((ax,ay),(bx,by))/28))
        for i in range(1,steps-1,2):
            line = [(ax+(bx-ax)*t/steps,ay+(by-ay)*t/steps) for t in (i,i+1)]
            draw.line(line,INK,5)
            draw.line(line,GOLD,3)
    for index,(a,b) in enumerate(turns,1):
        draw.ellipse((a-12,b-12,a+12,b+12),sheet.blue,GOLD,2)
        sheet.text(a,b,str(index),14,WHITE,True,'mm')
    coast = {xy(u,v,m.w) for _,u,v in EAST_FLAK} if cls.case in EAGLE_COAST_CASES else set()
    if cls.case in EAGLE_TEN_CASES:
        coast.update(xy(u,v,m.w) for _,u,v in MORE_FLAK)
    for p in sheet.flak_positions:
        a,b = sheet.pos(p)
        radius = 5 if p in coast else 8
        draw.ellipse((a-radius-1,b-radius-1,a+radius+1,b+radius+1),outline=INK,width=4)
        draw.ellipse((a-radius,b-radius,a+radius,b+radius),outline=GOLD,width=2)
    if coast and cls.case in EAGLE_GROUP_CASES:
        a,b = sheet.pos(max(coast))
        draw.line((a-5,b+5,a-32,b+32,a-54,b+32),sheet.red,2)
        sheet.tag(a-88,b+32,f'东岸 × {len(coast)}',sheet.red)
    elif coast:
        a,b = sheet.pos(min(coast))
        draw.line((a+5,b-5,a+35,b-35,a+56,b-35),sheet.red,2)
        sheet.tag(a+99,b-35,f'东岸 × {len(coast)}',sheet.red)
    river = set(sheet.flak_positions)-coast
    a,b = sheet.pos(min(river))
    side = 1 if len(sheet.flak_positions)==1 else -1
    draw.line((a+9*side,b,a+38*side,b,a+50*side,b-12),sheet.red,2)
    sheet.tag(a+94*side,b-12,f'矿区 × {len(river)}' if coast else sheet.flak_label,sheet.red)
    if cls.case in EAGLE_GROUP_CASES:
        ship, = [p for _,_,n,p,_ in m.objects if n=='AEGIS']
        sx,sy = sheet.pos(ship)
        draw.ellipse((sx-10,sy-10,sx+10,sy+10),outline=GOLD,width=3)
        draw.line((sx+10,sy,sx+28,sy),GOLD,2)
        sheet.tag(sx+48,sy,'神盾',sheet.red)
    draw.ellipse((x-9,y-9,x+9,y+9),sheet.blue,WHITE,3)
    if x+150 > sheet.side-38:
        draw.line((x,y+9,x,y+34),sheet.blue,2)
        sheet.tag(x,y+46,'黑鹰增援点',sheet.blue)
    else:
        draw.line((x+9,y,x+48,y),sheet.blue,2)
        sheet.tag(x+96,y,'黑鹰增援点',sheet.blue)
    draw.ellipse((tx-21,ty-21,tx+21,ty+21),outline=GOLD,width=3)


def naval_route(sheet):
    m, cls, draw = sheet.m, sheet.trial, sheet.draw
    x,y = sheet.pos(m.wp[12])
    orders = cls.production.assaults
    pickup = next((o for o in orders if o.load_at_rally),None)
    dread = next((o for o in orders if o.force==((1,'DRED'),)),None)
    def leg(ax,ay,wx,wy,color=GOLD):
        for i in range(2,13,2):
            dash = [(ax+(wx-ax)*t/16,ay+(wy-ay)*t/16) for t in (i,i+1)]
            draw.line(dash,INK,5)
            draw.line(dash,color,3)
    if cls.case=='yardpatrol':
        points = [sheet.pos(m.wp[i]) for i in (12,24,25)]
        for a,b,color in zip(points,points[1:],(GOLD,'#74e5ee')):
            leg(*a,*b,color)
        for px,py in points:
            draw.ellipse((px-7,py-7,px+7,py+7),INK,GOLD,3)
        sheet.tag(x-65,y,'巡逻折返','#875616')
        for _,u,v in cls.naval_guards:
            sx,sy = sheet.pos(xy(u,v,m.w))
            draw.ellipse((sx-9,sy-9,sx+9,sy+9),outline=BLUE,width=3)
        tx,ty = sheet.pos(next(p for _,_,n,p,_ in m.objects if n=='SAPC'))
        draw.ellipse((tx-8,ty-8,tx+8,ty+8),outline=sheet.red,width=3)
        sheet.tag(tx-83,ty-7,'运输艇报警',sheet.red)
        sheet.tag(tx-88,ty+27,'驱逐舰 × 4',sheet.blue)
        return
    if pickup and cls.case!='coasttimeout':
        sx,sy = sheet.pos(m.wp[pickup.lane])
        leg(sx,sy,*sheet.pos(m.wp[11]))
        if cls.naval_island:
            # Mark the boarding and river-mouth waypoints without drawing through the island.
            leg(sx,sy,x-69,y-44)
            leg(x-69,y-44,x,y)
        else:
            leg(sx,sy,x,y)
        draw.ellipse((sx-14,sy-14,sx+14,sy+14),outline=INK,width=6)
        draw.ellipse((sx-13,sy-13,sx+13,sy+13),outline=GOLD,width=3)
        draw.line((sx+7,sy-12,sx+33,sy-42),'#875616',2)
        sheet.tag(sx+42,sy-52,'① 北岸接载','#875616')
        if pickup.unload_at is not None:
            tx,ty = sheet.pos(m.wp[pickup.unload_at])
            leg(tx,ty,x,y)
            draw.ellipse((tx-14,ty-14,tx+14,ty+14),outline=INK,width=6)
            draw.ellipse((tx-13,ty-13,tx+13,ty+13),outline=GOLD,width=3)
            if dread:
                draw.line((tx,ty+14,tx,ty+24),'#875616',2)
                sheet.tag(tx,ty+33,'③ 南岸卸车','#875616')
            else:
                draw.line((tx+11,ty+9,tx+38,ty+28),'#875616',2)
                sheet.tag(tx+81,ty+28,'③ 南岸卸车','#875616')
    if cls.naval_island:
        sx,sy = sheet.pos((73,35))
        start,end = (12,40) if pickup else (-12,-52)
        draw.line((sx+start,sy,sx+end,sy),'#875616',2)
        sheet.tag(sx+end+(23 if pickup else -23),sy,'小岛','#875616')
    if not cls.naval_island and any(not o.load_at_rally for o in orders):
        _,start = sheet.pos(m.wp[11])
        color = '#74e5ee' if pickup else GOLD
        for offset in range(start+30,y-24,14):
            draw.line((x,offset,x,offset+8),INK,5)
            draw.line((x,offset,x,offset+8),color,3)
        draw.polygon(((x-7,y-28),(x+7,y-28),(x,y-17)),color)
    if dread and len(dread.via)>1:
        firing_point = m.wp[dread.via[-1]]
        tx,ty = sheet.pos(firing_point)
        color = '#74e5ee' if pickup else GOLD
        leg(x,y,tx,ty,color)
        draw.ellipse((tx-13,ty-13,tx+13,ty+13),outline=INK,width=6)
        draw.ellipse((tx-12,ty-12,tx+12,ty+12),outline=color,width=3)
        draw.line((tx+8,ty-10,tx+30,ty-32),'#875616',2)
        report = pickup and pickup.after_arrival_of==dread.name
        sheet.tag(tx+60,ty-42,'到位信号' if report else '近岸路点','#875616')
        for _,h,name,p,_ in m.objects:
            if name!='GAPOWR' or h!=cls.player+' House':
                continue
            px,py = sheet.pos(center(p,name))
            if 8<=dist(firing_point,center(p,name))<=25:
                draw.ellipse((px-18,py-18,px+18,py+18),outline=GOLD,width=3)
                if dread.attack_waypoints:
                    labels = ('首攻电厂','次攻电厂') if pickup else ('① 电厂','② 电厂')
                    sheet.tag(px+55,py,labels[0] if p==m.wp[dread.attack_waypoints[0]] else labels[1],sheet.blue)
                else:
                    sheet.tag(px+45,py,'电厂',sheet.blue)
            elif pickup and pickup.target==9 and cls.case!='coasttimeout':
                draw.ellipse((px-18,py-18,px+18,py+18),outline=sheet.red,width=3)
                # Keep the southern label off the row of Grizzlies.
                dx,dy = (58,-8) if py>sheet.y0+400 else (0,-36)
                sheet.tag(px+dx,py+dy,'内陆电厂',sheet.red)
    draw.ellipse((x-14,y-14,x+14,y+14),outline=INK,width=6)
    draw.ellipse((x-13,y-13,x+13,y+13),outline=GOLD,width=3)
    draw.line((x-14,y,x-36,y),'#875616',2)
    sheet.tag(x-82,y,'经过河口' if cls.case=='coasttimeout' else
             '② 经过河口' if pickup and pickup.unload_at is not None else
             '② 河口观察' if pickup else '河口路点 12','#875616')
    for _,u,v in cls.naval_guards:
        sx,sy = sheet.pos(xy(u,v,m.w))
        draw.ellipse((sx-11,sy-11,sx+11,sy+11),outline=WHITE,width=4)
        draw.ellipse((sx-10,sy-10,sx+10,sy+10),outline=BLUE,width=3)
        if pickup:
            draw.line((sx,sy+10,sx,sy+32),sheet.blue,3)
            sheet.tag(sx,sy+42,'警戒驱逐舰',sheet.blue)
        else:
            draw.line((sx-9,sy+6,sx-30,sy+26,sx-51,sy+26),sheet.blue,3)
            sheet.tag(sx-92,sy+26,'警戒驱逐舰',sheet.blue)


def ground_route(sheet):
    m, cls, draw = sheet.m, sheet.trial, sheet.draw
    if sheet.flank or sheet.bridge_sentry or cls.case=='bridgewatch':
        x,y = sheet.pos(m.wp[cls.reserve[1]])
        draw.ellipse((x-9,y-9,x+9,y+9),outline=sheet.blue,width=3)
        draw.line((x+7,y-7,x+28,y-28,x+52,y-28),sheet.blue,2)
        sheet.tag(x+82,y-28,'灰熊出发',sheet.blue)
    elif sheet.mine_raid_trial:
        x,y = sheet.pos(m.wp[cls.reserve[1]])
        draw.ellipse((x-10,y-10,x+10,y+10),outline=sheet.blue,width=3)
        draw.line((x-10,y,x-33,y,x-46,y-13),sheet.blue,2)
        sheet.tag(x-88,y-13,'灰熊出发',sheet.blue)
        for _,_,name,p,_ in m.objects:
            if name=='HARV':
                x,y = sheet.pos(p)
                draw.ellipse((x-10,y-10,x+10,y+10),outline=sheet.red,width=3)
        x,y = sheet.pos(m.wp[17])
        draw.line((x+10,y,x+40,y),sheet.red,2)
        sheet.tag(x+91,y,'矿车共用警报' if cls.mine_posts else '两辆矿车',sheet.red)
        x,y = sheet.pos(m.wp[4])
        draw.rectangle((x-8,y-8,x+8,y+8),outline=INK,width=4)
        draw.rectangle((x-7,y-7,x+7,y+7),outline=GOLD,width=2)
        draw.line((x-8,y,x-36,y),'#875616',2)
        sheet.tag(x-70,y,'常驻犀牛' if sheet.sentry else '护卫集结','#875616')
    elif sheet.split and sheet.group:
        for order in cls.production.assaults:
            label,bg = sheet.sides[cls.command_for(order.lane)+' House']
            x,y = sheet.pos(m.wp[order.lane])
            sign = -1 if order.lane==1 else 1
            draw.ellipse((x-11,y-11,x+11,y+11),outline=INK,width=4)
            draw.ellipse((x-10,y-10,x+10,y+10),outline=bg,width=3)
            draw.line((x+8*sign,y+7,x+29*sign,322),bg,2)
            sheet.tag(x+55*sign,322,label+'集结',bg)
    elif sheet.kirov and cls.production.assaults[0].via:
        wp, = cls.production.assaults[0].via
        x,y = sheet.pos(m.wp[wp])
        fx,fy = sheet.pos(center(sheet.structures['NAWEAP'],'NAWEAP'))
        # Mark only the scripted leg. The engine chooses the attack target.
        for i in range(4,13,2):
            segment = [(fx+(x-fx)*t/15,fy+(y-fy)*t/15) for t in (i,i+1)]
            draw.line(segment,INK,5)
            draw.line(segment,GOLD,2)
        draw.ellipse((x-13,y-13,x+13,y+13),outline=INK,width=5)
        draw.ellipse((x-12,y-12,x+12,y+12),outline=GOLD,width=3)
        draw.line((x+13,y,x+36,y),'#875616',2)
        sheet.tag(x+78,y,f'北岸路点 {wp}','#875616')
    elif sheet.group or cls.case in BRANCH_CASES:
        x,y = sheet.pos(m.wp[1])
        draw.ellipse((x-16,y-16,x+16,y+16),outline=INK,width=4)
        draw.ellipse((x-15,y-15,x+15,y+15),outline=GOLD,width=2)
        if len(sheet.factories)>1:
            draw.line((x+15,y,x+40,y),'#875616',2)
            sheet.tag(x+81,y,'北岸集结点','#875616')
        else:
            draw.line((x+11,y-11,x+30,y-32,x+40,y-32),'#875616',2)
            sheet.tag(x+81,y-32,'北岸集结点','#875616')
