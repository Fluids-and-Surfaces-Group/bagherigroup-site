#!/usr/bin/env python3
"""Fill in DOI, full journal name, volume, issue and pages in _bibliography/papers.bib
using Crossref (public DOI registry). Only confident matches are applied:
near-identical title, same first-author surname, year within +/-1.
Authors, titles and years are never changed. A report of every change and every
entry that could not be matched is written to tools/enrich-bib-report.log.

Usage (from bagherigroup-site/):  ../.venv/bin/python -I tools/enrich_bib.py
"""
import difflib
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIB = ROOT / "_bibliography" / "papers.bib"
LOG = ROOT / "tools" / "enrich-bib-report.log"
UA = "bib-enrich/1.0 (static research-group website)"
ORDER = ["author", "title", "journal", "howpublished", "volume", "number", "pages",
         "year", "doi", "url"]


def norm(s):
    s = unicodedata.normalize("NFKD", re.sub(r"<[^>]+>", "", s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)["message"]
        except Exception:
            time.sleep(2 * (attempt + 1))
    return None


def parse(text):
    entries = []
    for m in re.finditer(r"@(\w+)\{([^,]+),\n(.*?)\n\}", text, re.S):
        fields = dict(re.findall(r"^\s*(\w+)\s*=\s*\{(.*)\},?\s*$", m.group(3), re.M))
        entries.append({"type": m.group(1), "key": m.group(2), "f": fields})
    return entries


def surname(author_field):
    return norm(author_field.split(" and ")[0].split(",")[0]).split(" ")[-1]


def confident(item, f):
    title = (item.get("title") or [""])[0]
    sim = difflib.SequenceMatcher(None, norm(title), norm(f["title"])).ratio()
    fam = norm((item.get("author") or [{}])[0].get("family", ""))
    fam = fam.split(" ")[-1] if fam else ""
    parts = (item.get("issued") or item.get("published") or {}).get("date-parts", [[None]])
    year = parts[0][0]
    ok_year = year is None or abs(int(year) - int(f["year"])) <= 1
    return sim >= 0.93 and fam == surname(f["author"]) and ok_year, sim


def lookup(f):
    if f.get("doi"):
        item = get("https://api.crossref.org/works/" + urllib.parse.quote(f["doi"]))
        if item:
            return item, "doi"
    q = urllib.parse.urlencode({
        "query.bibliographic": re.sub(r"[{}]", "", f["title"]),
        "query.author": surname(f["author"]),
        "rows": 5,
        "select": "DOI,title,author,container-title,volume,issue,page,article-number,issued,type",
    })
    res = get("https://api.crossref.org/works?" + q)
    for item in (res or {}).get("items", []):
        if item.get("type") not in ("journal-article", "proceedings-article"):
            continue
        good, _ = confident(item, f)
        if good:
            return item, "search"
    return None, None


def fmt(e):
    f = e["f"]
    keys = [k for k in ORDER if f.get(k)] + [k for k in f if k not in ORDER and f[k]]
    body = ",\n".join(f"  {k} = {{{f[k]}}}" for k in keys)
    return f"@{e['type']}{{{e['key']},\n{body}\n}}"


def main():
    text = BIB.read_text(encoding="utf-8")
    header = text.split("@", 1)[0]
    entries = parse(text)
    report, matched = [], 0
    for n, e in enumerate(entries, 1):
        f = e["f"]
        if e["type"] != "article":
            report.append(f"SKIP   {e['key']}: {e['type']} (preprint), left as is")
            continue
        item, how = lookup(f)
        time.sleep(0.3)
        if not item:
            report.append(f"NO MATCH {e['key']}: \"{f['title'][:70]}\" — journal kept as \"{f.get('journal')}\"")
            continue
        good, sim = confident(item, f)
        if not good:
            report.append(f"DOUBT  {e['key']}: DOI {item.get('DOI')} title match {sim:.2f}; not applied")
            continue
        matched += 1
        new = {
            "journal": (item.get("container-title") or [f.get("journal", "")])[0],
            "volume": item.get("volume", ""),
            "number": item.get("issue", ""),
            "pages": (item.get("page") or item.get("article-number") or "").replace("-", "--"),
            "doi": item.get("DOI", "").lower(),
        }
        changes = []
        for k, v in new.items():
            v = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(v))).replace("&amp;", r"\&").strip()
            if v and f.get(k) != v:
                changes.append(f"{k}: {f.get(k, '—')!r} -> {v!r}")
                f[k] = v
        y = ((item.get("issued") or {}).get("date-parts") or [[None]])[0][0]
        if y and str(y) != f["year"]:
            changes.append(f"(year in Crossref is {y}; kept {f['year']})")
        if f.get("url", "").startswith("https://doi.org/"):
            f.pop("url")
        report.append(f"OK ({how}) {e['key']}: " + ("; ".join(changes) or "no changes"))
        if n % 10 == 0:
            print(f"  {n}/{len(entries)}", flush=True)
    BIB.write_text(header + "\n\n".join(fmt(e) for e in entries) + "\n", encoding="utf-8")
    LOG.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"{matched}/{len(entries)} entries matched; report: {LOG.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
