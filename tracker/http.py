from __future__ import annotations

import re
import threading
import time

import requests

UA = "Mozilla/5.0 (compatible; personal-internship-tracker/1.0; +https://github.com)"
_local = threading.local()
# hosts that rate-limit hard get a small concurrency cap
_HOST_LIMITS = {"apply.workable.com": threading.Semaphore(3), "api.smartrecruiters.com": threading.Semaphore(8)}


def last_status():
    return getattr(_local, "status", None)


def session() -> requests.Session:
    s = getattr(_local, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": UA, "Accept": "application/json, text/plain, */*"})
        _local.s = s
    return s


_LOCK = threading.Lock()


def _sem_for(host):
    # Workday tenants share servers (wd1, wd3, wd5, ...), which rate-limit per client: cap per shard
    m = re.search(r"(wd\d+)\.myworkday(jobs|site)\.com$", host)
    key = m.group(1) if m else host
    if key not in _HOST_LIMITS and m:
        with _LOCK:
            _HOST_LIMITS.setdefault(key, threading.Semaphore(4))
    return _HOST_LIMITS.get(key)


def _req(method, url, retries=2, timeout=30, **kw):
    host = url.split("/")[2] if "//" in url else ""
    sem = _sem_for(host)
    if sem is not None and "workday" in host:
        retries = max(retries, 4)
    for attempt in range(retries + 1):
        try:
            if sem:
                with sem:
                    r = session().request(method, url, timeout=timeout, **kw)
            else:
                r = session().request(method, url, timeout=timeout, **kw)
            _local.status = r.status_code
            if r.status_code in (429, 502, 503, 504) and attempt < retries:
                ra = r.headers.get("Retry-After", "")
                time.sleep(min(30, int(ra)) if ra.isdigit() else 3 * (attempt + 1))
                continue
            return r
        except requests.RequestException:
            _local.status = "conn_error"
            if attempt < retries:
                time.sleep(1 + attempt)
                continue
            return None
    return None


def get(url, **kw):
    return _req("GET", url, **kw)


def post(url, **kw):
    return _req("POST", url, **kw)
