"""bin/experiment: the boundary cases reviewed before the delegation run restarts.

No process is started: the module's `sh` and `profile` are replaced by fakes.
"""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_experiment(exp_dir):
    os.environ["EXP_DIR"] = exp_dir
    loader = SourceFileLoader("experiment", os.path.join(LAB, "bin", "experiment"))
    mod = module_from_spec(spec_from_loader("experiment", loader))
    loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.e = load_experiment(self.tmp.name)
        with redirect_stdout(io.StringIO()):
            self.e.main(["init"])

    def tearDown(self):
        os.environ.pop("EXP_DIR", None)
        self.tmp.cleanup()

    def state_bytes(self):
        return open(self.e.STATE, "rb").read()


class StaleTests(Base):
    def test_wrong_card_or_step_changes_nothing(self):
        before = self.state_bytes()
        for expect in ("081:todo", "080:working", ""):
            with self.assertRaises(SystemExit) as cm, redirect_stdout(io.StringIO()):
                self.e.main(["next", "--expect", expect] if expect else ["next"])
            self.assertEqual(cm.exception.code, 3)
        self.assertEqual(self.state_bytes(), before)

    def test_approve_refused_when_card_not_waiting(self):
        before = self.state_bytes()
        with self.assertRaises(SystemExit) as cm, redirect_stdout(io.StringIO()):
            self.e.main(["approve", "080", "abc1234", "--expect", "080:todo"])
        self.assertEqual(cm.exception.code, 3)
        self.assertEqual(self.state_bytes(), before)

    def test_set_only_facts(self):
        with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()):
            self.e.main(["set", "080", "step=measured"])
        with redirect_stdout(io.StringIO()):
            self.e.main(["set", "080", "andrew_min=6"])
        self.assertEqual(json.load(open(self.e.STATE))["cards"][0]["andrew_min"], "6")


class WorkerTests(Base):
    def fake_rows(self, out, rows):
        os.makedirs(out)
        with open(os.path.join(out, "results.jsonl"), "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def row(self, rep, ok, meta="ok"):
        return {"card": "081", "passed": ok, "suite_ok": True, "seconds": 600, "meta": meta,
                "thermal_start": "0", "thermal_end": "1", "patch": f"p{rep}.patch", "repeat": rep}

    def card(self):
        return {"id": "081", "base": "b" * 40, "step": "spec"}

    def test_failed_study_takes_nothing_from_other_runs(self):
        # a previous run of the same card left a green result in worker/081-1
        self.fake_rows(os.path.join(self.tmp.name, "worker", "081-1"), [self.row(1, True)])
        c = dict(self.card(), worker_invocations=[{"n": 1, "status": "done",
                                                   "out": os.path.join(self.tmp.name, "worker", "081-1")}])
        self.e.profile = lambda model=None: {"unknown": []}
        inv = self.e.reserve_worker(c)
        self.assertEqual(inv["out"], os.path.join(self.tmp.name, "worker", "081-2"))
        self.e.sh = lambda cmd, cwd=None, env=None: (1, "study crashed")
        fields, done = self.e.execute_worker(c, inv)
        self.assertEqual(fields, {"runs": [], "worker_patch": ""})
        self.assertEqual(done["status"], "failed")
        self.assertIn("study crashed", done["error"])

    def test_second_worker_start_is_refused(self):
        c = self.card()
        self.e.profile = lambda model=None: {"unknown": []}
        self.e.reserve_worker(c)
        with self.assertRaises(self.e.Refused):
            self.e.reserve_worker(c)

    def test_merge_keeps_what_changed_meanwhile(self):
        st = json.loads(open(self.e.STATE).read())
        st["cards"][1].update(self.card(), worker_invocations=[{"n": 1, "status": "running"}])
        st["cards"][1]["andrew_min"] = "4"  # written while the worker ran
        runs = [{"role": "first", "green": False, "seconds": 600, "run_dir": "", "patch": "p1"},
                {"role": "replica", "green": True, "seconds": 570, "run_dir": "", "patch": "p2"}]
        with redirect_stdout(io.StringIO()):
            c = self.e.merge_worker(st, "081", 1, {"runs": runs, "worker_patch": "p2"},
                                    {"status": "done", "exit": 0})
        self.assertEqual(c["andrew_min"], "4")
        self.assertEqual(c["step"], "runs")
        self.assertEqual([r["role"] for r in c["runs"]], ["first", "replica"])
        self.assertEqual(c["worker_invocations"][0]["status"], "done")

    def test_late_result_does_not_move_a_card_that_moved(self):
        st = json.loads(open(self.e.STATE).read())
        st["cards"][1].update(self.card(), step="committed",
                              worker_invocations=[{"n": 1, "status": "running"}])
        with redirect_stdout(io.StringIO()):
            c = self.e.merge_worker(st, "081", 1, {"runs": [], "worker_patch": "x"},
                                    {"status": "done", "exit": 0})
        self.assertEqual(c["step"], "committed")
        self.assertNotIn("worker_patch", c)

    def test_run_without_its_own_metadata_is_not_green(self):
        out = os.path.join(self.tmp.name, "worker", "081-1")
        self.fake_rows(out, [self.row(1, True, meta="unavailable"), self.row(2, True)])
        self.e.sh = lambda cmd, cwd=None, env=None: (0, "")
        fields, done = self.e.execute_worker(self.card(), {"n": 1, "out": out})
        self.assertEqual([r["green"] for r in fields["runs"]], [False, True])
        self.assertEqual(fields["worker_patch"], "p2.patch")


class StudyMetaTests(unittest.TestCase):
    def setUp(self):
        loader = SourceFileLoader("study", os.path.join(LAB, "bin", "study"))
        self.study = module_from_spec(spec_from_loader("study", loader))
        loader.exec_module(self.study)
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def run_dir(self, name, meta):
        d = os.path.join(self.tmp.name, name)
        os.makedirs(d)
        meta = dict(meta, run_dir=d)
        with open(os.path.join(d, "meta.json"), "w") as f:
            json.dump(meta, f)
        return meta

    def test_meta_is_the_one_printed_not_the_latest(self):
        mine = self.run_dir("20261112-100000-081", {"card_id": "081", "started": "t1", "passed": False})
        self.run_dir("20261112-100001-081", {"card_id": "081", "started": "t2", "passed": True})
        out = "aider output\n" + json.dumps(mine) + "\nmodel errors: x\n"
        self.assertEqual(self.study.meta_from_output(out, "081")["started"], "t1")

    def test_missing_or_inconsistent_meta_is_unavailable(self):
        self.assertEqual(self.study.meta_from_output("no json here", "081"), {})
        other = self.run_dir("20261112-100002-082", {"card_id": "082", "started": "t3"})
        self.assertEqual(self.study.meta_from_output(json.dumps(other), "081"), {})
        mine = self.run_dir("20261112-100003-081", {"card_id": "081", "started": "t4"})
        printed = dict(mine, started="t9")  # the record on disk says otherwise
        self.assertEqual(self.study.meta_from_output(json.dumps(printed), "081"), {})


class CommitTests(Base):
    BASE = "b" * 40
    SHA = "c" * 40

    def fake(self, message="fix: x (card 080)", files="StudioPilot_Remote_Script/browser.py",
             follows_base=True, on_head=True):
        def run(cmd, cwd=None):
            if cmd[1] == "rev-parse":
                return 0, self.SHA
            if cmd[1] == "merge-base":
                ok = follows_base if cmd[3] == self.BASE else on_head
                return (0 if ok else 1), ""
            if cmd[1] == "log":
                return 0, message
            if cmd[1] == "diff":
                return 0, files
            raise AssertionError(cmd)
        return run

    def card(self):
        return {"id": "080", "base": self.BASE}

    def test_valid_commit(self):
        self.assertEqual(self.e.validate_commit(self.card(), "ccccccc", run=self.fake()), self.SHA)

    def test_unrelated_commit_is_refused(self):
        for kw, words in (({"message": "docs: other work"}, "(card 080)"),
                          ({"message": "fix: cards 080-083 notes"}, "(card 080)"),
                          ({"follows_base": False}, "does not follow"),
                          ({"on_head": False}, "not on the current HEAD"),
                          ({"files": ""}, "changes no code")):
            with self.assertRaises(self.e.Refused) as cm:
                self.e.validate_commit(self.card(), "ccccccc", run=self.fake(**kw))
            self.assertIn(words, str(cm.exception))

    def test_base_itself_is_refused(self):
        def run(cmd, cwd=None):
            return 0, self.BASE
        with self.assertRaises(self.e.Refused):
            self.e.validate_commit(self.card(), "bbbbbbb", run=run)


class OutcomeTests(Base):
    def pair(self, s_eq=600, s_out=900, hand=3, s_review="8", d_review="6", green=True):
        d = {"approved": "d" * 40, "andrew_min": d_review,
             "measures": {"cloud_eq": 1000, "cloud_out": 1000, "patch_lines": 40}}
        s = {"approved": "s" * 40, "andrew_min": s_review,
             "measures": {"cloud_eq": s_eq, "cloud_out": s_out, "patch_lines": 40,
                          "worker_green": green, "hand_lines": hand,
                          "first": {"green": False, "mac_min": 10.0},
                          "replica": {"green": True, "mac_min": 9.5}}}
        return d, s

    def test_synthetic_rows(self):
        self.assertEqual(self.e.outcome(*self.pair())[0], "S worth it")
        self.assertEqual(self.e.outcome(*self.pair(s_out=1400))[0], "mixed")
        self.assertEqual(self.e.outcome(*self.pair(s_eq=800))[0], "D better")
        self.assertEqual(self.e.outcome(*self.pair(hand=6))[0], "D better")
        self.assertEqual(self.e.outcome(*self.pair(green=False))[0], "D better")
        self.assertEqual(self.e.outcome(*self.pair(s_review=None))[0], "unknown")
        # review: D took 2 min, S 6 min: within D + 5, so not "D better"
        self.assertEqual(self.e.outcome(*self.pair(s_review="6", d_review="2"))[0], "S worth it")
        self.assertEqual(self.e.outcome(*self.pair(s_review="8", d_review="2"))[0], "D better")


class MeasureTests(Base):
    def test_failed_git_gives_unknown_not_zero(self):
        self.e.sh = lambda cmd, cwd=None, env=None: (128, "fatal")
        c = {"id": "081", "base": "b" * 40, "approved": "c" * 40, "worker_patch": "p.patch"}
        self.assertIsNone(self.e.card_files(c))
        self.assertIsNone(self.e.hand_lines(c, ["x.py"]))
        self.assertIsNone(self.e.git_lines(["git", "diff"]))

    def test_no_session_gives_unknown_tokens(self):
        self.e.sh = lambda cmd, cwd=None, env=None: (0, "x.py") if "--name-only" in cmd else (0, "3\t1\tx.py")
        self.e.transcript = lambda c: None
        c = {"id": "080", "arm": "D", "base": "b" * 40, "approved": "c" * 40,
             "started": "2026-11-12T10:00:00", "approved_at": "2026-11-12T11:30:00"}
        self.e.measure(c)
        m = c["measures"]
        self.assertIsNone(m["cloud_eq"])
        self.assertIsNone(m["cloud_out"])
        self.assertEqual(m["wall_to_approval_min"], 90)
        self.assertEqual(m["patch_lines"], 4)


class ProfileTests(Base):
    def test_unknown_fields_are_listed(self):
        self.e.sh = lambda cmd, cwd=None, env=None: (1, "")
        p = self.e.profile("qwen38-mlx")
        self.assertIn("machine.model", p["unknown"])
        self.assertIn("runtime", p["unknown"])
        self.assertEqual(p["model"]["thinking"], "off")
        self.assertEqual(p["model"]["max_tokens"], "8192")
        self.assertFalse(p["model"]["ctx_enforced"])

    def test_weights_identity_is_stable(self):
        d = os.path.join(self.tmp.name, "w")
        os.makedirs(d)
        with open(os.path.join(d, "config.json"), "w") as f:
            f.write('{"a": 1}')
        a = self.e.weights_identity(d)
        self.assertEqual(a, self.e.weights_identity(d))
        with open(os.path.join(d, "config.json"), "w") as f:
            f.write('{"a": 2}')
        self.assertNotEqual(a, self.e.weights_identity(d))
        self.assertIsNone(self.e.weights_identity(os.path.join(self.tmp.name, "missing")))


if __name__ == "__main__":
    unittest.main()
