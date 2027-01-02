# 功能状态与路线

本页只回答一件事：某项能力是**代码里已经有并通过静态检查**，还是**文档里只有设计**，还是**已经生成但需要进游戏确认**。改代码或写新文档时同步更新此表。文档里出现“建议”“目标”“草案”字样，一律按“未实现”读。

当前以原版红警 2 1.006 单人战役为目标，用 `.map` 触发器、小队脚本和原生生产控制 AI。[战役记录器](skill/references/editing.md#原版战役自动记录)只读观察。OpenRA-RL 和 Ollama 仅在选型时讨论过，项目未接入或实测。

[当前实测顺序](#当前实测顺序) · [配置与历史证据](experiments/README.md) · [整关验收](#已有记录与整关待验收项) · [文档索引](#文档索引)

## 实机结果与待验证项

### 当前开发优先级

用户希望长局中 AI 保持进攻。后续大图默认给每家 AI 200,000 基础启动金，保留正常采矿和原生补车。[南湾两版的长局资金](snow-echo.md#长局资金)已从每家 50,000 提至 200,000。旧版北岭末帧仅余 6,209，三座重工仍在生产。按家看余额、产量和抵达量，避免用总余额判断个别基地能否持续出击。

| 优先级 | 工作 |
|---|---|
| P0 | AI 主动防守和战术反击。进攻与补防分别下单，保留各自队员。北桥头旧局补防 9 从进攻 5 调走一辆，只作为[转队对照](experiments/garrison.md#bridgepriority-记录)。玩家自行布防 |
| P1 | 地空协同、攻坚，以及断电、重建和复产的组合验证。双基地地空协同两轮接战，双 V3 放宽选敌后清除四座工事，启用限制时未接战。核电厂与重工同时损失后先恢复供电，再重建重工并连续出车，试验场合测一局通过 |
| P2 | 海军、登陆和特色进攻方式 |
| 暂缓 | 连续补造矿车。保留已有配置和记录，不安排专项复测，不阻塞大图开发和验收 |

只有实机确认采用富资金方案的 AI 在矿车损失后仍因资金过早耗尽而无法维持预期攻势，才重新评估补车优先级。若余额充足，先查订单、工厂、供电、集结和行军。

### 当前实测顺序

**下一局为[中路前沿八机直袭](snow-echo.md#前沿防空加强)**（`rich-defense`，`30e56bf7e25e`）。不改地图内容，简报金圈标出中路前沿左炮。新开原版盟军中等难度战役，正常布防，再建一座机场。敌方电力、防空和舰艇完整时，选八架满弹黑鹰直飞同一门巨炮，只打一轮。返航或全灭后约 10 秒结束。若报错、战败或持续卡顿可提前停。

**[南湾长局复验](snow-echo.md#分区补防长局复验)** 末帧 167377，排除开场空档和玩家确认的暂停后，平均每秒推进 62.47 游戏帧，补防步兵持续移动滞留峰值 0，同一路线巡逻峰值 1。未复现旧局降速或崩溃。两辆法国矿车后来长时间不动，未经过旧维修厂占地，持续采矿和原崩溃条件留待正常对局顺带观察。

**[试验场 guardlimit 记录](experiments/garrison.md#guardlimit-记录)**（`eaa4ef938697`）。三队步兵分岗，未见持续移动滞留。三轮袭矿只派一支三车巡逻，前两支六车进攻队均已过桥。两辆原哨车存活，未触发阵亡补位。第三支进攻队出现时盟军仅剩船厂，未观察到第三队满编。小图结果不能判定大图卡顿已消除。

| 本局要回答的问题 | 判断方式 | 何时需要追加对照 |
|---|---|---|
| 满电时八架黑鹰能否打伤中路前沿巨炮 | 先不动防空，同批攻击中路巨炮 UV (78,97)。核对目标血量、供电、舰车与固定防空战损，观察流畅性 | 同局核对玩家无队黑鹰的编号、航迹和附近防空指向。缺读时不推断间距、转火或命中数 |
| 间谍先越线后，装甲主力能否安全停车维修 | 对照[西岸突破路线](snow-echo.md#西岸路线对照)，分别看巡逻订单、车辆到场、巨炮锁定和抢修期间掉血 | 如未接敌，先按炮位存活、工厂生产和行军路线定位 |
| 进攻和补防能否各自补齐 | 追踪新造车首次归队、从进攻队转出、补防到岗和五车队抵近南岸的时间 | 若缺少两队同时集结的样本，再用[北桥头对照](experiments/garrison.md#攻防分队对照) |
| 每家 20 万能否维持长局压力 | 分家核对余额、供电、工厂在造编号和实际出击间隔 | 资金充足、重工空闲仍缺车时，才对照 28 辆开局驻军的招募设置 |
| 西岸拆除建筑后能否继续交战 | [初版已通过一局](snow-echo.md#西岸交战与中断复验)，两楼消失后推进 2430 帧 | 如再次中断，再查当局地图和对象变化 |

同一局能回答的问题合并复核。已有的[八机防守记录](experiments/air.md#八机防空对照)只适用于对应试验场航线。分批空袭暂不单独排期。

**南湾大图进攻**　对齐至第 120076 帧，[纵深初版](snow-echo.md#发兵和实际伤害)有 35 支五车队抵近，[分区版](snow-echo.md#分区补防长局复验)有 36 支。分区版最后一次观测到玩家建筑掉血后仍有 9 支五车队和 2 支飞艇队首次抵近。687 个在队车辆和飞艇编号中未见相邻采样直接转队。补防 4 支战损预备队中 2 支见成员，另 2 支与当地重工被拆的时段重合。保留攻坚实效和[驻军独立对照](snow-echo.md#在队成员和新车分配)。

本阶段在[通用试验场](skill/references/editing.md#通用试验场)优先实测完整流程，按日志分项判定。成功就推进，失败时针对最早异常做对照，修复后复验完整流程。海峡封锁暂缓试玩，保留下方的整关验收清单。表中未注明现有配置的项目均为后续试验计划。

**当前进度**　[分区版实测](snow-echo.md#分区补防长局复验)三座核电厂及对应触发器均已消失，末帧实验室仍归敌方。整关胜负待验。四家资金均有结余，北岭、法国和东岸后期分别出现电力不足。

**[西岸光棱车队突破](snow-echo.md#西岸交战与中断复验)**　旧局由间谍先触发西岸警报，纵深初版由光棱先触发。五门能覆盖抢修点的巨炮在车队抵达前均已消失，首批循环巡逻晚于主力转移到场。间谍先过西线的对照仍缺样本。

**[南湾整关攻防审查](snow-echo.md#整关攻防审查)**　[首轮工厂出击与补防](snow-echo.md#首轮工厂出击与补防)中，两岸第一批新造的 12 辆犀牛最终全归补防。下一批中两支五车队与北岭四辆磁能坦克均抵近玩家入口。[西岸双厂损失与跨区反扑](snow-echo.md#西岸双厂损失与跨区反扑)中，西岸两厂原址重建并复产，东岸四辆反扑车抵近入口。[整局复核](snow-echo.md#整局进攻与天启延误)另见东岸四次锁定电厂，各自观察窗内均未见目标掉血。截矿的即时收益和最终夺取实验室仍待核对。

**可选对照**　[两批黑鹰接力突袭](experiments/air.md#airsplit) `airsplit` 已准备，未实测。保留配置，暂不排期。若南湾具体防区的布防取舍取决于分批进场时的拦截表现，再考虑此项。东岸十炮一局的结果只适用于该次航线和编队。

**密集八机防守通过一局**　[东岸十炮与神盾](experiments/air.md#airten-记录)下核电厂、十二座防空炮、神盾全程满血。八架全部通过两处测量截面。机群最后一次可见时距目标中心约 7.81 格，离场后未出现延迟伤害。

**东岸五炮减伤**　[神盾加五炮](experiments/air.md#airlayer-记录)后核电厂损伤从 750 降至 450，八机仍都通过两个截面。五炮首次集中指向一架时八架同时掉血，电厂在小队消失后才受损。已延长离场后加采。

**八机追踪通过，首击未拦住**　[八架黑鹰与神盾](experiments/air.md#airgroup-记录)两处截面都读到八架，过线时窗重叠。五架转入返回步骤后核电厂从 1000 降至 250。神盾保持原位，未读到其目标引用，无法判断换靶速度。

**地面进攻主线**　[南湾协同进攻版](snow-echo.md#协同进攻版) `rich-assault` 已单独导出并读回，保留原富资金版。两轮分支、地空排期、跨区持续反扑和补防首单错峰已组合。首次整关实测采用每家 5 万版。[单岸反攻与拆厂重建](snow-echo.md#单岸反攻与重工重建)已离线对照。提前越线的即时反扑和最早 2640 的续攻分开判定，拆厂减压幅度取决于补防占用和重建耗时。[西岸护航与 V3 突破](experiments/assault.md#branch2escort)保留为可选对照，只有大图也出现同侧拦截、V3 连续损失时再查。

**后续选敌和过桥通过**　[保留建造厂](experiments/assault.md#branch2hold-记录)后，第三批常规双 V3 和四辆天启都满编并过桥。后三队双 V3 均被右侧灰熊拦截，目标电厂未见掉血。天启从另一侧抵岸，首车抵岸比最后一辆 V3 消失晚 519 帧，先锁定建造厂再转火重工。四辆 AI 矿车均未上桥。

**桥头布防对照**　[两轮分支按预期生产](experiments/assault.md#branch2guard-记录)。前六辆 V3 全损后，第三批常规 V3 在盟军只剩船厂时仍造出两辆。上局第三批空编不能仅归因于陆地目标消失。最后一辆灰熊在第 20710 帧消失，早于首辆天启出厂。两辆新 V3 和四辆天启均未见选敌或上桥。四辆 AI 矿车均未过桥。

**常规攻坚与超时支援合测**　[首轮掩护和同厂续发通过](experiments/assault.md#branch2siege-记录)。双 V3 在磁能坦克上桥前已摧毁一座碉堡。两批常规队和一批超时支援共六辆新车同时在场。第 18216 帧盟军只剩船厂，之后四辆天启出厂未上桥，第三批常规 V3 有请求、无新车。陆地目标消失与旧车闲置重合，原因待区分。

**跨基地分支通过**　[两轮先遣跨基地支援](experiments/assault.md#branch2split-记录)首轮超时橙方出双 V3，次轮按时红方出四辆天启。未见重复或过期队伍。同轮支援开工已晚，首轮 V3 与次轮磁能坦克先后共同锁定兵营、电厂。四辆 AI 矿车至第 29134 帧未过桥。

**首单前越线通过**　[提前越线](experiments/bridge.md#flankearly-记录)第 441 帧已见橙方四车队，原三车首单和循环均未启动。续发按第 900 帧起算，6300 到期，6320 已见新队和新车在造。两批共八辆均上桥，电厂无损。两种越线顺序均已覆盖。

**首单后越线通过**　[持续反扑](experiments/bridge.md#flankrelay-记录)三车袭矿未续发。四批共 16 辆犀牛均上桥，第三、四批摧毁全部电厂，第五批开工。接报后才生产的步兵没挡住首次穿越。[扩矿后双基地四辆矿车](experiments/economy.md#北岸矿量与矿车过桥)至第 31981 帧均未上桥。

**两轮进攻分支通过**　[首局](experiments/assault.md#branch2-记录)第二队一直空编。[首队选敌对照](experiments/assault.md#branch2open-记录)八辆磁能坦克均上桥，首轮超时派双 V3，第二轮按时派四辆天启，未见额外分支或过期犀牛。两轮跟进开工时各自先遣已全损。该局同时启用[北岸扩矿底图](experiments/economy.md#北岸矿量与矿车过桥)，两辆矿车至第 28005 帧均未过桥。

**最近进攻实测**　[晚建实验室后的地空配合](experiments/air.md#airclock-记录) 跳过旧信号，按预期交替计时。前两轮飞艇与犀牛同时接战。第三轮飞艇满编时盟军只剩船厂，未见新坦克队。无需重复晚建或固定时点夹击。

**最近实测**　P0 [东岸增设五炮](experiments/air.md#aircoast-记录)守住单架黑鹰直袭一局。沿用[矿区双炮局](experiments/air.md#aireast-记录)的海面入场点和攻击指令，核电厂损失从 150 降至 0。第 947 帧东岸五炮均锁定，黑鹰最后一次记录剩 74 点生命。原矿区双炮全程未锁定。

**南湾联合布防候选**　[舰艇、防空车和固定防空炮联合对照](snow-echo.md#舰艇防空车和固定防空炮联合对照)已在临时目录验证，含四组补防首单错开。[同时进场复核](snow-echo.md#八机同时进场复核)显示完整候选仍有三门炮存在风险。未计范围伤害，正式版未改。

**防空专项进度**　已完成东侧单机直袭和八机同时进场对照。南岸起飞后[连续绕飞](experiments/air.md#airnear-记录)仍卡在首个路点，[南湾正式图](snow-echo.md#单车与单机突入推演)的航线与防空效果仍待实测。

**上轮地面防守**　[主力南下后再袭矿](experiments/garrison.md#guardlate-记录)守住一局。三轮各十辆均上桥并损失，七辆驻守犀牛全部存活，两矿车和矿厂全程满血。第二队集结中的一辆也参与拦截，未转队，随后六辆全部抵达南岸。单桥地面防守暂不增兵。暂缓[南湾富资金版首轮验收](snow-echo.md#ai-富资金版)、海峡封锁整关试玩和连续补车专项。

**上轮海军试验**　P2 [混编连续登陆到位距离对照](experiments/naval.md#landv3near-记录)一局通过。同一艘艇两次满载，八辆新车全部在南岸归队。两批 V3 同时攻击，首批没有被调回。[上局](experiments/naval.md#landv3loop-记录)第二队集结停滞，两局站位不同。`CloseEnough=3` 仅在试验场对照，未推广到大图。

[按设计问题查 37 局实测](experiments/naval.md#实测结论) · [按配置查复测步骤](experiments/README.md#海军与登陆)。[时限对照](experiments/naval.md#航行时限对照)已验证航程同为 648 帧时，300 帧时限只派双 V3，900 帧时限只派登陆队。

**上轮复产合测**　P1 [断电与重工复产](experiments/production.md#powercombo) `powercombo` 合测一局通过。两厂损失后先恢复供电，再原址重建重工。断电期间出现的空编小队接到了新厂首车，随后两次请求也各有一辆新车上桥接战。

**上轮攻坚对照**　P1 [双 V3 选敌对照](experiments/assault.md#v3strict) `v3strict` 启用 `OnlyTargetHouseEnemy=yes` 后，重工造齐两车，两车驶出厂门后留在厂旁警戒，至第 11635 帧未见选敌或工事受损。对照组 [`v3pair`](experiments/assault.md#v3pair) 用 `no`，两车依次击毁四座工事。

**正式图已导出，实机待验。** [南湾富资金版](../missions/levels/rich_start.py)及其三个衍生版本的 `West siege`、`East siege` 和[海峡封锁](../missions/levels/strait_blockade.py)的 `Siege` 均用 `OnlyTargetHouseEnemy=no`。三队均为 `2,V3`、`0,7 → 0,1`。海峡封锁的 `Cut power` 仍用 `yes`。独立试玩副本与第二关正本一致，见[成品基线](../tests/test_golden.py)。循环、长距离行军和多基地接战另验。

**可选对照（未实现）**　若需查明护矿队能否从集结中的常规队调走多辆车，再单独把袭矿计时推迟到 150。先确认矿车受击时常规队已有几辆，再核对转队、重工补车、驻军留守和常规进攻恢复情况。

**适用范围**　[犀牛](experiments/assault.md#rhino4open)、[基洛夫](experiments/air.md#kirovdirect)和[双 V3](experiments/assault.md#v3strict)放宽选敌后的出击结果来自试验场。南湾的常规犀牛队 `West armor`、`East armor` 与北岭空袭 `North air` 在 `large`、`rich-start` 中用 `OnlyTargetHouseEnemy=yes`，在 `rich-assault`、`rich-sortie`、`rich-defense` 中用 `no`。小图单厂共用时先后接战，双基地错时下单时观察到同时接战。大图行军距离、出厂速度和长期防守另验。

### 已有记录与整关待验收项

**通用试验场**　[复测方法](skill/references/editing.md#通用试验场) · [单重工五轮实测索引](experiments/production.md#单重工五轮实测索引)

详细对照、复现步骤、历史失败和日志标识均在[试验索引](experiments/README.md)。下表只列各方向当前结论。

| 方向 | 试验场结论与待验范围 |
|---|---|
| [基础与过桥](experiments/README.md#intercept) | 分批过桥警报与两次增援通过，同队双车同时到场未确认 |
| [经济与补车](experiments/economy.md) | 首次补车有成功记录，连续补车不稳定，专项暂缓 |
| [重建、复产与编队](experiments/production.md) | 两厂同时损失后先恢复供电再出车，缺少前置时另验 |
| [地面进攻与 V3](experiments/assault.md) | 跨基地按行程分派 V3、天启通过。常规双 V3 与超时支援能共用重工，三队并存。保留陆地目标后第三批双 V3 过桥、四辆天启接战。后续 V3 的护航和大图长距离进攻待验 |
| [空袭与地空协同](experiments/air.md) | 双基地错时发单后两轮同时接战，单厂共用时先后接战。苏军双炮前移后守住正面直飞一局。东侧直袭使核电厂损失 150 点生命，东岸增设五炮后守住一局。两种容差下连续绕飞均卡在首个移动步骤 |
| [护矿与反扑](experiments/mines.md) | 近旁驻军拦截、三车反扑及常规队续攻已见，远厂驰援未救下原车 |
| [桥头拦截与联防](experiments/bridge.md) | 原地留守的犀牛能连续拦截，越线后才下单的援军未赶上首次穿越。三车首单前、后越线均能改派四车持续反扑 |
| [驻防与补位](experiments/garrison.md) | 可招募的进攻队优先级 5 时，补防 9 先得车。[八车突击](experiments/garrison.md#guard8-记录)时桥头集中布防丢矿厂和核电厂。[推迟第三轮](experiments/garrison.md#guardlate-记录)时三轮各十车上桥，分守、工事和双厂反攻合测守住矿区 |
| [海军与登陆](experiments/naval.md#实测结论) | 连续造舰、绕岛、定点轰炸、船厂原址复产和攻港后切换战术均已实测。纯犀牛同艇三轮、混编四车同艇两轮有成功记录，混编另有一局第二队集结滞留 |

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
| 成品与配图一致性、实机记录版本追溯 | [发布清单](../ra2map/publication.py)、[版本记录](../ra2map/recording/identity.py) | 6 个正式版本和当前试验场读回通过。[南湾长局](snow-echo.md#分区补防长局复验)已核对入口版本 |
| [玩家无队黑鹰与密集防空加采](skill/references/editing.md#黑鹰编队回放) | [机体识别](../ra2map/live_details.py)、[局部加采](../ra2map/air_tracking.py) | 合成样本及旧脚本日志回放通过，手动八机与大图加采待实机验证 |
| 南湾纵深防守的越线巡逻、重工排队与空地推演 | [订单](../missions/simulation/orders.py)、[队列](../missions/simulation/factories.py)、[推演结果](snow-echo.md#纵深防守版) | 已区分一次拦截、直接增援和六条巡逻。实际出车、接敌和防空效果待实机验证 |
| 原版 1.006 战役存档的只读分析、对照地图、两次存档净变化 | [存档读取](../ra2map/savegame.py)、[命令](../ra2map/savecheck.py)、[使用方法](skill/references/editing.md#只读分析原版存档) | [合成样本测试](../tests/test_savegame.py)。本地 7 份存档可读，5 份开局样本的 175 辆载具与地图吻合。存档只反映保存时刻 |
| 原版 1.006 单人战役记录 AI 账目、矿车、生产与小队，压缩后离线复查 | [记录器](../ra2map/live.py)、[回放](../ra2map/live_report.py)、[使用方法](skill/references/editing.md#原版战役自动记录)、[合成测试](../tests/test_live.py) | 已实测第三轮读档、矿车清零及犀牛出厂。`unload` 整局回放核对 4 个在造编号和 8 次普通矿卸货入账。其他矿槽、排队和脚本步位的动态含义仍待校准，未记录引擎决策过程 |
| 等距投影与保留半格的 PNG 渲染，支持 `--local`、`--viewport`、`--terrain-only` | [ra2map/render_minimap.py](../ra2map/render_minimap.py) | 预览输出与 [格式记录](skill/references/format-notes.md) |
| 雪原湖岸、高地、公路、矿区、树林、建筑落位 | [地形](../ra2map/terrain.py)、[落位](../ra2map/placement.py)、[海军](../ra2map/naval.py) | `test_echo.py` 地形与通路 |
| 盟军雪地关卡共享目标、波次、生产、经济、补防和拦截，统一试放、导出与只读校验 | [Campaign](../missions/core.py)、[命令](../missions/build.py)、[生成与校验](../missions/pipeline.py) | [模块组合测试](../tests/test_modules.py)，包括临时关卡的简报和命令 |
| 通用试验场共用一张河道木桥小图，支持混编、双重工、双基地、条件空袭、地空共用重工与布防对照，也保留重建、补车、占井和过桥拦截配置 | [底图](../missions/trials.py)、[配置](../missions/experiments/)和[使用说明](skill/references/editing.md#通用试验场) | [公共试验场测试](../tests/test_trials_common.py)和各主题测试检查重建节点、桥面、矿路、油井归属、计时、生产订单、守军站位、配置隔离和单一输出。实测状态见[分项结论](#已有记录与整关待验收项) |
| 海军生产、登陆、返航、重工缺位时暂停登陆和目标船厂失守后切换任务 | [海军配置](../missions/experiments/naval.py)与[订单参数](skill/references/editing.md#按战况切换订单) | [海军试验场测试](../tests/test_trials_naval.py)覆盖航路、载员容量、返航与成员招募、生产条件和触发器读回 |
| 先遣队沿指定路线出发、到位和超时后选择不同的后续订单 | [生产逻辑](../missions/mechanics/production.py)、[工厂订单校验](../missions/validators/factories.py) | 到位信号实机通过。[超时后改派双 V3](experiments/naval.md#coasttimeout-记录)已实测，[按时到位对照](experiments/naval.md#coastontime-记录)通过 |
| [按队放宽选敌和两轮战术分支](mission-patterns.md#选敌与两轮分支) | [协同进攻版](../missions/levels/rich_assault.py)采用[分支生成器](../missions/attack_branches.py)逐轮独立计时，`request_deadline` 关闭过期跟进 | 75 种条件组合离线通过。[单厂](experiments/assault.md#branch2open-记录)和[跨基地](experiments/assault.md#branch2split-记录)两轮分支均实测通过。[南湾首局](snow-echo.md#整局进攻与天启延误)两次按时到位，跟进晚。正式图超时分支和截止同帧顺序待验 |
| 驻防队可按周期增兵、定时请求一次或在原车损失后请求一次，支持到位后直接警戒 | [Garrison](../missions/mechanics/defense.py)、[原车标签](../missions/core.py)与[驻防配置对照](experiments/garrison.md#驻防订单与战后行为) | [订单校验](../missions/validators/orders.py)和[驻防测试](../tests/test_trials_garrison.py)核对触发方式、原车归属、编队与脚本。实机结果见[当前实测顺序](#当前实测顺序) |
| 工厂进攻队可只下单一次或循环下单，可逐队调整选敌限制 | [Assault](../missions/mechanics/production.py) 的 `period=None` 只发首单，`only_target_house_enemy` 默认开启 | [订单校验](../missions/validators/orders.py)和[攻坚测试](../tests/test_trials_assault.py)检查单次与循环订单共存、触发器引用及选敌设置 |
| [离线检查进攻与补防](skill/references/editing.md#离线检查进攻与补防) | [进攻检查](../missions/attack_audit.py)核对选敌、同刻请求和重工路线，试算补防错峰和地空配对。见[六项进攻结论](mission-patterns.md#正式关卡进攻检查结论) | [回归测试](../tests/test_attack_audit.py)覆盖循环、科技条件、混编、路线和排期。富资金版固定计时下 8 对同刻请求可降至 0 对。[飞艇和装甲每两轮重新对齐](mission-patterns.md#重工路线与地空配合)。候选仅供离线比较，未调整正式地图 |
| [补防首单与持续反扑](mission-patterns.md#补防首单与持续反扑) | `Garrison.first_at` 单独调整初次补防。[重工等待估算](../missions/factory_audit.py)比较单厂和双厂。`Assault.handoff_on_breach` 把后期袭击交给对岸反扑队 | 南湾两版不改周期也能消除已知固定同刻请求。富资金版两路独立越线及组合生成已读回。小图提前、延后越线均通过，正式图排队和持续反扑待验 |
| [实验室条件下的地空同步](mission-patterns.md#重工路线与地空配合) | [地空触发器](../missions/mechanics/coordination.py)与[读回模型](../missions/air_audit.py)共用原飞艇队 | [airclock 一局](experiments/air.md#airclock-记录)未补发旧信号，交替计时与前两轮同时接战通过。同帧先后、第三轮夹击与正式图效果未验证 |
| 试验场可写地图局部 `[General]`、本地 AI 补车触发器和启用表 | [MinerRestock](../missions/mechanics/defense.py) 和[第四轮对照](experiments/economy.md#restock) | `test_restock_changes_only_minimum_defense_rule` 检查对照条件。第三轮未补车，第四轮待实测 |
| 两关六个版本统一注册。南湾防线含 `large`（默认）、`rich-start`、`rich-assault`、`rich-sortie`、`rich-defense`。海峡封锁为第二关 | [missions/registry.py](../missions/registry.py) | [成品回归](../tests/test_golden.py)和[命令与导出检查](../tests/test_export.py)，含错误关卡名、结束标志、波次人数及独立试玩副本 |
| 第二关「海峡封锁」的海陆通路、母港保护、四目标、六波开局、双基地生产、海陆拦截和三档经济 | [海峡封锁配置](../missions/levels/strait_blockade.py)、[海峡封锁绘图](../missions/rendering/strait_blockade.py) | [海峡封锁校验](../missions/validators/strait_blockade.py) 和 [test_mission02.py](../tests/test_mission02.py)，含 20 波扩容和航道阻塞 |
| 全部已注册大图版本的成品字节数和 SHA-256 回归 | [tests/test_golden.py](../tests/test_golden.py) | 每次 `unittest discover` |
| 读回南湾开局波次与路线，检查反应堆被毁后保留订单及胜负判定 | [grand_bay.py](../missions/levels/grand_bay.py)、[南湾校验](../missions/validators/grand_bay.py) | `test_echo.py` 与 `test_triggers.py`，含 10、11、20 波扩容测试 |
| 南湾富资金版四家协防已导出。764 座工事含 60 门巨炮、98 座光棱塔与 362 座防空，新增 143 个陆上常驻单位、42 艘神盾与 80 辆预备车 | [布防](../missions/levels/bay_defenses.py)、[单车单机](../missions/defense_audit.py)、[集群攻坚推演](snow-echo.md#集群攻坚推演) | `test_echo.py` 检查两层警戒、驻守、供电、单车单机、投弹格、拆一至三门炮与逐家停电。`test_combat_audit.py` 对照试验场单机、三路集群和拆防战损。大图舰艇选敌、首击、密集炮击性能、拦截和重建待验 |
| [东岸连续突入](snow-echo.md#东岸连续突入与舰位对照)与[电力和订单](snow-echo.md#电力与出兵压力)已离线推演 | [逐轮保留战损](../missions/breach_audit.py)、[比较舰位](../missions/screen_audit.py)、[回归测试](../tests/test_breach_audit.py) | 现版东岸失去两艘关键舰后，8 机单轮可拆候选最多 5 门。调两艘的候选通过两组航线的四舰任失两艘对照，未写入地图。地面先拆防空车仍可打开缺口。对舰投弹、舰位保持、补防和排队待实机 |
| 三档经济配置与目标值静态核对，实际结算待测 | [三档经济标准](challenge-comparison.md#后续关卡的经济标准) | `verify_economy` 和 `test_damaged_economy` 检查转交、一次性收益和精炼加成 |
| 南湾默认版有十组地面订单和一组北岭条件空袭。反应堆损毁后订单继续，后期增加袭矿和袭电 | [missions/mechanics/production.py](../missions/mechanics/production.py) | [生产校验](../missions/validators/factories.py) 的 `verify_factories`、`test_triggers.py` |
| 四处定时增防（动作 4，`Max=1` 未能阻止[试验场重复出车](experiments/garrison.md#bridgepost)） | [missions/mechanics/production.py](../missions/mechanics/production.py) | [生产校验](../missions/validators/factories.py) 的 `verify_factories`、`test_triggers.py` |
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
