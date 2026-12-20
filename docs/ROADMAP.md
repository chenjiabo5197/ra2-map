# 功能状态与路线

本页只回答一件事：某项能力是**代码里已经有并通过静态检查**，还是**文档里只有设计**，还是**已经生成但需要进游戏确认**。改代码或写新文档时同步更新此表。文档里出现“建议”“目标”“草案”字样，一律按“未实现”读。

## 已实现（有代码，离线可验证）

| 能力 | 代码 | 检查 |
|---|---|---|
| `.map` 读写、LZO / Format80 编解码、覆盖层解包 | [ra2map/maplib.py](../ra2map/maplib.py) | `tests/test_echo.py` |
| 等距投影与保留半格的 PNG 渲染，支持 `--local`、`--viewport`、`--terrain-only` | [ra2map/render_minimap.py](../ra2map/render_minimap.py) | 预览输出与 [格式记录](skill/references/format-notes.md) |
| 雪原地形生成：湖岸、高地、公路、矿区、树林、建筑落位 | [missions/snow_echo.py](../missions/snow_echo.py) | `test_echo.py` 地形与通路 |
| 三个版本的统一注册与解析（`--large` / `--defense` / 默认） | [missions/registry.py](../missions/registry.py) | `tests/test_golden.py` |
| 三版本成品字节级哈希回归（防止重构悄悄改图） | [tests/test_golden.py](../tests/test_golden.py) | 每次 `unittest discover` |
| 开局波次按版本时间表与路线读回校验，检查反应堆断援和胜负判定 | [snow_echo.py](../missions/snow_echo.py)、[south_bay.py](../missions/south_bay.py) | `test_echo.py` 与 `test_triggers.py`，含 10、11、20 波扩容测试 |
| 三档经济配置与目标值静态核对，实际结算待测 | [三档经济标准](challenge-comparison.md#后续关卡的经济标准) | `verify_economy` 和 `test_damaged_economy` 检查转交、一次性收益和精炼加成 |
| 两岸共八组地面订单和一组北岭空袭。空袭需要玩家建过盟军实验室，三处反应堆分别断援 | [missions/production.py](../missions/production.py) | `verify_echo.py` 的 `verify_production`、`test_triggers.py` |
| 四处补防（任务触发器 + 动作 4 定时补员，`Max=1`） | [missions/production.py](../missions/production.py) | `verify_echo.py` 的 `verify_production`、`test_triggers.py` |
| 苏军基地重建计划，按优先顺序写入 `NodeCount` 和建筑原坐标 | `Mission.rebuild_nodes` 与 [GrandBay](../missions/grand_bay.py) | `verify_industry` 对照实际建筑检查节点缺失、重复、错位和顺序 |
| 两支计时反扑，800 刻北岭编组含两名工程师，1350 刻从实验室方向出发 | [missions/grand_bay.py](../missions/grand_bay.py) 的 `counterattacks` | `verify_echo` 检查计时、路线、编组和 `Full=no` |
| 触发器 ID 分配与冲突检测，写盘前段键一致性和 53/54 引用校验 | [ra2map/triggers.py](../ra2map/triggers.py)、`snow_echo.check_sections` | `tests/test_triggers.py` |
| 建筑试放与空位搜索（`--suggest` / `--add`），不覆盖成品 | [missions/probe_echo.py](../missions/probe_echo.py) | 命令输出 |
| 简报、据点图、预览图绘制 | [missions/build_echo.py](../missions/build_echo.py) | 导出目录 PNG |
| 任务包批量分析（增援 / 组队 / 难度位统计） | [ra2map/campaign_stats.py](../ra2map/campaign_stats.py) | `tests/test_campaign_stats.py` |

## 已记录设计、尚未实现

这些在 `docs/` 里有方案，但当前导出地图**没有**对应改动。实现前不要对外说“已支持”。

| 设计 | 出处 | 现状 |
|---|---|---|
| 多据点独立基地、占领前哨获得维修或第二阵营建设 | [征服对照 · 下一版优先顺序](conquest-comparison.md#南湾下一版的优先顺序) | 仅设计建议，地图未变 |
| 玩家进入指定区域触发反扑 | 同上 | 当前反扑按计时（800 / 1350）推进，尚未接入区域进入事件（需 CellTags，验证器目前禁止该段） |
| 工程师定向占领油井 | [主动行为](design-principles.md#三敌方的主动行为用户-2026-12-20-明确) | 北岭编组沿 16→11→6 反扑，脚本没有指定油井目标 |
| 第二关及之后的独立任务 | [新关清单](new-mission.md) | 只有第一关「雪原回声」三个版本 |
| 阵营模板泛化（玩家方 / 敌方不再写死盟军、苏军） | `snow_echo.TEMPLATE` 与 `write()` | 模板、房色、国家索引仍写死第一关 |
| 多任务共用的版本注册表 | [registry.py](../missions/registry.py) | 当前只注册第一关的三个版本，接入第二关时在这里按关卡分组 |

## 待实机验证（静态检查通过，需进游戏确认）

静态检查只读地图数据、推演触发与时间参数，不模拟引擎。2026-12-20 已实测通过的项目：地图载入、矿车往返与卸矿、重工循环出装甲、`Full=no` 护航不装车、供电、后期装甲按时抵达且不卡路。仍需在**改造后的新地图**上确认的项目：

- 强化生产版逐档新开局，核对苏军 2 / 4 / 8 座精炼仓、20,000 / 30,000 / 50,000 启动金和同矿 1.5 / 2 / 3 倍结算。转交发钱及加成叠加仍待实机确认。
- 观察步兵、磁能坦克和天启是否持续生产。核对盟军实验室与 1890 计时共同限制首艘基洛夫、北岭断援后停止空袭。
- 四处补防：改任务触发器后，杀光守军是否补员、是否前往集结点（旧 AITriggerTypes 版实测无补员，已替换）；
- 建筑重建：炸掉工厂或电厂后，苏军是否按 `NodeCount` 在原位重建、断电是否优先恢复供电；
- 中期与后期反扑（800 / 1350 刻）是否实际到达，记录工程师到达后的行为。
- 提前炸掉西岸 / 东岸反应堆后断援是否生效（已出发部队应保留）；
- 第三座反应堆与实验室的胜负判定，实验室被毁判负；
- 截矿后对比工厂出兵速度（经济是否真的影响生产）。

## 文档索引

- 设计规则与验收标准：[design-principles.md](design-principles.md)
- 关卡玩法与复测项：[snow-echo.md](snow-echo.md)
- 新关从零创建流程：[new-mission.md](new-mission.md)
- 任务包对照与统计：[challenge-comparison.md](challenge-comparison.md)、[conquest-comparison.md](conquest-comparison.md)
- 早期五关草案（仅玩法构想，字段有误，不可直接生成）：[红警2-挑战24关-后续关卡设计.md](红警2-挑战24关-后续关卡设计.md)
