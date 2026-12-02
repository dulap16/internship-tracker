from __future__ import annotations

import threading
import time

import requests

UA = "Mozilla/5.0 (compatible; personal-internship-tracker/1.0; +https://github.com)"
_local = threading.local()


def session() -> requests.Session:
    s = getattr(_local, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": UA, "Accept": "application/json, text/plain, */*"})
        _local.s = s
    return s


def _req(method, url, retries=2, timeout=30, **kw):
    for attempt in range(retries + 1):
        try:
            r = session().request(method, url, timeout=timeout, **kw)
            if r.status_code in (429, 502, 503, 504) and attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            return r
        except requests.RequestException:
            if attempt < retries:
                time.sleep(1 + attempt)
                continue
            return None
    return None


def get(url, **kw):
    return _req("GET", url, **kw)


def post(url, **kw):
    return _req("POST", url, **kw)
