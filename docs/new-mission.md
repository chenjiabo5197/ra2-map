# 按需组合一张新地图

现有组件适用于盟军雪地任务。普通新关新增一个关卡文件，在[注册表](../missions/registry.py)加一项，定稿后在[成品测试](../tests/test_golden.py)加一条基线。生成、试放、读回校验、简报和通用测试都用现成的。特殊地形和任务规则可在关卡类中补充。

[地图定义](#1-用一个文件定义地图) · [版本注册](#2-在同一张表注册) · [机制选择](#3-选本关需要的功能) · [试放与回归](#4-在项目根目录试放导出和回归) · [文档检查](../tests/test_documentation.py)

设计前读[关卡设计准则](design-principles.md)和[功能状态](ROADMAP.md)。正式关卡只做大图。下面用大图演示接入流程，防守反击关还要安排发展时间、采矿、持续生产、补防和能被玩家切断的进攻路线。增加敌方兵力或缩短进攻间隔时，复核玩家的发展时间、可采资源和反击路线。玩家自行布防和调兵，不自动增配守军。[桥头布防对照](experiments/air-coordination.md#sharedguard)仅供试验场复验。

## 1. 用一个文件定义地图

例如在 `missions/levels/hill_post.py` 写入以下内容。编号 3 仅用于演示，仓库没有注册第三关。可运行的临时关卡与各模块组合见 [test_modules.py](../tests/test_modules.py)。

~~~python
from missions.core import Campaign
from missions.mechanics.objectives import Objectives


class HillPost(Campaign):
    number = 3
    title = '山口哨站'
    labels = {'NALASR': '机枪碉堡'}
    width, height, local = 168, 180, (6, 10, 156, 160)
    points = {0: (80,54), 1: (80,110), 7: (113,40), 8: (50,54),
              98: (81,140), 99: (82,140)}
    goals = Objectives(destroy=(('NALASR', 7, 'PostLost'),))
    reveal = (98, 7)
    base = (('GACNST',76,140),)
    defenses = (('NACNST',44,40), ('NAWEAP',51,40), ('NAHAND',58,40))
    waves = ((180, 0, ((2,'HTNK'), (1,'HTK'))),)
    approaches = {0: (1,)}
~~~

坐标用预览图的 `(u,v)`。`width + height` 不超过 512。保留镜头路点 98、99。出兵与集结路点用 0–25，对应 A–Z。目标建筑由 `goals` 按路点放置，不要再写入基地清单。`title`、`labels` 用于中文简报，地图文件中的触发器名称用英文。

## 2. 在同一张表注册

在 [registry.py](../missions/registry.py) 顶部导入 `from missions.levels.hill_post import HillPost`，在 `MISSIONS` 中增加以下一项。按[战役槽位](https://modenc.renegadeprojects.com/Campaign_Progression)选择文件名。`playtest=True` 另存一份相同内容的 `独立试玩/all01t.map`，方便从盟军第一关入口试玩。

~~~python
3: {'default': Variant('default', HillPost, OUTPUT_ROOT/'03-山口哨站',
                       filename='all03u.map', playtest=True)},
~~~

多版本在同一编号下加键，每个类的 `variant` 与键一致，每版单独使用一个目录。`python -m missions.build --list` 会列出所有注册项。

## 3. 选本关需要的功能

| 功能 | 在关卡类中配置 | 实现与参考 |
|---|---|---|
| 雪地、公路、海岸、树林和矿区 | `seed`、`ridges`、`forests`、`deposits`，按需实现 `highways()`、`river()` | [地形](../ra2map/terrain.py)、[建筑与单位](../ra2map/placement.py)、[舰船和船厂](../ra2map/naval.py) |
| 基地与驻军 | `base`、`defenses`、`neutral`、`vehicles`、`infantry`、`armor`。散布后增补的建筑用 `outposts` | [Campaign](../missions/core.py) |
| 摧毁、保护、摧毁后揭图 | `Objectives(destroy=..., protect=..., reveal_on_loss=...)`。只有 `destroy` 计入胜利 | [目标](../missions/mechanics/objectives.py)、[海峡封锁](../missions/levels/strait_blockade.py) |
| 开局波次、友军增援、定时反扑 | `waves`、`reserve` 共用 `approaches`。`counterattacks` 用 `counter_routes` | [直接增援](../missions/mechanics/reinforcement.py) |
| 单次或循环攻势、补防、条件空袭 | `production = Production(assaults=(...), guards=(...))`。设 `Assault.period=None` 仅发一次订单，正数表示循环间隔。需要玩家首次拥有实验室后才发单时用 `needs_lab=True`，可配 `air_alert` | [生产订单](../missions/mechanics/production.py)、[补防和支援](../missions/mechanics/defense.py) |
| 三档经济与重建 | 参考[富资金版](../missions/levels/rich_start.py)设置 `Production.credits`（单位为百）。在 `economy_targets` 写入含补贴的三档总额。多基地用 `depot_plan`、`enemy_countries`、`owner_at`、`command_for`、`configure_enemy`。重建顺序用 `rebuild_order` | [经济](../missions/mechanics/economy.py)、[多据点](../missions/levels/strait_blockade.py) |
| 采矿与应援 | 初始矿车用 `miners`，原生补车用 `miners_per_refinery`。`mine_posts` 绑定矿车遇袭，`scripted_miners` 和 `miner_rally` 绑定矿车损失。两种标签不能同时挂在同一辆车上 | [矿车订单](../tests/test_trials_economy.py) · [护矿](../tests/test_trials_mines.py) |
| 占井、越线拦截、跨区反扑 | 占井用 `oil_targets`、`oil_rallies`。拦截用 `alarm_lines`、`intercepts`，可加 `naval_alarms`、`alarm_origins`、`flank_responses` | [南湾](../missions/levels/grand_bay.py)、[支援指令](../missions/mechanics/defense.py) |

工厂支援需要 `Production`。护矿、补车、占井可分别启用，无需配置警戒线。`Production()` 默认启用原生补车，设 `miners_per_refinery=None` 可关闭本图的补车规则。新关按[经济标准](design-principles.md#四经济标准已导出难度分支结算待测)优先给 AI 充足启动金，保留采矿和原生补车。连续补车不作为新关验收前提。

## 4. 在项目根目录试放、导出和回归

第一关的全部生成命令、输出目录和证据维护在[南湾版本表](snow-echo.md#版本速查)。更换当前开发版时，把前一版移到历史对照区，并同步 [README 的常用入口](../README.md#版本与输出目录)。其他关卡的生成命令和目录直接写入 README。用 `python -m unittest tests.test_documentation` 检查版本和文档引用。

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -B -X utf8 -m missions.build 3 --probe
& $python -B -X utf8 -m missions.build 3 --suggest NAFLAK 46 44
& $python -B -X utf8 -m missions.build 3 --add NAFLAK 46 44
& $python -B -X utf8 -m missions.build 3
& $python -B -X utf8 -m missions.build 3 --verify
~~~

前三条都不改成品。`--suggest` 只列空位，`--add` 会试放并校验。要保留建筑，把坐标写入 `outposts`。不带操作参数时正式导出，会替换所选目录同名文件，先保留手工改动。`--verify` 只读已导出的地图。只看现有地图用[预览工具](skill/SKILL.md#任意地图)。

[统一流程](../missions/pipeline.py)从地图读回[占地、通路与经济](../missions/validators/common.py)和[目标、波次与生产订单](../missions/validators/orders.py)。默认检查一片大陆和连通海域，孤岛可用 `island_points` 指定岛上路点。特定航道宽度、绕行、事件联动等要求需单独写断言。可在关卡类中定义 `@classmethod validator(cls, m, spec)`，先调用 `standard_checks(m, cls)`，再补本关检查。所有关卡都会先核对关卡编号、玩家、镜头、结束方式等基础设置。自定义验证替换后续的默认检查，应保留订单与通路校验。专属简报用 `charts` 逐个返回文件名和图像，例见 [Mission02](../missions/levels/strait_blockade.py)。

1. 新增触发器统一通过 `self.ids.claim` 或 `claim_block` 分配，测试按事件、对象标签和动作查找。扩波见 [test_triggers.py](../tests/test_triggers.py)。不要原地修改父类配置或无意改变随机调用顺序。
2. 核对 PNG 和地图后，在 `tests/test_golden.py` 的 `GOLDEN` 加入 `3: {'default': ('小写 SHA-256', 字节数)}`。用下面两条命令取得实值。注册表和基线必须一一对应。只在确认有意改图后更新已有基线。
3. 运行全部测试。公共机制的正反例放到 `tests/test_modules.py`，试验场用例按主题放到 `tests/test_trials_*.py`，独有玩法才补关卡专用测试。记录本关玩法、输出目录和待试玩项，展示同一次导出的 PNG 和地图链接。

~~~powershell
$map = '.\新关卡\03-山口哨站\all03u.map'
(Get-FileHash -Algorithm SHA256 -LiteralPath $map).Hash.ToLowerInvariant()
(Get-Item -LiteralPath $map).Length
& $python -B -X utf8 -m unittest discover -v
~~~
