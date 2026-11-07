import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("review", Path(__file__).with_name("review_callbacks.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class IntervalTests(unittest.TestCase):
    def test_sweep_excludes_straddling_and_merges_same_timestamp_events(self):
        actual = m.overlap([(0, 5), (5, 10), (2, 8), (-1, 1), (9, 11)], 0, 10)
        self.assertEqual(actual["peak"], 2)
        self.assertEqual(actual["mean_over_envelope"], 1.6)
        self.assertEqual(actual["overlap_share_of_envelope"], .6)

    def test_missing_cpu_interval_is_not_imputed(self):
        samples = [{"monotonic_ns": 5, "units": {"u": {"cgroup_files": {"cpu.stat": "usage_usec 50\n", "memory.current": "100"}}}}]
        row = m.resource_cohort(samples, 0, 10)[0]
        self.assertIsNone(row["cpu_average_cores"])
        self.assertIsNone(row["cpu_coverage_seconds"])
        self.assertEqual(row["memory_current_max_bytes"], 100)


if __name__ == "__main__":
    unittest.main()
