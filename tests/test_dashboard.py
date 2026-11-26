import unittest
from datetime import datetime, timedelta

from llmdev import dashboard, dashboard_web


def card(id, arm, step, **kw):
    return dict({"id": id, "arm": arm, "pair": "M", "step": step, "topic": "t"}, **kw)


class ParseTests(unittest.TestCase):
    def test_thermal(self):
        self.assertEqual(dashboard.parse_thermal("com.apple.system.thermalpressurelevel 2\n"), 2)
        self.assertIsNone(dashboard.parse_thermal(""))

    def test_power(self):
        ac = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t100%; charged;"
        bat = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t41%; discharging;"
        self.assertEqual(dashboard.parse_power(ac), {"source": "ac", "percent": 100})
        self.assertEqual(dashboard.parse_power(bat), {"source": "battery", "percent": 41})
        self.assertEqual(dashboard.parse_power("")["source"], "?")

    def test_jobs(self):
        ps = ("  101 01:02:03 python3 bin/study\n"
              "  102    05:00 /opt/homebrew/bin/aider --model x\n"
              "  103    00:01 grep bin/study\n"
              "  104    00:01 /bin/zsh\n")
        jobs = dashboard.parse_jobs(ps)
        self.assertEqual([j["what"] for j in jobs], ["study", "aider"])
        self.assertEqual(jobs[0]["elapsed"], "01:02:03")


class MachineTests(unittest.TestCase):
    def test_warnings(self):
        class P:
            def __init__(self, out):
                self.stdout, self.returncode = out, 0

        def run(cmd, **kw):
            if cmd[0] == "notifyutil":
                return P("x 0")
            if cmd[0] == "pmset":
                return P("Now drawing from 'Battery Power'\n -B\t30%;")
            return P("")

        class Usage:
            free = 20e9

        m = dashboard.machine("/nowhere", run=run, disk=lambda p: Usage(),
                              sample=lambda r: {}, models=lambda root, sd: [])
        self.assertEqual(m["disk_free_gb"], 20)
        self.assertEqual(len(m["warnings"]), 2)
        self.assertIn("batteria", m["warnings"][0])


class FlowTests(unittest.TestCase):
    def test_positions_d(self):
        self.assertEqual(dashboard.card_position(card("1", "D", "todo"), None, False), (0, "waiting"))
        self.assertEqual(dashboard.card_position(card("1", "D", "working"), None, False), (1, "waiting"))
        self.assertEqual(dashboard.card_position(card("1", "D", "working"), 10, False), (1, "running"))
        self.assertEqual(dashboard.card_position(card("1", "D", "working"), 900, False), (2, "waiting"))
        self.assertEqual(dashboard.card_position(card("1", "D", "committed"), 900, False), (3, "waiting"))
        self.assertEqual(dashboard.card_position(card("1", "D", "measured"), None, False), (4, "done"))

    def test_positions_s(self):
        self.assertEqual(dashboard.card_position(card("1", "S", "working"), 900, False), (1, "waiting"))
        self.assertEqual(dashboard.card_position(card("1", "S", "working"), 10, False), (1, "running"))
        self.assertEqual(dashboard.card_position(card("1", "S", "spec"), 10, True), (2, "running"))
        self.assertEqual(dashboard.card_position(card("1", "S", "runs"), 10, True), (3, "running"))
        self.assertEqual(dashboard.card_position(card("1", "S", "runs"), 900, True), (4, "waiting"))

    def test_todo_follows_the_active_card(self):
        st = {"cards": [card("080", "D", "measured", measures={"cloud_eq": 1}),
                        card("081", "S", "todo"), card("082", "S", "todo")]}
        f = dashboard.experiment_flow(st)
        kinds = [(t["kind"], t["card"]) for t in f["todo"]]
        self.assertEqual(kinds, [("start", "081"), ("minutes", "080")])
        self.assertEqual(f["todo"][0]["step"], "todo")
        self.assertEqual(f["progress"], "1 di 3 card misurate")
        self.assertEqual([s["state"] for s in f["cards"][2]["steps"]], ["todo"] * 6)

    def test_session_not_open_asks_andrew_to_open_it(self):
        st = {"cards": [card("080", "D", "working", started="x")]}
        f = dashboard.experiment_flow(st, session_age=lambda c: None)
        self.assertEqual(f["todo"][0]["kind"], "session")
        f = dashboard.experiment_flow(st, session_age=lambda c: 900)
        self.assertEqual(f["todo"][0]["kind"], "commit")
        f = dashboard.experiment_flow(st, session_age=lambda c: 5)
        self.assertEqual(f["todo"], [])

    def test_minutes_not_asked_twice(self):
        st = {"cards": [card("080", "D", "measured", andrew_min="5")]}
        self.assertEqual(dashboard.experiment_flow(st)["todo"], [])


class NumbersTests(unittest.TestCase):
    def test_week_and_arms(self):
        now = datetime(2026, 11, 12, 12)
        recs = [{"started": now - timedelta(days=1), "seconds": 600, "passed": True},
                {"started": now - timedelta(days=2), "seconds": 1200, "passed": False},
                {"started": now - timedelta(days=9), "seconds": 60, "passed": True}]
        st = {"cards": [card("080", "D", "measured", measures={"cloud_eq": 100, "supervisor_min": 10}),
                        card("081", "S", "measured", measures={"cloud_eq": 40, "supervisor_min": 20}),
                        card("082", "S", "todo")]}
        n = dashboard.numbers(recs, st, 5, now)
        self.assertEqual(n["week"], {"runs": 2, "green": 1, "red": 1, "mac_min": 30, "red_min": 20})
        self.assertEqual(n["before"]["runs"], 1)
        self.assertEqual(n["per_arm"]["S"], {"cards": 1, "cloud_eq": 40, "supervisor_min": 20})


class ActionTests(unittest.TestCase):
    def test_closed_list(self):
        self.assertEqual(dashboard_web.action_command("start", {"card": "081", "step": "todo"}, "/lab"),
                         ["/lab/bin/experiment", "next", "--expect", "081:todo"])
        self.assertEqual(dashboard_web.action_command(
            "commit", {"card": "080", "step": "working", "sha": "ABC1234"}, "/lab"),
            ["/lab/bin/experiment", "approve", "080", "abc1234", "--expect", "080:working"])
        self.assertEqual(dashboard_web.action_command("minutes", {"card": "080", "value": "7"}, "/lab"),
                         ["/lab/bin/experiment", "set", "080", "andrew_min=7"])
        self.assertEqual(dashboard_web.action_command("stop_model", {"name": "qwen38-mlx"}, "/lab"),
                         ["/lab/bin/llm", "stop", "qwen38-mlx"])
        for action, args in (("rm", {}), ("start", {}), ("start", {"card": "080", "step": "x"}),
                             ("start", {"card": "080", "step": "committed"}),
                             ("measure", {"card": "080", "step": "todo"}),
                             ("commit", {"card": "080", "step": "todo", "sha": "abc1234"}),
                             ("commit", {"card": "080", "step": "working", "sha": "HEAD"}),
                             ("minutes", {"card": "080; rm", "value": "7"}),
                             ("minutes", {"card": "080", "value": "x"}),
                             ("stop_model", {"name": "a b"})):
            with self.assertRaises(ValueError):
                dashboard_web.action_command(action, args, "/lab")

    def test_local_host(self):
        self.assertTrue(dashboard_web.local_host("127.0.0.1:8765", 8765))
        self.assertTrue(dashboard_web.local_host("localhost:8765", 8765))
        self.assertFalse(dashboard_web.local_host("evil.example:8765", 8765))

    def test_watch_notifies_each_item_once(self):
        sent = []
        todo = [{"kind": "start", "card": "080", "text": "Avvia"},
                {"kind": "plan", "text": "P1"}]
        dashboard_web.watch(lambda: todo, set(), notify_fn=lambda t, x: sent.append(x),
                            sleep=lambda s: None, rounds=3)
        self.assertEqual(sent, ["Avvia"])

    def test_jobs_one_at_a_time(self):
        class Proc:
            def poll(self):
                return None

        import tempfile
        with tempfile.TemporaryDirectory() as d:
            j = dashboard_web.Jobs(d, popen=lambda *a, **k: Proc())
            j.start("start", ["x"])
            self.assertTrue(j.info()["running"])
            with self.assertRaises(ValueError):
                j.start("measure", ["y"])


if __name__ == "__main__":
    unittest.main()
