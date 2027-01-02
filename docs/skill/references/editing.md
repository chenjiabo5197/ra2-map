# 红警 2 改图手册

适用项目里的盟军战役。命令在项目根目录用 PowerShell 运行。需要修改外来的手工地图时，先读[格式记录](format-notes.md)并保留输入文件。生成器读取 [allied.ini](../../../missions/allied.ini) 中的阵营、光照与基础设置，重新构造地形、对象和任务。克隆后可以直接生成，不需要任何原始地图。

[验证流程](#功能验证与排错流程) · [通用试验场](#通用试验场) · [实机准备](#实机前核对游戏和地图版本) · [记录与回放](replay.md) · [最短流程](#最短流程) · [试放建筑](#试放苏军建筑) · [订单配置](#持续生产与补防) · [生产排错](production-checks.md) · [交付](#定位问题与交付)

## 共用生成和测试

从[新关清单](../../new-mission.md)选择组件。`python -m missions.build --list` 列出版本。以南湾大图为例，`python -m missions.build 1 --variant large --probe` 临时试跑，换成 `--verify` 只读已发布的地图，去掉 `--probe` 正式导出。旧命令保留。常规新关使用 [Campaign](../../../missions/core.py)、[Objectives](../../../missions/mechanics/objectives.py) 和[默认简报](../../../missions/rendering/briefing.py)。

遇到地形、重建、经济错误先查 [公共校验](../../../missions/validators/common.py)，遇到编队、增援、胜负错误查 [orders.py](../../../missions/validators/orders.py)。工厂、生产时钟和兵种前置检查在 [factories.py](../../../missions/validators/factories.py)，试验场路线与厂外出口在 [trial_routes.py](../../../missions/validators/trial_routes.py)。[生产](../../../missions/mechanics/production.py)、[经济](../../../missions/mechanics/economy.py)和[支援](../../../missions/mechanics/defense.py)可分别配置。补车、护矿和占井不依赖越线警戒。启动生产不自动配置三档经济。工厂队和直接增援的出发点都使用 0–25。

用 `python -m unittest tests.test_modules -v` 测试各组件组合，`python -m unittest tests.test_golden -v` 遍历注册表、读回地图并比较字节数和 SHA-256。新增地图时检查 [GOLDEN](../../../tests/test_golden.py) 的关卡编号和版本键。南湾保留 `Snow Echo` 旧注释，第二关已用 `Strait Blockade | Allied mission 02`。判断任务编号请读 `[Basic] Name`。新地图可自定义 `header`。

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

[六项合测](replay.md#试验场六项合测)和复验局均设置了 `trial_end`。到时由一次性事件 13 设置原有结束标志，无需玩家拆核电厂。实测以回放中的编组、位置和生命变化判定。多种盟军自动出击同局使用时，`reserve_tasks` 按出发路点分别指定选敌类别或定点攻击，未覆盖的队伍保留原行为。参见 [jointrelief](../../experiments/bridge.md#jointrelief) 的灰熊、光棱、驱逐舰和航母。

**多舰自动投放。** 实测同一动作 80 在同一点投放多舰，整批可能在原格选敌、重叠受损。验证分舰拦截时参考 [jointspread](../../experiments/bridge.md#jointspread)，同刻每艘用独立小队和不同水面路点。地图检查落点间距，实机还要核对各编号的实际位置和生命。

扩展时先看 [common.py](../../../missions/experiments/common.py) 的 `PADS` 和[注册表](../../../missions/experiments/__init__.py)的 `CASES`，复用正式关卡的机制，每次只开启待测行为。用 `python -m unittest discover -s tests -p "test_trials_*.py" -v` 检查桥面与通路、开局资金、底图一致、订单隔离和单一输出。实机通过后再进正式关卡检查联动。

同刻从多处投放盟军车辆时，按 [guard8](../../experiments/garrison.md#guard8) 为 `reserve` 和 `extra_reserves` 指定不同空位，每队保留自己的动作 80 和 17。同一计时只播一次增援语音。回放按新增车号核对数量和行动，另计底图自带守军。

试验场在矿区旁加装固定工事时，使用 `field_sites` 保留底图。[双炮前移](../../experiments/air.md#airfront)中，工事即使位于无矿空地，也可能让布矿跳过一次随机抽取，改变后续两岸矿石。试验场在 `scatter` 时暂时移除这些工事的占地标记，随后恢复，成品校验仍拒绝压矿、压树或冰面地基。对照时比较地形、矿石和原有对象。

试验场[北岸扩矿](../../experiments/economy.md#北岸矿量与矿车过桥)统一在原地形过渡完成后加矿，使用单独的随机序列。保留 4 座矿井、北岸 308 格满档普通矿和南岸原有 70 格矿。读回时去掉木桥，按各自矿厂检查 16 步内至少有 200 格可达矿石。增设工事时复核通用底图与采矿路线。旧局的矿量和过桥时间不再作为新底图的预期值。

复用路点前检查原位置。底图路点 5 在南岸矿区中心，移走会改变 `Campaign.protected`，即使随机种子相同也会改变矿石分布。改动后用 `tests.test_trials_common` 比对底图、矿区和原有守军。

### 实机前核对游戏和地图版本

为下一局实测准备地图时，助手自动完成换图和记录准备，无需等待用户看图确认或另行要求替换。游戏由用户启动。仅生成、预览或离线检查时不改游戏目录。

- 用对应版本的 `--verify` 读回成品。用 `ra2map.ra2process.game_image()` 定位并核对原版游戏。核验通过后，若游戏入口地图缺失或与成品不同，直接写入本轮成品，**不备份旧图**。读回游戏目录中的文件，确认与成品逐字节一致。已有历史备份保留。
- 用 `python -m ra2map.live --status` 检查[记录器](replay.md#原版战役自动记录)。持有进程锁、没有停止请求且状态在 10 秒内有效更新时返回成功。失败时根据提示区分未运行、正在停止和状态过期，不能只看旧的 `状态.txt`。正常运行时复用，未运行时在项目根目录后台启动 `.venv\Scripts\pythonw.exe -B -X utf8 -m ra2map.live`，确认状态持续更新。告诉用户新战役入口、测试动作和结束条件。
- 连续实测时，用户告知测完或要求分析后，由助手按[记录手册](replay.md#原版战役自动记录)执行 `--stop` 并按时间和本局定义选取日志，分项核对结果。只在日志无法判断时补问现场现象。先核验刚测的入口和成品，记完本局结果再换图。根据实测证据和[当前顺序](../../ROADMAP.md#当前实测顺序)直接准备下一项，完成试生成、导出、读回、换图与重新开录，在同次回复中给出本局结论和下一局简报。无需等用户再说“继续”。用户要求暂停或只分析时不换图。

排查版本不符时再核对以下信息。

1. 先从实际启动的快捷方式确认目录。原版 `Ra2.exe` 对应 `game.exe`，尤里使用 `gamemd.exe`。核对同目录 `launcher.txt` 的补丁号与 `except.txt` 的 `Internal Version`，注意崩溃文件的时间。原版 1.006 样本的 Windows 文件版本显示 1.08。单独出现 `rulesmd.ini` 或 `ra2md.csf` 无法确定运行的引擎。
2. 只读查看游戏目录 `all01t.map` 首行的试验名。和项目成品比较文件哈希，必要时用 `missions.pipeline.checked_generate` 在临时目录生成对应的 `missions.trials.configure(case)` 版本，逐字节核对。项目的 `--verify` 默认检查项目输出。游戏目录和项目成品可能同名不同版，旧存档也可能来自之前的地图。
3. [原版存档核对](format-notes.md#原版单人存档的只读核对)已在一份第三轮存档中确认 11 条地图触发器、4 组小队与脚本、1 条本地 AI 规则的编号和名称。可用来排查补车规则是否随局保存。验证是否实际出车仍按[补车排查](../../experiments/economy.md#定位补车卡在哪一步)操作。

遇到 Internal Error 时，先停录并按修改时间核对游戏目录的 `except.txt`，在下一局前保存到本局日志旁，命名为同一记录名加 `.except.txt`。比对访问方向、错误地址、堆栈对象与同局最后几次有效采样，再查同对象的任务、关联、目的地和血量。跨局用所属方、类型和位置比对。退出阶段的读取失败不能单独证明故障原因。参见[矿车返程](../../snow-echo/economy.md#北岭维修厂与法国矿车)与[建筑重叠](../../snow-echo/playtests.md#西岸电厂与爱国者重叠)。

### [记录与回放手册](replay.md)

<a name="原版战役自动记录"></a>[原版战役自动记录](replay.md#原版战役自动记录) · <a name="编队回放方法"></a>[编队回放方法](replay.md#编队回放方法) · <a name="补防积压回放"></a>[补防积压回放](replay.md#补防积压回放)

<a name="停车抢修回放"></a>[停车抢修回放](replay.md#停车抢修回放) · <a name="车辆编组回放"></a>[车辆编组回放](replay.md#车辆编组回放) · <a name="南湾进攻回放"></a>[南湾进攻回放](replay.md#南湾进攻回放)

<a name="黑鹰编队回放"></a>[黑鹰编队回放](replay.md#黑鹰编队回放) · <a name="海军回放与排错"></a>[海军回放与排错](replay.md#海军回放与排错) · <a name="只读分析原版存档"></a>[只读分析原版存档](replay.md#只读分析原版存档)

<a name="辅助检查与日志"></a>[辅助检查与日志](replay.md#辅助检查与日志)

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

第一关默认使用[南湾大图](../../../missions/levels/grand_bay.py)。`python -m missions.build 1` 和 `python -m missions.build_echo` 都输出到 `新关卡/01-雪原回声-大地图防守反击/all01t.map`。旧命令的 `--large` 参数仍可用。[AI 富资金版](../../snow-echo/versions.md#ai-富资金版)用 `python -m missions.build 1 --variant rich-start`，支持同样的 `--probe` 和 `--verify`。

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

同批次的地图、独立试玩副本和 PNG 摘要保存在 `manifest.json`。`--verify` 逐一比对已列文件，旧目录没有清单时只做原有校验。单独生成的 `集群推演.png` 等分析图需要另跑对应命令。建筑锚点和历史撒树留位仍用 `PADS`，所有地图读回校验、警戒格排除和重工出口均按 [FOUNDATIONS](../../../ra2map/placement.py) 计算。苏军重工尺寸为 5×3，沿 X 正向离厂时，原始坐标偏移 (+4,+1) 仍在建筑边缘，(+5,+1) 为厂外第一格。`--suggest` 为已有重工预留该格，也检查新重工出口。`--add` 试放和成品读回都检查厂外第一格是否为未被占用的陆地。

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

- 默认版开局六波走 `0→1→2→11→6`、`3→4→5→11→6`。[区域防守系列](../../../missions/levels/bay_fleet.py)将原来的两个陆路转弯点改编为 83、84，走 `0→1→83→11→6`、`3→4→84→11→6`，2、5 留给海湾巡逻队。6 是单入口，11 是北岸汇合点。盟军援军走 `12→13`。98、99 在起始视野附近。7、8、9、10 对应西、东、北反应堆和实验室。
- `waves` 每项为 `(事件13参数, 出生路点, [(数量,单位ID), ...])`。参数控制触发时间，抵达时间还取决于行军和游戏速度。每波有独立的 `TaskForce`、`ScriptType`、`TeamType`。动作 80 叫援军，带防空履带车 `HTK` 的护航小队设置 `Full=no`，防止坦克被预装入车。本项目有相应反例测试。
- 反应堆毁坏后设置变量 0、1、2。南湾禁用动作 54，允许优先重建反应堆，所有订单继续。胜利要求三变量成立且玩家拥有实验室。事件 32 使用本项目原版建筑顺序中的索引 10，模组需复核。实验室被毁或玩家全灭判负。
- `verify_gate` 封闭入口后允许八方向、忽略地形装饰与边界，只让深水阻断，检查能否绕后。实际通路按四邻域避开悬崖、岸线、树和建筑。`wide_track` 验证北部三路及东西汇合前的 5×5 净空，入口窄口另验。地图连通和游戏内整队寻路要分开验证。

### 扩展波次并检查订单

1. 在临时子类里重新定义 `waves`，保留 `production`、`reserve` 和 `counterattacks`。南湾从西路 0 开始，和东路 3 交替，计时互不重复。盟军援军必须晚于最后一波。扩波时还要复核反扑与重工首单，给玩家留出反击窗口。
2. 调用 `checked_generate(临时路径, 子类)`，同时检查生成、压缩读回、路线及反应堆炸毁后的订单。命令行 `python -m missions.build 1 --verify` 核对正式大图配置。临时子类的时间表只在使用该类试生成时生效。
3. 用 `.\.venv\Scripts\python.exe -B -X utf8 -m unittest tests.test_triggers -v` 复现 10、11、20 波的编号边界。测试用的密集时间表只用于检查编号。正式版仍为六波。

开局增援、盟军援军和两支计时反扑都经过 `Campaign.triggers_for_mission` 调用的 [reinforcement](../../../missions/mechanics/reinforcement.py)。带 `HTK` 时分别检查动作 80 的增援及动作 4 的生产队，确保 `Full=no`。反扑还要核对计时、出发路点和编组，避免两队误用同一个计时。

## 持续生产与补防

后续大图默认按[富资金方案](../../design-principles.md#四经济标准已导出难度分支结算待测)设计。南湾富资金版与协同进攻版给三家苏军和法国各写 `Credits=2000`，即每家 200,000 基础资金。三档含补贴总额为 800,000、810,000、830,000。下文用南湾默认版的 `Credits=200` 和[三档经济目标](../../challenge-comparison.md#后续关卡的经济标准)说明已有机制。分析本地战役包时，用[对照命令](../../challenge-comparison.md#复现统计)生成逐关 CSV。分清触发器所属方、小队所属方和可能整方移交的基地。按触发器去重，同一条里的多次增援不等于多波进攻。

多套任务一起分析可用[批量比较](../../conquest-comparison.md#批量比较)。`--quick` 跳过地形与覆盖层解压，适合初筛。标签模式 2 下分别统计动作 4 和动作 7、80，混合触发器会同时计入两类，总数仍按 ID 去重。检查地图内 `[General]` 的难度修正，别从触发器的三个启用位直接推断经济。像《征服》第 9 关的空所属方只在国家项为空、仅有空 `NodeCount` 且未放置对象时略过。

大图用 [Production](../../../missions/mechanics/production.py) 将 [GrandBay](../../../missions/levels/grand_bay.py) 的订单写入地图。后续需要持久战的任务可沿用以下做法。

运输、登陆和条件进攻分别见[运输艇与登陆队](#运输艇与登陆队)和[按战况切换订单](#按战况切换订单)。

1. **先铺经济。** `NAREFN` 旁放可通行矿区，`HARV` 的任务字段写 `Harvest`，在矿区边缘留 `TIBTRE01` 钻井。`GrandBay.layout` 在原地形散布之后落位。检查矿车能否到矿、回厂，重工与兵营出口是否畅通。保留一笔启动资金，避免资源枯竭后靠无条件送钱维持压力。
2. **启动生产。** 本图苏军 `IQ=5`、`Credits=200`。从 `Countries` 读取 `Russians` 的索引，当前为 8。按项目本地战役的用法，在计时参数 0 发送动作 3、13、74。大图有 36 个重建节点。`verify_industry` 从实际建筑核算 `NodeCount`，逐项检查编号从 `000` 起连续、坐标唯一且对应原建筑、类型顺序符合[关卡设计准则](../../design-principles.md#二敌方的基地与重建规则用户-2026-12-20-明确)。实际重建和断电恢复顺序需试玩确认。
3. **分开增援和生产。** 前六波使用动作 80。后续动作 4 请求组队，使用 `Autocreate=yes` 和独立脚本，初始驻军的招募标志按版本设置，见[攻防分队](../../snow-echo/defense.md#攻防分队)。南湾大图的 11 组 `Assault` 各有首发和循环两个触发器。首单用动作 53 启用循环，循环用标签模式 2 和事件 13。常规攻击队 `Max=2`，重装、空袭和后期袭击队 `Max=1`。从动作 4 反查 `Reinforce=yes` 并排除循环订单，避免把定时工程师或磁能坦克误计为补防。
4. **按计时补防。** 南湾旧版的 `AITriggerTypes` 实测没有补员。南湾的每支 `Garrison` 用事件 13 定时发出动作 4，设置 `Max=1`、`Reinforce=yes`、`Autocreate=yes`。四支小队分赴路点 14–17，先移动到位，执行 `0,8` 选择基地威胁，再短暂警戒，以 `6,1` 回到第一行。[试验场单车驻防](../../experiments/garrison-bridge.md#bridgepost)中，首车存活时仍连造五辆。[战损补位试验](../../experiments/garrison-bridge.md#bridgeloss)中新车回到原位接敌，清敌后主动上桥。南湾四个驻点的规模、同厂排队和战后留守需分别核查。
5. **用反击控制强度。** 先调组队间隔、单队规模和矿距，再考虑提高科技。大图用 `test_production_and_reactor_timing` 推演单座、多座反应堆在首单前后被毁的情况。订单序列应保持一致。实机另测缺电和重建。另配 `counterattacks` 做计时反扑。当前大图另有北岭空袭。玩家首次拥有盟军实验室（事件 32、建筑索引 6）后设置变量 3 并揭示路点 16。变量 3 和计时 1890 共同控制首单，后续每 1200 再请求一艘基洛夫。变量 3 不参与胜负判定。新增路线要同步更新判定、计时测试、[据点图和简报](../../../missions/rendering/grand_bay.py)。

### 运输艇与登陆队

用 [`Assault`](../../../missions/mechanics/production.py) 配置工厂订单。纯移动订单设 `target=None`，并在 `via` 至少给出一个路点。普通舰艇订单按水面校验，参见[空载试航](../../experiments/naval-landing.md#transport)。

| 环节 | 参数及脚本 | 核验重点 |
|---|---|---|
| 编制 | 一艘 `SAPC` 放首位，随后一至四辆 `HTNK` 或 `V3`，可混装。每车占 3，合计不超过 12 | 已实测[一辆](../../experiments/naval-landing.md#landraid-记录)、[三辆犀牛](../../experiments/naval-landing.md#landraid3-记录)和[两辆犀牛加两辆 V3](../../experiments/naval-landing.md#landv3-记录) |
| 接载 | `load_at_rally=True` 先让全队到陆地 `lane` 会合，执行 `14,0`，再按 `via` 行驶 | [单艇接载](../../experiments/naval-landing.md#embark-记录)检查集结处、重工出口和水路 |
| 卸车 | `unload_at` 指向另一处陆地路点，末段移动后执行 `8,2` | [南岸卸车](../../experiments/naval-landing.md#landfall-记录)先看载员清零，再按编号核对车辆归队 |
| 攻击 | 运输队须设置卸载点才能追加攻击。可用 `attack_waypoints` 指定坐标或 `target` 指定类别 | [卸车后选敌](../../experiments/naval-landing.md#landraid-记录)使用 `0,1`。混编队使用 `0,7`，实机先打电厂和机场 |
| 返航 | `return_on_unload=True` 给接载且卸车的队伍写入 `TransportsReturnOnUnload=yes`，默认不写 | [仅返航](../../experiments/naval-landing.md#seareturn-记录)时两艇均返回北岸，未见复用 |
| 复用 | 另设 `recruitable=True` 写入 `AreTeamMembersRecruitable=yes`，保留 `Recruiter=no`，设 `period` 定期请求 | [纯犀牛队](../../experiments/naval-landing.md#seareuse-记录)同艇运三批新车。[混编循环](../../experiments/naval-landing.md#landv3loop-记录)第二队停在集结步骤，[对照局](../../experiments/naval-landing.md#landv3near-记录)同艇两次满载且首批 V3 留在南岸 |

### 按战况切换订单

首单计时、实际组队和工厂开工是三个不同的观测点。查看[计时字段与订单](format-notes.md#计时字段与订单)时，同时核对小队实例和在造对象。以下条件默认关闭。

| 用途 | 订单参数 | 生效范围和实测 |
|---|---|---|
| 缺重工时暂停 | `needs_war_factory=True` 给请求方增加事件 `32,0,14`，检查苏军重工。可与只约束首单的 `needs_lab` 组合 | 首单和循环都检查。[缺厂](../../experiments/naval-recovery.md#landcheck-记录)时舰队照常出港。[重建](../../experiments/naval-recovery.md#landresume-记录)时新厂落位与第二队成立在同次采样出现 |
| 巡逻队造舰 | `Garrison.needs_shipyard=True` 给接单方增加事件 `32,0,61`。`reinforce=False` 关闭同队战损补员，保持防守脚本和初次生产 | 创建请求和战损补员分别控制。只设一次警报仍可补员。未撤销已发出的首单。见[失厂后续产](../../experiments/naval-recovery.md#yardpatrol) |
| 停止攻港 | `stop_on_allied_yard_loss=True` 用事件 37 检查尚未失港 | [首单和循环](../../experiments/naval-coast.md#coaststop-记录)都检查。已有请求不撤销，重建后不恢复 |
| 失港后出动 | `start_after_allied_yard_loss=True` 用事件 36 等待失港标记 | [只约束首单](../../experiments/naval-coast.md#coastshift-记录)。两种失港条件共用玩家方事件 `57,0,23` 和动作 56 写入的变量，同一订单只能选择其中之一 |
| 等先遣队到位 | `after_arrival_of` 填先遣订单名。先遣队完成最后一条 `via` 后、卸车或攻击前执行脚本动作 39 | [后续首单](../../experiments/naval-coast.md#coastsignal-记录)用事件 36 等待信号。多个订单可共用，先遣队须有路线，依赖不能成环 |
| 超时切换 | 单次先遣订单设正数 `arrival_timeout`。正常首单用 `after_arrival_of`，备用首单用 `after_timeout_of`，均指向该先遣订单 | [出发后计时](../../experiments/naval.md#航行时限对照)。两支后续队伍的首单延时和重工条件独立。只做一次选择 |
| 截止后不再跟进 | 在单次后续订单上设绝对计时 `request_deadline`。相同截止时间共用一个开局计时触发器和局部变量，事件 37 检查仍未截止 | [两轮离线候选](../../mission-patterns.md#选敌与两轮分支)按轮使用不同截止时间。截止只拦新请求，不撤回已发订单，不停止后续常规循环。截止同帧的执行顺序待确认 |

**时限从哪里算。** 先遣队在第一条 `via` 前报告出发，运输队先集结和装载。超时监听要求已出发、未到位、计时到期。超时后写入标记，正常首单要求该标记未置位，迟到也不会再触发正常首单。未出发不会启动超时计时。实测参数 20 和 60 分别对应 300 和 900 帧。

**指定打击顺序。** `attack_waypoints=(25,26)` 在行军或卸车后依次执行 `1,25 → 1,26`，再按 `target` 选择攻击类别。设 `target=None` 可省略末尾的类别攻击。路点须在 `points` 定义。组队动作只编码 0–25 的单字母路点，数字脚本可另用路点 26–28。参见[无畏舰定点打击](../../experiments/naval-coast.md#coastpoint-记录)和[与登陆合测](../../experiments/naval-coast.md#coastland-记录)。先核实路点落在建筑上，再分别核对到位、瞄准、掉血和转火。

**指定集合点。** 参考[南湾前沿集合](../../snow-echo/assault.md#前沿集合与地空协同)。常规攻坚用 `Assault.via=(路点,)`，同时关掉 `gather_before_attack`。异地反扑用 `Campaign.flank_assembly` 按触发警报的防线编号指定对岸路点。首单和续单复用同一个队伍脚本，在原攻击动作前插入 `3,路点`。检查各集合区、驻防岗和重工出口，按全部停满再查三路通行。脚本可能提前进入下一步，实机还要核对四车位置和首伤距离。

**进攻前集合。** `Assault.gather_before_attack=True` 在移动、卸载之后和攻击之前加脚本 `53,0`。默认关闭。位置由引擎选取，不改全局距离。不要把脚本指令写成启用触发器的动作 53。离线读回检查顺序，实机按 [v3gather](../../experiments/assault.md#v3gather) 区分未满编、集合未结束、选敌和接战。

### 多基地协同与护矿

[三线反击 C 的历史对照](../../snow-echo/versions.md#三线反击历史对照)保留了 A、B 的玩家反馈和 C 的计数条件。现行配置见 [RichStart](../../../missions/levels/rich_start.py)。

1. **按所属方检查订单。** 区分同刻向不同基地下单和同一家重工争用队列。先按基地和工厂类别分组，再检查后续循环。两个定期请求的首发时刻之差能被两个周期的最大公约数整除时，循环中就会同刻请求。历史测试 `test_later_queue_collision` 把西岸护航周期临时改为 660，发现 `1830 + 660 = 1050 + 4 × 360`。有条件首单要按实际启用时刻重算。同刻请求只提示潜在争用，是否滞留要查出厂和接战记录。
2. **分别核对本地拦截和异地反击。** `intercepts` 管本地，`flank_responses` 指定另一侧的出兵点和目标。西岸越线对应东岸袭电，东岸越线对应西岸袭矿。核对两队各自的所属方、脚本目标和动作 4，单列中路动作 80 的直接增援。
3. **检查被攻击的对象。** `mine_posts` 的警报标签挂在初始矿车上，同组车辆共用一次警报。核对事件 44、护矿队所属方和集合点。新产车辆不会自动继承初始标签，验证持续护矿时应区分两代矿车。

### [生产与经济检查手册](production-checks.md)

<a name="离线检查进攻与补防"></a>[离线检查进攻与补防](production-checks.md#离线检查进攻与补防) · <a name="核电厂和矿车的判断依据"></a>[核电厂和矿车的判断依据](production-checks.md#核电厂和矿车的判断依据) · <a name="排查滞留占井与补车"></a>[排查滞留、占井与补车](production-checks.md#排查滞留占井与补车)

<a name="三档经济与测试"></a>[三档经济与测试](production-checks.md#三档经济与测试)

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
