"""Publish the mission and a Chinese operations chart from a verified export."""
import math

from PIL import Image, ImageDraw

from ra2map import render_minimap as rm
from .registry import select
from .pipeline import publish
from .briefing import font as chart_font

INK, PANEL, LINE = '#0b2030','#102b3c','#33505d'
PALE, TEXT, MUTED = '#eef6f5','#d0e2e8','#94b3c1'
GOLD, CYAN, ORANGE = '#ffce77','#66e6ef','#ff934f'
RED, BLUE = '#b43031','#005a98'


def font(size,bold=False):
    return chart_font(size*2,bold)


def briefing(m,cls,preview):
    # Compose at twice the output resolution so route lines and type stay crisp.
    scale = 6
    left,top = 36,132
    w,h = (s*scale for s in m.local[2:])
    page = Image.new('RGB',(1536*2,1192*2),INK)
    draw = ImageDraw.Draw(page)

    def pos(x,y):
        return round(x*2),round(y*2)

    def text(x,y,s,size,color=PALE,bold=False,anchor='lm'):
        draw.text(pos(x,y),s,fill=color,font=font(size,bold),anchor=anchor)

    def line(points,color=LINE,width=1):
        draw.line([pos(*p) for p in points],color,width=round(width*2),joint='curve')

    def rect(x,y,x2,y2,fill,border=None,r=0):
        draw.rounded_rectangle((*pos(x,y),*pos(x2,y2)),2*r,fill,border,2)

    def ring(x,y,r,color,width=2,fill=None):
        draw.ellipse((*pos(x-r,y-r),*pos(x+r,y+r)),fill,color,round(width*2))

    def point(wp):
        x,y = rm.pixels(m,m.wp[wp],scale*2,True)
        return left+x/2,top+y/2

    def route(wps,color):
        points = [point(wp) for wp in wps]
        for a,b in zip(points,points[1:]):
            dist = math.dist(a,b)
            dx,dy = ((q-p)/dist for p,q in zip(a,b))
            def at(t,normal=0):
                return (a[0]+dx*t-dy*normal,a[1]+dy*t+dx*normal)
            for i in range(0,int(dist)-18,15):
                seg = [at(i),at(min(i+8,dist-15))]
                line(seg,INK,5)
                line(seg,color,3)
            for fill,length,width in ((INK,20,10),(color,16,7)):
                vertices = [at(dist),at(dist-length,width),at(dist-length*.77),at(dist-length,-width)]
                draw.polygon([pos(*p) for p in vertices],fill)

    def label(x,y,s,accent=PALE):
        extent = draw.textlength(s,font(17,True))/4+12
        rect(x-extent,y-16,x+extent,y+16,INK,accent,4)
        text(x,y-1,s,17,accent,True,'mm')

    def marker(wp,offset,caption,color,number=None):
        x,y = point(wp)
        x1,y1 = x+offset[0],y+offset[1]
        ratio = 15/math.hypot(*offset)
        pointer = [(x+ratio*offset[0],y+ratio*offset[1]),(x1,y1)]
        line(pointer,INK,5)
        line(pointer,PALE,2)
        ring(x,y,15,INK,5)
        ring(x,y,15,PALE,2)
        ring(x,y,11,color,3)
        if number:
            ring(x1,y1,16,PALE,2,color)
            text(x1,y1-1,str(number),19,PALE,True,'mm')
            x1 += (1 if offset[0]>0 else -1)*(draw.textlength(caption,font(17,True))/4+32)
        label(x1,y1,caption,GOLD if number else PALE)

    # Compass and chart header.
    ring(71,65,29,CYAN,1.5)
    for i in range(4):
        a = math.pi/2*i
        line([(71+26*math.sin(a),65-26*math.cos(a)),
              (71+35*math.sin(a),65-35*math.cos(a))],CYAN,2)
    draw.polygon([pos(71,41),pos(56,82),pos(71,73),pos(86,82)],PALE)
    draw.polygon([pos(71,41),pos(71,73),pos(86,82)],CYAN)
    text(128,38,'盟军战役    /    02',19,CYAN,True)
    text(125,81,'海峡封锁',46,PALE,True)
    line([(351,41),(351,96)],LINE,2)
    text(377,53,'守住东南母港，打通海峡。',26,PALE,True)
    text(377,89,'西线守堤道，海上分兵拦截绕岛舰队。',19,MUTED)
    text(1500,51,'雪地    /    海陆防守反击',22,PALE,True,'rm')
    text(1500,87,f'全图  {m.w} × {m.h}      可玩区域  {m.local[2]} × {m.local[3]}',18,MUTED,False,'rm')
    rect(left-2,top-2,left+w+2,top+h+2,LINE)
    page.paste(preview,pos(left,top))
    for wp in (0,3,11):
        route((wp,*cls.approaches[wp]),ORANGE if wp==0 else CYAN)

    marker(8,(-46,-31),'西岬',RED,1)
    marker(9,(-48,36),'北岸',RED,2)
    marker(10,(43,34),'东角',RED,3)
    marker(7,(48,-32),'苏军船厂',RED,4)
    marker(24,(78,-8),'盟军母港',BLUE)
    marker(6,(-78,12),'西堤',BLUE)
    marker(25,(0,-95),'中岛  ·  机场与油井',INK)
    label(191,168,'西部装甲基地',GOLD)
    label(675,168,'北部海军基地',GOLD)
    label(745,983,'盟军基地',CYAN)
    label(204,1051,'西南矿区',GOLD)
    label(457,559,'内航道',CYAN)
    label(909,549,'外航道',CYAN)
    rect(1092,top,1500,top+h,PANEL)
    x = 1120
    def heading(y,s):
        rect(x,y-10,x+4,y+11,CYAN)
        text(x+18,y,s,24,PALE,True)

    heading(169,'作战目标')
    text(x,218,'保护开局的盟军船厂',22,GOLD,True)
    text(x,251,'母港被毁或我军全灭，任务失败。',18,TEXT)
    text(x,302,'摧毁图中四个目标',22,PALE,True)
    text(x,337,'1 – 3   西岬、北岸和东角的磁暴线圈',18,TEXT)
    text(x,370,'4         苏军船厂，重建后仍保留进度',18,TEXT)
    line([(x,406),(1472,406)])
    heading(445,'开局波次')
    text(1471,446,'触发参数',16,MUTED,False,'rm')
    names = {'E2':'动员兵','FLAKT':'防空兵','HTNK':'犀牛','HTK':'防空车',
             'SUB':'潜艇','HYD':'海蝎','DEST':'驱逐舰','AEGIS':'神盾'}
    for i,(time,wp,force) in enumerate((*cls.waves,cls.reserve)):
        y = 499+i*42
        color = {0:ORANGE,3:CYAN,11:CYAN,22:GOLD}[wp]
        if i==len(cls.waves):
            line([(x,y-23),(1472,y-23)])
        text(x,y,{0:'西堤',3:'内航道',11:'外航道',22:'友援'}[wp],18,color,True)
        text(1204,y,'  '.join(f'{n} {names[unit]}' for n,unit in force),18,TEXT)
        text(1472,y,str(time),19,PALE,True,'rm')
    text(x,798,'计时表示出发时机，抵达还需行军。',17,MUTED)
    line([(x,834),(1472,834)])
    heading(872,'反击要点')
    for y,a,b in [(918,'抢占中岛','用登陆艇送工程师，争取伞兵和油井。'),
                  (1001,'压制后续生产','六波后仍有增兵。截矿、拆厂，防备'),
                  ]:
        text(x,y,a,19,GOLD,True)
        text(x,y+32,b,17,TEXT)
    text(x,1062,'无畏舰导弹和基洛夫空袭。',17,TEXT)

    for x,c,s in ((38,'#0075c8','盟军'),(144,'#d38522','西部苏军'),(287,'#d23532','北部苏军'),
                  (428,'#ae691c','中立设施'),(578,'#f2b629','矿石'),(683,'#b43eab','宝石')):
        ring(x+8,1141,7,PALE,1,c)
        text(x+28,1140,s,18,TEXT)
    for x,c,s in ((805,ORANGE,'陆路'),(928,CYAN,'海路')):
        line([(x,1141),(x+34,1141)],c,3)
        line([(x+25,1134),(x+35,1141),(x+25,1148)],c,3)
        text(x+47,1140,s,18,TEXT)
    text(1500,1140,'静态预览    /    箭头按增援路点绘制',17,MUTED,False,'rm')
    return page.resize((1536,1192),Image.Resampling.LANCZOS)


def build():
    return publish(select(mission=2))


if __name__=='__main__':
    build()
