#!/usr/bin/env python3
"""Convert the (sanitized) WordPress export into Jekyll posts and pages.

Usage (from bagherigroup-site/):
    ../.venv/bin/python -I tools/convert_wordpress.py ../wordpress-export_stripped.xml

Only content listed in KEEP_PAGES / HOME_PATH, plus all published posts, is migrated:
pages that nothing links to are deliberately left behind. Every page/post keeps its
original URL. Things needing manual follow-up go to tools/conversion-report.log.
"""
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urlparse

import yaml
from markdownify import markdownify

# Pages migrated as ordinary Markdown pages (original path -> kept as permalink).
KEEP_PAGES = {
    "/research/open-source-codes/",
    "/contact-us/",
    "/group-photos/",
    "/theses-reports-notes/",
}
HOME_PATH = "/"  # converted into index.md (layout: home)
# Pages rebuilt by hand from the live site / templates (not converted here).
CUSTOM_PAGES = {"/team/", "/team/group/", "/team/alumni/", "/papers/", "/news/"}
# Shortcodes whose output is rebuilt elsewhere; removed silently.
REBUILT_SHORTCODES = {"metaslider", "pt_view", "abcf-staff-list", "wcl_publications"}

SITE_RE = r"(?:https?:)?//(?:www\.)?bagherigroup\.com"
BLOCK_TAGS = (r"div|p|ul|ol|li|h[1-6]|table|thead|tbody|tr|td|th|figure|figcaption|"
              r"blockquote|pre|iframe|video|hr|form|input|!--")

ROOT = Path(__file__).resolve().parent.parent
report = []


def note(where, msg):
    report.append(f"{where}: {msg}")


# ---------------------------------------------------------------- export reading
def load(export):
    ns = {}
    for _, (prefix, uri) in ET.iterparse(export, events=["start-ns"]):
        ns.setdefault(prefix, uri)
    q = lambda p, n: f"{{{ns[p]}}}{n}"
    items = ET.parse(export).getroot().find("channel").findall("item")

    def get(item, p, n):
        return (item.findtext(q(p, n)) or "").strip()

    out = []
    for it in items:
        out.append({
            "id": get(it, "wp", "post_id"),
            "type": get(it, "wp", "post_type"),
            "status": get(it, "wp", "status"),
            "title": (it.findtext("title") or "").strip(),
            "link": (it.findtext("link") or "").strip(),
            "date": get(it, "wp", "post_date"),
            "slug": unquote(get(it, "wp", "post_name")),
            "content": it.findtext(q("content", "encoded")) or "",
            "attachment_url": get(it, "wp", "attachment_url"),
        })
    return out


# ---------------------------------------------------------------- shortcodes
def widget_json(inner):
    m = re.search(r'value="([^"]*)"', inner)
    if not m:
        return {}
    try:
        return json.loads(html.unescape(m.group(1))).get("instance", {})
    except ValueError:
        return {}


def figure(src, caption="", link=""):
    alt = re.sub(r"<[^>]+>", "", caption).strip()
    img = f'<img src="{src}" alt="{html.escape(alt, quote=True)}">'
    if link:
        img = f'<a href="{link}">{img}</a>'
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return f"\n\n<figure>{img}{cap}</figure>\n\n"


def video(src):
    return f'\n\n<video controls preload="metadata" src="{src}"></video>\n\n'


def convert_shortcodes(c, where, attachments):
    def so_widget(m):
        cls, inner = m.group(1), m.group(2)
        inst = widget_json(inner)
        if cls == "WP_Widget_Media_Image" and inst.get("url"):
            return figure(inst["url"], inst.get("caption", ""), inst.get("link_url", ""))
        if cls == "SiteOrigin_Widget_Image_Widget":
            url = attachments.get(str(inst.get("image", "")))
            if url:
                return figure(url, inst.get("title", ""), inst.get("url", ""))
        if cls == "SiteOrigin_Widget_Video_Widget":
            srcs = inst.get("video", {}).get("self_sources", [])
            url = attachments.get(str(srcs[0].get("self_video", ""))) if srcs else None
            ext = inst.get("video", {}).get("external_video")
            if url:
                return video(url)
            if ext:
                return f"\n\n{ext}\n\n"
        note(where, f"could not convert widget {cls}; removed")
        return ""

    c = re.sub(r'\[siteorigin_widget class="([^"]+)"\](.*?)\[/siteorigin_widget\]',
               so_widget, c, flags=re.S)

    def caption(m):
        inner = m.group(1)
        img = re.search(r"<img[^>]*>", inner)
        link = re.search(r'<a[^>]*href="([^"]+)"[^>]*>\s*<img', inner)
        src = re.search(r'src="([^"]+)"', img.group(0)).group(1) if img else ""
        text = re.sub(r"(<a[^>]*>\s*)?<img[^>]*>(\s*</a>)?", "", inner, count=1, flags=re.S).strip()
        return figure(src, text, link.group(1) if link else "")

    c = re.sub(r"\[caption[^\]]*\](.*?)\[/caption\]", caption, c, flags=re.S)
    c = re.sub(r'\[video[^\]]*?(?:mp4|src)="([^"]+)"[^\]]*\]\s*(?:\[/video\])?',
               lambda m: video(m.group(1)), c)

    def other(m):
        name = m.group(1)
        if name in REBUILT_SHORTCODES:
            return ""
        # Plugin shortcodes usually contain _ or -; plain words like [pdf] are text.
        if re.search(r"[_-]", name) or name in ("gallery", "embed", "audio", "video", "caption"):
            note(where, f"unconverted shortcode [{name}] left in place")
        return m.group(0)

    c = re.sub(r"\[/?([a-zA-Z][\w-]*)(?:\s[^\]]*)?\]", other, c)
    return c


# ---------------------------------------------------------------- html -> markdown
def autop(c):
    """Rough equivalent of WordPress's wpautop: blank lines separate paragraphs."""
    c = re.sub(r"<!--\s*/?wp:.*?-->", "", c, flags=re.S).replace("\r\n", "\n")
    out = []
    for chunk in re.split(r"\n\s*\n", c):
        chunk = chunk.strip()
        if not chunk:
            continue
        # A single newline between two pieces of text is a line break (as in wpautop).
        chunk = re.sub(r"(?<=[^>\s])[ \t]*\n(?=\s*[^<\s])", "<br>\n", chunk)
        if re.match(rf"<(?:/)?(?:{BLOCK_TAGS})\b", chunk, re.I):
            out.append(chunk)
        else:
            out.append("<p>" + chunk + "</p>")
    return "\n\n".join(out)


def youtube(c):
    def embed(m):
        vid = m.group(1)
        return ('\n\n<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/'
                f'{vid}" title="YouTube video" loading="lazy" allowfullscreen></iframe></div>\n\n')
    return re.sub(r"(?m)^\s*(?:<p>)?\s*https?://(?:www\.)?(?:youtu\.be/|youtube\.com/watch\?v=)"
                  r"([\w-]{6,})\S*\s*(?:</p>)?\s*$", embed, c)


def to_markdown(c):
    raw = []

    def keep(m):
        raw.append(m.group(0))
        return f"\n\nRAWBLOCK{len(raw) - 1}X\n\n"

    c = re.sub(r"<(figure|video|div class=\"video\")\b.*?</(figure|video|div)>", keep, c, flags=re.S)
    c = re.sub(r"<iframe\b.*?</iframe>", keep, c, flags=re.S)
    md = markdownify(c, heading_style="ATX", bullets="-", newline_style="BACKSLASH", strip=["span", "input"])
    for n, block in enumerate(raw):
        md = md.replace(f"RAWBLOCK{n}X", block)
    # A bare URL on its own line becomes a clickable link.
    md = re.sub(r"(?m)^(https?://\S+?)(\s*\\?)$", r"<\1>\2", md)
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"
    return md


def relink(md, where, known_paths):
    """Make site links root-relative (via relative_url) and flag links to dropped pages."""
    def repl(m):
        path = m.group(1) or "/"
        if not path.startswith("/wp-content/"):
            clean = path.split("#")[0].split("?")[0]
            if not clean.endswith("/") and "." not in clean.rsplit("/", 1)[-1]:
                clean += "/"
            if clean not in known_paths:
                note(where, f"links to {path}, which is not on the new site")
        return "{{ '" + path + "' | relative_url }}"

    return re.sub(SITE_RE + r"(/[^\s)\"'<>\]]*)?", repl, md)


# ---------------------------------------------------------------- output
def write(path, front, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    fm = yaml.safe_dump(front, allow_unicode=True, sort_keys=False, width=1000)
    path.write_text(f"---\n{fm}---\n\n{body}", encoding="utf-8")


def main():
    items = load(sys.argv[1])
    attachments = {i["id"]: i["attachment_url"] for i in items if i["type"] == "attachment"}
    posts = [i for i in items if i["type"] == "post" and i["status"] == "publish"]
    pages = {urlparse(i["link"]).path: i for i in items if i["type"] == "page" and i["status"] == "publish"}

    known = set(KEEP_PAGES) | CUSTOM_PAGES | {HOME_PATH} | {urlparse(p["link"]).path for p in posts}
    if any((ROOT / "_posts").glob("*.md")) and "--force" not in sys.argv:
        sys.exit("_posts/ already has content (possibly hand-edited). Re-run with --force "
                 "to regenerate everything from the export and lose those edits.")
    for d in ("_posts", "_pages"):
        for f in (ROOT / d).glob("*.md"):
            f.unlink()

    def body(item, where):
        c = convert_shortcodes(item["content"], where, attachments)
        c = youtube(autop(c))
        return relink(to_markdown(c), where, known)

    for p in posts:
        path = urlparse(p["link"]).path
        slug = p["slug"] or path.strip("/").rsplit("/", 1)[-1]
        front = {"layout": "post", "title": html.unescape(p["title"]),
                 "date": p["date"], "permalink": path}
        write(ROOT / "_posts" / f"{p['date'][:10]}-{slug}.md", front, body(p, path))

    for path in sorted(KEEP_PAGES):
        p = pages[path]
        name = path.strip("/").replace("/", "-")
        front = {"layout": "page", "title": html.unescape(p["title"]), "permalink": path}
        write(ROOT / "_pages" / f"{name}.md", front, body(p, path))

    home = pages[HOME_PATH]
    write(ROOT / "index.md", {"layout": "home", "title": "Home", "permalink": "/"},
          body(home, HOME_PATH))

    log = ROOT / "tools" / "conversion-report.log"
    log.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"posts: {len(posts)}, pages: {len(KEEP_PAGES)} + home")
    print(f"skipped pages: {sorted(set(pages) - KEEP_PAGES - CUSTOM_PAGES - {HOME_PATH})}")
    print(f"{len(report)} items in {log.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
