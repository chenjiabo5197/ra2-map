# 盟军第 1 关 · 雪原回声

后续改图可从[项目交接说明](../AGENTS.md)和[改图手册](skill/references/editing.md)开始。[试放脚本](../missions/probe.py) 可以查找空位、在临时地图里验证一组建筑，不会覆盖正式成品。

## 先看哪一版

**默认生成**用 `python -m missions.build 1`，对应 `large`。**最近实测的大图**是[区域防守版海空联防](snow-echo/naval.md#区域防守版海空联防) `rich-sector-cover`。两者入口文件都叫 `all01t.map`，输出目录和地图内容不同。

| 要核对的内容 | 证据和边界 |
|---|---|
| 上一局区域防守 | [三项合测](snow-echo/playtests.md#区域防守版三项合测实录)看到了前期协同和两湾巡逻，后期两岸重工停产 |
| 失厂后能否续产 | [试验场](experiments/naval-recovery.md#yardpatrol-记录)覆盖先失厂再减员。[大图](snow-echo/playtests.md#船厂与双重工)两湾先失巡逻队再最终失厂，两岸都继续造车 |
| 合并版的实机表现 | [海空联防实录](snow-echo/playtests.md#海空联防版合测实录)已见中路三队往返和五轮越线反扑。后续见[当前实测顺序](ROADMAP.md#当前实测顺序) |

核对旧局用 `rich-sector-cover`，检查本轮合并成品用 `python -m missions.build 1 --variant rich-sector-screen --verify`。日志与成品配对见[回放手册](skill/references/replay.md#南湾进攻回放)。

## 合并版同局验收

**大图暂停，以下留作恢复后的计划。** [内湖联防版](snow-echo/naval.md#内湖联防版) `rich-sector-screen` 已离线读回，保留[西岸接防](snow-echo/defense.md#西岸接防版)。它和[前沿集合版](snow-echo/assault.md#前沿集合与地空协同)的四个集合点、反扑首单与续单脚本、飞艇时钟及 32 组排期相同。用这一局同时看五项，不逐版重跑。实际排期见[当前实测顺序](ROADMAP.md#当前实测顺序)。

| 观察项 | 正常游玩时的机会 | 回放要核对什么 |
|---|---|---|
| 两岸常规攻坚 | 自行占领后方中立油井，在南岸布防，先保留敌方重工 | 分岸查四车到齐和放行顺序、V3 进入口 15 格时的同队护卫、犀牛首伤距离与工事战损 |
| 地空进攻 | 建成盟军作战实验室，观察两轮飞艇 | 查飞艇是否转向神盾，分别看正面犀牛同场、共同目标和双方受损。提前量 58 只做过[离线推演](snow-echo/assault.md#前沿集合与地空协同) |
| 西岸接防 | 从西岸试探炮群，允许撤回和换线 | 先看原驻军与常备队能否迎敌，再看工厂派出的迎击与巡逻队能否接手 |
| 对岸反扑 | 西岸越线后留意东岸反扑。有余力再从东岸试探 | 东岸双 V3 与犀牛是否等齐再进攻，西岸四犀牛是否袭矿。分开查首单、续单、转火与实际战损 |
| [内湖联防](snow-echo/naval.md#内湖联防版) | 自选湖区，尝试先传驱逐舰再传航母，攻击神盾或岸边巨炮 | 看海蝎能否同时对空、是否转打船体，另查潜艇接战、舰艇战损与岸炮掉血。没有海战就记未覆盖 |

两轮空袭和两路反扑接战后即可停。若还在打内湖，首轮舰载机返航或舰队被拦住后再留约 15 秒即可。现实时间满 18 分钟、战败、报错或持续卡顿也可停。无需通关或为未触发的方向单独补跑。

## 按问题查

| 专题 | 内容 |
|---|---|
| [大图实测记录](snow-echo/playtests.md) | 按版本复核长局、战损、卡顿及失败样本 |
| [防区与补防](snow-echo/defense.md) | 分区驻防、越线迎击、西岸巡逻与撤退抢修 |
| [进攻与协同](snow-echo/assault.md) | 两岸攻坚、北岭增援、工厂排期与反扑 |
| [海湾与内湖](snow-echo/naval.md) | 海空联防、船厂报警、护航及内湖对照 |
| [空袭与防空](snow-echo/air.md) | 黑鹰编队、舰艇防空、炮群和航线推演 |
| [经济与复产](snow-echo/economy.md) | 两岸断产、资金、电力、重建及重工工时 |
| [版本沿革](snow-echo/versions.md) | 默认版、富资金版、协同进攻和驻军独立的差异 |

## 版本速查

第一关各版共用 168 × 180 的南湾大图，各目录的入口均为 `all01t.map`。临时试跑追加 `--probe`，只读成品追加 `--verify`。运行 `python -m missions.build --list` 可列出全部路径。版本注册见[关卡注册表](../missions/registry.py)，完整哈希见[成品基线](../tests/test_golden.py)。

### 默认生成与当前开发

| 生成命令 | 版本与证据 | 主要区别 | 本地目录 |
|---|---|---|---|
| `python -m missions.build 1` | [南湾防线（默认）](#南湾防线--大地图防守反击版) | `large`，开局六波与后续生产 | `新关卡/01-雪原回声-大地图防守反击/` |
| `python -m missions.build 1 --variant rich-sector-screen` | [内湖联防](snow-echo/naval.md#内湖联防版) | 继承西岸接防，四湖分层布置 51 艘海蝎，微调三艘留守潜艇。已离线读回，大图接战待测 | `新关卡/南湾防线-内湖联防版/` |

### 历史实测与对照

最近一次大图实测用[海空联防版](snow-echo/playtests.md#海空联防版合测实录) `rich-sector-cover`。复盘时先按当局入口哈希配对。以下版本仍可独立生成，各自的实测范围和待验项目见对应专题。

| 生成命令 | 版本与证据 | 主要区别 | 本地目录 |
|---|---|---|---|
| `python -m missions.build 1 --variant rich-start` | [AI 富资金](snow-echo/versions.md#ai-富资金版) | 四家独立经济和多据点防线 | `新关卡/AI富资金版/` |
| `python -m missions.build 1 --variant rich-assault` | [协同进攻](snow-echo/versions.md#协同进攻版) | 两轮先遣分支、地空协同和持续反扑 | `新关卡/南湾防线-协同进攻版/` |
| `python -m missions.build 1 --variant rich-sortie` | [驻军独立](snow-echo/versions.md#驻军独立版) | 原始驻军的招募标志对照 | `新关卡/南湾防线-驻军独立版/` |
| `python -m missions.build 1 --variant rich-defense` | [纵深防守](snow-echo/playtests.md#分区补防长局复验) | 分区补防与长局稳定性，保留旧版对照 | `新关卡/南湾防线-纵深防守版/` |
| `python -m missions.build 1 --variant rich-escort` | [护航与天启](snow-echo/assault.md#护航与天启对照) | 护航编队与后方八座中立油井 | `新关卡/南湾防线-护航与天启版/` |
| `python -m missions.build 1 --variant rich-intercept` | [西岸截击](snow-echo/defense.md#西岸截击版) | 外线巡逻与战损补防 | `新关卡/南湾防线-西岸截击版/` |
| `python -m missions.build 1 --variant rich-fleet` | [海湾与内湖](snow-echo/naval.md#海湾与内湖版) | 高密度海防对照 | `新关卡/南湾防线-海湾与内湖版/` |
| `python -m missions.build 1 --variant rich-sector` | [区域防守](snow-echo/defense.md#区域防守版) | 原局实测，两岸生产曾中断 | `新关卡/南湾防线-区域防守版/` |
| `python -m missions.build 1 --variant rich-sector-once` | [海湾单批造舰](snow-echo/economy.md#船厂缺位与两岸重工续产) | 每湾请求一次，关闭巡逻队自动补员 | `新关卡/南湾防线-区域防守版-单批造舰/` |
| `python -m missions.build 1 --variant rich-sector-ready` | [三路独立补防](snow-echo/defense.md#三路独立补防) | 隔离北岭余下九辆驻军的招募 | `新关卡/南湾防线-区域防守版-三路独立补防/` |
| `python -m missions.build 1 --variant rich-sector-cover` | [海空联防](snow-echo/naval.md#区域防守版海空联防) | 已合测三路补防与海湾支援，攻坚护送仍脱节 | `新关卡/南湾防线-区域防守版-海空联防/` |
| `python -m missions.build 1 --variant rich-sector-push` | [协同攻坚](snow-echo/assault.md#区域防守版协同攻坚) | 两岸攻坚队先集合，北岭常规磁能三辆一队，空袭时钟后移，已离线读回 | `新关卡/南湾防线-区域防守版-协同攻坚/` |
| `python -m missions.build 1 --variant rich-sector-relief` | [炮群协防](snow-echo/defense.md#区域防守版炮群协防) | 继承协同攻坚，调整西岸巡逻和越线反扑 | `新关卡/南湾防线-区域防守版-炮群协防/` |
| `python -m missions.build 1 --variant rich-sector-lakes` | [内湖护航](snow-echo/naval.md#海空联防版内湖护航) | 合入协同攻坚和炮群协防，四湖增加 118 艘守舰，已离线读回，交战待测 | `新关卡/南湾防线-海空联防版-内湖护航/` |
| `python -m missions.build 1 --variant rich-sector-rally` | [前沿集合](snow-echo/assault.md#前沿集合与地空协同) | 继承内湖护航，常规攻坚和越线反扑各设路点，飞艇提前量调到 58，已离线读回，实机待测 | `新关卡/南湾防线-前沿集合版/` |
| `python -m missions.build 1 --variant rich-sector-watch` | [西岸接防](snow-echo/defense.md#西岸接防版) | 继承前沿集合，第三常备队巡守西岸炮群内侧，两个岗哨就地警戒，实机待测 | `新关卡/南湾防线-西岸接防版/` |

## 南湾防线 · 大地图防守反击版

默认版与富资金系列共用东岸重工、民房、医院和前哨的修正位置，按原版建筑实际占地校验通路、树木和警戒线。默认版当前 SHA-256 前缀 `9a2248963f62`。区域防守的原始方案见[区域防守版](snow-echo/defense.md#区域防守版)，最近实测版见[海空联防](snow-echo/naval.md#区域防守版海空联防)，历史版本见[成品基线](../tests/test_golden.py)。

输出目录为 `新关卡/01-雪原回声-大地图防守反击/`。先看 `作战简报.png`、`南湾防线.png` 和 `preview.png`，确认布局后再用同目录的 `all01t.map` 试玩。

地图尺寸为 **168 × 180**，可玩范围为 **156 × 160**。南湾只有一个陆路入口。基地东西各有一片扩建平地，后方有三座油井和七片矿区。可以先用两座矿厂发展经济，沿两翼开分矿，留出中路集结装甲部队。

`苏军据点.png` 标出固定的 92 座苏军建筑、8 辆武装矿车、6 处钻井和 4 个补防点。北岸配置 6 座矿厂、7 座重工和 10 座兵营。预置作战力量为 28 辆战车、40 名步兵和 5 条军犬。矿车开局执行采矿指令。

## 南湾攻防复盘

**进攻与补防分别下单，已入队的车留给原队。** 2027 年 1 月 1 日，原版 1.006 的旧局共观察到 [44 辆犀牛转队](snow-echo/defense.md#攻防分队)。复盘时同时核对补防到岗、进攻满编和抵近南岸的时间，避免只看出厂总数。

每家 5 万的旧协同版、每家 20 万的[纵深防守初版](snow-echo/playtests.md#纵深防守初版实测)和[分区补防版](snow-echo/playtests.md#分区补防长局复验)均有实机记录。中路黑鹰已有实战样本。[区域防守版](snow-echo/playtests.md#区域防守版三项合测实录)两岸车辆生产中断，[海空联防版](snow-echo/playtests.md#海空联防版合测实录)本局未复现。新开战役前先对照[版本摘要与复验顺序](snow-echo/versions.md#进攻结论与复验顺序)，同名地图和旧存档都可能沿用旧设置。可构建的版本以本机 `python -m missions.build --list` 为准。

## 原章节索引

保留旧书签。可按原章节名进入对应专题，旧记录中的版本号和测试计划以当时的对局为准。

### 版本沿革目录

<a name="机动反击测试版"></a>[机动反击测试版](snow-echo/versions.md#机动反击测试版) · <a name="大图实机复测"></a>[大图实机复测](snow-echo/versions.md#大图实机复测) · <a name="ai-富资金版"></a>[AI 富资金版](snow-echo/versions.md#ai-富资金版)

<a name="协同进攻版"></a>[协同进攻版](snow-echo/versions.md#协同进攻版) · <a name="进攻结论与复验顺序"></a>[进攻结论与复验顺序](snow-echo/versions.md#进攻结论与复验顺序) · <a name="版本配置"></a>[版本配置](snow-echo/versions.md#版本配置)

<a name="驻军独立版"></a>[驻军独立版](snow-echo/versions.md#驻军独立版) · <a name="三线反击历史对照"></a>[三线反击历史对照](snow-echo/versions.md#三线反击历史对照) · <a name="a-与-b-的实机反馈"></a>[A 与 B 的实机反馈](snow-echo/versions.md#a-与-b-的实机反馈)

<a name="c-的三项加强"></a>[C 的三项加强](snow-echo/versions.md#c-的三项加强)

### 防区与补防目录

<a name="区域防守版"></a>[区域防守版](snow-echo/defense.md#区域防守版) · <a name="三路独立补防"></a>[三路独立补防](snow-echo/defense.md#三路独立补防) · <a name="三路迎击与对岸反扑"></a>[三路迎击与对岸反扑](snow-echo/defense.md#三路迎击与对岸反扑)

<a name="攻防分队"></a>[攻防分队](snow-echo/defense.md#攻防分队) · <a name="纵深防守版"></a>[纵深防守版](snow-echo/defense.md#纵深防守版) · <a name="分区补防"></a>[分区补防](snow-echo/defense.md#分区补防)

<a name="西岸路线对照"></a>[西岸路线对照](snow-echo/defense.md#西岸路线对照) · <a name="西岸巡逻与抢修"></a>[西岸巡逻与抢修](snow-echo/defense.md#西岸巡逻与抢修) · <a name="西岸截击版"></a>[西岸截击版](snow-echo/defense.md#西岸截击版)

<a name="单车与单机突入推演"></a>[单车与单机突入推演](snow-echo/defense.md#单车与单机突入推演) · <a name="旧版与试排历史对照"></a>[旧版与试排历史对照](snow-echo/defense.md#旧版与试排历史对照)

### 进攻与协同目录

<a name="两岸攻坚与北岭协同"></a>[两岸攻坚与北岭协同](snow-echo/assault.md#两岸攻坚与北岭协同) · <a name="南岸后期交火与目标变化"></a>[南岸后期交火与目标变化](snow-echo/assault.md#南岸后期交火与目标变化) · <a name="护航与天启对照"></a>[护航与天启对照](snow-echo/assault.md#护航与天启对照)

<a name="大图跟进时间推演"></a>[大图跟进时间推演](snow-echo/assault.md#大图跟进时间推演) · <a name="单岸反攻与重工重建"></a>[单岸反攻与重工重建](snow-echo/assault.md#单岸反攻与重工重建) · <a name="整关攻防审查"></a>[整关攻防审查](snow-echo/assault.md#整关攻防审查)

<a name="首轮工厂出击与补防"></a>[首轮工厂出击与补防](snow-echo/assault.md#首轮工厂出击与补防) · <a name="西岸双厂损失与跨区反扑"></a>[西岸双厂损失与跨区反扑](snow-echo/assault.md#西岸双厂损失与跨区反扑) · <a name="西岸光棱车队突破"></a>[西岸光棱车队突破](snow-echo/assault.md#西岸光棱车队突破)

### 空袭与防空目录

<a name="前沿防空加强"></a>[前沿防空加强](snow-echo/air.md#前沿防空加强) · <a name="集群攻坚推演"></a>[集群攻坚推演](snow-echo/air.md#集群攻坚推演) · <a name="东岸连续突入与舰位对照"></a>[东岸连续突入与舰位对照](snow-echo/air.md#东岸连续突入与舰位对照)

<a name="东岸舰位候选"></a>[东岸舰位候选](snow-echo/air.md#东岸舰位候选) · <a name="舰艇防空车和固定防空炮联合对照"></a>[舰艇、防空车和固定防空炮联合对照](snow-echo/air.md#舰艇防空车和固定防空炮联合对照) · <a name="八机同时进场复核"></a>[八机同时进场复核](snow-echo/air.md#八机同时进场复核)

### 海湾与内湖目录

<a name="区域防守版海空联防"></a>[区域防守版海空联防](snow-echo/naval.md#区域防守版海空联防) · <a name="两湾主动护航与海空协同"></a>[两湾主动护航与海空协同](snow-echo/naval.md#两湾主动护航与海空协同) · <a name="海湾与内湖版"></a>[海湾与内湖版](snow-echo/naval.md#海湾与内湖版)

### 经济与复产目录

<a name="船厂缺位与两岸重工续产"></a>[船厂缺位与两岸重工续产](snow-echo/economy.md#船厂缺位与两岸重工续产) · <a name="长局资金"></a>[长局资金](snow-echo/economy.md#长局资金) · <a name="北岭三厂工时"></a>[北岭三厂工时](snow-echo/economy.md#北岭三厂工时)

<a name="北岭维修厂与法国矿车"></a>[北岭维修厂与法国矿车](snow-echo/economy.md#北岭维修厂与法国矿车) · <a name="电力与出兵压力"></a>[电力与出兵压力](snow-echo/economy.md#电力与出兵压力)

### 大图实测记录目录

<a name="区域防守版三项合测实录"></a>[区域防守版三项合测实录](snow-echo/playtests.md#区域防守版三项合测实录) · <a name="分区补防长局复验"></a>[分区补防长局复验](snow-echo/playtests.md#分区补防长局复验) · <a name="纵深防守初版实测"></a>[纵深防守初版实测](snow-echo/playtests.md#纵深防守初版实测)

<a name="在队成员和新车分配"></a>[在队成员和新车分配](snow-echo/playtests.md#在队成员和新车分配) · <a name="发兵和实际伤害"></a>[发兵和实际伤害](snow-echo/playtests.md#发兵和实际伤害) · <a name="西岸交战与中断复验"></a>[西岸交战与中断复验](snow-echo/playtests.md#西岸交战与中断复验)

<a name="中途降速与补防积压"></a>[中途降速与补防积压](snow-echo/playtests.md#中途降速与补防积压) · <a name="整局进攻与天启延误"></a>[整局进攻与天启延误](snow-echo/playtests.md#整局进攻与天启延误) · <a name="西岸电厂与爱国者重叠"></a>[西岸电厂与爱国者重叠](snow-echo/playtests.md#西岸电厂与爱国者重叠)
