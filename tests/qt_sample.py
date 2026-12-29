"""生成用于桌面验收的虚构赛道，不使用车手文件。"""

from pathlib import Path
import duckdb


def recording(path, day=1):
    # 六圈具有不同长度与节奏，保留开头和末尾残圈。
    starts = [5]
    for duration in [79.8, 79.1, 78.4, 78.8, 78.2, 79.5]:
        starts.append(round(starts[-1] + duration - day * 0.2, 1))
    with duckdb.connect(str(path)) as c:
        c.execute('create table metadata(key varchar,value varchar)')
        c.executemany(
            'insert into metadata values (?,?)',
            [
                ('Version', '1'),
                ('TrackName', 'Port Azure'),
                ('TrackLayout', 'Grand Prix'),
                ('SessionType', 'Practice'),
                ('CarName', 'GT3 / 07'),
                ('CarClass', 'GT3'),
                ('RecordingTime', f'2026-09-{day:02d}T06_30_00Z'),
            ],
        )
        c.execute('create table eventsList(eventName varchar,unit varchar)')
        sectors = [(s + i, v) for s in starts for i, v in [(0, 1), (24, 2), (51, 0)]]
        for name, unit, rows in [
            ('Lap', '', [(0, 0)] + [(s, i + 1) for i, s in enumerate(starts)]),
            ('Lap Time', 's', [(0, 0)] + [(e, e - s) for s, e in zip(starts, starts[1:])]),
            ('In Pits', '', [(0, 1), (2, 0)]),
            ('Current Sector', '', sectors[:-2]),
            ('Current Sector1', 's', [(s + 24, 24) for s in starts[:-1]]),
            ('Current Sector2', 's', [(s + 51, 51) for s in starts[:-1]]),
            (
                'Gear',
                '',
                [(0, 1)]
                + [
                    (s + i, v)
                    for s in starts[:-1]
                    for i, v in enumerate(
                        [6, 5, 3, 2, 3, 4, 5, 6, 6, 4, 3, 4, 5, 6, 5, 4, 3, 2, 3, 4, 5, 6] * 3
                    )
                ],
            ),
        ]:
            c.execute('insert into eventsList values (?,?)', [name, unit])
            c.execute(f'create table "{name}"(ts double,value double)')
            c.executemany(f'insert into "{name}" values (?,?)', rows)
        c.execute('create table channelsList(channelName varchar,frequency integer,unit varchar)')
        phase = (
            'case '
            + ' '.join(
                f'when t<{e} then ({j}+(t-{s})/{e - s})' for j, (s, e) in enumerate(zip(starts, starts[1:]))
            )
            + f' else 6+(t-{starts[-1]})/78 end'
        )
        c.execute(f"""create temp table waves as select i,t,p, a, sin(a*5+.07*n)+.42*cos(2*a) z,
                     sin(a*5+.07*n+1.2) b,n from
                     (select *, 2*pi()*(p-floor(p)) a, floor(p) n from
                     (select i,t,{phase} p from (select i,i/100.0 t from range({int((starts[-1] + 3) * 100)}) r(i))))""")
        for name, rate, unit, expr in [
            ('GPS Time', 100, 's', 't'),
            ('Ground Speed', 100, 'km/h', '178+68*z+12*cos(a*9)'),
            ('Throttle Pos', 50, '%', 'least(100,greatest(0,62+86*b+42*z))'),
            ('Brake Pos', 50, '%', 'greatest(0,-80*b-12+6*cos(a*24))'),
            ('Steering Pos', 100, '%', '24*sin(7*a)+13*sin(13*a+n*.14)'),
            ('Lap Dist', 10, 'm', '(a+.042*sin(5*a+.05*n)-.042*sin(.05*n))*600'),
            ('GPS Latitude', 10, 'deg', '43+.0027*sin(a)+.0012*sin(3*a)+.0004*cos(6*a)+n*.00001'),
            ('GPS Longitude', 10, 'deg', '7+.0062*cos(a)+.0013*sin(2*a)+.0007*cos(5*a)'),
        ]:
            c.execute('insert into channelsList values (?,?,?)', [name, rate, unit])
            c.execute(
                f'create table "{name}" as select ({expr})::double as value from waves where i%{100 // rate}=0 order by i'
            )


if __name__ == '__main__':
    folder = Path('outputs/qt-review/input')
    folder.mkdir(parents=True, exist_ok=True)
    for day in [1, 3, 6, 8, 10]:
        path = folder / f'Azure-{day:02d}.duckdb'
        if not path.exists():
            recording(path, day)
