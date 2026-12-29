"""个人档案、布局筛选与长期趋势。"""

from PySide6.QtCore import QSignalBlocker, QTimer
from PySide6.QtWidgets import QLineEdit, QScrollArea, QVBoxLayout, QWidget, QSplitter
from .kit import box, button, col, combo, fill, label, lap, number, date, track, car, Table
from .plots import Spread, Trend
from ..review import growth_groups
from ..web_service import recording_date, session_kind, catalog_overview
from ..comparison import layout_key
from ..local import LOCAL_DRIVER_ID as OWNER

KINDS = {'race': '正赛', 'practice': '练习', 'qualify': '排位', 'warmup': '热身'}


def scroll(content):
    w = QScrollArea()
    w.setWidgetResizable(True)
    w.setWidget(content)
    w.setFrameShape(QScrollArea.NoFrame)
    return w


def kind(item):
    name = session_kind(item['metadata'])
    return KINDS.get(name, name or '未知')


def pace_rows(pace):
    return [('整场', pace['statistics'])] + [
        (f'第 {s["number"]} 段', s['statistics']) for s in pace['stints']
    ]


class Home(QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索赛道、车型、日期或文件名')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.track_filter, self.car_filter, self.type_filter = combo(130), combo(130), combo(96)
        self.criteria = [
            (self.track_filter, track, '全部赛道'),
            (self.car_filter, car, '全部车型'),
            (self.type_filter, kind, '全部会话'),
        ]
        for field, _, _ in self.criteria:
            field.activated.connect(self.filter)
        self.reset = button('清除筛选', self.reset_filters)
        self.count = label('', 'hint')
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.read_preview)
        self.current_preview = None
        self.rows = []
        self.layouts = []
        self.recent = Table('录制时间|赛道布局|车型|最快圈', 168)
        self.recent.selected.connect(self.preview)
        self.recent.choose(self.open_record)
        self.open_btn = button('打开会话   →', self.open, 'primary')
        self.timing_btn = button('圈速总览', lambda: host.open_session(self.selected, page='lap'))
        self.head = label('', 'h')
        self.detail = label('', 'hint')
        self.head.setWordWrap(True)
        self.detail.setWordWrap(True)
        self.speed = label('', 'value')
        self.spread = Spread()
        self.info = label('', 'hint')
        self.info.setWordWrap(True)
        self.values = [label('0', 'value') for _ in range(4)]
        totals = box(
            *[
                (col(label(k, 'hint'), v, gap=3), 1)
                for k, v in zip(['赛道布局', '录制会话', '完整圈', '统计圈'], self.values)
            ],
            button('导出全部圈速 CSV', host.export),
            style='bar',
            pad=16,
        )
        self.split = QSplitter()
        self.split.addWidget(
            col(
                box(label('最近录制', 'h'), self.count, self.search),
                box((self.track_filter, 3), (self.car_filter, 3), (self.type_filter, 2), self.reset),
                (self.recent, 1),
                style='panel',
            )
        )
        self.split.addWidget(
            col(
                box(label('会话预览', 'h'), None, self.timing_btn, self.open_btn),
                self.head,
                self.detail,
                self.speed,
                (scroll(self.spread), 1),
                self.info,
                style='panel',
            )
        )
        self.split.setSizes([750, 400])
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(9)
        self.split.setMinimumHeight(315)
        self.layout_picker, self.bucket = combo(), combo()
        self.groups = Table('会话|组别|品牌|录制|完整圈|统计圈|最快圈|中位圈|标准差 s', 135)
        self.groups.choose(self.group_clicked)
        self.layout_picker.activated.connect(self.jump)
        self.bucket.activated.connect(self.show_groups)
        self.main = col(
            totals,
            (self.split, 3),
            col(
                box(label('按赛道查看成绩', 'h'), (self.layout_picker, 2), (self.bucket, 1)),
                self.groups,
                label('跟随上方筛选。双击成绩打开最快圈，分组信息不完整时只统计圈数。', 'hint'),
                style='panel',
            ),
            gap=12,
        )
        self.empty = col(
            None,
            box(None, label('建立个人圈速档案', 'title'), None),
            box(None, label('拖入 LMU 录制的 .duckdb 文件，或选择启动时扫描的目录。', 'hint'), None),
            box(
                None,
                button('选择遥测文件', host.files, 'primary'),
                button('设置目录', lambda: host.go('settings')),
                None,
            ),
            box(None, label('单个文件 ≤ 256 MiB   ·   至少 60 秒   ·   至少 1 个完整圈', 'hint'), None),
            None,
            style='panel',
            gap=18,
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.main)
        root.addWidget(self.empty)
        self.selected = None
        self.main.hide()
        self.empty.hide()

    def load(self, overview):
        self.main.setVisible(bool(self.host.items))
        self.empty.setVisible(not self.host.items)
        for key, w in zip(['layouts', 'sessions', 'complete_laps', 'pace_laps'], self.values):
            w.setText(str(overview['totals'][key]))
        self.overview = overview
        for field, fn, title in self.criteria:
            fill(
                field,
                [(title, None)] + [(v, v) for v in sorted(set(map(fn, self.host.items)))],
                field.currentData(),
            )
        self.filter()

    def reset_filters(self, focus=None):
        for w, _, _ in self.criteria:
            w.setCurrentIndex(0)
        with QSignalBlocker(self.search):
            self.search.clear()
        if focus:
            self.selected = focus
        self.filter()

    def jump(self):
        selected = self.layout_picker.currentData()
        i = next((i for i, r in enumerate(self.rows) if r['id'] == selected), None)
        if i is not None:
            self.preview(i)
        self.change_layout()

    def change_layout(self):
        fill(
            self.bucket,
            [
                ('全部时长', None),
                ('正赛 · <20 分钟', 'short'),
                ('正赛 · 20–40 分钟', 'medium'),
                ('正赛 · 40–60 分钟', 'long'),
                ('正赛 · ≥60 分钟', 'endurance'),
            ],
            self.bucket.currentData(),
        )
        self.show_groups()

    def show_groups(self):
        if not self.layouts:
            self.groups.load([])
            self.records = []
            return
        layout = self.layouts[self.layout_picker.currentIndex()]
        bucket = self.bucket.currentData()
        self.records = layout['race_durations'].get(bucket, []) if bucket else layout['groups']
        self.groups.load(
            [
                [
                    KINDS.get(g['kind'], g['kind']),
                    g['class'],
                    g['brand'],
                    g['sessions'],
                    g['complete_laps'],
                    g['pace_laps'],
                    lap(g['pace']['best_s']),
                    lap(g['pace']['median_s']),
                    number(g['pace']['stddev_s']),
                ]
                for g in self.records
            ]
        )

    def group_clicked(self, i, j):
        g = self.records[i]
        self.host.open_session(g['best_session'] or g['session_id'], g['best_ordinal'])

    def filter(self):
        word = self.search.text().casefold().strip()
        self.rows = sorted(
            (
                r
                for r in self.host.items
                if all(not w.currentData() or w.currentData() == fn(r) for w, fn, _ in self.criteria)
                and word in ' '.join([track(r), date(r), car(r), r['filename'], kind(r)]).casefold()
            ),
            key=lambda r: recording_date(r).timestamp() if recording_date(r) else -float('inf'),
            reverse=True,
        )
        self.count.setText(f'{len(self.rows)} 场')
        self.recent.load(
            [[date(r), track(r), car(r), lap(r['pace']['best_s'])] for r in self.rows],
            [r['id'] for r in self.rows],
        )
        self.preview_timer.stop()
        self.host.cancel('preview')
        self.host.cancel('groups')
        self.layouts = []
        self.show_groups()
        fill(self.layout_picker, [])
        self.open_btn.setEnabled(bool(self.rows))
        self.timing_btn.setEnabled(bool(self.rows))
        if not self.rows:
            self.selected = None
            self.current_preview = None
            self.head.setText('没有匹配的录制')
            for item in (self.detail, self.speed, self.info):
                item.clear()
            self.spread.load([])
            return
        if len(self.rows) == len(self.host.items):
            self.apply_layouts(self.overview)
        else:
            scope = [self.host.catalog_rows[r['id']] for r in self.rows]
            self.host.run('groups', lambda: catalog_overview(scope)['overview'], self.apply_layouts)
        self.preview(next((i for i, r in enumerate(self.rows) if r['id'] == self.selected), 0))

    def apply_layouts(self, overview):
        self.layouts = overview['layouts']
        fill(self.layout_picker, [(track(r), r['session_id']) for r in self.layouts])
        self.align_layout()
        self.change_layout()

    def align_layout(self):
        if not self.current_preview:
            return
        key = layout_key(self.current_preview['metadata'])
        for i, r in enumerate(self.layouts):
            if (all(key) and key == layout_key(r['metadata'])) or self.selected == r['session_id']:
                self.layout_picker.setCurrentIndex(i)
                self.show_groups()
                break

    def preview(self, i):
        row = self.rows[i]
        if self.recent.source_row() != i:
            self.recent.select_source(i, max(0, self.recent.currentIndex().column()))
        self.selected = row['id']
        self.current_preview = row
        self.align_layout()
        self.head.setText(track(row))
        self.detail.setText(f'{date(row)}   ·   {kind(row)}\n{car(row)}')
        self.speed.setText(lap(row['pace']['best_s']))
        self.info.setText('正在读取驾驶段…')
        self.spread.load([])
        self.host.cancel('preview')
        self.preview_timer.stop()
        if self.recent.hasFocus():
            self.preview_timer.start(75)
        else:
            self.read_preview()

    def read_preview(self):
        row = self.current_preview
        if not row or self.host.closed:
            return

        def ready(p):
            self.spread.load(pace_rows(p))
            self.info.setText(
                f'{len(p["stints"])} 个驾驶段   ·   {p["statistics"]["count"]} 个统计圈   ·   色带 P10–P90，竖线为中位圈'
            )

        self.host.run(
            'preview', lambda: self.host.service.pace_preview(OWNER, row['id']), ready, self.info.setText
        )

    def open_record(self, i, column):
        # 双击和键盘激活以实际源记录为准，避免沿用上一次预览。
        if self.selected != self.rows[i]['id']:
            self.preview(i)
        self.open()

    def open(self):
        if self.selected:
            self.host.open_session(self.selected)


class History(QWidget):
    def __init__(self, host, growth):
        super().__init__()
        self.host, self.growth = host, growth
        self.layout_picker = combo(135)
        self.layout_picker.activated.connect(self.change)
        self.filters = [combo(106) for _ in range(3)]
        for item in self.filters:
            item.activated.connect(self.refresh)
        self.chart = Trend()
        self.chart.picked.connect(self.select_point)
        self.chart.opened.connect(lambda i: self.open(self.dated[i]))
        self.best = button('个人最佳', lambda: self.open(self.fastest))
        self.summary = label('', 'hint')
        self.summary.setWordWrap(True)
        self.second = '最快 5 圈平均' if growth else '中位圈'
        self.table = Table('录制时间|车型|会话|统计圈|最快圈|' + self.second + '|标准差 s', 150)
        self.table.choose(lambda i, j: self.open(self.rows[i]))
        self.table.selected.connect(self.select_row)
        self.axis = combo(114)
        fill(self.axis, [('等距录制', False), ('实际时间', True)])
        self.axis.activated.connect(self.refresh)
        self.metric = combo(142)
        fill(
            self.metric,
            [
                (self.second, 'top5_mean_s' if growth else 'median_s'),
                ('历次个人最佳', 'record'),
                ('近 3 场平均', 'mean'),
            ],
        )
        self.metric.activated.connect(self.refresh)
        self.legend = label('', 'cyan')
        self.plot = scroll(self.chart)
        self.plot.horizontalScrollBar().valueChanged.connect(lambda _: self.chart.update())
        self.plot.setMinimumHeight(180)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.toolbar = box(
            (box(label('赛道布局'), self.layout_picker), 3),
            (box(*self.filters, self.best), 5),
            style='bar',
            pad=10,
        )
        root.addWidget(self.toolbar)
        root.addWidget(
            col(
                box(
                    label('进步曲线' if growth else '历史趋势', 'h'),
                    None,
                    label('━  最快圈', 'orange'),
                    self.legend,
                    self.metric,
                    self.axis,
                ),
                self.plot,
                self.summary,
                style='panel',
            ),
            3,
        )
        root.addWidget(
            col(
                box(label('录制明细', 'h'), None, label('单击联动图表，双击打开圈次', 'hint')),
                self.table,
                style='panel',
            ),
            2,
        )

    def load(self):
        groups = growth_groups(self.host.items)
        self.groups = list(groups.values())
        fill(
            self.layout_picker,
            [
                (track(rows[0]) + (' · ' + date(rows[0]) if not all(key) else ''), str(key))
                for key, rows in groups.items()
            ],
            self.layout_picker.currentData(),
        )
        self.change()

    def change(self):
        self.members = self.groups[self.layout_picker.currentIndex()] if self.groups else []
        self.dimensions = [
            car if self.growth else lambda r: r['vehicle_brand'] or '品牌未知',
            lambda r: r['metadata'].get('CarClass') or '组别未知',
            kind,
        ]
        for w, fn, title in zip(
            self.filters, self.dimensions, ['全部车型' if self.growth else '全部品牌', '全部组别', '全部会话']
        ):
            fill(w, [(title, None)] + [(s, s) for s in sorted(set(map(fn, self.members)))], w.currentData())
        self.refresh()

    def refresh(self):
        rows = [
            r
            for r in self.members
            if all(
                not w.currentData() or w.currentData() == fn(r)
                for w, fn in zip(self.filters, self.dimensions)
            )
        ]
        key = 'top5_mean_s' if self.growth else 'median_s'
        self.rows = rows
        self.dated_rows = [i for i, r in enumerate(rows) if recording_date(r)]
        self.dated_index = {i: j for j, i in enumerate(self.dated_rows)}
        self.dated = [rows[i] for i in self.dated_rows]
        self.fastest = min(
            (r for r in rows if r['pace']['best_s'] is not None),
            key=lambda r: r['pace']['best_s'],
            default=None,
        )
        self.best.setEnabled(bool(self.fastest))
        self.best.setText('个人最佳  ' + (lap(self.fastest['pace']['best_s']) if self.fastest else '—'))
        mode = self.metric.currentData()
        points = []
        history = []
        personal = None
        self.legend.setText('┄')
        for r in self.dated:
            fastest = r['pace']['best_s']
            history.append(fastest)
            if fastest is not None:
                personal = min(personal, fastest) if personal is not None else fastest
            extra = r['pace'][key]
            if mode == 'mean':
                extra = sum(history[-3:]) / 3 if len(history) >= 3 and None not in history[-3:] else None
            if mode == 'record':
                extra = personal if fastest is not None else None
            points.append(
                (
                    date(r),
                    fastest,
                    extra,
                    f'{date(r)}  {car(r)}\n最快 {lap(fastest)}  {self.metric.currentText()} {lap(extra)}',
                    recording_date(r).timestamp(),
                )
            )
        self.chart.load(points, self.axis.currentData())
        self.plot.horizontalScrollBar().setValue(0)
        self.table.load(
            [
                [
                    date(r),
                    car(r),
                    kind(r),
                    r['pace']['count'],
                    lap(r['pace']['best_s']),
                    lap(r['pace'][key]),
                    number(r['pace']['stddev_s']),
                ]
                for r in rows
            ],
            [r['id'] for r in rows],
        )
        self.select_row(self.table.source_row())
        self.summary.setText(
            f'{len(rows)} 场  ·  {sum(r["pace"]["count"] for r in rows)} 个统计圈  ·  {self.axis.currentText()}，无时间仅列明细。缺值断线。'
            + (
                {'mean': '连续 3 场最快圈均值，任一场缺失则留空。', 'record': '截至该场的最快统计圈。'}.get(
                    mode, '不足 5 圈不计算平均。' if self.growth else ''
                )
            )
        )

    def select_point(self, i):
        if i < len(self.dated):
            self.table.select_source(self.dated_rows[i])
            self.select_row(self.dated_rows[i])

    def select_row(self, i):
        self.chart.highlight = self.dated_index.get(i, -1)
        self.chart.update()
        if self.chart.highlight >= 0 and self.chart.positions:
            self.plot.ensureVisible(int(self.chart.positions[self.chart.highlight]), 20, 55, 5)

    def open(self, row):
        if row:
            self.host.open_session(row['id'], row['pace']['best_ordinal'])
