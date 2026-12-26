#!/usr/bin/env python3
"""The renders (run.sh, tools/render_order.py): the real run.sh, on a library of
stubs whose clock gives every run time for half its subjects, draws every one of
them in any three runs in a row. In the alphabet's order the second half is
never drawn. A sheet that fails leaves the close-up, and one
that asks for too much memory fails alone.
Run: python3 tools/test_render_order.py"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STUBS = {
    "tools/sync-library.sh": "#!/bin/sh\nexit 0\n",
    "tools/shape-library.sh": "#!/bin/sh\nexit 0\n",
    "tools/site.py": "",
    "library/tools/scorecard.py": "print('{\"totals\": {\"subjects\": 1, \"bands\": 1, \"covered_hand\": 1, "
                                  "\"covered_library\": 1, \"uncovered\": 0, \"fully\": 1, \"fully_from_rung0\": 1}}')\n",
    "library/tools/rung-sheet.py": "import sys\nopen(sys.argv[3], 'w').close()\n",
    "library/tools/closeup.sh": "#!/bin/sh\n: > \"$SHOT_DIR/x-closeup.png\"\n",
    "bin/godot": "#!/bin/sh\nexit 0\n",
    # every reading of the clock is 10 s after the last; the day is the day
    "bin/date": "#!/bin/sh\ncase \"$*\" in +%s) n=$(( $(cat \"$CLOCK\") + 10 )); echo $n > \"$CLOCK\"; echo $n ;; *) exec /bin/date \"$@\" ;; esac\n",
}
SUBJECTS = ["alga/a", "animal/b", "built/c", "built/d", "food/e", "plant/f", "plant/g", "stone/h"]


class RenderOrder(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for name, text in STUBS.items():
            f = self.root / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
            f.chmod(0o755)
        for sid in SUBJECTS:
            f = self.root / ("library/generators/%s.card.json" % sid)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"id": sid}))
        (self.root / "library.lock").write_text("commit=0a1b2c3d\n")
        shutil.copy(ROOT / "run.sh", self.root)
        if (ROOT / "tools/render_order.py").exists():
            shutil.copy(ROOT / "tools/render_order.py", self.root / "tools")

    def tearDown(self):
        self.temp.cleanup()

    def drawn(self, number):
        """One run: the subjects it drew, in its order."""
        (self.root / "clock").write_text("0")
        shutil.rmtree(self.root / "out", ignore_errors=True)
        env = dict(os.environ, PATH="%s:%s" % (self.root / "bin", os.environ["PATH"]), CLOCK=str(self.root / "clock"),
                   DISPLAY=":0", GITHUB_RUN_NUMBER=str(number), PULSE_BACKLOG="0", PULSE_MEASURE="0", PULSE_BAKE="0",
                   PULSE_STORE="0", PULSE_RENDER_BUDGET_S="120", PULSE_RENDER_MEMORY_KB=getattr(self, "memory", "12582912"))
        r = subprocess.run(["bash", "run.sh"], cwd=self.root, env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rows = json.loads(next(self.root.glob("out/*/manifest.json")).read_text())
        self.assertEqual(sorted(e["id"] for e in rows), SUBJECTS)
        return [e["id"] for e in rows if e["status"] == "ok"]

    def test_every_subject_is_drawn_in_any_three_runs(self):
        runs = [self.drawn(n) for n in range(148, 153)]
        for ids in runs:   # the budget held: some drawn, some put off
            self.assertTrue(0 < len(ids) < len(SUBJECTS), ids)
        for i in range(3):
            self.assertEqual(sorted(set(sum(runs[i:i + 3], []))), SUBJECTS)
        self.assertEqual(self.drawn(148), runs[0], "one run's number gives one order")

    def test_a_failed_sheet_does_not_cost_the_picture(self):
        (self.root / "library/tools/rung-sheet.py").write_text("raise SystemExit(1)\n")
        self.assertEqual(self.drawn(148), [])   # its status still says the sheet failed
        rows = json.loads(next(self.root.glob("out/*/manifest.json")).read_text())
        tried = [e for e in rows if e["status"] == "sheet-failed"]
        self.assertTrue(tried)
        for e in tried:
            self.assertEqual(e["images"], ["x-closeup.png"])

    def test_a_close_up_after_a_failed_sheet_has_its_own_short_limit(self):
        (self.root / "library/tools/rung-sheet.py").write_text("raise SystemExit(1)\n")
        (self.root / "library/tools/closeup.sh").write_text("#!/bin/sh\nexec sleep 20\n")
        os.environ["PULSE_CLOSEUP_AFTER_FAILURE_S"] = "0.1"
        self.addCleanup(os.environ.pop, "PULSE_CLOSEUP_AFTER_FAILURE_S")
        self.drawn(148)
        rows = json.loads(next(self.root.glob("out/*/manifest.json")).read_text())
        self.assertIn("sheet-and-closeup-failed", [e["status"] for e in rows])

    def test_a_render_that_eats_the_memory_fails_alone(self):
        (self.root / "library/tools/rung-sheet.py").write_text(
            "import sys\nif sys.argv[1] == 'built/c':\n    bytearray(6 << 30)\nopen(sys.argv[3], 'w').close()\n")
        self.memory = "4194304"   # 4 GB; the stub asks for 6
        seen = {}
        for number in range(148, 151):
            self.drawn(number)
            seen.update({e["id"]: e["status"] for e in json.loads(next(self.root.glob("out/*/manifest.json")).read_text())
                         if e["status"] != "deferred"})
        self.assertEqual(seen, dict({sid: "ok" for sid in SUBJECTS}, **{"built/c": "sheet-failed"}))


if __name__ == "__main__":
    unittest.main()
