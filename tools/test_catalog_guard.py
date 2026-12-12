#!/usr/bin/env python3
"""The guard's cases: fewer subjects keep the live catalog; as many or more
deploy; an unreadable live catalog is kept. With the bake plan's step E, two
more, each built by tools/catalog.py itself (test_catalog's fixture): a
subject the bake did not finish keeps its download from its last good build,
and the guard deploys; a subject the build does not list or offer is carried
from the live page by name, with its page and objects, and the build deploys
(row 953) -- unless a live file cannot be fetched, which keeps the live page. `python3 tools/test_catalog_guard.py`"""
import contextlib
import functools
import io
import json
import shutil
import http.server
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

GUARD = Path(__file__).with_name("catalog_guard.py")


def site(root, n):
    root.mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text("<main>" + "".join("<div class=card><a href='subject/x%d/'>x</a></div>" % i for i in range(n)) + "</main>")
    return root


def grouped_site(root, n):
    root.mkdir(parents=True, exist_ok=True)
    root.joinpath("index.html").write_text("<main>" + "".join(
        "<article class=card><a data-catalog-entry='entry%d' href='subject/x%d/'>default</a>"
        "<details><a data-catalog-entry='entry%d' href='subject/x%d/variant/'>variant</a></details></article>" % (i, i, i + 1, i)
        for i in range(0, n, 2)) + "</main>")
    return root


def guard(new, live):
    return subprocess.run([sys.executable, str(GUARD), str(new), str(live)], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})


def available_site(root, n, offered, legacy=False):
    root.mkdir(parents=True, exist_ok=True)
    cards = []
    for i in range(n):
        if legacy:
            download = f'<a href="objects/{i}.zip" download="{i}.zip">Free</a>' if i < offered else ''
            cards.append(f'<div class=card>{download}</div>')
        else:
            cards.append(f'<a data-catalog-entry="x{i}" data-downloadable="{str(i < offered).lower()}" href="subject/x{i}/">Asset</a>')
    (root / 'index.html').write_text(''.join(cards))
    return root


def last_good_cases(t):
    """(name, new catalog, live catalog, want, a word the guard's line must hold)."""
    with contextlib.redirect_stdout(io.StringIO()):
        from test_catalog import Fixture
        f = Fixture(t / "fixture")
        card = f.lib / "generators/built/vase.card.json"   # found by its card, as the library's are
        card.write_text(json.dumps(dict(json.loads(card.read_text()), id="built/vase")))
        rowan = f.lib / "generators/plant/rowan.card.json"   # and its tagged variant, as the library's cards list them
        rowan.write_text(json.dumps(dict(json.loads(rowan.read_text()), id="plant/rowan", package_targets=[{"tag": "autumn"}])))
        basalt = f.lib / "generators/rock/basalt.card.json"
        basalt.write_text(json.dumps(dict(json.loads(basalt.read_text()), id="rock/basalt")))
        live = shutil.copytree(f.build(), t / "fixture-live")
        # built-vase is not finished this run: deferred past the budget, its entry gone from the bake
        manifest = f.bake / "manifest.json"
        bake = json.loads(manifest.read_text())
        bake["entries"] = [e for e in bake["entries"] if e["key"] != "built-vase"]
        bake["not_baked"] = ["built-vase"]
        manifest.write_text(json.dumps(bake))
        kept = shutil.copytree(f.build(), t / "fixture-kept")
        none = shutil.copytree(f.build({"CATALOG_LAST_GOOD": str(t / "no-last-good")}), t / "fixture-none")
        # the cook failed whole (row 712: one item killed its worker and the cook
        # assembled nothing): no bake folder at all, tools/bake.sh's exit 2
        nobake = {"CATALOG_BAKE_DIR": str(t / "no-bake-this-run"), "CATALOG_NO_BAKE": "the cook failed (exit 1)"}
        failed = shutil.copytree(f.build(nobake), t / "fixture-cook-failed")
        try:   # ABLATION: the same run without the reason is the old "no catalog"
            f.build({"CATALOG_BAKE_DIR": str(t / "no-bake-this-run")})
            refused = False
        except SystemExit:
            refused = True
        # withdrawn: its card gone too, so its last good build is no longer served
        for p in (f.lib / "generators" / "built").glob("vase.*.json"):
            p.unlink()
        gone = shutil.copytree(f.build(), t / "fixture-gone")
    marked = "its last good build" in (kept / "subject/built/vase/index.html").read_text()
    return [
        ("one subject not finished: its last good build keeps every live download, and the guard deploys", kept, live, 0 if marked else 9, "deploy"),
        ("the cook failed whole: every subject from its last good build keeps every live download, and the guard deploys", failed, live, 0, "deploy"),
        ("ABLATION -- the same failed cook with no reason given writes no catalog (the runs before row 712)", failed if refused else live, live, 0 if refused else 9, ""),
        ("with no last good build, built/vase's live card and page are carried into the build by name, and it deploys (row 953)", none, live, 0, "CARRIED built/vase"),
        ("a subject this build does not list (its card withdrawn) is carried from the live page by name, and the build deploys (row 953)", gone, live, 0, "CARRIED built/vase"),
    ]


def carried(new):
    """The carried subject is really in the build: its card on the index, its
    page and every object that page names."""
    page = new / "subject/built/vase/index.html"
    if 'data-asset="built/vase"' not in (new / "index.html").read_text() or not page.exists():
        return False
    import re
    return all((new / rel).exists() for rel in re.findall(r'(?:\.\./)*((?:objects|attribution)/[^"\'#?\s)]+)', page.read_text()))


def main():
    failed = 0
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        live = site(t / "live", 106)
        # a live site served over HTTP, and the same server's 404 for "no catalog yet"
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass
        handler = functools.partial(Quiet, directory=str(t))
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d/" % srv.server_port
        cases = [
            ("more preview cards cannot hide lost legacy downloads", available_site(t / "preview-growth", 129, 1), available_site(t / "legacy-downloads", 2, 2, True), 1),
            ("more preview cards cannot hide lost grouped downloads", available_site(t / "preview-growth-2", 129, 1), available_site(t / "grouped-downloads", 4, 2), 1),
            ("discovery can grow while preserving downloads", available_site(t / "complete-growth", 129, 2), available_site(t / "original-downloads", 2, 2, True), 0),
            ("grouped variants preserve 106 entries against 106 legacy cards", grouped_site(t / "grouped", 106), live, 0),
            ("104 grouped entries cannot replace 106 legacy cards", grouped_site(t / "grouped-fewer", 104), live, 1),
            ("a legacy catalog cannot shrink a grouped live catalog", site(t / "old-fewer", 104), grouped_site(t / "grouped-live", 106), 1),
            ("a run with fewer subjects (2 against 106) leaves the live catalog as it was", site(t / "a", 2), live, 1),
            ("as many subjects deploy", site(t / "b", 106), live, 0),
            ("more subjects deploy", site(t / "c", 120), live, 0),
            ("the live catalog over HTTP: fewer subjects keep it", site(t / "f", 2), url + "live/", 1),
            ("the live catalog over HTTP: as many deploy", site(t / "g", 106), url + "live/", 0),
            ("no live catalog yet (404): the first one deploys", site(t / "d", 2), url + "nothing-here/", 0),
            ("ABLATION -- a live catalog that cannot be reached is kept, never replaced", site(t / "e", 2), "http://127.0.0.1:9/", 1),
        ]
        cases = [c + ("",) for c in cases] + last_good_cases(t)
        # Row 953's ablation: a live file that cannot be fetched cannot be
        # carried, so the live catalog is kept whole and the line says which.
        broken_live = shutil.copytree(cases[-1][2], t / "fixture-live-broken")
        for page in (broken_live / "subject/built/vase").rglob("index.html"):
            page.unlink()
        cases.append(("ABLATION -- a live subject that cannot be fetched keeps the live catalog whole, naming it",
                      shutil.copytree(cases[-1][1], t / "fixture-gone-2"), broken_live, 1, "could not carry built/vase"))
        for name, new, lv, want, word in cases:
            r = guard(new, lv)
            ok = r.returncode == want and word in r.stdout
            if "CARRIED" in word:
                ok = ok and carried(Path(new))
            failed += not ok
            print("%s  %s  (%s)" % ("ok  " if ok else "FAIL", name, (r.stdout.strip().splitlines() or [r.stderr.strip()])[-1]))
        srv.shutdown()
    print("%d failed" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
