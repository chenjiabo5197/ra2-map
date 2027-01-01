# 红警 2 改图手册

适用项目里的盟军战役。命令在项目根目录用 PowerShell 运行。需要修改外来的手工地图时，先读[格式记录](format-notes.md)并保留输入文件。生成器读取 [allied.ini](../../../missions/allied.ini) 中的阵营、光照与基础设置，重新构造地形、对象和任务。克隆后可以直接生成，不需要任何原始地图。

## 共用生成和测试

从[新关清单](../../new-mission.md)选择组件。`python -m missions.build --list` 列出版本。以南湾大图为例，`python -m missions.build 1 --variant large --probe` 临时试跑，换成 `--verify` 只读已发布的地图，去掉 `--probe` 正式导出。旧命令保留。常规新关使用 [Campaign](../../../missions/core.py)、[Objectives](../../../missions/mechanics/objectives.py) 和[默认简报](../../../missions/rendering/briefing.py)。

遇到地形、重建、经济错误先查 [公共校验](../../../missions/validators/common.py)，遇到编队、增援、胜负错误查 [orders.py](../../../missions/validators/orders.py)。[生产](../../../missions/mechanics/production.py)、[经济](../../../missions/mechanics/economy.py)和[支援](../../../missions/mechanics/defense.py)可分别配置。补车、护矿和占井不依赖越线警戒。启动生产不自动配置三档经济。工厂队和直接增援的出发点都使用 0–25。

用 `python -m unittest tests.test_modules -v` 测试各组件组合，`python -m unittest tests.test_golden -v` 遍历注册表、读回地图并比较字节数和 SHA-256。新增地图时检查 [GOLDEN](../../../tests/test_golden.py) 的关卡编号和版本键。旧成品头两行注释按原样保留，第二关也带第一关的旧注释。判断任务编号请读 `[Basic] Name`。新地图可自定义 `header`。

## 功能验证与排错流程

1. **先查资料。** 先读[已有实测记录](../../ROADMAP.md#实机结果与待验证项)和相关日志，再查引擎文档、社区讨论或公开源码。核对适用版本，区分原版 RA2、尤里的复仇和扩展引擎。
2. **再找成熟案例。** 从[地图设计知识库](../../mission-patterns.md)、[任务包调查](../../mission-pack-survey.md)或公开项目找同版本、同机制的例子。追查触发条件和实际执行路径。找不到可比案例时，标明哪些判断仍是假设。
3. **离线验证。** 优先回放已有日志、对比配置、跑相关自动化测试。改图时先用 `--probe` 试跑，导出后用相同参数加 `--verify` 读回。已有证据能回答的问题，不安排用户重跑。静态检查通过不能代替实机结果。
4. **最后实机确认。** 只验证离线无法判断的行为。开局前说明本轮要区分的原因、需要记录的数据、最少操作、通过标准和停止条件。按下方试验场顺序安排，优先自动演示。到达停止条件就结束本轮，把结果和未决问题记入实测记录。没有新证据或能区分不同原因的新方案时，暂停该路线，不反复换参数让用户重测。

## 通用试验场

所有功能实验共用这一个试验场。清理小图时保留底图、配置和历史记录。用户同意实验后，直接复用[试验场入口](../../../missions/trials.py)，在[配置目录](../../../missions/experiments/)中按主题选择或新增配置，保留已有选项。切换配置不需要再询问是否能使用试验场。

每轮设计前先查[已通过和待验证的项目](../../ROADMAP.md#实机结果与待验证项)，说明本轮实验的目标和观察方法。仅做离线检查时用 `--probe`，为下一局实测导出配置后自动执行[实机准备流程](#实机前核对游戏和地图版本)。

1. **小图先跑完整流程。** 写清目标、各环节的判据和停止条件。尽量让一局自动演示从触发到最终效果的全过程。例如一艇三车从生产到登陆进攻，同局按编号核对出厂、装载、渡河、卸车和接敌。成功就推进下一项。额外观察共用操作时，先检查队列、资金、路线、触发标签和胜负条件能否独立判断。
2. **失败再拆解。** 先用日志找出最早异常，保留通过的环节。前提未发生时，依赖它的后续行为记为“未能验证”。例如车辆未出厂时，不能判断是否能登艇。优先离线回放，仍需实机区分原因时，只改一个相关条件做对照。修复后回到完整配置复验。
3. **正式大图。** 小图完整流程通过后，再按关卡清单验收长距离行军、多据点协同、难度节奏与胜负。遇到新故障，先把出问题的环节拆回小图排查。

先安排自动演示，再安排玩家操作，最后才拆除其他项目依赖的设施。已通过的配置优先用自动化回归，只有行为受改动影响或仍缺实机证据时再请玩家复测。按版本和简报编号把反馈写入[对应的试验条目](../../experiments/README.md)。结论改变当前决策时更新[路线图](../../ROADMAP.md)，可复用做法同步到[设计知识库](../../mission-patterns.md)。

单测与合测共用一张 64 × 56 雪地小图。中间的河道通往东侧海域，唯一陆路是[三格宽木桥](format-notes.md#低木桥)。南岸预置两座机枪碉堡、两座光棱塔、四座电厂和八辆灰熊。按[攻防节奏](../../design-principles.md#一防守反击的节奏)保留原布防对照，优先观察 AI 能否进攻、迎击和反扑。玩家矿车开局采矿，北岸苏军常驻建造厂和核电厂。玩家开局 16,000。苏军资金按配置分配，详见各版本简报。关闭难度资金差额。每次只导出到 `新关卡/通用试验场/all01t.map`，同步更新简报和预览。

**[按配置查试验步骤、停止条件与实测记录](../../experiments/README.md)**。这里以 `powercombo` 为例。运行 `--list` 查看配置名。单独使用 `--lab` 会恢复无测试订单的底图，`--lab --ai NAHAND NAWEAP` 可在底图上加装兵营和重工。

~~~powershell
python -m missions.build --list
python -m missions.build --lab powercombo --probe
python -m missions.build --lab powercombo
python -m missions.build --lab powercombo --verify
~~~

末尾加 `--probe` 临时生成，已导出的图保持原样。用相同配置加 `--verify` 只读校验。换配置后需从盟军新战役重新开始，旧存档沿用原布置。测试结束可直接退出。除 `power` 和 `powercombo` 外，也可摧毁右上方核电厂结束试验。

扩展时先看 [common.py](../../../missions/experiments/common.py) 的 `PADS` 和[注册表](../../../missions/experiments/__init__.py)的 `CASES`，复用正式关卡的机制，每次只开启待测行为。用 `python -m unittest discover -s tests -p "test_trials_*.py" -v` 检查桥面与通路、开局资金、底图一致、订单隔离和单一输出。实机通过后再进正式关卡检查联动。

### 实机前核对游戏和地图版本

为下一局实测准备地图时，助手自动完成换图和记录准备，无需等待用户看图确认或另行要求替换。游戏由用户启动。仅生成、预览或离线检查时不改游戏目录。

- 用对应版本的 `--verify` 读回成品。用 `ra2map.ra2process.game_image()` 定位并核对原版游戏。核验通过后，若游戏入口地图缺失或与成品不同，直接写入本轮成品，**不备份旧图**。读回游戏目录中的文件，确认与成品逐字节一致。已有历史备份保留。
- 检查[记录器](#原版战役自动记录)进程与 `新关卡/运行记录/状态.txt`。正常运行时复用，未运行时在项目根目录后台启动 `.venv\Scripts\pythonw.exe -B -X utf8 -m ra2map.live`，确认状态持续更新。告诉用户新战役入口、测试动作和结束条件。
- 连续实测时，用户告知测完或要求分析后，由助手执行下节的 `--stop` 并按时间和本局定义选取日志，分项核对结果。只在日志无法判断时补问现场现象。先核验刚测的入口和成品，记完本局结果再换图。根据实测证据和[当前顺序](../../ROADMAP.md#当前实测顺序)直接准备下一项，完成试生成、导出、读回、换图与重新开录，在同次回复中给出本局结论和下一局简报。无需等用户再说“继续”。用户要求暂停或只分析时不换图。

排查版本不符时再核对以下信息。

1. 先从实际启动的快捷方式确认目录。原版 `Ra2.exe` 对应 `game.exe`，尤里使用 `gamemd.exe`。核对同目录 `launcher.txt` 的补丁号与 `except.txt` 的 `Internal Version`，注意崩溃文件的时间。原版 1.006 样本的 Windows 文件版本显示 1.08。单独出现 `rulesmd.ini` 或 `ra2md.csf` 无法确定运行的引擎。
2. 只读查看游戏目录 `all01t.map` 首行的试验名。和项目成品比较文件哈希，必要时用 `missions.pipeline.checked_generate` 在临时目录生成对应的 `missions.trials.configure(case)` 版本，逐字节核对。项目的 `--verify` 默认检查项目输出。游戏目录和项目成品可能同名不同版，旧存档也可能来自之前的地图。
3. [原版存档核对](format-notes.md#原版单人存档的只读核对)已在一份第三轮存档中确认 11 条地图触发器、4 组小队与脚本、1 条本地 AI 规则的编号和名称。可用来排查补车规则是否随局保存。验证是否实际出车仍按[补车排查](../../experiments/economy.md#定位补车卡在哪一步)操作。

### 原版战役自动记录

**尽量用一局回答相关问题。** 实测前先核对本轮要用的字段能否一起采集，尤其是订单定义、小队、在造编号、出厂车辆、载矿量和资金变化。日志太大时优先保留可离线复查的压缩采样，按帧和对象筛选输出。分析缺字段时先尝试从已有 `.r2log` 重新解码。确实没有采到时，写清缺失的数据和它能区分的原因，再决定是否需要补测。

仅用于已校准的 Windows 原版 1.006 单人战役。进入游戏前双击项目根目录的 [开启RA2记录.cmd](../../../开启RA2记录.cmd)，也可以在游戏中途开启。此后按平时的方式启动游戏，进入新战役或读档都不需要手动保存。退出游戏后保持等待。双击 [停止RA2记录.cmd](../../../停止RA2记录.cmd) 结束等待。默认从注册表定位游戏，项目不会安装插件、改写游戏或设置系统自启。前台排错可运行以下命令，找不到安装位置时在第一条命令后追加 `--game "原版安装目录"`。

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m ra2map.live
.\.venv\Scripts\python.exe -B -X utf8 -m ra2map.live --stop
~~~

1. 看 `新关卡/运行记录/状态.txt` 的时间、游戏帧、文件大小和异常。等候游戏约每 1.5 秒检查一次。战役推进时目标每 0.05 秒一次，大图根据读取开销降低频率。重复启动会自动退出多余实例。游戏帧不变时不重复写，退出战役、换地图、玩家对象改变或帧数回退会分文件。旧版日志、开局前和中途开启之前的状态不会补录。
2. 先看同名 TXT 里的**本局定义**。同名地图在磁盘上可能已换版。核对地图事件、动作 4 请求的小队编号、兵种、脚本以及 AI 规则中的矿车小队，再看触发器实例变化和活动小队。定义存在、实例消失、工厂排队、出现当前产品和在场是不同证据。不要由此断言已触发几次、引擎拒单或原生补车一定生效。
3. 在 CSV 按所属方、帧、重工和车辆编号核对。先看初始标签和损失，再看逐厂队列参考、在造编号和进度，最后核对同编号在场、血量、任务、小队、矿槽、目的地及矿厂血量。非玩家盟友也在统计内。尚在生产的车辆排除在在场统计外。检查同格停留前后的矿槽、任务、离开和全阵营账目。即使造车扣款同时发生，也可用相邻样本的现金差额加累计支出增量检查其他净变动。油井、奖励、退款等也会改变结果。
4. 先看相邻采样帧差、一次采样跨过多少帧、期间读取失败次数和扩展缺读。基础对象不一致时跳过并留下失败提示，扩展项读取异常时保留基础行，缺读不作零处理。没有读取失败也可能错过采样间的短暂动作。可用[格式说明](format-notes.md#原版战役实时采样)和[测试](../../../tests/test_live.py)复核。

**离线回放。** 新版同名 `.r2log` 只保存在本地，含已采集游戏对象的数据及本局引用。默认只看变化与同格停留至少 60 帧的片段，此门槛只用于筛选。第二条命令里的编号和帧区间按第一条的输出替换。只查看旧日志时按测试时间指定文件，避免误选重启后的单帧记录。

~~~powershell
$log = Get-ChildItem -LiteralPath '新关卡/运行记录' -Filter '*.r2log' | Sort-Object Name -Descending | Select-Object -First 1
.\.venv\Scripts\python.exe -B -X utf8 -m ra2map.live_report $log.FullName
.\.venv\Scripts\python.exe -B -X utf8 -m ra2map.live_report $log.FullName --start 5000 --end 6000 --miner 1019056 --verbose
~~~

若要验证新字段，用 `live_report.replay(path)` 遍历采样，按同帧 `row.records` 内已有的对象字节重新解码。压缩记录不含完整存档，也没有全局指令流水。可用空间低于 512 MiB 时本局停止写压缩文件，状态和 TXT 会警告，仍尝试写 CSV 和 TXT。不自动删除旧记录。

**识别一次返厂却未卸矿。** `unload` 旧 CSV 的普通矿读数始终为零，需用校正后的回放程序读取同名压缩文件。先按编号找同一辆车进入、离开矿厂格时的载量，再核对任务、矿厂关联和资金。实测有车以 34 单位进出，任务从 7 变为 2，未入账。补满后任务从 7 变为 16，40 清零，当次或下一次采样才观察到资金增加。不要用停靠位置或全阵营入账单独判断某辆车是否交矿。

#### 南湾进攻回放

先用地图哈希和开局资金定位[南湾版本](../../snow-echo.md#进攻结论与复验顺序)。保留同一局的原始帧号，计时参数换算成帧时乘 15。对照顺序如下。

1. **分支。** 查两轮磁能队的出发、到位、超时和截止。按小队实例区分先遣、天启、超时支援与常规双 V3。只把实际出现的队伍纳入满编统计。
2. **出车。** 按所属方和车号连接在造、首次在场、入队和转队。缺车时同时查重工是否完好、是否有在造车、资金和电力。车已在场仍需核对兵种和在队人数。
3. **接战。** 依次记录满编、抵近入口、首次指向玩家目标和目标血量。比较同一采样内地面队与飞艇是否同场。另查小队消失后 90 帧内目标血量，记录提前结束要注明观察不足。

以下命令用于已有本地回放工具、成品与日志的开发工作区。仅有本次文档快照时，可按上面的判据复核已有记录。参考图取[协同进攻版](../../snow-echo.md#整局进攻与天启延误)或[驻军独立版](../../snow-echo.md#驻军独立版)项目成品。手动指定本局日志，避免读错记录。

~~~powershell
python -m missions.sortie_report 新关卡/运行记录/RA2-20270101-191746-915907.r2log --variant rich-assault
~~~

对照局使用 `--variant rich-sortie` 和对应日志。工具先比对动作 4 进攻队的编制、脚本和所属方。相同定义无法区分驻军标志，要结合当局入口版本和初始资金。按实例连续出现的区间区分各轮，成员用同一采样的 +1220 引用，排除在造车辆。人数一致且兵种逐项相符才记满编。+552 只认同次快照中已识别且属于玩家的目标。只统计观测时仍在队的车，转队后的单车轨迹另查。

工具按所属方、车型和原始坐标匹配首样本中的 28 辆驻军，后续按车号查是否引用可识别的同方小队。中途开录或匹配不足时仅对已匹配的车有效。另列本方第一次在造对应车型、两支队伍中首次见到该车型的帧号、第一队满编相对第二队首见的早晚。首次在造可能由其他订单引起。缺少某轮天启先查是否走了双 V3，先后同帧则保留未知。

默认 `--radius 8` 按 XY 格心与路点 6 的距离判定抵近。有在队地面车与飞艇同一采样进入范围才记为同场。改变为 6、10 复核边界。V3 可以在远处攻击。未抵近、未满编、未命中要分项记录，另查目标编号和血量，避免把解散后的延迟伤害漏掉。

#### 海军回放与排错

CSV 末尾单列船厂数、船厂状态及排队参考、在造舰艇及进度、在场舰艇。“在场车辆”已汇总全部载具，勿再加一次舰艇数。用 `--verbose` 按所属方、舰型和编号关联生产与航迹。[字段与实测样本](format-notes.md#运输与复产的回放判据)可用于交叉核对。

| 现象 | 先查哪些证据 | 可比记录 |
|---|---|---|
| 排队为空 | 核对在造编号和连续进度。海蝎在造进度上升时，连续五次采到排队列表为空 | [开工、下水与离港](../../experiments/naval.md#shipyard-记录) |
| 旧舰再次出港 | 按编号区分返修和新造。受损海蝎曾回厂修满后再出海 | [混编绕岛](../../experiments/naval.md#isleraid-记录) |
| 重建后疑似复产 | 先看旧厂消失、新厂编号和原址落位，再查新厂关联的在造编号与同号舰艇。新厂曾在 (0,0) 满血出现，落位后耗电才由 125 回到 145。建设节点填船厂左上角，不填镜头路点 | [原址重建](../../experiments/naval.md#yardrebuild-记录) |
| 船厂被毁后运输艇不接车 | 查首航损伤、返航落点、维修目的地及拆厂时刻。满血艇在船厂消失后仍曾运送三辆新车。已有运输艇再登陆不能证明船厂复产 | [受损旧艇](../../experiments/naval.md#yardcut-记录) · [满血旧艇](../../experiments/naval.md#yardclear-记录) |
| 船厂在场却没有新舰 | 查每轮计时、小队、在造编号和支出，再查同一方的登陆队是否缺车。保留生产请求时五支舰队空编，只取消后续登陆请求后第二批军舰出港 | [拆重工](../../experiments/naval.md#landcut-记录) · [取消后续登陆](../../experiments/naval.md#landonce-记录) |
| 攻港目标消失后仍有舰艇开工 | 核对已有请求、旧舰离队和新舰入队编号。联合袭电时已空编的第三队在失港后接收三舰。存续对照中前两批仍在接战时已造第三批。仅存续对照使用 `GAYARD.Strength=6000` | [联合袭电](../../experiments/naval.md#coastpower-记录) · [船厂存续](../../experiments/naval.md#yardhold-记录) |

按艇号复核每轮载员数和首位引用，再按车号对齐出厂、装船、南岸归队和目标变化。舱内车辆可能保留装船位置，首位引用也无法代表完整名单。原艇可能在返航途中提前加入下一队。参见[共用船厂](../../experiments/naval.md#searaid-记录)和[混编满载](../../experiments/naval.md#landv3-记录)。

#### 编队回放方法

以下为 2027 年 1 月 1 日本地记录器扩展的核对方法。原始记录只保存在本地。记录器扩展未随本次文档提交。可先用 `python -m ra2map.live_report --help` 核对本机支持的参数。

- **多机。** 按队号、实例和首次观测帧区分编队，再按机号跟踪生命、位置和过线时间。同帧有常规和额外采样时只保留常规记录。只有观测到满编、机体总数等于计划数、每架都经过测量截面，才能计算整队平均间隔。过线时窗重叠时保留逐架范围，离场后继续核对目标是否延迟掉血。见[八机记录](../../experiments/air.md#八机防空对照)。
- **整关。** 先核对当局入口地图摘要、阵营初始资金、小队编制和脚本。小队实例地址可能复用，不能跨解散时段直接合并。人数和车型都对上才记满编。进入南岸路点 6 周围 8 格只记抵近，命中还需目标生命变化等证据。

#### 车辆编组回放

本地扩展 `ra2map.live_report` 的 `--unit-teams HTNK HTK APOC` 选项可列出犀牛、防空履带车和天启的归队变化。按所属方、车型和车号对照工厂在造记录，排除尚未出厂的车辆。

| 相邻采样 | 记法 |
|---|---|
| 未编队 → 有队号 | 观察到入队。结合先前在造编号确认是否为新车 |
| 两端在队，队号或实例不同 | 记一次在队变更，另记原队实例是否仍可见 |
| 车辆不在场、所属方不符或小队引用缺失 | 中断比较，不跨缺口推断转队 |

“在队变更”按次数汇总。按车号另做去重后才能报告车辆数。原队消失时需保留解散后重新编队的可能。比较[北桥头四局](../../experiments/garrison.md#攻防分队对照)与[南湾整局](../../snow-echo.md#攻防分队)时，同时记录补防到岗和进攻队到场，避免把转队等同于退出进攻。

### 只读分析原版存档

在项目根目录使用装好 [requirements.txt](../../../requirements.txt) 的 Python 环境。以下命令中的路径为示例。`--map` 可选，优先使用开局时实际加载的地图。按时间先后给出同一局的两份存档即可查看净变化。文件可以放在游戏目录，工具只读输入。

~~~powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B -X utf8 -m ra2map.savecheck .\开局.sav --map .\all01t.map
& $py -B -X utf8 -m ra2map.savecheck .\矿车全损.sav --compare .\等待后.sav --map .\all01t.map
& $py -B -X utf8 -m ra2map.savecheck .\等待后.sav --json
~~~

1. **先核对版本。** [savecheck](../../../ra2map/savecheck.py) 返回 0 表示读取成功且所选检查未发现冲突，1 表示对照图有差异，2 表示无法解析或两份存档不可比。校验覆盖地图触发器编号与名称、图内符合条件的单矿车队和脚本。仅有全局规则差异的地图仍可能通过。两份存档同名同定义也不保证来自同一局。
2. **再看矿车和重工。** 已有[自动记录](#原版战役自动记录)时直接查全损和生产前后的数据。旧存档可按 XY、初始标签和所属方核对矿车。工厂引用的车辆从有坐标车辆中排除。未识别出在造项时，仍可能有排队或等待组队。启用标志不代表触发次数。判断卸矿和再次出发仍需实机观察。
3. **区分定义和出车。** 第三轮开局样本中的两辆 `HARV` 均带原标签，无法推断全损后是否补车。存档的 `Soviet Miners` 与地图的 `Restock miners` 均关联 `58,15`，同时保存两套定义不代表都启用。另两份同场景样本可比较，后一份有 4 条重工关联 `APOC` 的记录。这里只验证了[存档格式](format-notes.md#原版单人存档的只读核对)和引用关系，未做游戏画面对照。

### 辅助检查与日志

- **离线复核。** 在独立的 [ra2py 源码目录](https://github.com/32live/ra2py/tree/4b447ccc863a12ad6a65c7d5cd5721cdcc48d903)运行 `python -m ra2py.tools.lint 地图路径` 和 `python -m ra2py.tools.semdiff 旧图路径 新图路径`。未加载游戏规则的基础检查在 `miners`、`economy`、`intercept`、`recovery`、`restock` 上均无报错或警告。后两版仅差 `UseMinDefenseRule=no`。在临时副本中改成不存在的脚本能报错，关闭补车 AI 规则却不会报错，本项目 `--verify` 能查出两项。工具仅用于交叉检查，无需安装到项目。其[实机脚本](https://github.com/32live/ra2py/blob/4b447ccc863a12ad6a65c7d5cd5721cdcc48d903/ra2py/tools/gametest.py)依赖 CnCNet YR、Ares、Phobos 和 Proton。
- **版本限制。** [原版 RA2 的 `-MPDEBUG`](https://modenc.renegadeprojects.com/Red_Alert_2#EXE_Switches)面向多人同步。下列工具面向《尤里的复仇》，本项目未接入或实机验证。[ObjectInfo](https://github.com/handama/ObjectInfo/blob/9f9cdbe13b343b7f6f089792c8443058b36554ba/src/ObjectInfo.cpp#L2053-L2057) 的 `Log Trigger Execute` 可向已开启的日志写入地图触发器的帧号、ID 和名称，界面可查看[当前生产项目、进度和资金](https://github.com/handama/ObjectInfo/blob/9f9cdbe13b343b7f6f089792c8443058b36554ba/src/ObjectInfo.cpp#L1292-L1306)。[Ares](https://ares-developers.github.io/Ares-docs/ui-features/keyboardcommandshotkeys.html) 可按键导出 AI 权重和基地计划。[Phobos](https://phobos.readthedocs.io/en/latest/Miscellanous.html#save-variables-to-file) 可用 `SaveVariablesOnScenarioEnd=true` 在任务结束时保存变量。试验场共用文件名，按版本分开留存。以上记录均不能单独证明 AI 接受了某张订单。

## 第二关海峡封锁

[配置](../../../missions/levels/strait_blockade.py)和[验收记录](../../strait-blockade.md)独立于南湾。通过 `select(mission=2)` 取得注册项。正式地图名为 `all02s.map`，同内容的盟军新战役入口放入 `独立试玩/all01t.map`。预览已有成品时仍用 `ra2map.render_minimap`，避免覆盖手改。

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -B -X utf8 -m missions.build 2 --probe --suggest NAFLAK 42 46
& $python -B -X utf8 -m missions.build 2 --probe --add NAFLAK 40 45
& $python -B -X utf8 -m missions.build 2 --probe
& $python -B -X utf8 -m unittest discover -v
& $python -B -X utf8 -m missions.build 2
& $python -B -X utf8 -m missions.build 2 --verify
~~~

1. **试放与归属。** `--add` 仅修改临时实例，示例在西部重工附近试放防空炮。要保留则在本关定义 `outposts`。苏军按预览坐标 u 小于 72 归西部，其余归北部。三座 `TESLA` 绑定胜利目标，试放工具不额外添加。共用版本表、读回工具和难度检查分别在 [registry.py](../../../missions/registry.py) 与 [公共校验](../../../missions/validators/common.py)。
2. **船厂和出港。** 按[原版规则样本](https://raw.githubusercontent.com/coltlv1994/RulesChanged/72a4fea47cbf353950c5ef103771c4c6d9fb4ce1/RulesChangedWPFNET/Examples/rules.ini)区分 `GAYARD`、`NAYARD` 和陆地工厂。船厂用 4×4 保守占地，另验外圈两格全在可达深水中。先看舰船和港口是不是同一片水，再单独封住中岛另一侧，验证本侧航道有 5×5 净空。岸线不能算作深水。中岛要单独从岛上路点验连通，是否能上下艇需进游戏检查。
3. **路点与订单。** 西堤用 0→1→2→6，内航道 3→4→5，外航道 11→12→13，盟军援军 22→23。生产队通过 `Assault.via` 指定海上中继点，地面和空袭队留空。路点 15 的警戒带筛选深水，14 的警戒带筛选陆地。改地形后，封住警戒格并允许八方向移动，确认无法绕过警戒带。
4. **任务进度。** 先用 `TriggerIds.claim_block` 给船厂、线圈与反应堆分配标签，再注册胜负、增援和生产。变量 0–3 记录四个主目标，4–5 记录反应堆，6 记录盟军实验室。生产模块通过 `mission.lab_flag` 引用科技变量。按建筑标签回查事件 48 和动作 56，确认重建不会逆转胜利进度。目标和母港的标签不能互换。
5. **核验。** [海峡封锁校验](../../../missions/validators/strait_blockade.py) 读取导出的地图，[test_mission02.py](../../../tests/test_mission02.py) 覆盖编号偏移、20 波、错误标签与航道阻塞。构建时先核验临时文件再发布。只在有意改图并看过新图后更新本关基线。

## 第一关南湾防线

第一关默认使用[南湾大图](../../../missions/levels/grand_bay.py)。`python -m missions.build 1` 和 `python -m missions.build_echo` 都输出到 `新关卡/01-雪原回声-大地图防守反击/all01t.map`。旧命令的 `--large` 参数仍可用。[AI 富资金版](../../snow-echo.md#ai-富资金版)用 `python -m missions.build 1 --variant rich-start`，支持同样的 `--probe` 和 `--verify`。

先确认成品是否有手工改动。只预览时直接用 [render_minimap.py](../../../ra2map/render_minimap.py)，避免覆盖文件。复现时保留 `missions/`、`ra2map/` 和[依赖清单](../../../requirements.txt)。`新关卡/` 是 Git 忽略的本地目录，不要将代码写入其中。版本与输出目录统一在 [registry.py](../../../missions/registry.py) 注册，构建命令通过 `lookup()` 解析，旧构建命令也转到统一入口，不要在各脚本里另写版本分支。

## 最短流程

本机使用 Windows、Python 3.13、`python-lzo`、Pillow 和微软雅黑。若没有 `.venv`，用本机的 Python 3.13 运行 `python -m venv .venv`，再用 `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`。已有环境直接执行以下命令。

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -B -X utf8 -m missions.build 1 --verify
& $python -B -X utf8 -m missions.build 1 --probe
~~~

`--verify` 检查**磁盘上的成品**，若尚无成品从第二条开始。`--probe` 将**当前源码**生成到临时目录，读回校验并统计初始苏军建筑，退出即清理。两者可能对应不同版本。修改源码后再跑一次试生成，通过后执行以下步骤。任一命令失败就先修复，避免把上次成功的图当成本次结果。

~~~powershell
& $python -B -X utf8 -m unittest discover -v
& $python -B -X utf8 -m missions.build 1
& $python -B -X utf8 -m missions.build 1 --verify
~~~

[生成流程](../../../missions/pipeline.py) 在临时目录里生成、读回校验和画图，全部完成后[更新内容有变化的文件](../../../ra2map/publication.py)。若替换时发生文件占用等写入错误，会尝试恢复本次已替换的文件。海峡封锁的 `--verify` 还会对比战役和独立试玩入口。试生成和正式导出共用 [checked_generate](../../../missions/pipeline.py)。只改一版时，试放、生成和检查使用同一个版本参数。单元测试覆盖所有版本，无需版本参数。

## 试放苏军建筑

`--large` 固定有 92 座苏军建筑，另有 6 座中立精炼仓按难度转交。`GrandBay.outposts` 包含两次扩建的 52 个落点。下面是在成品上试放两座建筑的例子，不会修改正式文件。

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -B -X utf8 -m missions.build 1 --probe --suggest NAHAND 41 48
& $python -B -X utf8 -m missions.build 1 --probe --add NAHAND 39 46 --add NARADR 124 50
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
| 改波次和反击援军 | `waves`、`reserve`、`approaches`、`points` | 在 `GrandBay` 中修改，临时试验用新子类 |
| 改任务胜负 | 第一关用 `GrandBay.register_objectives`，常规新关用 `Objectives` | 同步更新 [南湾校验](../../../missions/validators/grand_bay.py)的任务约束、`test_echo.py` 的破坏性样例、简报及关卡说明 |

### 坐标与占地

- 配置里用整张预览图的 `(u,v)`，向右和向下增大。大图 `LocalSize=(6,10,156,160)`。局部图左上格是 `(6,10)`，简报还带页边，不要直接用截图像素。`rm.pixels` 对应渲染中心，`ml.project` 把原始格投影回预览。
- `xy(u,v,mission.width)` 得到 `(u+v+1, width-u+v)`，`uv(p,mission.width)` 反算。省略宽度会按 84 计算，大图要传 168。包含半格的原始地形都要保留。地形、建筑、单位和路点共用原始格坐标。`[Structures]` 写的是占地起点，配置给的是摆放中心，交给 `foundation` 换算。
- 新增建筑类型时，先从对应游戏版本的地图或规则确认 ID。把保守逻辑占地加入 `ra2map.placement.FOUNDATIONS`，把预览尺寸加入渲染器 `FOOTPRINT`。两者允许不同，逻辑占地可包含出车空间。苏军试放类型还需补 `missions.probe.SUPPORT` 和 `missions.rendering.grand_bay.enemy_detail` 的图例。已有的唯一实验室和三座核反应堆走任务标签逻辑。
- 扩大地图要同时处理 `width/height/local`、地形覆盖范围、全部路点、建筑、矿区和预览裁切。密集格数是 `(2W-1)×H`，当前生成器要求 `W+H≤512`。南湾大图放大了可玩范围，入口和建筑占地保持原尺度。使用新尺寸时同步调整检查中的尺寸、通路范围和版面标注。

### 当前南湾任务约定

- 开局六波两路依次走 `0→1→2→11→6`、`3→4→5→11→6`。6 是单入口，11 是北岸汇合点。盟军援军走 `12→13`。98、99 在起始视野附近。7、8、9、10 对应西、东、北反应堆和实验室。
- `waves` 每项为 `(事件13参数, 出生路点, [(数量,单位ID), ...])`。参数控制触发时间，抵达时间还取决于行军和游戏速度。每波有独立的 `TaskForce`、`ScriptType`、`TeamType`。动作 80 叫援军，带防空履带车 `HTK` 的护航小队设置 `Full=no`，防止坦克被预装入车。本项目有相应反例测试。
- 反应堆毁坏后设置变量 0、1、2。南湾禁用动作 54，允许优先重建反应堆，所有订单继续。胜利要求三变量成立且玩家拥有实验室。事件 32 使用本项目原版建筑顺序中的索引 10，模组需复核。实验室被毁或玩家全灭判负。
- `verify_gate` 封闭入口后允许八方向、忽略地形装饰与边界，只让深水阻断，检查能否绕后。实际通路按四邻域避开悬崖、岸线、树和建筑。`wide_track` 验证北部三路及东西汇合前的 5×5 净空，入口窄口另验。地图连通和游戏内整队寻路要分开验证。

### 扩展波次并检查订单

1. 在临时子类里重新定义 `waves`，保留 `production`、`reserve` 和 `counterattacks`。南湾从西路 0 开始，和东路 3 交替，计时互不重复。盟军援军必须晚于最后一波。扩波时还要复核反扑与重工首单，给玩家留出反击窗口。
2. 调用 `checked_generate(临时路径, 子类)`，同时检查生成、压缩读回、路线及反应堆炸毁后的订单。命令行 `python -m missions.build 1 --verify` 核对正式大图配置。临时子类的时间表只在使用该类试生成时生效。
3. 用 `.\.venv\Scripts\python.exe -B -X utf8 -m unittest tests.test_triggers -v` 复现 10、11、20 波的编号边界。测试用的密集时间表只用于检查编号。正式版仍为六波。

开局增援、盟军援军和两支计时反扑都经过 `Campaign.triggers_for_mission` 调用的 [reinforcement](../../../missions/mechanics/reinforcement.py)。带 `HTK` 时分别检查动作 80 的增援及动作 4 的生产队，确保 `Full=no`。反扑还要核对计时、出发路点和编组，避免两队误用同一个计时。

## 持续生产与补防

后续大图默认按[富资金方案](../../design-principles.md#四经济标准已导出难度分支结算待测)设计。南湾富资金版给每家苏军 `Credits=500`，即 50,000 基础资金。下文用南湾默认版的 `Credits=200` 和[三档经济目标](../../challenge-comparison.md#后续关卡的经济标准)说明已有机制。分析本地战役包时，用[对照命令](../../challenge-comparison.md#复现统计)生成逐关 CSV。分清触发器所属方、小队所属方和可能整方移交的基地。按触发器去重，同一条里的多次增援不等于多波进攻。

多套任务一起分析可用[批量比较](../../conquest-comparison.md#批量比较)。`--quick` 跳过地形与覆盖层解压，适合初筛。标签模式 2 下分别统计动作 4 和动作 7、80，混合触发器会同时计入两类，总数仍按 ID 去重。检查地图内 `[General]` 的难度修正，别从触发器的三个启用位直接推断经济。像《征服》第 9 关的空所属方只在国家项为空、仅有空 `NodeCount` 且未放置对象时略过。

大图用 [Production](../../../missions/mechanics/production.py) 将 [GrandBay](../../../missions/levels/grand_bay.py) 的订单写入地图。后续需要持久战的任务可沿用以下做法。

运输、登陆和条件进攻分别见[运输艇与登陆队](#运输艇与登陆队)和[按战况切换订单](#按战况切换订单)。

1. **先铺经济。** `NAREFN` 旁放可通行矿区，`HARV` 的任务字段写 `Harvest`，在矿区边缘留 `TIBTRE01` 钻井。`GrandBay.layout` 在原地形散布之后落位。检查矿车能否到矿、回厂，重工与兵营出口是否畅通。保留一笔启动资金，避免资源枯竭后靠无条件送钱维持压力。
2. **启动生产。** 本图苏军 `IQ=5`、`Credits=200`。从 `Countries` 读取 `Russians` 的索引，当前为 8。按项目本地战役的用法，在计时参数 0 发送动作 3、13、74。大图有 36 个重建节点。`verify_industry` 从实际建筑核算 `NodeCount`，逐项检查编号从 `000` 起连续、坐标唯一且对应原建筑、类型顺序符合[关卡设计准则](../../design-principles.md#二敌方的基地与重建规则用户-2026-12-20-明确)。实际重建和断电恢复顺序需试玩确认。
3. **分开增援和生产。** 前六波使用动作 80。后续动作 4 请求组队，使用 `Autocreate=yes` 和独立脚本，初始驻军的招募标志为 `1,0`。南湾大图的 11 组 `Assault` 各有首发和循环两个触发器。首单用动作 53 启用循环，循环用标签模式 2 和事件 13。常规攻击队 `Max=2`，重装、空袭和后期袭击队 `Max=1`。从动作 4 反查 `Reinforce=yes` 并排除循环订单，避免把定时工程师或磁能坦克误计为补防。
4. **按计时补防。** 南湾旧版的 `AITriggerTypes` 实测没有补员。南湾的每支 `Garrison` 用事件 13 定时发出动作 4，设置 `Max=1`、`Reinforce=yes`、`Autocreate=yes`。四支小队分赴路点 14–17，先移动到位，执行 `0,8` 选择基地威胁，再短暂警戒，以 `6,1` 回到第一行。[试验场单车驻防](../../experiments/garrison.md#bridgepost)中，首车存活时仍连造五辆。[战损补位试验](../../experiments/garrison.md#bridgeloss)中新车回到原位接敌，清敌后主动上桥。南湾四个驻点的规模、同厂排队和战后留守需分别核查。
5. **用反击控制强度。** 先调组队间隔、单队规模和矿距，再考虑提高科技。大图用 `test_production_and_reactor_timing` 推演单座、多座反应堆在首单前后被毁的情况。订单序列应保持一致。实机另测缺电和重建。另配 `counterattacks` 做计时反扑。当前大图另有北岭空袭。玩家首次拥有盟军实验室（事件 32、建筑索引 6）后设置变量 3 并揭示路点 16。变量 3 和计时 1890 共同控制首单，后续每 1200 再请求一艘基洛夫。变量 3 不参与胜负判定。新增路线要同步更新判定、计时测试、[据点图和简报](../../../missions/rendering/grand_bay.py)。

### 运输艇与登陆队

用 [`Assault`](../../../missions/mechanics/production.py) 配置工厂订单。纯移动订单设 `target=None`，并在 `via` 至少给出一个路点。普通舰艇订单按水面校验，参见[空载试航](../../experiments/naval.md#transport)。

| 环节 | 参数及脚本 | 核验重点 |
|---|---|---|
| 编制 | 一艘 `SAPC` 放首位，随后一至四辆 `HTNK` 或 `V3`，可混装。每车占 3，合计不超过 12 | 已实测[一辆](../../experiments/naval.md#landraid-记录)、[三辆犀牛](../../experiments/naval.md#landraid3-记录)和[两辆犀牛加两辆 V3](../../experiments/naval.md#landv3-记录) |
| 接载 | `load_at_rally=True` 先让全队到陆地 `lane` 会合，执行 `14,0`，再按 `via` 行驶 | [单艇接载](../../experiments/naval.md#embark-记录)检查集结处、重工出口和水路 |
| 卸车 | `unload_at` 指向另一处陆地路点，末段移动后执行 `8,2` | [南岸卸车](../../experiments/naval.md#landfall-记录)先看载员清零，再按编号核对车辆归队 |
| 攻击 | 运输队须设置卸载点才能追加攻击。可用 `attack_waypoints` 指定坐标或 `target` 指定类别 | [卸车后选敌](../../experiments/naval.md#landraid-记录)使用 `0,1`。混编队使用 `0,7`，实机先打电厂和机场 |
| 返航 | `return_on_unload=True` 给接载且卸车的队伍写入 `TransportsReturnOnUnload=yes`，默认不写 | [仅返航](../../experiments/naval.md#seareturn-记录)时两艇均返回北岸，未见复用 |
| 复用 | 另设 `recruitable=True` 写入 `AreTeamMembersRecruitable=yes`，保留 `Recruiter=no`，设 `period` 定期请求 | [纯犀牛队](../../experiments/naval.md#seareuse-记录)同艇运三批新车。招募影响全队，[混编循环](../../experiments/naval.md#landv3loop)需检查首批幸存车辆是否被调回 |

### 按战况切换订单

首单计时、实际组队和工厂开工是三个不同的观测点。查看[计时字段与订单](format-notes.md#计时字段与订单)时，同时核对小队实例和在造对象。以下条件默认关闭。

| 用途 | 订单参数 | 生效范围和实测 |
|---|---|---|
| 缺重工时暂停 | `needs_war_factory=True` 给请求方增加事件 `32,0,14`，检查苏军重工。可与只约束首单的 `needs_lab` 组合 | 首单和循环都检查。[缺厂](../../experiments/naval.md#landcheck-记录)时舰队照常出港。[重建](../../experiments/naval.md#landresume-记录)时新厂落位与第二队成立在同次采样出现 |
| 停止攻港 | `stop_on_allied_yard_loss=True` 用事件 37 检查尚未失港 | [首单和循环](../../experiments/naval.md#coaststop-记录)都检查。已有请求不撤销，重建后不恢复 |
| 失港后出动 | `start_after_allied_yard_loss=True` 用事件 36 等待失港标记 | [只约束首单](../../experiments/naval.md#coastshift-记录)。两种失港条件共用玩家方事件 `57,0,23` 和动作 56 写入的变量，同一订单只能选择其中之一 |
| 等先遣队到位 | `after_arrival_of` 填先遣订单名。先遣队完成最后一条 `via` 后、卸车或攻击前执行脚本动作 39 | [后续首单](../../experiments/naval.md#coastsignal-记录)用事件 36 等待信号。多个订单可共用，先遣队须有路线，依赖不能成环 |
| 超时切换 | 单次先遣订单设正数 `arrival_timeout`。正常首单用 `after_arrival_of`，备用首单用 `after_timeout_of`，均指向该先遣订单 | [出发后计时](../../experiments/naval.md#航行时限对照)。两支后续队伍的首单延时和重工条件独立。只做一次选择 |

**时限从哪里算。** 先遣队在第一条 `via` 前报告出发，运输队先集结和装载。超时监听要求已出发、未到位、计时到期。超时后写入标记，正常首单要求该标记未置位，迟到也不会再触发正常首单。未出发不会启动超时计时。实测参数 20 和 60 分别对应 300 和 900 帧。

**指定打击顺序。** `attack_waypoints=(25,26)` 在行军或卸车后依次执行 `1,25 → 1,26`，再按 `target` 选择攻击类别。设 `target=None` 可省略末尾的类别攻击。路点须在 `points` 定义。组队动作只编码 0–25 的单字母路点，数字脚本可另用路点 26–28。参见[无畏舰定点打击](../../experiments/naval.md#coastpoint-记录)和[与登陆合测](../../experiments/naval.md#coastland-记录)。先核实路点落在建筑上，再分别核对到位、瞄准、掉血和转火。

### 多基地协同与护矿

[三线反击 C 的历史对照](../../snow-echo.md#三线反击历史对照)保留了 A、B 的玩家反馈和 C 的计数条件。现行配置见 [RichStart](../../../missions/levels/rich_start.py)。

1. **按所属方检查订单。** 区分同刻向不同基地下单和同一家重工争用队列。先按基地和工厂类别分组，再检查后续循环。两个定期请求的首发时刻之差能被两个周期的最大公约数整除时，循环中就会同刻请求。历史测试 `test_later_queue_collision` 把西岸护航周期临时改为 660，发现 `1830 + 660 = 1050 + 4 × 360`。有条件首单要按实际启用时刻重算。同刻请求只提示潜在争用，是否滞留要查出厂和接战记录。
2. **分别核对本地拦截和异地反击。** `intercepts` 管本地，`flank_responses` 指定另一侧的出兵点和目标。西岸越线对应东岸袭电，东岸越线对应西岸袭矿。核对两队各自的所属方、脚本目标和动作 4，单列中路动作 80 的直接增援。
3. **检查被攻击的对象。** `mine_posts` 的警报标签挂在初始矿车上，同组车辆共用一次警报。核对事件 44、护矿队所属方和集合点。新产车辆不会自动继承初始标签，验证持续护矿时应区分两代矿车。

### 核电厂和矿车的判断依据

先确认实际加载的地图和游戏版本，再分别查规则、基地节点和任务订单。下面的[规则样本](https://github.com/coltlv1994/RulesChanged/blob/72a4fea47cbf353950c5ef103771c4c6d9fb4ce1/RulesChangedWPFNET/Examples/rules.ini)取自[作者注明的红警 2 1.006 版](https://forums.cncnet.org/topic/12172-self-made-rulesini-editor-some-questions/)。

- **核电厂。** 原版 `[NANRCT]` 要求 `NATECH,NACNST`。南湾默认大图不覆盖此字段。三线对照版与现行富资金版都改为 `Prerequisite=NACNST`，两岸没有独立实验室也能满足地图前提。据[基地节点指南第 1 节](https://www.sohu.com/a/586194565_121422451)和 [ModEnc](https://modenc.renegadeprojects.com/The_Prerequisite_System)，AI 按节点重建可以绕过科技前提。单独还原 `Prerequisite` 不能保证生效。排查时要固定重建清单，只改变该字段，分别观察无实验室时的重建行为。
- **基洛夫。** 先查地图里谁收到 `ZEP` 订单。南湾大图的 `North air` 归 `Russians`。玩家建造盟军实验室是首单条件之一，生产方能否造出基洛夫还要检查其自身科技。
- **矿车。** `[IQ] Harvester=1` 控制[补造所需 IQ](https://modenc.renegadeprojects.com/Harvester)。`HarvestersPerRefinery` 决定[每厂目标车数](https://modenc.renegadeprojects.com/HarvestersPerRefinery)，原版样本为 2，南湾大图为 1。数值 1 指每座矿厂的目标车数，不限制补造次数。[西岸实测](../../snow-echo.md#a-与-b-的实机反馈)在两种全局开关下均见首轮补车。第二轮只有 B 追加拆矿厂后又见两辆出厂，未确认恢复卸矿。下列步骤供重启专项时使用。
- **复现第二轮损失。** 从同一存档分两路观察同样长时间，一路保留全部矿厂，一路只拆一座。记录重工是否持续出坦克、各重工出车时间、矿厂重建时间及新车能否卸矿。矿厂建成时[附带的矿车](https://www.modenc2.markjfox.net/FreeUnit)要单列。[多工厂可能同时出同型车](https://bbs.ra2diy.com/forum.php?mod=viewthread&tid=16828)，不能凭两辆就认定有两次独立补车。若有条件，再固定资金和矿厂数量，单独暂停战斗编队请求以排查队列竞争。

### 排查滞留、占井与补车

以下是 `--large` 对应的试验方案。[订单校验](../../../missions/validators/orders.py)与 `verify_support` 只保证导出的指令、编组和对象一致。复测结果记入[关卡说明](../../snow-echo.md#大图实机复测)。

- **出厂不动。** 从 `Actions` 的动作 4 顺着 `TeamType → Script / TaskForce` 查下去。区分重工出口被挡、队伍等人、等路点和没有攻击目标。[ModEnc](https://modenc.renegadeprojects.com/ScriptTypes/ScriptActions) 把 `0,0` 列为取消攻击，[中文 AI 教程](https://ra2be.com/zh/blog/ai-tutorial.html) 有不同解释，《挑战》也大量使用该指令。不能单凭它认定滞留原因。南湾采用 `0,1` 选择任意敌人。大图进攻队缩小编组，取消连续移动步骤，设置 `Full=no`、`Suicide=no`。磁能坦克、天启、基洛夫先用 `0,7`、`0,6`、`0,2`，后期袭击队先用 `0,3` 或 `0,9`，各自再接 `0,1`。专项目标仍存在时，队伍可能持续执行第一步。
- **基洛夫。** 南湾的 `North air` 独立成队，`Max=1`，不经过地面路点，仍用 `OnlyTargetHouseEnemy=yes`。对照[试验场四局结果](../../experiments/air.md#kirovdirect)，优先检查该队的选敌限制。试验场已验证单艇设为 `no` 后能直接进攻。南湾的科技条件和循环订单仍待实测。试用 [CanPassiveAquire](https://modenc.renegadeprojects.com/CanPassiveAquire) 和 [OpportunityFire](https://modenc.renegadeprojects.com/OpportunityFire)。分别看离厂、飞行中投弹和对建筑轰炸，不能由两个开关推断会攻击所有路过的地面单位。
- **占井。** 苏军使用 `SENGINEER` 单独成队。`OnlyTargetHouseEnemy=no`，路点直接取中立 `CAOILD` 的建筑坐标，脚本 `1,路点号`。检查出兵、寻路、进入和所有权变化。当前每井只下单一次，没有脚本直接转交。
- **补车。** 区分 [IQ 的 Harvester](https://modenc.renegadeprojects.com/Harvester)、[HarvestersPerRefinery](https://modenc.renegadeprojects.com/HarvestersPerRefinery) 和初始矿车的单次损失标签。事件 48 后用动作 4 请求一支 `1,HARV` 小队，不能保证只造一辆。新车不继承原标签。[手动截矿对照](../../experiments/economy.md#手动截矿与重工订单)保留了 `11,10` 和 `58,15` 两种脚本，按[同车载量和账目](#原版战役自动记录)复核卸矿。连续补车暂缓专项复测。
- **越线。** 从 `GrandBay.alarm_lines` 取各路段，过滤树木、占地和不可通行格。`CellTags` 从格子编码指向 `Tags`，再关联事件 1。进入方索引取自 `Countries` 中的盟军，动作 4 的组队方是苏军。一段共用一个单次触发器。冰面 `ice` 也要覆盖，避开有初始守军的格子。`verify_support` 临时封住警戒格，允许斜走并忽略移动单位，检查从南湾入口是否还能到达任一补防点。用 `苏军据点.png` 核对三条橙线是否覆盖各路，再从存档分别通过，观察两辆天启能否到达和接战。

### 三档经济与测试

以下为 `--large` 的单基地规则。多基地分摊预算可参考[海峡封锁](../../../missions/levels/strait_blockade.py)。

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

看本次导出的图。`作战简报.png` 看路线和目标，`南湾防线.png` 看入口、油井及后方空间，`苏军据点.png` 看实际苏军建筑数量与位置，`preview.png` 是无标注可玩区域。给用户同目录的地图链接。仅看图时在预览交付处停下，准备下一局时自动按[实机准备流程](#实机前核对游戏和地图版本)操作。

记录新经验时写清适用版本、复现命令、改动入口、检查结果和剩余实测项。地图压缩、落点、连通、触发引用和胜利组合可离线验证。能否载入、岸线拼接、供电、矿车与坦克寻路、实际波次和胜负效果仍需游戏测试。
