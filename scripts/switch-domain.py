"""Domain switch driver for China Ground Services.

Runs the exact runbook sequence (drafts/launch-runbook.md section C) locally:
changes config host, repoints every absolute URL to the new domain, regenerates
llms-full.txt / sitemap.xml / robots.txt, then runs the offline site checker.
Committing and pushing stays a human decision (deploy = confirm-first).

Usage:
    python scripts/switch-domain.py --new-host chinaground.travel
    python scripts/switch-domain.py --new-host chinaground.travel --dry-run
    python scripts/switch-domain.py --new-host x --old-host y --skip-check

Exit codes: 0 ok (or dry-run clean), 1 validation failure.
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "site.json")
SITE_FILES = [
    "404.html", "index.html", "llms.txt", "llms-full.txt",
    "robots.txt", "sitemap.xml",
    "about/index.html", "contact/index.html", "how-it-works/index.html",
    "services/index.html", "services/airport-transfer/index.html",
    "services/china-travel-agency/index.html",
    "services/custom-itinerary/index.html", "services/esim-and-sim/index.html",
    "services/greater-bay-area/index.html", "services/private-guide/index.html",
    "services/shenzhen-private-car/index.html", "services/transit-240h/index.html",
    "trust/index.html",
]


def load_args(argv):
    opts = {"new_host": None, "old_host": None, "dry_run": False, "skip_check": False}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--new-host":
            i += 1
            opts["new_host"] = argv[i].strip()
        elif a == "--old-host":
            i += 1
            opts["old_host"] = argv[i].strip()
        elif a == "--dry-run":
            opts["dry_run"] = True
        elif a == "--skip-check":
            opts["skip_check"] = True
        else:
            print("unknown argument: " + a)
            sys.exit(1)
        i += 1
    return opts


def main():
    opts = load_args(sys.argv[1:])
    if not opts["new_host"]:
        print("ERROR: --new-host is required.")
        return 1
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    current = (cfg.get("host") or "").strip()
    old_host = opts["old_host"] or current
    new_host = opts["new_host"].rstrip("/")
    if new_host == current:
        print("ERROR: new host equals current host (%s). Nothing to do." % current)
        return 1
    if "://" in new_host or "/" in new_host:
        print("ERROR: host must be a bare domain (e.g. chinaground.travel), got: " + new_host)
        return 1
    print("switch: %s -> %s%s" % (old_host, new_host, "  [DRY-RUN]" if opts["dry_run"] else ""))

    if opts["dry_run"]:
        # Report what would change, without touching anything.
        canon_re = re.compile(r'<link rel="canonical" href="([^"]+)"')
        files = SITE_FILES
        changed = []
        for rel in files:
            path = os.path.join(ROOT, rel.replace("/", os.sep))
            if not os.path.exists(path):
                continue
            src = open(path, encoding="utf-8").read()
            m = canon_re.search(src)
            if m and old_host in m.group(1):
                changed.append((rel, m.group(1), m.group(1).replace(old_host, new_host)))
        print("files that would be rewritten: %d" % len(changed))
        for rel, before, after in changed[:5]:
            print("  %s\n    - %s\n    + %s" % (rel, before, after))
        print("then: build-sitemap.py + gen-llms-full.py regenerate sitemap/robots/llms-full.")
        return 0

    cfg["host"] = new_host
    with open(CONFIG, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("config host updated")

    def run(script, extra=None):
        cmd = [sys.executable, os.path.join(ROOT, "scripts", script)] + (extra or [])
        r = subprocess.run(cmd)
        if r.returncode != 0:
            print("ERROR: %s failed (exit %d)" % (script, r.returncode))
            sys.exit(1)

    run("build-sitemap.py", ["--old-host", old_host])
    run("gen-llms-full.py")

    # Post-switch verification: no stale host anywhere in tracked outputs.
    stale = []
    for rel in SITE_FILES:
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        if os.path.exists(path):
            src = open(path, encoding="utf-8").read()
            if old_host in src:
                stale.append(rel)
    if stale:
        print("ERROR: old host still present in: %s" % ", ".join(stale))
        return 1
    print("verified: no '%s' residue in site outputs" % old_host)

    if not opts["skip_check"]:
        run("check-site.py")

    print("NEXT: review the diff, commit, push (deploy is confirm-first).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
