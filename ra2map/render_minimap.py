"""Render a tactical plan from RA2 map data. It is not a screenshot or a passability oracle."""
import argparse
import math
import random
from pathlib import Path
from PIL import Image, ImageColor, ImageDraw
from . import maplib as ml
from .naval import SHIPS

PALETTE = dict(snow='#dbe6ea', ground='#adbc93', grass='#97b9ae', rock='#9eafbc',
               cliff='#596c7b', ramp='#afbdca', road='#798897', concrete='#a2b1bf',
               water='#23648b', shore='#80b5c9', ice='#b8dce6', bridge='#92785e', unknown='#b4b8c4')
HOUSES = dict(Alliance='#0075c8', Americans='#1577c4', Russians='#d23532',
              Confederation='#993ea8', Neutral='#987039', Arabs='#d38522',
              British='#2e9589', French='#3da2d3', Germans='#68902e', Africans='#ec6c23')
TECH = {'CAOILD','CAOUTP','CATHOSP','CAAIRP'}
DEFENSE = {'GAPILL','NALASR','NAFLAK','TESLA','NASAM','ATESLA','GTGCAN'}
FOOTPRINT = {'GAYARD':(4,4),'NAYARD':(4,4),
             'GACNST':(4,4),'GAPOWR':(2,2),'GAREFN':(4,3),'GAPILE':(2,3),
             'GAAIRC':(4,3),
             'NANRCT':(4,4),'NATECH':(3,3),'NARADR':(2,2),'NAHAND':(2,2),
             'NAWEAP':(3,4),'CAOILD':(2,2),'CAOUTP':(3,3),'CATHOSP':(3,3),
             'NACNST':(4,4),'NAREFN':(4,3),'NADEPT':(3,3),'GATECH':(3,3),
             'GAWEAP':(3,4),'NAPOWR':(2,2),'CAAIRP':(4,3),'CAFARM01':(3,3),'CAFARM02':(1,1),
             **{f'CAHSE0{n}':(2,2) for n in range(1,5)}}


def color(house):
    return HOUSES.get(house.split(' ')[0], '#805d70')


def cell_of_iso(x,y,width):
    return tuple(math.floor(k) for k in ml.project(x,y,width))


def get_size(text):
    return tuple(map(int,dict(ml.entries(ml.sections(text)['Map']))['Size'].split(',')[2:]))


def center(p, name):
    w,h = FOOTPRINT.get(name,(1,1))
    return p[0]+(w-1)/2, p[1]+(h-1)/2


def resource(idx):
    if 27<=idx<=38:
        return 'gem'
    if 102<=idx<=121:
        return 'ore'
    return 'other'


def pixels(m, p, scale, local=False):
    u,v = ml.project(*p,m.w)
    left,top = m.local[:2] if local else (0,0)
    return round((u-left+.5)*scale),round((v-top+.25)*scale)


def render(m, scale=4, local=False, viewport=False, terrain_only=False):
    if not 2 <= scale <= 40:
        raise ValueError('scale must be 2..40')
    w,h = m.local[2:] if local else (m.w,m.h)
    if w*h*scale**2>48_000_000:
        raise ValueError('reduce the preview scale')
    s = scale*2
    im = Image.new('RGB',(w*s,h*s), PALETTE['snow' if m.theater=='SNOW' else 'ground'])
    d = ImageDraw.Draw(im)
    rnd = random.Random(31)
    pt = lambda p:pixels(m,p,s,local)
    def diamond(x,y,r,fill,outline=None,width=1):
        d.polygon([(x-r,y),(x,y-r),(x+r,y),(x,y+r)],fill,outline,width)
    def circle(x,y,r,fill,border=None,wid=1):
        d.ellipse((x-r,y-r,x+r,y+r),fill,border,wid)
    def shade(hexcode,offset):
        return tuple(max(0,min(255,v+offset)) for v in ImageColor.getrgb(hexcode))

    for p,t in m.tiles.items():
        x,y = pt(p)
        k = m.kind(p)
        shift = rnd.randint(-4,4)+min(12,t['level']*2)
        if k=='water':
            shift += (t['index']%3-1)*3
        if k=='cliff':
            shift += 15 if t['level'] else -12
        if k=='road':
            shift=0
        # All tile centers, including the half row, occupy one visible diamond.
        diamond(x,y,s//2,shade(PALETTE[k],shift))
        if k=='road' and t['index'] in (293,294):
            sign = 1 if t['index']==293 else -1
            if t['sub']==1:
                d.line((x-s*.14,y-sign*s*.14,x+s*.14,y+sign*s*.14),'#e7deba',max(1,s//16))
        if k=='water' and rnd.random()<.15:
            d.line((x-s*.22,y,x+s*.22,y),'#4688a6',max(1,s//20))
        if k=='rock' and rnd.random()<.20:
            d.line((x-s*.2,y+s*.12,x+s*.2,y-s*.12),'#8091a2',max(1,s//18))

    for p,(idx,frame) in m.overlay.items():
        if p not in m.tiles:
            continue
        x,y = pt(p)
        k = resource(idx)
        if idx in (74,75,76,77,92,94,83,84,85,86,96,98) and frame<3:
            # Low wooden bridges use one overlay for each lane, with rails at the edges.
            direction = 1 if idx in (74,75,76,77,92,94) else -1
            def board(i,j):
                return x+direction*(i-j)*s/2,y+(i+j)*s/2
            diamond(x,y,s//2,shade('#c99a62',6*(idx%4-2)))
            for i in (-.5,0):
                d.line((*board(i,-.5),*board(i,.5)),'#785033',max(1,s//14))
            if frame!=1:
                j = (frame-1)*.46
                d.line((*board(-.5,j),*board(.5,j)),'#533421',max(1,s//6))
                d.line((*board(-.5,j),*board(.5,j)),'#f0c88c',max(1,s//16))
        elif k=='other':
            diamond(x,y,s*.31, '#536173' if idx not in (2,26) else '#364558')
        else:
            c,b = ('#b43eab','#702773') if k=='gem' else ('#f2b629','#b2781a')
            r = s*(.22+min(11,frame)*.016)
            diamond(x,y,r,c,b,max(1,s//20))
            diamond(x-r*.18,y-r*.24,r*.39,'#f2b3ff' if k=='gem' else '#ffe88b')

    for p,name in sorted(m.terrain.items(),key=lambda entry:sum(entry[0])):
        x,y = pt(p)
        if name.startswith('TREE'):
            r = rnd.uniform(.32,.52)*s
            d.polygon([(x-r,y+r*.43),(x,y-r*1.38),(x+r,y+r*.43)],'#245950')
            d.polygon([(x-r*.62,y),(x,y-r*1.38),(x+r*.52,y)],'#408374')
            d.line((x,y+r*.43,x,y+r*.65),'#214c47',max(1,s//9))
        elif name.startswith('TIBTRE'):
            circle(x,y,s*.5,'#f5cc55','#7b5526',max(1,s//10))
        else:
            diamond(x,y,s*.36,'#617783')

    if not terrain_only:
        for section,house,name,p,_ in m.objects:
            x,y = pt(center(p,name) if section=='Structures' else p)
            c = '#766b62' if house=='Neutral House' else color(house)
            if name in TECH:
                c = '#ae691c'
            edge = '#fffaf1'
            line = max(1,s//10)
            if section!='Structures':
                if name in SHIPS:
                    r = s*.84
                    d.polygon([(x-r,y-r*.44),(x+r*.45,y-r*.44),(x+r,y),
                               (x+r*.45,y+r*.44),(x-r,y+r*.44)],c,edge,line)
                    d.line((x-r*.52,y,x+r*.16,y),edge,line)
                elif section=='Infantry':
                    circle(x,y,s*.31,c,edge,max(1,line//2))
                elif section=='Aircraft':
                    d.polygon([(x-s*.55,y+s*.4),(x,y-s*.6),(x+s*.55,y+s*.4)],c,edge,line)
                else:
                    r=s*.46
                    d.rounded_rectangle((x-r,y-r*.73,x+r,y+r*.73),r*.32,c,edge,line)
                    d.line((x,y,x+r*.95,y-r*.95),c,line)
                continue
            if name in DEFENSE:
                circle(x,y,s*.62,c,edge,line)
                if name=='ATESLA':
                    diamond(x,y,s*.39,edge)
                    diamond(x,y,s*.17,c)
                else:
                    circle(x,y,s*.23,edge)
                continue
            wb,hb = FOOTPRINT.get(name,(1,1))
            r = s * (.56 if wb==1 else min(wb,hb)*.46)
            diamond(x,y+r*.14,r,'#425267')
            diamond(x,y,r,c,edge,line)
            if name in TECH:
                if name=='CAOILD':
                    d.polygon([(x,y-r*.58),(x-r*.28,y),(x+r*.28,y)],edge)
                    circle(x,y+r*.1,r*.29,edge)
                elif name=='CAAIRP':
                    d.line((x,y-r*.58,x,y+r*.58),edge,line)
                    d.line((x-r*.48,y,x,y-r*.2,x+r*.48,y),edge,line)
                    d.line((x-r*.22,y+r*.42,x+r*.22,y+r*.42),edge,line)
                elif name=='CATHOSP':
                    for dx,dy in [(.47,.14),(.14,.47)]:
                        d.rectangle((x-dx*r,y-dy*r,x+dx*r,y+dy*r),edge)
                else:
                    diamond(x,y,r*.34,edge)
            elif name in ('GAYARD','NAYARD'):
                d.line((x,y-r*.36,x,y+r*.46),edge,line)
                circle(x,y-r*.33,r*.14,c,edge,line)
                d.arc((x-r*.46,y-r*.48,x+r*.46,y+r*.46),12,168,edge,line)
            elif name=='NANRCT':
                circle(x,y,r*.16,edge)
                for a in (0,120,240):
                    d.pieslice((x-r*.58,y-r*.58,x+r*.58,y+r*.58),a,a+60,edge)
                circle(x,y,r*.24,c)
                circle(x,y,r*.14,edge)
            elif name=='NATECH':
                d.rectangle((x-r*.36,y-r*.36,x+r*.36,y+r*.36),None,edge,line)
                circle(x,y,r*.13,edge)
            elif name in ('GACNST','NACNST'):
                for dy in (-.18,.15):
                    d.line([(x-r*.42,y+r*(dy+.15)),(x,y+r*(dy-.1)),
                            (x+r*.42,y+r*(dy+.15))],edge,line)
            elif wb>1:
                diamond(x,y,r*.34,edge)
    if viewport:
        d.rectangle((int(im.width*.52),int(im.height*.04),im.width-2,int(im.height*.52)),
                    outline='#effbff',width=4)
    return im.resize((w*scale,h*scale),Image.Resampling.LANCZOS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--scale',type=int,default=4)
    parser.add_argument('--local',action='store_true',help='crop to LocalSize')
    parser.add_argument('--viewport',action='store_true',help='illustrative camera box only')
    parser.add_argument('--terrain-only',action='store_true',help='hide buildings and units')
    args = parser.parse_args()
    if args.destination.suffix.lower()!='.png':
        parser.error('choose a .png output file')
    m = ml.Map(args.source)
    im = render(m,args.scale,args.local,args.viewport,args.terrain_only)
    im.save(args.destination)
    unknown = sum(m.kind(p)=='unknown' for p in m.tiles)
    print(f'{args.destination} {im.width}x{im.height}, {len(m.tiles)} tiles, '
          f'{unknown} unclassified, {len(m.overlay)} overlays, {len(m.objects)} objects')


if __name__=='__main__':
    main()
