# 从零创建第二关

在「雪原回声」之后新建独立任务，先读[关卡设计准则](design-principles.md)和[功能状态](ROADMAP.md)。如果只想给第一关加波次或改布局，直接按[改图手册](skill/references/editing.md)操作。

## 0. 先明确哪些能直接用

| 模块 | 能否直接用于第二关 | 说明 |
|---|---|---|
| [ra2map/maplib.py](../ra2map/maplib.py) | 可以 | 地图读写、压缩、覆盖层、投影，与关卡无关 |
| [ra2map/render_minimap.py](../ra2map/render_minimap.py) | 可以 | 任意 `.map` 预览 |
| [ra2map/triggers.py](../ra2map/triggers.py) | 可以 | `TriggerIds` 分配器，与关卡无关 |
| [ra2map/campaign_stats.py](../ra2map/campaign_stats.py) | 可以 | 分析外部任务包 |
| [missions/production.py](../missions/production.py) | 基本可以 | `Production.allocate/register` 可复用；它从 `snow_echo` 导入 `RED`、`TEMPLATE`，新关若改阵营需先解除这层依赖 |
| [missions/snow_echo.py](../missions/snow_echo.py) | 作为参考 | `Mission` 类混合了第一关数据与通用生成流程；新关应新建自己的模块，不要往第一关类里加分支 |
| [missions/verify_echo.py](../missions/verify_echo.py) | **不能** | 波次按版本配置核对，尺寸、路线、生产和胜负条件仍绑定第一关，第二关需另写验证 |

## 1. 确定版本与输出目录

1. 选地图尺寸与 `LocalSize`，确认 `W + H ≤ 512`（密集格数为 `(2W-1)×H`，当前生成器限制）。
2. 决定玩家与敌方阵营、地图文件名（如 `all02t.map`）、`新关卡/` 下的输出目录。
3. 在 `missions/` 新建 `mission02.py`（或按关卡建子目录），类名如 `Mission02`。
4. 在 [missions/registry.py](../missions/registry.py) 集中注册。当前 `VARIANTS`、`select()` 和 `for_class()` 只识别第一关。接入第二关时先按关卡分组，再在各关内解析版本键，保留第一关现有命令与输出目录。测试两关的同名版本能否各自解析到正确的类、目录和地图文件。

## 2. 编写本关的任务类

参考 [snow_echo.py](../missions/snow_echo.py) 中 `Mission` 的类属性，逐项确定本关配置。

- **基础**：`variant`、`width/height/local`、玩家/敌方所属方、`credits`（单位百）、初始视野、`NextScenario`（独立任务留空）。
- **地形**：`highways`、`river`、`ridges`、`landscape` 等方法决定海岸、高地、公路。固定随机种子（`self.rng = random.Random(<新种子>)`）。
- **点位**：`points` 路点表，命名与编号只在本关内一致即可，但 `verify` 要按语义检查（入口、汇合点、目标）。
- **部署**：`base`、`defenses`、`neutral`、`vehicles`、`infantry`、`armor`、`patrols`、`dogs`、`deposits`、`forests`。
- **波次**：`waves` 每项 `(事件13参数, 出生路点, [(数量, 单位ID), ...])`；`approaches` 路线；`reserve` 反击援军。
- **生产（可选）**：类属性 `production = Production(assaults=(...), guards=(...), iq=..., credits=...)`，在 `__init__` 里先置 `self.production_ids = None`，在 `triggers_for_mission` 里分配。

## 3. 触发器编号一律走分配器

```python
from ra2map.triggers import TriggerIds

def triggers_for_mission(self):
    self.ids = TriggerIds()
    # 先保留本关目标需要的固定编号。
    self.ids.claim(0, 'mission start')
    # 盟军增援也要占一个编号。用返回的起点生成触发器及其引用。
    count = len(self.waves) + int(bool(self.reserve))
    if count:
        first = self.ids.claim_block(count, 'Waves and reserve', start=10)
        wave_ids = range(first, first + count)
    self.production_ids = self.production.allocate(self.ids) if self.production else None
    if self.counterattacks:
        counter_start = self.ids.claim_block(len(self.counterattacks), 'Counterattacks', start=30)
```

- 可选的 `reserve`、`production` 和 `counterattacks` 缺省时分别设为 `None`、`None` 和 `()`。`trigger(num, ...)` 写段前检查 `self.ids.check(num)` 并拒绝重复写入。`write()` 开头调用 `check_sections()`，参见 [snow_echo.py](../missions/snow_echo.py)。
- 记住三套独立命名空间：`Triggers/Tags/Events/Actions` 共用触发器号；`TeamTypes/TaskForces/ScriptTypes` 共用 `03kknnnn` 计数器；`AITriggerTypes` 独立。
- 不要复用第一关的编号语义（例如第一关用 0/1/2 号触发器记录反应堆摧毁进度），第二关重新定义。
- 新增波次或订单后跑一次“多波子类”式测试（参考 [tests/test_triggers.py](../tests/test_triggers.py)），确认没有编号冲突。

## 4. 布局与试放

- 复用 `probe_echo.py` 的思路写本关的 `probe02.py`：把源码生成到临时目录，读回校验，支持 `--suggest <TYPE> <u> <v>` 找空位、`--add` 试放建筑，退出即清理。
- 新建筑类型要同步四处：`FOUNDATIONS`（逻辑占地，可含出车空间）、渲染器 `FOOTPRINT`（预览尺寸）、`probe_echo.SUPPORT`（可试放类型）、`build_echo` 的图例。
- 建筑落位顺序：先放固定基地与据点，再放随机树/矿，最后放 `outposts`。顺序变化会改变随机散布，进而改变成品哈希。

## 5. 生成与静态验证

- 新建 `build02.py` / `verify02.py`，共用“临时目录生成 → 读回校验 → 画图 → 全部成功后替换输出”的流程（参考 `build_echo.py` 与 `verify_echo.checked_generate`）。
- 验证项按本关设计写，至少覆盖：
  - 尺寸、地形格数、半格 tile 投影都在可玩区内；资源编码合法；树与矿不重叠；
  - 建筑占地不重叠、不压水/悬崖/岸线/树/矿，所有建筑和单位可达，矿点可达；
  - 入口/通道净空、绕后阻断（`verify_gate` 思路）、车队路线宽度；
  - 胜负条件的所有组合；
  - 触发引用完整性：动作 53/54 指向存在的触发器、动作 80 的队伍存在、`Full=no` 护航规则。
- 验证器**不要写死触发器编号**：按角色找（事件特征、动作 4/53/54/80、所属方），否则加一波就失效。参考 `verify_production` 的写法。

## 6. 测试与回归

- 为第二关单独记录成品 SHA-256 和字节数。参考 [tests/test_golden.py](../tests/test_golden.py)，保持每关的基线键与该关注册的版本一致。
- 新增本关测试：触发器不冲突子类、反应堆被毁后保留进攻订单、胜负条件边界、多波扩容。
- 跑全量：`.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -v`。

## 7. 文档与交付

1. 新建 `docs/<第二关>.md`：玩法、波次表、输出目录、生成/验证命令、实机复测项。
2. 更新 [ROADMAP.md](ROADMAP.md)：把对应项从“已记录设计”移到“已实现”，并把实机未验证项列进“待实机验证”。
3. 更新 [README.md](../README.md) 版本表与 [AGENTS.md](../AGENTS.md) 的“当前版本”说明。
4. 新踩的坑写入 [改图手册](skill/references/editing.md) 或 [格式记录](skill/references/format-notes.md)。
5. 导出后展示 PNG 与地图路径，区分静态检查结论和实机结果。

## 常见坑

- **编号撞车**：手写 `10+n` 波次与生产起点 20 冲突（第一关曾出现，10 波 + reserve 会撞上生产触发器）。一律用 `TriggerIds`。
- **测试也写死编号**：只加分配器不够，`tests/` 里替换字节的断言也要改成按角色定位。
- **改随机顺序**：新增或移动 `rng` 调用会改变树/矿散布，黄金哈希会失败。确属有意改动时重新记录基线并在提交说明里写清。
- **共用列表原地修改**：子类只改大图时定义新列表，不要 `append` 父类列表。
- **把建议当实现**：[挑战对照](challenge-comparison.md)与[征服对照](conquest-comparison.md)里的经济档位、空袭、多据点都是设计建议，当前导出未包含。新关若要采用，需重新设计并验证，不能只改文档。
- **验证器绑定第一关**　新关独立核对布局、时间表和胜负条件。扩波测试走完整的导出和读回校验，保留生产、反扑和重建。
