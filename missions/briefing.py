"""Default operations chart for levels with declarative objectives."""
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from ra2map.render_minimap import pixels

FONTS = Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
INK, WHITE, GOLD, BLUE = '#0b2030','#edf4f6','#ffca74','#7edbe6'


@lru_cache(maxsize=48)
def font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ('msyhbd.ttc' if bold else 'msyh.ttc')),size)


def briefing(m,cls,preview):
    """Use actual exported waypoints for markers and keep the unmarked preview intact."""
    sites = [('摧毁',n,wp,GOLD) for n,wp,_ in cls.goals.destroy]
    sites.extend(('保护',n,wp,BLUE) for n,wp,_ in cls.goals.protect)
    sites.extend(('可选',n,wp,WHITE) for n,wp,_,_ in cls.goals.reveal_on_loss)
    scale = max(2,min(12,1200//max(m.local[2:])))
    w,h = [n*scale for n in m.local[2:]]
    rows = max(len(sites)*42+235,360)
    page = Image.new('RGB',(w+440,max(h,rows)+160),INK)
    page.paste(preview.resize((w,h),Image.Resampling.LANCZOS),(32,112))
    draw = ImageDraw.Draw(page)
    draw.text((32,24),f'{cls.number:02d}   {cls.title}',fill=WHITE,font=font(42,True))
    x = w+65
    draw.text((x,111),'作战目标',fill=BLUE,font=font(28,True))
    for i,(action,name,wp,color) in enumerate(sites,1):
        u,v = pixels(m,m.wp[wp],scale,True)
        cx,cy = u+32,v+112
        draw.ellipse((cx-14,cy-14,cx+14,cy+14),fill=INK,outline=color,width=2)
        draw.text((cx,cy-1),str(i),anchor='mm',font=font(16,True),fill=color)
        draw.text((x,130+42*i),f'{i:02d}   {action}   {cls.labels.get(name,name)}',
                  font=font(20,True),fill=color)
    y = 202+42*len(sites)
    draw.line((x,y,x+320,y),fill='#395866',width=2)
    draw.text((x,y+24),f'开局资金   {cls.credits*100:,}',fill=WHITE,font=font(19))
    draw.text((x,y+62),f'定时进攻   {len(cls.waves)} 波',fill=WHITE,font=font(19))
    draw.text((x,y+100),f'地图尺寸   {m.w} × {m.h}',fill=WHITE,font=font(19))
    draw.text((x,page.height-72),'静态预览    /    待实机验证',fill=BLUE,font=font(17))
    return page
