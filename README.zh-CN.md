# LMU Data Analysis

> **本项目完全由 AI 生成。**

[English](README.md) · **简体中文**

面向 Le Mans Ultimate（LMU）车手的本地遥测工作台。导入游戏录制的 `.duckdb` 文件，回看驾驶曲线、比较单圈和长距离节奏，并跟踪自己在各赛道的圈速变化。

[下载 v0.72](https://github.com/Saturday-365/LMU_Data_Analysis/releases/tag/v0.72) · [快速开始](#快速开始) · [用户指南](docs/desktop-qt.md) · [反馈问题](https://github.com/Saturday-365/LMU_Data_Analysis/issues) · [GPL-3.0](LICENSE)

## 快速开始

Windows x64 版自带 PySide6 和 Qt 6，无需安装 Python 或 WebView2。两个 EXE 均未数字签名，下载后可对照发行页的 SHA-256 校验。

- [下载安装版](https://github.com/Saturday-365/LMU_Data_Analysis/releases/download/v0.72/LMU-Data-Analysis-Qt-Setup-x64.exe) · 为当前用户安装，提供开始菜单入口和可选桌面快捷方式。
- [下载单文件免安装版](https://github.com/Saturday-365/LMU_Data_Analysis/releases/download/v0.72/LMU-Data-Analysis-Qt-Portable-x64.exe) · 双击即可运行，每次启动会临时解包。

**升级前**请先退出旧版，备份整个 `%LOCALAPPDATA%\LMU Data Analysis`。两种版本共用本机档案。使用过 `--data-dir` 的用户请备份并继续指定原目录。[备份与换机](docs/desktop-qt.md#启动与升级) · [迁移与验收](docs/qt-migration.md) · [构建说明](scripts/README.md#windows-桌面)

在 LMU 启用[原生遥测录制](https://guide.lemansultimate.com/hc/en-gb/articles/14524956311695-Telemetry-Recording)，等游戏写入完成后再导入。

1. 拖入一个或多个 `.duckdb` 文件。在赛道总览按赛道、车型、日期和会话类型筛选。单击预览，双击或按 Enter 打开。
2. 单击表头排序，拖动列边界调整宽度。按 Ctrl+C 复制当前单元格。表头右键可恢复自动列宽。车手成长支持图表与明细联动，缺失成绩留空。
3. 在圈速总览选择两圈，或在驾驶曲线选择同布局参考会话。时间差为正表示当前圈更慢。距离轴下拖选区间并保存，按 Alt+← 返回原档案视图。[本轮检查记录](docs/qt-polish.md)

## 能做什么

| 功能 | 内容 |
| --- | --- |
| 赛道档案 | 按赛道布局汇总完整圈、圈速和节奏。首页预览所选录制的驾驶段和分布图，可导出圈速 CSV。 |
| 车手成长 | 同一布局的各场录制可按录制顺序或实际时间排布。对照每场最快圈和最快 5 圈平均，悬停查看车型与准确时间。 |
| 单圈对比 | 叠加速度、刹车、油门、转向、挡位和可用的 GPS 走线，按距离或圈内时间定位并标记区间。 |
| 会话分析 | 查看分段、理论最快圈、进出站、驾驶段圈速分布，以及有记录的调教信息。 |
| 自动导入 | 在「设置」保存游戏遥测目录后，启动时自动扫描，也可立即扫描。 |

## 文档

- [桌面用户指南和常见问题](docs/desktop-qt.md)
- [V0.71 发行说明](docs/release-v0.71.md)
- [本地网页使用说明](docs/web-usage.md) · [遥测读取命令](docs/reader-usage.md)
- [架构](docs/architecture.md) · [数据约定](docs/data-contract.md) · [参考资料](docs/references.md)
- [协作说明](CONTRIBUTING.md) · [测试](tests/README.md)

## 从源码运行

在 Windows 上用 Python 3.12 创建环境。下列命令启动桌面窗口。只运行本地网页时请参阅 [网页端说明](docs/web-usage.md)。

```powershell
git clone https://github.com/Saturday-365/LMU_Data_Analysis.git
Set-Location LMU_Data_Analysis
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop.txt
.\.venv\Scripts\python.exe scripts/desktop_app.py
```

运行 `.\scripts\build-desktop.ps1` 可生成 `dist/LMU-Data-Analysis-Qt/` 目录版 EXE。桌面源码位于 `src/lmu_data_analysis/desktop/`，独立网页位于 `web/`，构建与读取入口位于 `scripts/`。提交问题时可附上软件版本、LMU 版本、复现步骤及去除个人信息后的截图。[构建说明](docs/desktop-qt.md#从源码运行) · [问题模板](https://github.com/Saturday-365/LMU_Data_Analysis/issues/new/choose)

## 许可

项目自有源码和文档按 GNU GPL 第 3 版发布（GPL-3.0-only）。第三方组件保留各自的许可。[许可证正文](LICENSE) · [第三方声明](docs/third-party-notices.md)
