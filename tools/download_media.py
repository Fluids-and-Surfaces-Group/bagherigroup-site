#!/usr/bin/env python3
"""Download the WordPress uploads that the site actually uses, and point links at them.

Usage (from bagherigroup-site/):
    ../.venv/bin/python -I tools/download_media.py

Scans the site's content files for /wp-content/uploads/ references (absolute
bagherigroup.com URLs or root-relative paths), downloads each referenced file once into
assets/uploads/ (same YYYY/MM/ folders), then rewrites the references to
/assets/uploads/. Files nothing refers to are never downloaded. Safe to re-run.
"""
import re
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "assets" / "uploads"
SITE = "https://www.bagherigroup.com"
MAX_BYTES = 50 * 1024 * 1024
UA = "Mozilla/5.0 (static-site migration)"
SCAN = ["index.md", "*.html", "_pages/*", "_posts/*", "_data/*", "_includes/*", "_layouts/*"]

REF = re.compile(r"(?:(?:https?:)?//(?:www\.)?bagherigroup\.com)?/wp-content/uploads/([^\s\"'()<>\]]+)")
LOG = ROOT / "tools" / "skipped-files.log"


def files():
    for pattern in SCAN:
        for f in ROOT.glob(pattern):
            if f.is_file():
                yield f


def fetch(rel, log):
    target = DEST / unquote(rel)
    if target.exists():
        return True
    url = f"{SITE}/wp-content/uploads/{rel}"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                size = int(r.headers.get("Content-Length") or 0)
                if size > MAX_BYTES:
                    log.append(f"too large ({size / 1e6:.0f} MB): {url}")
                    return False
                data = r.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                log.append(f"too large (>50 MB): {url}")
                return False
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            time.sleep(0.5)
            return True
        except Exception as e:  # network errors, 404s
            err = e
            time.sleep(2 * (attempt + 1))
    log.append(f"failed ({err}): {url}")
    return False


def main():
    refs = sorted({m.group(1).rstrip(".,") for f in files()
                   for m in REF.finditer(f.read_text(encoding="utf-8"))})
    print(f"{len(refs)} referenced uploads")
    log, ok = [], set()
    for n, rel in enumerate(refs, 1):
        if fetch(rel, log):
            ok.add(rel)
        if n % 10 == 0:
            print(f"  {n}/{len(refs)}", flush=True)

    changed = 0
    for f in files():
        text = f.read_text(encoding="utf-8")
        new = REF.sub(lambda m: f"/assets/uploads/{m.group(1)}"
                      if m.group(1).rstrip(".,") in ok else m.group(0), text)
        if new != text:
            f.write_text(new, encoding="utf-8")
            changed += 1
    LOG.write_text("\n".join(log) + "\n", encoding="utf-8")
    total = sum(p.stat().st_size for p in DEST.rglob("*") if p.is_file())
    print(f"downloaded/present: {len(ok)}, problems: {len(log)} (see {LOG.relative_to(ROOT)})")
    print(f"rewrote {changed} files; assets/uploads is {total / 1e6:.1f} MB")
    sys.exit(1 if log else 0)


if __name__ == "__main__":
    main()
