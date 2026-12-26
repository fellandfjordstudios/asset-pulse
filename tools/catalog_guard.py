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

A PICTURE IS NEVER SWAPPED FOR NOTHING: a subject whose render this run put off
or failed, and whose model it did not bake, has a blank card; when the live card
shows a picture (a render or a 3D preview), it is carried the same way until a
run draws the new one. The live site is the store: it holds the last good picture
at any pin, whatever the runner's caches lost. Every carried card and page says
plainly that it is older and names the library commit it was made at.
"""
import json
import re
from html.parser import HTMLParser
import sys
import time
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


def fetch(where, rel, tries=3):
    """A live file's bytes, from a directory or the live URL; raises on failure.
    A slow or failing answer is asked again: one of the hundreds of files a carry
    reads must not hold back every other subject. A 404 is an answer."""
    if not where.startswith(("http://", "https://")):
        return (Path(where) / rel).read_bytes()
    for left in reversed(range(tries)):
        try:
            with urllib.request.urlopen(where.rstrip("/") + "/" + rel, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404 or not left:
                raise
        except OSError:
            if not left:
                raise
        time.sleep(tries - left)


BLANK = '<div class="noimg">Preview unavailable'
MADE_AT = re.compile(r"library(?:&#x27;|&#39;|')s provenance at commit ([0-9a-f]{7,40})")
OLDER = "older-build"


def shows(card):
    """Whether a card has a picture: a library render, or its 3D preview."""
    return BLANK not in card and ("<img" in card or "<model-viewer" in card)


def mark_older(markup, before, pin):
    """The carried card or page, saying it is older and the library commit it was
    made at. One already marked keeps its mark: it is still that build."""
    if OLDER in markup or before not in markup:
        return markup
    note = '<p class="%s">Older version, made at library %s. The new one is not ready yet.</p>' % (OLDER, pin)
    return markup.replace(before, note + before, 1)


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
        pins = {}
        for page in sorted(set(SUBJECT_HREF.findall(card))):
            rel = page.rstrip("/") + "/index.html"
            text = fetch(live, rel).decode("utf-8", "replace")
            refs |= set(FILE_REF.findall(text))
            made = MADE_AT.search(text)
            pins[page] = made.group(1) if made else "an earlier commit"
            files[rel] = mark_older(text, '<div class="detailgrid">', pins[page]).encode("utf-8")
        own = "subject/%s/" % asset   # the card's picture is the default build's
        live_cards[asset] = mark_older(card, '<div class="cardbody">', pins.get(own) or next(iter(pins.values()), "an earlier commit"))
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
    html = recount(html, live_html, assets)
    (new_dir / "index.html").write_text(html, encoding="utf-8")
    return html


CATALOG_DATA = re.compile(r'(<script id="catalogData" type="application/json">)(.*?)(</script>)', re.S)
COUNTS = re.compile(r"\d+ assets · \d+ builds · \d+ free packages")


def recount(html, live_html, assets):
    """The index's own list, which its search and filters read, and its count
    line, made true of the carried cards: without it a carried download is
    hidden by "Downloadable assets only", and a carried subject this build does
    not list is never shown."""
    found, live = CATALOG_DATA.search(html), CATALOG_DATA.search(live_html)
    if found:
        rows = {row["id"]: row for row in json.loads(found.group(2))}
        old = {row["id"]: row for row in json.loads(live.group(2))} if live else {}
        cards = articles(html)
        rows.update((asset, old[asset]) for asset in assets if asset in old)
        for asset, row in rows.items():
            row["available"] = bool(download_keys(cards.get(asset, "")))
        text = json.dumps(sorted(rows.values(), key=lambda row: row["name"].lower()), ensure_ascii=True)
        text = text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
        html = html[:found.start(2)] + text + html[found.end(2):]
    counts = "%d assets · %d builds · %d free packages" % (len(articles(html)), count(html), downloads(html))
    return COUNTS.sub(counts, html, count=1)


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
        # A blank card never replaces a picture; one that brings a download the
        # live card lacks is not blank news, and stays.
        blank = {a for a, card in new_cards.items() if a in live_cards and a not in dropped
                 and not shows(card) and shows(live_cards[a])
                 and download_keys(card) <= download_keys(live_cards[a])}
        dropped |= blank
        if dropped:
            try:
                new_html = carry(argv[1], str(argv[2]), live_html, new_html, dropped)
            except Exception as e:  # noqa: BLE001
                print("catalog-guard: KEEP the live catalog -- could not carry %s from it (%s)" % (", ".join(sorted(dropped)), e))
                return 1
            for a in sorted(dropped):
                print("catalog-guard: CARRIED %s -- this build %s; its live card and page are kept" % (
                    a, "has no picture of it" if a in blank else "does not offer its download" if a in new_cards else "does not list it"))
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
