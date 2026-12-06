#!/usr/bin/env python3
"""Verify the OAuth branding pages are live and publicly readable."""
from __future__ import annotations

import sys
import urllib.error
import urllib.request

BASE = "https://sites.google.com/view/deep-explains-automation"
URLS = {
    "home": BASE,
    "privacy": f"{BASE}/privacy",
    "terms": f"{BASE}/terms",
}


def main() -> int:
    bad = 0
    for name, url in URLS.items():
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                body = r.read()
                code = r.status
        except urllib.error.HTTPError as e:
            code, body = e.code, b""
        except Exception as e:
            print(f"{name:8s} ERROR  {url}  ({type(e).__name__})")
            bad += 1
            continue
        ok = code == 200 and len(body) > 500
        print(f"{name:8s} {'OK ' if ok else 'FAIL'} {code} {len(body):6d}b  {url}")
        if not ok:
            bad += 1
    print()
    print("all pages public" if bad == 0 else f"{bad} page(s) need attention")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
