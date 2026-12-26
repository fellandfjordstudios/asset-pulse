#!/usr/bin/env python3
"""The day's row is committed and pushed: the workflow's own step, run on a small
repository after a run that moved the row and both pins, with main moved on
meanwhile. Run: python3 tools/test_day_row.py"""
import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parent.parent / ".github/workflows/pulse.yml"
MOVED = ("history.csv", "library.lock", "catalogue.lock")   # what a run writes (run.sh, sync-library.sh --bump)


def step():
    text = WORKFLOW.read_text().split("- name: commit the day's row and the pin\n", 1)[1]
    return textwrap.dedent(text.split("run: |\n", 1)[1].split("\n      - ", 1)[0])


class DayRow(unittest.TestCase):
    def test_the_row_and_the_pins_reach_main(self):
        with tempfile.TemporaryDirectory() as t:
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(HOME=t, GIT_CONFIG_GLOBAL=t + "/gitconfig", GIT_CONFIG_NOSYSTEM="1", PATH="%s/bin:%s" % (t, env["PATH"]))
            Path(t, "gitconfig").write_text("[user]\n name = Test\n email = test@example.com\n[init]\n defaultBranch = main\n")
            Path(t, "bin").mkdir()
            Path(t, "bin/sleep").write_text("#!/bin/sh\n")
            Path(t, "bin/sleep").chmod(0o755)

            def git(*args, cwd="run"):
                return subprocess.run(["git", *args], cwd=Path(t, cwd), env=env, check=True, capture_output=True, text=True).stdout
            git("init", "-q", "--bare", "origin", cwd=".")
            git("clone", "-q", "origin", "run", cwd=".")
            for f in MOVED:
                Path(t, "run", f).write_text("before\n")
            git("add", "-A")
            git("commit", "-q", "-m", "start")
            git("push", "-q", "origin", "HEAD:main")
            git("clone", "-q", "-b", "main", "origin", "other", cwd=".")
            Path(t, "other/README.md").write_text("main moved on\n")
            git("add", "-A", cwd="other")
            git("commit", "-q", "-m", "another", cwd="other")
            git("push", "-q", "origin", "HEAD:main", cwd="other")
            for f in MOVED:
                Path(t, "run", f).write_text("this run\n")
            r = subprocess.run(["bash", "-e", "-c", step()], cwd=Path(t, "run"), env=env, capture_output=True, text=True)
            for f in MOVED:
                self.assertEqual(git("show", "main:" + f, cwd="origin"), "this run\n", f + "\n" + r.stderr)


if __name__ == "__main__":
    unittest.main()
