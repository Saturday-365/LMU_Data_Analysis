# LMU Data Analysis

> **This project was generated entirely by AI.**

**English** · [简体中文](README.zh-CN.md)

An open-source telemetry analyzer for **Le Mans Ultimate (LMU)** on Windows. Import native DuckDB recordings to compare racing laps and stints, inspect driving inputs, and track your lap times across sessions. The archive stays on your computer.

[Download v0.72](https://github.com/Saturday-365/LMU_Data_Analysis/releases/tag/v0.72) · [Quick start](#quick-start) · [Troubleshooting](#troubleshooting) · [Report an issue](https://github.com/Saturday-365/LMU_Data_Analysis/issues) · [GPL-3.0](LICENSE)

## Quick start

The Windows x64 app includes Qt 6 and uses a Simplified Chinese interface. No separate Python or WebView2 installation is required. Both EXEs are unsigned. You can verify the SHA-256 checksums on the release page.

- [Download the installer](https://github.com/Saturday-365/LMU_Data_Analysis/releases/download/v0.72/LMU-Data-Analysis-Qt-Setup-x64.exe) for a Start menu entry and an optional desktop shortcut.
- [Download the single-file portable app](https://github.com/Saturday-365/LMU_Data_Analysis/releases/download/v0.72/LMU-Data-Analysis-Qt-Portable-x64.exe) to run directly. It unpacks to a temporary folder at each launch.

**Before upgrading**, close the old app and back up the whole archive. Both editions use `%LOCALAPPDATA%\LMU Data Analysis` by default. If you previously specified `--data-dir`, back up that folder and keep using the same path. [Qt desktop guide](docs/desktop-qt.md)

Enable [native telemetry recording in LMU](https://guide.lemansultimate.com/hc/en-gb/articles/14524956311695-Telemetry-Recording) and wait for the game to finish writing each `.duckdb` file. Each recording may be up to 256 MiB and must include at least 60 seconds of data and one complete lap.

1. Drop completed LMU recordings onto the window. Filter the archive by circuit, car, date or session type. Click to preview, then press Enter or double-click to open.
2. Click a column heading to sort, drag its edge to resize, or press Ctrl+C to copy a cell. Use the header menu to restore automatic widths. Driver Progress links chart selections to the table. Missing results leave gaps. The rolling mean requires three consecutive timed sessions.
3. In Lap Overview, choose two different laps. In Driving Traces, select a reference session from the same layout. Positive time differences mean the current lap is slower. Drag a section in distance mode and save the interval. Alt+Left returns to the archive view. [Qt quality report (Chinese)](docs/qt-polish.md)

To import automatically at launch, select the game's telemetry directory in **Settings** (设置) and save it. Use **Scan now** (立即扫描) to check for new files while the app is open.

## Features

| Feature | What you can do |
| --- | --- |
| Track archive | Browse sessions by track layout, preview stint pace and lap-time distributions, and export your complete laps to CSV. |
| Driver progress | Plot the fastest lap and mean of the five fastest laps per session. Choose evenly spaced recordings or actual dates. Hover for the car and exact date and time. |
| Lap comparison | Overlay speed, brake, throttle, steering, gear, and available GPS traces. Align laps by distance or elapsed lap time and mark an interval for closer inspection. |
| Session analysis | Explore sector times, theoretical best lap, pit visits, stint pace, and available setup information. |

Driver Progress uses complete timed laps with no known pit-lane activity. Sessions with fewer than five qualifying laps still show their fastest lap. The available telemetry channels determine whether GPS, distance alignment, or sector times can be shown.

## Troubleshooting

| Issue | What to check |
| --- | --- |
| The desktop window does not open | Check that you are running the Windows x64 build. Close other app windows using the same archive. See `desktop.log` in the archive directory for details. |
| Import was skipped or rejected | Check the file size, duration, and number of complete laps. Files with identical contents are detected as duplicates. Wait for the game to finish writing before retrying. |
| I need to upgrade or move to a new PC | Close the app and back up the entire archive folder, including `catalog.sqlite3` and `recordings/`. The default location is `%LOCALAPPDATA%\LMU Data Analysis`. Run the new installer or portable EXE. If you used `--data-dir`, keep using that path. On another PC, copy the backup before launch and update the telemetry folder in Settings. |

Please report the app, LMU, and Windows versions along with steps to reproduce and the expected and actual behavior. Remove personal information from any screenshots or logs you share. [Issue templates](https://github.com/Saturday-365/LMU_Data_Analysis/issues/new/choose)

## Run from source

Use Git and Python 3.12 on Windows. These commands run the Qt desktop app from the current source tree.

```powershell
git clone https://github.com/Saturday-365/LMU_Data_Analysis.git
Set-Location LMU_Data_Analysis
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop.txt
.\.venv\Scripts\python.exe scripts/desktop_app.py
```

Run `.\scripts\build-desktop.ps1` to build `dist/LMU-Data-Analysis-Qt/`, then `.\scripts\build-setup.ps1` with Inno Setup 6 for the installer. Use `.\scripts\build-desktop.ps1 -OneFile` for the single executable. The project also provides a separate local web interface and a telemetry reader CLI.

## Documentation

- [V0.71 release notes in English and Chinese](docs/release-v0.71.md)
- [桌面用户指南 · Qt desktop guide](docs/desktop-qt.md)
- [网页端 · Local web interface in Chinese](docs/web-usage.md) · [遥测读取 · CLI in Chinese](docs/reader-usage.md)
- [架构 · Architecture](docs/architecture.md) · [协作 · Contributing](CONTRIBUTING.md) · [测试 · Tests](tests/README.md)

## License

The project is licensed under the GNU General Public License, version 3 only (GPL-3.0-only). Third-party components keep their respective licenses. [Project license](LICENSE) · [Third-party notices](docs/third-party-notices.md)
