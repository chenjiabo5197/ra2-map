# 生产、经济与补防检查

[改图手册](editing.md) · [订单配置](editing.md#持续生产与补防) · [实机回放](replay.md) · [设计准则](../../design-principles.md)

先核对触发条件、订单和工厂前置，再查供电、资金与行军。推演只说明给定条件下的排期，实战是否出车、到达和接敌要从同一局记录确认。

[离线检查进攻与补防](#离线检查进攻与补防) · [核电厂和矿车的判断依据](#核电厂和矿车的判断依据) · [排查滞留、占井与补车](#排查滞留占井与补车) · [三档经济与测试](#三档经济与测试)

## 离线检查进攻与补防

[进攻检查](../../../missions/attack_audit.py)默认在临时目录生成并读回所有正式版本。加 `--published` 时按当前源码校验已有成品，版本不符会报出关卡名。任何模式都不发布、不换图、不启动或停止记录。

~~~powershell
python -m missions.attack_audit
python -m missions.attack_audit 1 --variant rich-start --published
python -m missions.attack_audit 1 --variant rich-start --stagger 30
python -m missions.attack_audit 1 --variant rich-start --stagger 30 --lab-at 600
python -m missions.attack_audit --published --routes
python -m missions.attack_audit 1 --variant rich-start --lab-at 600 --lead 140
python -m missions.attack_audit 1 --variant rich-start --lab-at 2000 --until 4300
python -m missions.attack_audit --published --open-targets --stagger 30
python -m missions.attack_audit 1 --variant rich-start --open-targets --stagger 30 --branch-timeout 240
python -m missions.attack_audit --published --shift-first 30 --until 4300
python -m missions.attack_audit --published --lab-at 600 --sync-air 140 --until 4300
python -m missions.attack_audit 1 --variant rich-start --open-targets --shift-first 30 --until 4300 --lab-at 600 --sync-air 140 --branch-timeout 240 --react-at 3000
python -m missions.attack_audit 1 --variant rich-assault --published --lab-at 600 --trips 180 130 --until 4300 --queue
python -m missions.attack_audit 1 --variant rich-sortie --published --lab-at 403 --trips 113 119 --react-at 2289 --react-line 14 --until 5000 --queue
python -m missions.attack_audit 1 --variant rich-assault --published --lab-at 600 --trips 130 180 --react-at 3000 --until 4300
python -m missions.attack_audit 1 --variant rich-assault --published --react-at 1200 --react-line 14 --queue --until 2000
python -m missions.attack_audit 1 --variant rich-assault --published --lab-at 600 --trips 180 130 --react-at 3000 --react-line 14 --loss-at 3360 --restore-at 4080 --until 12900
~~~

**已导出的[协同进攻版](../../snow-echo/versions.md#协同进攻版)。** `--trips` 后面是两轮从出发到路点 11 的假设行军时长，单位同事件 13。按双厂同型成对样本推算北岭的队列，磁能和飞艇仍串行。造齐后向上取整再加 6，估算出发时刻。第一轮实际选中的跟进请求也参与第二轮排队。行程等于时限或跟进恰逢截止时不推断先后。不传行程则不把四个候选跟进排入已知请求。`--react-at` 假设同刻越过两条外线，越线优先，原订单和接替订单分开列。即时反扑与拦截计入工厂队列，单列为支援。`--queue` 用同一份已排请求比较产能。要让单厂排队反馈到第二轮出发，用 `resolve_trips(...,dual=False)`。临时改动命令仍以原版为基准。

- **[北岭三厂](../../snow-echo/economy.md#北岭三厂工时)。** 协同进攻版和驻军独立版同时指定 `--trips`、`--queue`、`--until` 时，另按旧局同型三辆一批的最长工时重新推算两轮出发、跟进与北岭各队首单出厂。表内用帧，事件计时乘 15。西岸超时双 V3 仍由西岸负责。出厂后招募、延迟开工和转队另查回放。

- **[单岸反攻和重建](../../snow-echo/assault.md#单岸反攻与重工重建)。** 协同进攻版中给 `--react-at` 加 `--react-line 14` 只过西岸，`15` 只过东岸。配合 `--queue --until` 查看当地拦截、对岸即时反扑和首次续攻各自的请求、开工、造齐。只计到终点前和终点当刻下的单，造齐可晚于终点。加 `--loss-at` 拆越线当地一厂，自动启用队列比较。可选 `--restore-at` 是重建完成的绝对计时，省略表示期内没有重建。前后都保留已在造的单车或同型一对，下一批按开工时的厂数计。造齐数只统计终点前及当刻完成的本地重工进攻队，最大差距取完好与拆厂两条累计曲线的最大差值。追平计时取重建完成与最后一笔被延误订单造齐二者中较晚者，含补防和支援。
- **计时。** 从动作 4 追到小队，按动作 53 合并首单和循环。以小队所属方和工厂类型分组，每对列出第一次同刻请求，不截断后期循环。跨基地首单和周期均相同的进攻队单列。直接增援不占工厂。无法确定时刻的越线、遇袭、到位和科技条件不参与排期。
- **选敌。** 按完整编制与脚本匹配已有的[地面](../../experiments/assault.md)、[空袭](../../experiments/air.md)和[跨区反扑](../../experiments/bridge.md#flankloop)样本。只提示与放宽选敌后接战的样本有差异的队伍。地图、工厂和战况不同，不能据此判定大图出击失败。
- **选敌候选。** `--open-targets` 只放宽匹配上述样本的工厂进攻和跨区反扑。用 `flank_target_overrides={14: False}` 单独指定越过警戒线 14 引发的跨区反扑，未指定的沿用 `flank_only_target_house_enemy`。可与错峰一起生成，逐节检查仅目标小队的选敌字段和指定补防计时发生变化。
- **两轮分支。** `--branch-timeout 240` 只用于 `1 --variant rich-start`，在之前选定的候选上继续试生成。240 是出发后的假设时限，需给后续延时留出空间。读回[两轮信号](../../../missions/attack_branches.py)，核对 75 种条件组合，并列出各分支可能与同方同类工厂已知排期相遇的最早计时。具体数值见[两轮推演](../../mission-patterns.md#选敌与两轮分支)。地空配对仍单独计算。
- **临时错峰。** `--stagger 30` 在原周期上下 30 个计时单位内逐个搜索。只调整与定时进攻或支援同刻的周期补防，优先拉大最小间隔，平局时优先少改，再选较长周期。两支从开局起算的周期补防总会在公倍数相遇，另列剩余冲突。候选图在临时目录生成并再次校验。周期变化也会改变补防频率，不能据此推断出车量。
- **分开看等待。** `--queue` 在单一排期下列出进攻、补防、支援三类请求各自累计等待帧及进攻首单等待。各单从请求计到开工，首单本身已包含在进攻累计中。见[两岸推演与实机转队基线](../../snow-echo/defense.md#攻防分队)。
- **只移首单。** `--shift-first 30 --until 4300` 与 `--stagger` 分开使用。补防设 `Garrison.first_at`，首单用动作 53 启用原周期。按地图顺序逐个搜索，要求指定时点及其两倍、三倍时的请求数不变，先减少长期同刻，尽量避免任一模型累计等待变差，再拉开最小间隔。不能与单次请求或损失触发同用。
- **估算等待。** `--queue --until 4300` 可单独用，也可叠加改周期。`--shift-first` 已包含此项。按[六局样本](../../mission-patterns.md#补防首单与持续反扑)比较原始和补防候选的定时重工负荷。未知兵种跳过该方整组，未计未知时刻的条件订单。双厂同型成对只是估算情形，不能用于判断实际产量。
- **生成地空配合。** `--sync-air 140` 以首单最早的正面犀牛为参照，替换空袭触发器，多个时钟仍指向同一个队。与只试算的 `--lead` 分开使用。开局时钟持续发送预告，科技就绪前用动作 57 尝试清除旧信号，首个有效信号下单并启动错开的循环。见[三版结果](../../mission-patterns.md#重工路线与地空配合)和[试验场对照](../../experiments/air-coordination.md#airclock)。动作 57 仅为模型假设。
- **持续反扑。** `--react-at 3000` 在富资金版上分别模拟西、东岸外线首次越线。将 `handoff_on_breach` 设为已有跨区反扑的警戒线编号，原订单必须是该反扑方同一路线、首单晚于周期的定时订单。首单与重复都加事件 37。反扑仍即时派一次，后续共用同一小队，等开局限制和越线信号均满足后再计一个周期。假设同刻越线先处理。组合时依次生成选敌与补防、地空、两轮分支、持续反扑候选。各项统计只涵盖相应阶段。
- **条件推演。** `--lab-at 600` 假设玩家在计时 600 获得实验室，按[晚建实测](../../experiments/air-kirov.md#kirovlab-记录)从该刻起算首单。南湾富资金版的空袭首单在 2490，与北岭天启同刻，4290 又与磁能队同刻。该情形与不指定实验室时间的统计分开。工厂是否空闲、旧车招募和到达战场的时间均不在推演范围内。
- **累计请求。** `--until 4300` 汇总原排期从开局到 4300（含）的已知进攻请求和各兵种编制名额。一次混编请求只计一队。排除补防、支援、直接增援及触发时刻未知的订单。只限制这项汇总的统计区间，同刻排查仍覆盖后期循环。参见[实验室计时对照](../../mission-patterns.md#重工路线与地空配合)。
- **重工路线。** `--routes` 按所属方逐厂列 UV 坐标，用路点 6 比较路程。按[双厂出车](../../experiments/production.md#dual6-记录)和[飞艇出厂](../../experiments/air-kirov.md#kirov-记录)观察，用 `factory_exit` 取重工左上角原始 XY 加 (5,1) 作为陆路起点，加 (2,0) 作为飞艇直线起点。沿校验器的可通行陆地计算八方向最短距离，直行一格、斜行 √2 格，斜行要求两侧均可通行。分别允许开局单位让路和把它们固定在原处。横线表示该方无相应进攻订单。路点 6 仅用于对照，不推断游戏寻路或实际分厂。
- **地空配对。** `--routes` 同时比较飞艇与纯犀牛正面进攻（脚本仅 `0,1`）的循环偏移。`--lead 140` 包含路线检查，配合 `--lab-at` 借用[地空合测](../../experiments/air-coordination.md#splitair-记录)的请求差。以原空袭首单为下限，选最早能比装甲提前 140 的时刻。在两周期的最小公倍数内保持空袭请求数，将后续请求对齐到同样的提前量。不同装甲时钟分别给出候选，只和原表的已知订单比较。错峰试算独立进行。见[三版结果和限制](../../mission-patterns.md#重工路线与地空配合)。

## 核电厂和矿车的判断依据

先确认实际加载的地图和游戏版本，再分别查规则、基地节点和任务订单。下面的[规则样本](https://github.com/coltlv1994/RulesChanged/blob/72a4fea47cbf353950c5ef103771c4c6d9fb4ce1/RulesChangedWPFNET/Examples/rules.ini)取自[作者注明的红警 2 1.006 版](https://forums.cncnet.org/topic/12172-self-made-rulesini-editor-some-questions/)。

- **核电厂。** 原版 `[NANRCT]` 要求 `NATECH,NACNST`。南湾默认大图不覆盖此字段。三线对照版与现行富资金版都改为 `Prerequisite=NACNST`，两岸没有独立实验室也能满足地图前提。据[基地节点指南第 1 节](https://www.sohu.com/a/586194565_121422451)和 [ModEnc](https://modenc.renegadeprojects.com/The_Prerequisite_System)，AI 按节点重建可以绕过科技前提。单独还原 `Prerequisite` 不能保证生效。排查时要固定重建清单，只改变该字段，分别观察无实验室时的重建行为。
- **基洛夫。** 先查地图里谁收到 `ZEP` 订单。南湾大图的 `North air` 归 `Russians`。玩家建造盟军实验室是首单条件之一，生产方能否造出基洛夫还要检查其自身科技。
- **矿车。** `[IQ] Harvester=1` 控制[补造所需 IQ](https://modenc.renegadeprojects.com/Harvester)。`HarvestersPerRefinery` 决定[每厂目标车数](https://modenc.renegadeprojects.com/HarvestersPerRefinery)，原版样本为 2，南湾大图为 1。数值 1 指每座矿厂的目标车数，不限制补造次数。[西岸实测](../../snow-echo/versions.md#a-与-b-的实机反馈)在两种全局开关下均见首轮补车。第二轮只有 B 追加拆矿厂后又见两辆出厂，未确认恢复卸矿。下列步骤供重启专项时使用。
- **复现第二轮损失。** 从同一存档分两路观察同样长时间，一路保留全部矿厂，一路只拆一座。记录重工是否持续出坦克、各重工出车时间、矿厂重建时间及新车能否卸矿。矿厂建成时[附带的矿车](https://www.modenc2.markjfox.net/FreeUnit)要单列。[多工厂可能同时出同型车](https://bbs.ra2diy.com/forum.php?mod=viewthread&tid=16828)，不能凭两辆就认定有两次独立补车。若有条件，再固定资金和矿厂数量，单独暂停战斗编队请求以排查队列竞争。

## 排查滞留、占井与补车

以下是 `--large` 对应的试验方案。[订单校验](../../../missions/validators/orders.py)与 `verify_support` 只保证导出的指令、编组和对象一致。复测结果记入[关卡说明](../../snow-echo/versions.md#大图实机复测)。

- **出厂不动。** 从 `Actions` 的动作 4 顺着 `TeamType → Script / TaskForce` 查下去。区分重工出口被挡、队伍等人、等路点和没有攻击目标。[ModEnc](https://modenc.renegadeprojects.com/ScriptTypes/ScriptActions) 把 `0,0` 列为取消攻击，[中文 AI 教程](https://ra2be.com/zh/blog/ai-tutorial.html) 有不同解释，《挑战》也大量使用该指令。不能单凭它认定滞留原因。南湾采用 `0,1` 选择任意敌人。大图进攻队缩小编组，取消连续移动步骤，设置 `Full=no`、`Suicide=no`。磁能坦克、天启、基洛夫先用 `0,7`、`0,6`、`0,2`，后期袭击队先用 `0,3` 或 `0,9`，各自再接 `0,1`。专项目标仍存在时，队伍可能持续执行第一步。
- **基洛夫。** 南湾的 `North air` 独立成队，`Max=1`，不经过地面路点，仍用 `OnlyTargetHouseEnemy=yes`。对照[试验场四局结果](../../experiments/air-kirov.md#kirovdirect)，优先检查该队的选敌限制。试验场已验证单艇设为 `no` 后能直接进攻。南湾的科技条件和循环订单仍待实测。试用 [CanPassiveAquire](https://modenc.renegadeprojects.com/CanPassiveAquire) 和 [OpportunityFire](https://modenc.renegadeprojects.com/OpportunityFire)。分别看离厂、飞行中投弹和对建筑轰炸，不能由两个开关推断会攻击所有路过的地面单位。
- **玩家占井。** 用中立归属 `Neutral House` 放置 `CAOILD`，转交标签留 `None`，保证工程师可到达。玩家自行决定占领顺序，不预设为玩家所有，不安排自动转交。
- **苏军占井。** 苏军使用 `SENGINEER` 单独成队。`OnlyTargetHouseEnemy=no`，路点直接取中立 `CAOILD` 的建筑坐标，脚本 `1,路点号`。检查出兵、寻路、进入和所有权变化。当前每井只下单一次，没有脚本直接转交。
- **补车。** 区分 [IQ 的 Harvester](https://modenc.renegadeprojects.com/Harvester)、[HarvestersPerRefinery](https://modenc.renegadeprojects.com/HarvestersPerRefinery) 和初始矿车的单次损失标签。事件 48 后用动作 4 请求一支 `1,HARV` 小队，不能保证只造一辆。新车不继承原标签。[手动截矿对照](../../experiments/economy.md#手动截矿与重工订单)保留了 `11,10` 和 `58,15` 两种脚本，按[同车载量和账目](replay.md#原版战役自动记录)复核卸矿。连续补车暂缓专项复测。
- **越线后持续巡逻。** [南湾分区补防](../../snow-echo/defense.md#分区补防)保留单次事件 1，动作 53 启用初始禁用的单次计时器。事件 13 到期用动作 4 向本地工厂请求一队，行军脚本循环走各自的路点。检查两处标签模式均为 0，动作 80 的即时增援也只触发一次。旧版即使设 `Max=1` 仍有多支同型队伍在场。建队路点 0–25 与脚本目的地分开，`Garrison.station` 可指定更高的数字路点。分散步兵驻点，并将固定留守队周围 3×3 格视为障碍复核出口。实机区分下单、满编、到岗、战损补位和接敌。
- **越线。** 从 `GrandBay.alarm_lines` 取各路段，过滤树木、占地和不可通行格。`CellTags` 从格子编码指向 `Tags`，再关联事件 1。进入方索引取自 `Countries` 中的盟军，动作 4 的组队方是苏军。一段共用一个单次触发器。冰面 `ice` 也要覆盖，避开有初始守军的格子。`verify_support` 临时封住警戒格，允许斜走并忽略移动单位，检查从南湾入口是否还能到达任一补防点。用 `苏军据点.png` 核对三条橙线是否覆盖各路，再从存档分别通过，观察两辆天启能否到达和接战。

## 三档经济与测试

以下为 `--large` 的单基地规则。多基地分摊预算可参考[海峡封锁](../../../missions/levels/strait_blockade.py)。

- `GrandBay.production.depots` 用地图局部规则给八座 `CAFARM02` 增加精炼功能。该类型只用于本关精炼仓。前两座预置为苏军，后六座初始中立，每座独占一个一次性标签。`place_depots` 在布局阶段经 `TriggerIds` 预留编号，`register_depots` 使用同一批编号，避免重置分配器。
- 按[触发器难度位](https://modenc.renegadeprojects.com/Triggers)的简单、中等、困难顺序，两个 `0,1,1`、四个 `0,0,1`。事件 13 在 0 时通过[动作 14](https://modenc.renegadeprojects.com/Actions_%28maps%29/RA2YR)转交对应建筑。每座用 `ProduceCashStartup=5000`，关闭周期产钱。玩家开局 8,000，苏军基础 20,000，预期转交 0 / 2 / 6 座，参考[任务难度控制](https://ra2map.com/posts/difficulty-control)。
- [精炼加成](https://modenc.renegadeprojects.com/OrePurifier)按每座 25% 推算。`verify_economy` 读回标签、国家索引、转交数量、难度位和奖励字段，核对三档目标。启动金发放、建筑归属和加成叠加需逐档新开局实测。若数量正确但金额不符，先分开检查转交奖励和卸矿加成。

`tests/test_echo.py` 只推演发单时间及停发逻辑。任务会受引擎寻路、生产队列、资金、规则版本及 AI 选队影响，试玩时按[大图实机复测](../../snow-echo/versions.md#大图实机复测)记录矿车回厂、工厂出兵、守军损失后补防和后期到达时间。

触发器编号由 [TriggerIds](../../../ra2map/triggers.py) 统一分配。固定目标用 `claim`，波次与援军、生产、反扑依次用 `claim_block`。10、20、30 只是各组搜索起点，组内偏移和动作 53/54 的引用都要以实际分配结果为准。写段前用 `check`，`write()` 开头用 `check_sections()` 检查四段键与引用。改完跑[成品哈希测试](../../../tests/test_golden.py)，确认只有计划内的版本发生变化。

参考资料包括[任务中的矿车与招募](https://ra2map.github.io/posts/mission-tips)、[小队招募和数量限制](https://ppmforums.com/topic-44884/unit-recruitment-in-maps-and-ai/)、[AI 触发字段](https://www.modenc2.markjfox.net/AITriggerTypes)及[本地规则启用](https://www.modenc2.markjfox.net/AITriggerTypesEnable)。项目的具体时序与兵力以源码和导出地图为准。
