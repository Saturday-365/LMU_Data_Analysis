# 开发辅助工具

## Windows 桌面

以下命令可分别生成目录版、安装版和单文件免安装版。安装包以第一条命令的输出为输入，需在构建机安装 Inno Setup 6。

```powershell
.\scripts\build-desktop.ps1 -Dist dist/qt-exe -Build build/icon-installer
.\scripts\build-setup.ps1 -Dist dist/qt-exe -Build build/icon-installer
.\scripts\build-desktop.ps1 -OneFile -Dist dist/qt-exe -Build build/icon-portable
```

安装向导默认使用英语，构建时可用 `-ChineseMessages` 指定适用于当前 Inno Setup 的简体中文翻译文件路径，加入中文选项。用 `-Compiler` 指定自定义 ISCC.exe 路径。可选 `-TestInstall` 在构建目录生成单独的测试安装器，使用隔离的 AppId，跳过快捷方式和安装后启动。仅使用未占用的测试目录作为其 `/DIR` 参数。

图标源文件位于 `src/lmu_data_analysis/desktop/assets/lmu.svg`。Qt 窗口直接加载 SVG，构建时 `desktop_icon.py` 把它编译为包含 16–256 像素共十种尺寸的 ICO，供 PyInstaller 和安装向导使用。

`build-desktop.ps1` 在项目根目录执行 PyInstaller，生成可运行的目录版。默认 Python 为 `.venv/Scripts/python.exe`，也可通过 `-Python` 指定解释器。使用 `-Dist` 和 `-Build` 可设置输出目录和构建缓存目录，默认分别为 `dist/` 和 `build/`。发行目录包含用户指南、项目许可证及第三方声明。

`desktop_app.py` 使用 PySide6 启动原生 Qt 界面。可通过 `--data-dir` 指定档案目录。默认值、依赖安装及拉取新版后的构建步骤见 [Qt 桌面版](../docs/desktop-qt.md)。

## 本地网页

`serve_web.py` 在 `127.0.0.1:8765` 启动网页服务。可通过 `--port` 和 `--data-dir` 调整端口与本地存储位置。安装、启动及操作见 [网页使用说明](../docs/web-usage.md)。根目录 `start-web.cmd` 为 Windows 启动入口。

## 核心读取命令

`read_telemetry.py` 提供会话摘要、圈次识别及任意完整圈 JSON 导出。完整命令、输出结构和兼容限制见 [读取模块说明](../docs/reader-usage.md)。

## 原始样本核验工具

已有 `inspect_telemetry.py`：只读检查 LMU 原生 DuckDB 样本，列出表结构、单位、采样数量、事件范围及圈次边界。它是样本核验工具，不是应用解析器或图表程序。

在项目根目录的 PowerShell 中运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-inspection.txt
.\.venv\Scripts\python.exe scripts/inspect_telemetry.py "samples/LMU_SourseData/Autodromo Nazionale Monza_P_2026-09-16T09_50_59Z.duckdb" --config "samples/LMU_SourseData/config.json"
```

也可以传入其他文件路径，通过 `--output outputs/other-inspection.json` 指定报告位置。该命令针对本次核实的基础表结构，不保证识别未来版本。

报告默认保存在被 Git 忽略的 `outputs/`。不输出 DriverName、SteamID 和完整 CarSetup；检查前后计算 SHA-256，源文件变化时停止。报告包含实际数据统计和圈次事件，应保留在本地。

采样数量偏差只是诊断，不表示已确定错误原因或重建出准确时间轴。
