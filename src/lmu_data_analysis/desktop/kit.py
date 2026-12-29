"""桌面视觉规范和可复用控件。"""

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtGui import QColor, QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..web_service import recording_date
from .tables import Table as Table


class Colors:
    def set(self, light=False, contrast=False):
        (
            self.bg,
            self.panel,
            self.field,
            self.edge,
            self.fg,
            self.muted,
            self.orange,
            self.cyan,
            self.violet,
        ) = (
            (
                '#eef2f7',
                '#ffffff',
                '#f2f5fa',
                '#dce2eb',
                '#162032',
                '#53637a',
                '#b8420b',
                '#007583',
                '#6744cb',
            )
            if light
            else (
                '#0d1119',
                '#151c28',
                '#1e2838',
                '#2b3749',
                '#f1f5fc',
                '#a1b1c8',
                '#ff9260',
                '#5bdadd',
                '#b8a0ff',
            )
        )
        if contrast:
            self.muted = self.edge = self.fg
        self.light = light


c = Colors()
c.set()
ICONS = {
    'home': 'M3 10L12 3L21 10V21H15V14H9V21H3Z',
    'hist': 'M4 3V20H21 M8 16V11 M13 16V5 M18 16V8',
    'growth': 'M3 18L10 11L14 15L21 6 M14 6H21V13',
    'lap': 'M9 2H15 M12 2V5 M19 6L21 4 M12 5A8 8 0 1 1 11.99 5 M12 13L16 9',
    'trace': 'M2 12H6L9 4L13 20L16 9L18 12H22',
    'pace': 'M3 18A10 10 0 1 1 21 18H3 M12 15L17 9 M6 11L7 12 M12 6V8',
    'data': 'M3 4H21V20H3Z M3 10H21 M3 15H21 M10 4V20',
    'note': 'M5 3H19V21H5Z M9 8H15 M9 12H15 M9 16H12',
    'settings': 'M3 7H8 M12 7H21 M3 17H13 M17 17H21 M8 5H12V9H8Z M13 15H17V19H13Z',
    'import': 'M12 15V3 M6 9L12 3L18 9 M3 15V21H21V15',
    'menu': 'M3 4H21V20H3Z M10 4V20',
}


def icon(kind, color):
    path = ICONS[kind]
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" stroke="{color}" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.7" fill="none"/></svg>'
    pix = QPixmap(48, 48)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    return QIcon(pix)


def theme(glass):
    tint = 'rgba(255,255,255,172)' if c.light else 'rgba(30,41,60,183)'
    return f"""
    QWidget {{color:{c.fg}; font-family:"Microsoft YaHei UI"; font-size:14px;}}
    QMainWindow, QDialog, QMessageBox {{background:{c.bg};}}
    QToolTip,QMenu,QComboBox QAbstractItemView {{background:{c.panel};color:{c.fg};border:1px solid {c.edge};padding:5px;selection-background-color:{c.field};selection-color:{c.orange};}}
    QMenu::item:selected {{background:{c.field};}}
    QFrame#panel,QFrame#rail {{background:{c.panel};border:1px solid {c.edge};border-radius:16px;}}
    QFrame#rail,QFrame#bar {{background:{tint if glass else c.panel};border-radius:14px;border:1px solid {c.edge};}}
    QLabel#title {{font-size:24px;font-weight:700;}}
    QLabel#brand {{font-size:23px;font-family:"Segoe UI";font-weight:900;letter-spacing:2px;}}
    QLabel#h {{font-size:16px;font-weight:600;}}
    QLabel#hint {{color:{c.muted};font-size:12px;}}
    QLabel#value {{font: bold 24px "Consolas";}}
    QLabel#orange {{color:{c.orange};font-weight:bold;}}
    QLabel#cyan {{color:{c.cyan};font-weight:bold;}}
    QPushButton,QLineEdit,QComboBox,QDoubleSpinBox,QPlainTextEdit {{
       background:{c.field};border:1px solid {c.edge};border-radius:9px;padding:6px 10px;min-height:19px;}}
    QComboBox {{padding:6px 27px 6px 10px;}}
    QComboBox::drop-down {{border:none;width:0;}}
    QComboBox QAbstractItemView::item,QMenu::item {{min-height:26px;padding:4px 10px;border-radius:5px;}}
    QCheckBox {{spacing:7px;}}
    QCheckBox::indicator {{width:16px;height:16px;border:1px solid {c.muted};border-radius:5px;background:{c.field};}}
    QCheckBox::indicator:checked {{background:{c.orange};border:3px solid {c.panel};width:12px;height:12px;}}
    QCheckBox:focus {{color:{c.cyan};}}
    QSplitter::handle:hover,QScrollBar::handle:hover {{background:{c.muted};}}
    QPushButton:hover,QComboBox:hover {{background:{c.edge};}}
    QPushButton:focus,QComboBox:focus,QLineEdit:focus,QDoubleSpinBox:focus,QTableView:focus {{border:1px solid {c.cyan};}}
    QPushButton#nav {{text-align:left;background:transparent;border:1px solid transparent;padding:9px 12px;font-size:14px;}}
    QPushButton#nav:hover {{background:{c.field};}}
    QPushButton#nav:checked,QPushButton:checked {{color:{c.orange};background:rgba(255,139,77,28);border:1px solid rgba(255,145,80,55);font-weight:bold;}}
    QPushButton#primary {{background:{c.orange};color:{'#ffffff' if c.light else '#19120e'};border-color:{c.orange};font-weight:700;}}
    QPushButton#primary:hover {{background:{'#a3360a' if c.light else '#ffac83'};}}
    QPushButton#danger {{color:{'#b51f40' if c.light else '#ff8a98'};}}
    QPushButton:pressed,QPushButton#nav:pressed {{background:{c.muted};color:{c.bg};}}
    QPushButton:disabled,QComboBox:disabled {{color:{c.muted};background:transparent;border-color:{c.edge};}}
    QTableView {{background:{c.panel};border:1px solid transparent;outline:0;selection-background-color:{c.field};selection-color:{c.fg};}}
    QTableView::item {{padding:3px;border-bottom:1px solid {c.edge};}}
    QTableView::item:hover {{background:{c.field};}}
    QHeaderView,QTableCornerButton::section {{background:{c.field};border:none;}}
    QHeaderView::section {{background:{c.field};color:{c.muted};border:none;padding:8px 8px;font-size:13px;font-weight:600;}}
    QScrollArea,QStackedWidget {{border:none;background:transparent;}}
    QScrollArea>QWidget>QWidget {{background:transparent;}}
    QScrollBar {{background:transparent;width:10px;height:10px;}}
    QScrollBar::handle {{border-radius:4px;background:{c.muted};min-height:22px;min-width:22px;}}
    QScrollBar::add-line,QScrollBar::sub-line {{height:0;width:0;}}
    QSplitter::handle {{background:{c.edge};margin:2px;}}
    QProgressBar {{border:none;background:{c.field};max-height:3px;}} QProgressBar::chunk {{background:{c.orange};}}
    """


def label(text='', style=''):
    w = QLabel(str(text))
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(style)
    return w


def button(title, slot=None, style=''):
    w = QPushButton(title)
    w.setObjectName(style)
    w.setCursor(Qt.PointingHandCursor)
    if slot:
        w.clicked.connect(lambda: slot())
    return w


class Combo(QComboBox):
    """只在展开列表时接收滚轮，防止滚动页面意外换圈。"""

    def wheelEvent(self, event):
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()

    def showPopup(self):
        width = max(
            (self.fontMetrics().horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=0
        )
        self.view().setMinimumWidth(min(width + 52, self.screen().availableGeometry().width() - 46))
        super().showPopup()

    def paintEvent(self, event):
        from PySide6.QtGui import QPen
        from PySide6.QtCore import QPointF
        from PySide6.QtWidgets import QStyleOptionComboBox, QStyle

        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        opt.currentText = ''
        with QPainter(self) as p:
            self.style().drawComplexControl(QStyle.CC_ComboBox, opt, p, self)
            available = self.rect().adjusted(11, 1, -29, -1)
            p.setPen(QColor(c.fg if self.isEnabled() else c.muted))
            text = self.currentText()
            if self.objectName() == 'sessionDate':
                text = text.split('  /  ')[0]
            elif (
                self.objectName() == 'referenceDate'
                and self.fontMetrics().horizontalAdvance(text) > available.width()
            ):
                text = text.split(' · ')[0]
                if len(text) >= 19 and self.fontMetrics().horizontalAdvance(text) > available.width():
                    text = text[5:16]
            p.drawText(
                available,
                Qt.AlignLeft | Qt.AlignVCenter,
                self.fontMetrics().elidedText(text, Qt.ElideMiddle, available.width()),
            )
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(
                QPen(
                    QColor(c.orange if self.view().isVisible() else c.muted), 1.65, Qt.SolidLine, Qt.RoundCap
                )
            )
            p.translate(self.width() - 16, self.height() / 2)
            if self.view().isVisible():
                p.rotate(180)
            p.drawLine(QPointF(-4, -2), QPointF(0, 2))
            p.drawLine(QPointF(0, 2), QPointF(4, -2))


def combo(width=94):
    w = Combo()
    w.currentTextChanged.connect(w.setToolTip)
    w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    w.setMinimumWidth(width)
    w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    w.setMinimumContentsLength(1)
    return w


def fill(w, items, selected=None):
    with QSignalBlocker(w):
        w.clear()
        for title, key in items:
            w.addItem(title, key)
            w.setItemData(w.count() - 1, title, Qt.ToolTipRole)
        if w.count():
            w.setCurrentIndex(max(0, w.findData(selected)))
    w.setToolTip(w.currentText())


def box(*items, vertical=False, style='', pad=None, gap=8):
    w = QFrame() if style else QWidget()
    w.setObjectName(style)
    layout = (QVBoxLayout if vertical else QHBoxLayout)(w)
    m = (14 if style else 0) if pad is None else pad
    layout.setContentsMargins(m, m, m, m)
    layout.setSpacing(gap)
    for item in items:
        if item is None:
            layout.addStretch()
        elif isinstance(item, tuple):
            layout.addWidget(*item)
        else:
            layout.addWidget(item)
    return w


def col(*items, **kwargs):
    return box(*items, vertical=True, **kwargs)


def lap(v):
    if v is None:
        return '—'
    ms = int(v * 1000 + 0.5)
    return f'{ms // 60000}:{ms // 1000 % 60:02}.{ms % 1000:03}'


def number(v, fmt='.3f'):
    return '—' if v is None else format(v, fmt)


def date(row):
    d = recording_date(row)
    return d.astimezone().strftime('%Y-%m-%d  %H:%M:%S') if d else '时间未知'


def track(row):
    m = row['metadata']
    return ' · '.join(dict.fromkeys([m.get('TrackName') or '未识别赛道', m.get('TrackLayout') or '布局未知']))


def car(row):
    return row.get('vehicle_model') or row['metadata'].get('CarName') or '车型未知'
