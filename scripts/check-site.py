#!/usr/bin/env python3
"""Structural self-check for the China Ground Services static site.

Validates, with no network access:
  * every *.html file has parseable <script type="application/ld+json"> blocks,
    and any FAQPage block matches the visible .faq-item elements (count, question
    text and answer text);
  * every page below home and 404 carries a breadcrumb whose last item is the
    current page (no link) and whose earlier items are all links, mirrored by a
    BreadcrumbList structured-data block of the same length;
  * the home page carries Organization and WebSite entities whose url matches
    its canonical link;
  * every service page carries exactly one Service entity whose @id derives from
    its canonical URL, whose provider is this site's organisation, and which
    declares an offer;
  * the contact page carries the enquiry form and loads its script;
  * meta invariants: color-scheme, Open Graph title/description, og:url == canonical,
    twitter:card, title and description lengths;
  * every page loads the scroll-reveal script, exposes the full main navigation,
    and every local href/src (plus srcset candidates) resolves to an existing file;
  * accessibility/structure invariants: exactly one <h1>, no heading-level skips,
    non-empty img alt + explicit dimensions, no empty link text, exactly one
    <main> landmark whose skip-link target exists, and a non-empty html lang;
  * inventory coverage: the services hub lists every service page, llms.txt lists
    every service with a resolving link, and config/site.json pending tasks are
    summarised (reported, not failed).

Exit code 0 = clean, 1 = problems found. Usage: python scripts/check-site.py [-v]
"""
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"scripts", "config"}
LD_RE = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
LINK_RE = re.compile(r'(?:href|src)="([^"]+)"')
EXTERNAL = ("http://", "https://", "#", "mailto:", "tel:", "data:")
NAV_LINKS = ["/", "/services/", "/how-it-works/", "/about/", "/trust/", "/contact/"]


def depth_of(rel):
    """Directory depth of a site path relative to the web root."""
    parts = [p for p in rel.strip("/").split("/") if p]
    if parts:
        parts = parts[:-1]
    return len(parts)


def to_rel(url, depth):
    """Root-relative URL -> relative URL for a page at the given depth."""
    if url == "/":
        return "./" if depth == 0 else "../" * depth
    tail = url.lstrip("/")
    if depth == 0:
        return tail
    return "../" * depth + tail


def norm_text(s):
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("’", "'").replace("‘", "'")
    s = s.replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip()


def resolve(base_dir, target):
    path = target.split("#")[0].split("?")[0]
    if not path:
        return None
    if path.startswith("/"):
        return os.path.join(ROOT, path.lstrip("/"))
    return os.path.normpath(os.path.join(base_dir, path))


def service_slugs():
    base = os.path.join(ROOT, "services")
    if not os.path.isdir(base):
        return set()
    return {n for n in os.listdir(base)
            if os.path.isdir(os.path.join(base, n))}


def check_inventories(problems):
    """The services hub and llms.txt must cover every service directory."""
    hub = os.path.join(ROOT, "services", "index.html")
    actual = service_slugs()
    if os.path.exists(hub):
        linked = set(re.findall(r'href="(?:\.\./)*services/([a-z0-9-]+)/"', open(hub, encoding="utf-8").read()))
        missing, extra = actual - linked, linked - actual
        if missing:
            problems.append(f"/services/index.html: hub missing entries for {sorted(missing)}")
        if extra:
            problems.append(f"/services/index.html: hub links unknown slugs {sorted(extra)}")

    llms_path = os.path.join(ROOT, "llms.txt")
    if os.path.exists(llms_path):
        src = open(llms_path, encoding="utf-8").read()
        for url in re.findall(r"\((/[^)]+)\)", src):
            target = resolve(ROOT, url.split("#")[0])
            if target is None or not os.path.exists(target):
                problems.append(f"llms.txt: broken internal link {url}")
        listed = set(re.findall(r"\((?:https?://[^)]+)?/services/([a-z0-9-]+)/\)", src))
        if actual - listed:
            problems.append(f"llms.txt: missing services {sorted(actual - listed)}")
        if listed - actual:
            problems.append(f"llms.txt: unknown services {sorted(listed - actual)}")


def check_todos():
    """Report (do not fail) the pending configuration tasks."""
    path = os.path.join(ROOT, "config", "site.json")
    try:
        cfg = json.load(open(path, encoding="utf-8"))
    except Exception as exc:
        print(f"config/site.json unreadable ({str(exc)[:60]})")
        return
    todos = cfg.get("todo") or []
    print(f"pending_config_tasks={len(todos)}")
    for item in todos:
        print("  ~ " + item)


def main():
    verbose = "-v" in sys.argv
    problems = []
    html_files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.endswith(".html"):
                html_files.append(os.path.join(dirpath, name))

    total_blocks = total_faq = total_visible_faq = 0
    total_breadcrumbs = total_breadcrumb_ld = total_entities = total_services = 0
    total_links = total_imgs = 0
    site_name = ""
    try:
        site_name = json.load(open(os.path.join(ROOT, "config", "site.json"), encoding="utf-8")).get("name", "")
    except Exception:
        pass

    for path in sorted(html_files):
        rel = "/" + os.path.relpath(path, ROOT).replace("\\", "/")
        src = open(path, encoding="utf-8").read()
        bc = []
        items = []

        blocks = LD_RE.findall(src)
        total_blocks += len(blocks)
        faq_ld_count = 0
        parsed = []
        for block in blocks:
            try:
                data = json.loads(block)
            except Exception as exc:
                problems.append(f"{rel}: JSON-LD parse failed ({str(exc)[:60]})")
                continue
            parsed.append(data)
            if isinstance(data, dict) and data.get("@type") == "FAQPage":
                n = len(data.get("mainEntity", []))
                total_faq += n
                faq_ld_count += n
                if n < 1:
                    problems.append(f"{rel}: FAQPage has {n} questions (expected at least 1)")

        visible_faq = len(re.findall(r'class="faq-item"', src))
        total_visible_faq += visible_faq
        if faq_ld_count and faq_ld_count != visible_faq:
            problems.append(
                f"{rel}: visible .faq-item={visible_faq} but FAQPage mainEntity={faq_ld_count}")

        vis_items = re.findall(r'<details class="faq-item">(.*?)</details>', src, re.S)
        idx = 0
        for d in parsed:
            if not (isinstance(d, dict) and d.get("@type") == "FAQPage"):
                continue
            for q in d.get("mainEntity", []):
                if idx >= len(vis_items):
                    break
                v = vis_items[idx]
                idx += 1
                sum_m = re.search(r"<summary>(.*?)</summary>", v, re.S)
                q_name = norm_text(q.get("name", ""))
                if sum_m and q_name != norm_text(sum_m.group(1)):
                    problems.append(f"{rel}: FAQ summary != JSON-LD name: {sum_m.group(1)[:40]!r}")
                ans = norm_text((q.get("acceptedAnswer") or {}).get("text", ""))
                body = norm_text(re.sub(r"<summary>.*?</summary>", " ", v, flags=re.S))
                if ans and ans not in body:
                    problems.append(f"{rel}: FAQ answer text missing from visible item: {ans[:50]!r}")

        title_m = re.search(r"<title>(.*?)</title>", src, re.S)
        desc_m = re.search(r'<meta name="description" content="(.*?)">', src, re.S)
        if title_m:
            tl = len(title_m.group(1))
            if not 10 <= tl <= 72:
                problems.append(f"{rel}: title length {tl} outside 10..72")
        if desc_m:
            dl = len(desc_m.group(1))
            if not 70 <= dl <= 165:
                problems.append(f"{rel}: description length {dl} outside 70..165")
        og_title = re.search(r'<meta property="og:title" content="(.*?)">', src)
        og_desc = re.search(r'<meta property="og:description" content="(.*?)">', src)
        if title_m and og_title and html.unescape(title_m.group(1)) != html.unescape(og_title.group(1)):
            problems.append(f"{rel}: og:title != <title>")
        if desc_m and og_desc and html.unescape(desc_m.group(1)) != html.unescape(og_desc.group(1)):
            problems.append(f"{rel}: og:description != meta description")
        og_url = re.search(r'<meta property="og:url" content="(.*?)">', src)
        canon_m = re.search(r'<link rel="canonical" href="(.*?)">', src)
        if 'name="color-scheme"' not in src:
            problems.append(f"{rel}: missing color-scheme meta")
        if not og_title or not og_title.group(1).strip():
            problems.append(f"{rel}: missing og:title")
        if not og_desc or not og_desc.group(1).strip():
            problems.append(f"{rel}: missing og:description")
        if not og_url:
            problems.append(f"{rel}: missing og:url")
        elif canon_m and og_url.group(1) != canon_m.group(1):
            problems.append(f"{rel}: og:url={og_url.group(1)} != canonical={canon_m.group(1)}")
        if 'name="twitter:card"' not in src:
            problems.append(f"{rel}: missing twitter:card")

        if rel not in ("/", "/index.html", "/404.html"):
            bc = re.findall(r'<nav class="breadcrumbs[^"]*".*?</nav>', src, re.S)
            if len(bc) != 1:
                problems.append(f"{rel}: expected exactly 1 breadcrumb nav, found {len(bc)}")
            else:
                total_breadcrumbs += 1
                items = re.findall(r"<li[^>]*>.*?</li>", bc[0], re.S)
                links = re.findall(r"<a [^>]*>", bc[0])
                if len(items) < 2 or len(links) != len(items) - 1:
                    problems.append(
                        f"{rel}: breadcrumb items={len(items)} links={len(links)} (need one unlinked current page)")
                if 'aria-current="page"' not in items[-1]:
                    problems.append(f"{rel}: breadcrumb last item is not the current page")

        types = [d.get("@type") for d in parsed if isinstance(d, dict)]

        m = re.match(r"^/services/([a-z0-9-]+)/index\.html$", rel)
        if m:
            svcs = [d for d in parsed if isinstance(d, dict) and d.get("@type") == "Service"]
            if len(svcs) != 1:
                problems.append(f"{rel}: expected exactly 1 Service block, found {len(svcs)}")
            else:
                total_services += 1
                svc = svcs[0]
                expected_id = (canon_m.group(1).rstrip("/") + "/#service") if canon_m else None
                if expected_id and svc.get("@id") != expected_id:
                    problems.append(f"{rel}: Service @id={svc.get('@id')} != {expected_id}")
                prov = svc.get("provider") or {}
                if site_name and prov.get("name") != site_name:
                    problems.append(f"{rel}: Service provider={prov.get('name')!r} != site name {site_name!r}")
                if not svc.get("offers"):
                    problems.append(f"{rel}: Service has no offers")

        if rel in ("/", "/index.html"):
            missing = [t for t in ("Organization", "WebSite") if t not in types]
            if missing:
                problems.append(f"{rel}: missing site entities {missing}")
            else:
                total_entities += 1
                ws = next(d for d in parsed if isinstance(d, dict) and d.get("@type") == "WebSite")
                if canon_m and ws.get("url") != canon_m.group(1):
                    problems.append(f"{rel}: WebSite url != canonical")

        if bc:
            if "BreadcrumbList" not in types:
                problems.append(f"{rel}: breadcrumb nav has no BreadcrumbList block")
            else:
                total_breadcrumb_ld += 1
                bl = next(d for d in parsed if isinstance(d, dict) and d.get("@type") == "BreadcrumbList")
                elems = bl.get("itemListElement", [])
                if len(elems) != len(items):
                    problems.append(
                        f"{rel}: BreadcrumbList items={len(elems)} but visible breadcrumb items={len(items)}")
                elif canon_m and elems[-1].get("item") != canon_m.group(1):
                    problems.append(f"{rel}: BreadcrumbList last item != canonical")

        if rel == "/contact/index.html":
            if 'id="inquiry-form"' not in src:
                problems.append(f"{rel}: missing enquiry form #inquiry-form")
            if to_rel("/assets/js/inquiry.js", depth_of(rel)) not in src:
                problems.append(f"{rel}: missing inquiry.js")

        if to_rel("/assets/js/reveal.js", depth_of(rel)) not in src:
            problems.append(f"{rel}: missing scroll-reveal script")

        nav = re.search(r'<nav class="site-nav"[^>]*>(.*?)</nav>', src, re.S)
        if not nav:
            problems.append(f"{rel}: missing main site-nav")
        else:
            hrefs = set(re.findall(r'href="([^"]+)"', nav.group(1)))
            expected = {to_rel(link, depth_of(rel)) for link in NAV_LINKS}
            missing = expected - hrefs
            if missing:
                problems.append(f"{rel}: main nav missing links {sorted(missing)}")

        h1_count = len(re.findall(r"<h1[\s>]", src))
        if h1_count != 1:
            problems.append(f"{rel}: {h1_count} <h1> elements (expected 1)")
        mains = re.findall(r"<main\b[^>]*>", src)
        if len(mains) != 1:
            problems.append(f"{rel}: {len(mains)} <main> landmarks (expected 1)")
        for skip in re.findall(r'<a class="skip-link"[^>]*href="#([^"]+)"', src):
            if f'id="{skip}"' not in src:
                problems.append(f"{rel}: skip-link target #{skip} has no matching id")
        html_tag = re.search(r"<html\b[^>]*>", src)
        if not html_tag or not re.search(r'lang="[A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*"', html_tag.group(0)):
            problems.append(f"{rel}: <html> missing a non-empty lang attribute")
        main_m = re.search(r"<main[^>]*>(.*?)</main>", src, re.S)
        if main_m:
            levels = [int(x) for x in re.findall(r"<h([1-6])[\s>]", main_m.group(1))]
            if not levels or levels[0] != 1:
                problems.append(f"{rel}: content does not start with an <h1>")
            else:
                for a, b in zip(levels, levels[1:]):
                    if b > a + 1:
                        problems.append(f"{rel}: heading level skips h{a} -> h{b}")
                        break
        for tag in re.findall(r"<img\b[^>]*>", src):
            total_imgs += 1
            if not re.search(r'alt="[^"]+"', tag):
                problems.append(f"{rel}: <img> without a non-empty alt")
            if 'width="' not in tag or 'height="' not in tag:
                problems.append(f"{rel}: <img> without explicit width/height")
        for m in re.finditer(r"<a\b[^>]*href=\"[^\"]*\"[^>]*>\s*</a>", src):
            problems.append(f"{rel}: empty link text")

        for match in LINK_RE.findall(src):
            url = match
            if url.startswith(EXTERNAL):
                continue
            total_links += 1
            target = resolve(os.path.dirname(path), url)
            if target is None:
                continue
            if not os.path.exists(target):
                problems.append(f"{rel}: broken local link -> {url}")

        for ss in re.findall(r'srcset="([^"]+)"', src):
            for part in ss.split(","):
                url = part.strip().split(" ")[0]
                if not url or url.startswith(EXTERNAL) or url.startswith("data:"):
                    continue
                target = resolve(os.path.dirname(path), url)
                if target is None:
                    continue
                if not os.path.exists(target):
                    problems.append(f"{rel}: broken srcset image -> {url}")

        if verbose:
            print(f"{rel}  ld={len(blocks)}")

    check_inventories(problems)

    print(f"pages={len(html_files)} ld_blocks={total_blocks} faq_questions={total_faq} "
          f"visible_faq_items={total_visible_faq} breadcrumb_pages={total_breadcrumbs} "
          f"breadcrumb_ld_pages={total_breadcrumb_ld} entity_pages={total_entities} "
          f"service_pages={total_services} local_links={total_links} images={total_imgs} "
          f"problems={len(problems)}")
    for item in problems:
        print("  ! " + item)
    check_todos()
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
