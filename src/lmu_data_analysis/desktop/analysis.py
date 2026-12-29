"""会话计时、驾驶段、调教对照、诊断与补录。"""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)
from ..comparison import layout_key
from ..local import LOCAL_DRIVER_ID as OWNER
from ..web_service import session_kind
from .archive import pace_rows, scroll
from .driving import choices
from .kit import Table, box, button, car, col, combo, date, fill, label, lap, number
from .plots import Spread, Trend

STATES = {'known': '填写值', 'unknown': '未知', 'not_recorded': '未记录', 'not_applicable': '不适用'}


def comparison_group(row):
    meta = row['metadata']
    model = row['vehicle_model']
    name = model or meta.get('CarName') or row['id']
    return (
        bool(model),
        name.strip().casefold(),
        (meta.get('CarClass') or '').strip().casefold(),
        session_kind(meta) or row['id'],
    )


def value(item):
    v = item['value']
    if isinstance(v, dict):
        v = f'{v["min"]:.2f} ~ {v["max"]:.2f}'
    if v is None:
        return STATES[item['state']]
    return f'{v} {item.get("unit", "")}'.strip()


class Page(QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.row = None
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)

    def add(self, *items):
        for item in items:
            self.layout_box.addWidget(item)

    def load(self, row):
        self.row = row
        self.request(lambda: getattr(self.host.service, self.method)(OWNER, row['id']))

    def request(self, work):
        def done(result):
            self.render(result)
            if self.host.pages[self.host.page] is self:
                self.host.area.setCurrentWidget(self.host.views[self.host.page])

        def failed(message):
            self.row = None
            self.host.error(message + ' · 重新选择页面可重试')
            if self.host.pages[self.host.page] is self:
                self.host.waiting.setText('读取失败，重新选择页面可重试')

        self.host.waiting.setText('正在读取会话…')
        self.host.run(self.method, work, done, failed)


class Timing(Page):
    method = 'timing'

    def __init__(self, host):
        super().__init__(host)
        self.table = Table('圈次|类型|圈时|差值 s|S1|S2|S3|统计范围', 215)
        self.table.choose(self.choose)
        self.current = combo(148)
        self.reference = combo(148)
        self.compare_btn = button('对比两圈', self.compare, 'primary')
        self.table.selected.connect(self.pick)
        self.current.activated.connect(self.sync_pair)
        self.reference.activated.connect(self.sync_pair)
        self.values = [label('—', 'value') for _ in range(4)]
        self.note = label('', 'hint')
        self.note.setWordWrap(True)
        self.add(
            box(
                *[
                    (col(label(title, 'hint'), v), 1)
                    for title, v in zip(['最快圈', '理论最快', '平均圈时', '标准差 s'], self.values)
                ],
                style='bar',
            ),
            col(
                box(label('圈次与分段', 'h'), None, label('★ 最佳成绩   ·   双击分段放大曲线', 'hint')),
                box(
                    label('当前圈', 'orange'),
                    self.current,
                    label('参考圈', 'cyan'),
                    self.reference,
                    self.compare_btn,
                ),
                self.table,
                self.note,
                style='panel',
            ),
        )

    def render(self, data):
        self.rows = data['rows']
        options = choices(self.row)
        options = [(name, item['ordinal']) for (name, _), item in zip(options, self.row['laps'])]
        self.options = options
        fill(self.current, options, self.row['pace']['best_ordinal'])
        fill(self.reference, options)
        stats = data['statistics']
        for w, v in zip(
            self.values,
            [
                lap(stats['best_s']),
                lap(stats['theoretical_s']),
                lap(stats['average_s']),
                number(stats['stddev_s']),
            ],
        ):
            w.setText(v)
        self.note.setText(
            f'{stats["count"]} 个统计圈    ·    中位圈 {lap(stats["median_s"])}    ·    最慢 {lap(stats["slowest_s"])}'
            + '\n'
            + data['scope']
            + '   '
            + data['sector_method']
        )
        self.table.load(
            [
                [
                    r['ordinal'],
                    r['label'],
                    ('★ ' if r['is_best'] else '') + lap(r['lap_time_s']),
                    number(r['delta_best_s'], '+.3f'),
                    *[
                        ('★ ' if best else '') + number(n)
                        for n, best in zip(r['sectors_s'], r['best_sectors'])
                    ],
                    r['exclusion_reason'] or '纳入',
                ]
                for r in self.rows
            ]
        )

        self.sync_pair()

    def pick(self, i):
        ordinal = self.rows[i]['ordinal']
        if ordinal:
            self.current.setCurrentIndex(self.current.findData(ordinal))
            self.sync_pair()

    def sync_pair(self):
        ordinal = self.current.currentData()
        fill(self.reference, [v for v in self.options if v[1] != ordinal], self.reference.currentData())
        self.compare_btn.setEnabled(self.reference.count() > 0)
        for i, r in enumerate(self.rows):
            if ordinal and r['ordinal'] == ordinal and self.table.source_row() != i:
                self.table.select_source(i)
                break

    def compare(self):
        self.host.open_session(
            self.row['id'], self.current.currentData(), reference=self.reference.currentData()
        )

    def choose(self, i, j):
        r = self.rows[i]
        self.table.setToolTip(' · '.join(r['notes'] + [s for s in r['sector_sources'] if s]))
        if r['ordinal']:
            sector = None
            parts = r['sectors_s'][: j - 3]
            if 4 <= j <= 6 and None not in parts:
                sector = sum(parts[:-1]), sum(parts)
            self.host.open_session(self.row['id'], r['ordinal'], sector)


class Pace(Page):
    method = 'pace'

    def __init__(self, host):
        super().__init__(host)
        self.chart, self.spread = Trend(), Spread()
        self.chart.picked.connect(lambda i: self.host.open_session(self.row['id'], self.laps[i]['ordinal']))
        self.stints = Table('驾驶段|起止时间|圈次|统计圈|最快|中位圈|波动 s|末3−首3 s', 122)
        self.stints.choose(self.focus_stint)
        self.note = label('', 'hint')
        self.note.setWordWrap(True)
        self.source, self.a, self.b = combo(180), combo(), combo()
        self.source.activated.connect(self.compare)
        self.a.activated.connect(self.update_ab)
        self.b.activated.connect(self.update_ab)
        self.ab = Table('范围|调教|圈数|最快圈|中位圈|标准差 s|P10|P90', 148)
        self.context = label('', 'hint')
        self.context.setWordWrap(True)
        self.plot = scroll(self.chart)
        self.plot.setMinimumHeight(194)
        self.add(
            col(
                box(label('逐圈节奏', 'h'), None, label('点选圈次进入驾驶曲线', 'hint')),
                self.plot,
                self.note,
                style='panel',
            ),
            col(label('圈速分布与连续驾驶段', 'h'), self.spread, self.stints, style='panel'),
            col(
                label('调教 A/B 对照', 'h'),
                box(label('A'), self.a, label('B'), (self.source, 2), self.b),
                self.ab,
                self.context,
                style='panel',
            ),
        )

    def render(self, p):
        self.first = p
        self.laps = p['laps']
        self.display(self.laps)
        self.spread.load(pace_rows(p))
        self.stints.load(
            [
                [
                    s['number'],
                    lap(s['start_s']) + ' – ' + lap(s['end_s']),
                    ', '.join(map(str, s['lap_ordinals'])),
                    s['statistics']['count'],
                    lap(s['statistics']['best_s']),
                    lap(s['statistics']['median_s']),
                    number(s['statistics']['stddev_s']),
                    number(s['statistics']['last_vs_first_s'], '+.3f'),
                ]
                for s in p['stints']
            ]
        )
        visits = '、'.join(lap(v['start_s']) + '–' + lap(v['end_s']) for v in p['pit_visits'])
        self.note.setText(
            p['stint_reason']
            or f'进站区间 {visits or "未观测到"}   ·   排除 {p["excluded_count"]} 圈   ·   色带为 P10–P90，至少需要 5 圈'
        )
        self.refresh_sources(None)
        fill(self.a, self.scope(p))
        self.compare()

    def refresh_sources(self, selected):
        key = layout_key(self.row['metadata'])
        candidates = [
            (date(r) + ' · ' + car(r), r['id'])
            for r in self.host.items
            if all(key)
            and key == layout_key(r['metadata'])
            and r['id'] != self.row['id']
            and comparison_group(r) == comparison_group(self.row)
            and r['pace']['count']
        ]
        if sum(bool(s['statistics']['count']) for s in self.first['stints']) >= 2:
            candidates.insert(0, ('同会话其他驾驶段', self.row['id']))
        fill(self.source, [('选择参考会话', None)] + candidates, selected)
        if selected and not self.source.currentData():
            self.compare()

    def display(self, rows):
        self.laps = rows
        self.chart.load(
            [
                (
                    f'L{r["ordinal"]}',
                    r['time_s'] if r['eligible'] else None,
                    r['time_s'] if not r['eligible'] else None,
                    f'第 {r["ordinal"]} 圈   {lap(r["time_s"])}   ·   '
                    + ('纳入统计' if r['eligible'] else '排除'),
                )
                for r in rows
            ]
        )

    def focus_stint(self, i, j):
        if j == 4 and (best := self.first['stints'][i]['statistics']['best_ordinal']):
            self.host.open_session(self.row['id'], best)
            return
        n = self.first['stints'][i]['number']

        self.a.setCurrentIndex(self.a.findData(n))
        self.update_ab()

    def scope(self, p):
        return [('整场', 0)] + [(f'第 {s["number"]} 段', s['number']) for s in p['stints']]

    def compare(self):
        sid = self.source.currentData()
        self.second = None
        self.ab.load([])
        fill(self.b, [])
        self.context.setText('读取对照录制…')

        def done(p):
            self.second = p
            fill(self.b, self.scope(p))
            self.update_ab()

        self.host.cancel('compare')
        if not sid:
            fill(self.b, [])
            self.context.setText('仅列出相同布局、车型、组别和会话类型的可用对照。')
            return
        if sid == self.row['id']:
            done(self.first)
        else:
            self.host.run('compare', lambda: self.host.service.pace(OWNER, sid), done, self.context.setText)

    def update_ab(self):
        self.display(
            [
                row
                for row in self.first['laps']
                if not self.a.currentData() or row['stint'] == self.a.currentData()
            ]
        )
        if not self.second:
            return
        if self.source.currentData() == self.row['id'] and (
            not self.a.currentData()
            or not self.b.currentData()
            or self.a.currentData() == self.b.currentData()
        ):
            self.ab.load([])
            self.context.setText('请选择两个不同的驾驶段。')
            return
        rows, notes, stats = [], [], []
        for name, p, w in [('A', self.first, self.a), ('B', self.second, self.b)]:
            scope = p if w.currentIndex() == 0 else p['stints'][w.currentIndex() - 1]
            s = scope['statistics']
            stats.append(s)
            names = ' / '.join(f'{n["name"]} ×{n["count"]}' for n in scope['setups']['names']) or '未知'
            rows.append(
                [
                    name,
                    names,
                    s['count'],
                    lap(s['best_s']),
                    lap(s['median_s']),
                    number(s['stddev_s']),
                    lap(s['p10_s']),
                    lap(s['p90_s']),
                ]
            )
            notes.append(
                name
                + '   '
                + '   ·   '.join(item['label'] + ' ' + value(item['effective']) for item in p['conditions'])
            )

        def diff(k):
            a, b = (s[k] for s in stats)
            return '—' if None in (a, b) else number(a - b, '+.3f')

        rows.append(
            ['A − B', '秒', '—', *[diff(k) for k in ['best_s', 'median_s', 'stddev_s', 'p10_s', 'p90_s']]]
        )
        self.ab.load(rows)
        self.context.setText('\n'.join(notes + ['条件为整场信息。天气、轮胎和样本规模均会影响对照结果。']))


class Inventory(Page):
    method = 'inventory'

    def __init__(self, host):
        super().__init__(host)
        self.query = QLineEdit()
        self.query.setPlaceholderText('搜索通道、事件、单位或分类')
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self.render_rows)
        self.table = Table('通道 / 事件|分类|单位|频率 Hz|行数|范围|缺失|读取说明', 215)
        self.rows = []
        self.note = label('', 'hint')
        self.note.setWordWrap(True)
        self.diagnostics = QPlainTextEdit()
        self.diagnostics.setReadOnly(True)
        self.diagnostics.setMaximumHeight(124)
        self.add(
            col(box(label('遥测通道', 'h'), self.query), self.table, self.note, style='panel'),
            col(label('读取诊断', 'h'), self.diagnostics, style='panel'),
        )
        self.layout_box.setStretch(0, 1)

    def render(self, p):
        self.rows = p['items']
        self.note.setText(
            f'{p["continuous_count"]} 个连续通道  ·  {p["event_count"]} 类事件  ·  ' + p['note']
        )
        self.diagnostics.setPlainText(
            self.row['filename']
            + '\n'
            + '\n'.join(f'{r.get("channel") or "会话"}   {r["message"]}' for r in self.row['diagnostics'])
        )
        self.render_rows()

    def render_rows(self):
        data = []
        for r in self.rows:
            category = ('事件' if r['kind'] == 'event' else '连续') + ' · ' + r['category']
            if self.query.text().casefold() not in f'{r["source_name"]} {r["unit"]} {category}'.casefold():
                continue
            for part in r['components'] or [{}]:
                limits = ' – '.join(number(part.get(k), '.5g') for k in ('min', 'max'))
                suffix = ' ' + part['name'] if len(r['components']) > 1 else ''
                data.append(
                    [
                        r['source_name'] + suffix,
                        category,
                        r['unit'],
                        r['frequency_hz'],
                        r['rows'],
                        limits,
                        part.get('missing_count'),
                        r['note'],
                    ]
                )
        self.table.load(data)


class EditField(QDialog):
    def __init__(self, parent, field, scope):
        super().__init__(parent)
        self.setWindowTitle('练习信息 · ' + scope)
        self.resize(430, 305)
        self.field = field
        self.state = combo()
        self.input = QPlainTextEdit()
        self.choice = combo()
        self.scope = 'lap' if parent.scope.currentData() else 'session'
        self.editor = self.choice if field['kind'] == 'choice' else self.input
        eff = field['effective']
        fill(
            self.state,
            list((v, k) for k, v in STATES.items()) + [('清除本次补录', 'clear')],
            eff['state'] if field['own_override'] else 'known',
        )
        if self.editor == self.choice:
            fill(self.choice, [(v, v) for v in field['choices']], eff['value'])
        elif field['own_override'] and eff['value'] is not None:
            self.input.setPlainText(str(eff['value']))
        self.state.currentIndexChanged.connect(self.changed)
        self.changed()
        actions = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        actions.button(QDialogButtonBox.Save).setText('保存')
        actions.button(QDialogButtonBox.Cancel).setText('放弃')
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        description = label(field['automatic']['reason'], 'hint')
        description.setWordWrap(True)
        QVBoxLayout(self).addWidget(
            col(
                label(field['label'] + '  ' + field['unit'], 'h'),
                description,
                self.state,
                self.editor,
                actions,
            )
        )

    def changed(self):
        self.editor.setEnabled(self.state.currentData() == 'known')

    def accept(self):
        state = self.state.currentData()
        val = None
        if state == 'known':
            val = (
                self.choice.currentText() if self.editor == self.choice else self.input.toPlainText().strip()
            )
            if self.field['kind'] == 'number':
                try:
                    val = float(val)
                except ValueError:
                    QMessageBox.warning(self, '数值错误', '请输入有效数字')
                    return
        self.result_value = None if state == 'clear' else dict(state=state, value=val)
        from ..conditions import validate_changes

        try:
            validate_changes({'changes': {self.field['key']: self.result_value}}, self.scope)
        except ValueError as error:
            QMessageBox.warning(self, '检查输入', str(error))
            return
        super().accept()


class Conditions(Page):
    method = 'conditions'

    def __init__(self, host):
        super().__init__(host)
        self.scope = combo()
        self.scope.activated.connect(self.refresh)
        self.table = Table('类别|字段|源数据|生效值|来源|单位|说明', 290)
        self.table.choose(lambda i, j: self.edit())
        self.note = label('', 'hint')
        self.note.setWordWrap(True)
        self.add(
            col(
                box(label('应用范围', 'h'), self.scope, button('编辑选中字段', self.edit, 'primary')),
                self.table,
                self.note,
                style='panel',
            )
        )

    def load(self, row):
        self.row = row
        fill(self.scope, [('整场会话', None)] + choices(row))
        self.refresh()

    def refresh(self):
        self.table.load([])
        sid, lid = self.row['id'], self.scope.currentData()
        self.host.area.setCurrentWidget(self.host.waiting)
        self.request(lambda: self.host.service.conditions(OWNER, sid, lid))

    def render(self, p):
        self.fields = p['fields']
        self.table.load(
            [
                [
                    f['group'],
                    f['label'],
                    value(f['automatic']),
                    value(f['effective']),
                    '本次补录' if f['own_override'] else '继承整场' if f['inherited_override'] else '自动',
                    f['unit'],
                    f['automatic']['reason'],
                ]
                for f in self.fields
            ],
            [f['key'] for f in self.fields],
        )
        self.note.setText('圈次补录优先于整场补录，源数据始终保留。' + p['setup_note'] + ' '.join(p['notes']))

    def edit(self):
        if 'annotation' in self.host.jobs:
            self.host.message('上一条补录正在保存，请稍候')
            return
        idx = self.table.currentIndex()
        if not idx.isValid():
            self.host.error('请先选择一个字段')
            return
        field = self.fields[self.table.source_row(idx)]
        sid, lid = self.row['id'], self.scope.currentData()
        if lid and not field['varying']:
            self.host.error('固定信息请切换到整场会话后编辑')
            return
        dlg = EditField(self, field, self.scope.currentText())
        if dlg.exec():
            payload = {'changes': {field['key']: dlg.result_value}}

            def saved(result):
                if self.row and self.row['id'] == sid and self.scope.currentData() == lid:
                    self.render(result)
                    self.host.message('已保存练习信息 · ' + field['label'])
                self.host.refresh()
                if self.host.row['id'] == sid:
                    self.host.pace.row = None
                    if self.host.page == 'pace':
                        self.host.go('pace')

            self.host.run(
                'annotation', lambda: self.host.service.update_conditions(OWNER, sid, payload, lid), saved
            )
