from __future__ import annotations

import unittest
from datetime import datetime

from ai_trade_company.scheduler import next_run_at, parse_times, run_forever


class TestScheduler(unittest.TestCase):
    def test_parse_times(self):
        self.assertEqual(parse_times("20:30, 08:30"), [(8, 30), (20, 30)])
        self.assertEqual(parse_times("09:00,09:00"), [(9, 0)])
        with self.assertRaises(ValueError):
            parse_times("")
        with self.assertRaises(ValueError):
            parse_times("25:00")
        with self.assertRaises(ValueError):
            parse_times("0830")

    def test_next_run_at(self):
        times = parse_times("08:30,20:30")
        now = datetime(2026, 12, 25, 9, 0)
        self.assertEqual(next_run_at(times, now), datetime(2026, 12, 25, 20, 30))

        late = datetime(2026, 12, 25, 21, 0)
        self.assertEqual(next_run_at(times, late), datetime(2026, 12, 26, 8, 30))

        exact = datetime(2026, 12, 25, 8, 30)
        self.assertEqual(next_run_at(times, exact), datetime(2026, 12, 25, 20, 30))

    def test_run_forever_respects_schedule(self):
        times = parse_times("08:30,20:30")
        state = {"now": datetime(2026, 12, 25, 8, 0)}
        sleeps = []
        calls = []

        def fake_sleep(seconds):
            sleeps.append(seconds)
            from datetime import timedelta
            state["now"] = state["now"] + timedelta(seconds=seconds)

        def callback():
            calls.append(state["now"])

        run_forever(callback, times, now_fn=lambda: state["now"], sleep_fn=fake_sleep,
                    max_iterations=2)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], datetime(2026, 12, 25, 8, 30))
        self.assertEqual(calls[1], datetime(2026, 12, 25, 20, 30))
        self.assertEqual(sleeps, [1800.0, 12 * 3600.0])


if __name__ == "__main__":
    unittest.main()
