"""表格保留源行号。排序只调整显示次序，不改变会话、圈次和字段的身份。"""

import re
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QTimer, Signal, QItemSelectionModel
from PySide6.QtGui import QColor, QFontMetrics, QFont, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHeaderView,
    QMenu,
    QTableView,
    QStyledItemDelegate,
    QStyle,
)

TEXT = {
    '车型',
    '赛道布局',
    '录制时间',
    '起止时间',
    '统计范围',
    '通道 / 事件',
    '分类',
    '范围',
    '读取说明',
    '字段',
    '源数据',
    '生效值',
    '说明',
    '遥测文件',
    '调教',
    '品牌',
    '类别',
    '指标',
    '组别',
    '状态',
    '单位',
    '来源',
    '会话',
    '类型',
}
FLEX = {
    '车型': 3,
    '赛道布局': 3,
    '通道 / 事件': 2,
    '分类': 1,
    '读取说明': 4,
    '字段': 2,
    '源数据': 2,
    '生效值': 2,
    '说明': 4,
    '遥测文件': 3,
    '调教': 2,
    '品牌': 2,
    '统计范围': 1,
    '指标': 1,
    '圈次': 1,
    '起止时间': 1,
}
FLAGS = int(Qt.TextWordWrap)


def display(value):
    return '—' if value is None else str(value)


def sort_value(value):
    text = display(value).removeprefix('★ ').strip()
    if re.fullmatch(r'\d+:\d{2}\.\d+', text):
        minutes, seconds = text.split(':')
        return 0, int(minutes) * 60 + float(seconds)
    try:
        return 0, float(text)
    except ValueError:
        return 1, text.casefold()


class Rows(QAbstractTableModel):
    def __init__(self, headers):
        super().__init__()
        self.headers = headers
        self.rows = []
        self.keys = []
        self.order = []
        self.sort_col = -1
        self.desc = False

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role):
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                return self.headers[section]
            if role == Qt.TextAlignmentRole:
                return Qt.AlignVCenter | (Qt.AlignLeft if self.headers[section] in TEXT else Qt.AlignRight)

    def data(self, index, role):
        if not index.isValid():
            return
        col = index.column()
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            return display(self.rows[self.order[index.row()]][col])

    def rebuild(self):
        self.order = list(range(len(self.rows)))
        if self.sort_col >= 0:

            def get(i):
                return self.rows[i][self.sort_col]

            blanks = [i for i in self.order if display(get(i)) in ('', '—', '时间未知')]
            excluded = set(blanks)
            self.order = (
                sorted(
                    (i for i in self.order if i not in excluded),
                    key=lambda i: sort_value(get(i)),
                    reverse=self.desc,
                )
                + blanks
            )


class Cell(QStyledItemDelegate):
    def paint(self, p, opt, index):
        from .kit import c

        table = self.parent()
        col = index.column()
        value = index.data()
        rect = opt.rect
        selected = bool(opt.state & QStyle.State_Selected)
        p.save()
        p.setClipRect(rect)
        if selected or opt.state & QStyle.State_MouseOver:
            shade = QColor(c.cyan if selected else c.muted)
            shade.setAlpha(34 if selected else 16)
            p.fillRect(rect, shade)
        p.setPen(QColor(c.edge))
        p.drawLine(rect.bottomLeft(), rect.bottomRight())
        if selected and col == 0:
            p.fillRect(rect.x(), rect.y(), 3, rect.height(), QColor(c.cyan))
        if opt.state & QStyle.State_HasFocus:
            p.setPen(QColor(c.cyan))
            p.drawRoundedRect(rect.adjusted(1, 1, -2, -2), 5, 5)
        p.setFont(table.font_for(col))
        color = c.violet if value.startswith('★') else c.muted if value == '—' else c.fg
        p.setPen(QColor(color))
        align = Qt.AlignLeft if table.headers[col] in TEXT else Qt.AlignRight
        p.drawText(
            rect.adjusted(table.inset, 3, -table.inset, -3),
            int(align | Qt.AlignVCenter) | table.wrap_flags.get((col, value), FLAGS),
            value,
        )
        p.restore()


class Table(QTableView):
    selected = Signal(int)

    def __init__(self, headers, height=115):
        super().__init__()
        self.headers = headers.split('|')
        self.inset = 5 if self.headers[0] == '指标' else 9
        self.source = Rows(self.headers)
        self.setModel(self.source)
        self.setItemDelegate(Cell(self))
        self.setMinimumHeight(height)
        self.verticalHeader().hide()
        self.verticalHeader().setMinimumSectionSize(24)
        self.verticalHeader().setDefaultSectionSize(39)
        header = self.horizontalHeader()
        header.setMinimumSectionSize(44)
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setSectionsClickable(True)
        header.setHighlightSections(False)
        header.sectionClicked.connect(self.sort_column)
        header.sectionResized.connect(self.adjusted)
        header.sectionHandleDoubleClicked.connect(self.fit_column)
        header.setContextMenuPolicy(Qt.CustomContextMenu)
        header.customContextMenuRequested.connect(self.header_menu)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setShowGrid(False)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.action = None
        self.doubleClicked.connect(self.activate)
        self.selectionModel().currentRowChanged.connect(self.changed)
        self.silent = False
        self.resizing = False
        self.manual = {}
        self.pref_key = 'tables/' + '_'.join(self.headers)
        self.wrap_flags = {}
        self.measured = []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.reflow)
        self.last_widths = None

    def font_for(self, col):
        if self.headers[col] in TEXT:
            return self.font()
        font = QFont('Consolas')
        font.setPixelSize(max(14, self.font().pixelSize() + 1))
        return font

    def source_row(self, index=None):
        index = self.currentIndex() if index is None else index
        if index.isValid() and index.row() < len(self.source.order):
            return self.source.order[index.row()]
        return -1

    def changed(self, idx, old):
        if not self.silent and idx.isValid():
            self.selected.emit(self.source_row(idx))

    def choose(self, fn):
        self.action = fn

    def activate(self, index):
        if self.action and index.isValid():
            self.action(self.source_row(index), index.column())

    def select_source(self, i, col=0, reveal=True):
        if i < 0 or i >= len(self.source.order):
            return
        idx = self.source.index(self.source.order.index(i), col)
        self.silent = True
        try:
            self.selectionModel().setCurrentIndex(
                idx, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows
            )
            if reveal:
                self.scrollTo(idx, QAbstractItemView.EnsureVisible)
        finally:
            self.silent = False

    def keyPressEvent(self, e):
        if e.matches(QKeySequence.Copy):
            self.copy()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.activate(self.currentIndex())
        else:
            super().keyPressEvent(e)

    def copy(self, row=False):
        idx = self.currentIndex()
        if idx.isValid():
            value = '\t'.join(map(display, self.source.rows[self.source_row()])) if row else idx.data()
            QApplication.clipboard().setText(value)

    def contextMenuEvent(self, e):
        idx = self.indexAt(e.pos())
        if not idx.isValid():
            return
        self.setCurrentIndex(idx)
        menu = QMenu(self)
        if self.action:
            menu.addAction('打开选中内容    Enter', lambda: self.activate(idx))
        menu.addAction('复制单元格    Ctrl+C', lambda: self.copy())
        menu.addAction('复制整行', lambda: self.copy(True))
        menu.exec(e.globalPos())
        menu.deleteLater()

    def header_menu(self, p):
        menu = QMenu(self)
        menu.addAction('恢复自动列宽', self.reset_widths)
        menu.addAction('恢复原始顺序', lambda: self.sort_column(-1))
        menu.exec(self.horizontalHeader().mapToGlobal(p))
        menu.deleteLater()

    def sort_column(self, col):
        s = self.source
        s.desc = col == s.sort_col and not s.desc
        s.sort_col = col
        header = self.horizontalHeader()
        header.setSortIndicatorShown(col >= 0)
        header.setSortIndicator(col, Qt.DescendingOrder if s.desc else Qt.AscendingOrder)
        self.load(s.rows, s.keys, sorting=True)

    def load(self, rows, keys=None, sorting=False):
        s = self.source
        src = self.source_row()
        current = s.keys[src] if src >= 0 else None
        column = max(0, self.currentIndex().column())
        before = self.verticalScrollBar().value()
        horizontal = self.horizontalScrollBar().value()
        self.silent = True
        s.beginResetModel()
        s.rows = list(rows)
        s.keys = list(keys) if keys is not None else [tuple(row) for row in s.rows]
        s.rebuild()
        s.endResetModel()
        self.silent = False
        self.last_widths = None
        self.measured = []
        self.reflow()
        if current is not None and current in s.keys:
            self.select_source(s.keys.index(current), column, sorting)
            if not sorting:
                self.verticalScrollBar().setValue(before)
                self.horizontalScrollBar().setValue(horizontal)

    def showEvent(self, event):
        super().showEvent(event)
        prefs = getattr(self.window(), 'prefs', None)
        if prefs is not None and not self.manual:
            saved = prefs.value(self.pref_key, {})
            if isinstance(saved, dict):
                self.manual = {
                    i: saved[str(i)]
                    for i in range(len(self.headers))
                    if isinstance(saved.get(str(i)), int) and 0 < saved[str(i)] < 50000
                }
        self.measured = []
        self.reflow()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'timer'):
            self.timer.start(15)

    def reset_widths(self):
        self.manual.clear()
        if hasattr(self.window(), 'prefs'):
            self.window().prefs.remove(self.pref_key)
        self.reflow()

    def fit_column(self, col):
        if self.measured:
            self.adjusted(col, 0, self.measured[col][1])

    def adjusted(self, col, old, width):
        if self.resizing or not self.measured:
            return
        self.manual[col] = max(self.measured[col][0], width)
        if hasattr(self.window(), 'prefs'):
            self.window().prefs.setValue(self.pref_key, {str(k): v for k, v in self.manual.items()})
        self.timer.start(45)

    def reflow(self):
        if self.resizing or not self.isVisible():
            return
        self.resizing = True
        try:
            self.plan()
        finally:
            self.resizing = False

    def plan(self):
        rows = self.source.rows
        header = self.horizontalHeader()
        if not self.measured:
            # 一次测量去重后的实际内容。调整窗口时复用测量结果。
            hf = QFontMetrics(header.font())
            for j, title in enumerate(self.headers):
                fm = QFontMetrics(self.font_for(j))
                texts = {display(row[j]) for row in rows}
                wide = max((fm.horizontalAdvance(t) for t in texts), default=0) + self.inset * 2 + 4
                base = max(46, hf.horizontalAdvance(title) + 22 + (16 if j == self.source.sort_col else 0))
                flex = FLEX.get(title, 0)
                minimum = max(base, min(wide, 132 if flex > 1 else 102)) if flex else max(base, wide)
                self.measured.append((minimum, max(wide, minimum), flex, fm))
        widths = [max(m[0], self.manual.get(j, 0)) for j, m in enumerate(self.measured)]
        # 预留垂直滚动条，先按内容缺口分配，剩余宽度优先给长文本。
        spare = (
            self.width() - 2 * self.frameWidth() - self.verticalScrollBar().sizeHint().width() - sum(widths)
        )
        for capped in (True, False):
            while spare > 0:
                factors = {
                    j: (m[2] or 1)
                    for j, m in enumerate(self.measured)
                    if j not in self.manual and (widths[j] < m[1] if capped else m[2] > 0)
                }
                if not factors and not capped:
                    factors = {j: 1 for j in range(len(widths)) if j not in self.manual}
                if not factors:
                    break
                budget = spare
                for j, weight in factors.items():
                    gain = min(spare, max(1, budget * weight // sum(factors.values())))
                    if capped:
                        gain = min(gain, self.measured[j][1] - widths[j])
                    widths[j] += gain
                    spare -= gain
        if self.last_widths == widths and all(header.sectionSize(j) == v for j, v in enumerate(widths)):
            return
        vertical = self.verticalScrollBar()
        at_bottom = vertical.maximum() > 0 and vertical.value() == vertical.maximum()
        self.last_widths = widths
        for j, width in enumerate(widths):
            header.resizeSection(j, width)
        self.wrap_flags = {}
        cache = {}
        base = max(self.verticalHeader().defaultSectionSize(), self.fontMetrics().height() + 12)
        wrap = [j for j, m in enumerate(self.measured) if widths[j] < m[1]]
        for i, src in enumerate(self.source.order):
            height = base
            for j in wrap:
                key = j, display(rows[src][j])
                if key not in cache:
                    fm = self.measured[j][3]
                    rect = fm.boundingRect(0, 0, widths[j] - 2 * self.inset, 100000, FLAGS, key[1])
                    if rect.width() > widths[j] - 2 * self.inset:
                        self.wrap_flags[key] = int(Qt.TextWrapAnywhere)
                        rect = fm.boundingRect(
                            0, 0, widths[j] - 2 * self.inset, 100000, self.wrap_flags[key], key[1]
                        )
                    cache[key] = rect.height() + 12
                height = max(height, cache[key])
            if self.rowHeight(i) != height:
                self.setRowHeight(i, height)
        self.updateGeometries()
        if at_bottom:
            self.scrollToBottom()
