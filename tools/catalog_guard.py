#!/usr/bin/env python3
"""THE PUBLIC CATALOG NEVER SHRINKS BY ACCIDENT (row 215, option A, the owner
2026-10-10): a run's catalog is deployed only when it lists at least as many
subjects as the one live now. A run cut short by the registry bake's budget
(the glTF surface bake, asset-generators 49cf1557) ships a catalog of what
finished; this keeps the fuller live one instead.

    tools/catalog_guard.py <new catalog dir> <live catalog URL or dir>

Exit 0: deploy (prints both counts). Exit 1: keep the live one. No live page
(404: the first deploy, Pages just turned on) counts as zero, so the first
catalog always deploys; a live page that cannot be read for any other reason
(the network, a 5xx) keeps it, since a fuller catalog may be behind the error. An entry is one marked stable subject link on the new index, or one
`<div class=card>` on the legacy index. Grouping variants never changes the unit.

A total cannot say which subject went (the library's bake plan, step E): the
line names every subject the live page offers for download and this one does
not, whether it keeps the live page or deploys. The workflow writes the KEEP
line as a warning on the run.

PER SUBJECT, NOT THE WHOLE PAGE (row 953): a build that drops a subject the live
catalog lists, or loses a download the live one offers, no longer keeps the
whole old catalog -- which held the live page at October's renders for a month
while every newer subject waited. The live subject's card, its pages and the
objects and attribution they name are carried into the new build as they are
live, each named on a `catalog-guard: CARRIED <key>` line, and the new build
(with its new subjects and every subject it did make) deploys. Only what cannot
be carried keeps the live catalog whole: a legacy index (no cards to carry), or
a live file that cannot be fetched.
"""
import re
from html.parser import HTMLParser
import sys
import urllib.error
import urllib.request
from pathlib import Path

CARD = re.compile(r"<div class=card>")


def count(html):
    class Entries(HTMLParser):
        def __init__(self):
            super().__init__()
            self.keys = set()
        def handle_starttag(self, tag, attrs):
            key = dict(attrs).get("data-catalog-entry")
            if tag == "a" and key:
                self.keys.add(key)
    entries = Entries()
    entries.feed(html or "")
    # Old live catalogs count one div per bake entry. New catalogs group
    # variants but mark one stable link per entry, preserving the same unit.
    return len(entries.keys) if entries.keys else len(CARD.findall(html or ""))


def downloads(html):
    """Preview-only cards must not conceal loss of existing downloads."""
    return len(download_keys(html))


def download_keys(html):
    """The subjects offered for download: each entry's key, or the zip's href
    on the legacy index."""
    class Downloads(HTMLParser):
        def __init__(self):
            super().__init__()
            self.keys = set()
        def handle_starttag(self, tag, attrs):
            if tag != "a":
                return
            attrs = dict(attrs)
            if attrs.get("data-downloadable") == "true":
                self.keys.add(attrs.get("data-catalog-entry"))
            elif "download" in attrs and attrs.get("href", "").endswith(".zip"):
                self.keys.add(attrs["href"])
    parser = Downloads()
    parser.feed(html or "")
    return parser.keys


def read(where):
    if not where.startswith(("http://", "https://")):
        f = Path(where) / "index.html"
        return f.read_text(encoding="utf-8") if f.exists() else ""
    try:
        with urllib.request.urlopen(where.rstrip("/") + "/", timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print("catalog-guard: no live catalog (404); counting it as 0")
            return ""
        raise SystemExit("catalog-guard: KEEP the live catalog -- it could not be read (HTTP %d)" % e.code)
    except Exception as e:  # noqa: BLE001
        raise SystemExit("catalog-guard: KEEP the live catalog -- it could not be read (%s)" % e)


ARTICLE = re.compile(r'<article class="card" data-asset="([^"]+)">.*?</article>', re.S)
SUBJECT_HREF = re.compile(r'href="(subject/[^"#?]+)"')
FILE_REF = re.compile(r'(?:\.\./)*((?:objects|attribution)/[^"\'#?\s)]+)')


def articles(html):
    """{asset: its card's markup} on a catalog index of cards."""
    return {m.group(1): m.group(0) for m in ARTICLE.finditer(html or "")}


def fetch(where, rel):
    """A live file's bytes, from a directory or the live URL; raises on failure."""
    if not where.startswith(("http://", "https://")):
        return (Path(where) / rel).read_bytes()
    with urllib.request.urlopen(where.rstrip("/") + "/" + rel, timeout=30) as r:
        return r.read()


def carry(new_dir, live, live_html, new_html, assets):
    """Carry each live subject in `assets` into the build at new_dir: its card
    replaces (or joins) the new index's, its pages and the files they name are
    copied as they are live. Returns the new index's markup."""
    new_dir = Path(new_dir)
    live_cards, new_cards = articles(live_html), articles(new_html)
    files = {}
    for asset in assets:
        card = live_cards[asset]
        refs = set(FILE_REF.findall(card))
        for page in sorted(set(SUBJECT_HREF.findall(card))):
            rel = page.rstrip("/") + "/index.html"
            files[rel] = fetch(live, rel)
            refs |= set(FILE_REF.findall(files[rel].decode("utf-8", "replace")))
        for rel in sorted(refs):
            if not (new_dir / rel).exists():
                files[rel] = fetch(live, rel)
    for rel, data in files.items():
        (new_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        (new_dir / rel).write_bytes(data)
    html = new_html
    for asset in sorted(assets):
        if asset in new_cards:
            html = html.replace(new_cards[asset], live_cards[asset], 1)
        else:
            grid = html.find('<div id="assetGrid" class="grid">')
            at = grid + len('<div id="assetGrid" class="grid">')
            html = html[:at] + live_cards[asset] + html[at:]
    (new_dir / "index.html").write_text(html, encoding="utf-8")
    return html


def asset_of(cards, key):
    for asset, card in cards.items():
        if 'data-catalog-entry="%s"' % key in card:
            return asset
    return None


def main(argv):
    if len(argv) != 3:
        sys.exit(__doc__)
    new_html, live_html = read(str(argv[1])), read(str(argv[2]))
    # Per subject (row 953): what the live page lists or offers and this build
    # does not is carried over from the live page, by name, before the counts.
    live_cards, new_cards = articles(live_html), articles(new_html)
    if live_cards and new_cards and not str(argv[1]).startswith(("http://", "https://")):
        lost = download_keys(live_html) - download_keys(new_html)
        dropped = {a for a in live_cards if a not in new_cards}
        dropped |= {a for a in (asset_of(live_cards, k) for k in lost if k) if a}
        if dropped:
            try:
                new_html = carry(argv[1], str(argv[2]), live_html, new_html, dropped)
            except Exception as e:  # noqa: BLE001
                print("catalog-guard: KEEP the live catalog -- could not carry %s from it (%s)" % (", ".join(sorted(dropped)), e))
                return 1
            for a in sorted(dropped):
                print("catalog-guard: CARRIED %s -- this build %s; its live card and page are kept" % (
                    a, "does not offer its download" if a in new_cards else "does not list it"))
    new, live = count(new_html), count(live_html)
    new_keys, live_keys = download_keys(new_html), download_keys(live_html)
    new_downloads, live_downloads = len(new_keys), len(live_keys)
    gone = sorted(k for k in live_keys - new_keys if k)
    named = "; missing: %s" % ", ".join(gone) if gone else ""
    if new_downloads < live_downloads:
        print("catalog-guard: KEEP the live catalog -- %d downloads now, %d live%s" % (new_downloads, live_downloads, named))
        return 1
    if new >= live:
        print("catalog-guard: deploy -- %d subject(s) now, %d live%s" % (new, live, ("; no longer offered: %s" % ", ".join(gone)) if gone else ""))
        return 0
    print("catalog-guard: KEEP the live catalog -- this run has %d subject(s), the live one %d" % (new, live))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
