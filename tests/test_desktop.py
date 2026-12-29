"""Qt 冒烟和旧档案测试，所有写入均在独立临时目录。"""

import os
import tempfile
from pathlib import Path
from time import monotonic
import unittest
from importlib.util import find_spec

from test_reader import ROOT, fixture
from lmu_data_analysis.local import LOCAL_DRIVER_ID as OWNER
from lmu_data_analysis.web_service import archive_laps_csv
import duckdb


@unittest.skipUnless(find_spec('PySide6'), '请安装 requirements-desktop.txt')
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def settle(self):
        from PySide6.QtTest import QTest

        deadline = monotonic() + 18
        while self.w.jobs:
            QTest.qWait(15)
            self.assertLess(monotonic(), deadline)
        self.app.processEvents()
        self.assertFalse(self.w.status.text().startswith('操作未完成'), self.w.status.text())

    def setUp(self):
        from lmu_data_analysis.desktop.window import Window

        (ROOT / 'outputs').mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=ROOT / 'outputs')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / 'data'
        self.path = self.root / 'track.duckdb'
        fixture(self.path, end_s=60)
        with duckdb.connect(str(self.path)) as db:
            db.execute(
                "insert into metadata values ('TrackName','Test'), ('RecordingTime','2026-09-01T10_00_00Z')"
            )
        self.w = Window(self.data)
        self.addCleanup(self.w.close)
        self.w.show()
        self.w.settings.reduce.setChecked(True)
        self.settle()

    def test_table_headers_after_interrupted_transitions(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest

        w = self.w
        w.import_files([self.path])
        self.settle()

        def header_pixels(table):
            # 读取离屏平台的窗口缓冲区。QWidget.grab 会让表头重新绘制，掩盖残影。
            viewport = table.horizontalHeader().viewport()
            pos = viewport.mapTo(w, QPoint())
            return (
                w.screen()
                .grabWindow(w.winId(), pos.x(), pos.y(), viewport.width(), viewport.height())
                .toImage()
            )

        for mode in (0, 1):
            w.settings.reduce.setChecked(True)
            w.settings.mode.setCurrentIndex(mode)
            w.appearance()
            w.go('growth')
            QTest.qWait(100)
            expected = header_pixels(w.growth.table)
            self.assertFalse(expected.isNull())
            w.settings.reduce.setChecked(False)
            w.go('home')
            w.go('hist')
            w.go('growth')
            self.app.processEvents()
            self.assertIsNone(w.area.graphicsEffect())
            self.assertTrue(w.fade.testAttribute(Qt.WA_TransparentForMouseEvents))
            self.assertIs(w.fade.parentWidget(), w.area)
            self.assertTrue(w.fade.isVisible())
            self.assertFalse(w.header.geometry().intersects(w.area.geometry()))
            QTest.qWait(220)
            self.assertFalse(w.fade.isVisible())
            self.assertEqual(header_pixels(w.growth.table), expected)
            w.go('home')
            QTest.qWait(220)
            before = header_pixels(w.home.recent)
            self.assertFalse(before.isNull())
            w.home.recent.horizontalHeader().viewport().repaint()
            QTest.qWait(50)
            self.assertEqual(header_pixels(w.home.recent), before)
        w.go('home')
        w.settings.reduce.setChecked(True)
        self.assertFalse(w.fade.isVisible())

    def test_import_restore_and_plot(self):
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        from lmu_data_analysis.desktop.window import Window

        short = self.root / 'short.duckdb'
        fixture(short)
        writing = self.root / 'writing.duckdb'
        writing.write_bytes(b'not ready')
        writing.with_suffix('.duckdb.wal').touch()
        original = self.path.read_bytes()
        self.assertTrue(self.w.home.empty.isVisible())
        self.w.import_files([self.path, self.path, short, writing])
        self.settle()
        self.assertEqual(
            [r[1] for r in self.w.settings.results.source.rows], ['新增', '重复', '过滤', '待重试']
        )
        self.assertEqual(self.path.read_bytes(), original)
        sid = self.w.items[0]['id']
        preview = self.w.service.pace_preview(OWNER, sid)
        full = self.w.service.pace(OWNER, sid)
        self.assertEqual(preview['statistics'], full['statistics'])
        self.assertEqual(
            [s['statistics'] for s in preview['stints']], [s['statistics'] for s in full['stints']]
        )
        self.w.go('growth')
        self.w.growth.open(self.w.growth.rows[0])
        self.settle()
        d = self.w.drive
        self.assertTrue(d.curves.isVisible(), d.notice.text())
        self.assertFalse(d.data['traces'][0]['trajectory']['available'])
        d.ref.setCurrentIndex(2)
        d.reload()
        self.settle()
        self.assertEqual(len(d.data['traces']), 2)
        d.select_range(100, 700)
        d.name.setText('T1')
        d.save()
        QTest.keyClick(d.curves, Qt.Key_Right)
        self.assertIsNotNone(d.curves.cursor)
        QTest.keyClick(d.curves, Qt.Key_Space)
        self.assertTrue(d.curves.fixed)
        for key in ['lap', 'pace', 'note', 'data', 'settings', 'trace']:
            self.w.go(key)
            self.settle()
        self.assertEqual(d.curves.bounds, (100, 700))
        self.assertFalse(d.curves.grab().isNull())
        self.w.return_btn.click()
        self.assertEqual(self.w.page, 'growth')
        csv = self.root / 'test.csv'
        self.w.export_to(csv)
        self.settle()
        self.assertEqual(csv.read_bytes(), archive_laps_csv(self.w.repo.list_sessions(OWNER)))
        sid = self.w.row['id']
        self.w.close()
        self.w = Window(self.data)
        self.addCleanup(self.w.close)
        self.w.show()
        self.settle()
        self.assertEqual(self.w.items[0]['id'], sid)
        self.w.open_session(sid)
        self.settle()
        self.assertEqual(self.w.drive.data['presets'][0]['name'], 'T1')

    def test_close_while_importing(self):
        self.w.import_files([self.path] * 4)
        self.w.close()
        self.assertTrue(self.w.closed)
        self.assertFalse(list((self.data / 'recordings').glob('*.upload')))

    def test_incompatible_distance_and_gaps(self):
        from lmu_data_analysis.desktop.driving import has_distance
        from lmu_data_analysis.desktop.plots import Series

        self.assertFalse(
            has_distance(dict(traces=[{'distance_available': True}] * 2, delta={'comparable': False}))
        )
        trace = Series([0, 1, None, 3, 4], [1, 2, 3, 4, 5])
        self.assertEqual(trace.read(2), (None, '缺失'))
        for paths in trace.paths.values():
            self.assertEqual(sum(paths[0].elementAt(i).isMoveTo() for i in range(paths[0].elementCount())), 2)
