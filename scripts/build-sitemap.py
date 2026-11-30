#!/usr/bin/env python3
"""Finalise the site for deployment and emit robots.txt / sitemap.xml.

Usage:
    python scripts/build-sitemap.py            # needs config/site.json host; absolutises
                                              # canonical/og:url/JSON-LD paths, writes
                                              # robots.txt + sitemap.xml at site root
    python scripts/build-sitemap.py --old-host <previous host>
                                              # domain switch: also repoint URLs that
                                              # still carry the previous host
    python scripts/build-sitemap.py --check    # validate config and page inventory only

Canonical links and Open Graph URLs start life as root-relative paths so the tree can
be previewed before a domain exists. Once the host is configured, this script rewrites
them to absolute https URLs (idempotently), then generates the sitemap. Absolute URLs
are only rewritten when their authority matches the current host (or the explicit
--old-host during a switch); third-party links are never touched.
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "site.json")
EXCLUDE = {"404.html"}


def load_config():
    with open(CONFIG, encoding="utf-8") as fh:
        return json.load(fh)


def discover_pages():
    pages = []
    for dirpath, _dirnames, filenames in os.walk(ROOT):
        rel_dir = os.path.relpath(dirpath, ROOT).replace("\\", "/")
        if rel_dir.startswith(("scripts", "config")):
            continue
        for name in sorted(filenames):
            if name != "index.html" or name in EXCLUDE:
                continue
            rel = name if rel_dir == "." else rel_dir + "/" + name
            rel = rel.replace("index.html", "")
            pages.append("/" + rel.strip("/"))
    pages.append("/")
    seen = set()
    ordered = []
    for p in pages:
        if p not in seen:
            seen.add(p)
            ordered.append(p)
    return sorted(ordered)


def build(host, lastmod):
    urls = []
    for path in discover_pages():
        p = path if path == "/" else path.rstrip("/") + "/"
        loc = "https://" + host.rstrip("/") + p
        urls.append((loc, lastmod))
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, mod in urls:
        sitemap.append("  <url>")
        sitemap.append("    <loc>%s</loc>" % loc)
        sitemap.append("    <lastmod>%s</lastmod>" % mod)
        sitemap.append("  </url>")
    sitemap.append("</urlset>")
    robots = ["User-agent: *", "Allow: /",
              "", "Sitemap: https://%s/sitemap.xml" % host.rstrip("/")]
    return "\n".join(sitemap) + "\n", "\n".join(robots) + "\n"


def _repoint(raw, base, known_paths, authorities):
    """Return `raw` repointed at `base`, or None when it must be left alone.
    Relative paths are always repointed. Absolute URLs are only touched when
    their authority is explicitly trusted (current host, plus the previous
    host during a domain switch) AND their path matches a known page/resource,
    which keeps third-party links (e.g. a sister site on another GitHub
    account) from being hijacked."""
    if not (raw.startswith("http://") or raw.startswith("https://")):
        return base + raw
    body = raw.split("://", 1)[1]
    auth = body.split("/", 1)[0].lower()
    if auth not in authorities:
        return None
    idx = body.find("/")
    while idx != -1:
        rem = body[idx:]
        core = rem.split("#", 1)[0].split("?", 1)[0]
        norm = core.rstrip("/") or "/"
        if norm in known_paths or norm.startswith("/assets/"):
            return base + rem
        idx = body.find("/", idx + 1)
    return None


def _make_abs(base, known_paths, authorities):
    """Build a rewrite function for canonical/og/JSON-LD captures (3 groups)."""
    def fix(m):
        new = _repoint(m.group(2), base, known_paths, authorities)
        if new is None:
            return m.group(0)
        return m.group(1) + new + m.group(3)
    return fix


def known_paths():
    """Canonical path slugs that belong to this site: every page plus root-level
    files that may be referenced from meta/JSON-LD/llms.txt (404, llms.txt,
    llms-full.txt, sitemap, robots)."""
    known = set()
    for p in discover_pages():
        known.add(p.rstrip("/") or "/")
    known.update({"/404.html", "/llms.txt", "/llms-full.txt",
                  "/sitemap.xml", "/robots.txt"})
    return known


def _authorities(host, old_host):
    auth = {host.split("/")[0].lower()}
    if old_host:
        auth.add(old_host.split("/")[0].lower())
    return auth


def absolutize(root, host, old_host=None):
    """Rewrite canonical hrefs, og:url contents and JSON-LD url-like values to
    the configured host. Handles both root-relative paths and already-absolutised
    URLs; pass `old_host` (previous config host) when switching domains.
    Idempotent for the same host; third-party URLs are never touched."""
    base = "https://" + host.rstrip("/")
    fix = _make_abs(base, known_paths(), _authorities(host.rstrip("/"), old_host))
    canonical_re = re.compile(r'(<link rel="canonical" href=")([^"]*)(">)')
    og_re = re.compile(r'(<meta property="og:url" content=")([^"]*)(">)')
    img_re = re.compile(r'(<meta (?:property="og:image"|name="twitter:image") content=")'
                        r'([^"]*)(">)')
    ld_key_re = re.compile(r'("(?:url|item|@id|mainEntityOfPage|logo)":\s*")([^"]*)(")')
    changed = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("scripts", "config")]
        for name in sorted(filenames):
            if not name.endswith(".html"):
                continue
            path = os.path.join(dirpath, name)
            src = open(path, encoding="utf-8").read()
            orig = src
            src = canonical_re.sub(fix, src)
            src = og_re.sub(fix, src)
            src = img_re.sub(fix, src)
            src = ld_key_re.sub(fix, src)
            if src != orig:
                open(path, "w", encoding="utf-8").write(src)
                changed += 1
    return changed


def absolutize_llms(root, base, authorities):
    """Links inside llms.txt must point at the configured host. Accepts both
    root-relative `(path)` and already-absolute `(https://...) forms so a domain
    switch re-points them; idempotent for the same host. Third-party links
    (other authorities) are left untouched."""
    path = os.path.join(root, "llms.txt")
    if not os.path.exists(path):
        return 0
    known = known_paths()

    def fix(m):
        new = _repoint(m.group(1), base, known, authorities)
        if new is None:
            return "(" + m.group(1) + ")"
        return "(" + new + ")"

    src = open(path, encoding="utf-8").read()
    out = re.sub(r"\((https?://[^)#]+|/[^)#]+)\)", fix, src)
    if out != src:
        open(path, "w", encoding="utf-8").write(out)
        return 1
    return 0


def main():
    cfg = load_config()
    host = (cfg.get("host") or "").strip()
    check_only = "--check" in sys.argv
    pages = discover_pages()
    print("pages discovered: %d" % len(pages))
    for p in pages:
        print("  " + p)
    if check_only:
        if not host:
            print("config host is EMPTY - fill config/site.json before generating.")
        return 0
    if not host:
        print("ERROR: config/site.json has no host. Fill it first.")
        return 1
    old_host = None
    if "--old-host" in sys.argv:
        i = sys.argv.index("--old-host")
        if i + 1 < len(sys.argv):
            old_host = sys.argv[i + 1].strip()
    auth = _authorities(host, old_host)
    changed = absolutize(ROOT, host, old_host)
    print("absolutised canonical/og:url/json-ld on %d pages" % changed)
    llms_changed = absolutize_llms(ROOT, base="https://" + host.rstrip("/"), authorities=auth)
    if llms_changed:
        print("absolutised llms.txt links")
    sitemap_xml, robots_txt = build(host, cfg.get("lastmod", "2026-11-27"))
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as fh:
        fh.write(sitemap_xml)
    with open(os.path.join(ROOT, "robots.txt"), "w", encoding="utf-8") as fh:
        fh.write(robots_txt)
    ET.fromstring(sitemap_xml)
    print("wrote sitemap.xml (%d urls) and robots.txt" % len(discover_pages()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
