# 功能状态与路线

本页只回答一件事：某项能力是**代码里已经有并通过静态检查**，还是**文档里只有设计**，还是**已经生成但需要进游戏确认**。改代码或写新文档时同步更新此表。文档里出现“建议”“目标”“草案”字样，一律按“未实现”读。

当前以原版红警 2 1.006 单人战役为目标，用 `.map` 触发器、小队脚本和原生生产控制 AI。[战役记录器](skill/references/editing.md#原版战役自动记录)只读观察。OpenRA-RL 和 Ollama 仅在选型时讨论过，项目未接入或实测。

[当前实测顺序](#当前实测顺序) · [配置与历史证据](experiments/README.md) · [整关验收](#已有记录与整关待验收项) · [文档索引](#文档索引)

## 实机结果与待验证项

### 当前开发优先级

后续大图按每家 AI 20 万基础启动金设计，保留正常采矿和原生补车。[南湾富资金版](snow-echo.md#ai-富资金版)在仓库基线中为三家苏军各 5 万。[本地试验版本](snow-echo.md#南湾攻防复盘)有四家 AI，需逐家核对资金和出兵。

| 优先级 | 工作 |
|---|---|
| P0 | AI 主动防守和战术反击。进攻与补防分别下单，保留各自队员。北桥头旧局中，优先级 9 的补防队从优先级 5 的进攻队调走一辆，见[转队对照](experiments/garrison.md#bridgepriority-记录)。玩家自行布防 |
| P1 | 地空协同、攻坚，以及断电、重建和复产的组合验证。双基地地空协同两轮接战，双 V3 放宽选敌后清除四座工事，启用限制时未接战。核电厂与重工同时损失后先恢复供电，再重建重工并连续出车，试验场合测一局通过 |
| P2 | 海军、登陆和特色进攻方式 |
| 暂缓 | 连续补造矿车。保留已有配置和记录，不安排专项复测，不阻塞大图开发和验收 |

只有实机确认采用富资金方案的 AI 在矿车损失后仍因资金过早耗尽而无法维持预期攻势，才重新评估补车优先级。若余额充足，先查订单、工厂、供电、集结和行军。

### 当前实测顺序

**南湾大图进攻**　[进攻结论与复验顺序](snow-echo.md#进攻结论与复验顺序)汇总三份地图的版本和判据。[试验场两轮分支](experiments/assault.md#两轮进攻分支实测)已覆盖超时和按时到位。每家 5 万的协同版两轮都请求了天启，两队抵近南岸只差 525 帧。先复用每家 20 万协同版的一局记录，核对北岭天启和东岸护航何时补齐。仅在工厂空闲却长期缺车时再试[驻军独立版](snow-echo.md#驻军独立版)。

本阶段在[通用试验场](skill/references/editing.md#通用试验场)优先实测完整流程，按日志分项判定。成功就推进，失败时针对最早异常做对照，修复后复验完整流程。海峡封锁暂缓试玩，保留下方的整关验收清单。表中未注明现有配置的项目均为后续试验计划。

**本地 20 万协同版同局验收。** [南湾攻防复盘](snow-echo.md#南湾攻防复盘)记录旧版实测和新版离线读回。本次文档未附生成器、记录器改动或实机日志。

| 本局要回答的问题 | 判断方式 | 何时需要追加对照 |
|---|---|---|
| 进攻和补防能否各自补齐 | 追踪新造车首次归队、从进攻队转出、补防到岗和五车队抵近南岸的时间 | 若缺少两队同时集结的样本，再用[北桥头对照](experiments/garrison.md#攻防分队对照) |
| 每家 20 万能否维持长局压力 | 分家核对余额、供电、工厂在造编号和实际出击间隔 | 资金充足、重工空闲仍缺车时，才对照 28 辆开局驻军的招募设置 |
| 西岸拆除建筑后能否继续交战 | 用新战役复验[电厂与爱国者](snow-echo.md#西岸电厂与爱国者重叠)，保留最后有效帧和异常信息 | 如再中断，先查当局地图和崩溃前的对象变化 |

同一局能回答的问题合并复核。已有的[八机防守记录](experiments/air.md#八机防空对照)只适用于对应试验场航线。分批空袭暂不单独排期。

#### 其他试验记录

**混编登陆记录**　P2 [两辆犀牛和两辆 V3 同艇登陆](experiments/naval.md#landv3-记录) `landv3` 通过。四车同艇满载，南岸归队后先打两座电厂和机场，再攻桥头。两辆犀牛全损后，双 V3 继续作战，四座桥头工事最终全部被摧毁。

**海军对照**　P2 [同一艘艇运两批混编车队](experiments/naval.md#landv3loop) `landv3loop`。空艇返航后再接四辆新车，核对首批 V3 是否仍在南岸作战、第二批能否满载过河并接敌。海峡封锁仍暂缓整关试玩。

**海军试验索引**　[按设计问题查 35 局实测](experiments/naval.md#实测结论) · [按配置查复测步骤](experiments/README.md#海军与登陆)。[时限对照](experiments/naval.md#航行时限对照)已验证航程同为 648 帧时，300 帧时限只派双 V3，900 帧时限只派登陆队。

**上轮复产合测**　P1 [断电与重工复产](experiments/production.md#powercombo) `powercombo` 合测一局通过。两厂损失后先恢复供电，再原址重建重工。断电期间出现的空编小队接到了新厂首车，随后两次请求也各有一辆新车上桥接战。

**上轮攻坚对照**　P1 [双 V3 选敌对照](experiments/assault.md#v3strict) `v3strict` 启用 `OnlyTargetHouseEnemy=yes` 后，重工造齐两车，两车驶出厂门后留在厂旁警戒，至第 11635 帧未见选敌或工事受损。对照组 [`v3pair`](experiments/assault.md#v3pair) 用 `no`，两车依次击毁四座工事。

**正式图已导出，实机待验。** 仅[南湾富资金版](../missions/levels/rich_start.py)的 `West siege`、`East siege` 和[海峡封锁](../missions/levels/strait_blockade.py)的 `Siege` 改为 `OnlyTargetHouseEnemy=no`。三队均为 `2,V3`、`0,7 → 0,1`。与原成品逐字节对照，前者仅改两行，后者仅改一行，独立试玩副本与第二关正本一致。两组改动均已更新[成品基线](../tests/test_golden.py)。循环、长距离行军和多基地接战另验。

**可选对照（未实现）**　若需查明护矿队能否从集结中的常规队调走多辆车，再单独把袭矿计时推迟到 150。先确认矿车受击时常规队已有几辆，再核对转队、重工补车、驻军留守和常规进攻恢复情况。

**适用范围**　[犀牛](experiments/assault.md#rhino4open)、[基洛夫](experiments/air.md#kirovdirect)和[双 V3](experiments/assault.md#v3strict)放宽选敌后的出击结果来自试验场。南湾两版常规犀牛队、北岭空袭以及南湾富资金版和海峡封锁的 V3 袭电队仍用 `OnlyTargetHouseEnemy=yes`。小图单厂共用时先后接战，双基地错时下单时观察到同时接战。大图行军距离、出厂速度和长期防守另验。

### 已有记录与整关待验收项

**通用试验场**　[复测方法](skill/references/editing.md#通用试验场) · [单重工五轮实测索引](experiments/production.md#单重工五轮实测索引)

详细对照、复现步骤、历史失败和日志标识均在[试验索引](experiments/README.md)。下表只列各方向当前结论。

| 方向 | 试验场结论与待验范围 |
|---|---|
| [基础与过桥](experiments/README.md#intercept) | 分批过桥警报与两次增援通过，同队双车同时到场未确认 |
| [经济与补车](experiments/economy.md) | 首次补车有成功记录，连续补车不稳定，专项暂缓 |
| [重建、复产与编队](experiments/production.md) | 两厂同时损失后先恢复供电再出车，缺少前置时另验 |
| [地面进攻与 V3](experiments/assault.md) | 双车放宽选敌后清除四座工事，大图循环和长距离进攻待验 |
| [空袭与地空协同](experiments/air.md) | 双基地错时发单后两轮同时接战，单厂共用时先后接战 |
| [护矿与反扑](experiments/mines.md) | 近旁驻军拦截、三车反扑及常规队续攻已见，远厂驰援未救下原车 |
| [桥头拦截与联防](experiments/bridge.md) | 原地留守的犀牛能连续拦截，越线后才下单的援军未赶上首次穿越 |
| [驻防与补位](experiments/garrison.md) | 旧对照中补防 9 能从允许招募的进攻队调车。关闭成员外借后的结果待实测 |
| [海军与登陆](experiments/naval.md#实测结论) | 连续造舰、绕岛、定点轰炸、船厂原址复产和攻港后切换战术均已实测。纯犀牛同艇三轮、混编四车单轮登陆通过。混编连续登陆待实机 |

**第二关「海峡封锁」**　[本关验收记录](strait-blockade.md#验收记录)只包含静态检查。首次实测重点为船厂出舰、反潜、绕岛、登陆、掉电重建、三档结算与四目标判定。没有沿用第一关的实机结论。

**上轮强化生产版（`bb04b0a`）**　玩家实测基础功能、日常经济、生产、持续进攻和建筑重建正常。前几波难度、地图大小合适。矿车全灭后未见补车，无人占井。部分坦克和基洛夫滞留，反攻时部分守军不接战，后期难度停滞。胜负条件未测。此前曾实测 `Full=no` 的防空车护航队不装车。

**已归档的[三线反击 A、B、C](snow-echo.md#三线反击历史对照)**　A、B 实测新坦克进攻、红色基洛夫出击、守军接战和反应堆重建。两版西岸均见首轮补车，B 另有拆矿厂后再出两辆的记录。C 的协同、攻坚、护矿与跨区反击只有静态记录。现行[富资金版](snow-echo.md#ai-富资金版)需另行验收。

**机动反击版（`--large`）**　详见[复测步骤](snow-echo.md#大图实机复测)。静态读回和触发时间推演无法确认引擎实际生产、卸矿和寻路。待测项目如下。

- 工程师能否占领三处油井。截矿后观察余额和实际出兵量的变化。
- 坦克、基洛夫能否离厂和接战。越线后的拦截与四处守军补员是否有效。持久战中矿车、电厂是否遭到袭击。
- 炸反应堆后能否重建、恢复供电和持续进攻。重建后仍应保留胜利进度。验证占领实验室获胜、实验室被毁判负。
- 日常经济正常尚不足以确认三档精确数值。各档分别核对苏军 2 / 4 / 8 座精炼仓、20,000 / 30,000 / 50,000 启动金和同矿 1.5 / 2 / 3 倍结算。

## 已实现（有代码，离线可验证）

| 能力 | 代码 | 检查 |
|---|---|---|
| `.map` 读写、LZO / Format80 编解码、覆盖层解包 | [ra2map/maplib.py](../ra2map/maplib.py) | `tests/test_echo.py` |
| 原版 1.006 战役存档的只读分析、对照地图、两次存档净变化 | [存档读取](../ra2map/savegame.py)、[命令](../ra2map/savecheck.py)、[使用方法](skill/references/editing.md#只读分析原版存档) | [合成样本测试](../tests/test_savegame.py)。本地 7 份存档可读，5 份开局样本的 175 辆载具与地图吻合。存档只反映保存时刻 |
| 原版 1.006 单人战役记录 AI 账目、矿车、生产与小队，压缩后离线复查 | [记录器](../ra2map/live.py)、[回放](../ra2map/live_report.py)、[使用方法](skill/references/editing.md#原版战役自动记录)、[合成测试](../tests/test_live.py) | 已实测第三轮读档、矿车清零及犀牛出厂。`unload` 整局回放核对 4 个在造编号和 8 次普通矿卸货入账。其他矿槽、排队和脚本步位的动态含义仍待校准，未记录引擎决策过程 |
| 等距投影与保留半格的 PNG 渲染，支持 `--local`、`--viewport`、`--terrain-only` | [ra2map/render_minimap.py](../ra2map/render_minimap.py) | 预览输出与 [格式记录](skill/references/format-notes.md) |
| 雪原湖岸、高地、公路、矿区、树林、建筑落位 | [地形](../ra2map/terrain.py)、[落位](../ra2map/placement.py)、[海军](../ra2map/naval.py) | `test_echo.py` 地形与通路 |
| 盟军雪地关卡共享目标、波次、生产、经济、补防和拦截，统一试放、导出与只读校验 | [Campaign](../missions/core.py)、[命令](../missions/build.py)、[生成与校验](../missions/pipeline.py) | [模块组合测试](../tests/test_modules.py)，包括临时关卡的简报和命令 |
| 通用试验场共用一张河道木桥小图，支持混编、双重工、双基地、条件空袭、地空共用重工与布防对照，也保留重建、补车、占井和过桥拦截配置 | [底图](../missions/trials.py)、[配置](../missions/experiments/)和[使用说明](skill/references/editing.md#通用试验场) | [公共试验场测试](../tests/test_trials_common.py)和各主题测试检查重建节点、桥面、矿路、油井归属、计时、生产订单、守军站位、配置隔离和单一输出。实测状态见[分项结论](#已有记录与整关待验收项) |
| 海军生产、登陆、返航、重工缺位时暂停登陆和目标船厂失守后切换任务 | [海军配置](../missions/experiments/naval.py)与[订单参数](skill/references/editing.md#按战况切换订单) | [海军试验场测试](../tests/test_trials_naval.py)覆盖航路、载员容量、返航与成员招募、生产条件和触发器读回 |
| 先遣队沿指定路线出发、到位和超时后选择不同的后续订单 | [生产逻辑](../missions/mechanics/production.py)、[订单校验](../missions/validators/orders.py) | 到位信号实机通过。[超时后改派双 V3](experiments/naval.md#coasttimeout-记录)已实测，[按时到位对照](experiments/naval.md#coastontime-记录)通过 |
| 驻防队可按周期增兵、定时请求一次或在原车损失后请求一次，支持到位后直接警戒 | [Garrison](../missions/mechanics/defense.py)、[原车标签](../missions/core.py)与[驻防配置对照](experiments/garrison.md#驻防订单与战后行为) | [订单校验](../missions/validators/orders.py)和[驻防测试](../tests/test_trials_garrison.py)核对触发方式、原车归属、编队与脚本。实机结果见[当前实测顺序](#当前实测顺序) |
| 工厂进攻队可只下单一次或循环下单，可逐队调整选敌限制 | [Assault](../missions/mechanics/production.py) 的 `period=None` 只发首单，`only_target_house_enemy` 默认开启 | [订单校验](../missions/validators/orders.py)和[攻坚测试](../tests/test_trials_assault.py)检查单次与循环订单共存、触发器引用及选敌设置 |
| 试验场可写地图局部 `[General]`、本地 AI 补车触发器和启用表 | [MinerRestock](../missions/mechanics/defense.py) 和[第四轮对照](experiments/economy.md#restock) | `test_restock_changes_only_minimum_defense_rule` 检查对照条件。第三轮未补车，第四轮待实测 |
| 两关三个版本统一注册。第一关默认南湾防线，另有 [AI 富资金版](snow-echo.md#ai-富资金版)。第二关为海峡封锁 | [missions/registry.py](../missions/registry.py) | [成品回归](../tests/test_golden.py)和[命令与导出检查](../tests/test_export.py)，含错误关卡名、结束标志、波次人数及独立试玩副本 |
| 第二关「海峡封锁」的海陆通路、母港保护、四目标、六波开局、双基地生产、海陆拦截和三档经济 | [海峡封锁配置](../missions/levels/strait_blockade.py)、[海峡封锁绘图](../missions/rendering/strait_blockade.py) | [海峡封锁校验](../missions/validators/strait_blockade.py) 和 [test_mission02.py](../tests/test_mission02.py)，含 20 波扩容和航道阻塞 |
| 三个大图版本的成品字节数和 SHA-256 回归 | [tests/test_golden.py](../tests/test_golden.py) | 每次 `unittest discover` |
| 读回南湾开局波次与路线，检查反应堆被毁后保留订单及胜负判定 | [grand_bay.py](../missions/levels/grand_bay.py)、[南湾校验](../missions/validators/grand_bay.py) | `test_echo.py` 与 `test_triggers.py`，含 10、11、20 波扩容测试 |
| 三档经济配置与目标值静态核对，实际结算待测 | [三档经济标准](challenge-comparison.md#后续关卡的经济标准) | `verify_economy` 和 `test_damaged_economy` 检查转交、一次性收益和精炼加成 |
| 南湾默认版有十组地面订单和一组北岭条件空袭。反应堆损毁后订单继续，后期增加袭矿和袭电 | [missions/mechanics/production.py](../missions/mechanics/production.py) | [生产校验](../missions/validators/orders.py) 的 `verify_factories`、`test_triggers.py` |
| 四处定时增防（动作 4，`Max=1` 未能阻止[试验场重复出车](experiments/garrison.md#bridgepost)） | [missions/mechanics/production.py](../missions/mechanics/production.py) | [生产校验](../missions/validators/orders.py) 的 `verify_factories`、`test_triggers.py` |
| 苏军基地重建计划，按优先顺序写入 `NodeCount` 和建筑原坐标 | [rebuild_nodes](../missions/mechanics/economy.py) 与 [GrandBay](../missions/levels/grand_bay.py) | `verify_industry` 对照实际建筑检查节点缺失、重复、错位和顺序 |
| 两支计时反扑，800 刻从北岭出发，1350 刻从实验室方向出发 | [missions/levels/grand_bay.py](../missions/levels/grand_bay.py) 的 `counterattacks` | `verify_orders` 检查计时、路线、编组和 `Full=no` |
| 南湾默认版八辆初始矿车损失后请求补造，三名苏军工程师分别瞄准一座油井，三段越线拦截 | [register_support](../missions/mechanics/defense.py) 和 `GrandBay.alarm_lines` | `verify_support`、`test_damaged_support_orders` 及冰面绕行测试 |
| 触发器 ID 分配与冲突检测，写盘前段键一致性和 53/54 引用校验 | [ra2map/triggers.py](../ra2map/triggers.py)、`TriggerWriter.check_sections` | `tests/test_triggers.py` |
| 建筑试放与空位搜索（`--suggest` / `--add`），不覆盖成品 | [missions/probe.py](../missions/probe.py) | 命令输出 |
| 简报、据点图、预览图绘制 | [通用简报](../missions/rendering/briefing.py)、[第一关](../missions/rendering/grand_bay.py)、[第二关](../missions/rendering/strait_blockade.py) | 导出目录 PNG |
| 任务包批量分析（增援 / 组队 / 难度位统计） | [ra2map/campaign_stats.py](../ra2map/campaign_stats.py) | `tests/test_campaign_stats.py` |
| 任务包索引、CSF 解码与同包动作 11、103 的文字引用核对 | [pack_survey.py](../ra2map/pack_survey.py) 和[调查结果](mission-pack-survey.md#按同包核对文字) | [test_pack_survey.py](../tests/test_pack_survey.py) 检查同图不同译文、大小写、缺表及缺项 |

## 已记录设计、尚未实现

这些在 `docs/` 里有方案，但当前导出地图**没有**对应改动。实现前不要对外说“已支持”。

| 设计 | 出处 | 现状 |
|---|---|---|
| 占领前哨获得维修或第二阵营建设 | [征服对照 · 下一版优先顺序](conquest-comparison.md#南湾下一版的优先顺序) | 仅设计建议，地图未变 |
| 阵营模板泛化（玩家方 / 敌方不再写死盟军、苏军） | [模板](../missions/settings.py)与 `Campaign.write()` | 目前支持盟军玩家、苏军对手与雪地地图 |
| 超级武器建筑与动作 33/34 | [超级武器](mission-patterns.md#超级武器) | 地基表没有五种超武建筑，没有生成与读回 |
| 特色单位与英雄目标 | [特色单位](mission-patterns.md#特色单位) | 增援可写任意兵种，预置检查与英雄目标逻辑未做 |
| 每轮按先遣队进度重新选择战术 | [后期换目标](mission-patterns.md#后期换目标) | 尚未支持多轮独立计时、隔离旧队迟到信号。现有超时判定仅适用于单次先遣订单 |
| 结盟、敌对、整方接管、空降与超时空增援 | [AI 支援](mission-patterns.md#ai-支援)、[特色攻击](mission-patterns.md#特色攻击) | 仅友军增援已实现，其余未生成 |
| 分阶段开放地图与自定义游戏内提示 | [和平使命案例](mission-patterns.md#分阶段开放地图)、[侦察与提示](mission-patterns.md#侦察与提示) | 已能调查外部样本，尚无分阶段范围生成、倒计时标题和 CSF 打包 |

## 文档索引

- 设计规则与验收标准：[design-principles.md](design-principles.md)
- 关卡玩法与复测项：[雪原回声](snow-echo.md)、[海峡封锁](strait-blockade.md)
- 新关从零创建流程：[new-mission.md](new-mission.md)
- 任务包对照与统计：[challenge-comparison.md](challenge-comparison.md)、[conquest-comparison.md](conquest-comparison.md)
- 按玩法查机制案例：[mission-patterns.md](mission-patterns.md)
- 资料入库与临时分析管理：[artifact-policy.md](artifact-policy.md)
