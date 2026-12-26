---
name: ra2-map-minimap
description: 修改和生成本项目的红警 2 战役地图，试放建筑，调整地形、资源、出兵与任务触发，检查通路并从 .map 生成 PNG。也适用于只预览或比较已有地图。
---

# 红警 2 地图修改与预览

本文件是仓库内的正式文档。本地 `.workbuddy-ai/skills/ra2-map-minimap/SKILL.md` 只是 Skill 发现入口并指向本文件；`.workbuddy-ai/` 整目录已被 Git 忽略。

从项目根目录运行。当前项目使用 `.venv\Scripts\python.exe`，依赖来自根目录 `requirements.txt`。渲染器只读输入地图。

## 先区分任务

- **验证功能与排错**　按[验证流程](references/editing.md#功能验证与排错流程)先查资料、再找成熟案例、离线验证、最后实机确认。先看[实测记录与当前安排](../ROADMAP.md#实机结果与待验证项)。确需实机时，用[通用试验场](references/editing.md#通用试验场)先测单项，相关单项实机通过后再在小图组合，最后才验收正式大图。
- **准备试玩**　确定试玩版本后，助手负责[备份、换图、核验和开启记录](references/editing.md#实机前核对游戏和地图版本)。用户只负责进游戏测试，结束后由助手停录并分析。
- **排查 AI 经济和重工**　先查[原版战役自动记录](references/editing.md#原版战役自动记录)的本地 TXT 与 CSV，再用 `python -m ra2map.live_report` 回放同名 `.r2log`。按已加载的脚本和时间区分同名地图。旧日志缺字段时可用[存档分析](references/editing.md#只读分析原版存档)交叉核对。
- **新建关卡**　按[新关清单](../new-mission.md)继承 `Campaign`，注册版本并补成品基线。设计前先按玩法查[地图设计知识库](../mission-patterns.md)，了解现有案例、可复用模块和实测状态。新增资料按[资料保存规范](../artifact-policy.md)归档，结论写进文档、不留孤儿 CSV。
- **修改生成的关卡**　读[改图手册](references/editing.md)，从对应版本的 Python 配置入手。用 `python -m missions.build --list` 选择关卡与版本。`--probe` 临时试跑，`--verify` 只读成品，去掉操作参数后正式导出。新增敌军建筑有可直接执行的[试放实例](references/editing.md#试放苏军建筑)。
- **仅看图、比对外部文件**　跳到[任意地图](#任意地图)。`build_echo.py` 从项目模板重建任务，不能用来保留用户给的任意地图内容。
- **研究压缩、坐标、地形错位**　读[格式记录](references/format-notes.md)，实际读写库在 `ra2map/maplib.py`。早期实验笔记含已淘汰的解析方式。

## 第二关

[海峡封锁](../strait-blockade.md)使用独立的 `missions/mission02.py` 和海陆校验器。按[手册](references/editing.md#第二关海峡封锁)运行 `python -m missions.build 2 --probe`、`python -m missions.build 2` 和 `python -m missions.build 2 --verify`。展示 `新关卡/02-海峡封锁/作战简报.png`，附 `all02s.map`、`preview.png` 与独立试玩副本 `独立试玩/all01t.map`。不要覆盖第一关。

## 第一关

用户偏好大地图，先防守、后反击。当前预览版为“雪原回声 · 南湾防线”大地图版，地图 168 × 180，可玩范围 156 × 160。布局、矿车和生产订单在 `missions/grand_bay.py`，前六波沿用 `missions/south_bay.py`，第一关目标在 `missions/snow_echo.py`，通用生成逻辑在 `missions/core.py`。设计后续关卡时参考[持续生产与补防](references/editing.md#持续生产与补防)，核对敌方能否采矿、持续出兵、补防，以及截矿和拆厂能否减压。大图摧毁反应堆后保留订单。占井、补车、滞留和越线拦截看[排查步骤](references/editing.md#排查滞留占井与补车)。

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build_echo --large
.\.venv\Scripts\python.exe -B -X utf8 -m missions.verify_echo --large
~~~

输出目录为 `新关卡/01-雪原回声-大地图防守反击/`。总览用 `作战简报.png`，调整苏军优先展示 `苏军据点.png`，调整基地用 `南湾防线.png`，附同目录的 `preview.png` 和 `all01t.map`。用户先看图确认，再自行进游戏测试。

### 三线反击对照版

要测原生补车和三个独立据点时，按[对照实验步骤](references/editing.md#三线反击对照实验)依次给 `probe_echo`、`build_echo`、`verify_echo` 指定 `--fronts A` 或 `--fronts B`。不要和 `--large` 一起传。两版共用 `missions/fronts.py` 的配置，输出到独立目录。只有地图内全局 AI 触发器开关不同。保留原南湾大图供比较，结果标明具体版本。

### 三线反击 C 加强版

要加强两岸协同、远程攻坚和截矿反应时，用 `--fronts C`。三个命令都应单独传入这个参数。配置和核验步骤见[联动手册](references/editing.md#三线反击-c-版的联动)。`苏军据点.png` 的时间表展示发单时刻，青色圆环指向护矿点。A、B 的单变量对照关系不适用于 C 版。

### 南湾防线小图版

用户指定原尺寸的南湾防线时，用以下命令生成和检查。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build_echo --defense
.\.venv\Scripts\python.exe -B -X utf8 -m missions.verify_echo --defense
```

默认先展示 `新关卡/01-雪原回声-防守反击/南湾防线.png`，附同一目录下的 `作战简报.png`、`preview.png` 和 `all01t.map`。不要把不同版本的图和地图配对。

### 环湖公路原版

调整“雪原回声”原版时编辑 `missions/snow_echo.py`，用下列命令生成独立地图并从写出的文件读回、检查和出图。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m missions.build_echo
```

默认展示 `新关卡/01-雪原回声/作战简报.png`，附无标注的 `preview.png` 和地图文件链接。原来的 `新关卡/all01t.map` 是早期样图，勿混用。同名输出会更新。仅预览时保持游戏目录不变。

## 任意地图

```powershell
$python = '.\.venv\Scripts\python.exe'
$map = '.\新关卡\01-雪原回声-大地图防守反击\all01t.map'   # 或换成用户指定的地图
& $python -X utf8 -m ra2map.render_minimap $map '.\样图全图.png' --scale 6
& $python -X utf8 -m ra2map.render_minimap $map '.\样图部署.png' --local --scale 12
& $python -X utf8 -m ra2map.render_minimap $map '.\样图地形.png' --local --terrain-only --scale 12
```

- 默认输出整图，比例为 4。可选 `--scale 2..40`，单图最多 4800 万像素。
- `--local` 按 LocalSize 裁切，查看可玩区域。比较图片时两侧参数要相同。
- `--terrain-only` 隐藏建筑和部队，保留地形、覆盖物与树木。
- `--viewport` 只画示意框。默认关闭，避免误认成游戏镜头。
- 脚本报告地形总数和未分类数量。覆盖层解码错误会停止，勿用截断或猜测的数组代替。
- 若附带游戏截图，先裁到实际雷达范围再比较阵营分布。留意截图可能已有移动、迷雾、视口和颜色差异。

## 解释预览

坐标、阵营归属、地形编号、高度、树木、矿区和初始单位均读自文件。使用自绘图标、近似占地和地貌颜色。SNOW 支持最完整，其他剧场只识别常见编号。默认不叠加触发器和动态寻路。简报中的虚线根据本关增援路点估算。

每个地形记录都参与绘制，保留半格位置。矿区使用两份 512×512 的覆盖层，树木来自 Terrain。详细算法、数据范围和核验方法见 [格式记录](references/format-notes.md)。
