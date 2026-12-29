# LMU Data Analysis · Qt 桌面指南

## 启动与升级

Windows x64 桌面版自带 Qt 6，无需单独安装 Python、浏览器或 WebView2。以下三种形式使用同一份本机档案，任选一种即可。

- **安装版** `LMU-Data-Analysis-Qt-Setup-x64.exe` 为当前用户安装，提供开始菜单入口和可选桌面快捷方式。退出旧版后可覆盖安装，卸载时保留个人档案。
- **免安装版** `LMU-Data-Analysis-Qt-Portable-x64.exe` 可直接双击运行。每次启动会临时展开运行库，启动可能比安装版稍慢。个人档案仍在本机用户目录。
- **目录版** 完整解压到新目录，保留 `_internal`，双击 `LMU-Data-Analysis-Qt.exe`。旧的 V0.71 下载包继续使用 WebView2。

1. 关闭旧版和使用同一档案的网页服务。备份整个 `%LOCALAPPDATA%\LMU Data Analysis`，包括 `catalog.sqlite3`、`recordings`、`auto-import.json` 和赛道资源。曾使用 `--data-dir` 的用户备份该参数指定的目录。
2. 启动新版，核对会话数、最快圈、保存的区间和补录。沿用旧目录，无需重新导入。不同桌面窗口不能同时打开同一档案。查看日志可打开档案内的 `desktop.log`。
3. 换机时，先分别备份两端档案，再将备份复制到新电脑空目录，用 `--data-dir "D:\LMU-Archive"` 指定路径。设置中重新选择游戏录制目录。恢复备份前退出软件，保留当前副本。

## 录制与复盘

- 在 LMU 启用原生遥测，待写入结束后拖入一个或多个 `.duckdb` 文件，也可按 Ctrl+O。每份录制最多 256 MiB，至少 60 秒和一个完整圈。原文件保留，档案保存副本。内容重复会跳过，仍在写入的文件稍后重试。
- 设置中保存目录后，启动时自动扫描直接子文件。点击「立即扫描」会保存当前路径并扫描，留空后保存可关闭。查看导入结果了解失败原因。
- 赛道总览可组合筛选布局、车型、会话类型，搜索框支持日期和文件名。顶部统计和 CSV 覆盖整个档案。最近录制、预览和下方成绩跟随当前选择，无统计圈的驾驶段仍占一行。批量导入后，首页选中最后一份新增录制。启动扫描优先定位按文件修改时间倒序的第一份新增录制。
- 表格单击选中，方向键切换，双击或 Enter 打开支持的记录。按 Ctrl+C 复制当前单元格，右键可复制整行。单击表头排序，缺失项排在最后。手动拖动列边界或双击自动适应内容，宽度跟随档案保存，表头右键可恢复原顺序和自动列宽。
- 历史趋势按品牌筛选，默认对照中位圈。车手成长按车型筛选，默认对照最快 5 圈的平均，少于 5 个统计圈时留空。按需求切换等距录制和实际时间。历次个人最佳为筛选范围内截至该场的最快统计圈，近 3 场平均要求连续三场都有最快统计圈。缺失值断线，缺日期的会话仅列明细。同一时刻的重合点可反复单击切换。单击联动明细，双击打开，Alt+← 返回。
- 圈速总览的星号标识最佳圈时或分段。单击完整圈设为当前圈，选择参考圈后按「对比两圈」。双击有完整边界的分段可放大对应范围。统计使用有计时且无已知维修区状态的完整圈，LMU 官方有效性仍未知。
- 驾驶曲线中的「最佳」从同布局的各场最佳统计圈中选择最快的一个，排除当前圈，可能涉及其他车型。对比前检查参考车与会话条件。切换参考圈后，仍在共同距离范围内的区间会重新计算。
- 选择当前圈和同布局的参考会话及参考圈。橙色实线表示当前圈，青色虚线表示参考圈。距离轴的累计差为当前圈减参考圈，正值落后。滚轮以指针为中心缩放，拖动平移，左右方向键微调，单击或空格固定游标。「全圈」恢复曲线视野，地图独立缩放和平移，支持跟随游标。转向单位为百分比。「圈况」列出所选圈次的温度、燃油、轮胎和调教名称及补录来源。
- 可靠距离对齐后点击「标记区间」并拖选，或输入起终点米数后「查看」。Esc 取消标记。填写名称再保存，可在该布局复用。选择已有区间再保存会更新该区间。「清除」退出本次分析，「删除」经确认移除已保存区间。区间 Δ 为区间两端累计时间差之差。刹车阈值 5%，回油阈值 20%，持续至少 0.15 秒，回油从最低速度点开始查找。
- 节奏与调教支持驾驶段和可比录制对照。留意温度、轮胎及样本数差异。数据目录可搜索单位、事件和通道。练习信息可按整场或单圈补录，双击字段编辑，圈次补录优先。未知与缺失不作零值处理。
- 设置中可使用浅色、深色或系统主题，并可减少动画和关闭透明效果。Qt 偏好存于档案内的 `desktop.ini`。窄窗口自动收起导航，拖动分隔条调整图表和地图比例，点击「布局」复位。

## 从源码运行

在项目根目录使用 Windows PowerShell 和 Python 3.12。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop.txt
.\.venv\Scripts\python.exe scripts/desktop_app.py
.\scripts\build-desktop.ps1
```

输出目录为 `dist/LMU-Data-Analysis-Qt`。用 `--data-dir outputs/qa --smoke-test outputs/report.json` 可检查独立档案和窗口。仅在专用测试目录使用 `--smoke-input <合成录制路径>`，它会写入测试档案并在报告旁导出 CSV。

## Portable desktop quick start

Run `LMU-Data-Analysis-Qt-Setup-x64.exe` for a per-user install, or open `LMU-Data-Analysis-Qt-Portable-x64.exe` directly. For a ZIP, extract the entire folder and keep `_internal` next to `LMU-Data-Analysis-Qt.exe`. Back up the entire archive at `%LOCALAPPDATA%\LMU Data Analysis` or your custom `--data-dir` before upgrading. Close any app or server using that archive.

Drop finished LMU DuckDB files into the window. Click to preview and double-click or press Enter to open a session. Select two laps in 圈速总览 or select a session from the same layout in 驾驶曲线. Orange shows your current lap, cyan the reference. A positive delta means time lost. Use the wheel to zoom, drag to pan, and click to pin the cursor. Choose 标记区间 in distance mode to mark a section. Use Alt+Left to return. The CSV button exports the whole archive.

For isolated QA only, add `--smoke-screens <directory>` alongside `--data-dir`, `--smoke-test` and `--smoke-input`. Screenshots and exported data may contain private information.

本项目按 GPL-3.0-only 提供，详见 LICENSE 与随附第三方声明。
