import unittest
from datetime import datetime

from climate import alerts, schedule

RULES = {"humidity": {"on": True, "low": 50, "high": 80}, "temp": {"on": False, "low": 15, "high": 28}}


def step(value, state, now=0):
    state, events = alerts.evaluate({"humidity": value, "temp": 99}, RULES, state, now)
    return state, [(e["kind"], e["side"]) for e in events]


class Alerts(unittest.TestCase):
    def test_tells_once_then_recovers(self):
        state, events = step(60, {})
        self.assertEqual(events, [])
        state, events = step(81, state, 10)
        self.assertEqual(events, [("outside", "high")])
        state, events = step(85, state, 20)
        self.assertEqual(events, [])
        state, events = step(79.5, state, 30)  # inside, but not clearly
        self.assertEqual(events, [])
        state, events = step(78, state, 40)
        self.assertEqual(events, [("recovered", "ok")])

    def test_limits_themselves_are_safe(self):
        self.assertEqual(step(50, {})[1], [])
        self.assertEqual(step(80, {})[1], [])

    def test_jumping_from_high_to_low_is_news(self):
        state, _ = step(90, {})
        self.assertEqual(step(40, state)[1], [("outside", "low")])

    def test_reminds_daily(self):
        state, _ = step(90, {}, 0)
        self.assertEqual(step(90, state, 86399)[1], [])
        self.assertEqual(step(90, state, 86400)[1], [("still", "high")])

    def test_disabled_metric_is_ignored(self):
        self.assertNotIn("temp", step(60, {})[0])

    def test_narrow_range_can_recover(self):
        rules = {"temp": {"on": True, "low": 20, "high": 20.4}}
        state, _ = alerts.evaluate({"temp": 21}, rules, {}, 0)
        self.assertEqual(alerts.evaluate({"temp": 20.2}, rules, state, 1)[1][0]["kind"], "recovered")


class Schedule(unittest.TestCase):
    NOW = datetime(2026, 12, 23, 10, 30)  # a Wednesday

    def slot(self, kind, hour=8, now=NOW):
        return schedule.latest_slot(kind, hour, now)

    def test_slots(self):
        self.assertEqual(self.slot("daily"), datetime(2026, 12, 23, 8))
        self.assertEqual(self.slot("daily", 11), datetime(2026, 12, 22, 11))
        self.assertEqual(self.slot("weekly"), datetime(2026, 12, 21, 8))
        self.assertEqual(self.slot("monthly"), datetime(2026, 12, 1, 8))

    def test_slots_before_the_first_one_of_the_period(self):
        self.assertEqual(self.slot("weekly", 8, datetime(2026, 12, 21, 7)), datetime(2026, 12, 14, 8))
        self.assertEqual(self.slot("monthly", 8, datetime(2027, 1, 1, 7)), datetime(2026, 12, 1, 8))

    def test_month_covers_the_whole_month(self):
        start, end = schedule.period("monthly", datetime(2026, 3, 1, 8))
        self.assertEqual(datetime.fromtimestamp(start), datetime(2026, 2, 1, 8))
        self.assertEqual(datetime.fromtimestamp(end), datetime(2026, 3, 1, 8))

    def test_due_once_and_late(self):
        on = {"daily": True, "weekly": False, "monthly": False, "hour": 8}
        due = schedule.due(on, {"daily": "2026-12-20"}, self.NOW)
        self.assertEqual(due, [("daily", datetime(2026, 12, 23, 8))])  # one, not three
        self.assertEqual(schedule.due(on, {"daily": "2026-12-23"}, self.NOW), [])
