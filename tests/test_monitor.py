from copy import deepcopy
import json
import unittest

from rtorrent_pro_mcp.monitor import Monitor, Refused, demo_source, normalize


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.rows = demo_source()()
        self.m = Monitor(lambda: self.rows, demo=True)

    def test_requires_refresh(self):
        with self.assertRaises(Refused):
            self.m.overview()

    def test_summary(self):
        result = self.m.refresh()
        self.assertEqual((result["down_Bps"], result["up_Bps"], result["left_bytes"]), (512, 80, 3172))
        self.assertEqual(result["states"], {"downloading": 1, "waiting": 1, "hash_error": 1})

    def test_demo_transition(self):
        model = Monitor(demo_source(), demo=True)
        model.refresh()
        self.assertFalse(model.changes()["baseline_available"])
        model.refresh()
        self.assertEqual(model.changes()["completed"], 1)
        self.assertEqual(model.changes()["state_changed"], 1)
        self.assertEqual(model.changes()["added"], 0)

    def test_membership(self):
        self.m.refresh()
        self.rows[0][0] = "d" * 40
        self.m.refresh()
        self.assertEqual((self.m.changes()["added"], self.m.changes()["removed"]), (1, 1))

    def test_stable_pages(self):
        token = self.m.refresh()["snapshot"]
        first = self.m.page(token, 0, 1, "all")["items"]
        self.rows.clear()
        rest = self.m.page(token, 1, 50, "all")["items"]
        self.assertEqual(len({r["alias"] for r in first + rest}), 3)
        self.assertNotIn("a" * 40, json.dumps(first + rest))

    def test_filter(self):
        token = self.m.refresh()["snapshot"]
        self.assertEqual(self.m.page(token, 0, 1, "waiting")["matched"], 1)

    def test_old_token(self):
        token = self.m.refresh()["snapshot"]
        self.m.refresh()
        with self.assertRaises(Refused):
            self.m.page(token, 0, 2, "all")

    def test_page_limits(self):
        token = self.m.refresh()["snapshot"]
        for args in [(-1, 1, "all"), (0, 51, "all"), (0, 1, "bad")]:
            with self.assertRaises(Refused):
                self.m.page(token, *args)

    def test_duplicate_rejected(self):
        self.rows.append(deepcopy(self.rows[0]))
        self.rows[-1][0] = self.rows[0][0].upper()
        with self.assertRaises(Refused):
            self.m.refresh()

    def test_input_validation(self):
        for index, value in [(0, "title"), (1, 2), (2, -1), (3, 0.1), (4, True),
                             (5, 8000), (6, -1), (7, 2**63), (8, "1"), (9, None)]:
            row = self.rows[0][:]
            row[index] = value
            with self.subTest(index=index), self.assertRaises(ValueError):
                normalize(row, b"example")

    def test_consistency(self):
        self.rows[0][1] = 1
        with self.assertRaises(Refused):
            self.m.refresh()

    def test_empty(self):
        self.rows.clear()
        self.assertEqual(self.m.refresh()["total"], 0)

    def test_stale_after_error(self):
        first = self.m.refresh()
        self.rows.append(["incomplete"])
        with self.assertRaises(Refused):
            self.m.refresh()
        self.assertTrue(self.m.overview()["last_refresh_failed"])
        self.assertEqual(self.m.overview()["snapshot"], first["snapshot"])
        with self.assertRaises(Refused):
            self.m.budget(5, 1)

    def test_reservations(self):
        self.m.refresh()
        self.assertIsNone(self.m.budget(5, None)["available"])
        self.assertEqual(self.m.budget(5, 0)["available"], 2)
        self.assertEqual(self.m.budget(5, 4)["over_by"], 2)
        with self.assertRaises(Refused):
            self.m.budget(5, -1)

    def test_cooldown(self):
        now = [0]
        m = Monitor(lambda: [], clock=lambda: now[0])
        m.refresh()
        now[0] = 14
        with self.assertRaises(Refused):
            m.refresh()
        now[0] = 15
        self.assertEqual(m.refresh()["total"], 0)

    def test_alias_scope(self):
        self.assertNotEqual(normalize(self.rows[0], b"x")["alias"], normalize(self.rows[0], b"y")["alias"])

    def test_error_redaction(self):
        def bad():
            raise OSError("PRIVATE")
        with self.assertRaises(Refused) as exc:
            Monitor(bad).refresh()
        self.assertNotIn("PRIVATE", str(exc.exception))

    def test_maximum_queue(self):
        rows = [[f"{i:040x}", *self.rows[0][1:]] for i in range(10000)]
        m = Monitor(lambda: rows, demo=True)
        self.assertEqual(m.refresh()["total"], 10000)
        rows.append(self.rows[1])
        with self.assertRaises(Refused):
            m.refresh()
