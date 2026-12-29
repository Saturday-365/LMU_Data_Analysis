# 读取模块测试

已有 `test_reader.py`，使用 Python 自带 unittest 和 DuckDB 合成数据库，覆盖：

- 文件识别及只读读取。
- 源数据与模型数值、单位一致。
- 圈次边界、残圈与有效性未知状态。
- 不同采样频率、缺失区间及离散通道的处理。
- 圈内插值、挡位事件保持、首尾缺值、输出覆盖保护及身份元数据排除。

在项目根目录安装 `requirements-dev.txt`，然后运行检查。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/test_interval_metrics.mjs tests/test_growth.mjs
```

设置 `LMU_SAMPLE_PATH` 为已核实的 Monza 文件绝对路径，可额外执行真实样本检查。其余检查使用合成数据。

`test_trajectory.py` 验证固定坐标原点、圈间偏移不被抹平、投影尺度、经度换日线、GPS 配对、缺失 / 跳变断线、圈界及距离缺失回退，真实样本核验轨迹长度和投影速度。API 检查还验证 GPS 错误单位不阻碍原有驾驶曲线。

`test_timing.py` 检查累计第二段含义、分段来源、当前字段回退、旧值不串圈、字段冲突、缺失分段、维修区 / 残圈排除、空统计和真实样本清点。`test_web.py` 另检查新接口的车手归属、旧记录重启后重读和异常分段单位。

`test_web.py` 验证导入、稳定编号、重启恢复、去重、非法输入、文件路径隔离、写入失败回滚和跨车手隔离（包括缓存）。测试数据生成于项目 outputs 临时子目录，不提交真实遥测，不硬编码个人电脑绝对路径。浏览器人工检查记录见 [网页使用说明](../docs/web-usage.md)。

`test_auto_import.py` 验证目录设置、启动扫描、按更新时间导入、跨重启跳过未变更文件及等待读写结束后的重试。

`test_growth.mjs` 验证成长页按赛道布局聚合、按录制时间排序、保留缺少平均圈或录制时间的会话，以及图表处理位置重合的数据点。`test_overview.py` 验证最快 5 圈平均复用既有的统计圈筛选条件。

## Qt 桌面测试

在原有开发依赖的基础上安装 `requirements-desktop.txt` 后执行同一条 unittest 命令。未安装 PySide6 时跳过桌面窗口测试。`test_desktop.py` 覆盖隔离导入、缺失走线、断点与距离回退、区间保存、快捷键、重启、关闭和 CSV。`test_review.py` 对照网页端区间计算并检查历史排序。

```powershell
.\.venv\Scripts\python.exe tests/qt_sample.py
.\.venv\Scripts\python.exe scripts/desktop_app.py --data-dir outputs/qt-sandbox --smoke-test outputs/qt-report.json --smoke-input outputs/qt-review/input/Azure-10.duckdb
```

仅将 `--smoke-input` 用于独立测试档案，它会导入指定文件并导出测试 CSV。可将上述第二行的 Python 与脚本路径替换为新解压的 EXE 路径。详见 [迁移记录](../docs/qt-migration.md)。
