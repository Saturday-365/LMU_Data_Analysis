"""复盘指标与成长排序。和网页端使用同样的边界、缺口与持续动作规则。"""

from bisect import bisect_left
from collections import defaultdict
from math import isfinite

from .comparison import layout_key
from .web_service import recording_date


def growth_groups(items):
    groups = defaultdict(list)
    for item in items:
        key = layout_key(item['metadata'])
        # 布局缺失时无法确认两次录制是否可比，按会话隔离。
        groups[key if all(key) else (key[0], '', item['id'])].append(item)

    def stamp(item):
        date = recording_date(item)
        return date.timestamp() if date else None

    def order(group):
        key, members = group
        return (
            not all(key),
            -max((stamp(m) for m in members if stamp(m) is not None), default=-float('inf')),
            key,
        )

    return {
        key: sorted(rows, key=lambda row: (stamp(row) is None, stamp(row), row['id']))
        for key, rows in sorted(groups.items(), key=order)
    }


def samples(trace, channel, start, end):
    xs, ts = trace['distance_m'], trace['time_s']
    ys = trace['channels'].get(channel, {}).get('values')
    if not xs or not ys or not start < end:
        return []
    first = next((i for i, x in enumerate(xs) if x is not None and x >= start), None)
    if first is None:
        return []
    last = next((i for i in range(first, len(xs)) if xs[i] is not None and xs[i] >= end), None)
    lower = first if xs[first] == start else first - 1
    if lower < 0 or last is None:
        return []
    rows = []
    for i in range(lower, last + 1):
        row = xs[i], ts[i], ys[i]
        if any(v is None or not isfinite(v) for v in row):
            return []
        if rows and (row[0] <= rows[-1][0] or row[1] <= rows[-1][1]):
            return []
        rows.append(row)

    def boundary(a, b, x):
        fraction = (x - a[0]) / (b[0] - a[0])
        return x, a[1] + (b[1] - a[1]) * fraction, a[2] + (b[2] - a[2]) * fraction

    if rows[0][0] < start:
        rows[0] = boundary(rows[0], rows[1], start)
    if rows[-1][0] > end:
        rows[-1] = boundary(rows[-2], rows[-1], end)
    return rows


def crossing(rows, threshold, above):
    if not rows:
        return {'reason': '区间内缺少连续数据'}
    start = None
    for a, b in zip(rows, rows[1:]):
        if b[2] < threshold:
            start = None
            continue
        if a[2] < threshold:
            ratio = (threshold - a[2]) / (b[2] - a[2])
            x = a[0] + ratio * (b[0] - a[0])
            start = a[1] + ratio * (b[1] - a[1])
        if start is not None and b[1] - start + 1e-9 >= 0.15:
            return {'distance': x, 'value': x}
    return {'reason': above if rows[0][2] >= threshold else '未检测到持续动作'}


def interval_metrics(trace, start, end):
    brake = crossing(samples(trace, 'brake', start, end), 5, '区间起点已在刹车')
    speeds = samples(trace, 'speed', start, end)
    if not speeds:
        return dict(
            brake=brake, speed={'reason': '区间内缺少连续数据'}, throttle={'reason': '最低速度点未知'}
        )
    x, t, v = min(speeds, key=lambda s: s[2])
    throttle = (
        crossing(samples(trace, 'throttle', x, end), 20, '最低速度点已回油')
        if x < end
        else {'reason': '最低速度点在区间终点'}
    )
    return dict(brake=brake, speed=dict(distance=x, time=t, value=v), throttle=throttle)


def interval_delta(delta, start, end):
    xs, ys = delta['distance_m'], delta['values']
    if not xs or not xs[0] <= start < end <= xs[-1]:
        return None

    def at(x):
        i = bisect_left(xs, x)
        if xs[i] == x:
            return ys[i]
        if ys[i - 1] is not None and ys[i] is not None:
            return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1])

    first, last = at(start), at(end)
    if first is None or last is None or None in ys[bisect_left(xs, start) : bisect_left(xs, end)]:
        return None
    return last - first
