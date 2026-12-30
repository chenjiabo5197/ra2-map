"""通用试验场 · 护矿与反扑"""

from dataclasses import replace

from missions.experiments.common import (
    Experiment, AI, MINERS, MINE_RALLY, MINING_BUILDINGS, GOALS, RHINO_LOOP_ORDER,
)


MINE_RAIDS = ('mineguard','minesentry','minecombo','minezero','mineshared')


def mine_raid(*,sentry,relief):
    """Vary the two defenses independently without changing the raider or economy."""
    setup = dict(goals=replace(GOALS,focus=4),miners=MINERS,production=replace(AI,miners_per_refinery=2),
                 reserve=(60,23,((1,'MTNK'),)),approaches={23:()},reserve_target=3)
    if sentry:
        setup['armor'] = (('HTNK',*MINE_RALLY),)
    if relief:
        # Only the raider is timed. The same mine_posts as South Bay control the factory.
        setup.update(mine_posts={4:(MINE_RALLY,MINERS)},alarm_sound='WarningAlarm')
    return setup


def guarded_mine(*assaults):
    """Keep minezero's post and alarm independent of any regular factory orders."""
    setup = mine_raid(sentry=True,relief=True)
    setup['armor_recruitment'] = {('HTNK',*MINE_RALLY):(0,0)}
    setup['production'] = replace(setup['production'],assaults=assaults)
    return setup


MINES = {
    'mineguard': Experiment('矿车遇袭 · 重工驰援', MINING_BUILDINGS,
        ('一辆灰熊将从北岸蓝圈出发。','灰熊攻击矿车时，留意警报声。',
         '苏军重工会造出三辆犀牛吗？','护卫能赶上交火，保住矿车吗？'),
        '灰熊若先被击毁，继续观察重工。\n三辆犀牛到矿区后再看十秒即可退出。\n开局满两分钟也可结束，无需存档。',
        mine_raid(sentry=False,relief=True),
        subtitle='自动袭矿 · 一次警报',
        footer='只有灰熊定时出现。苏军护卫由矿车遇袭触发。'),
    'minesentry': Experiment('矿区驻防 · 单车拦截', MINING_BUILDINGS,
        ('金框处已有一辆犀牛驻守。','灰熊仍从蓝圈出发，自动寻找矿车。',
         '犀牛能否及时拦截，保住两辆矿车？','战后看犀牛去向和矿车回厂情况。'),
        '保持上局速度，不用调兵。\n灰熊消失后再看十五秒即可退出。\n开局满一分钟也可结束，无需存档。',
        mine_raid(sentry=True,relief=False),
        subtitle='自动袭矿 · 一辆犀牛驻防',
        footer='本轮关闭遇袭警报和重工增援，保留正常采矿与补车。'),
    'minecombo': Experiment('矿区留守 · 过桥反扑', MINING_BUILDINGS,
        ('蓝圈出发的灰熊会自动袭矿。','看金框里的犀牛能否保住两辆矿车。',
         '矿车受击后，重工会新造几辆犀牛？','反攻队上桥时，矿区还有犀牛吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n苏军上桥后再看十秒即可退出。\n开局满两分钟或战役结束也可停止。',
        mine_raid(sentry=True,relief=True),
        subtitle='一辆驻防 · 受击请求三辆犀牛',
        footer='金框也是反攻队集结点。两辆矿车共用一次警报。'),
    'minezero': Experiment('护矿反扑 · 第三辆犀牛', MINING_BUILDINGS,
        ('蓝圈出发的灰熊仍会自动袭矿。','上局重工只造了两辆犀牛。',
         '这次能造出第三辆，凑齐反攻队吗？','三辆新车上桥时，原驻军还在吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n苏军上桥后再看十秒即可退出。\n开局满两分钟或战役结束也可停止。',
        guarded_mine(),
        subtitle='驻军招募标志 1,0 → 0,0',
        footer='只改金框内犀牛的招募标志。受击仍请求三辆犀牛。'),
    'mineshared': Experiment('进攻与护矿共用重工', MINING_BUILDINGS,
        ('常规进攻每轮请求五辆犀牛。','灰熊袭矿，矿车受击再请求三辆。',
         '两队能否分别凑齐、上桥接战？','反扑后，下一轮进攻还能继续吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n灰熊出发后旁观三十秒即可退出。\n战役提前结束也可停止，无需存档。',
        guarded_mine(RHINO_LOOP_ORDER),
        subtitle='常规进攻 5 辆 · 护矿反扑 3 辆',
        footer='金框内的犀牛仍独立守矿。两队均向北岸重工要车。'),
}
