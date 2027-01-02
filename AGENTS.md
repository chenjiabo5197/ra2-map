# 红警 2 地图项目

本页供接手项目的 AI 使用。所有路径相对项目根目录。即使当前工具没有自动发现 Skill，也可以直接阅读这些 Markdown 文件。

## 接手与验证

- **改图、生成任务、排错**　先读 [项目 Skill](docs/skill/SKILL.md) 和 [改图手册](docs/skill/references/editing.md)。通用读写和预览在 `ra2map/`，任务代码在 `missions/`。在项目根目录用 `python -m missions.build 1` 等命令运行。
- **设计关卡先读准则**　[关卡设计准则](docs/design-principles.md)记录用户确认的节奏、敌方重建规则、主动行为、经济目标和实机验收项。任何新关的玩法判断以此为准。
- **实现状态**　[功能状态与路线](docs/ROADMAP.md)区分“已实现 / 仅设计 / 待实机验证”。文档里的建议不等于已实现，对外说明前先查此页。
- **功能验证与排错**　按[验证流程](docs/skill/references/editing.md#功能验证与排错流程)推进，先查资料、再找成熟案例、离线验证、最后实机确认。当前任务能离线分析、修正和复验的部分直接连续完成，不逐项等待确认。已有日志或离线检查能回答的问题，不安排用户重跑。确需用户实测时再停下，进游戏前写清还要确认什么、何时停止。
- **新建下一关**　按[新关清单](docs/new-mission.md)走。继承 `missions/core.py` 中的 `Campaign`，按需选用目标、波次、生产、经济与支援。用 `python -m missions.build --list` 看版本，`--probe` 临时试跑，`--verify` 只读成品。默认使用共享校验与简报，关卡独有规则另补。触发器编号一律经 `ra2map/triggers.py` 的 `TriggerIds` 分配，版本在 `missions/registry.py` 的 `MISSIONS` 按关卡编号注册。

## 试验场与实机安排

- **试验场使用规则**　所有功能实验统一复用[通用试验场](docs/skill/references/editing.md#通用试验场)。清理小图时保留试验场、已有配置和实测记录。连续实测期间，用户告知测完或要求分析时，先停录、复核并记录本局结论，然后按证据和实测顺序直接准备下一项，无需等待用户再说“继续”。说明下局目标，复用、新增或切换配置，按下方交付流程换图并开启记录。用户要求暂停或只分析时不换图。
- **功能实测**　先查[当前安排](docs/ROADMAP.md#当前实测顺序)和[各配置实测记录](docs/experiments/README.md)。先在通用试验场跑完整流程，同局按日志分项判定。成功即推进下一项，失败时只拆解日志指向的环节，修复后回到完整流程复验。小图通过后再安排正式大图的整关验收。目前暂缓海峡封锁的试玩。共用一次操作且互不干扰的观察可同局分项记录。尽量自动演示，拆厂等操作放在最后，已通过的配置优先用自动化回归。在 [trials.py](missions/trials.py) 复用底图，在 [experiments](missions/experiments/) 按主题加装 AI 建筑和指令。导出后用相同参数加 `--verify` 读回。例如 `python -m missions.build --lab mixed` 只更新 `新关卡/通用试验场/all01t.map` 和配图。单独运行 `--lab` 会恢复无测试订单的底图。

## 关卡与版本

查南湾版本、历史实测或新旧差异时，从[第一关总览](docs/snow-echo.md)进入对应专题。实测排期统一看[当前实测顺序](docs/ROADMAP.md#当前实测顺序)。

- **第二关当前版本**　[海峡封锁](docs/strait-blockade.md)是独立雪地海战任务。配置在 `missions/levels/strait_blockade.py`，用 `python -m missions.build 2 --probe`、`python -m missions.build 2`、`python -m missions.build 2 --verify`。先展示 `新关卡/02-海峡封锁/作战简报.png`，附同目录 `all02s.map`、`preview.png` 和 `独立试玩/all01t.map`。保留第一关大图，实机效果待测。
- **只预览已有地图**　用 Skill 中的 `render_minimap.py` 直接读取用户指定的文件。重新生成同名地图会覆盖输出目录中的手工改动。
- **当前版本**　用户只玩大地图，偏好防守反击、先看图再进游戏。正式关卡只保留大图，通用试验场单独保留用于功能验证。第一关是 [南湾防线](docs/snow-echo.md)，配置在 `missions/levels/grand_bay.py` 的 `GrandBay`。运行 `python -m missions.build 1` 或 `python -m missions.build_echo` 都生成南湾大图，前者兼容 `--variant large`，后者兼容 `--large`。第一关的 [AI 富资金版](docs/snow-echo/versions.md#ai-富资金版)用 `python -m missions.build 1 --variant rich-start`，单独输出到 `新关卡/AI富资金版/`。

## 任务包与资料

- **用户喜欢的任务包**　[征服 140](docs/conquest-comparison.md)提供多据点和循环进攻的例子，[挑战 24 关](docs/challenge-comparison.md)提供随玩家行动变化的例子。分析新样本先用[批量比较](docs/conquest-comparison.md#批量比较)区分直接增援和请求组队，再追查具体关卡。保留截矿与拆基地能实际减压的设计。
- **本地 100 个任务包调查**　[任务包调查](docs/mission-pack-survey.md)汇总 294 张去重地图与 57 个 CSF 的统计、区域触发/文字提示/多据点案例，以及 CSF 异或格式。结论均为文件静态分析，需按[关卡准则](docs/design-principles.md)和实机结果取舍。设计新关先按玩法查[地图设计知识库](docs/mission-patterns.md)。
- **资料保存规范**　[资料保存规范](docs/artifact-policy.md)规定哪些入库：知识层（docs）、工具层（ra2map）、索引层（`data/pack-survey/maps.csv`）入库；大文本表（`新关卡/分析/` 的 csf_labels.csv 等）和任务包原图不入库；临时分析用完提炼进文档或删除，不留孤儿文件。新发现写进现有文档条目，不轻易新建文件。

## 关卡设计约束

- **后续关卡**　防守反击地图要给进攻方配置能采矿、生产、补防的基地。开局留发展时间，固定波次结束后仍有持续进攻，玩家可以通过打经济、拆工厂或切断路线逐步减压。参考 [生产逻辑](missions/mechanics/production.py) 和[改图手册](docs/skill/references/editing.md#持续生产与补防)。大图摧毁反应堆只记进度，允许重建并保留后续订单。后期升级攻击目标。接手时按[开发优先级](docs/ROADMAP.md#当前开发优先级)和[当前实测顺序](docs/ROADMAP.md#当前实测顺序)区分已通过的试验、下一项建议和正式大图待验收项。
- **攻防平衡**　按[设计准则](docs/design-principles.md#一防守反击的节奏)优先做好 AI 进攻、主动防守和反扑，给玩家留出发展时间、资源和反击路线。守军围绕要地响应威胁，保留绕行、佯攻、撤退抢修和拆厂减压的收益。不要按历史停车点逐个封路或要求击毁维修车。玩家自行布防和调兵。增强 AI 时不自动增配玩家守军，不把无人操作能守几轮作为关卡验收标准。试验场保留已有布防对照。
- **玩家油井**　给玩家增设的油井开局保持中立，由玩家自行派工程师占领。不得预设为玩家所有，也不通过触发器自动转交。详见[经济标准](docs/design-principles.md#四经济标准已导出难度分支结算待测)。
- **经济与节奏**　后续大图默认采用[富资金方案](docs/design-principles.md#四经济标准已导出难度分支结算待测)，保留正常采矿和原生补车。**暂缓连续补造矿车，不作为开发或验收前提。** 只有实机确认高额启动金仍因矿车损失而过早耗尽、进攻无法维持时，才重新评估补车优先级。

## 交付与维护

- **交付**　给用户展示本次导出的 PNG，附同目录的地图链接，标明静态检查与实机结果。准备下一局实测时，助手按[实机准备流程](docs/skill/references/editing.md#实机前核对游戏和地图版本)核验成品和游戏版本，自动替换游戏入口地图，**不备份旧图**，读回核对并开启或复用记录器。无需等待看图确认。用户只负责进游戏测试，告知结束后由助手停止记录并复核本局日志。仅生成、预览或离线检查时不改游戏目录。
- **版本管理**　参见 [README](README.md)。`新关卡/` 整个目录只保留在本地，生成所需的文本参数在 `missions/allied.ini`。修改可复用代码请直接编辑 `ra2map/`、`missions/` 和 `tests/`。不要把本地样图、个人记忆或游戏目录作为构建的必需输入。
- **后续积累**　各配置的步骤、停止条件和实测证据集中写在[对应主题](docs/experiments/README.md)，共用流程和故障定位写入[改图手册](docs/skill/references/editing.md)，格式结论放入[格式记录](docs/skill/references/format-notes.md)。成品基线统一记在 `tests/test_golden.py`。公共机制的组合测试放在 `tests/test_modules.py`，试验场专项测试按主题放在 `tests/test_trials_*.py`，特有问题放在对应关卡测试。玩法、成品和试玩情况记在各关说明，区分已测试和待验证。
- **Skill 文档位置**　`.workbuddy-ai/` 整目录不进 Git，本地只保留一个 Skill 发现入口（指向 `docs/skill/SKILL.md`）。要改 Skill 内容直接改 `docs/skill/`，不要再往 `.workbuddy-ai/` 写文档。

回放命令与判断依据见[记录与回放](docs/skill/references/replay.md)，订单排错见[生产与经济检查](docs/skill/references/production-checks.md)。整理后运行 `python -m unittest tests.test_documentation` 核对本地链接和索引。
