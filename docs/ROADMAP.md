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
| 开局固定波次、反应堆断援、胜利 / 失败判定 | [snow_echo.py](../missions/snow_echo.py)、[south_bay.py](../missions/south_bay.py) | `verify_echo.py` 胜负组合、`test_echo.py` |
| 持续生产：动作 4 请求组队、动作 53/54 启停循环、工厂订单 | [missions/production.py](../missions/production.py) | `verify_echo.py` 的 `verify_production`、`test_triggers.py` |
| 四处补防（`AITriggerTypes` 本地规则 + 逐条启用） | [missions/production.py](../missions/production.py) | `verify_echo.py`、`test_echo.py` |
| 触发器 ID 分配与冲突检测，写盘前段键一致性和 53/54 引用校验 | [ra2map/triggers.py](../ra2map/triggers.py)、`snow_echo.check_sections` | `tests/test_triggers.py` |
| 建筑试放与空位搜索（`--suggest` / `--add`），不覆盖成品 | [missions/probe_echo.py](../missions/probe_echo.py) | 命令输出 |
| 简报、据点图、预览图绘制 | [missions/build_echo.py](../missions/build_echo.py) | 导出目录 PNG |
| 任务包批量分析（增援 / 组队 / 难度位统计） | [ra2map/campaign_stats.py](../ra2map/campaign_stats.py) | `tests/test_campaign_stats.py` |

## 已记录设计、尚未实现

这些在 `docs/` 里有方案，但当前导出地图**没有**对应改动。实现前不要对外说“已支持”。

| 设计 | 出处 | 现状 |
|---|---|---|
| 三档战役经济（玩家 8,000；AI 20,000 / 30,000 / 50,000；交矿 1.5 / 2 / 3 倍） | [挑战对照 · 经济标准](challenge-comparison.md#后续关卡的经济标准) | 当前南湾导出仍为玩家 8,000、AI 12,000；难度分支与结算倍率均未写入地图 |
| 多据点独立基地、占领前哨获得维修或第二阵营建设 | [征服对照 · 下一版优先顺序](conquest-comparison.md#南湾下一版的优先顺序) | 仅设计建议，地图未变 |
| 后期调兵分工：西岸常规装甲、东岸重装突击、北岭空袭小队 | 同上 | 当前只有东西两路 `Assault` 循环，无空袭、无按据点分工 |
| 首次进入中场触发反扑等动态进攻 | 同上 | 未实现，现有触发全部按计时或目标毁坏推进 |
| 工厂被毁后自动重建 | [改图手册 · 持续生产与补防](skill/references/editing.md#持续生产与补防) | `NodeCount=0`，没有配置重建节点；拆掉工厂只影响该厂产能 |
| 第二关及之后的独立任务 | [新关清单](new-mission.md) | 只有第一关「雪原回声」三个版本 |
| 阵营模板泛化（玩家方 / 敌方不再写死盟军、苏军） | `snow_echo.TEMPLATE` 与 `write()` | 模板、房色、国家索引仍写死第一关 |
| 多任务共用的版本注册表 | [registry.py](../missions/registry.py) | 当前只注册第一关的三个版本；第二关需扩展或另建 |

## 待实机验证（静态检查通过，需进游戏确认）

静态检查只读地图数据、推演触发与时间参数，不模拟引擎。以下项目必须按[大图实机复测](snow-echo.md#大图实机复测)在游戏内确认：

- 地图能否载入、岸线与半格地形是否拼接正常；
- 苏军武装矿车是否真的往返矿区与矿厂、卸矿结算是否正常；
- 兵营、重工是否按订单出兵，动作 4 的组队是否被引擎接受；
- 守军损失后四处补防是否前往各自集结点；
- 守完六波后两轮后续装甲队的实际抵达时间、是否卡队；
- 提前炸掉西岸 / 东岸反应堆后断援是否生效（已出发部队应保留）；
- 光棱塔等建筑的供电、`Full=no` 护航小队是否分别出现；
- 第三座反应堆与实验室的胜负判定，实验室被毁判负。

## 文档索引

- 关卡玩法与复测项：[snow-echo.md](snow-echo.md)
- 新关从零创建流程：[new-mission.md](new-mission.md)
- 任务包对照与统计：[challenge-comparison.md](challenge-comparison.md)、[conquest-comparison.md](conquest-comparison.md)
- 早期五关草案（仅玩法构想，字段有误，不可直接生成）：[红警2-挑战24关-后续关卡设计.md](红警2-挑战24关-后续关卡设计.md)
