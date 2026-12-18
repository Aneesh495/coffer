"""Verify that Coffer's mock benchmark cannot lose worker errors."""

from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

from bench.load_tester import LoadTester


class LoadTesterReportTest(unittest.TestCase):
    def test_even_sample_reports_midpoint_median_and_nearest_rank_p75(self):
        tester = LoadTester(use_mock=True)
        tester.latencies_us = [70, 10, 110, 20]
        out = StringIO()
        with redirect_stdout(out):
            tester.print_report(total_ops=4, concurrency=2, duration_sec=1.0)
        report = out.getvalue()
        self.assertRegex(report, r"p50 \(Median\) +: +45 us")
        self.assertRegex(report, r"p75 +: +70 us")
        self.assertRegex(report, r"p99 +: +110 us")

    def test_empty_samples_report_zero_latency(self):
        tester = LoadTester(use_mock=True)
        out = StringIO()
        with redirect_stdout(out):
            tester.print_report(total_ops=0, concurrency=2, duration_sec=1.0)
        self.assertRegex(out.getvalue(), r"p50 \(Median\) +: +0 us")

    def test_unexpected_worker_error_prevents_report(self):
        tester = LoadTester(use_mock=True)
        out = StringIO()
        with patch.object(tester, "_execute_single_transfer", side_effect=RuntimeError("worker failed")):
            with redirect_stdout(out), self.assertRaisesRegex(RuntimeError, "worker failed"):
                tester.run(total_requests=2, concurrency=2)
        self.assertNotIn("LOAD TEST REPORT", out.getvalue())

    def test_successful_mock_workers_still_report_completed_work(self):
        tester = LoadTester(use_mock=True)
        out = StringIO()
        with redirect_stdout(out):
            tester.run(total_requests=3, concurrency=2)
        self.assertEqual(tester.success_count, 3)
        self.assertEqual(tester.failure_count, 0)
        self.assertIn("Successful Clearances   : 3 (100.00%)", out.getvalue())


if __name__ == "__main__":
    unittest.main()
