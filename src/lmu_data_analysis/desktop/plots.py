"""联动图形。静态曲线只在数据、视窗或主题变化时重绘。"""

from bisect import bisect_left
from math import ceil, hypot

from PySide6.QtCore import QPointF, QRectF, Qt, Signal, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QFont
from PySide6.QtWidgets import QWidget, QToolTip, QSizePolicy

from .kit import c, number, lap

CHANNELS = {
    'delta': ('累计差', 's'),
    'speed': ('速度', 'km/h'),
    'brake': ('刹车', '%'),
    'throttle': ('油门', '%'),
    'steering': ('转向', '%'),
    'gear': ('挡位', '挡'),
}
SOURCES = {'sample': '采样', 'interpolated': '插值', 'held': '保持', 'missing': '缺失'}


def pen(color, width=1, dashed=False):
    obj = QPen(QColor(color), width, Qt.DashLine if dashed else Qt.SolidLine)
    obj.setCosmetic(True)
    return obj


def nearest(xs, x):
    i = bisect_left(xs, x)
    return i - 1 if i and (i == len(xs) or x - xs[i - 1] <= xs[i] - x) else i


def point_path(points):
    path = QPainterPath()
    restart = True
    for pt in points:
        if pt['x_m'] is None or pt['y_m'] is None:
            restart = True
            continue
        method = path.moveTo if restart or pt.get('break_before') else path.lineTo
        method(pt['x_m'], -pt['y_m'])
        restart = False
    return path


class Series:
    def __init__(self, xs, ys, provenance=None, step=False):
        self.x, self.y, self.source, self.indices = [], [], [], []
        for i, (x, y) in enumerate(zip(xs, ys)):
            if x is None:
                continue
            self.x.append(x)
            self.y.append(y)
            self.indices.append(i)
            self.source.append(SOURCES.get(provenance[i], '—') if provenance else '对齐')
        self.step = step
        self.paths = {}
        # 预切分绘图块。保留局部极值、首尾、断点和换挡时刻，拾取始终查原样点。
        for width in [1] if step else [1, 8, 32]:
            chunks = []
            for start in range(0, len(self.x), 512):
                stop = min(start + 513, len(self.x))
                path = QPainterPath()
                last = None
                i = start
                while i < stop:
                    if self.y[i] is None:
                        last = None
                        i += 1
                        continue
                    if i and self.indices[i] != self.indices[i - 1] + 1:
                        last = None
                    end = min(stop, i + width)
                    if end > i + 1 and (
                        self.indices[end - 1] - self.indices[i] != end - 1 - i or None in self.y[i:end]
                    ):
                        end = i + 1
                    if end == i + 1:
                        selected = (i,)
                    else:
                        values = self.y[i:end]
                        selected = sorted({i + values.index(min(values)), i + values.index(max(values))})
                        if last is None and selected[0] != i:
                            selected.insert(0, i)
                        if selected[-1] != end - 1 and (
                            end == stop
                            or self.y[end] is None
                            or self.indices[end] != self.indices[end - 1] + 1
                        ):
                            selected.append(end - 1)
                    for j in selected:
                        x, y = self.x[j], self.y[j]
                        if last is None:
                            path.moveTo(x, y)
                        elif step:
                            if (
                                last != y
                                or j == stop - 1
                                or self.y[j + 1] is None
                                or self.indices[j + 1] != self.indices[j] + 1
                            ):
                                path.lineTo(x, last)
                                path.lineTo(x, y)
                        else:
                            path.lineTo(x, y)
                        last = y
                    i = end
                chunks.append(path)
            self.paths[width] = chunks

    def draw(self, p, lo, hi, pixels):
        left = max(0, bisect_left(self.x, lo) - 1)
        right = bisect_left(self.x, hi)
        density = (right - left) / pixels
        width = 1 if self.step or density < 4 else 8 if density < 16 else 32
        for path in self.paths[width][left // 512 : right // 512 + 1]:
            p.drawPath(path)

    def read(self, x):
        if not self.x or x < self.x[0] or x > self.x[-1]:
            return None, '缺失'
        right = bisect_left(self.x, x)
        if self.x[right] != x and self.indices[right] - self.indices[right - 1] != 1:
            return None, '缺失'
        i = nearest(self.x, x)
        return self.y[i], self.source[i]


def geometry(traces, delta, axis):
    # 工作线程构造矢量路径，保留每个采样和缺口；不创建 GUI 资源。
    series = {}
    if axis == 'distance_m' and delta.get('values'):
        series['delta'] = [Series(delta[axis], delta['values'])]
    for key in list(CHANNELS)[1:]:
        series[key] = []
        for trace in traces:
            ch = trace['channels'].get(key, {})
            series[key].append(Series(trace[axis], ch.get('values', []), ch.get('provenance'), key == 'gear'))
    limits = dict(brake=(0, 100), throttle=(0, 100), steering=(-100, 100), gear=(-1, 8))
    for key in ('speed', 'delta'):
        if key in series:
            peak = max((abs(v) for line in series[key] for v in line.y if v is not None), default=0)
            bound = max(0.1, ceil(peak * 10) / 10)
            limits[key] = (-bound, bound) if key == 'delta' else (0, max(200, ceil(peak / 50) * 50))
    full = max((v for t in traces for v in t[axis] if v is not None), default=1)
    return series, limits, max(0.01, full)


class Canvas(QWidget):
    moved = Signal(float)

    def __init__(self):
        super().__init__()
        self.cache = None
        self.cursor = None
        self.start = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def invalidate(self):
        self.cache = None
        self.update()

    def paintEvent(self, event):
        dpr = self.devicePixelRatioF()
        size = self.size() * dpr
        if self.cache is None or self.cache.size() != size or self.cache.devicePixelRatio() != dpr:
            self.cache = QPixmap(size)
            self.cache.setDevicePixelRatio(dpr)
            self.cache.fill(QColor(c.panel))
            with QPainter(self.cache) as p:
                p.setRenderHint(QPainter.Antialiasing)
                self.draw(p)
        with QPainter(self) as p:
            p.drawPixmap(0, 0, self.cache)
            p.setRenderHint(QPainter.Antialiasing)
            self.overlay(p)

    def overlay(self, p):
        pass

    def mouseReleaseEvent(self, e):
        self.start = None


class Curves(Canvas):
    selected = Signal(float, float)
    pinned = Signal()
    cancel = Signal()

    def __init__(self):
        super().__init__()
        self.series = {}
        self.hidden = set()
        self.axis = 'distance_m'
        self.bounds = None
        self.mark = False
        self.fixed = False
        self.full = 1
        self.lo, self.hi = 0, 1
        self.setMinimumWidth(340)
        self.refine = QTimer(self)
        self.refine.setSingleShot(True)
        self.refine.timeout.connect(self.invalidate)
        self.setAccessibleName('联动驾驶曲线，方向键移动，空格固定游标')

    def load(self, data, axis):
        self.start = None
        self.series, self.limits, self.full = data
        self.axis = axis
        self.cursor = self.bounds = None
        self.fixed = self.mark = False
        self.reset()

    def reset(self):
        self.refine.stop()
        self.lo, self.hi = 0, self.full
        self.invalidate()

    def view(self, left, span):
        span = min(self.full, max(10 if self.axis == 'distance_m' else 0.25, span))
        self.lo = max(0, min(self.full - span, left))
        self.hi = self.lo + span
        self.refine.start(110)
        self.invalidate()

    @property
    def left(self):
        return 164

    def px(self, x):
        return self.left + (x - self.lo) / (self.hi - self.lo) * (self.width() - self.left - 20)

    def value(self, x):
        return self.lo + max(0, min(1, (x - self.left) / max(1, self.width() - self.left - 20))) * (
            self.hi - self.lo
        )

    def panels(self):
        keys = [k for k in self.series if k not in self.hidden]
        h = (self.height() - 26) / max(1, len(keys))
        for i, k in enumerate(keys):
            yield k, i * h, h

    def draw(self, p):
        if not self.series or not self.series.keys() - self.hidden:
            p.setPen(QColor(c.muted))
            p.drawText(self.rect(), Qt.AlignCenter, '请通过「通道」选择显示项')
            return
        p.setFont(QFont('Consolas', 9))
        cols = max(2, int((self.width() - self.left) / 96))
        for i in range(cols + 1):
            val = self.lo + (self.hi - self.lo) * i / cols
            x = int(self.px(val))
            p.setPen(pen(c.edge))
            p.drawLine(x, 8, x, self.height() - 28)
            p.setPen(pen(c.muted))
            p.drawText(
                QRectF(min(x - 35, self.width() - 71), self.height() - 23, 70, 20),
                Qt.AlignCenter,
                f'{val:.0f}' if self.axis == 'distance_m' else f'{val:.2f}',
            )
        for k, y, h in self.panels():
            a, b = self.limits[k]
            top, depth = y + 10, h - 20
            p.setPen(pen(c.edge))
            p.drawLine(0, int(y), self.width(), int(y))
            p.drawLine(self.left, int(top + depth / 2), self.width() - 20, int(top + depth / 2))
            p.setPen(pen(c.muted))
            for tick, yy in [(a, top + depth), (b, top)]:
                p.drawText(
                    QRectF(self.left - 42, yy - 8, 37, 16), Qt.AlignRight | Qt.AlignVCenter, f'{tick:g}'
                )
            if k == 'delta':
                p.setPen(pen(c.muted))
                p.drawLine(self.left, int(top + depth / 2), self.width() - 20, int(top + depth / 2))
            p.save()
            p.setClipRect(QRectF(self.left, top - 2, self.width() - self.left - 20, depth + 4))
            p.translate(self.left, top + depth)
            p.scale((self.width() - self.left - 20) / (self.hi - self.lo), -depth / (b - a))
            p.translate(-self.lo, -a)
            for j, line in enumerate(self.series[k]):
                # 连续缩放时使用 Qt 的单像素画笔快速路径，停止后恢复标准线宽。
                width = 1 if self.refine.isActive() else 1.4 if j else 1.75
                p.setPen(pen(c.violet if k == 'delta' else (c.cyan if j else c.orange), width, j == 1))
                line.draw(p, self.lo, self.hi, max(1, self.width() - self.left - 20))
            p.restore()

    def overlay(self, p):
        if not self.series:
            return
        if self.bounds:
            left, right = (self.px(v) for v in self.bounds)
            if right >= self.left and left <= self.width() - 20:
                shade = QColor(c.violet)
                shade.setAlpha(35)
                p.fillRect(
                    QRectF(
                        max(self.left, left),
                        0,
                        min(right, self.width() - 20) - max(self.left, left),
                        self.height() - 26,
                    ),
                    shade,
                )
        x = self.cursor
        visible = x is not None and self.lo <= x <= self.hi
        if visible:
            p.setPen(pen(c.fg, 1, not self.fixed))
            p.drawLine(int(self.px(x)), 0, int(self.px(x)), self.height() - 25)
        for k, y, h in self.panels():
            title, unit = CHANNELS[k]
            p.setFont(QFont('Microsoft YaHei UI', 9, QFont.DemiBold))
            p.setPen(pen(c.fg))
            p.drawText(4, int(y + h / 2 - 8), title + ('  ' if self.left > 140 else ' ') + unit)
            values = []
            for j, line in enumerate(self.series[k]):
                v, source = line.read(x) if visible else (None, '')
                values.append(v)
                color = c.violet if k == 'delta' else (c.cyan if j else c.orange)
                p.setPen(pen(color))
                p.setFont(QFont('Consolas', 10, QFont.Bold))
                left = 4 + j * (60 if self.left > 140 else 48)
                p.drawText(
                    left,
                    int(y + h / 2 + 10),
                    number(v, '+.3f' if k == 'delta' else '.0f' if k == 'gear' else '.1f'),
                )
                if h >= 66:
                    p.setFont(QFont('Microsoft YaHei UI', 8))
                    p.drawText(left, int(y + h / 2 + 26), source)
                if v is not None:
                    a, b = self.limits[k]
                    p.setBrush(QColor(color))
                    p.drawEllipse(QPointF(self.px(x), y + 10 + (b - v) / (b - a) * (h - 20)), 3, 3)
                    p.setBrush(Qt.NoBrush)
            if len(values) == 2 and None not in values and self.left > 140:
                p.setPen(pen(c.muted))
                p.setFont(QFont('Consolas', 9))
                p.drawText(
                    QRectF(68, y + h / 2 - 22, self.left - 102, 18),
                    Qt.AlignRight | Qt.AlignVCenter,
                    f'{values[0] - values[1]:+.1f}',
                )

    def wheelEvent(self, e):
        anchor = self.value(e.position().x())
        ratio = 0.8 if e.angleDelta().y() > 0 else 1.25
        self.view(anchor - (anchor - self.lo) * ratio, (self.hi - self.lo) * ratio)
        e.accept()

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.cancel.emit()
            return
        self.start = e.position().x(), self.lo
        if self.mark:
            self.bounds = None

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if self.start:
            if self.mark:
                self.bounds = sorted([self.value(self.start[0]), self.value(x)])
                self.update()
            else:
                shift = (self.start[0] - x) * (self.hi - self.lo) / (self.width() - self.left - 20)
                self.view(self.start[1] + shift, self.hi - self.lo)
        elif not self.fixed:
            self.moved.emit(self.value(x))

    def mouseReleaseEvent(self, e):
        if self.start and self.mark and self.bounds and self.bounds[0] < self.bounds[1]:
            self.selected.emit(*self.bounds)
        elif self.start and self.mark:
            self.bounds = None
            self.update()
        elif self.start and not self.mark and abs(e.position().x() - self.start[0]) < 3:
            self.moved.emit(self.value(e.position().x()))
            self.pinned.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Right):
            step = (self.hi - self.lo) / max(1, self.width() - self.left - 20)
            self.moved.emit(
                max(
                    self.lo,
                    min(self.hi, (self.cursor or self.lo) + (step if e.key() == Qt.Key_Right else -step)),
                )
            )
        elif e.key() == Qt.Key_Space:
            self.pinned.emit()
        elif e.key() == Qt.Key_Escape:
            self.cancel.emit()
        else:
            super().keyPressEvent(e)


class Track(Canvas):
    def __init__(self):
        super().__init__()
        self.follow = False
        self.fixed = False
        self.setMinimumHeight(120)
        self.setAccessibleName('赛道走线，滚轮缩放，拖动平移，0 复位')
        self.load([], 'time_s', {})

    def load(self, traces, axis, reference, preserve=False):
        layers = reference.get('layers', []) if traces and traces[0]['trajectory']['available'] else []
        self.layers = {
            layer['kind']: [point_path(line) for line in layer['paths']]
            for layer in layers
            if layer['kind'] not in getattr(self, 'disabled', set())
        }
        if preserve:
            self.invalidate()
            return
        self.cursor = self.start = None
        self.paths, self.lines, self.keys = [], [], []
        self.reason = '无可用 GPS 走线'
        self.grid = {}
        for t in traces:
            trajectory = t['trajectory']
            if not trajectory['available']:
                self.reason = trajectory['reason']
            points = trajectory['points']
            self.paths.append(point_path(points))
            self.lines.append(points)
            self.keys.append([(p[axis], i) for i, p in enumerate(points) if p[axis] is not None])
            # 只查询鼠标附近的线段，坐标缺口及不连续片段不参与拾取。
            for a, b in zip(points, points[1:]):
                if b['break_before'] or any(pt[k] is None for pt in (a, b) for k in (axis, 'x_m', 'y_m')):
                    continue
                x, y = a['x_m'], a['y_m']
                dx, dy = b['x_m'] - x, b['y_m'] - y
                if max(abs(dx), abs(dy)) > 2000:
                    continue
                seg = (x, y, dx, dy, a[axis], b[axis] - a[axis])
                for ix in range(int(min(x, x + dx) // 64), int(max(x, x + dx) // 64) + 1):
                    for iy in range(int(min(y, y + dy) // 64), int(max(y, y + dy) // 64) + 1):
                        self.grid.setdefault((ix, iy), []).append(seg)
        self.axis = axis
        self.bounds = QRectF()
        for path in self.paths:
            self.bounds = self.bounds.united(path.boundingRect())
        self.fit()

    def fit(self):
        self.center, self.zoom = self.bounds.center(), 1
        self.invalidate()

    def scale(self):
        return self.zoom * max(
            0.00001,
            min(
                (self.width() - 32) / max(self.bounds.width(), 1),
                (self.height() - 32) / max(self.bounds.height(), 1),
            ),
        )

    def pos(self, point):
        return QPointF(point['x_m'], -point['y_m'])

    def pixel(self, pt):
        return (pt - self.center) * self.scale() + QPointF(self.rect().center())

    def location(self, j):
        if self.cursor is None:
            return
        points, keys = self.lines[j], self.keys[j]
        i = bisect_left(keys, (self.cursor, -1))
        if i == len(keys):
            return
        x, index = keys[i]
        b = points[index]
        if b['x_m'] is None or b['y_m'] is None:
            return
        if x == self.cursor:
            return self.pos(b)
        if i == 0 or b['break_before'] or index != keys[i - 1][1] + 1:
            return
        a = points[index - 1]
        if a['x_m'] is None or a['y_m'] is None:
            return
        return self.pos(a) + (self.pos(b) - self.pos(a)) * (
            (self.cursor - keys[i - 1][0]) / (x - keys[i - 1][0])
        )

    def move_to(self, x):
        self.cursor = x
        if self.follow and self.lines and (pos := self.location(0)) is not None:
            self.center = pos
            self.zoom = max(3, self.zoom)
            self.invalidate()
        self.update()

    def draw(self, p):
        if not any(self.lines):
            p.setPen(pen(c.muted))
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, self.reason)
            return
        p.setPen(pen(c.edge, 0.6))
        for x in range(0, self.width(), 36):
            p.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), 36):
            p.drawLine(0, y, self.width(), y)
        p.save()
        p.translate(self.rect().center())
        p.scale(self.scale(), self.scale())
        p.translate(-self.center)
        for kind, paths in self.layers.items():
            p.setPen(pen(c.muted, 1.1, kind == 'centerline'))
            for path in paths:
                p.drawPath(path)
        for j, path in enumerate(self.paths):
            if not j:
                p.setPen(pen(c.field, 9))
                p.drawPath(path)
            p.setPen(pen(c.cyan if j else c.orange, 1.9 if j else 2.5, bool(j)))
            p.drawPath(path)
        p.restore()
        p.setPen(pen(c.muted))
        p.drawText(8, 18, '北 ↑')
        p.drawText(8, self.height() - 8, f'36 px ≈ {36 / self.scale():.1f} m')

    def overlay(self, p):
        for j in reversed(range(len(self.lines))):
            pos = self.location(j)
            if pos is not None:
                p.setPen(pen(c.bg, 2))
                p.setBrush(QColor(c.cyan if j else c.orange))
                p.drawEllipse(self.pixel(pos), 6 + j * 3, 6 + j * 3)

    def wheelEvent(self, e):
        offset = e.position() - QPointF(self.rect().center())
        point = self.center + offset / self.scale()
        self.zoom = max(0.45, min(120, self.zoom * (1.3 if e.angleDelta().y() > 0 else 1 / 1.3)))
        self.center = point - offset / self.scale()
        self.invalidate()

    def mousePressEvent(self, e):
        self.start = e.position(), self.center

    def mouseMoveEvent(self, e):
        if self.start:
            self.center = self.start[1] - (e.position() - self.start[0]) / self.scale()
            self.invalidate()
        elif not self.fixed:
            target = (e.position() - QPointF(self.rect().center())) / self.scale() + self.center
            x, y = target.x(), -target.y()
            radius = 16 / self.scale()
            cells = [
                entries
                for (ix, iy), entries in self.grid.items()
                if abs(ix * 64 + 32 - x) <= radius + 32 and abs(iy * 64 + 32 - y) <= radius + 32
            ]
            candidates = []
            for entries in cells:
                for ax, ay, dx, dy, origin, span in entries:
                    rx, ry = x - ax, y - ay
                    f = max(0, min(1, (rx * dx + ry * dy) / (dx * dx + dy * dy or 1)))
                    dist = hypot(rx - f * dx, ry - f * dy)
                    if dist <= radius:
                        candidates.append((dist, origin + f * span))
            if candidates:
                dist, value = min(candidates)
                if self.cursor is not None:
                    # 交叉点在半个像素以内时，优先保持当前弯道的连续性。
                    near = [
                        (d, v)
                        for d, v in candidates
                        if d <= dist + 0.5 / self.scale()
                        and abs(v - value) > (80 if self.axis == 'distance_m' else 3)
                    ]
                    if near:
                        _, value = min(
                            [(dist, value), *near], key=lambda pair: (abs(pair[1] - self.cursor), pair[0])
                        )
                self.moved.emit(value)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_0:
            self.fit()
        else:
            super().keyPressEvent(e)


class Trend(Canvas):
    picked = Signal(int)
    opened = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(170)
        self.load([])

    def load(self, rows, chronological=False):
        self.rows = rows
        self.chronological = chronological
        self.highlight = -1
        self.markers = []
        self.positions = []
        self.labels = []
        # 稠密档案默认保持可点选间距，实际时间轴允许相同时间重叠。
        self.setMinimumWidth(max(230, min(12000, 142 + len(rows) * (4 if chronological else 11))))
        self.invalidate()

    def draw(self, p):
        self.markers = []
        times = [v for row in self.rows for v in row[1:3] if v is not None]
        p.setPen(pen(c.muted))
        if not times:
            p.drawText(self.rect(), Qt.AlignCenter, '暂无可绘制的计时')
            return
        low, high = min(times), max(times)
        margin = max(0.05, (high - low) * 0.07)
        low, high = max(0, low - margin), high + margin
        p.setFont(QFont('Consolas', 10))
        fm = p.fontMetrics()
        left = fm.horizontalAdvance(lap(high)) + 19
        w, h = self.width() - left - 26, self.height() - 63
        self.labels = []
        self.margin_left = left
        ticks = max(2, min(6, h // 45))
        for i in range(ticks + 1):
            y = int(17 + h * i / ticks)
            p.setPen(pen(c.edge))
            p.drawLine(left, y, self.width() - 24, y)
            p.setPen(pen(c.muted))
            self.labels.append((y + 5, lap(low + (high - low) * i / ticks)))
        xs = [r[4] for r in self.rows] if self.chronological else list(range(len(self.rows)))
        span = xs[-1] - xs[0]
        self.positions = [left + w * (v - xs[0]) / span if span else left + w / 2 for v in xs]
        edge = left - 50
        prior = ''
        for i, (x, row) in enumerate(zip(self.positions, self.rows)):
            text = row[0]
            if len(row) > 4:
                day = text[:10]
                text = (
                    text[12:20]
                    if day == prior
                    else day
                    if self.rows[0][0][:4] != self.rows[-1][0][:4]
                    else day[5:]
                )
            width = fm.horizontalAdvance(text) + 8
            start_x = max(0, min(x - width / 2, self.width() - width - 1))
            if start_x >= edge + 10:
                p.drawText(QRectF(start_x, self.height() - 32, width, 23), Qt.AlignCenter, text)
                edge = start_x + width
                prior = row[0][:10]
        for j in (1, 2):
            last = None
            color = c.orange if j == 1 else c.cyan
            for i, (x, row) in enumerate(zip(self.positions, self.rows)):
                if row[j] is None:
                    last = None
                    continue
                point = QPointF(x, 17 + (row[j] - low) / (high - low) * h)
                self.markers.append((point, i))
                p.setPen(pen(color, 1.9, j == 2))
                if last is not None:
                    p.drawLine(last, point)
                last = point
                overlap = j == 2 and row[2] == row[1]
                p.setBrush(Qt.NoBrush if overlap else QColor(color))
                p.setPen(pen(color if overlap else c.panel, 1.5))
                p.drawEllipse(point, 7 if overlap else 4.5, 7 if overlap else 4.5)

    def overlay(self, p):
        if self.labels:
            # 横向滚动时固定纵轴读数。
            x = self.visibleRegion().boundingRect().left()
            p.fillRect(x, 0, self.margin_left - 9, self.height() - 36, QColor(c.panel))
            p.setFont(QFont('Consolas', 10))
            p.setPen(pen(c.muted))
            for y, text in self.labels:
                p.drawText(x + 4, y, text)
        if 0 <= self.highlight < len(self.positions):
            x = int(self.positions[self.highlight])
            p.setPen(pen(c.muted, 1, True))
            p.drawLine(x, 5, x, self.height() - 38)
            p.setPen(pen(c.fg, 2))
            for pos, i in self.markers:
                if i == self.highlight:
                    p.drawEllipse(pos, 8, 8)

    def hits(self, e):
        hits = {}
        for pos, i in self.markers:
            gap = hypot(pos.x() - e.position().x(), pos.y() - e.position().y())
            if gap < 9 and pos.x() >= self.visibleRegion().boundingRect().left() + self.margin_left - 9:
                hits[i] = min(hits.get(i, 9), gap)
        return sorted(hits, key=hits.get)

    def mouseMoveEvent(self, e):
        hits = self.hits(e)
        if hits:
            QToolTip.showText(
                e.globalPosition().toPoint(), '\n'.join(self.rows[i][3] for i in hits[:4]), self
            )
        else:
            QToolTip.hideText()

    def mousePressEvent(self, e):
        hits = self.hits(e)
        if hits:
            # 重叠记录重复点击轮选，双击沿用当前高亮。
            index = (hits.index(self.highlight) + 1) % len(hits) if self.highlight in hits else 0
            self.highlight = hits[index]
            self.update()
            self.picked.emit(self.highlight)

    def mouseDoubleClickEvent(self, e):
        if self.highlight in self.hits(e):
            self.opened.emit(self.highlight)


class Spread(Canvas):
    """圈速范围、分位带与中位线使用统一的横轴。"""

    def __init__(self):
        super().__init__()
        self.load([])

    def load(self, lines):
        self.lines = list(lines)
        self.setMinimumHeight(max(82, 38 + 30 * len(self.lines)))
        self.invalidate()

    def draw(self, p):
        p.setPen(pen(c.muted))
        valid = [s for _, s in self.lines if s['count']]
        if not self.lines:
            p.drawText(self.rect(), Qt.AlignCenter, '暂无统计圈')
            return
        lo = min((s['best_s'] for s in valid), default=0)
        hi = max((s['slowest_s'] for s in valid), default=0)
        step = (self.height() - 38) / len(self.lines)

        def x(v):
            return int(85 + (self.width() - 134) * ((v - lo) / (hi - lo) if hi > lo else 0.5))

        for i, (title, s) in enumerate(self.lines):
            y = int(7 + step * (i + 0.5))
            color = c.orange if i == 0 else c.cyan
            p.setPen(pen(color))
            p.drawText(2, y + 5, title)
            if not s['count']:
                p.setPen(pen(c.muted))
                p.drawText(85, y + 5, '无统计圈')
                continue
            p.drawLine(x(s['best_s']), y, x(s['slowest_s']), y)
            for v in [s['best_s'], s['slowest_s']]:
                p.drawLine(x(v), y - 4, x(v), y + 4)
            if s['p10_s'] is not None:
                band = QColor(color)
                band.setAlpha(92)
                p.fillRect(x(s['p10_s']), y - 6, x(s['p90_s']) - x(s['p10_s']), 12, band)
            p.setPen(pen(color, 3))
            p.drawLine(x(s['median_s']), y - 8, x(s['median_s']), y + 8)
        p.setPen(pen(c.muted))
        p.setFont(QFont('Consolas', 9))
        if valid:
            p.drawText(53, self.height() - 7, lap(lo))
            if hi != lo:
                p.drawText(self.width() - 81, self.height() - 7, lap(hi))
