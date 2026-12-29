"""Qt 真实控件的排序、文字、图表与异常采样回归。"""

from importlib.util import find_spec
import os
import unittest


@unittest.skipUnless(find_spec('PySide6'), '需要 Qt 桌面依赖')
class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def table(self):
        from lmu_data_analysis.desktop.kit import Table

        table = Table('圈次|车型|最快圈')
        self.addCleanup(table.close)
        table.resize(435, 230)
        table.show()
        table.load(
            [[10, '长车型名称 ' * 15, '10:01.000'], [2, '第二辆车', '★ 1:52.123'], [3, '未计时', '—']],
            ['a', 'b', 'c'],
        )
        self.app.processEvents()
        return table

    def test_sort_selection_and_actions(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        t = self.table()
        opened = []
        t.choose(lambda i, j: opened.append((i, j)))
        t.select_source(0, 1)
        t.sort_column(2)
        self.assertEqual(t.source.order, [1, 0, 2])
        self.assertEqual(t.source_row(), 0)
        t.sort_column(2)
        self.assertEqual(t.source.order, [0, 1, 2])
        t.sort_column(0)
        self.assertEqual(t.source.order, [1, 2, 0])
        t.select_source(1, 1)
        QTest.keyClick(t, Qt.Key_C, Qt.ControlModifier)
        self.assertEqual(self.app.clipboard().text(), '第二辆车')
        self.assertFalse(opened)
        QTest.keyClick(t, Qt.Key_Return)
        self.assertEqual(opened, [(1, 1)])
        t.load([t.source.rows[1]], ['b'])
        self.assertEqual(t.source_row(), 0)

    def test_column_geometry(self):
        from PySide6.QtTest import QTest

        t = self.table()
        self.assertGreater(t.rowHeight(0), t.rowHeight(1))
        t.setColumnWidth(1, 300)
        QTest.qWait(65)
        self.assertEqual(t.columnWidth(1), 300)
        t.resize(850, 360)
        QTest.qWait(65)
        self.assertEqual(t.columnWidth(1), 300)
        t.reset_widths()
        self.assertGreater(t.columnWidth(1), 300)

    def test_sparse_and_same_timestamp(self):
        from lmu_data_analysis.desktop.plots import Trend, Spread

        trend = Trend()
        trend.resize(750, 300)
        items = [
            ('2026-10-01  10:00:00', 101, None, 'a', 1),
            ('2026-10-01  10:00:00', None, None, 'b', 1),
            ('2026-10-01  10:30:00', 101, 101, 'c', 2),
        ]
        trend.load(items, True)
        trend.grab()
        self.assertEqual(trend.positions[0], trend.positions[1])
        self.assertEqual([i for _, i in trend.markers], [0, 2, 2])
        trend.load(items[:1], True)
        trend.grab()
        self.assertEqual(len(trend.markers), 1)
        spread = Spread()
        spread.load([('第 4 段', {'count': 0})])
        self.assertFalse(spread.grab().isNull())
        self.assertEqual(len(spread.lines), 1)

    def test_track_gaps_and_layer_switch(self):
        from lmu_data_analysis.desktop.plots import Track, Series

        path = Series([0, None, 2], [10, 11, 12])
        self.assertIsNone(path.read(1)[0])
        track = Track()
        rows = [
            {'time_s': i, 'x_m': x, 'y_m': i, 'break_before': False} for i, x in enumerate([0, None, 2, 3])
        ]
        traces = [{'trajectory': {'available': True, 'points': rows}}]
        track.load(traces, 'time_s', {})
        track.move_to(1.5)
        self.assertIsNone(track.location(0))
        track.move_to(2.5)
        track.zoom = 5
        track.load(traces, 'time_s', {}, preserve=True)
        self.assertEqual(track.zoom, 5)
        self.assertEqual(track.location(0).x(), 2.5)
