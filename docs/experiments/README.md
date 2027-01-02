# 通用试验场索引

[操作与回放](../skill/references/editing.md#通用试验场) · [当前进度](../ROADMAP.md#当前实测顺序)

以配置名查操作、停止条件和实测记录。新增证据时从下表进入实际配置所在的文件，在该配置的“记录”下追加。每个配置只在一处维护详细证据。各轮使用同一张底图，只有试验装置和订单不同。组合实测与正式关卡验收分开记录。

共用底图与配置入口见[通用试验场](../../missions/trials.py)。布局、阵营、驻军、订单和通路检查见[试验场校验](../../missions/validators/trials.py)。简报标题、步骤和提示跟随各主题配置维护，地图标记和排版见[简报绘制](../../missions/rendering/trials.py)。

[按主题查](#按主题查) · [海军与登陆](#海军与登陆) · [运行方法](#运行方法) · [新增或复测](#新增或复测)

查一局时先按配置名进入对应条目，再看紧邻的“记录”小节。需要从结论倒查原始样本时，见[历次验证摘要](../validation-history.md)。

## 按主题查

| 主题 | 配置 | 源码 | 测试 |
|---|---|---|---|
| 南湾自动合测与海蝎站位 | [`jointpush`](air-coordination.md#jointpush)、[`jointrelief`](bridge.md#jointrelief)、[`jointspread`](bridge.md#jointspread)、[`jointcover`](bridge.md#jointcover) | [joint.py](../../missions/experiments/joint.py) | [用例](../../tests/test_trials_joint.py) |
| [基础与过桥](#试验配置) | [`base`](#base)、[`intercept`](#intercept) | [common.py](../../missions/experiments/common.py) | [用例](../../tests/test_trials_common.py) |
| [经济与补车](economy.md#试验配置) | [`oil`](economy.md#oil)、[`economy`](economy.md#economy)、[`miners`](economy.md#miners)、[`staggered`](economy.md#staggered)、[`manual`](economy.md#manual)、[`orders`](economy.md#orders)、[`unload`](economy.md#unload)、[`single`](economy.md#single)、[`recovery`](economy.md#recovery)、[`restock`](economy.md#restock) | [economy.py](../../missions/experiments/economy.py) | [用例](../../tests/test_trials_economy.py) |
| [重建、复产与编队](production.md#试验配置) | [`power`](production.md#power)、[`rebuild`](production.md#rebuild)、[`powercombo`](production.md#powercombo)、[`tempo`](production.md#tempo)、[`tempo40`](production.md#tempo40)、[`trio`](production.md#trio)、[`six`](production.md#six)、[`mixed`](production.md#mixed)、[`mixed6`](production.md#mixed6)、[`heavy6`](production.md#heavy6)、[`dual6`](production.md#dual6)、[`split4`](production.md#split4) | [production.py](../../missions/experiments/production.py) | [用例](../../tests/test_trials_production.py) |
| [犀牛与 V3](assault.md#试验配置) | [`rhino4`](assault.md#rhino4)、[`rhino4open`](assault.md#rhino4open)、[`rhino5`](assault.md#rhino5)、[`split5`](assault.md#split5)、[`split5guard`](assault.md#split5guard)、[`v3`](assault.md#v3)、[`v3pair`](assault.md#v3pair)、[`v3strict`](assault.md#v3strict)、[`v3escort`](assault.md#v3escort)、[`v3follow`](assault.md#v3follow)、[`v3gather`](assault.md#v3gather) | [assault.py](../../missions/experiments/assault.py) | [用例](../../tests/test_trials_assault.py) |
| [两轮先遣与攻坚分支](assault-branches.md#试验配置) | [`branch2`](assault-branches.md#branch2)、[`branch2open`](assault-branches.md#branch2open)、[`branch2split`](assault-branches.md#branch2split)、[`branch2siege`](assault-branches.md#branch2siege)、[`branch2guard`](assault-branches.md#branch2guard)、[`branch2hold`](assault-branches.md#branch2hold)、[`branch2escort`](assault-branches.md#branch2escort) | [assault.py](../../missions/experiments/assault.py) | [用例](../../tests/test_trials_assault.py) |
| [黑鹰与防空](air.md#试验配置) | [`airguard`](air.md#airguard)、[`airsolo`](air.md#airsolo)、[`airpair`](air.md#airpair)、[`airfront`](air.md#airfront)、[`airflank`](air.md#airflank)、[`airnear`](air.md#airnear)、[`aireast`](air.md#aireast)、[`aircoast`](air.md#aircoast)、[`airgroup`](air.md#airgroup)、[`airlayer`](air.md#airlayer)、[`airten`](air.md#airten)、[`airsplit`](air.md#airsplit) | [air.py](../../missions/experiments/air.py) | [用例](../../tests/test_trials_air.py) |
| [基洛夫出击与循环](air-kirov.md#试验配置) | [`kirov`](air-kirov.md#kirov)、[`kirovwp`](air-kirov.md#kirovwp)、[`kirovopen`](air-kirov.md#kirovopen)、[`kirovdirect`](air-kirov.md#kirovdirect)、[`kirovloop`](air-kirov.md#kirovloop)、[`kirov3`](air-kirov.md#kirov3)、[`kirov3loop`](air-kirov.md#kirov3loop)、[`kirovlab`](air-kirov.md#kirovlab) | [air.py](../../missions/experiments/air.py) | [用例](../../tests/test_trials_air_kirov.py) |
| [地空协同与时钟](air-coordination.md#试验配置) | [`shared`](air-coordination.md#shared)、[`sharedguard`](air-coordination.md#sharedguard)、[`airclock`](air-coordination.md#airclock)、[`splitair`](air-coordination.md#splitair) | [air.py](../../missions/experiments/air.py) | [用例](../../tests/test_trials_air_kirov.py) |
| [护矿与反扑](mines.md#试验配置) | [`mineguard`](mines.md#mineguard)、[`minesentry`](mines.md#minesentry)、[`minecombo`](mines.md#minecombo)、[`minezero`](mines.md#minezero)、[`mineshared`](mines.md#mineshared) | [mines.py](../../missions/experiments/mines.py) | [用例](../../tests/test_trials_mines.py) |
| [桥头拦截与联防](bridge.md#试验配置) | [`flank`](bridge.md#flank)、[`flankloop`](bridge.md#flankloop)、[`flankrelief`](bridge.md#flankrelief)、[`flankrally`](bridge.md#flankrally)、[`flankrelay`](bridge.md#flankrelay)、[`flankearly`](bridge.md#flankearly)、[`bridgesentry`](bridge.md#bridgesentry)、[`flankguard`](bridge.md#flankguard)、[`bridgefeint`](bridge.md#bridgefeint)、[`bridgehold`](bridge.md#bridgehold)、[`bridgefront`](bridge.md#bridgefront)、[`bridgepair`](bridge.md#bridgepair) | [bridge.py](../../missions/experiments/bridge.py) | [用例](../../tests/test_trials_bridge.py) |
| [阵地防守与机动](garrison.md#试验配置) | [`guard8`](garrison.md#guard8)、[`guard8mine`](garrison.md#guard8mine)、[`guardfort`](garrison.md#guardfort)、[`guardcoil`](garrison.md#guardcoil)、[`guardfeint`](garrison.md#guardfeint)、[`guarddeep`](garrison.md#guarddeep)、[`guardopen`](garrison.md#guardopen)、[`guardthree`](garrison.md#guardthree)、[`guardlimit`](garrison.md#guardlimit)、[`guardlate`](garrison.md#guardlate) | [garrison.py](../../missions/experiments/garrison.py) | [用例](../../tests/test_trials_garrison.py) |
| [桥头补位与攻防分队](garrison-bridge.md#试验配置) | [`bridgepost`](garrison-bridge.md#bridgepost)、[`bridgeloss`](garrison-bridge.md#bridgeloss)、[`bridgestay`](garrison-bridge.md#bridgestay)、[`bridgewatch`](garrison-bridge.md#bridgewatch)、[`bridgerelief`](garrison-bridge.md#bridgerelief)、[`bridgeshared`](garrison-bridge.md#bridgeshared)、[`bridgepriority`](garrison-bridge.md#bridgepriority)、[`bridgelock`](garrison-bridge.md#bridgelock)、[`bridgefirst`](garrison-bridge.md#bridgefirst)、[`bridgeequal`](garrison-bridge.md#bridgeequal) | [garrison.py](../../missions/experiments/garrison.py) | [用例](../../tests/test_trials_garrison_bridge.py) |
| [海军与登陆](naval.md#实测结论) | [按设计问题查结论](naval.md#实测结论) · [按配置查步骤](#海军与登陆) | [naval.py](../../missions/experiments/naval.py) | [分主题用例](#海军与登陆) |

## 海军与登陆

| 主题 | 配置 | 测试 |
|---|---|---|
| [舰艇生产与航行](naval.md#舰艇生产与航行) | [`shipyard`](naval.md#shipyard)、[`shiploop`](naval.md#shiploop)、[`submarine`](naval.md#submarine)、[`asw`](naval.md#asw)、[`dread`](naval.md#dread)、[`shippair`](naval.md#shippair)、[`shipisle`](naval.md#shipisle)、[`islepair`](naval.md#islepair) | [用例](../../tests/test_trials_naval.py) |
| [运输与单次登陆](naval-landing.md#运输与单次登陆) | [`transport`](naval-landing.md#transport)、[`embark`](naval-landing.md#embark)、[`landfall`](naval-landing.md#landfall)、[`landraid`](naval-landing.md#landraid)、[`landraid3`](naval-landing.md#landraid3) | [用例](../../tests/test_trials_naval_landing.py) |
| [混编车队登陆](naval-landing.md#混编车队登陆) | [`landv3`](naval-landing.md#landv3)、[`landv3loop`](naval-landing.md#landv3loop)、[`landv3near`](naval-landing.md#landv3near) | [用例](../../tests/test_trials_naval_landing.py) |
| [空艇返航与复用](naval-landing.md#空艇返航与复用) | [`searaid`](naval-landing.md#searaid)、[`seareturn`](naval-landing.md#seareturn)、[`seareuse`](naval-landing.md#seareuse)、[`isleraid`](naval-landing.md#isleraid) | [用例](../../tests/test_trials_naval_landing.py) |
| [拆厂与复产](naval-recovery.md#拆厂与复产) | [`yardrebuild`](naval-recovery.md#yardrebuild)、[`yardcut`](naval-recovery.md#yardcut)、[`yardclear`](naval-recovery.md#yardclear)、[`yardpatrol`](naval-recovery.md#yardpatrol)、[`landcut`](naval-recovery.md#landcut)、[`landonce`](naval-recovery.md#landonce)、[`landcheck`](naval-recovery.md#landcheck)、[`landresume`](naval-recovery.md#landresume)、[`yardhold`](naval-recovery.md#yardhold) | [用例](../../tests/test_trials_naval_recovery.py) |
| [攻港与对岸打击](naval-coast.md#攻港与对岸打击) | [`coastraid`](naval-coast.md#coastraid)、[`coastpoint`](naval-coast.md#coastpoint)、[`coastland`](naval-coast.md#coastland)、[`coastpower`](naval-coast.md#coastpower)、[`coaststop`](naval-coast.md#coaststop)、[`coastshift`](naval-coast.md#coastshift) | [用例](../../tests/test_trials_naval_coast.py) |
| [到位信号与超时](naval-coast.md#到位信号与超时) | [`coastsignal`](naval-coast.md#coastsignal)、[`coasttimeout`](naval-coast.md#coasttimeout)、[`coastontime`](naval-coast.md#coastontime) | [用例](../../tests/test_trials_naval_coast.py) |

## 运行方法

在[主题索引](#按主题查)找到配置名，按[手册里的命令模板](../skill/references/editing.md#通用试验场)替换 `powercombo`，即可试跑、导出或读回。准备下一局时按[实机前核对](../skill/references/editing.md#实机前核对游戏和地图版本)自动换图，重新开始盟军新战役。旧存档保留原配置。

## 开局资金

玩家开局 16,000，关闭难度资金差额。苏军资金按以下规则分配。

| 配置范围 | 苏军开局资金 |
|---|---:|
| 双基地配置，包括 `split4`、`split5`、`split5guard`、`splitair`、`airclock` 和桥头联防、驻防补位对照 | 每家 50,000 |
| 单基地防守试验 `guard8`、`guard8mine`、`guardfort`、`guardcoil`、`guardfeint`、`guarddeep`、`guardopen`、`guardthree`、`guardlate`、`guardlimit`、`airguard`、`airsolo`、`airpair`、`airfront`、`airflank`、`airnear`、`aireast`、`aircoast`、`airgroup`、`airlayer`、`airten`、`airsplit` | 50,000 |
| 单基地的重建与编队、地面进攻与 V3、空袭与地空协同、海军与登陆试验 | 100,000 |
| 基础与过桥、经济与补车、护矿与反扑试验 | 40,000 |

## 离线检查

完整试验场用 `python -m unittest discover -s tests -p "test_trials_*.py" -v`。单独复查某个主题时，在上表选择测试模块，例如 `python -m unittest tests.test_trials_production -v`。临时输出与跨主题断言由 [trial_support.py](../../tests/trial_support.py) 提供。改动配置名或链接后运行 `python -m unittest tests.test_documentation`。

## 新增或复测

[底图与入口](../../missions/trials.py)保持不变。按上表向主题文件的字典追加配置。新增主题或配置组时在[注册表](../../missions/experiments/__init__.py)显式加入，组间重名会报错。保持原有配置在命令行中的相对顺序。

沿用[验证流程](../skill/references/editing.md#功能验证与排错流程)。每个配置以命令行名称为三级标题，写清目的、对照、操作、停止条件和适用范围。在对应的“配置名 记录”下按轮次追加证据，保留未通过的对照、日志标识、采样缺口和无法判断的环节。无实测时写明待验证。更新上表和受影响的[路线图](../ROADMAP.md)，不用复制逐帧记录。

## 试验配置

### base

**基础布置**

单独运行 `python -m missions.build --lab` 恢复无订单底图。开局检查视野、矿车和桥面。可用 `--lab --ai NAHAND NAWEAP` 试放兵营和重工。

#### base 记录

- `base` 基础布置中，玩家过桥和矿车运行正常。苏军没有自行建设兵营和重工，未设置拦截和进攻订单。

### intercept

**桥头防守 · 分批增援**　预置兵营和重工，测一次过桥警报和桥头防守。

优先让玩家直接观察。开局用[动作 16 和 112](https://modenc.renegadeprojects.com/Actions_%28maps%29/RA2YR)显示全图并定位观察区。占井看兵营和油井。交付过桥测试前，执行 `python -m missions.build --lab intercept`，再加 `--verify` 读回同一文件。简报应标有 `INTERCEPT`，开局北岸同时可见兵营和重工。只执行 `--lab` 会恢复无订单的基础布置，见[基础版实测](#base-记录)。

- **观察过桥。** 事件 13 参数 15 派一辆盟军坦克从南岸出发，按南、北、南、北、南往返。若车辆未过桥，先查增援和移动脚本。桥上 12 格共用一个单次触发器，盟军首次进入时请求三名动员兵并播放 `WarningAlarm`。记录警报与兵营出兵各几次。听到警报但兵营无响应时，先查动作 4 的生产和组队。
- **观察防线。** [分批增援版实机通过](#intercept-记录)。要给桥头防线提供两个可区分的目标，可用两个独立的事件 13 和两个单车小队，每队用动作 80 直接增援 `1,HTNK`。参数 180 从南桥头路点 19 出发，参数 270 从右侧雪地路点 22 出发，都向路点 3 移动。玩家确认两车先后到场、第二辆主动进攻、光棱塔切换目标、碉堡开火和供电正常。这两次增援不依赖过桥警报或重工生产。原来同队 `2,HTNK` 只看到一辆的原因仍未确定。

#### intercept 记录

- `intercept` 首轮实机通过四项。北岸兵营和重工预置正常，盟军坦克自动往返，首次过桥警报和三名动员兵响应正常，重复过桥未再次触发。
- 首轮第五项在南桥头一次增援两辆犀牛，实机只观察到一辆。原因未定，同队双车同时到场仍未验证。
- `intercept` 分批增援版复测 **5 项全部通过**。① 两辆犀牛先后从南桥头和右侧雪地出现。② 第二辆主动向玩家基地进攻。③ 光棱塔自动切换目标并连续开火。④ 机枪碉堡在敌人进入射程后开火。⑤ 玩家基地供电正常。两辆犀牛来自独立的直接增援。
