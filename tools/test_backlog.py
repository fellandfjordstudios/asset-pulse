#!/usr/bin/env python3
"""The derivation backlog's push (tools/backlog.sh), whole, on small repositories
of its own: a library whose job writes one record, a catalogue laid over it whose
record the job writes too, and a results branch that already keeps an older one.
The results reach the branch, through a pre-push that runs the real
`tools/sync-library.sh --verify`. Run: python3 tools/test_backlog.py"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OURS = "generators/built/ours.derived.json"
THEIRS = "generators/built/theirs.derived.json"
GOAL = "generators/derive_goal.json"
STEP = "#!/bin/sh\nexit 0\n"
JOB = "#!/bin/sh\nfor f in %s %s %s; do echo '{\"made\": \"this run\"}' > $f; done\n" % (OURS, THEIRS, GOAL)


class Backlog(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.t = Path(self.temp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=str(self.t), GIT_CONFIG_GLOBAL=str(self.t / "gitconfig"), GIT_CONFIG_NOSYSTEM="1",
                        PATH="%s:%s" % (self.t / "bin", os.environ["PATH"]),
                        LIBRARY_URL=str(self.t / "lib"), CATALOGUE_URL=str(self.t / "cat"))
        (self.t / "gitconfig").write_text("[user]\n name = Test\n email = test@example.com\n[init]\n defaultBranch = main\n")
        self.write("bin/godot", "#!/bin/sh\necho 4.7.2.stable\n")
        old = '{"made": "before"}\n'
        lib = self.repo("lib", {OURS: old, GOAL: old, "tools/derive.sh": JOB, "tools/derive-backlog.sh": STEP,
                                "tools/build-times.sh": STEP, "tools/ladder-records.sh": STEP, "tools/cards.sh": STEP,
                                "tools/drawn-ladder.sh": STEP, "tools/derive-bench.sh": STEP,
                                "tools/godot-pin.sh": "ag_godot_pin() { :; }\n",
                                "ops/catalogue-moved.json": json.dumps({"repository": "example/catalogue"})})
        cat = self.repo("cat", {THEIRS: old})
        self.git("init", "-q", "--bare", "origin", cwd=self.t)
        tools = {"tools/%s" % n: (ROOT / "tools" / n).read_text() for n in ("backlog.sh", "sync-library.sh")}
        self.repo("pulse", dict(tools, **{"library.lock": "repo=example/library\ncommit=%s\n" % lib,
                                          "catalogue.lock": "commit=%s\n" % cat, ".gitignore": "library/\ncatalogue/\nout/\n"}))
        self.pulse = self.t / "pulse"
        self.git("remote", "add", "origin", str(self.t / "origin"))
        # what an earlier run kept, under the same engine
        self.git("checkout", "-q", "--orphan", "derive-results")
        self.git("rm", "-rqf", ".")
        self.write("pulse/" + THEIRS, '{"made": "an earlier run"}\n')
        self.write("pulse/manifest.json", '{"godot": "4.7.2.stable"}\n')
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "kept")
        self.git("push", "-q", "origin", "derive-results")
        self.git("checkout", "-q", "main")
        self.run_(["bash", "tools/sync-library.sh"])
        self.write("pulse/.git/hooks/pre-push", '#!/bin/sh\nunset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE\n'
                   'exec bash "%s/tools/sync-library.sh" --verify\n' % self.pulse)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, text):
        f = self.t / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        f.chmod(0o755)

    def run_(self, cmd, cwd=None, ok=True):
        r = subprocess.run(cmd, cwd=cwd or self.pulse, env=self.env, capture_output=True, text=True)
        if ok:
            self.assertEqual(r.returncode, 0, "%s\n%s%s" % (cmd, r.stdout, r.stderr))
        return r

    def git(self, *args, cwd=None):
        return self.run_(["git", *args], cwd=cwd).stdout.strip()

    def repo(self, name, files):
        self.git("init", "-q", name, cwd=self.t)
        for f, text in files.items():
            self.write("%s/%s" % (name, f), text)
        self.git("add", "-A", cwd=self.t / name)
        self.git("commit", "-q", "-m", "start", cwd=self.t / name)
        return self.git("rev-parse", "HEAD", cwd=self.t / name)

    def test_the_results_reach_their_branch_with_the_catalogues_records(self):
        r = self.run_(["bash", "tools/backlog.sh"], ok=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for f in (OURS, THEIRS, GOAL):
            self.assertIn("this run", self.git("show", "derive-results:" + f, cwd=self.t / "origin"), f)
        # library/ is the pin and the catalogue is its own again
        self.run_(["bash", "tools/sync-library.sh", "--verify"])
        self.assertIn("before", (self.pulse / "library" / THEIRS).read_text())


if __name__ == "__main__":
    unittest.main()
