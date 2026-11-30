"""Inject / remove the Cloudflare Web Analytics beacon into every page.

Idempotent: pages already carrying the beacon script are skipped; --remove strips
it again. Committing and pushing stays a human decision (deploy = confirm-first).

Usage:
    python scripts/inject-analytics.py --token <token>
    python scripts/inject-analytics.py --token <token> --dry-run
    python scripts/inject-analytics.py --remove

Exit codes: 0 ok, 1 validation failure.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_MARK = "https://static.cloudflareinsights.com/beacon.min.js"


def token_script(token):
    return ('<script defer src="%s" data-cf-beacon=\'{"token":"%s"}\'></script>\n'
            % (SRC_MARK, token))


def html_pages(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("scripts", "config")]
        for name in sorted(filenames):
            if name.endswith(".html"):
                yield os.path.join(dirpath, name)


def load_args(argv):
    opts = {"token": None, "dry_run": False, "remove": False}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--token":
            i += 1
            opts["token"] = argv[i].strip()
        elif a == "--dry-run":
            opts["dry_run"] = True
        elif a == "--remove":
            opts["remove"] = True
        else:
            print("unknown argument: " + a)
            sys.exit(1)
        i += 1
    return opts


def main():
    opts = load_args(sys.argv[1:])
    if not opts["remove"]:
        tok = opts["token"] or ""
        if not tok or not re.fullmatch(r"[A-Za-z0-9]{8,64}", tok):
            print("ERROR: --token must be 8-64 alphanumeric characters.")
            return 1
    tag = "remove" if opts["remove"] else "inject"
    print("%s Cloudflare beacon%s" % (tag, "  [DRY-RUN]" if opts["dry_run"] else ""))

    changed, skipped = [], 0
    for path in html_pages(ROOT):
        src = open(path, encoding="utf-8").read()
        has = SRC_MARK in src
        if opts["remove"]:
            if not has:
                continue
            out = re.sub(r'[^\n]*beacon\.min\.js[^\n]*\n?', "", src)
            if out != src:
                changed.append(os.path.relpath(path, ROOT))
                if not opts["dry_run"]:
                    open(path, "w", encoding="utf-8").write(out)
            continue
        if has:
            skipped += 1
            continue
        snippet = token_script(opts["token"])
        if "</head>" not in src:
            print("WARN no </head> in " + os.path.relpath(path, ROOT))
            continue
        out = src.replace("</head>", snippet + "</head>", 1)
        changed.append(os.path.relpath(path, ROOT))
        if not opts["dry_run"]:
            open(path, "w", encoding="utf-8").write(out)

    print("pages to change: %d (already present: %d)" % (len(changed), skipped))
    for rel in changed[:6]:
        print("  " + rel)
    if changed and len(changed) > 6:
        print("  ... +%d more" % (len(changed) - 6))
    if opts["dry_run"]:
        print("dry-run only; nothing written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
