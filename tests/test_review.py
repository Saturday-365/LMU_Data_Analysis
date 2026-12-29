"""迁移后的区间算法、缺失数据及历史排序。"""

from pathlib import Path
import json
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from lmu_data_analysis.review import growth_groups, interval_delta, interval_metrics  # noqa: E402


def demo():
    return dict(
        distance_m=[10 * i for i in range(13)],
        time_s=[0.05 * i for i in range(13)],
        channels={
            k: {'values': v}
            for k, v in dict(
                speed=[120, 118, 110, 104, 98, 94, 80, 82, 98, 107, 110, 111, 112],
                brake=[0, 0, 8, 0, 10, 20, 20, 18, 10, 0, 0, 0, 0],
                throttle=[0, 0, 0, 0, 0, 0, 0, 40, 60, 70, 80, 90, 100],
            ).items()
        },
    )


class ReviewTests(unittest.TestCase):
    def test_unknown_layout_stays_separate(self):
        rows = [dict(id=str(i), metadata={'TrackName': 'Test'}) for i in range(2)]
        self.assertEqual([len(group) for group in growth_groups(rows).values()], [1, 1])

    def test_crossings(self):
        m = interval_metrics(demo(), 5, 115)
        self.assertEqual([m[k]['value'] for k in ['brake', 'speed', 'throttle']], [35, 80, 65])
        self.assertEqual(interval_metrics(demo(), 45, 105)['brake']['reason'], '区间起点已在刹车')
        self.assertEqual(interval_metrics(demo(), 5, 43)['brake']['reason'], '未检测到持续动作')
        missing = demo()
        missing['channels']['speed']['values'][5] = None
        self.assertEqual(interval_metrics(missing, 5, 115)['throttle']['reason'], '最低速度点未知')
        duplicate = demo()
        duplicate['distance_m'][5] = 40
        self.assertIn('reason', interval_metrics(duplicate, 0, 115)['brake'])

    def test_delta(self):
        d = dict(distance_m=[0, 10, 20, 30, 40], values=[0, 0.5, None, -0.25, -0.5])
        self.assertIsNone(interval_delta(d, 0, 40))
        self.assertAlmostEqual(interval_delta(d, 5, 10), 0.25)
        self.assertAlmostEqual(interval_delta(d, 30, 35), -0.125)

    def test_sort(self):
        rows = [
            dict(id=str(i), metadata=dict(TrackName='A', TrackLayout='B', RecordingTime=t))
            for i, t in enumerate([None, '2026-09-05T10_00_00Z', '2026-09-04T12_00_00Z'])
        ]
        self.assertEqual([r['id'] for r in growth_groups(rows)[('a', 'b')]], ['2', '1', '0'])

    @unittest.skipUnless(shutil.which('node'), '没有 Node')
    def test_web_equivalence(self):
        code = """import {intervalMetrics} from './web/interval-metrics.js';
          import {readFileSync} from 'node:fs';
          const t=JSON.parse(readFileSync(0,'utf8'));
          console.log(JSON.stringify([[5,115],[45,105],[5,43]].map(([a,b])=>intervalMetrics(t,a,b))))"""
        result = subprocess.check_output(
            ['node', '--input-type=module', '-e', code], cwd=ROOT, input=json.dumps(demo()).encode()
        )
        self.assertEqual(
            json.loads(result), [interval_metrics(demo(), a, b) for a, b in [(5, 115), (45, 105), (5, 43)]]
        )
