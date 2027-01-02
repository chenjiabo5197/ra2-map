# 功能状态与路线

本页维护开发优先级、当前实测安排和各项功能的验证状态。变更功能或验收结论时同步更新。文档中的建议、目标和草案一律按未实现处理。

当前以原版红警 2 1.006 单人战役为目标，用 `.map` 触发器、小队脚本和原生生产控制 AI。[战役记录器](skill/references/replay.md#原版战役自动记录)只读观察。OpenRA-RL 和 Ollama 仅在选型时讨论过，项目未接入或实测。

[当前实测顺序](#当前实测顺序) · [配置与历史证据](experiments/README.md) · [整关验收](#已有记录与整关待验收项) · [文档索引](#文档索引)

[开发优先级](#当前开发优先级) · [已实现](#已实现有代码离线可验证) · [仅设计](#已记录设计尚未实现) · [历次验证摘要](validation-history.md)

| 状态 | 如何使用 |
|---|---|
| 离线通过 | 指定版本的生成、读回、测试或推演已通过，只说明已检查的条件 |
| 实机通过 | 有对应配置、对局和观察范围。试验场结论与大图验收分开 |
| 待验或暂缓 | 仍缺证据，或已有替代方案。排期只看[当前实测顺序](#当前实测顺序) |
| 历史对照 | 保留复现条件、旧判断和失败样本，供出现同类问题时查阅 |

## 实机结果与待验证项

### 当前开发优先级

用户希望长局中 AI 保持进攻。后续大图默认给每家 AI 200,000 基础启动金，保留正常采矿和原生补车。[南湾两版的长局资金](snow-echo/economy.md#长局资金)已从每家 50,000 提至 200,000。旧版北岭末帧仅余 6,209，三座重工仍在生产。按家看余额、产量和抵达量，避免用总余额判断个别基地能否持续出击。

| 优先级 | 工作 |
|---|---|
| P0 | AI 主动防守和战术反击。进攻与补防分别下单，保留各自队员。北桥头旧局补防 9 从进攻 5 调走一辆，只作为[转队对照](experiments/garrison-bridge.md#bridgepriority-记录)。玩家自行布防 |
| P1 | 地空协同、攻坚，以及断电、重建和复产的组合验证。双基地地空协同两轮接战，双 V3 放宽选敌后清除四座工事，启用限制时未接战。核电厂与重工同时损失后先恢复供电，再重建重工并连续出车，试验场合测一局通过 |
| P2 | 海军、登陆和特色进攻方式 |
| 暂缓 | 连续补造矿车。保留已有配置和记录，不安排专项复测，不阻塞大图开发和验收 |

只有实机确认采用富资金方案的 AI 在矿车损失后仍因资金过早耗尽而无法维持预期攻势，才重新评估补车优先级。若余额充足，先查订单、工厂、供电、集结和行军。

### 当前实测顺序

**大图暂缓，小图本轮已完成。** 恢复时按[合并版同局验收](snow-echo.md#合并版同局验收)，在一局中看常规攻坚、地空进攻、西岸接防、对岸反扑和内湖护航。已读回的[内湖联防版](snow-echo/naval.md#内湖联防版) `rich-sector-screen` 在[西岸接防版](snow-echo/defense.md#西岸接防版)上调整海蝎与留守潜艇，包含这五项。未触发的方向单列，不要求重跑旧图。

#### 小图实测结果

按[合测回放](skill/references/replay.md#试验场六项合测)核对后，保留指定集合点和先压工事的顺序。两种混编队均验证了首段护航。接战后仍会分散，尚未证实反扑队会优先袭电。

| 顺序 | 配置及进度 | 结果与待验项 |
|---|---|---|
| 1 | [jointpush](experiments/air-coordination.md#jointpush-记录) 三项小图通过 | 四车在桥上集合，犀牛首伤距 V3 为 2.8、5 格。两轮地空同场，第二轮还选中相同目标。三厂四队 12 辆磁能全上桥 |
| 2 | [jointrelief](experiments/bridge.md#jointrelief-记录) 双队协防通过 | 两队共同锁定四辆光棱，七辆犀牛均存活。直接指向电厂早 4930 帧，四车损失，电厂无伤。守舰接战，但同批来舰始终同格 |
| 复验 | [jointspread](experiments/bridge.md#jointspread-记录) 分舰拦截通过，反扑有战果 | 五舰均被分别锁定并损失。岸防炮剩 180/900。两辆 V3 存活，四座工事、兵营、一座电厂和重工被毁。未见独立切到袭电步骤 |
| 站位对照 | [jointcover](experiments/bridge.md#jointcover-记录) 双海蝎对空通过 | 同时选中舰载机由 0/10 变为 6/10，岸防炮剩余生命由 180 提高到 500。来舰均损失，守方仍损失一艘潜艇。大图航线与连续空袭待验 |
| 首防与反扑 | [flankrally](experiments/bridge.md#flankrally-记录) 集合和首次接战护航通过 | 驻军接战，两家均接报。四车等齐后同指一座碉堡。犀牛首伤距最近同队 V3 为 3.6、6.0 格，后续两车损失，双 V3 末帧满血 |

#### 最近一次大图实测

**海空联防大图已合测，暂不安排重跑。** 原版 1.006，`rich-sector-cover`（`3bd9aea32dcf`）。见[合测实录](snow-echo/playtests.md#海空联防版合测实录)。[原区域防守版](snow-echo/playtests.md#区域防守版三项合测实录)、单批造舰及三路独立补防保留作对照。

| 方向 | 本局判定 |
|---|---|
| 失厂后续产 | 最后失厂后西岸新开工 147 辆、东岸 154 辆。两岸均先失巡逻队再最终失厂，逆序由[试验场](experiments/naval-recovery.md#yardpatrol-记录)覆盖。原局停产的唯一原因仍未知 |
| 大图进攻 | 两轮磁能均有天启跟进，抵近的北岭常规主力 18/18 与至少一岸同场，5/18 三方同时在场。攻坚队 23/23 满编，V3 抵近时同队护送 0/23。飞艇未见与地面队同时抵近入口 |
| 三路巡逻 | 两岸六队和中路三队均满编并有同车往返。中路新造 6 犀牛、3 履带车均已入队 |
| 海湾护航 | 两湾均由驱逐舰受击报警。新舰完成巡逻并选中海豚，早于神盾受损满编，仍来不及保住首艘驱逐舰 |
| 海空攻防 | 海防受损后，航母选中过的 7 艘神盾、13 座防空设施和 6 门巨炮均受损且原编号消失。黑鹰主要打 V3，海蝎对空效果未判 |
| 迎击与反扑 | 西岸 14 迎击和延迟巡逻均到岗，玩家进一步推进才接敌。东岸反扑 5/5 满编，目标电厂全程满血。东岸 15、中路 17 未触发 |

#### 合并版离线结果与历史对照

**[前沿集合与地空协同](snow-echo/assault.md#前沿集合与地空协同)已导出，实机待验。** `rich-sector-rally` 在内湖护航版上为两岸常规攻坚、越线反扑设置四个独立集合点。飞艇相对正面犀牛的提前量由 65 调到 58。按旧局轨迹平移，受损窗口与犀牛抵近重合由 6/8 变为 7/8，只取入口 15 格内实际掉血与犀牛抵近相差不超过 27 帧则由 5/8 变为 6/8。三厂完整时 32 组排期中有 2 组的中路迎击和天启晚 40 帧。另查中路越线的完整周期，最大额外等待为 105 帧。大图恢复后随合并版核对，暂不安排单独试玩。

**早期集合指令对照。** [协同攻坚](snow-echo/assault.md#区域防守版协同攻坚) `rich-sector-push` 已读回。攻坚队增加集合步骤，北岭常规磁能三辆一队、每 2160 计时单位仍请求 12 辆，飞艇的实验室等待和出动时点同步后移。[自动演示 v3gather](experiments/assault.md#v3gather-记录) 中四车满编同帧选敌，未采到 `53,0` 停留。犀牛仍先冲，双 V3 接续清完工事。[后续合测](experiments/air-coordination.md#jointpush-记录)用 `3,24` 指定路点，两车均等到 V3，首段有掩护，后续两车战损。恢复大图测试后再查抵近时差、同队掩护、磁能和空袭。保留海战、拆厂减压和玩家反击空间。与[西岸巡逻及袭电](snow-echo/playtests.md#三路补防和越线反扑)和内湖护航统一安排大图，不为本版单开一局。

**协防分路与共同接战小图通过。** [炮群协防](snow-echo/defense.md#区域防守版炮群协防) `rich-sector-relief`（`72e4c5cd49fb`）已读回。[自动越线首局](experiments/bridge.md#flankrelief-记录)四车仅警戒一次，随后与三车队分路循环。两辆犀牛先损失，双 V3 清完四座工事后先打兵营，再拆一座电厂。未见脚本进入 `0,9`。[第二局](experiments/bridge.md#jointrelief-记录)改为直接袭电，选敌虽早却全队损失，不据此调整大图。[复验](experiments/bridge.md#jointspread-记录)先压工事仍能拆掉一座电厂，第二座附近的防空车反复选中疑似 V3 弹体。恢复大图后随西岸推进查两队接敌、东岸反扑的实际选敌顺序和电厂战损。

**[内湖联防](snow-echo/naval.md#内湖联防版)已离线读回。** 四湖海蝎从[原布局](snow-echo/naval.md#海空联防版内湖护航)的 38 艘增至 51 艘，三艘留守潜艇换位，外湾和陆军订单不变。按同一批攻炮航线，排除距航母 5 格内的海蝎后，投弹前双舰重叠覆盖从 41.7% 提高到 65.6%。实机仍需确认贴岸起飞、连续空袭和守舰战损后的选敌。恢复大图后随合并版验收。

#### 已有证据与补测条件

**以下项目不再安排原版专项重测。** 依据[分区补防长局](snow-echo/playtests.md#分区补防长局复验)，同一结论复用旧证据。若本局引入的配置改变了相应条件，直接核对新增影响，不强求复刻旧局。

| 已有证据 | 什么时候再查 |
|---|---|
| 中路黑鹰来袭后两炮存活。外围神盾仅剩 36 艘 | 只有研究机群间距、返航或完整舰队下的集中攻击才需要新样本 |
| 四家末帧均有资金，最低 87061。西岸两次从一座重工恢复到两座 | 某家资金提前耗尽或厂、电完整但连续漏单时，先读账目和工厂记录 |
| 687 个编队单位未见相邻采样直接转队。补防步兵移动滞留峰值 0，14 种巡逻各自并存峰值 1 | 新版只查新增舰艇的负荷、护航延迟与战损后能否真正补齐。无法排除采样间变化 |
| 三座原核电厂与对应触发器均消失，北岭曾重建。进攻延续到后期，西岸防线可被逐步压制 | 实验室占领胜利尚未见证，留待正常通关。末段 26 辆光棱拦截下的攻坚效果仍待改进 |
| 整局 167377 帧未复现旧版持续降速或崩溃 | 新版照常记录性能。法国矿车长停、旧维修厂处满载返程和崩溃原因均未查清，有新异常再定位 |

**主动防守随局观察**　按[关卡设计准则](design-principles.md#一防守反击的节奏)，先看要地受袭时守军能否接战，再看玩家调动守军、拆炮或断生产后能否取得优势。[西岸截击版](snow-echo/defense.md#西岸截击版)保留为历史对照，不安排指定路线抢修复测。允许玩家脱战修满，不以覆盖历史停车点、击毁维修车或阻止每次绕行为验收条件。

| 本局及后续可随局观察的问题 | 判断方式 | 何时需要追加对照 |
|---|---|---|
| 若本局使用空军，局部防空受损后空袭机会有何变化 | 看实际目标、供电、舰艇与固定防空战损，同局对照逐机航迹和目标血量 | 缺读时不推断间距、转火或命中数。无需专门打指定炮位 |
| 要地受袭时，守军能否回应，玩家能否凭调度取得突破 | 随实际进攻方向记录受威胁的设施、守军到场与接战、玩家换线或拆厂前后的局部压力 | 要地持续受袭而守军没有响应，或玩家清掉防线后仍无法减压时再排查。没有交战的方向不补测 |
| 新版护航与天启能否分批出发 | 核对防空车首次开工、逐批满编和天启跟进时点 | 若再次延迟，先看同型驻军、补防抢车和工厂损失 |
| 西岸拆除建筑后能否继续交战 | [初版已通过一局](snow-echo/playtests.md#西岸交战与中断复验)，两楼消失后推进 2430 帧 | 如再次中断，再查当局地图和对象变化 |

同一局能回答的问题合并复核。已有的[八机防守记录](experiments/air.md#八机防空对照)只适用于对应试验场航线。分批空袭暂不单独排期。

本阶段在[通用试验场](skill/references/editing.md#通用试验场)优先实测完整流程，按日志分项判定。成功就推进，失败时针对最早异常做对照，修复后复验完整流程。海峡封锁暂缓试玩，保留下方的整关验收清单。表中未注明现有配置的项目均为后续试验计划。

前期的空袭、反扑、断产和重建结论保留在[历次验证摘要](validation-history.md)，按配置复查见[试验索引](experiments/README.md)。

### 已有记录与整关待验收项

**通用试验场**　[复测方法](skill/references/editing.md#通用试验场) · [单重工五轮实测索引](experiments/production.md#单重工五轮实测索引)

详细对照、复现步骤、历史失败和日志标识均在[试验索引](experiments/README.md)。下表只列各方向当前结论。

| 方向 | 试验场结论与待验范围 |
|---|---|
| [基础与过桥](experiments/README.md#intercept) | 分批过桥警报与两次增援通过，同队双车同时到场未确认 |
| [经济与补车](experiments/economy.md) | 首次补车有成功记录，连续补车不稳定，专项暂缓 |
| [重建、复产与编队](experiments/production.md) | 两厂同时损失后先恢复供电再出车，缺少前置时另验 |
| [地面进攻与 V3](experiments/assault.md) | 跨基地按行程分派 V3、天启通过。常规双 V3 与超时支援能共用重工，三队并存。保留陆地目标后第三批双 V3 过桥、四辆天启接战。[指定路点](experiments/air-coordination.md#jointpush-记录)已验证首段护航，持续掩护和大图行军待验 |
| [空袭与地空协同](experiments/air.md) | 双基地错时发单后两轮同时接战，单厂共用时先后接战。苏军双炮前移后守住正面直飞一局。东侧直袭使核电厂损失 150 点生命，东岸增设五炮后守住一局。两种容差下连续绕飞均卡在首个移动步骤 |
| [护矿与反扑](experiments/mines.md) | 近旁驻军拦截、三车反扑及常规队续攻已见，远厂驰援未救下原车 |
| [桥头拦截与联防](experiments/bridge.md) | 原地留守的犀牛能连续拦截，越线后才下单的援军未赶上首次穿越。三车首单前、后越线均能改派四车持续反扑 |
| [驻防与补位](experiments/garrison.md) | 可招募的进攻队优先级 5 时，补防 9 先得车。[八车突击](experiments/garrison.md#guard8-记录)时桥头集中布防丢矿厂和核电厂。[推迟第三轮](experiments/garrison.md#guardlate-记录)时三轮各十车上桥，分守、工事和双厂反攻合测守住矿区 |
| [海军与登陆](experiments/naval.md#实测结论) | 连续造舰、绕岛、定点轰炸、船厂原址复产和攻港后切换战术均已实测。纯犀牛同艇三轮、混编四车同艇两轮有成功记录，混编另有一局第二队集结滞留 |

**第二关「海峡封锁」**　[本关验收记录](strait-blockade.md#验收记录)只包含静态检查。首次实测重点为船厂出舰、反潜、绕岛、登陆、掉电重建、三档结算与四目标判定。没有沿用第一关的实机结论。

**上轮强化生产版（`bb04b0a`）**　玩家实测基础功能、日常经济、生产、持续进攻和建筑重建正常。前几波难度、地图大小合适。矿车全灭后未见补车，无人占井。部分坦克和基洛夫滞留，反攻时部分守军不接战，后期难度停滞。胜负条件未测。此前曾实测 `Full=no` 的防空车护航队不装车。

**已归档的[三线反击 A、B、C](snow-echo/versions.md#三线反击历史对照)**　A、B 实测新坦克进攻、红色基洛夫出击、守军接战和反应堆重建。两版西岸均见首轮补车，B 另有拆矿厂后再出两辆的记录。C 的协同、攻坚、护矿与跨区反击只有静态记录。现行[富资金版](snow-echo/versions.md#ai-富资金版)需另行验收。

**机动反击版（`--large`）**　详见[复测步骤](snow-echo/versions.md#大图实机复测)。静态读回和触发时间推演无法确认引擎实际生产、卸矿和寻路。待测项目如下。

- 工程师能否占领三处油井。截矿后观察余额和实际出兵量的变化。
- 坦克、基洛夫能否离厂和接战。越线后的拦截与四处守军补员是否有效。持久战中矿车、电厂是否遭到袭击。
- 炸反应堆后能否重建、恢复供电和持续进攻。重建后仍应保留胜利进度。验证占领实验室获胜、实验室被毁判负。
- 日常经济正常尚不足以确认三档精确数值。各档分别核对苏军 2 / 4 / 8 座精炼仓、20,000 / 30,000 / 50,000 启动金和同矿 1.5 / 2 / 3 倍结算。

## 已实现（有代码，离线可验证）

| 能力 | 代码 | 检查 |
|---|---|---|
| `.map` 读写、LZO / Format80 编解码、覆盖层解包 | [ra2map/maplib.py](../ra2map/maplib.py) | `tests/test_echo.py` |
| 成品与配图一致性、实机记录版本追溯 | [发布清单](../ra2map/publication.py)、[版本记录](../ra2map/recording/identity.py) | [常用版本](../README.md#版本与输出目录)和[南湾历史版本](snow-echo.md#历史实测与对照)按成品基线和配图清单读回。[南湾长局](snow-echo/playtests.md#分区补防长局复验)已核对入口版本 |
| [玩家无队黑鹰与密集防空加采](skill/references/replay.md#黑鹰编队回放) | [机体识别](../ra2map/live_details.py)、[局部加采](../ra2map/air_tracking.py) | [区域版已有玩家无队机体和大图加采记录](snow-echo/playtests.md#玩家黑鹰与大图加采)，同批八机尚未确认 |
| 区域防守的三路补防、海湾报警与海空联防 | [配置](../missions/levels/bay_fleet.py) · [海防推演](../missions/simulation/fleet.py) · [地面协同](../missions/simulation/combined_arms.py) | [专项测试](../tests/test_bay_fleet.py) · [合测实录](snow-echo/playtests.md#海空联防版合测实录) |
| 南湾纵深防守的越线巡逻、重工排队与空地推演 | [订单](../missions/simulation/orders.py)、[队列](../missions/simulation/factories.py)、[推演结果](snow-echo/defense.md#纵深防守版) | 已区分一次拦截、直接增援和六条巡逻。实际出车、接敌和防空效果待实机验证 |
| 原版 1.006 战役存档的只读分析、对照地图、两次存档净变化 | [存档读取](../ra2map/savegame.py)、[命令](../ra2map/savecheck.py)、[使用方法](skill/references/replay.md#只读分析原版存档) | [合成样本测试](../tests/test_savegame.py)。本地 7 份存档可读，5 份开局样本的 175 辆载具与地图吻合。存档只反映保存时刻 |
| 原版 1.006 单人战役记录 AI 账目、矿车、生产与小队，压缩后离线复查 | [记录器](../ra2map/live.py)、[回放](../ra2map/live_report.py)、[使用方法](skill/references/replay.md#原版战役自动记录)、[记录器测试](../tests/test_live.py)、[生产与舰艇](../tests/test_live_production.py)、[巡逻与空袭](../tests/test_live_reports.py) | 已实测第三轮读档、矿车清零及犀牛出厂。`unload` 整局回放核对 4 个在造编号和 8 次普通矿卸货入账。其他矿槽、排队和脚本步位的动态含义仍待校准，未记录引擎决策过程 |
| 等距投影与保留半格的 PNG 渲染，支持 `--local`、`--viewport`、`--terrain-only` | [ra2map/render_minimap.py](../ra2map/render_minimap.py) | 预览输出与 [格式记录](skill/references/format-notes.md) |
| 雪原湖岸、高地、公路、矿区、树林、建筑落位 | [地形](../ra2map/terrain.py)、[落位](../ra2map/placement.py)、[海军](../ra2map/naval.py) | `test_echo.py` 地形与通路 |
| 盟军雪地关卡共享目标、波次、生产、经济、补防和拦截，统一试放、导出与只读校验 | [Campaign](../missions/core.py)、[命令](../missions/build.py)、[生成与校验](../missions/pipeline.py) | [模块组合测试](../tests/test_modules.py)，包括临时关卡的简报和命令 |
| 通用试验场共用一张河道木桥小图，支持混编、双重工、双基地、条件空袭、地空共用重工与布防对照，也保留重建、补车、占井和过桥拦截配置 | [底图](../missions/trials.py)、[配置](../missions/experiments/)和[使用说明](skill/references/editing.md#通用试验场) | [公共试验场测试](../tests/test_trials_common.py)和各主题测试检查重建节点、桥面、矿路、油井归属、计时、生产订单、守军站位、配置隔离和单一输出。实测状态见[分项结论](#已有记录与整关待验收项) |
| 海军生产、登陆、返航、重工缺位时暂停登陆和目标船厂失守后切换任务 | [海军配置](../missions/experiments/naval.py)与[订单参数](skill/references/editing.md#按战况切换订单) | [舰艇](../tests/test_trials_naval.py)、[登陆](../tests/test_trials_naval_landing.py)、[复产](../tests/test_trials_naval_recovery.py)和[攻港](../tests/test_trials_naval_coast.py)测试覆盖航路、载员容量、返航与成员招募、生产条件和触发器读回 |
| 先遣队沿指定路线出发、到位和超时后选择不同的后续订单 | [生产逻辑](../missions/mechanics/production.py)、[工厂订单校验](../missions/validators/factories.py) | 到位信号实机通过。[超时后改派双 V3](experiments/naval-coast.md#coasttimeout-记录)已实测，[按时到位对照](experiments/naval-coast.md#coastontime-记录)通过 |
| [按队放宽选敌和两轮战术分支](mission-patterns.md#选敌与两轮分支) | [协同进攻版](../missions/levels/rich_assault.py)采用[分支生成器](../missions/attack_branches.py)逐轮独立计时，`request_deadline` 关闭过期跟进 | 75 种条件组合离线通过。[单厂](experiments/assault-branches.md#branch2open-记录)和[跨基地](experiments/assault-branches.md#branch2split-记录)两轮分支均实测通过。[南湾首局](snow-echo/playtests.md#整局进攻与天启延误)两次按时到位，跟进晚。正式图超时分支和截止同帧顺序待验 |
| 驻防队可按周期增兵、定时请求一次或在原车损失后请求一次，支持到位后直接警戒 | [Garrison](../missions/mechanics/defense.py)、[原车标签](../missions/core.py)与[驻防配置对照](experiments/garrison.md#驻防订单与战后行为) | [订单校验](../missions/validators/orders.py)和[驻防](../tests/test_trials_garrison.py)、[桥头补位](../tests/test_trials_garrison_bridge.py)测试核对触发方式、原车归属、编队与脚本。实机结果见[当前实测顺序](#当前实测顺序) |
| 工厂进攻队可只下单一次或循环下单，可逐队调整选敌限制 | [Assault](../missions/mechanics/production.py) 的 `period=None` 只发首单，`only_target_house_enemy` 默认开启 | [订单校验](../missions/validators/orders.py)和[攻坚测试](../tests/test_trials_assault.py)检查单次与循环订单共存、触发器引用及选敌设置 |
| [离线检查进攻与补防](skill/references/production-checks.md#离线检查进攻与补防) | [进攻检查](../missions/attack_audit.py)核对选敌、同刻请求和重工路线，试算补防错峰和地空配对。见[六项进攻结论](mission-patterns.md#正式关卡进攻检查结论) | [排期](../tests/test_attack_audit.py)、[沿岸巡逻](../tests/test_bay_patrols.py)、[富资金](../tests/test_rich_start_audit.py)和[出击回放](../tests/test_sortie_report.py)测试覆盖循环、科技条件、混编、路线和排期。富资金版固定计时下 8 对同刻请求可降至 0 对。[飞艇和装甲每两轮重新对齐](mission-patterns.md#重工路线与地空配合)。候选仅供离线比较，未调整正式地图 |
| [补防首单与持续反扑](mission-patterns.md#补防首单与持续反扑) | `Garrison.first_at` 单独调整初次补防。[重工等待估算](../missions/factory_audit.py)比较单厂和双厂。`Assault.handoff_on_breach` 把后期袭击交给对岸反扑队 | 南湾两版不改周期也能消除已知固定同刻请求。富资金版两路独立越线及组合生成已读回。小图提前、延后越线均通过，正式图排队和持续反扑待验 |
| [实验室条件下的地空同步](mission-patterns.md#重工路线与地空配合) | [地空触发器](../missions/mechanics/coordination.py)与[读回模型](../missions/air_audit.py)共用原飞艇队 | [airclock 一局](experiments/air-coordination.md#airclock-记录)未补发旧信号，交替计时与前两轮同时接战通过。同帧先后、第三轮夹击与正式图效果未验证 |
| 试验场可写地图局部 `[General]`、本地 AI 补车触发器和启用表 | [MinerRestock](../missions/mechanics/defense.py) 和[第四轮对照](experiments/economy.md#restock) | `test_restock_changes_only_minimum_defense_rule` 检查对照条件。第三轮未补车，第四轮待实测 |
| 两关统一注册，南湾防线默认 `large`。见[常用入口](../README.md#版本与输出目录)和[南湾完整版本表](snow-echo.md#版本速查) | [missions/registry.py](../missions/registry.py) | [成品回归](../tests/test_golden.py)和[命令与导出检查](../tests/test_export.py)，含错误关卡名、结束标志、波次人数及独立试玩副本 |
| 第二关「海峡封锁」的海陆通路、母港保护、四目标、六波开局、双基地生产、海陆拦截和三档经济 | [海峡封锁配置](../missions/levels/strait_blockade.py)、[海峡封锁绘图](../missions/rendering/strait_blockade.py) | [海峡封锁校验](../missions/validators/strait_blockade.py) 和 [test_mission02.py](../tests/test_mission02.py)，含 20 波扩容和航道阻塞 |
| 全部已注册大图版本的成品字节数和 SHA-256 回归 | [tests/test_golden.py](../tests/test_golden.py) | 每次 `unittest discover` |
| 读回南湾开局波次与路线，检查反应堆被毁后保留订单及胜负判定 | [grand_bay.py](../missions/levels/grand_bay.py)、[南湾校验](../missions/validators/grand_bay.py) | `test_echo.py` 与 `test_triggers.py`，含 10、11、20 波扩容测试 |
| 南湾富资金版四家协防已导出。764 座工事含 60 门巨炮、98 座光棱塔与 362 座防空，新增 143 个陆上常驻单位、42 艘神盾与 80 辆预备车 | [布防](../missions/levels/bay_defenses.py)、[单车单机](../missions/defense_audit.py)、[集群攻坚推演](snow-echo/air.md#集群攻坚推演) | [防区测试](../tests/test_bay_defense.py)检查两层警戒、驻守、供电、单车单机、投弹格、拆一至三门炮与逐家停电。`test_combat_audit.py` 对照试验场单机、三路集群和拆防战损。大图舰艇选敌、首击、密集炮击性能、拦截和重建待验 |
| [东岸连续突入](snow-echo/air.md#东岸连续突入与舰位对照)与[电力和订单](snow-echo/economy.md#电力与出兵压力)已离线推演 | [逐轮保留战损](../missions/breach_audit.py)、[比较舰位](../missions/screen_audit.py)、[回归测试](../tests/test_breach_audit.py) | 现版东岸失去两艘关键舰后，8 机单轮可拆候选最多 5 门。调两艘的候选通过两组航线的四舰任失两艘对照，未写入地图。地面先拆防空车仍可打开缺口。对舰投弹、舰位保持、补防和排队待实机 |
| 三档经济配置与目标值静态核对，实际结算待测 | [三档经济标准](challenge-comparison.md#后续关卡的经济标准) | `verify_economy` 和 `test_damaged_economy` 检查转交、一次性收益和精炼加成 |
| 南湾默认版有十组地面订单和一组北岭条件空袭。反应堆损毁后订单继续，后期增加袭矿和袭电 | [missions/mechanics/production.py](../missions/mechanics/production.py) | [生产校验](../missions/validators/factories.py) 的 `verify_factories`、`test_triggers.py` |
| 四处定时增防（动作 4，`Max=1` 未能阻止[试验场重复出车](experiments/garrison-bridge.md#bridgepost)） | [missions/mechanics/production.py](../missions/mechanics/production.py) | [生产校验](../missions/validators/factories.py) 的 `verify_factories`、`test_triggers.py` |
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
| 无限循环中每轮按先遣队进度重新选择战术 | [后期换目标](mission-patterns.md#后期换目标) | [两轮离线方案](mission-patterns.md#选敌与两轮分支)展开为独立的一次性命令。无限复用信号仍需避免旧队迟到误触下一轮 |
| 结盟、敌对、整方接管、空降与超时空增援 | [AI 支援](mission-patterns.md#ai-支援)、[特色攻击](mission-patterns.md#特色攻击) | 仅友军增援已实现，其余未生成 |
| 分阶段开放地图与自定义游戏内提示 | [和平使命案例](mission-patterns.md#分阶段开放地图)、[侦察与提示](mission-patterns.md#侦察与提示) | 已能调查外部样本，尚无分阶段范围生成、倒计时标题和 CSF 打包 |

## 文档索引

- 设计规则与验收标准：[design-principles.md](design-principles.md)
- 关卡玩法与复测项：[雪原回声](snow-echo.md)、[海峡封锁](strait-blockade.md)
- 新关从零创建流程：[new-mission.md](new-mission.md)
- 任务包对照与统计：[challenge-comparison.md](challenge-comparison.md)、[conquest-comparison.md](conquest-comparison.md)
- 按玩法查机制案例：[mission-patterns.md](mission-patterns.md)
- 资料入库与临时分析管理：[artifact-policy.md](artifact-policy.md)

### 第一关专题

[版本沿革](snow-echo/versions.md) · [防区与补防](snow-echo/defense.md) · [进攻与协同](snow-echo/assault.md) · [空袭与防空](snow-echo/air.md) · [海湾与内湖](snow-echo/naval.md) · [经济与复产](snow-echo/economy.md) · [大图实测记录](snow-echo/playtests.md)

### 试验场专题

[配置总表](experiments/README.md) · [经济](experiments/economy.md) · [生产](experiments/production.md) · [护矿](experiments/mines.md) · [过桥](experiments/bridge.md)

[地面进攻](experiments/assault.md) · [驻防](experiments/garrison.md) · [空袭](experiments/air.md) · [海军](experiments/naval.md)

[运输、登陆与返航](experiments/naval-landing.md) · [船厂损失与复产](experiments/naval-recovery.md) · [攻港、分兵与到位信号](experiments/naval-coast.md)

[基洛夫出击与循环](experiments/air-kirov.md) · [地空协同与时钟](experiments/air-coordination.md) · [桥头补位与攻防分队](experiments/garrison-bridge.md) · [两轮先遣与攻坚分支](experiments/assault-branches.md)

### 操作与资料

[项目 Skill](skill/SKILL.md) · [改图手册](skill/references/editing.md) · [记录与回放](skill/references/replay.md) · [生产检查](skill/references/production-checks.md) · [格式记录](skill/references/format-notes.md) · [历次验证摘要](validation-history.md)
