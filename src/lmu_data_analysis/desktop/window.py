"""Qt 主窗口。每种读取只提交最后一次选择，写入任务独立完成。"""

from concurrent.futures import ThreadPoolExecutor
import ctypes
import logging
from pathlib import Path
import sys

from PySide6.QtCore import (
    Qt,
    QTimer,
    Signal,
    QSettings,
    QPropertyAnimation,
    QVariantAnimation,
    QEasingCurve,
    QSize,
)
from PySide6.QtGui import QColor, QIcon, QPainter, QLinearGradient, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QLineEdit,
    QProgressBar,
    QStackedWidget,
    QWidget,
    QSizePolicy,
)

from ..local import LOCAL_DRIVER_ID as OWNER, open_archive
from ..web_service import archive_laps_csv, catalog_overview, public_session
from .kit import button, box, col, label, combo, fill, icon, theme, c, track, car, date, Table
from .plots import Canvas
from .archive import Home, History, scroll
from .analysis import Timing, Pace, Inventory, Conditions
from .driving import Driving

NAMES = dict(
    home='赛道总览',
    hist='历史趋势',
    growth='车手成长',
    lap='圈速总览',
    trace='驾驶曲线',
    pace='节奏与调教',
    data='数据目录',
    note='练习信息',
    settings='设置',
)
SESSION = ('lap', 'trace', 'pace', 'data', 'note')
RESULTS = dict(
    imported='新增', duplicate='重复', filtered='过滤', deferred='待重试', failed='失败', unchanged='未变更'
)


class Surface(QWidget):
    def paintEvent(self, e):
        with QPainter(self) as p:
            if not self.window().glass:
                p.fillRect(self.rect(), QColor(c.bg))
                return
            # 只渲染窗口底层的柔光，图表均有独立实色底。
            g = QLinearGradient(0, 0, self.width() * 0.68, self.height())
            g.setColorAt(0, QColor('#d1e2ff' if c.light else '#273751'))
            g.setColorAt(0.55, QColor(c.bg))
            g.setColorAt(1, QColor('#f9e5d9' if c.light else '#241e24'))
            p.fillRect(self.rect(), g)


class PageFade(QWidget):
    """只给当前内容区叠加渐退底色，不缓存上一页的 Qt 控件图像。"""

    def __init__(self, stack):
        super().__init__(stack)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(165)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        self.animation.setStartValue(88)
        self.animation.setEndValue(0)
        self.animation.valueChanged.connect(lambda _: self.update())
        self.animation.finished.connect(self.hide)

    def stop(self):
        self.animation.stop()
        self.hide()

    def start(self):
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.animation.start()

    def paintEvent(self, event):
        color = QColor(c.bg)
        color.setAlpha(self.animation.currentValue())
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), color)


class Settings(QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.path = QLineEdit()
        self.path.setText(host.scan.snapshot()['directory'] or '')
        self.path.setPlaceholderText('留空并保存可关闭启动扫描')
        self.scan = button('立即扫描', lambda: self.store(True))
        self.summary = label('尚未扫描', 'hint')
        self.summary.setWordWrap(True)
        self.mode = combo()
        fill(
            self.mode,
            [('深色', 'dark'), ('浅色', 'light'), ('跟随系统', 'auto')],
            host.prefs.value('mode', 'dark'),
        )
        self.reduce = QCheckBox('减少动画')
        self.opaque = QCheckBox('关闭透明效果')
        self.reduce.setChecked(host.prefs.value('reduce', False, type=bool))
        self.opaque.setChecked(host.prefs.value('opaque', False, type=bool))
        self.mode.activated.connect(host.appearance)
        self.reduce.toggled.connect(host.appearance)
        self.opaque.toggled.connect(host.appearance)
        self.results = Table('遥测文件|状态|说明', 160)
        self.locate = button('查看新增录制', host.show_import)
        self.locate.hide()
        self.result_label = label('拖入文件，或选择上方扫描目录。', 'hint')
        self.result_label.setWordWrap(True)
        self.material = label('', 'hint')
        self.material.setWordWrap(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(
            col(
                col(
                    label('启动时导入遥测', 'h'),
                    label('扫描所选目录中的 .duckdb 文件。不会修改游戏录制。', 'hint'),
                    box(self.path, button('浏览', self.browse), button('保存', self.store), self.scan),
                    self.summary,
                    style='panel',
                ),
                col(
                    label('外观与交互', 'h'),
                    box(label('主题'), self.mode, self.reduce, self.opaque),
                    self.material,
                    style='panel',
                ),
                col(
                    box(label('导入结果', 'h'), None, self.locate, button('选择文件', host.files)),
                    self.result_label,
                    self.results,
                    style='panel',
                ),
                label('LMU Data Analysis   ·   Qt 6   ·   本地档案   ·   Ctrl+O 导入，Alt+← 返回', 'hint'),
                None,
                gap=12,
            )
        )

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, '选择 LMU 遥测目录', self.path.text())
        if path:
            self.path.setText(path)

    def store(self, start=False):
        if self.host.importing():
            self.host.message('导入或扫描尚未结束，请在完成后再更换目录')
            return
        path = self.path.text().strip()
        if start and not path:
            self.host.error('请先选择要扫描的遥测目录')
            return

        def work():
            self.host.scan.configure(path or None)
            if start:
                self.host.scan.start()

        def done(_):
            self.summary.setText('已保存' if path else '启动扫描已关闭')
            if start:
                self.host.poll()

        self.host.run('configure', work, done)

    def report(self, entries):
        self.results.load([[name, RESULTS[state], note or '—'] for name, state, note in entries])
        text = '    '.join(
            f'{title} {sum(1 for _, s, _ in entries if s == key)}'
            for key, title in RESULTS.items()
            if key != 'unchanged'
        )
        self.result_label.setText(text)
        self.host.message(text)


class Window(QMainWindow):
    finished = Signal(str, object)
    progress = Signal(str)
    ready = Signal()

    def __init__(self, directory):
        super().__init__()
        self.setWindowTitle('LMU 个人遥测工作台   /   Qt')
        self.setWindowIcon(QIcon(str(Path(__file__).parent / 'assets' / 'lmu.svg')))
        self.setAcceptDrops(True)
        self.resize(1460, 920)
        self.setMinimumSize(860, 650)
        self.directory = directory
        self.service, self.scan = open_archive(directory)
        self.repo = self.service.repository
        self.repo.ensure_driver(OWNER, '本地车手')
        self.prefs = QSettings(str(directory / 'desktop.ini'), QSettings.IniFormat)
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='archive')
        self.jobs = {}
        self.finished.connect(self.complete, Qt.QueuedConnection)
        self.progress.connect(self.message, Qt.QueuedConnection)
        self.closed = self.loaded = self.fold = self.glass = False
        self.items = []
        self.row = None
        self.page, self.origin = 'home', 'home'
        self.nav = {}
        self.area = QStackedWidget()
        self.waiting = label('正在读取会话…', 'hint')
        self.waiting.setAlignment(Qt.AlignCenter)
        self.area.addWidget(self.waiting)
        self.title, self.subtitle = label('赛道总览', 'title'), label('', 'hint')
        self.subtitle.setWordWrap(True)
        self.subtitle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.pick = combo(145)
        self.pick.setObjectName('sessionDate')
        self.pick.setMaximumWidth(228)
        self.pick.setMinimumWidth(211)
        self.pick.activated.connect(lambda: self.open_session(self.pick.currentData(), page=self.page))
        self.toggle = button('', self.toggle_nav)
        self.return_btn = button('‹  返回', lambda: self.go(self.origin))
        self.return_btn.setShortcut(QKeySequence('Alt+Left'))
        self.brand = label('LMU', 'brand')
        self.archive_label = label('个人档案', 'hint')
        self.session_label = label('会话分析', 'hint')
        self.import_btn = button('导入遥测', self.files, 'primary')
        self.import_btn.setShortcut(QKeySequence('Ctrl+O'))
        self.import_btn.setToolTip('导入遥测  Ctrl+O  ·  也可拖入多个文件')
        for key, title in NAMES.items():
            b = button(title, lambda key=key: self.go(key), 'nav')
            b.setIconSize(QSize(19, 19))
            b.setCheckable(True)
            b.setEnabled(key not in SESSION)
            b.setToolTip(title if key not in SESSION else '先从个人档案打开会话')
            b.setAccessibleName(title)
            self.nav[key] = b
        self.rail = col(
            box(self.brand, None, self.toggle),
            self.archive_label,
            *[self.nav[k] for k in ('home', 'hist', 'growth')],
            self.session_label,
            *[self.nav[k] for k in SESSION],
            None,
            self.nav['settings'],
            self.import_btn,
            style='rail',
            pad=10,
            gap=7,
        )
        self.home = Home(self)
        self.hist, self.growth = History(self, False), History(self, True)
        self.drive, self.pace = Driving(self), Pace(self)
        self.settings = Settings(self)
        self.focus_import = None
        self.last_import = None
        self.pages = dict(
            home=self.home,
            hist=self.hist,
            growth=self.growth,
            lap=Timing(self),
            trace=self.drive,
            pace=self.pace,
            data=Inventory(self),
            note=Conditions(self),
            settings=self.settings,
        )
        self.views = {}
        for key, content in self.pages.items():
            view = content if key == 'trace' else scroll(content)
            self.views[key] = view
            self.area.addWidget(view)
        self.status = label('正在打开档案…', 'hint')
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status.setWordWrap(True)
        self.log_btn = button('导入结果', lambda: self.go('settings'))
        self.log_btn.setMaximumWidth(115)
        self.log_btn.hide()
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setTextVisible(False)
        self.busy.setMaximumWidth(110)
        self.busy.hide()
        self.header = box(self.return_btn, self.title, (self.subtitle, 1), (self.pick, 1))
        self.body = Surface()
        self.body.setAttribute(Qt.WA_OpaquePaintEvent)
        root = QHBoxLayout(self.body)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(16)
        root.addWidget(self.rail)
        root.addWidget(
            col(self.header, (self.area, 1), box(self.busy, (self.status, 1), self.log_btn), gap=10), 1
        )
        self.setCentralWidget(self.body)
        self.fade = PageFade(self.area)
        self.anim = self.fade.animation
        self.area.currentChanged.connect(lambda _: self.fade.stop())
        self.indicator = QWidget(self.rail)
        self.indicator.setFixedSize(4, 22)
        self.slide = QPropertyAnimation(self.indicator, b'pos', self)
        self.slide.setDuration(180)
        self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.appearance()
        self.adapt()
        self.go('home')
        QApplication.styleHints().colorSchemeChanged.connect(self.appearance)
        self.refresh()
        if self.scan.snapshot()['directory']:
            self.scan.start()
            self.poll()

    def appearance(self, *_):
        self.fade.stop()
        mode = self.settings.mode.currentData()
        self.prefs.setValue('mode', mode)
        self.prefs.setValue('opaque', self.settings.opaque.isChecked())
        self.prefs.setValue('reduce', self.settings.reduce.isChecked())
        light = mode == 'light' or (
            mode == 'auto' and QApplication.styleHints().colorScheme() == Qt.ColorScheme.Light
        )
        contrast = False
        if sys.platform == 'win32':
            info = (ctypes.c_uint * 4)(16, 0, 0, 0)
            if ctypes.windll.user32.SystemParametersInfoW(66, 16, ctypes.byref(info), 0):
                contrast = bool(info[1] & 1)
        self.glass = not (contrast or self.settings.opaque.isChecked())
        self.animate = not (contrast or self.settings.reduce.isChecked())
        c.set(light, contrast)
        self.setStyleSheet(theme(self.glass))
        self.toggle.setIcon(icon('menu', c.muted))
        self.toggle.setAccessibleName('展开或收起侧栏')
        self.import_btn.setIcon(icon('import', '#ffffff' if light else '#1b110e'))
        self.settings.material.setText(
            '半透明导航与轻量柔光，数据面板保持实色。' if self.glass else '已启用不透明面板。'
        )
        if sys.platform == 'win32' and sys.getwindowsversion().build >= 22621:
            # 仅让系统管理非客户区，保留原生贴靠、边框和窗口缩放。
            hwnd = ctypes.c_void_p(int(self.winId()))
            dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
            dwm(hwnd, 20, ctypes.byref(ctypes.c_int(int(not light))), 4)
            code = dwm(hwnd, 38, ctypes.byref(ctypes.c_int(2 if self.glass else 1)), 4)
            if self.glass and not code:
                self.settings.material.setText('已请求系统 Mica 标题栏。导航使用半透明柔光，图表保持实色。')
        self.highlight()
        for canvas in self.findChildren(Canvas):
            canvas.invalidate()
        self.body.update()

    def position_indicator(self, animated=False):
        from PySide6.QtCore import QPoint

        self.slide.stop()
        target = QPoint(4, self.nav[self.page].geometry().center().y() - 11)
        if animated and self.animate:
            self.slide.setStartValue(self.indicator.pos())
            self.slide.setEndValue(target)
            self.slide.start()
        else:
            self.indicator.move(target)

    def highlight(self):
        self.indicator.setStyleSheet(f'background:{c.orange}; border-radius:2px')
        self.position_indicator(True)
        for k, b in self.nav.items():
            b.setChecked(k == self.page)
            b.setIcon(icon(k, c.orange if k == self.page else c.muted))

    def toggle_nav(self):
        self.fold = not self.fold
        self.adapt()

    def adapt(self):
        narrow = self.width() < 1130
        small = self.fold or narrow
        self.rail.setFixedWidth(68 if small else 183)
        for w in [self.brand, self.archive_label, self.session_label]:
            w.setVisible(not small)
        for k, b in self.nav.items():
            b.setText('' if small else '   ' + NAMES[k])
        self.import_btn.setText('' if small else '  导入遥测')
        from PySide6.QtWidgets import QBoxLayout

        for page in (self.growth, self.hist):
            page.toolbar.layout().setDirection(
                QBoxLayout.TopToBottom if self.width() < 1080 else QBoxLayout.LeftToRight
            )
        self.home.split.setOrientation(Qt.Vertical if self.width() < 1200 else Qt.Horizontal)
        self.home.split.setMinimumHeight(670 if self.width() < 1200 else 345)
        self.drive.compact(self.width() < 1080 or self.height() < 800)
        QTimer.singleShot(0, self.position_indicator)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'fade'):
            self.fade.stop()
        if hasattr(self, 'drive'):
            self.adapt()

    def run(self, key, work, done, fail=None):
        if self.closed:
            return
        self.cancel(key)
        future = self.pool.submit(work)
        self.jobs[key] = (future, done, fail or self.error)
        self.busy.show()
        future.add_done_callback(lambda f: self.finished.emit(key, f))

    def cancel(self, key):
        previous = self.jobs.pop(key, None)
        if previous:
            previous[0].cancel()
        self.busy.setVisible(bool(self.jobs))

    def complete(self, key, future):
        job = self.jobs.get(key)
        if self.closed or not job or job[0] is not future:
            return
        del self.jobs[key]
        self.busy.setVisible(bool(self.jobs))
        try:
            job[1](future.result())
        except Exception as exc:
            logging.exception('后台任务失败 %s', key)
            job[2](str(exc) or '读取失败，请查看日志')

    def message(self, text):
        self.status.setText(text)
        self.status.setToolTip(text)

    def error(self, text):
        self.message('操作未完成   ·   ' + text)

    def refresh(self):
        def read():
            rows = self.repo.list_sessions(OWNER)
            return {**catalog_overview(rows), 'records': {row['id']: row for row in rows}}

        self.run('catalog', read, self.catalog)

    def catalog(self, data):
        self.catalog_rows = data['records']
        self.items = data['items']
        if self.row:
            selected = next((r for r in self.items if r['id'] == self.row['id']), None)
            if selected:
                self.row.update(selected)
                if self.page in SESSION:
                    self.subtitle.setText(track(self.row) + '   /   ' + car(self.row))
                    self.subtitle.setToolTip(self.subtitle.text())
        if self.drive.session is self.row and self.row:
            self.drive.reference_options(self.drive.ref_session.currentData())
        if self.pace.row is self.row and self.row and 'pace' not in self.jobs:
            self.pace.refresh_sources(self.pace.source.currentData())
        self.home.load(data['overview'])
        pending = self.focus_import
        if pending and pending in self.catalog_rows:
            self.focus_import = None
            self.last_import = pending
            self.settings.locate.show()
            self.home.reset_filters(pending)
            self.home.recent.select_source(
                next(i for i, r in enumerate(self.home.rows) if r['id'] == pending)
            )
            self.message(self.settings.result_label.text() + '   ·   已定位到赛道总览')
        for view in (self.hist, self.growth):
            view.load()
        fill(
            self.pick,
            [(f'{date(r)}  /  {car(r)}  /  {track(r)}', r['id']) for r in self.items],
            self.row['id'] if self.row else None,
        )
        if not self.loaded:
            self.loaded = True
            self.message(f'本机档案   ·   {len(self.items)} 场录制   ·   Ctrl+O 导入遥测')
            self.ready.emit()

    def show_import(self):
        if self.last_import in self.catalog_rows:
            self.go('home')
            self.home.reset_filters(self.last_import)
            self.home.recent.select_source(
                next(i for i, row in enumerate(self.home.rows) if row['id'] == self.last_import)
            )

    def go(self, key):
        if 'session' in self.jobs:
            self.cancel('session')
            if self.row:
                self.pick.setCurrentIndex(self.pick.findData(self.row['id']))
        if key == 'trace' and self.row and not self.row['laps']:
            self.message('本次录制没有完整圈')
            key = 'lap'
        if key in SESSION and not self.row:
            self.highlight()
            return
        previous, self.page = self.page, key
        if key in ('home', 'hist', 'growth'):
            self.origin = key
        self.title.setText(NAMES[key])
        self.return_btn.setVisible(key in SESSION)
        self.pick.setVisible(key in SESSION)
        self.subtitle.setText(
            track(self.row) + '   /   ' + car(self.row) if key in SESSION else 'LMU   /   个人遥测工作台'
        )
        self.subtitle.setToolTip(self.subtitle.text())
        self.highlight()
        self.area.setCurrentWidget(self.views[key])
        if key in SESSION:
            view = self.pages[key]
            if key == 'trace':
                if self.drive.session is not self.row:
                    self.drive.set_session(self.row)
            elif view.row is not self.row:
                view.load(self.row)
        if key in SESSION and key != 'trace' and self.pages[key].method in self.jobs:
            self.area.setCurrentWidget(self.waiting)
        if previous != key and self.animate and self.area.currentWidget() is not self.waiting:
            self.fade.start()

    def open_session(self, sid, ordinal=None, sector=None, page='trace', reference=None):
        if not sid:
            return

        def ready(row):
            if self.row and self.row['id'] != sid:
                from ..comparison import layout_key

                if layout_key(self.row['metadata']) != layout_key(row['metadata']):
                    self.message('赛道布局已更换，原参考圈与区间仅保留在原会话。')
                for k in ['timing', 'pace', 'compare', 'inventory', 'conditions', 'reference', 'trace']:
                    self.cancel(k)
                for key in SESSION:
                    view = self.pages[key]
                    if key != 'trace':
                        # 新会话加载时不展示旧表格。
                        for t in view.findChildren(Table):
                            t.load([])
                        view.row = None
                self.drive.remember()
                self.drive.busy()
            self.row = row
            self.pick.setCurrentIndex(self.pick.findData(sid))
            self.pick.setToolTip(self.pick.currentText())
            for k in SESSION:
                self.nav[k].setEnabled(True)
                self.nav[k].setToolTip(NAMES[k])
            if page == 'trace' and not row['laps']:
                self.message('本次录制没有完整圈，已打开圈速总览。')
                self.go('lap')
                return
            if page == 'trace':
                if ordinal or sector or reference or self.drive.session is not row or not self.drive.data:
                    self.drive.set_session(row, ordinal, sector, reference)
            self.go(page)

        if self.row and self.row['id'] == sid:
            self.cancel('session')
            ready(self.row)
        else:
            if self.row:
                self.pick.setCurrentIndex(self.pick.findData(self.row['id']))
            self.run('session', lambda: public_session(self.repo.get_session(OWNER, sid), True), ready)

    def files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, '批量导入遥测', '', 'LMU 遥测 (*.duckdb)')
        if paths:
            self.import_files(paths)

    def dragEnterEvent(self, event):
        if any(
            u.isLocalFile() and u.toLocalFile().lower().endswith('.duckdb') for u in event.mimeData().urls()
        ):
            event.acceptProposedAction()
            self.message('释放以导入遥测文件')

    def dropEvent(self, event):
        event.acceptProposedAction()
        self.import_files([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])

    def importing(self):
        return (
            'import' in self.jobs
            or 'configure' in self.jobs
            or self.scan.snapshot()['scan']['state'] == 'running'
        )

    def import_files(self, paths):
        if self.importing():
            self.message('当前批次导入中，请稍后再试')
            return

        imported = []

        def batch():
            results = []
            for i, path in enumerate(paths):
                if self.closed:
                    break
                self.progress.emit(f'正在导入 {i + 1} / {len(paths)}    {Path(path).name}')
                try:
                    result = self.scan.import_one(Path(path), imported.append)
                except Exception as error:
                    logging.exception('文件导入失败')
                    result = 'failed', str(error)
                results.append((Path(path).name, *result))
            return results

        def done(results):
            self.settings.report(results)
            self.log_btn.show()
            self.focus_import = next(iter(reversed(imported)), None)
            self.settings.locate.hide()
            if self.focus_import:
                self.refresh()

        self.run('import', batch, done)

    def poll(self):
        scan = self.scan.snapshot()['scan']
        running = scan['state'] == 'running'
        self.settings.scan.setEnabled(not running)
        text = '   '.join(f'{label} {scan.get(key, 0)}' for key, label in RESULTS.items())
        self.settings.summary.setText(scan.get('error') or text)
        if running:
            self.message(f'扫描中  {scan["done"]} / {scan["total"]}')
            QTimer.singleShot(300, self.poll)
        elif not self.closed:
            self.settings.results.load(
                [[r['filename'], '扫描提示', r['message']] for r in scan.get('issues', [])]
            )
            self.settings.result_label.setText(
                '仅显示前 15 条异常提示' if scan.get('issues') else '扫描结束，无异常提示'
            )
            if scan.get('first_import'):
                self.focus_import = scan['first_import']
            self.log_btn.setVisible(bool(scan.get('issues')))
            self.message(scan.get('error') or text)
            if scan.get('imported') or not self.loaded:
                self.refresh()

    def export(self):
        filename, _ = QFileDialog.getSaveFileName(self, '导出全部圈速', 'LMU-Lap-Archive.csv', 'CSV (*.csv)')
        if filename:
            self.export_to(Path(filename))

    def export_to(self, path):
        if path.suffix.lower() != '.csv':
            self.error('请选择 .csv 文件，不能覆盖原始遥测或档案文件。')
            return

        def save():
            content = archive_laps_csv(self.repo.list_sessions(OWNER))
            from PySide6.QtCore import QSaveFile, QIODevice

            target = QSaveFile(str(path))
            if (
                not target.open(QIODevice.WriteOnly)
                or target.write(content) != len(content)
                or not target.commit()
            ):
                raise OSError(target.errorString())

        self.run('export', save, lambda _: self.message('已保存   ' + str(path)))

    def shutdown(self):
        if not self.closed:
            self.home.preview_timer.stop()
            self.closed = True
            self.scan.stop_event.set()
            self.pool.shutdown(wait=True, cancel_futures=True)
            self.drive.read_pair.cache_clear()
            self.scan.stop()
            self.prefs.sync()

    def closeEvent(self, e):
        self.shutdown()
        super().closeEvent(e)
