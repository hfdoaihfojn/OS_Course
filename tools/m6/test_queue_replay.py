import unittest

from queue_replay import replay


class QueueReplayTest(unittest.TestCase):
    def test_backlog_and_waits_include_only_dispatched_frames(self):
        rows = [(0, 1, "QUEUED", 1), (1, 2, "QUEUED", 2), (2, 3, "QUEUED", 3),
                (5, 4, "DISPATCH", 3), (6, 5, "QUEUED", 4)]
        fifo = replay(rows, None)
        latest = replay(rows, 1)
        self.assertEqual((fifo["pending"], fifo["dispatched"], fifo["peak"], fifo["mean_ms"]), (3, 1, 3, .000005))
        self.assertEqual((latest["pending"], latest["dropped"], latest["p95_ms"]), (1, 2, .000003))
        replay(rows, 1, verify=True)
        with self.assertRaisesRegex(ValueError, "dispatch differs"):
            replay(rows, 2, verify=True)

    def test_idle_opportunity_is_lost_and_ties_follow_sequence(self):
        events = [(0, 1, "DISPATCH", 9), (0, 2, "QUEUED", 1), (1, 3, "DISPATCH", 1)]
        self.assertIsNone(replay(events[:2], 1)["p95_ms"])
        self.assertEqual(replay(events, 1)["mean_ms"], .000001)
        arrival_first = [(0, 1, "QUEUED", 1), (0, 2, "DISPATCH", 1)]
        self.assertEqual(replay(arrival_first, None)["mean_ms"], 0)

    def test_verify_drop_new_reproduces_archive_and_rejects_changed_admission(self):
        events = [(0, 1, "QUEUED", 1), (1, 2, "DROPPED_NEW", 2), (3, 3, "DISPATCH", 1)]
        self.assertEqual(replay(events, 1, True, verify=True)["dropped"], 1)
        with self.assertRaisesRegex(ValueError, "admission differs"):
            replay(events, 2, True, verify=True)
