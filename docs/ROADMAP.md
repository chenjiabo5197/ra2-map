# 功能状态与路线

本页只回答一件事：某项能力是**代码里已经有并通过静态检查**，还是**文档里只有设计**，还是**已经生成但需要进游戏确认**。改代码或写新文档时同步更新此表。文档里出现“建议”“目标”“草案”字样，一律按“未实现”读。

## 已实现（有代码，离线可验证）

| 能力 | 代码 | 检查 |
|---|---|---|
| `.map` 读写、LZO / Format80 编解码、覆盖层解包 | [ra2map/maplib.py](../ra2map/maplib.py) | `tests/test_echo.py` |
| 等距投影与保留半格的 PNG 渲染，支持 `--local`、`--viewport`、`--terrain-only` | [ra2map/render_minimap.py](../ra2map/render_minimap.py) | 预览输出与 [格式记录](skill/references/format-notes.md) |
| 雪原湖岸、高地、公路、矿区、树林、建筑落位 | [地形](../ra2map/terrain.py)、[落位](../ra2map/placement.py)、[海军](../ra2map/naval.py) | `test_echo.py` 地形与通路 |
| 盟军雪地关卡共享目标、波次、生产、经济、补防和拦截，统一试放、导出与只读校验 | [Campaign](../missions/core.py)、[命令](../missions/build.py)、[生成与校验](../missions/pipeline.py) | [模块组合测试](../tests/test_modules.py)，包括临时关卡的简报和命令 |
| 通用试验场共用一张河道木桥小图，可单测补车、占井、过桥拦截或合测 AI 经济与生产 | [trials.py](../missions/trials.py) 和[使用说明](skill/references/editing.md#通用试验场) | `tests.test_modules.ProvingGroundTest` 检查桥面、矿路、油井归属、计时与生产订单、配置隔离和单一输出。实测状态见下文 |
| 试验场可写地图局部 `[General]`、本地 AI 补车触发器和启用表 | [MinerRestock](../missions/defense.py) 和[第四轮对照](skill/references/editing.md#第四轮矿车补造对照) | `test_restock_changes_only_minimum_defense_rule` 检查对照条件。第三轮未补车，第四轮待实测 |
| 两关按编号注册，第一关六个版本，第二关独立默认版，目录和地图名分别解析 | [missions/registry.py](../missions/registry.py) | `tests/test_golden.py` 和 `tests/test_mission02.py` |
| 第二关「海峡封锁」的海陆通路、母港保护、四目标、六波开局、双基地生产、海陆拦截和三档经济 | [mission02.py](../missions/mission02.py)、[build02.py](../missions/build02.py) | [verify02.py](../missions/verify02.py) 和 [test_mission02.py](../tests/test_mission02.py)，含 20 波扩容和航道阻塞 |
| 两关七个版本的成品字节数和 SHA-256 回归 | [tests/test_golden.py](../tests/test_golden.py) | 每次 `unittest discover` |
| 开局波次按版本时间表与路线读回校验，检查小防守图的断援、大图保留订单及胜负判定 | [snow_echo.py](../missions/snow_echo.py)、[south_bay.py](../missions/south_bay.py) | `test_echo.py` 与 `test_triggers.py`，含 10、11、20 波扩容测试 |
| 三档经济配置与目标值静态核对，实际结算待测 | [三档经济标准](challenge-comparison.md#后续关卡的经济标准) | `verify_economy` 和 `test_damaged_economy` 检查转交、一次性收益和精炼加成 |
| 十组地面订单和一组北岭条件空袭。反应堆损毁后订单继续，后期增加袭矿和袭电 | [missions/production.py](../missions/production.py) | `verify_echo.py` 的 `verify_production`、`test_triggers.py` |
| 四处补防（任务触发器 + 动作 4 定时补员，`Max=1`） | [missions/production.py](../missions/production.py) | `verify_echo.py` 的 `verify_production`、`test_triggers.py` |
| 苏军基地重建计划，按优先顺序写入 `NodeCount` 和建筑原坐标 | [rebuild_nodes](../missions/economy.py) 与 [GrandBay](../missions/grand_bay.py) | `verify_industry` 对照实际建筑检查节点缺失、重复、错位和顺序 |
| 两支计时反扑，800 刻从北岭出发，1350 刻从实验室方向出发 | [missions/grand_bay.py](../missions/grand_bay.py) 的 `counterattacks` | `verify_echo` 检查计时、路线、编组和 `Full=no` |
| 三线反击 C，13 组循环攻势、两岸同轮出击、V3 攻坚、6 处护矿和 2 路反扑 | [CoordinatedFronts](../missions/fronts.py) 和 [改图手册](skill/references/editing.md#三线反击-c-版的联动) | `test_coordinated_assaults`、`test_later_queue_collision`、`test_coordinated_responses` 和 `test_damaged_coordinated_orders` |
| 三线反击 A/B，三处结盟基地独立资金、生产、重建和补防，取消脚本补车与敌后油井，北岭双艇空袭，中路一次直接增援 | [missions/fronts.py](../missions/fronts.py) 和 [改图手册](skill/references/editing.md#三线反击对照实验) | `test_global_ai_pair`、`test_independent_bases`、`test_damaged_fronts` |
| 原 `--large` 八辆初始矿车损失后请求补造，三名苏军工程师分别瞄准一座油井，三段越线拦截 | [register_support](../missions/defense.py) 和 `GrandBay.alarm_lines` | `verify_support`、`test_damaged_support_orders` 及冰面绕行测试 |
| 触发器 ID 分配与冲突检测，写盘前段键一致性和 53/54 引用校验 | [ra2map/triggers.py](../ra2map/triggers.py)、`TriggerWriter.check_sections` | `tests/test_triggers.py` |
| 建筑试放与空位搜索（`--suggest` / `--add`），不覆盖成品 | [missions/probe.py](../missions/probe.py) | 命令输出 |
| 简报、据点图、预览图绘制 | [通用简报](../missions/briefing.py)、[第一关](../missions/build_echo.py)、[第二关](../missions/build02.py) | 导出目录 PNG |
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
| 按先遣队实际推进情况切换战术 | [后期换目标](mission-patterns.md#后期换目标) | 有小队设置局部变量的样本。尚未实现按出发、越线和超时互斥选择后续订单的模块 |
| 结盟、敌对、整方接管、空降与超时空增援 | [AI 支援](mission-patterns.md#ai-支援)、[特色攻击](mission-patterns.md#特色攻击) | 仅友军增援已实现，其余未生成 |
| 分阶段开放地图与自定义游戏内提示 | [和平使命案例](mission-patterns.md#分阶段开放地图)、[侦察与提示](mission-patterns.md#侦察与提示) | 已能调查外部样本，尚无分阶段范围生成、倒计时标题和 CSF 打包 |

## 实机结果与待验证项

**通用试验场**　[复测方法](skill/references/editing.md#通用试验场)

- `base` 基础布置中，玩家过桥和矿车运行正常。苏军没有自行建设兵营和重工，未设置拦截和进攻订单。
- `intercept` 首轮实机通过四项。北岸兵营和重工预置正常，盟军坦克自动往返，首次过桥警报和三名动员兵响应正常，重复过桥未再次触发。
- 首轮第五项在南桥头一次增援两辆犀牛，实机只观察到一辆。原因未定，同队双车同时到场仍未验证。
- `intercept` 分批增援版复测 **5 项全部通过**。① 两辆犀牛先后从南桥头和右侧雪地出现。② 第二辆主动向玩家基地进攻。③ 光棱塔自动切换目标并连续开火。④ 机枪碉堡在敌人进入射程后开火。⑤ 玩家基地供电正常。两辆犀牛来自独立的直接增援。
- [第二轮 `economy`](skill/references/editing.md#第二轮-ai-经济与自主生产) 实机通过 ① 工程师占井、② 初始矿车采矿卸矿、④ 重工持续造犀牛和 ⑤ 犀牛过桥进攻，玩家反馈出坦克偏慢。**③ 连续补车未通过**。玩家击毁矿车后看到 AI 补了 1 辆，再次击毁后未见继续补造。首批是否按时自动销毁、新车是否成功卸矿尚未确认。
- [第三轮 `recovery`](skill/references/editing.md#第三轮补车补防与切断生产) 实机通过 ② 犀牛出厂和过桥节奏、④ 北岸守军主动迎击、⑤ 守军全灭后兵营补员、⑥ 拆掉唯一重工后停止出坦克。**①、③ 未通过**。两辆初始矿车自动销毁后始终没有新矿车出厂，未达到两辆，无法单独判断满额停造。没有证据表明已接到矿车订单或被犀牛挤占。正式关卡的重建与恢复生产另测。
- [第四轮 `restock`](skill/references/editing.md#第四轮矿车补造对照) 只关闭 AI 最低防守队数要求，保留第三轮全部订单。已静态校验，观察能否同时维持犀牛出击和矿车补造，待实测。

**第二关「海峡封锁」**　[本关验收记录](strait-blockade.md#验收记录)只包含静态检查。首次实测重点为船厂出舰、反潜、绕岛、登陆、两轮补车、掉电重建、三档结算与四目标判定。没有沿用第一关的实机结论。

**上轮强化生产版（`bb04b0a`）**　玩家实测基础功能、日常经济、生产、持续进攻和建筑重建正常。前几波难度、地图大小合适。矿车全灭后未见补车，无人占井。部分坦克和基洛夫滞留，反攻时部分守军不接战，后期难度停滞。胜负条件未测。此前曾实测 `Full=no` 的防空车护航队不装车。

**三线反击 C 加强版**　[复测清单](snow-echo.md#c-版实机复测)覆盖两岸合流、V3 接战、三艘基洛夫出击、护矿和跨岸反扑。每矿厂目标调整为 2 辆，连续补车和实际出兵强度仍待玩家验证。

**三线反击 A/B（`37f45f5`）**　[玩家实测](snow-echo.md#三线反击实机结果)两版均有坦克进攻、北岭基洛夫出击、守军接战和反应堆重建。西岸首次全灭会补车，第二次均未立即观察到补车。B 版另在拆矿厂后看到重工出两辆矿车。两轮损失后稳定恢复采矿与卸矿仍未通过，尚不能归因于全局 AI 或生产优先级。两岸无实验室也能重建核电厂，核电厂前置覆盖与基地节点的影响未分离。

**原机动反击版（`--large`）**　详见[复测步骤](snow-echo.md#大图实机复测)。静态读回和触发时间推演无法确认引擎实际生产、卸矿和寻路。待测项目如下。

- 工程师能否占领三处油井。打光初始和补造的矿车后，分别观察新车出厂、采矿和卸矿。
- 坦克、基洛夫能否离厂和接战。越线后的拦截与四处守军补员是否有效。持久战中矿车、电厂是否遭到袭击。
- 炸反应堆后能否重建、恢复供电和持续进攻。重建后仍应保留胜利进度。验证占领实验室获胜、实验室被毁判负。
- 日常经济正常尚不足以确认三档精确数值。各档分别核对苏军 2 / 4 / 8 座精炼仓、20,000 / 30,000 / 50,000 启动金和同矿 1.5 / 2 / 3 倍结算。

## 文档索引

- 设计规则与验收标准：[design-principles.md](design-principles.md)
- 关卡玩法与复测项：[雪原回声](snow-echo.md)、[海峡封锁](strait-blockade.md)
- 新关从零创建流程：[new-mission.md](new-mission.md)
- 任务包对照与统计：[challenge-comparison.md](challenge-comparison.md)、[conquest-comparison.md](conquest-comparison.md)
- 按玩法查机制案例：[mission-patterns.md](mission-patterns.md)
- 资料入库与临时分析管理：[artifact-policy.md](artifact-policy.md)
