# 红警 2 战役地图工具

用 Python 生成、检查和预览红警 2 单人任务地图。正式关卡均为大图，包括第一关[「雪原回声 · 南湾防线」](docs/snow-echo.md)和第二关[「海峡封锁」](docs/strait-blockade.md)。地图所需的基础设置保存在 [allied.ini](missions/allied.ini)，首次生成无需原始地图或游戏目录。

## 从这里开始

| 目的 | 入口 |
|---|---|
| 生成第一关、查命令和输出目录 | [首次运行](#从新仓库生成第一关大地图) · [版本与输出目录](#版本与输出目录) |
| 查关卡机制与历史实测 | [南湾专题与版本](docs/snow-echo.md) · [大图实测](docs/snow-echo/playtests.md) · [海峡封锁](docs/strait-blockade.md) |
| 查看待验项目和结论边界 | [当前安排](docs/ROADMAP.md#当前实测顺序) · [试验场索引](docs/experiments/README.md) · [历次验证摘要](docs/validation-history.md) |
| 改图、设计新关 | [改图手册](docs/skill/references/editing.md) · [设计准则](docs/design-principles.md) · [新关清单](docs/new-mission.md) · [玩法案例](docs/mission-patterns.md) |
| 复盘、排查或交接 | [记录与回放](docs/skill/references/replay.md) · [生产检查](docs/skill/references/production-checks.md) · [交接说明](AGENTS.md) · [全部文档](docs/ROADMAP.md#文档索引) |

## 南湾开发进度

**最近实测的大图**是[海空联防版](docs/snow-echo/playtests.md#海空联防版合测实录) `rich-sector-cover`。两岸失去船厂后仍有新车开工。23 支常规攻坚队中，V3 首次抵近入口时，身边 8 格内有同队犀牛的为 0 支。

**接下来的大图验收**用[内湖联防版](docs/snow-echo/naval.md#内湖联防版) `rich-sector-screen`。它继承[西岸接防](docs/snow-echo/defense.md#西岸接防版)，已合入[前沿集合与地空协同](docs/snow-echo/assault.md#前沿集合与地空协同)、炮群协防和内湖护航，已离线读回。[小图反扑](docs/experiments/bridge.md#flankrally-记录)中四车等齐后共同选敌，后续仍会分散。大图实测暂缓，恢复后按[同局验收表](docs/snow-echo.md#合并版同局验收)分项复核。

| 对照 | 结论 |
|---|---|
| [上一局区域防守](docs/snow-echo/defense.md#区域防守版) `rich-sector` | 每家 AI 启动金 20 万，三路共 95 门巨炮，六处越线拦截由当地工厂接单。玩家可先拆局部防线再推进 |
| [两岸进攻](docs/snow-echo/assault.md#两岸攻坚与北岭协同) | 两岸 V3 与犀牛混编，轮流配合北岭磁能坦克和天启。[三项同局实测](docs/snow-echo/playtests.md#区域防守版三项合测实录)确认前期协同和两湾巡逻，随后两岸重工停产，西岸迎击和东岸反扑未成队 |
| [海湾与内湖](docs/snow-echo/naval.md#海湾与内湖版) | 保留为高密度海防对照。各版生成命令见[输出目录](#版本与输出目录)，追加 `--verify` 只读现有成品 |

[试验场自动演示](docs/experiments/garrison.md#guardlimit-记录)已验证分岗、巡逻和两轮出击。较早的[南湾分区补防长局](docs/snow-echo/playtests.md#分区补防长局复验)推进至第 167377 帧，未复现持续降速或崩溃，矿车未经过原出错位置。见[南湾攻防复盘](docs/snow-echo.md#南湾攻防复盘)和[当前安排](docs/ROADMAP.md#当前实测顺序)。

## 统一入口

- `python -m missions.build --list` 列出所有关卡、版本和输出路径。
- `--probe` 在临时目录生成并校验，`--verify` 只读已发布的地图和配套文件。
- 省略这两个参数和试放选项时会更新所选版本的地图和 PNG。

第一关默认生成南湾防线。加 `--variant rich-start` 选择 [AI 富资金版](docs/snow-echo/versions.md#ai-富资金版)，可与 `--probe` 或 `--verify` 组合。旧命令 `python -m missions.build_echo` 和 `python -m missions.build_echo --large` 均指向南湾默认版。旧入口也会解析参数，查看帮助、只读校验或传入未知参数都不会生成地图。

[新关清单](docs/new-mission.md)提供了可运行的例子。普通关卡只需新增一个配置文件，在注册表和成品测试各加一项。地形、目标、波次、生产、经济、警戒和测试可按需复用。

第一关的[协同进攻版](docs/snow-echo/versions.md#协同进攻版)在富资金版上加入两轮先遣决策、地空配合和持续反扑。用 `python -m missions.build 1 --variant rich-assault` 单独导出，追加 `--verify` 读回。先看同目录的 `作战简报.png`。默认版与富资金版仍可独立生成。

## 从新仓库生成第一关大地图

以下命令在仓库根目录用 PowerShell 运行。已验证的环境为 Windows、Python 3.13 和微软雅黑字体。已有 `.venv` 时可跳过创建环境。

~~~powershell
python -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
& $python -X utf8 -m missions.build 1
& $python -X utf8 -m missions.build 1 --verify
~~~

先看 `新关卡/01-雪原回声-大地图防守反击/作战简报.png`。同目录还有 `南湾防线.png`、`苏军据点.png`、`preview.png` 和 `all01t.map`。脚本只更新所选版本的项目输出，不会安装地图或启动游戏。

南湾默认版 `--variant large` 保留六波开局。后续有 11 组循环进攻请求，后期加入针对矿车、电厂的袭击。另有四处补防、两支计时反扑、三段越线拦截、工程师占井和矿车损失补造请求。反应堆可重建，摧毁后保留任务进度和后续订单。三档经济的精确结算与新版实战效果待测。详见[关卡说明](docs/snow-echo/versions.md#机动反击测试版)和[功能状态](docs/ROADMAP.md)。

## 版本与输出目录

下表列出正式生成命令。仅核对已有成品时追加 `--verify`，临时试跑追加 `--probe`。查看全部注册项用 `python -m missions.build --list`。

| 生成命令 | 关卡 | 地图尺寸 | 本地目录 |
|---|---|---|---|
| `python -m missions.build 1` | 雪原回声 · 南湾防线 | 168 × 180 | `新关卡/01-雪原回声-大地图防守反击/` |
| `python -m missions.build 1 --variant rich-start` | 南湾防线 · AI 富资金版 | 168 × 180 | `新关卡/AI富资金版/` |
| `python -m missions.build 1 --variant rich-assault` | 南湾防线 · 协同进攻版 | 168 × 180 | `新关卡/南湾防线-协同进攻版/` |
| `python -m missions.build 1 --variant rich-sortie` | 南湾防线 · [驻军独立版](docs/snow-echo/versions.md#驻军独立版) | 168 × 180 | `新关卡/南湾防线-驻军独立版/` |
| `python -m missions.build 1 --variant rich-defense` | 南湾防线 · [纵深防守版](docs/snow-echo/defense.md#纵深防守版) | 168 × 180 | `新关卡/南湾防线-纵深防守版/` |
| `python -m missions.build 1 --variant rich-escort` | 南湾防线 · [护航与天启版](docs/snow-echo/assault.md#护航与天启对照) | 168 × 180 | `新关卡/南湾防线-护航与天启版/` |
| `python -m missions.build 1 --variant rich-intercept` | 南湾防线 · [西岸截击版](docs/snow-echo/defense.md#西岸截击版) | 168 × 180 | `新关卡/南湾防线-西岸截击版/` |
| `python -m missions.build 1 --variant rich-fleet` | 南湾防线 · [海湾与内湖版](docs/snow-echo/naval.md#海湾与内湖版) | 168 × 180 | `新关卡/南湾防线-海湾与内湖版/` |
| `python -m missions.build 1 --variant rich-sector` | 南湾防线 · [区域防守版](docs/snow-echo/defense.md#区域防守版) | 168 × 180 | `新关卡/南湾防线-区域防守版/` |
| `python -m missions.build 1 --variant rich-sector-once` | 南湾防线 · [海湾单批造舰](docs/snow-echo/economy.md#船厂缺位与两岸重工续产) | 168 × 180 | `新关卡/南湾防线-区域防守版-单批造舰/` |
| `python -m missions.build 1 --variant rich-sector-ready` | 南湾防线 · [三路独立补防](docs/snow-echo/defense.md#三路独立补防) | 168 × 180 | `新关卡/南湾防线-区域防守版-三路独立补防/` |
| `python -m missions.build 1 --variant rich-sector-cover` | 南湾防线 · [区域防守版海空联防](docs/snow-echo/naval.md#区域防守版海空联防) | 168 × 180 | `新关卡/南湾防线-区域防守版-海空联防/` |
| `python -m missions.build 1 --variant rich-sector-push` | 南湾防线 · [区域防守版协同攻坚](docs/snow-echo/assault.md#区域防守版协同攻坚) | 168 × 180 | `新关卡/南湾防线-区域防守版-协同攻坚/` |
| `python -m missions.build 1 --variant rich-sector-relief` | 南湾防线 · [区域防守版炮群协防](docs/snow-echo/defense.md#区域防守版炮群协防) | 168 × 180 | `新关卡/南湾防线-区域防守版-炮群协防/` |
| `python -m missions.build 1 --variant rich-sector-lakes` | 南湾防线 · [海空联防版内湖护航](docs/snow-echo/naval.md#海空联防版内湖护航) | 168 × 180 | `新关卡/南湾防线-海空联防版-内湖护航/` |
| `python -m missions.build 1 --variant rich-sector-rally` | 南湾防线 · [前沿集合](docs/snow-echo/assault.md#前沿集合与地空协同) | 168 × 180 | `新关卡/南湾防线-前沿集合版/` |
| `python -m missions.build 1 --variant rich-sector-watch` | 南湾防线 · [西岸接防](docs/snow-echo/defense.md#西岸接防版) | 168 × 180 | `新关卡/南湾防线-西岸接防版/` |
| `python -m missions.build 1 --variant rich-sector-screen` | 南湾防线 · [内湖联防](docs/snow-echo/naval.md#内湖联防版) | 168 × 180 | `新关卡/南湾防线-内湖联防版/` |
| `python -m missions.build 2` | 海峡封锁 | 184 × 180 | `新关卡/02-海峡封锁/` |

## 第二关「海峡封锁」

守住东南母港，摧毁三座岸防磁暴线圈和北部苏军船厂。西堤、两条航道与中岛构成海陆防线。六波之后，两座苏军基地独立采矿和生产。静态读回通过，海军出港、登陆、经济和胜负效果待实机验证。

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build 2 --probe
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build 2
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build 2 --verify
~~~

先看 `新关卡/02-海峡封锁/作战简报.png`。同目录的 `all02s.map` 对应盟军第二关，`独立试玩/all01t.map` 供从新战役入口单独试玩。`--verify` 会逐字节比对两份地图，副本缺失或不一致时检查失败。生成器不修改第一关成品或游戏目录。

## 项目结构

| 路径 | 内容 |
|---|---|
| [ra2map](ra2map/) | 通用地图读写、坐标投影、地形与覆盖层编解码、PNG 渲染、战役记录、离线回放和存档分析 |
| [missions](missions/) | [命令](missions/build.py)、[版本注册](missions/registry.py)、[生成与读回](missions/pipeline.py)、建筑试放和[通用试验场](missions/trials.py) |
| [missions/levels](missions/levels/) | 南湾防线各版本和海峡封锁的布局与关卡配置 |
| [missions/mechanics](missions/mechanics/) | 目标、波次、生产、经济、补防与拦截 |
| [missions/validators](missions/validators/) | 关卡设置、编队、路线、胜负和各关专用检查 |
| [missions/rendering](missions/rendering/) | 简报、据点图和各关配图 |
| [missions/simulation](missions/simulation/) | 读回工厂订单，推演生产队列、资金、路径和空地交战 |
| [missions/analysis](missions/analysis/) | 按实际游戏采样核对出击和接战 |
| [ra2map/recording](ra2map/recording/) | 记录入口地图摘要和本局观测到的队伍定义 |
| [tests](tests/) | 地图与关卡回归、试验场对照、记录器和存档分析测试 |
| [docs](docs/) | [关卡设计准则](docs/design-principles.md)、[功能状态与路线](docs/ROADMAP.md)、[新建下一关清单](docs/new-mission.md)、[当前关卡玩法](docs/snow-echo.md)、[地图设计知识库](docs/mission-patterns.md)、[资料保存规范](docs/artifact-policy.md)、[挑战 24 关与经济标准](docs/challenge-comparison.md)、[征服与持续进攻设计](docs/conquest-comparison.md)和早期任务设计草案 |
| [data](data/) | 入库的小体积调查索引（`pack-survey/maps.csv`），由 `python -m ra2map.pack_survey` 生成 |
| [AGENTS.md](AGENTS.md) 和 [项目 Skill](docs/skill/SKILL.md) | AI 接手说明、[改图手册](docs/skill/references/editing.md)与格式记录 |
| `新关卡/` | 本地生成的地图、预览、历史样品和战役运行记录，均不入库 |

每次正式导出会把地图、试玩副本和同批 PNG 的 SHA-256 写入同目录的 `manifest.json`。`--verify` 会检查图文是否同批，旧目录没有清单时保留原有地图校验。单独运行分析命令生成的图不在清单内。

## 修改与验证

修改关卡先看 [关卡配置](missions/levels/)。[改图手册](docs/skill/references/editing.md#按需求定位代码)列出了各类改动对应的代码和检查项。增加进攻波次时，按[扩波步骤](docs/skill/references/editing.md#扩展波次并检查订单)连同生产、反扑和反应堆被毁后的行为一起测试。以下命令可在临时目录检查布局、试放建筑、运行所有版本的测试，或单独渲染已有地图。

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -X utf8 -m missions.build 1 --probe
& $python -X utf8 -m missions.build 1 --probe --suggest NAHAND 41 48
& $python -X utf8 -m unittest discover -v
& $python -X utf8 -m ra2map.render_minimap '.\新关卡\01-雪原回声-大地图防守反击\all01t.map' '.\预览.png' --local --scale 10
~~~

## 通用试验场

正式关卡只做大图。所有功能实验共用一张通用试验场小图，清理关卡时保留试验场、已有配置和实测记录。底图与入口留在 [trials.py](missions/trials.py)，新配置在 [experiments](missions/experiments/) 中按主题添加，切换时复用同一份地图入口，无需另建小图。

接手时先看[当前实测顺序](docs/ROADMAP.md#当前实测顺序)，按[试验索引](docs/experiments/README.md)查具体配置、复测步骤和历史结果。重点验证 AI 能否持续进攻、护矿和反扑。玩家自行布防，地图留足发展时间和反击空间。后续大图默认给 AI 充足启动资金，保留正常采矿和原生补车，暂缓连续补车专项验证。具体取舍见[关卡设计准则](docs/design-principles.md)。

确定实验后，助手先说明验证目标，直接准备相应配置。为下一局实测导出地图后，助手自动核验成品、替换游戏入口地图、读回核对并开启或复用记录器，不备份旧图。玩家从盟军新战役开始，按简报观察。连续实测时，玩家告知结束或要求分析后，助手停录并复核日志，记录结果后直接准备下一项。玩家要求暂停、只分析或仅生成、预览、离线检查时，游戏目录保持原样。

验证功能或排错时，按[验证流程](docs/skill/references/editing.md#功能验证与排错流程)先查资料、再找成熟案例、离线验证、最后实机确认。先看[已测结果与待验证项](docs/ROADMAP.md#实机结果与待验证项)，已有日志能回答的问题不用重跑。

海军测试从[实测结论](docs/experiments/naval.md#实测结论)进入。按问题比较[空艇返航与复用](docs/experiments/naval-landing.md#空艇返航与复用)、[拆厂与复产](docs/experiments/naval-recovery.md#拆厂与复产)、[攻港与对岸打击](docs/experiments/naval-coast.md#攻港与对岸打击)和[到位或超时后的战术选择](docs/experiments/naval.md#航行时限对照)。[混编循环](docs/experiments/naval-landing.md#landv3loop-记录)曾在第二队集结时滞留。[到位距离对照](docs/experiments/naval-landing.md#landv3near-记录)已实测同一艘艇分两批运送八辆新车，两批 V3 在南岸同时接战。当前安排见[实测顺序](docs/ROADMAP.md#当前实测顺序)。

例如，比较同一座重工每次请求一辆和每次请求三辆犀牛的配置，可以先在临时目录分别生成并校验。以下命令保留现有地图。

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build --lab tempo40 --probe
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build --lab trio --probe
~~~

选定一个配置后，去掉 `--probe` 会覆盖 `新关卡/通用试验场/` 下的同名地图和配图。再用相同配置加 `--verify` 只读核对成品。两版平均请求量相同，实际出厂间隔、车辆是否等齐和过桥表现要从实机记录判断。详见[试验场配置](docs/skill/references/editing.md#通用试验场)和[实机前核对](docs/skill/references/editing.md#实机前核对游戏和地图版本)。

## 原版战役自动记录

Windows 上在项目根目录双击 [开启RA2记录.cmd](开启RA2记录.cmd)，之后照常进入原版 RA2 1.006 单人战役。无需手动存档。记录器只读已校准的游戏版本，启动脚本使用项目的 `.venv`。可在游戏前或中途开启。用 [停止RA2记录.cmd](停止RA2记录.cmd) 结束记录器，不影响游戏。脚本自身不设置开机启动。

用 `python -m ra2map.live --status` 核对记录器是否持锁并持续更新，避免误读上局留下的 `新关卡/运行记录/状态.txt`。状态显示等待、游戏帧、文件大小和读取异常。

每局先看 TXT 中的脚本定义和变化摘要，再查 CSV 中各 AI 的账目、矿车轨迹、重工和船厂生产。新版同时保存本地压缩记录 `.r2log`，用 [live_report](ra2map/live_report.py) 离线按帧复查矿车、舰艇和运输艇载员，不需要游戏或手动存档。[黑鹰回放](docs/skill/references/replay.md#黑鹰编队回放)分开统计脚本编队和玩家无队飞机，[区域版曾同次观察到三架](docs/snow-echo/playtests.md#玩家黑鹰与大图加采)。详见[实测方法与限制](docs/skill/references/replay.md#原版战役自动记录)。

新局还有同名 `.meta.json`，把磁盘入口的 SHA-256 和匹配到的版本与实机读到的初始资金、队伍定义分开保存。载入旧存档时要以局内证据为准。缺少该文件不影响旧记录回放。

## 排查原版单人存档

在项目虚拟环境安装 [requirements.txt](requirements.txt) 后，使用 [savecheck](ra2map/savecheck.py) 只读分析 RA2 1.006 战役存档。第一条核对同版地图和初始矿车标签，第二条比较同一局前后的两份存档。将示例文件名换成实际路径。工具不启动游戏，也不改写存档。

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m ra2map.savecheck .\开局.sav --map .\all01t.map
.\.venv\Scripts\python.exe -B -X utf8 -m ra2map.savecheck .\第一次损失.sav --compare .\第二次损失.sav
~~~

可以加 `--json`。现金字段、在造项目和触发器标志仍需对照游戏画面校准。详见[存档分析方法](docs/skill/references/replay.md#只读分析原版存档)。

## Git 保存范围

提交生成逻辑、布局坐标、配置、测试、依赖清单与文档。地图、预览图、游戏存档、虚拟环境和个人工作记录由 [.gitignore](.gitignore) 排除。对成品的手工修改不会自动写回代码，重新生成前请另存或将改动同步到 `missions/`。
