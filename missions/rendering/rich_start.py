"""Operations sheet for the expanded Soviet starting budget."""
from PIL import Image, ImageDraw

from missions.rendering.briefing import font
from missions.validators.common import sections


def briefing(data, cls):
    sec = sections(data)
    funds = [int(sec(c+' House')['Credits'])*100 for c in cls.enemy_countries]
    north,west,east = funds
    player = int(sec('Alliance House')['Credits'])*100
    page = Image.new('RGB', (1160, 720), '#102637')
    d = ImageDraw.Draw(page)
    d.text((36, 24), 'AI 富资金版', fill='#f2f7f9', font=font(42, True))
    d.text((280, 44), '西岸、东岸和北岭各自生产', fill='#7eb9cb', font=font(22, True))
    d.line((36, 96, 1124, 96), fill='#2f5064', width=2)
    d.text((36, 118), '开局资金', fill='#ffcb73', font=font(24, True))
    d.text((36, 158), f'三家苏军各有 {north:,} 启动金，玩家有 {player:,}。',
           fill='#f2f7f9', font=font(20))
    d.text((36, 196), '观察启动金能让苏军在矿区遭袭后维持多久的生产。',
           fill='#a9c6d4', font=font(19))
    steps = [
        '1  选中等难度，从盟军第一关新开局。',
        '2  开局用间谍偷钱，观察三家苏军余额。',
        '3  正常防守到六波后，观察重工是否持续出兵、是否因缺钱停摆。',
        '4  截矿、拆矿厂，观察 AI 是否仍能靠初始资金维持进攻。',
    ]
    for i, line in enumerate(steps):
        d.text((36, 258 + i * 46), line, fill='#dceaf0', font=font(19))
    d.line((36, 470, 1124, 470), fill='#2f5064', width=2)
    d.text((36, 490), '配置核对（读自地图文件）', fill='#ffcb73', font=font(22, True))
    rows = [
        f'苏军启动金   西 {west:,}    东 {east:,}    北 {north:,}',
        f'玩家启动金   {player:,}',
        f"每座精炼仓交矿加成   {sec('General')['PurifierBonus']}，按难度转交精炼仓",
        f'循环进攻订单   {len(cls.production.assaults)} 组',
    ]
    for i, row in enumerate(rows):
        d.text((36, 530 + i * 32), row, fill='#a9c6d4', font=font(18))
    d.text((1124, 690), '静态预览  /  待游戏实测', fill='#7a94a3', font=font(16), anchor='ra')
    return page
