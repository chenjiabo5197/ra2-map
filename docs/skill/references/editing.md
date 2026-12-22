# 红警 2 改图手册

适用项目里的盟军战役。命令在项目根目录用 PowerShell 运行。需要修改外来的手工地图时，先读[格式记录](format-notes.md)并保留输入文件。生成器读取 [allied.ini](../../../missions/allied.ini) 中的阵营、光照与基础设置，重新构造地形、对象和任务。克隆后可以直接生成，不需要任何原始地图。

## 共用生成和测试

从[新关清单](../../new-mission.md)选择组件。`python -m missions.build --list` 列出版本。以南湾大图为例，`python -m missions.build 1 --variant large --probe` 临时试跑，换成 `--verify` 只读已发布的地图，去掉 `--probe` 正式导出。旧命令保留。常规新关使用 [Campaign](../../../missions/core.py)、[Objectives](../../../missions/objectives.py) 和[默认简报](../../../missions/briefing.py)。

遇到地形、重建、经济错误先查 [checks.py](../../../missions/checks.py)，遇到编队、增援、胜负错误查 [order_checks.py](../../../missions/order_checks.py)。[生产](../../../missions/production.py)、[经济](../../../missions/economy.py)和[支援](../../../missions/defense.py)可分别配置。补车、护矿和占井不依赖越线警戒。启动生产不自动配置三档经济。工厂队和直接增援的出发点都使用 0–25。

用 `python -m unittest tests.test_modules -v` 测试各组件组合，`python -m unittest tests.test_golden -v` 遍历注册表、读回地图并比较字节数和 SHA-256。新增地图时检查 [GOLDEN](../../../tests/test_golden.py) 的关卡编号和版本键。旧成品头两行注释按原样保留，第二关也带第一关的旧注释。判断任务编号请读 `[Basic] Name`。新地图可自定义 `header`。

## 通用试验场

每轮设计前先查[已通过和待验证的项目](../../ROADMAP.md#实机结果与待验证项)。围绕本轮故障，主动挑选能共用一次操作且结果可区分的其他待测项。先安排自动演示，再安排玩家操作，最后才拆除其他项目依赖的设施。对照生产队列、资金、路线、触发标签和胜负条件，遇到会互相遮蔽结果的项目就错开时序或保留单测。无需凑固定数量。已通过的配置用自动化做回归，只有行为受改动影响或仍缺实机证据时再请玩家复测。反馈按版本和简报编号更新路线图，可复用做法同步到[设计知识库](../../mission-patterns.md)。

合测与单测共用一张 64 × 56 雪地小图。中间的河道通往东侧海域，唯一陆路是[三格宽木桥](format-notes.md#低木桥)。南岸预置两座机枪碉堡、两座光棱塔和四座电厂。玩家矿车开局采矿，北岸苏军常驻建造厂和核电厂。固定开局资金为玩家 16,000、苏军 40,000，关闭难度资金差额。每次只导出到 `新关卡/通用试验场/all01t.map`，同步更新简报和预览。

~~~powershell
python -m missions.build --lab                         # 恢复基础布置，无测试订单
python -m missions.build --lab --ai NAHAND NAWEAP     # 只加兵营、重工
python -m missions.build --lab miners                  # 自动销毁首批矿车，观察原生补造与卸矿
python -m missions.build --lab oil                     # 兵营请求一名工程师占井
python -m missions.build --lab intercept               # 预置兵营和重工，测一次过桥警报和桥头防守
python -m missions.build --lab economy                 # 第二轮，合测占井、采矿、补车、持续造车和过桥进攻
python -m missions.build --lab recovery                # 第三轮，合测补车、出击、补防和拆厂断产
python -m missions.build --lab restock                 # 第四轮，保持犀牛订单，检查 AI 组队前提
~~~

选择其中一条即可。末尾加 `--probe` 临时生成，已导出的图保持原样。用相同配置加 `--verify` 只读校验。换配置后需从盟军新战役重新开始，旧存档沿用原布置。测试结束可直接退出，或摧毁右上方核电厂。

优先让玩家直接观察。开局用[动作 16 和 112](https://modenc.renegadeprojects.com/Actions_%28maps%29/RA2YR)显示全图并定位观察区。占井看兵营和油井。交付过桥测试前，执行 `python -m missions.build --lab intercept`，再加 `--verify` 读回同一文件。简报应标有 `INTERCEPT`，开局北岸同时可见兵营和重工。只执行 `--lab` 会恢复无订单的基础布置，见[基础版实测](../../ROADMAP.md#实机结果与待验证项)。

- **观察过桥。** 事件 13 参数 15 派一辆盟军坦克从南岸出发，按南、北、南、北、南往返。若车辆未过桥，先查增援和移动脚本。桥上 12 格共用一个单次触发器，盟军首次进入时请求三名动员兵并播放 `WarningAlarm`。记录警报与兵营出兵各几次。听到警报但兵营无响应时，先查动作 4 的生产和组队。
- **观察防线。** [分批增援版实机通过](../../ROADMAP.md#实机结果与待验证项)。要给桥头防线提供两个可区分的目标，可用两个独立的事件 13 和两个单车小队，每队用动作 80 直接增援 `1,HTNK`。参数 180 从南桥头路点 19 出发，参数 270 从右侧雪地路点 22 出发，都向路点 3 移动。玩家确认两车先后到场、第二辆主动进攻、光棱塔切换目标、碉堡开火和供电正常。这两次增援不依赖过桥警报或重工生产。原来同队 `2,HTNK` 只看到一辆的原因仍未确定。

单测 `miners` 时，两辆起始矿车各有独立标签，在事件 13 参数 60 时用动作 32 销毁。可对照本地任务包 `058 / sov01t.map` 的载具定时销毁写法。没有额外的补造订单。确认新车卸矿后，手动击毁新车并撤回，继续看第二轮。实际销毁时刻、补造和卸矿仍待实测。

### 第二轮 AI 经济与自主生产

`python -m missions.build --lab economy` 导出后，用 `python -m missions.build --lab economy --verify` 读回。简报右上角应显示 `ECONOMY`。北岸有兵营、重工、矿厂和两辆矿车。玩家全程可以旁观。表中数字是事件 13 的计时参数，实际出厂时间还受引擎和生产队列影响。

| 简报编号 | 触发安排 | 实机看什么 |
|---|---|---|
| 1 | 参数 10 向兵营请求一名工程师，目标为路点 2 | 是否出兵、进入左侧中立油井并使其变红 |
| 2 | 开局两辆矿车执行 `Harvest` | 是否到北岸矿区采矿、回厂卸矿并再次出发 |
| 3 | 参数 360 自动销毁两辆初始矿车，原生目标为每矿厂两辆 | 重工是否自行补车，新车能否继续采矿和卸矿 |
| 4 | 参数 1080 首次请求一辆犀牛，随后每隔 360 再请求一辆 | 是否先后有至少两辆犀牛从重工开出 |
| 5 | 每辆犀牛经路点 1、19 过桥后攻击 | 区分厂门停留、桥上受阻、交火后被击毁 |

坦克订单按计时启动。即使补车失败也能继续观察坦克。工程师和犀牛都用动作 4 请求组队，关闭过桥拦截、直接增援和盟军自动过桥。补车依靠 `Harvester=1` 和 `HarvestersPerRefinery=2`，不下矿车组队单。[实机记录](../../ROADMAP.md#实机结果与待验证项)中第 1、2、4、5 项通过，坦克偏慢。第 3 项第一次见到一辆新车，再打掉后未见补车。保留 `economy` 作原生对照，`miners` 可隔离坦克订单单测。

### 第三轮补车补防与切断生产

导出 `python -m missions.build --lab recovery`，再运行 `python -m missions.build --lab recovery --verify`。简报右上角应为“第三轮 · 六项合测 / RECOVERY”。从盟军新战役开始，沿用上一轮北岸建筑、工程师、桥头路线和资金。[实机结果](../../ROADMAP.md#实机结果与待验证项)中 2、4、5、6 通过。首批车自动销毁后没有补车，1、3 未通过，其中第 3 项未达到满额观察条件。

先旁观初始矿车自动销毁，等新车卸矿、北岸守军到位。一次过桥，先看守军反应，再消灭整队守军和所有新矿车。让部队离开厂门和矿路，保留兵营、矿厂和重工。等补车和补兵都观察完，再拆重工。如果某一项迟迟没有出现，记下卡在哪一步，其他项目继续测。提前摧毁核电厂会结束试验。

| 编号 | 观察项目 | 如何判断 |
|---|---|---|
| 1 | 连续补车 | 初始两辆矿车各有独立的定时销毁标签，事件 13 参数 120。首次全损和手动打掉新车后，分别记录出厂数量、采矿、卸矿和再出发。 |
| 2 | 犀牛出击 | 首单参数从 1080 降到 360，后续从 360 降到 180。每单一辆，经路点 1、19 过桥。分开观察出厂和抵达间隔。单位造价及全局建造速度维持原值。 |
| 3 | 矿车数量 | 两辆都在场时再观察一段时间，检查是否出现第三辆，以及犀牛能否继续出厂。若始终未补到两辆，此项记为未能验证。 |
| 4 | 守军迎击 | 兵营派三名动员兵前往北岸集结点。玩家接近时先观察是否主动迎击，再消灭守军。没有过桥警报或越线增援。 |
| 5 | 兵营补员 | 在守军存活时观察是否堆兵，全灭后观察兵营是否再派三人回到集结点。不要堵住厂门。 |
| 6 | 拆厂断产 | 确认重工原先持续出车，最后拆掉唯一重工，再观察两个先前的出车间隔。已出厂的坦克到桥不算新造。没有重建节点或直接增援，正式关卡的重建另测。 |

第三、四轮共用 [MinerRestock](../../../missions/defense.py)。将原生补车的 IQ 门槛设为 6，高于本图 AI 的 5，以隔离原生补车。参考 `048 / all03u.map` 的本方持有条件和本地开关。用[本地 AI 触发器](https://modenc.renegadeprojects.com/AITriggerTypes)判断苏军自己的 `HARV` 数量小于 2，三档[显式启用](https://modenc.renegadeprojects.com/AITriggerTypesEnable)，权重固定为 5000。[TeamDelays](https://modenc.renegadeprojects.com/TeamDelays) 三档均为 300 帧。每队仅一辆，`Max=1` 限制同类队伍。矿车优先级 10、犀牛 5，不能据此认定补车请求已进入生产队列。不要把检查间隔当作出车间隔。

补车小队使用 `58,15` 移向己方苏军矿厂，编号取自[原版规则的建筑注册顺序](https://github.com/FreemanZY/Command_And_Conquer_INI/blob/master/Command%20%26%20Conquer%20Red%20Alert%28tm%29%20II/Rules.ini#L830-L847)，第 16 项从零起算为 15。参考[采矿脚本的卸矿风险](https://ra2map.github.io/posts/ts-platform-ai-tutorial)。发出移动指令后能否自行采矿、回厂卸矿并重新出发，须逐段观察。正式关卡没有启用此配置。

**兵营补防**　试验场使用 `Garrison('Bridge sentries',23,'NAHAND',((3,'E2'),),period=240)`，由动作 4 循环请求，`Max=1`。未指定 `period` 的正式关卡仍按 `600+60*i` 错开补防。兵营和重工分开生产，仍共用苏军资金。路点 18 在桥面上，守军改用北岸路点 23（UV 24,20）。读回校验检查周围 3 × 3 格空地，并模拟集结区占满后犀牛到南岸仍有通路。

### 第四轮矿车补造对照

第三轮矿车在事件 13 参数 120 时销毁，首辆犀牛参数 360 才下单。两种车共用一座重工，但犀牛由动作 4 直接请求组队，矿车依赖本地 AI 触发器。矿车全损到犀牛首单之间有空档，是否发出了矿车订单仍未知。事件 13 和 `TeamDelays` 计时单位不同，不能直接比较数值。

[原版规则样本](https://github.com/FreemanZY/Command_And_Conquer_INI/blob/master/Command%20%26%20Conquer%20Red%20Alert%28tm%29%20II/Rules.ini#L72-L75)启用 `UseMinDefenseRule=yes`，三档最低防守队数均为 1。按[最低防守队数规则](https://modenc.renegadeprojects.com/UseMinDefenseRule)，缺少 `IsBaseDefense=yes` 的队伍可能阻止 AI 选择其他自主组队请求。第三轮的桥头队由任务定时派遣，虽会迎击和补员，全部队型均未设置该标志。实际安装版本是否受此限制待对照。

导出 `python -m missions.build --lab restock`，再用 `python -m missions.build --lab restock --verify` 读回。`test_restock_changes_only_minimum_defense_rule` 核对与 `recovery` 相比，除版本注释外只新增 `[General] UseMinDefenseRule=no`。不改矿车、犀牛、守军及工程师的订单、资金、工厂或时序。

1. 新开局先旁观。记录首批车消失后最先出厂的车型。若连出三辆犀牛仍无矿车，可停止观察并记录，三辆仅用作本轮观察窗口。
2. 有矿车时看数量、卸矿、再出发和满两辆后是否停造。再手动击毁这批新车并撤回，保留重工和矿厂，观察第二轮补车。
3. 若两种车都出厂，说明原犀牛节奏下可以补车，仍可能存在排队延迟。若仍无矿车，再单独停掉犀牛订单，其他配置保持不变。`miners` 会同时改成原生补车，无法单独判断队列竞争。

扩展时先看 [trials.py](../../../missions/trials.py) 的 `PADS` 和 `CASES`，复用正式关卡的机制，每次只开启待测行为。用 `python -m unittest tests.test_modules.ProvingGroundTest -v` 检查桥面与通路、开局资金、底图一致、订单隔离和单一输出。实机通过后再进正式关卡检查联动。

## 第二关海峡封锁

[配置](../../../missions/mission02.py)和[验收记录](../../strait-blockade.md)独立于南湾。通过 `select(mission=2)` 取得注册项。正式地图名为 `all02s.map`，同内容的盟军新战役入口放入 `独立试玩/all01t.map`。预览已有成品时仍用 `ra2map.render_minimap`，避免覆盖手改。

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -B -X utf8 -m missions.build 2 --probe --suggest NAFLAK 42 46
& $python -B -X utf8 -m missions.build 2 --probe --add NAFLAK 40 45
& $python -B -X utf8 -m missions.build 2 --probe
& $python -B -X utf8 -m unittest discover -v
& $python -B -X utf8 -m missions.build 2
& $python -B -X utf8 -m missions.build 2 --verify
~~~

1. **试放与归属。** `--add` 仅修改临时实例，示例在西部重工附近试放防空炮。要保留则在本关定义 `outposts`。苏军按预览坐标 u 小于 72 归西部，其余归北部。三座 `TESLA` 绑定胜利目标，试放工具不额外添加。共用版本表、读回工具和难度检查分别在 [registry.py](../../../missions/registry.py) 与 [checks.py](../../../missions/checks.py)。
2. **船厂和出港。** 按[原版规则样本](https://raw.githubusercontent.com/coltlv1994/RulesChanged/72a4fea47cbf353950c5ef103771c4c6d9fb4ce1/RulesChangedWPFNET/Examples/rules.ini)区分 `GAYARD`、`NAYARD` 和陆地工厂。船厂用 4×4 保守占地，另验外圈两格全在可达深水中。先看舰船和港口是不是同一片水，再单独封住中岛另一侧，验证本侧航道有 5×5 净空。岸线不能算作深水。中岛要单独从岛上路点验连通，是否能上下艇需进游戏检查。
3. **路点与订单。** 西堤用 0→1→2→6，内航道 3→4→5，外航道 11→12→13，盟军援军 22→23。生产队通过 `Assault.via` 指定海上中继点，地面和空袭队留空。路点 15 的警戒带筛选深水，14 的警戒带筛选陆地。改地形后，封住警戒格并允许八方向移动，确认无法绕过警戒带。
4. **任务进度。** 先用 `TriggerIds.claim_block` 给船厂、线圈与反应堆分配标签，再注册胜负、增援和生产。变量 0–3 记录四个主目标，4–5 记录反应堆，6 记录盟军实验室。生产模块通过 `mission.lab_flag` 引用科技变量。按建筑标签回查事件 48 和动作 56，确认重建不会逆转胜利进度。目标和母港的标签不能互换。
5. **核验。** [verify02.py](../../../missions/verify02.py) 读取导出的地图，[test_mission02.py](../../../tests/test_mission02.py) 覆盖编号偏移、20 波、错误标签与航道阻塞。构建时先核验临时文件再发布。只在有意改图并看过新图后更新本关基线。

## 第一关选对版本

| 版本 | 配置类 | 命令参数 | `新关卡/` 下的输出目录 |
|---|---|---|---|
| 三线反击，两岸协同攻坚 | [CoordinatedFronts](../../../missions/fronts.py) | `--fronts C` | `01-雪原回声-三线反击-C` |
| 三线反击，屏蔽全局 AI 触发器 | [Fronts](../../../missions/fronts.py) | `--fronts A` | `01-雪原回声-三线反击-A` |
| 三线反击，允许全局 AI 触发器 | [GlobalFronts](../../../missions/fronts.py) | `--fronts B` | `01-雪原回声-三线反击-B` |
| 南湾大图，保留的机动反击版 | [GrandBay](../../../missions/grand_bay.py) | `--large` | `01-雪原回声-大地图防守反击` |
| 南湾小图 | [SouthBay](../../../missions/south_bay.py) | `--defense` | `01-雪原回声-防守反击` |
| 环湖公路 | [Mission](../../../missions/snow_echo.py) | 不带参数 | `01-雪原回声` |

六个目录内的地图都叫 `all01t.map`。`新关卡/all01t.map` 是早期样图。先确认用户说的版本及是否有手工改动。只预览时直接用 [render_minimap.py](../../../ra2map/render_minimap.py)，避免覆盖文件。复现时保留 `missions/`、`ra2map/` 和[依赖清单](../../../requirements.txt)。`新关卡/` 是 Git 忽略的本地目录，不要将代码写入其中。版本与输出目录统一在 [registry.py](../../../missions/registry.py) 注册，统一命令经 `lookup()` 解析，旧命令经 `select()` 解析，不要在各脚本里另写版本分支。

## 最短流程

本机使用 Windows、Python 3.13、`python-lzo`、Pillow 和微软雅黑。若没有 `.venv`，用本机的 Python 3.13 运行 `python -m venv .venv`，再用 `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`。已有环境直接执行以下命令。

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -B -X utf8 -m missions.verify_echo --large
& $python -B -X utf8 -m missions.probe_echo --large
~~~

`verify_echo.py` 检查**磁盘上的成品**，若尚无成品从第二条开始。`probe_echo.py` 将**当前源码**生成到临时目录，读回校验并统计初始苏军建筑，退出即清理。两者可能对应不同版本。修改源码后再跑一次试生成，通过后执行以下步骤。任一命令失败就先修复，避免把上次成功的图当成本次结果。

~~~powershell
& $python -B -X utf8 -m unittest discover -v
& $python -B -X utf8 -m missions.build_echo --large
& $python -B -X utf8 -m missions.verify_echo --large
~~~

[生成流程](../../../missions/pipeline.py) 在临时目录里生成、读回校验和画图，全部完成后逐个替换所选目录的同名文件。试生成和正式导出共用 [checked_generate](../../../missions/pipeline.py)。只改一版时，试放、生成和检查使用同一个版本参数。单元测试覆盖所有版本，无需版本参数。

## 试放苏军建筑

`--large` 固定有 92 座苏军建筑，另有 6 座中立精炼仓按难度转交。`GrandBay.outposts` 包含两次扩建的 52 个落点。下面是在成品上试放两座建筑的例子，不会修改正式文件。

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -B -X utf8 -m missions.probe_echo --large --suggest NAHAND 41 48
& $python -B -X utf8 -m missions.probe_echo --large --add NAHAND 39 46 --add NARADR 124 50
~~~

1. `41,48` 已有西岸重工。`--suggest` 在中心附近各方向 8 个预览坐标内找最多 6 个空位，避开保护区并尽量留周边净空。候选坐标只表示能放下建筑。改过其他数据后建议可能变化。
2. `--add` 可重复，组合使用会核验同一份临时地图。当前示例应报 94 座固定苏军建筑、6 波开局增援、11 条循环进攻订单、4 条补防请求和 2 支计时反扑。若同时使用 `--suggest`，工具只在试放后的布局上找空位，需要去掉 `--suggest` 才会跑完整检查。
3. 想保留时，把通过测试的元组如 `('NAHAND',39,46)` 写入所选类的 `outposts`，然后按最短流程导出。若该类只继承了空的 `outposts`，就在该类新增列表。已写入的坐标再次传给 `--add` 会报占用。
4. 需要搜一批空位时复用 [probe.py](../../../missions/probe.py) 中的 `candidates`。先对实例调用一次 `layout()`，为选中的候选调用 `mission.structure(RED,*site)` 占位，再找下一个。最后把整组传给 `trial(GrandBay, additions)` 验证。建议列表并不保证互相兼容。

`outposts` 在原建筑、树木和矿区选址之后、地表过渡之前落位，因此能保留随机分布。当前大图扩建前后的差异集中在 `Structures`、`IsoMapPack5` 和 `Russians House` 三段。最后一段随可重建建筑的增减更新。回归测试还检查 `v≥73` 的地形逐格不变。

## 按需求定位代码

| 目标 | 优先修改 | 关联检查 |
|---|---|---|
| 加普通苏军建筑，保留林矿 | `outposts` | 试放整组，看 `苏军据点.png` |
| 重新布置敌我基地和民房 | `defenses`、`base`、`neutral` | 这些位置先于随机散布，可能改变其他区域的树和矿 |
| 调兵与开局资金 | `armor`、`patrols`、`dogs`、`vehicles`、`infantry`、`credits` | `patrols` 会在 `u+1` 再放一名防空步兵。检查单位和建筑出口 |
| 改矿、树、可建区 | `deposits`、`forests`、`tree_zone`、`protected`、`expansion_plots` | 矿区元组为 `(u,v,半径,是否宝石)`。保护区限制随机散布，显式摆放仍需检查 |
| 道路、海岸、高地 | `highways`、`river`、`ridges`、`landscape` | 保留完整子格、岸线和高度。检查 `地形与资源.png`、`完整地图.png` |
| 改波次和反击援军 | `waves`、`reserve`、`approaches`、`points` | `GrandBay` 初始化时复制 `SouthBay` 的配置。只改大图时在 `GrandBay` 中覆盖，临时试验用新子类 |
| 改任务胜负、断援 | 第一关用 `Mission.register_objectives`，常规新关用 `Objectives` | 同步更新 `verify_echo.py` 的任务约束、`test_echo.py` 的破坏性样例、简报及关卡说明 |

### 坐标与占地

- 配置里用整张预览图的 `(u,v)`，向右和向下增大。大图 `LocalSize=(6,10,156,160)`。局部图左上格是 `(6,10)`，简报还带页边，不要直接用截图像素。`rm.pixels` 对应渲染中心，`ml.project` 把原始格投影回预览。
- `xy(u,v,mission.width)` 得到 `(u+v+1, width-u+v)`，`uv(p,mission.width)` 反算。省略宽度会按 84 计算，大图要传 168。包含半格的原始地形都要保留。地形、建筑、单位和路点共用原始格坐标。`[Structures]` 写的是占地起点，配置给的是摆放中心，交给 `foundation` 换算。
- 新增建筑类型时，先从对应游戏版本的地图或规则确认 ID。把保守逻辑占地加入 `ra2map.placement.FOUNDATIONS`，把预览尺寸加入渲染器 `FOOTPRINT`。两者允许不同，逻辑占地可包含出车空间。苏军试放类型还需补 `missions.probe.SUPPORT` 和 `build_echo.enemy_detail` 的图例。已有的唯一实验室和三座核反应堆走任务标签逻辑。
- 扩大地图要同时处理 `width/height/local`、地形覆盖范围、全部路点、建筑、矿区和预览裁切。密集格数是 `(2W-1)×H`，当前生成器要求 `W+H≤512`。南湾大图放大了可玩范围，入口和建筑占地保持原尺度。使用新尺寸时同步调整检查中的尺寸、通路范围和版面标注。

### 当前南湾任务约定

- 开局六波两路依次走 `0→1→2→11→6`、`3→4→5→11→6`。6 是单入口，11 是北岸汇合点。盟军援军走 `12→13`。98、99 在起始视野附近。7、8、9、10 对应西、东、北反应堆和实验室。
- `waves` 每项为 `(事件13参数, 出生路点, [(数量,单位ID), ...])`。参数控制触发时间，抵达时间还取决于行军和游戏速度。每波有独立的 `TaskForce`、`ScriptType`、`TeamType`。动作 80 叫援军，带防空履带车 `HTK` 的护航小队设置 `Full=no`，防止坦克被预装入车。本项目有相应反例测试。
- 反应堆毁坏后设置变量 0、1、2。小防守版用动作 54 关闭东西两侧尚未触发的对应波次。大图禁用动作 54，允许优先重建反应堆，所有订单继续。胜利要求三变量成立且玩家拥有实验室。事件 32 使用本项目原版建筑顺序中的索引 10，模组需复核。实验室被毁或玩家全灭判负。大图另有工厂订单，小图保留原六波模式。
- `verify_gate` 封闭入口后允许八方向、忽略地形装饰与边界，只让深水阻断，检查能否绕后。实际通路按四邻域避开悬崖、岸线、树和建筑。`wide_track` 验证北部三路及东西汇合前的 5×5 净空，入口窄口另验。地图连通和游戏内整队寻路要分开验证。

### 扩展波次并检查断援

1. 在临时子类里重新定义 `waves`，保留 `production`、`reserve` 和 `counterattacks`。南湾从西路 0 开始，和东路 3 交替，计时互不重复。盟军援军必须晚于最后一波。扩波时还要复核反扑与重工首单，给玩家留出反击窗口。
2. 调用 `checked_generate(临时路径, 子类)`，同时检查生成、压缩读回、路线及各版本的反应堆行为。命令行 `verify_echo --large` 核对正式大图配置。临时子类的时间表只在使用该类试生成时生效。
3. 用 `.\.venv\Scripts\python.exe -B -X utf8 -m unittest tests.test_triggers -v` 复现 10、11、20 波的编号边界。测试用的密集时间表只用于检查编号。正式版仍为六波。

开局增援、盟军援军和两支计时反扑都经过 `Campaign.triggers_for_mission` 调用的 [reinforcement](../../../missions/reinforcement.py)。带 `HTK` 时分别检查动作 80 的增援及动作 4 的生产队，确保 `Full=no`。反扑还要核对计时、出发路点和编组，避免两队误用同一个计时。

## 持续生产与补防

设计新关先看[三档经济目标](../../challenge-comparison.md#后续关卡的经济标准)。南湾使用 `Credits=200` 作为苏军的基础资金，按难度另发开局奖励。分析本地战役包时，用[对照命令](../../challenge-comparison.md#复现统计)生成逐关 CSV。分清触发器所属方、小队所属方和可能整方移交的基地。按触发器去重，同一条里的多次增援不等于多波进攻。

多套任务一起分析可用[批量比较](../../conquest-comparison.md#批量比较)。`--quick` 跳过地形与覆盖层解压，适合初筛。标签模式 2 下分别统计动作 4 和动作 7、80，混合触发器会同时计入两类，总数仍按 ID 去重。检查地图内 `[General]` 的难度修正，别从触发器的三个启用位直接推断经济。像《征服》第 9 关的空所属方只在国家项为空、仅有空 `NodeCount` 且未放置对象时略过。

大图用 [Production](../../../missions/production.py) 将 [GrandBay](../../../missions/grand_bay.py) 的订单写入地图。后续需要持久战的任务可沿用以下做法。

1. **先铺经济。** `NAREFN` 旁放可通行矿区，`HARV` 的任务字段写 `Harvest`，在矿区边缘留 `TIBTRE01` 钻井。`GrandBay.layout` 在原地形散布之后落位。检查矿车能否到矿、回厂，重工与兵营出口是否畅通。保留一笔启动资金，避免资源枯竭后靠无条件送钱维持压力。
2. **启动生产。** 本图苏军 `IQ=5`、`Credits=200`。从 `Countries` 读取 `Russians` 的索引，当前为 8。按项目本地战役的用法，在计时参数 0 发送动作 3、13、74。大图有 36 个重建节点。`verify_industry` 从实际建筑核算 `NodeCount`，逐项检查编号从 `000` 起连续、坐标唯一且对应原建筑、类型顺序符合[关卡设计准则](../../design-principles.md#二敌方的基地与重建规则用户-2026-12-20-明确)。实际重建和断电恢复顺序需试玩确认。
3. **分开增援和生产。** 前六波使用动作 80。后续动作 4 请求组队，使用 `Autocreate=yes` 和独立脚本，初始驻军的招募标志为 `1,0`。原大图及 A、B 版的 11 组、C 版的 13 组 `Assault` 各有首发和循环两个触发器。首单用动作 53 启用循环，循环用标签模式 2 和事件 13。常规攻击队 `Max=2`，重装、空袭和后期袭击队 `Max=1`。从动作 4 反查 `Reinforce=yes` 并排除循环订单，避免把定时工程师或磁能坦克误计为补防。
4. **按计时补防。** 南湾旧版的 `AITriggerTypes` 实测没有补员。当前每支 `Garrison` 用事件 13 定时发出动作 4，设置 `Max=1`、`Reinforce=yes`、`Autocreate=yes`。四支小队分赴路点 14–17，先移动到位，执行 `0,8` 选择基地威胁，再短暂警戒，以 `6,1` 回到第一行。试玩需观察队伍存活时是否重复出兵、被打光后是否补员。
5. **用反击控制强度。** 先调组队间隔、单队规模和矿距，再考虑提高科技。大图用 `test_production_and_reactor_timing` 推演单座、多座反应堆在首单前后被毁的情况。订单序列应保持一致。实机另测缺电和重建。另配 `counterattacks` 做计时反扑。当前大图另有北岭空袭。玩家首次拥有盟军实验室（事件 32、建筑索引 6）后设置变量 3 并揭示路点 16。变量 3 和计时 1890 共同控制首单，后续每 1200 再请求一艘基洛夫。变量 3 不参与胜负判定。新增路线要同步更新判定、计时测试、[据点图和简报](../../../missions/build_echo.py)。

### 三线反击对照实验

[Fronts](../../../missions/fronts.py) 继承 `GrandBay`，保留原来的六波、反扑时间、通路和矿区。`GlobalFronts` 只覆盖版本名与 `ignore_global_ai`。应用上述最短流程时替换版本参数。若正式目录有手工编辑，先单独留存。以下命令同时导出两张对照图。

~~~powershell
$python = '.\.venv\Scripts\python.exe'
foreach ($mode in 'A','B') {
    & $python -B -X utf8 -m missions.probe_echo --fronts $mode
    if ($LASTEXITCODE) { throw "试生成 $mode 失败" }
    & $python -B -X utf8 -m missions.build_echo --fronts $mode
    if ($LASTEXITCODE) { throw "导出 $mode 失败" }
    & $python -B -X utf8 -m missions.verify_echo --fronts $mode
    if ($LASTEXITCODE) { throw "校验 $mode 失败" }
}
~~~

1. **拆分所属方。** `owner_at` 按预览横坐标将苏军对象分给西岸 `Arabs`（u < 62）、北岭 `Russians`、东岸 `Confederation`（u ≥ 100）。`command_for` 单独负责路点归属，西岸 0、14，东岸 3、15，北岭 16、17。建筑和初始单位用 House 名，触发器和编队用国家名。每方单独启动动作 3、13、74，按国家索引发指令，检查同盟、工厂、科技和 `NodeCount`。每方重建只取本方建筑。两岸另加建造厂，对照图中 `NANRCT.Prerequisite=NACNST` 是该版本特例，见下方实测说明。
2. **分摊经济。** `depot_groups()` 每项为所属方、精炼仓类型、单次转交金额、固定仓数、全部坐标。三方基础钱按 3∶3∶4 分配，每方 1 座固定，普通和困难都加 1 座，困难再加 2 座。`PurifierBonus=50%` 全图共用。两岸用 `CAFARM02` 每次 3,000，北岭用 `CAFARM01` 每次 4,000。由于同类型共用规则，原村庄的 `CAFARM01` 换成 `CAHSE03`，防止误产生精炼收益。
3. **隔离补车条件。** 不给初始矿车挂标签，不下 `HARV` 组队单，保留 `Harvest`、`Harvester=1` 和 `HarvestersPerRefinery=1`。移除三座敌后油井和占井指令，保留原位置的地形散布禁区。`IgnoreGlobalAITriggers` 控制[全局 AI 触发器](https://modenc.renegadeprojects.com/AITriggers)，不要据此断言游戏一定会补车。`AITriggerTypesEnable` 列表和地图自己定义的 `AITriggerTypes` 要分开统计。
4. **追踪接战。** 只给两岸普通装甲和步兵队开 `AreTeamMembersRecruitable`，观察现有队员能否被调走。北岭每单 2 艘基洛夫，`Max=1` 限制同时存在的队数。首次越线时两翼各用动作 4 请求 3 辆犀牛，中路用动作 80 直接增援 2 辆天启，均不循环。用 `verify_support` 核查事件 1、格子、来源、所属方、脚本和动作类型。
5. **验证对照。** `test_global_ai_pair` 逐字节核对只有 `IgnoreGlobalAITriggers=yes/no` 不同。`test_independent_bases` 核对三处产业和兵种，`test_damaged_fronts` 注入错误。两图在同一环境分别新开局，按[复测清单](../../snow-echo.md#ab-复测)记录两轮补车和卸矿，区分补员、寻路和开火。

### 三线反击 C 版的联动

用 `--fronts C` 依次执行 `probe_echo`、`build_echo` 和 `verify_echo`。详见[玩法与复测](../../snow-echo.md#三线反击-c-版)。以下规则在 `CoordinatedFronts` 及通用生产模块中实现。

1. **两岸同步。** 东西两岸用不同所属方，相同首单和重复间隔。读回时沿动作 4 的小队 ID 找对应名称，结合事件核对时间。检查同一岸的地面订单是否会同时争同一条生产线。若两个首单时间差能被两个间隔的最大公约数整除，循环后必有发单时间重合。`verify_coordinated_orders` 单独检查此项，条件空袭、临时拦截和实际排队时间不在推算内。
2. **攻坚分工。** 主力先请求，V3 晚 45 刻独立成队，各自上限 1 队。重装轮的护航队晚 60 刻，保持 `Full=no`。检查本方雷达与重工。按[攻击目标表](https://modenc.renegadeprojects.com/ScriptTypes/ScriptActions)用 `0,7` 打防御、`0,6` 打工厂、`0,9` 打电厂、`0,3` 打矿车，再接 `0,1`。目标仍存在时，首条攻击指令可能继续执行。
3. **护矿。** 用 `mine_posts` 把 8 辆开局矿车分配给 6 个响应点。同一处的矿车共用一个单次标签，保持 `Harvest`。用[事件 44](https://modenc.renegadeprojects.com/Maps/Section%3A_Events)检查攻击方为玩家，动作 4 向矿车所属方请求护卫。核对路点 18–23 的可通行空间、归属与初始车位距离。A、B 不复用这些路点，原大图的 18–20 指向油井，绘制标注还要检查实际对象。`HarvestersPerRefinery=2` 是原生补车目标，护矿小队不造矿车。
4. **跨岸反扑。** 两岸首次越线时，本地生产请求与动作 56 一起发出。对岸用事件 36 读取对应局部变量并向本方工厂发单。两条信号紧随三个任务变量和空袭变量分配，不能参与胜负判定。检查每个信号只有一次写入、一个独立响应，反应方、目标及生产动作必须匹配。
5. **对比压力。** 用 `test_coordinated_assaults` 对照 A、C 的循环请求，`test_coordinated_responses` 验证护矿与跨岸订单，`test_damaged_coordinated_orders` 注入异常。实测时另记凑队、离厂、抵达、开火及相邻两轮间隔。若只看到工厂堆车，优先查科技、排队和出厂通路。

### 核电厂和矿车的判断依据

结合[本轮 A/B 实测](../../snow-echo.md#三线反击实机结果)，先确认实际加载的地图和游戏版本，再分别查规则、基地节点和任务订单。下面的[规则样本](https://github.com/coltlv1994/RulesChanged/blob/72a4fea47cbf353950c5ef103771c4c6d9fb4ce1/RulesChangedWPFNET/Examples/rules.ini)取自[作者注明的红警 2 1.006 版](https://forums.cncnet.org/topic/12172-self-made-rulesini-editor-some-questions/)，本轮未读取玩家游戏目录。

- **核电厂。** 原版 `[NANRCT]` 要求 `NATECH,NACNST`。原南湾 `--large` 不覆盖此字段。三线反击两版将其改为 `NACNST`，并把三家的核电厂都排在各自基地节点 `000`。据[基地节点指南第 1 节](https://www.sohu.com/a/586194565_121422451)和 [ModEnc](https://modenc.renegadeprojects.com/The_Prerequisite_System)，AI 按节点重建可以绕过科技前提。单独还原 `Prerequisite` 不能保证生效。排查时要固定重建清单，只改变该字段，分别观察无实验室时的重建行为。
- **基洛夫。** 先查地图里谁收到 `ZEP` 订单。两版的 `North air` 仅归 `Russians`，两岸没有此订单，也没有自己的 `NATECH`。玩家建造盟军实验室负责触发首单，区别于生产方科技树。
- **矿车。** `[IQ] Harvester=1` 控制[补造所需 IQ](https://modenc.renegadeprojects.com/Harvester)。`HarvestersPerRefinery` 决定[每厂目标车数](https://modenc.renegadeprojects.com/HarvestersPerRefinery)，原版样本为 2，A/B 都改为 1。西岸两厂对应 2 辆。数值 1 不代表只允许补一次。两版均无脚本补车队，不能靠调整 `--large` 的 `Replace miner` 优先级来解释这次现象。
- **复现第二轮损失。** 同一版、同一存档分两路观察同样长时间，一路保留两座矿厂，一路只拆一座。记录重工是否持续出坦克、两座重工各自出车时间、矿厂重建时间及新车能否卸矿。矿厂建成时[附带的矿车](https://www.modenc2.markjfox.net/FreeUnit)要单列。西岸有两座重工，[多工厂可能同时出同型车](https://bbs.ra2diy.com/forum.php?mod=viewthread&tid=16828)，不能凭两辆就认定有两次独立补车。若有条件，再固定资金和矿厂数量，单独暂停战斗编队请求以排查队列竞争。

### 排查滞留、占井与补车

以下是 `--large` 对应的试验方案。`verify_production` 和 `verify_support` 只保证导出的指令、编组和对象一致。复测结果记入[关卡说明](../../snow-echo.md#大图实机复测)。

- **出厂不动。** 从 `Actions` 的动作 4 顺着 `TeamType → Script / TaskForce` 查下去。区分重工出口被挡、队伍等人、等路点和没有攻击目标。[ModEnc](https://modenc.renegadeprojects.com/ScriptTypes/ScriptActions) 把 `0,0` 列为取消攻击，[中文 AI 教程](https://ra2be.com/zh/blog/ai-tutorial.html) 有不同解释，《挑战》也大量使用该指令。不能单凭它认定滞留原因。南湾采用 `0,1` 选择任意敌人。大图进攻队缩小编组，取消连续移动步骤，设置 `Full=no`、`Suicide=no`。磁能坦克、天启、基洛夫先用 `0,7`、`0,6`、`0,2`，后期袭击队先用 `0,3` 或 `0,9`，各自再接 `0,1`。专项目标仍存在时，队伍可能持续执行第一步。
- **基洛夫。** `ZEP` 独立成队，`Max=1`，不经过地面路点。试用 [CanPassiveAquire](https://modenc.renegadeprojects.com/CanPassiveAquire) 和 [OpportunityFire](https://modenc.renegadeprojects.com/OpportunityFire)。分别看离厂、飞行中投弹和对建筑轰炸，不能由两个开关推断会攻击所有路过的地面单位。
- **占井。** 苏军使用 `SENGINEER` 单独成队。`OnlyTargetHouseEnemy=no`，路点直接取中立 `CAOILD` 的建筑坐标，脚本 `1,路点号`。检查出兵、寻路、进入和所有权变化。当前每井只下单一次，没有脚本直接转交。
- **补车。** 尝试 [IQ 的 Harvester](https://modenc.renegadeprojects.com/Harvester) 和 [HarvestersPerRefinery](https://modenc.renegadeprojects.com/HarvestersPerRefinery)。另用 `TriggerIds` 为初始 `HARV` 各留一个标签，写入 `Units` 第 8 字段，事件 48 后用动作 4 请求一辆，优先级 10。红警 2 的采矿指令用 `11,10`，与泰伯利亚之日的编号不同。参考[采矿脚本的回厂风险](https://ra2map.github.io/posts/ts-platform-ai-tutorial)，一定要看到新车卸矿并继续出发。二次损失没有预置标签，需要单测原生补造。
- **越线。** 从 `GrandBay.alarm_lines` 取各路段，过滤树木、占地和不可通行格。`CellTags` 从格子编码指向 `Tags`，再关联事件 1。进入方索引取自 `Countries` 中的盟军，动作 4 的组队方是苏军。一段共用一个单次触发器。冰面 `ice` 也要覆盖，避开有初始守军的格子。`verify_support` 临时封住警戒格，允许斜走并忽略移动单位，检查从南湾入口是否还能到达任一补防点。用 `苏军据点.png` 核对三条橙线是否覆盖各路，再从存档分别通过，观察两辆天启能否到达和接战。

### 三档经济与测试

以下为 `--large` 的单基地规则。三线反击按上方对照实验分摊预算。

- `GrandBay.production.depots` 用地图局部规则给八座 `CAFARM02` 增加精炼功能。该类型只用于本关精炼仓。前两座预置为苏军，后六座初始中立，每座独占一个一次性标签。`place_depots` 在布局阶段经 `TriggerIds` 预留编号，`register_depots` 使用同一批编号，避免重置分配器。
- 按[触发器难度位](https://modenc.renegadeprojects.com/Triggers)的简单、中等、困难顺序，两个 `0,1,1`、四个 `0,0,1`。事件 13 在 0 时通过[动作 14](https://modenc.renegadeprojects.com/Actions_%28maps%29/RA2YR)转交对应建筑。每座用 `ProduceCashStartup=5000`，关闭周期产钱。玩家开局 8,000，苏军基础 20,000，预期转交 0 / 2 / 6 座，参考[任务难度控制](https://ra2map.com/posts/difficulty-control)。
- [精炼加成](https://modenc.renegadeprojects.com/OrePurifier)按每座 25% 推算。`verify_economy` 读回标签、国家索引、转交数量、难度位和奖励字段，核对三档目标。启动金发放、建筑归属和加成叠加需逐档新开局实测。若数量正确但金额不符，先分开检查转交奖励和卸矿加成。

`tests/test_echo.py` 只推演发单时间及停发逻辑。任务会受引擎寻路、生产队列、资金、规则版本及 AI 选队影响，试玩时按[大图实机复测](../../snow-echo.md#大图实机复测)记录矿车回厂、工厂出兵、守军损失后补防和后期到达时间。

触发器编号由 [TriggerIds](../../../ra2map/triggers.py) 统一分配。固定目标用 `claim`，波次与援军、生产、反扑依次用 `claim_block`。10、20、30 只是各组搜索起点，组内偏移和动作 53/54 的引用都要以实际分配结果为准。写段前用 `check`，`write()` 开头用 `check_sections()` 检查四段键与引用。改完跑[成品哈希测试](../../../tests/test_golden.py)，确认只有计划内的版本发生变化。

参考资料包括[任务中的矿车与招募](https://ra2map.github.io/posts/mission-tips)、[小队招募和数量限制](https://ppmforums.com/topic-44884/unit-recruitment-in-maps-and-ai/)、[AI 触发字段](https://www.modenc2.markjfox.net/AITriggerTypes)及[本地规则启用](https://www.modenc2.markjfox.net/AITriggerTypesEnable)。项目的具体时序与兵力以源码和导出地图为准。

## 外部任务包对照

用 `python -m ra2map.pack_survey --packs <任务包根目录> --out 新关卡\分析` 扫描原图，输出 `maps.csv`、`csf_labels.csv` 和 `summary.json`。要保留旧表时另选 `--out`。仅[地图索引](../../../data/pack-survey/maps.csv)入库，见[资料保存规范](../../artifact-policy.md)。

- **找地图**　`pack_survey` 跳过严格动作数校验，索引逐文件保留。汇总玩法时按地图 MD5 去重。防御、所属方和事件的口径见[任务包调查](../../mission-pack-survey.md)。精分循环增援、工厂请求和玩家行为用 [campaign_stats](../../../ra2map/campaign_stats.py)。
- **查提示**　先看 `summary.json` 的 `failures` 和 `text_actions`。按[格式记录](format-notes.md#从地图追到提示文字)从触发器读动作 11、103，按包名和原标签查文本。旧表查不到 `A01b` 或 `COOP:Camp1` 时，先用新版脚本重扫，再核对[同图不同译文](../../mission-pack-survey.md#按同包核对文字)。
- **查裁图缺目标**　筛 `动作类型` 中的完整编号 `40`，再查[分阶段范围](format-notes.md#分阶段改变范围)。用整图核对后段建筑与路线，`--local` 只显示开局范围。

## 定位问题与交付

| 现象 | 优先检查 |
|---|---|
| `occupied`、`ore or tree`、`terrain` | 报错同时给出原始 XY 和预览 UV。移动整栋建筑，再用 `--suggest`、`--add` 验证 |
| `land detour`、`convoy route too narrow`、`blocked crossing` | 查看水面是否延伸到地图外缘、路点和车队两侧的净空。检查实际地形，保留与需求相符的验证 |
| `isolated ore`、`unreachable` | 找被湖岸、建筑、悬崖或树围死的格子。比较旧版时留意固定随机种子也可能因调用次序变化而重新散布 |
| `wrong reinforcement cutoff` 或 `HTK escorts require Full=no` | 追踪动作指向的队伍、编组、路线与波次编号，检查修改是否影响其他版本 |
| 图和成品不一致 | 检查输出目录和最后一次生成的退出码。读回同一个文件，核对裁切、比例、`W` 和半格投影 |

看本次导出的图。`作战简报.png` 看路线和目标，`南湾防线.png` 看入口、油井及后方空间，`苏军据点.png` 看实际苏军建筑数量与位置，`preview.png` 是无标注可玩区域。给用户同目录的地图链接，默认在预览交付处停下。无需启动游戏或改写游戏目录。

记录新经验时写清适用版本、复现命令、改动入口、检查结果和剩余实测项。地图压缩、落点、连通、触发引用和胜利组合可离线验证。能否载入、岸线拼接、供电、矿车与坦克寻路、实际波次和胜负效果仍需游戏测试。
