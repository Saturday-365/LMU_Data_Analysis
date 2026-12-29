"""Windows 桌面入口，使用 Qt 原生控件打开本机档案。"""

import argparse
from contextlib import contextmanager
import ctypes
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import os

import sys

from time import monotonic


if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))


TITLE = 'LMU 个人遥测工作台 · Qt'
APP_DIR = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local') / 'LMU Data Analysis'


@contextmanager
def lock_data(directory):
    import msvcrt

    directory.mkdir(parents=True, exist_ok=True)
    with (directory / '.instance.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RuntimeError('此档案已在另一个窗口中打开。请使用已打开的窗口。') from error
        yield


def run_window(data_dir, report, sample=None, screens=None):
    from PySide6.QtCore import QTimer, qVersion, QLibraryInfo, QTranslator
    from PySide6.QtWidgets import QApplication
    from lmu_data_analysis.desktop.window import Window
    from lmu_data_analysis.local import LOCAL_DRIVER_ID
    from lmu_data_analysis.reader import digest

    if sys.platform == 'win32':
        # 将任务栏图标和快捷方式归入同一应用，避免显示 Python 图标。
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('LMUDataAnalysis.QtDesktop')
    app = QApplication([sys.argv[0]])
    app.setStyle('Fusion')
    translator = QTranslator(app)
    translated = translator.load('qtbase_zh_CN', QLibraryInfo.path(QLibraryInfo.TranslationsPath))
    if translated:
        app.installTranslator(translator)
    window = Window(data_dir)
    app.setWindowIcon(window.windowIcon())
    app.aboutToQuit.connect(window.shutdown)
    window.show()
    if report is None:
        return app.exec()

    # 在真实事件循环中等待档案、控件和绘图都就绪。只有显式指定样本才执行写入验收。
    result = dict(
        renderer='Qt Widgets',
        qt=qVersion(),
        frozen=getattr(sys, 'frozen', False),
        passed=False,
        platform=app.platformName(),
        translation=translated,
        icon_loaded=not window.windowIcon().pixmap(32, 32).isNull(),
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    phase = 'startup'
    deadline = monotonic() + 90
    timer = QTimer(app)
    pages = iter(['home', 'hist', 'growth', 'lap', 'trace', 'pace', 'data', 'note', 'settings'])
    if screens:
        screens.mkdir(parents=True, exist_ok=True)
        result['pages'] = []

    def check():
        nonlocal phase
        try:
            if monotonic() > deadline:
                raise TimeoutError('等待桌面验收超时：' + phase)
            if (
                window.jobs
                or window.anim.state().value == 2
                or window.scan.snapshot()['scan']['state'] == 'running'
            ):
                return
            if window.status.text().startswith('操作未完成'):
                raise RuntimeError(window.status.text())
            if not window.loaded:
                raise RuntimeError('档案未加载')
            if not result['icon_loaded']:
                raise RuntimeError('应用图标未加载')
            result.update(sessions=len(window.items), title=window.windowTitle())
            if phase == 'startup':
                if not window.isVisible() or not window.home.isVisible() or not window.import_btn.isVisible():
                    raise RuntimeError('首页控件未显示')
                if sample:
                    phase = 'import'
                    window.import_files([sample])
                    return
            if phase == 'import':
                result['import'] = window.settings.results.source.rows[0][1]
                if result['import'] not in ('新增', '重复'):
                    raise RuntimeError('验收样本不可用')
                phase = 'open'
                # 重复导入时仍按文件内容定位，避免误测旧档案中的另一场。
                session = window.repo.find_hash(LOCAL_DRIVER_ID, digest(sample))
                window.open_session(session['id'])
                return
            if phase in ('open', 'compare'):
                drive = window.drive
                if not drive.data or not drive.curves.isVisible() or drive.curves.grab().isNull():
                    raise RuntimeError('曲线未加载：' + drive.notice.text())
                if phase == 'open' and drive.current.count() > 1:
                    drive.ref.setCurrentIndex(2 if drive.current.currentIndex() == 0 else 1)
                    drive.reload()
                    phase = 'compare'
                    return
                result['traces'] = len(drive.data['traces'])
                if phase == 'compare' and result['traces'] != 2:
                    raise RuntimeError('双圈加载失败')
                phase = 'export'
                window.export_to(report.with_suffix('.laps.csv'))
                return
            if phase == 'export':
                if not report.with_suffix('.laps.csv').stat().st_size:
                    raise RuntimeError('CSV 为空')
                if screens:
                    phase = 'capture'
                    window.nav[next(pages)].click()
                    return
            elif phase in ('capture', 'interval'):
                key = window.page
                if phase == 'interval':
                    # 等待拆分面板重新布局及缩放结束，避免只截到旧地图。
                    if window.drive.curves.refine.isActive():
                        return
                    metrics = window.drive.metrics
                    if (
                        not metrics.isVisible()
                        or not metrics.source.rows
                        or not metrics.visibleRegion().rectCount()
                    ):
                        raise RuntimeError('区间复盘表未显示')
                    if not window.grab().save(str(screens / 'interval.png')):
                        raise RuntimeError('区间截图失败')
                    result['interval_rows'] = len(metrics.source.rows)
                    phase = 'capture'
                elif not window.pages[key].isVisible() or not window.grab().save(
                    str(screens / (key + '.png'))
                ):
                    raise RuntimeError('页面未就绪或无法保存截图 ' + key)
                else:
                    result['pages'].append(key)
                    if key == 'trace' and window.drive.mark.isEnabled():
                        bounds = window.drive.data['delta']['distance_m']
                        start, end = bounds[0], bounds[-1]
                        window.drive.mark.click()
                        window.drive.select_range(start, start + (end - start) * 0.25)
                        window.drive.move_cursor(start + (end - start) * 0.12)
                        phase = 'interval'
                        return
                following = next(pages, None)
                if following:
                    window.nav[following].click()
                    return
                if len(set(result['pages'])) != len(window.pages):
                    raise RuntimeError('实际页面与导航不一致')
            result['passed'] = not any(k in sys.modules for k in ('fastapi', 'webview', 'uvicorn'))
        except Exception as error:
            result['error'] = str(error)
            logging.exception('桌面验收失败')
        timer.stop()
        window.close()

    timer.timeout.connect(check)
    timer.start(80)
    app.exec()
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if result['passed'] else 1


def main():
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument('--data-dir', type=Path, default=APP_DIR, help='会话档案目录')
    parser.add_argument('--smoke-test', type=Path, metavar='报告路径', help='验证桌面窗口后退出')
    parser.add_argument('--smoke-input', type=Path, help='仅在隔离档案中导入验收样本并验证导出')
    parser.add_argument('--smoke-screens', type=Path, help='将各页截图保存到独立的本地验收目录')
    args = parser.parse_args()
    if args.smoke_screens and not args.smoke_input:
        parser.error('截图验收需要 --smoke-input 和独立档案')
    if args.smoke_input and (not args.smoke_test or args.data_dir.resolve() == APP_DIR.resolve()):
        parser.error('请指定独立 --data-dir 和 --smoke-test 报告路径')
    directory = args.data_dir.resolve()
    log = directory / 'desktop.log'
    try:
        with lock_data(directory):
            handler = RotatingFileHandler(log, maxBytes=500_000, backupCount=2, encoding='utf-8')
            logging.basicConfig(
                handlers=[handler],
                level=logging.INFO,
                format='%(asctime)s %(levelname)s %(name)s %(message)s',
            )
            return run_window(directory, args.smoke_test, args.smoke_input, args.smoke_screens)
    except Exception as error:
        logging.exception('桌面启动失败')
        if args.smoke_test is None:
            ctypes.windll.user32.MessageBoxW(None, f'{error}\n\n日志位置\n{log}', TITLE, 0x10)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
