"""Rich-start variant: give each Soviet house a large starting treasury.

The request is simply that the AI always has money to build units, without
changing how money arrives. This variant raises only the three Soviet house
Credits fields from 6k/6k/8k to 50k each. Everything else is the C version:
difficulty branches, PurifierBonus, refineries, miners, attack orders,
player credits and win/lose rules are untouched.

Standalone build, not registered in registry.py, so the six shipped variants
and their golden hashes stay intact.
"""
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ra2map import maplib as ml, render_minimap as rm
from .fronts import CoordinatedFronts, WEST, EAST, NORTH
from .snow_echo import OUTPUT_ROOT, generate

OUT = OUTPUT_ROOT / 'AI富资金版'
FONTS = Path(__import__('os').environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
RICH = 500  # Credits are stored in hundreds: 500 -> 50,000


def font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ('msyhbd.ttc' if bold else 'msyh.ttc')), size)


class RichStart(CoordinatedFronts):
    variant = 'rich-start'
    funds = {WEST: RICH, EAST: RICH, NORTH: RICH}


def read_back(path, cls):
    m = ml.Map(path)
    d = {k: dict(ml.entries(v)) for k, v in m.sec.items()
         if not k.endswith(('Pack', 'Pack5'))}
    assert d['Basic']['Name'] == 'all01' and d['Basic']['NextScenario'] == ''
    assert d['Alliance House']['Credits'] == '80', 'player credits must stay unchanged'
    for country in cls.enemy_countries:
        assert d[country + ' House']['Credits'] == str(RICH), f'{country} not funded'
    assert d['General']['PurifierBonus'] == '50%', 'difficulty bonus changed'
    assert d['IQ']['Harvester'] == '1'
    harv = [o for o in m.objects if o[2] == 'HARV']
    assert len(harv) == 8
    return m


def briefing(path, cls, data):
    page = Image.new('RGB', (1160, 720), '#102637')
    d = ImageDraw.Draw(page)
    d.text((36, 24), 'AI 富资金版', fill='#f2f7f9', font=font(42, True))
    d.text((280, 44), 'C 版 + 只提高三家初始资金', fill='#7eb9cb', font=font(22, True))
    d.line((36, 96, 1124, 96), fill='#2f5064', width=2)
    d.text((36, 118), '唯一改动', fill='#ffcb73', font=font(24, True))
    d.text((36, 158), '三家苏军启动金从 6,000 / 6,000 / 8,000 提高到每家 50,000。',
           fill='#f2f7f9', font=font(20))
    d.text((36, 196), '玩家资金、矿石价值、交矿加成、难度分支、订单和胜负条件全部不变。',
           fill='#a9c6d4', font=font(19))
    steps = [
        '1  选中等难度，从盟军第一关新开局。',
        '2  开局用间谍偷钱，确认三家苏军余额远高于原版。',
        '3  正常防守到六波后，观察重工是否持续出兵、是否因缺钱停摆。',
        '4  截矿、拆矿厂，观察 AI 是否仍能靠初始资金维持进攻。',
    ]
    for i, line in enumerate(steps):
        d.text((36, 258 + i * 46), line, fill='#dceaf0', font=font(19))
    d.line((36, 470, 1124, 470), fill='#2f5064', width=2)
    d.text((36, 490), '配置核对（读自地图文件）', fill='#ffcb73', font=font(22, True))
    rows = [
        f'苏军启动金   西 {RICH*100}    东 {RICH*100}    北 {RICH*100}',
        '玩家启动金   8,000（未改）',
        '交矿加成   50%，按难度转交精炼仓（未改）',
        f'循环进攻订单   {len(cls.production.assaults)} 组（未改）',
    ]
    for i, row in enumerate(rows):
        d.text((36, 530 + i * 32), row, fill='#a9c6d4', font=font(18))
    d.text((1124, 690), '静态预览  /  待游戏实测', fill='#7a94a3', font=font(16), anchor='ra')
    page.save(path)


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        tmp = Path(temp)
        path = tmp / 'all01t.map'
        generate(path, RichStart)
        data = read_back(path, RichStart)
        rm.render(data, 12, True).save(tmp / 'preview.png')
        rm.render(data, 12, True, terrain_only=True).save(tmp / '地形与资源.png')
        briefing(tmp / '作战说明.png', RichStart, data)
        for src in tmp.iterdir():
            src.replace(OUT / src.name)
    print(f'{OUT}  |  Soviet credits={RICH*100} each, player unchanged')


if __name__ == '__main__':
    build()
