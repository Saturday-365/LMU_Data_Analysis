"""单圈选择、跨会话对比和区间库。"""

from bisect import bisect_left
import sqlite3
from functools import lru_cache
from PySide6.QtGui import QShortcut, QKeySequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QLineEdit,
    QMenu,
    QMessageBox,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..comparison import DistanceClock, layout_key
from ..local import LOCAL_DRIVER_ID as OWNER
from ..review import interval_delta, interval_metrics
from ..web_service import public_session
from .kit import box, button, col, combo, fill, label, lap, number, car, date, Table
from .plots import Curves, Track, CHANNELS, geometry


def choices(row):
    return [(f'第 {r["ordinal"]} 圈   {r["display_time"]}', r['id']) for r in row['laps']]


def has_distance(data):
    return data['delta'].get('comparable', True) and all(t['distance_available'] for t in data['traces'])


def best(row, ordinal=None):
    target = ordinal or row['pace']['best_ordinal']
    return next((r['id'] for r in row['laps'] if r['ordinal'] == target), None)


class Driving(QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.session = self.data = None
        self.history = {}
        self.retain = None
        self.read_pair = lru_cache(maxsize=3)(self._read_pair)
        self.escape = QShortcut(QKeySequence('Esc'), self)
        self.escape.setContext(Qt.WidgetWithChildrenShortcut)
        self.escape.activated.connect(self.cancel)
        self.pending_sector = None
        self.current, self.ref_session, self.ref = combo(164), combo(114), combo(164)
        self.back = button('‹', lambda: self.step(-1))
        self.next = button('›', lambda: self.step(1))
        self.back.setAccessibleName('上一圈')
        self.next.setAccessibleName('下一圈')
        self.pb = button('最佳', self.personal_best)
        self.pb.setToolTip('同布局会话最佳圈中选择最快的一圈，排除当前圈，包含其他车型')
        self.clear = button('关闭对比', self.clear_ref)
        self.current.activated.connect(self.reload)
        self.ref.activated.connect(self.reload)
        self.ref_session.activated.connect(self.choose_reference)
        self.ref_session.setObjectName('referenceDate')
        self.toolbar = box(
            (box(label('当前', 'orange'), self.back, self.current, self.next, gap=4), 3),
            (box(label('参考', 'cyan'), (self.ref_session, 4), (self.ref, 3), self.pb, self.clear, gap=5), 6),
            style='bar',
            pad=8,
            gap=5,
        )
        self.distance = button('距离', lambda: self.switch_axis('distance_m'))
        self.time = button('时间', lambda: self.switch_axis('time_s'))
        self.pin = button('固定', self.toggle_pin)
        self.mark = button('标记区间', self.mark_mode)
        for btn in (self.distance, self.time, self.pin, self.mark):
            btn.setCheckable(True)
        self.readout = label('移动游标', 'hint')
        self.curves, self.map = Curves(), Track()
        self.curves.moved.connect(self.move_cursor)
        self.map.moved.connect(self.move_cursor)
        self.curves.pinned.connect(self.toggle_pin)
        self.curves.cancel.connect(self.cancel)
        self.curves.selected.connect(self.select_range)
        self.status = label('', 'hint')
        self.status.setWordWrap(True)
        self.channel_menu = QMenu(self)
        for key, (name, _) in CHANNELS.items():
            action = self.channel_menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(True)
            action.triggered.connect(lambda checked, k=key: self.channel(k, checked))
        menu = button('通道')
        menu.setMenu(self.channel_menu)
        for title, h in [('紧凑', 52), ('标准', 68), ('展开', 106)]:
            self.channel_menu.addAction(title, lambda h=h: self.height_for(h))
        self.row_height = 68
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.curves)
        self.follow = QCheckBox('跟随')
        self.follow.toggled.connect(self.set_follow)
        self.layer_menu = QMenu(self)
        self.layer_btn = button('图层')
        self.layer_btn.setMenu(self.layer_menu)
        self.map_note = label('', 'hint')
        self.map_note.setWordWrap(True)
        self.map_box = col(
            box(label('走线', 'h'), None, self.follow, self.layer_btn, button('复位', self.fit)),
            (self.map, 1),
            self.map_note,
            style='panel',
            pad=10,
        )
        self.right = QSplitter(Qt.Vertical)
        self.right.addWidget(self.map_box)
        self.interval = self.interval_panel()
        self.right.addWidget(self.interval)
        self.right_scroll = QScrollArea()
        self.right_scroll.setWidgetResizable(True)
        self.right_scroll.setWidget(self.right)
        self.right_scroll.setMinimumWidth(336)
        self.right_scroll.setFrameShape(QScrollArea.NoFrame)
        self.is_compact = False
        self.split = QSplitter()
        self.split.setHandleWidth(8)
        self.split.setChildrenCollapsible(False)
        self.right.setChildrenCollapsible(False)
        self.split.addWidget(col((self.scroll, 1), self.status, style='panel', pad=10))
        self.split.addWidget(self.right_scroll)
        self.split.setSizes([750, 370])
        self.split.setStretchFactor(0, 2)
        self.split.setStretchFactor(1, 1)
        self.reset_btn = button('全圈', self.curves.reset)
        controls = box(
            self.distance,
            self.time,
            menu,
            self.pin,
            self.reset_btn,
            self.mark,
            button('圈况', self.conditions),
            button('布局', self.restore_layout),
            None,
            self.readout,
            gap=5,
        )
        self.body = col(controls, (self.split, 1))
        self.notice = label('正在读取圈次…', 'hint')
        self.notice.setWordWrap(True)
        self.retry = button('重试', self.reload)
        self.loading = col(None, box(None, self.notice, self.retry, None), None)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.toolbar)
        root.addWidget(self.body, 1)
        root.addWidget(self.loading, 1)
        self.body.hide()
        self.interval.hide()

    def compact(self, enabled):
        from PySide6.QtWidgets import QBoxLayout

        self.toolbar.layout().setDirection(
            QBoxLayout.TopToBottom if self.host.width() < 1020 else QBoxLayout.LeftToRight
        )
        self.is_compact = enabled
        self.map_box.setMinimumHeight(224 if enabled else 240)
        self.interval.setMinimumHeight(372)
        self.right.setMinimumHeight(625 if not self.interval.isHidden() else 224)
        if enabled:
            self.split.setSizes([max(365, self.host.width() - 478), 352])

    def height_for(self, h):
        self.row_height = h
        self.curves.setMinimumHeight(len(self.curves.series.keys() - self.curves.hidden) * h + 26)
        self.curves.invalidate()

    def channel(self, key, shown):
        (self.curves.hidden.discard if shown else self.curves.hidden.add)(key)
        if not self.curves.series.keys() - self.curves.hidden:
            self.curves.hidden.discard(key)
            self.channel_menu.actions()[list(CHANNELS).index(key)].setChecked(True)
        self.height_for(self.row_height)

    def restore_layout(self):
        self.split.setSizes([700, 365])
        self.right.setSizes([350, 310])
        self.height_for(68)
        self.fit()

    def fit(self):
        self.follow.setChecked(False)
        self.map.fit()

    def set_follow(self, checked):
        self.map.follow = checked
        if checked:
            self.map.move_to(self.curves.cursor)

    def remember(self):
        if self.session and self.data:
            self.history[self.session['id']] = (
                self.current.currentData(),
                self.ref_session.currentData(),
                self.ref.currentData(),
                self.curves.axis,
                self.curves.lo,
                self.curves.hi,
                self.curves.cursor,
                self.curves.bounds,
                self.presets.currentData(),
                self.curves.fixed,
            )

    def set_session(self, row, ordinal=None, sector=None, reference=None):
        self.remember()
        self.retain = None
        self.data = None
        self.session = row
        self.pending_sector = sector
        sid = row['id']
        self.layout_key = layout_key(row['metadata'])
        self.restoring = state = self.history.get(sid)
        if reference:
            self.restoring = state = None
        if ordinal and state and state[0] != best(row, ordinal):
            self.restoring = None
        fill(self.current, choices(row), best(row, ordinal) if ordinal or not state else state[0])
        self.reference_options(state[1] if state else sid)
        self.axis = state[3] if state else 'distance_m'
        self.choose_reference(
            restore=best(row, reference) if reference else state[2] if state else None, automatic=False
        )

    def reference_options(self, selected):
        sid = self.session['id']
        others = [
            r
            for r in self.host.items
            if all(self.layout_key) and r['id'] != sid and layout_key(r['metadata']) == self.layout_key
        ]
        others.sort(key=lambda r: r['pace']['best_s'] or float('inf'))
        fill(
            self.ref_session,
            [('本次会话', sid)]
            + [(f'{date(r)} · {car(r)} · {lap(r["pace"]["best_s"])}', r['id']) for r in others],
            selected,
        )

    def busy(self, message='正在读取圈次…', failed=False):
        self.body.hide()
        self.loading.show()
        self.retry.setVisible(failed)
        self.notice.setText(message)
        self.data = None

    def personal_best(self):
        sid = self.session['id']
        available = {self.ref_session.itemData(i) for i in range(self.ref_session.count())}
        candidates = [
            (r['pace']['best_s'], r['id'])
            for r in self.host.items
            if r['pace']['best_s'] is not None
            and r['id'] in available
            and (sid != r['id'] or best(self.session) != self.current.currentData())
        ]
        if not candidates:
            self.host.message('没有其他可用的同布局会话最佳圈')
            return
        _, target = min(candidates)
        self.ref_session.setCurrentIndex(self.ref_session.findData(target))
        self.choose_reference(restore=best(self.session) if target == sid else None)

    def keep_interval(self):
        if self.data and self.curves.axis == 'distance_m' and self.curves.bounds and not self.curves.mark:
            self.retain = (self.curves.bounds, self.presets.currentData(), self.name.text())

    def choose_reference(self, *_, restore=None, automatic=True):
        self.keep_interval()
        self.host.cancel('trace')
        self.busy()
        self.ref.setEnabled(False)
        self.current.setEnabled(False)
        self.back.setEnabled(False)
        self.next.setEnabled(False)
        self.clear.setEnabled(False)
        sid = self.ref_session.currentData()

        def ready(row):
            self.current.setEnabled(True)
            self.ref.setEnabled(True)
            selected = best(row) if automatic and sid != self.session['id'] else restore
            fill(self.ref, [('不叠加', None)] + choices(row), selected)
            self.reload()

        if sid == self.session['id']:
            self.host.cancel('reference')
            ready(self.session)
        else:
            self.host.run(
                'reference',
                lambda: public_session(self.host.repo.get_session(OWNER, sid), True),
                ready,
                lambda msg: self.busy(msg, True),
            )

    def clear_ref(self):
        self.ref_session.setCurrentIndex(0)
        self.choose_reference()

    def step(self, n):
        if 0 <= self.current.currentIndex() + n < self.current.count():
            self.current.setCurrentIndex(self.current.currentIndex() + n)
            self.reload()

    def reload(self, *_):
        if not self.ref.isEnabled():
            self.choose_reference()
            return
        sid, lid = self.session['id'], self.current.currentData()
        rs, rl = self.ref_session.currentData(), self.ref.currentData()
        if rl == lid and sid == rs:
            self.ref.setCurrentIndex(0)
            rl = None
        for i in range(1, self.ref.count()):
            self.ref.model().item(i).setEnabled(rs != sid or self.ref.itemData(i) != lid)
        for w in [self.current, self.ref, self.ref_session]:
            w.setToolTip(w.currentText())
        self.back.setEnabled(self.current.currentIndex() > 0)
        self.next.setEnabled(self.current.currentIndex() + 1 < self.current.count())
        self.clear.setEnabled(bool(rl))
        self.keep_interval()
        self.busy()
        axis, key = self.axis, self.layout_key

        def read():
            data, mode = self.read_pair(sid, lid, rs if rl else None, rl, axis)
            # 区间可写，每次重新读取，不把界面编辑写进曲线缓存。
            presets = self.host.repo.list_intervals(OWNER, key) if all(key) else []
            return dict(data, presets=presets), mode

        self.host.run('trace', read, self.display, lambda msg: self.busy(msg, True))

    def _read_pair(self, sid, lid, rs, rl, axis):
        svc = self.host.service
        data = (
            svc.comparison(OWNER, sid, lid, rs, rl)
            if rl
            else dict(traces=[svc.trace(OWNER, sid, lid)], delta={})
        )
        mode = axis if has_distance(data) else 'time_s'
        data['reference'] = svc.track_reference(OWNER, sid)
        data['geo'] = geometry(data['traces'], data['delta'], mode)
        return data, mode

    def conditions(self):
        from .analysis import value

        snapshot = self.data
        ids = [(self.session['id'], self.current.currentData())]
        if self.ref.currentData():
            ids.append((self.ref_session.currentData(), self.ref.currentData()))

        def inspect():
            return [self.host.service.conditions(OWNER, sid, lid) for sid, lid in ids]

        def show(rows):
            if snapshot is not self.data or self.host.page != 'trace':
                return
            lines = []
            for title, row in zip(('当前圈', '参考圈'), rows):
                lines.append(title)
                for field in row['fields']:
                    if field['key'] in ('ambient', 'track_temp', 'fuel', 'tyres', 'setup_name'):
                        reading = field['effective']
                        origin = '（补录）' if reading['source'] == 'user' else ''
                        lines.append(f'{field["label"]}    {value(reading)}{origin}')
                lines.append('')
            dialog = QMessageBox(self)
            dialog.setWindowTitle('选中圈次的练习条件')
            dialog.setTextFormat(Qt.PlainText)
            dialog.setText('\n'.join(lines))
            dialog.exec()

        self.host.run('lap-context', inspect, show)

    def switch_axis(self, axis):
        self.axis = axis
        self.reload()

    def display(self, result):
        self.data, self.axis = result
        self.loading.hide()
        self.body.show()
        traces, delta, reference = (self.data[k] for k in ('traces', 'delta', 'reference'))
        self.curves.load(self.data['geo'], self.axis)
        if not self.curves.series.keys() - self.curves.hidden:
            self.curves.hidden.discard('speed')
            self.channel_menu.actions()[list(CHANNELS).index('speed')].setChecked(True)
        self.height_for(self.row_height)
        self.map.disabled = set()
        self.layer_menu.clear()
        for layer in reference['layers']:
            kind = layer['kind']
            a = self.layer_menu.addAction(
                {
                    'centerline': '中心线',
                    'left_boundary': '左边界',
                    'right_boundary': '右边界',
                    'kerb': '路肩',
                    'pit_lane': '维修区',
                }[kind]
            )
            a.setCheckable(True)
            a.setChecked(True)
            a.triggered.connect(lambda checked, k=kind: self.layer(k, checked))
        self.layer_btn.setEnabled(bool(reference['layers']) and traces[0]['trajectory']['available'])
        self.map.load(traces, self.axis, reference)
        issues = [t['trajectory']['reason'] for t in traces if not t['trajectory']['available']]
        self.map_note.setText(
            ' · '.join(dict.fromkeys(issues))
            or reference['reason']
            or f'参照 · {reference["source"]} · {reference["license"]}'
        )
        self.map_note.setToolTip('\n'.join(t['trajectory'].get('reason', '') for t in traces))
        dist = self.axis == 'distance_m'
        self.distance.setEnabled(has_distance(self.data))
        self.distance.setChecked(dist)
        self.time.setChecked(not dist)
        self.mark.setChecked(False)
        self.metrics.load([])
        self.a.setValue(0)
        self.b.setValue(0)
        self.mark.setEnabled(bool(delta.get('values')) and dist)
        self.mark.setToolTip(
            '拖动曲线框选区间，Esc 取消' if self.mark.isEnabled() else '需要双圈与可靠的共同距离范围'
        )
        self.interval.hide()
        self.compact(self.is_compact)
        self.pin.setText('固定')
        self.curves.setCursor(Qt.ArrowCursor)
        self.pin.setChecked(False)
        self.map.fixed = False
        self.follow.setChecked(False)
        self.readout.setText('移动游标')
        note = (
            '当前 − 参考 · 正值落后，负值领先' if self.mark.isEnabled() else '转向为百分比 · 官方有效性未知'
        )
        if not self.distance.isEnabled():
            note = delta.get('reason', '距离数据不完整。') + ' 已使用圈内时间'
        if self.ref.currentData() and self.ref_session.currentIndex() > 0:
            note = '参考 · ' + self.ref_session.currentText().rsplit(' · ', 1)[0] + '\n' + note
        self.status.setText(note + '    ' + (delta.get('reason', '') if dist else '时间轴不显示累计差'))
        self.update_presets()
        state, self.restoring = self.restoring, None
        if state and state[3] == self.axis:
            self.curves.view(state[4], state[5] - state[4])
            if state[7] and self.mark.isEnabled():
                self.update_presets(state[8])
                self.select_range(*state[7], zoom=False)
            if state[6] is not None:
                self.move_cursor(state[6])
                if state[9]:
                    self.toggle_pin()
        retained, self.retain = self.retain, None
        if retained and not state and self.mark.isEnabled():
            bounds, key, name = retained
            self.update_presets(key)
            self.name.setText(name)
            self.select_range(*bounds)
        if self.pending_sector:
            start, end = self.pending_sector
            self.pending_sector = None
            if dist:
                trace = traces[0]
                times, ds = trace['time_s'], trace['distance_m']
                valid = [d for d in ds[bisect_left(times, start) : bisect_left(times, end)] if d is not None]
                if not valid:
                    return
                start, end = valid[0], valid[-1]
            self.curves.view(start, end - start)

    def layer(self, key, checked):
        (self.map.disabled.discard if checked else self.map.disabled.add)(key)
        self.map.load(self.data['traces'], self.axis, self.data['reference'], preserve=True)

    def move_cursor(self, x):
        self.curves.cursor = x
        self.curves.update()
        self.map.move_to(x)
        unit = 'm' if self.axis == 'distance_m' else 's'
        self.readout.setText(f'{x:.2f} {unit}')

    def toggle_pin(self):
        if self.curves.cursor is None:
            self.move_cursor((self.curves.lo + self.curves.hi) / 2)
        self.curves.fixed = self.map.fixed = not self.curves.fixed
        self.pin.setChecked(self.curves.fixed)
        self.pin.setText('解锁' if self.curves.fixed else '固定')

    def cancel(self):
        if not self.data:
            return
        self.curves.start = None
        if self.curves.mark:
            self.curves.bounds = None
            self.curves.update()
        self.mark.setChecked(False)
        self.mark_mode()
        if self.curves.fixed:
            self.toggle_pin()

    def mark_mode(self):
        self.curves.mark = self.mark.isChecked()
        self.interval.setVisible(self.curves.mark or self.curves.bounds is not None)
        self.compact(self.is_compact)
        if self.curves.mark:
            self.curves.bounds = None
            self.curves.update()
            self.right.setSizes([300, 310])
            self.readout.setText('拖选 · Esc 退出')
            self.presets.setCurrentIndex(0)
            self.name.clear()
            self.del_btn.setEnabled(False)
            self.metrics.load([])
            self.summary.setText('刹车 ≥5% · 回油 ≥20% · 持续 0.15 s')
        elif self.curves.cursor is not None:
            self.move_cursor(self.curves.cursor)
        else:
            self.readout.setText('移动游标')
        self.curves.setCursor(Qt.CrossCursor if self.curves.mark else Qt.ArrowCursor)

    def interval_panel(self):
        self.presets, self.name = combo(68), QLineEdit()
        self.name.setMaxLength(80)
        self.name.setPlaceholderText('区间名')
        self.presets.activated.connect(self.use_preset)
        self.a, self.b = QDoubleSpinBox(), QDoubleSpinBox()
        for title, spin in [('起点', self.a), ('终点', self.b)]:
            spin.setAccessibleName(title)
            spin.setRange(0, 1000000)
            spin.setDecimals(3)
            spin.setSuffix(' m')
            spin.setButtonSymbols(QDoubleSpinBox.NoButtons)
            spin.setFixedWidth(101)
        self.metrics = Table('指标|当前|参考|差值', 182)
        self.presets.setMinimumWidth(96)
        self.metrics.verticalHeader().setDefaultSectionSize(26)
        self.metrics.horizontalHeader().setMinimumSectionSize(52)
        self.save_btn = button('保存', self.save)
        self.del_btn = button('删除', self.delete, 'danger')
        self.summary = label('刹车 ≥5% · 回油 ≥20% · 持续 0.15 s', 'hint')
        self.summary.setWordWrap(True)
        return col(
            box(label('区间复盘', 'h'), None, button('清除', self.clear_interval)),
            box(self.presets, self.name, self.save_btn, self.del_btn, gap=4),
            box(
                self.a,
                self.b,
                button('查看', lambda: self.select_range(self.a.value(), self.b.value())),
                gap=5,
            ),
            (self.metrics, 1),
            self.summary,
            style='panel',
            pad=9,
            gap=4,
        )

    def clear_interval(self):
        self.curves.bounds = None
        self.cancel()
        self.interval.hide()
        self.metrics.load([])
        self.curves.reset()

    def update_presets(self, key=None):
        fill(self.presets, [('新区间', None)] + [(p['name'], p['id']) for p in self.data['presets']], key)
        self.name.setText(self.presets.currentText() if self.presets.currentData() else '')
        self.save_btn.setEnabled(all(self.layout_key))
        self.del_btn.setEnabled(bool(self.presets.currentData()))

    def use_preset(self):
        key = self.presets.currentData()
        self.update_presets(key)
        if key:
            row = next(p for p in self.data['presets'] if p['id'] == key)
            self.select_range(row['start_m'], row['end_m'])

    def select_range(self, a, b, zoom=True):
        delta = self.data['delta']
        if not delta.get('distance_m') or not delta['distance_m'][0] <= a < b <= delta['distance_m'][-1]:
            self.interval.show()
            self.compact(self.is_compact)
            self.summary.setText('起终点须在两圈共同覆盖范围内')
            self.curves.update()
            self.curves.bounds = None
            self.metrics.load([])
            return
        self.curves.bounds = (a, b)
        self.mark.setChecked(False)
        self.mark_mode()
        self.a.setValue(a)
        self.b.setValue(b)
        if zoom:
            self.curves.view(a, b - a)
        texts, reasons = [], []
        for title, t in zip(('当前', '参考'), self.data['traces']):
            m = interval_metrics(t, a, b)
            clock = DistanceClock(t)
            left, right = clock.at(a), clock.at(b)
            elapsed = (
                right - left
                if None not in (left, right) and not any(a < x < b for x in clock.breaks())
                else None
            )
            texts.append(
                [
                    elapsed,
                    m['brake'].get('value'),
                    m['speed'].get('value'),
                    m['speed'].get('distance'),
                    m['throttle'].get('value'),
                ]
            )
            reasons.extend(title + ' · ' + p['reason'] for p in m.values() if 'reason' in p)
        rows = []
        for i, (title, x, y) in enumerate(zip(['用时 s', '刹车 m', '最低 km/h', '位置 m', '回油 m'], *texts)):
            diff = None if None in (x, y) else x - y
            rows.append(
                [
                    title,
                    number(x, '.1f' if i else '.3f'),
                    number(y, '.1f' if i else '.3f'),
                    number(diff, '+.1f' if i else '+.3f'),
                ]
            )
        self.metrics.load(rows)
        self.summary.setText(
            '区间 Δ  '
            + number(interval_delta(delta, a, b), '+.3f')
            + ' s   ·   '
            + ('缺失原因 ⓘ' if reasons else '动作持续 ≥ 0.15 s')
        )
        self.summary.setToolTip('\n'.join(reasons) or '刹车 ≥ 5%，最低速度点后回油 ≥ 20%')

    def save(self):
        name = self.name.text().strip()
        if not name or not self.curves.bounds or self.curves.mark:
            self.summary.setText('请输入名称并先查看有效区间')
            return
        if any(abs(x - y) > 0.00051 for x, y in zip(self.curves.bounds, [self.a.value(), self.b.value()])):
            self.summary.setText('边界有变化，请先点击查看')
            return
        key = self.presets.currentData()
        a, b = self.curves.bounds
        try:
            saved = self.host.repo.save_interval(
                OWNER, self.layout_key, dict(name=name, start_m=a, end_m=b), key
            )
            self.data['presets'] = self.host.repo.list_intervals(OWNER, self.layout_key)
            self.update_presets(saved['id'])
            self.summary.setText('已保存到本布局 · ' + name)
        except (sqlite3.Error, LookupError, ValueError) as err:
            self.host.error(str(err))

    def delete(self):
        key = self.presets.currentData()
        if not key:
            return
        confirm = QMessageBox(QMessageBox.Warning, '删除区间', '', QMessageBox.Yes | QMessageBox.No, self)
        confirm.setTextFormat(Qt.PlainText)
        confirm.setText('删除本布局的「' + self.presets.currentText() + '」？')
        confirm.button(QMessageBox.Yes).setText('删除')
        confirm.button(QMessageBox.No).setText('取消')
        confirm.setDefaultButton(QMessageBox.No)
        answer = confirm.exec()
        confirm.deleteLater()
        if answer == QMessageBox.Yes:
            try:
                self.host.repo.delete_interval(OWNER, self.layout_key, key)
                self.data['presets'] = self.host.repo.list_intervals(OWNER, self.layout_key)
                self.update_presets()
                self.clear_interval()
            except (sqlite3.Error, LookupError) as err:
                self.host.error(str(err))
