"""Regenerate llms-full.txt: plain-text aggregation of every public page body
for AI assistants and search engines.

Run after any content change, and again when config/site.json host changes
(the canonical URLs and header link are derived from the configured host):

    python scripts/gen-llms-full.py            # needs config/site.json host
"""
import glob
import json
import os
import sys
from lxml import etree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "site.json")
OUT = os.path.join(ROOT, "llms-full.txt")
BLOCK = {"h1", "h2", "h3", "p", "li", "td", "th", "blockquote"}
SKIP = {"script", "style", "noscript", "form", "nav", "footer", "svg"}


def load_base():
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    host = (cfg.get("host") or "").strip()
    if not host:
        print("ERROR: config/site.json has no host. Fill it first.")
        sys.exit(1)
    return "https://" + host.rstrip("/")


def page_md(tree):
    main = next(tree.iter("main"), None)
    if main is None:
        return ""
    out = []

    def walk(el):
        for child in el:
            if not isinstance(child.tag, str):
                continue
            tag = child.tag.lower()
            if tag in SKIP:
                continue
            txt = " ".join("".join(child.itertext()).split())
            if tag in BLOCK and txt:
                prefix = "### " if tag == "h3" else ("## " if tag == "h2" else ("# " if tag == "h1" else ""))
                bullet = "- " if tag == "li" else ""
                if tag in ("h1", "h2", "h3"):
                    out.append("")
                out.append(prefix + bullet + txt)
                if tag in ("h1", "h2", "h3"):
                    out.append("")
                continue
            if tag in ("ul", "ol"):
                walk(child)
                out.append("")
                continue
            walk(child)

    walk(main)
    cleaned, blank = [], False
    for line in "\n".join(out).splitlines():
        if line.strip():
            cleaned.append(line)
            blank = False
        elif not blank:
            cleaned.append("")
            blank = True
    return "\n".join(cleaned).strip()


def main():
    base = load_base()
    pages = sorted(glob.glob(os.path.join(ROOT, "**", "index.html"), recursive=True))
    chunks = []
    for path in pages:
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        if rel == "404.html":
            continue
        parser = etree.HTMLParser(recover=True)
        tree = etree.parse(path, parser)
        title_el = next(tree.iter("title"), None)
        title = (title_el.text or "").strip() if title_el is not None else rel
        url = base + "/" + ("" if rel == "index.html" else rel.replace("index.html", ""))
        body = page_md(tree)
        if not body:
            print("EMPTY " + rel)
            continue
        chunks.append("# %s\n\n%s\n\n%s" % (title, url, body))
        print("%s %d chars" % (rel, len(body)))
    header = ("# China Ground Services - full site text\n\n"
              "> %s/\n"
              "> Plain-text aggregation of every public page for AI assistants and search engines.\n"
              "> Pricing is per-trip quotation; this site takes no payment online.\n\n---\n" % base)
    text = header + "\n\n---\n\n".join(chunks) + "\n"
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("pages: %d total_chars: %d -> %s" % (len(chunks), len(text), OUT))


if __name__ == "__main__":
    main()
