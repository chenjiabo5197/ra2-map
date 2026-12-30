"""通用试验场 · 重建、复产与编队"""

from dataclasses import replace

from missions.experiments.common import (
    Experiment, AI, MINING_BUILDINGS, POWER_GOALS, REACTOR, FACTORY, bridge_attack, factory_orders,
    split_orders,
)


MIXED_FORCE = ((3,'HTNK'),(1,'HTK'))
MIXED_LABEL = ('3 辆犀牛 + 1 辆防空履带车','3 辆犀牛和 1 辆防空履带车')
HEAVY_FORCE = ((2,'APOC'),(3,'HTNK'),(1,'HTK'))
HEAVY_LABEL = ('2 天启 + 3 犀牛 + 1 防空履带车','2 天启、3 犀牛、1 防空车')
# Briefing heading and composition for each factory team using the north rally.
TANK_GROUPS = {
    'trio': ('犀牛坦克 · 三辆一队','三辆犀牛'),
    'six': ('犀牛坦克 · 六辆一队','六辆犀牛'),
    'mixed': MIXED_LABEL,
    'split4': MIXED_LABEL,
    'mixed6': ('4 辆犀牛 + 2 辆防空履带车','4 辆犀牛和 2 辆防空履带车'),
    'heavy6': HEAVY_LABEL,
    'dual6': HEAVY_LABEL,
}
GROUP_OBSERVATION = '保持上局速度，不建造、不调兵、不维修。\n第二队上桥后再看十秒即可退出。\n'
GROUP_REPORT = GROUP_OBSERVATION + '开局满三分钟也可结束，无需存档。'
HEAVY_REPORT = GROUP_OBSERVATION + '开局满三分半也可结束，无需存档。'
TEMPO_FOOTER = '每轮请求一辆犀牛，全部由北岸重工生产。'


PRODUCTION = {
    'power': Experiment('断电与供电恢复', ('NATECH',),
        ('开局看北岸金圈内的核电厂。','核电厂定时自毁，建造厂和实验室留守。',
         '观察原址能否出现新的核电厂。','记录器会核对苏军断电和恢复供电的时刻。'),
        '保持上局速度，不建造、不调兵、不开火。\n新核电厂建成后再看十秒即可退出。\n未重建时，开局满一分钟也可停止。',
        dict(goals=POWER_GOALS,
             defense_loss_times={REACTOR:180},rebuild_order=('NANRCT',),
             production=replace(AI,credits=1000)),
        subtitle='核电厂原址重建 · 无出兵订单',
        footer='核电厂自毁后试验继续。请保留左上方的苏军建造厂。'),
    'rebuild': Experiment('重工重建与复产', MINING_BUILDINGS,
        ('先看北岸重工能否开出犀牛。','原重工定时自毁，无需过桥。',
         '观察苏军是否在原址重建重工。','盯住新厂门，数一数开出的犀牛。'),
        '只数新厂开出的犀牛，忽略桥上的旧车。\n看到第二辆出厂即可结束。\n自毁后三分钟仍不足两辆，记下进展。',
        dict(**factory_orders(180),defense_loss_times={FACTORY:180}),
        subtitle='全程旁观 · 无需开火'),
    'powercombo': Experiment('断电与重工复产', (*MINING_BUILDINGS,'NATECH'),
        ('先看北岸重工能否开出第一辆犀牛。','金圈内的重工和核电厂将同时自毁。',
         '观察哪座先重建，记录器会核对供电。','再看新重工能否连续开出两辆犀牛。'),
        '保持上局速度，不建造、不调兵、不开火。\n新重工开出第二辆犀牛后即可退出。\n开局满两分钟也可结束，无需存档。',
        dict(factory_orders(180),goals=replace(POWER_GOALS,focus=8),
             defense_loss_times={REACTOR:180,FACTORY:180},rebuild_order=('NANRCT','NAWEAP')),
        subtitle='两厂同时自毁 · 犀牛订单继续',
        footer='只数从新重工开出的犀牛，忽略桥上的旧车和采矿车。'),
    'tempo': Experiment('单重工连续生产', MINING_BUILDINGS,
        ('全程旁观，北岸重工不会自毁。','看犀牛能否一辆接一辆开出。',
         '留意厂门和木桥有没有堵车。','看犀牛是否过桥并向南岸开火。'),
        '尽量保持同一游戏速度。\n第六辆犀牛驶离厂门后即可退出。\n开局满三分钟也可结束，无需存档。',
        factory_orders(60),
        subtitle='犀牛坦克 · 单车循环',
        footer=TEMPO_FOOTER),
    'tempo40': Experiment('单重工高频生产', MINING_BUILDINGS,
        ('全程旁观，保持上局的游戏速度。','先看北岸重工能否连续出车。',
         '留意厂门前是否有坦克排队。','前车停在桥上时，看后车能否绕过。'),
        '不用数车，也不用操作部队。\n即使中途停产，也请继续旁观。\n从进图起约两分半即可退出，无需存档。',
        factory_orders(40),
        subtitle='首单 60 · 循环 40',
        footer=TEMPO_FOOTER),
    'trio': Experiment('三车集结过桥', MINING_BUILDINGS,
        ('看北岸重工能否连续造出三辆犀牛。','前两辆会等第三辆，还是先上桥？',
         '看三辆车能否先会合，再接连上桥。','再看下一队能否重复这一过程。'),
        '保持上局速度，不造兵、不补防、不调兵。\n即使车辆停在原地，也请继续旁观。\n进图约两分半后即可退出，无需存档。',
        factory_orders(120,force=((3,'HTNK'),))),
    'six': Experiment('六车集结过桥', MINING_BUILDINGS,
        ('看重工出口是否始终畅通。','前五辆会等第六辆，还是先上桥？',
         '看六辆车能否在北岸会合、接连上桥。','再看第二队能否集结，有没有车掉队。'),
        GROUP_REPORT, factory_orders(240,force=((6,'HTNK'),))),
    'mixed': Experiment('混编车队集结过桥', MINING_BUILDINGS,
        ('看北岸重工能否造出两种车。','先出厂的车会等齐四辆再出发吗？',
         '看防空车和犀牛能否会合、一起上桥。','再看第二队，有没有车滞留在厂门。'),
        GROUP_REPORT, factory_orders(160,force=MIXED_FORCE)),
    'mixed6': Experiment('六车混编过桥', MINING_BUILDINGS,
        ('看北岸重工能否造齐两种车。','六辆车会在北岸会合后一起上桥吗？',
         '两辆防空车会抢在犀牛前面到岸吗？','再看第二队能否跟上，有没有车掉队。'),
        GROUP_REPORT, factory_orders(240,force=((4,'HTNK'),(2,'HTK')))),
    'heavy6': Experiment('天启混编过桥', (*MINING_BUILDINGS,'NATECH'),
        ('看同一座重工能否造齐三种车。','六辆车会等齐两辆天启再出发吗？',
         '防空车到南岸时，两辆天启在哪里？','再看第二队，留意厂门和桥头有无堵车。'),
        HEAVY_REPORT, factory_orders(240,force=HEAVY_FORCE)),
    'dual6': Experiment('双重工混编出击', (*MINING_BUILDINGS,'NATECH'),
        ('两座重工都归北岸苏军。','看车从哪座厂开出，两边会同时出车吗？',
         '首队能否等齐六辆车再上桥？','再看第二队，留意两个厂门有无堵车。'),
        HEAVY_REPORT, factory_orders(240,force=HEAVY_FORCE),
        extra_sites=(('NAWEAP','NADEPT'),)),
    'split4': Experiment('双基地同步出击', MINING_BUILDINGS,
        ('红、橙两家各有一座重工。','看两家能否各自组齐四辆车。',
         '两队先分开集结，再走同一座桥。','第二轮两家都能继续出车、上桥吗？'),
        '保持上局速度，不建造、不调兵、不维修。\n两家第二轮都上桥后再看十秒即可退出。\n开局满两分半也可结束，无需存档。',
        split_orders(bridge_attack(60,160,force=MIXED_FORCE))),
}
