# 红警 2 战役地图工具

用 Python 生成、检查和预览红警 2 单人任务地图。当前可生成第一关「雪原回声」的六个版本和第二关[「海峡封锁」](docs/strait-blockade.md)。地图所需的基础设置保存在 [allied.ini](missions/allied.ini)，首次生成无需原始地图或游戏目录。

## 统一入口

用 `python -m missions.build --list` 查看所有关卡、版本和输出路径。`--probe` 在临时目录生成并校验，`--verify` 只读已发布的地图。省略这两个参数和试放选项时会更新所选版本的地图和 PNG。第一关南湾大图可用 `python -m missions.build 1 --variant large --probe`。原有的 `build_echo`、`build02` 等命令仍可用。

[新关清单](docs/new-mission.md)提供了可运行的例子。普通关卡只需新增一个配置文件，在注册表和成品测试各加一项。地形、目标、波次、生产、经济、警戒和测试可按需复用。

## 第二关「海峡封锁」

守住东南母港，摧毁三座岸防磁暴线圈和北部苏军船厂。西堤、两条航道与中岛构成海陆防线。六波之后，两座苏军基地独立采矿和生产。静态读回通过，海军出港、登陆、经济和胜负效果待实机验证。

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build 2 --probe
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build 2
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build 2 --verify
~~~

先看 `新关卡/02-海峡封锁/作战简报.png`。同目录的 `all02s.map` 对应盟军第二关，`独立试玩/all01t.map` 供从新战役入口单独试玩。两者内容相同，生成器不修改第一关成品或游戏目录。

## 从新仓库生成第一关大地图

以下命令在仓库根目录用 PowerShell 运行。已验证的环境为 Windows、Python 3.13 和微软雅黑字体。已有 `.venv` 时可跳过创建环境。

~~~powershell
python -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
& $python -X utf8 -m missions.build_echo --large
& $python -X utf8 -m missions.verify_echo --large
~~~

先看 `新关卡/01-雪原回声-大地图防守反击/作战简报.png`。同目录还有 `南湾防线.png`、`苏军据点.png`、`preview.png` 和 `all01t.map`。脚本只更新所选版本的项目输出，不会安装地图或启动游戏。

[三线反击 C 加强版](docs/snow-echo.md#三线反击-c-版)采用 `--fronts C`。前六波之后两岸同步请求装甲，V3 与重装交替进攻，截矿或首次越线会触发工厂支援。与 A、B 分目录保存。

[三线反击 A/B 对照版](docs/snow-echo.md#三线反击对照版)。将上面两条命令中的 `--large` 替换为 `--fronts A` 或 `--fronts B`。三处据点独立生产，取消敌后油井和脚本补车。两份地图只差全局 AI 触发器开关，分别新开局验证补车和接战。

原南湾大图 `--large` 保留六波开局。后续有 11 组循环进攻请求，后期加入针对矿车、电厂的袭击。另有四处补防、两支计时反扑、三段越线拦截、工程师占井和矿车损失补造请求。反应堆可重建，摧毁后保留任务进度和后续订单。三档经济的精确结算与新版实战效果待测。详见[关卡说明](docs/snow-echo.md#机动反击测试版)和[功能状态](docs/ROADMAP.md)。

| 命令或第一关参数 | 版本 | 地图尺寸 | 本地目录 |
|---|---|---|---|
| `-m missions.build 2` | 海峡封锁，海陆防守反击 | 184 × 180 | `新关卡/02-海峡封锁/` |
| `--fronts C` | 三线反击，两岸协同攻坚 | 168 × 180 | `新关卡/01-雪原回声-三线反击-C/` |
| `--fronts A` | 三线反击，屏蔽全局 AI 触发器 | 168 × 180 | `新关卡/01-雪原回声-三线反击-A/` |
| `--fronts B` | 三线反击，允许全局 AI 触发器 | 168 × 180 | `新关卡/01-雪原回声-三线反击-B/` |
| `--large` | 南湾大图，防守反击 | 168 × 180 | `新关卡/01-雪原回声-大地图防守反击/` |
| `--defense` | 南湾小图，防守反击 | 84 × 90 | `新关卡/01-雪原回声-防守反击/` |
| 不传版本参数 | 环湖公路 | 84 × 90 | `新关卡/01-雪原回声/` |

## 项目结构

| 路径 | 内容 |
|---|---|
| [ra2map](ra2map/) | 通用地图读写、坐标投影、地形与覆盖层编解码、PNG 渲染 |
| [missions](missions/) | 关卡配置、生成器、建筑试放、任务验证和简报绘制 |
| [tests](tests/) | 读写一致性、通路、地形、增援和胜负条件测试 |
| [docs](docs/) | [关卡设计准则](docs/design-principles.md)、[功能状态与路线](docs/ROADMAP.md)、[新建下一关清单](docs/new-mission.md)、[当前关卡玩法](docs/snow-echo.md)、[地图设计知识库](docs/mission-patterns.md)、[资料保存规范](docs/artifact-policy.md)、[挑战 24 关与经济标准](docs/challenge-comparison.md)、[征服与持续进攻设计](docs/conquest-comparison.md)和早期任务设计草案 |
| [data](data/) | 入库的小体积调查索引（`pack-survey/maps.csv`），由 `python -m ra2map.pack_survey` 生成 |
| [AGENTS.md](AGENTS.md) 和 [项目 Skill](docs/skill/SKILL.md) | AI 接手说明、[改图手册](docs/skill/references/editing.md)与格式记录 |
| `新关卡/` | 本地生成的地图、预览与历史样品，首次构建自动创建 |

## 修改与验证

修改大图先看 [grand_bay.py](missions/grand_bay.py)，三线反击的差异在 [fronts.py](missions/fronts.py)。[改图手册](docs/skill/references/editing.md#按需求定位代码)列出了各类改动对应的代码和检查项。增加进攻波次时，按[扩波步骤](docs/skill/references/editing.md#扩展波次并检查断援)连同生产、反扑和反应堆被毁后的行为一起测试。以下命令可在临时目录检查布局、试放建筑、运行所有版本的测试，或单独渲染已有地图。

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -X utf8 -m missions.probe_echo --large
& $python -X utf8 -m missions.probe_echo --large --suggest NAHAND 41 48
& $python -X utf8 -m unittest discover -v
& $python -X utf8 -m ra2map.render_minimap '.\新关卡\01-雪原回声-大地图防守反击\all01t.map' '.\预览.png' --local --scale 10
~~~

静态检查会从地图文件读回数据，验证地形、通路和触发逻辑。载入、出兵节奏和实际寻路仍需进游戏测试。

## Git 保存范围

提交生成逻辑、布局坐标、配置、测试、依赖清单与文档。地图、预览图、游戏存档、虚拟环境和个人工作记录由 [.gitignore](.gitignore) 排除。对成品的手工修改不会自动写回代码，重新生成前请另存或将改动同步到 `missions/`。
