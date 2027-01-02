# 资料保存规范

做关卡和调查任务包会不断产生文档、脚本、统计表和临时分析。本页规定哪些进 Git、放在哪、怎么更新，避免积累的知识散落在被忽略目录里丢失，也避免留下没人看的孤儿文件。

**从仓库文档开始查。可重新生成的原始数据保留在本地，复核结论和工具随仓库保存。**

[资料分类与入库范围](#资料分类与入库范围) · [知识层怎么写](#知识层怎么写) · [临时分析与孤儿文件](#临时分析与孤儿文件) · [刷新任务包调查数据](#刷新任务包调查数据) · [提交前检查](#提交前检查) · [各层入口](#各层入口)

## 资料分类与入库范围

| 层 | 例子 | 位置 | 入库 |
|---|---|---|---|
| 知识层（结论、案例、规范） | `docs/mission-patterns.md`、`mission-pack-survey.md`、`design-principles.md`、各关说明 | `docs/` | ✅ 必须 |
| 工具层（可复现脚本） | `ra2map/pack_survey.py`、`ra2map/campaign_stats.py` | `ra2map/` | ✅ 必须 |
| 索引层（小体积检索表） | `data/pack-survey/maps.csv`（约 127 KB） | `data/` | ✅ 入库 |
| 文本层（大体积原始表） | `csf_labels.csv`（约 4 MB）、`summary.json`、`preview/` | `新关卡/分析/` | ❌ 不入库 |
| 原图层（外部任务包） | 100 个任务包的 `.map` / `.csf` | 用户自备目录 | ❌ 不入库 |

战役记录器生成的 TXT、CSV 和 `.r2log` 仅保留在本地 `新关卡/运行记录/`。按[回放方法](skill/references/replay.md#原版战役自动记录)核对本局配置、帧号和采样缺口后，将可复核的结论写入[对应试验记录](experiments/README.md)或[关卡实测记录](snow-echo/playtests.md)。记录器和分析工具随源码提交，自动化测试使用合成样本，无需提交存档或实机日志。

判断标准：**换一台机器、只有仓库时，缺了它还能不能按文档重新生成？** 能重生的大表不入库；不能重生的结论必须写进文档。

## 知识层怎么写

1. **先补现有条目，不轻易新建文件。** 新发现写进 [地图设计知识库](mission-patterns.md) 对应机制，或对应的对照/关卡文档。只有出现全新主题才新建 `docs/*.md`。
2. **每条机制保持三行**：案例（原图包号、文件名、触发器名）、可用程度（可配置 / 需扩展 / 实测）、验收（项目测试或实机观察）。详见知识库页首说明。
3. **区分三种证据**：任务包静态分析、本项目静态检查、具体版本实机结果。不要混写。
4. **新文档必须从入口可达**：至少被 `AGENTS.md`、`README.md` 或 `docs/ROADMAP.md` 引用，不留孤立文档。
5. 影响开发顺序或验收状态的结论同步到 [功能状态](ROADMAP.md#实机结果与待验证项)；新关配置写进对应关卡说明。

### 已有专题的维护

- 实测结果写入所属关卡或试验条目，保留版本、地图哈希、局标识、原始帧号、失败样本和缺读范围。更正旧判断时补充新证据，注明原结论适用的版本。
- [路线图](ROADMAP.md)维护当前安排和判断边界。[历次验证摘要](validation-history.md)保留早期阶段的结论。运行步骤放在[改图手册](skill/references/editing.md)与[回放手册](skill/references/replay.md)。
- 拆分长文时按完整章节迁移，配置与对应记录同页。更新站内链接，旧书签保留同名锚点和跳转。执行 `python -m unittest tests.test_documentation` 检查引用、索引和版本表。

## 临时分析与孤儿文件

在 `新关卡/分析/` 下做筛选、对比、导出 CSV 是正常的，但**不能留下没人引用的孤儿文件**：

- 用完先问：结论进文档了吗？进了就删 CSV；没进就补进文档再删。
- 每个留在 `新关卡/分析/` 的文件，至少应被某篇 `docs/` 文档引用，或属于 `pack_survey` 的固定输出（`maps.csv`、`csf_labels.csv`、`summary.json`）。
- 临时一次性脚本不要留在 `新关卡/分析/`，要保留就参数化后移进 `ra2map/`。

## 刷新任务包调查数据

原图需自备（如 `D:\BaiduNetdiskDownload\红警2任务001~152`，目录结构为「根目录/包名/地图文件」）。在项目根目录运行：

```powershell
$packs = '<任务包根目录>'
& .\.venv\Scripts\python.exe -B -X utf8 -m ra2map.pack_survey --packs $packs --out 新关卡\分析
if ($LASTEXITCODE -ne 0) { throw '任务包扫描失败，保留原索引' }
Copy-Item -LiteralPath .\新关卡\分析\maps.csv .\data\pack-survey\maps.csv -Force
```

扫描到空目录、地图或 CSF 解析失败时，命令以非零状态退出，旧表保持不变。成功后再同步 `maps.csv`，先检查地图数量和差异是否符合预期。`csf_labels.csv`、`summary.json` 留在本地。CSV 列含义和查询示例见[任务包调查](mission-pack-survey.md#按机制查原图)。

## 提交前检查

- [ ] 新结论写进了 `docs/`，不是只留在 CSV 或对话里
- [ ] 新脚本在 `ra2map/` 或 `missions/`，路径不硬编码到某个人的机器（用 `--packs` 这类参数）
- [ ] `data/pack-survey/maps.csv` 与最新一次 `pack_survey` 输出一致
- [ ] `新关卡/分析/` 没有无引用的孤儿文件
- [ ] 文档内部链接无断链
- [ ] 全量测试通过：`.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover`

## 各层入口

- 做新关先查[地图设计知识库](mission-patterns.md)；机制取舍以[关卡设计准则](design-principles.md)为准。
- 查原图与统计口径：[任务包调查](mission-pack-survey.md)。
- 代码改动与排查：[改图手册](skill/references/editing.md)。
- 格式与 CSF 结论：[格式记录](skill/references/format-notes.md)。
- 实现状态：[功能状态与路线](ROADMAP.md)。
