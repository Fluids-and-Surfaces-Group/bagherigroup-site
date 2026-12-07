#!/usr/bin/env python3
"""Create a starter BibTeX file (_bibliography/papers.bib) from the live publications page.

The WordPress publications list comes from a plugin and is not in the export. This reads
the rendered page once; afterwards _bibliography/papers.bib is the master copy and is
edited directly (or replaced by an export from Zotero/Google Scholar).

Usage (from bagherigroup-site/):
    ../.venv/bin/python -I tools/scrape_publications.py
"""
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_bibliography" / "papers.bib"
URL = "https://www.bagherigroup.com/papers/"
UA = "Mozilla/5.0 (static-site migration)"
DOI = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>?#]+)", re.I)


def ascii_word(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]", "", s)


def authors_bibtex(raw):
    """'X. Lyu, W. Lei, M. T. A. Khan' -> 'Lyu, X. and Lei, W. and Khan, M. T. A.'"""
    out = []
    for name in [a.strip() for a in re.split(r",|\band\b", raw) if a.strip()]:
        parts = name.split()
        initials = [p for p in parts if re.fullmatch(r"(?:[A-Z][a-z]?\.-?)+|[A-Z]\.?-?[A-Z]\.", p)]
        rest = [p for p in parts if p not in initials]
        out.append(f"{' '.join(rest)}, {' '.join(initials)}" if initials and rest else name)
    return " and ".join(out)


def esc(s):
    return s.replace("\\", "").replace("{", "").replace("}", "").replace("&", r"\&").strip()


def parse(html):
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one(".entry-content") or soup
    entries, problems = [], []
    for h in content.find_all("h1"):
        year = h.get_text(strip=True)
        if not year.isdigit():
            continue
        for p in h.find_next_siblings():
            if p.name == "h1":
                break
            if p.name != "p":
                continue
            text = p.get_text(" ", strip=True)
            m = re.match(r'(?P<authors>.+?),\s*["“](?P<title>.+?)["”],?\s*(?:in\s+(?P<venue>.+?))?,?\s*(?P<year>\d{4})\s*\.', text)
            if not m:
                problems.append(text[:120])
                continue
            venue = (p.find("i").get_text(" ", strip=True) if p.find("i") else m["venue"] or "").strip(" ,")
            link = p.find("a", href=True)
            url = link["href"].strip() if link else ""
            arx = re.match(r"arxiv:\s*(\S+)", url, re.I)
            if arx:
                url = f"https://arxiv.org/abs/{arx.group(1)}"
            doi = DOI.search(url)
            entries.append({
                "year": year,  # the year heading the entry sits under
                "author": authors_bibtex(m["authors"]),
                "title": m["title"].strip(),
                "journal": venue,
                "url": url,
                "doi": doi.group(1).rstrip(".") if doi else "",
            })
    return entries, problems


def to_bibtex(entries):
    seen, out = {}, []
    for e in entries:
        first = e["author"].split(",")[0].split(" and ")[0]
        word = next((w for w in re.findall(r"[A-Za-z]+", e["title"]) if len(w) > 3), "paper")
        key = f"{ascii_word(first).lower()}{e['year']}{word.lower()}"
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            key += chr(ord("a") + seen[key] - 1)
        kind = "misc" if "arxiv" in e["journal"].lower() else "article"
        fields = [("author", e["author"]), ("title", "{" + esc(e["title"]) + "}"),
                  ("journal" if kind == "article" else "howpublished", esc(e["journal"])),
                  ("year", e["year"]), ("doi", e["doi"]), ("url", e["url"])]
        body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v)
        out.append(f"@{kind}{{{key},\n{body}\n}}")
    return "\n\n".join(out) + "\n"


def main():
    if OUT.exists() and "--force" not in sys.argv:
        sys.exit(f"{OUT.relative_to(ROOT)} exists (possibly edited). Use --force to overwrite.")
    req = urllib.request.Request(URL, headers={"User-Agent": UA})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    entries, problems = parse(html)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("% Group publications. Master copy: edit here; newest first is not required.\n\n"
                   + to_bibtex(entries), encoding="utf-8")
    print(f"{len(entries)} entries -> {OUT.relative_to(ROOT)}")
    for p in problems:
        print("  could not parse:", p)


if __name__ == "__main__":
    main()
