"""Curated GitHub internship lists (open/closed is maintained by their communities)."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from .http import get

RAW = "https://raw.githubusercontent.com"

JSON_LISTS = [
    # (name, repo, branch, path)
    ("Simplify", "SimplifyJobs/Summer2027-Internships", "dev", ".github/scripts/listings.json"),
    ("vanshb03", "vanshb03/Summer2027-Internships", "dev", ".github/scripts/listings.json"),
]
# Used only to discover company job boards (not as postings): new-grad lists know many more companies.
DISCOVERY_ONLY = [
    ("Simplify new-grad", "SimplifyJobs/New-Grad-Positions", "dev", ".github/scripts/listings.json"),
]
MD_LISTS = [
    ("speedyapply", "speedyapply/2027-SWE-College-Jobs", "main", "INTERN_INTL.md"),
]


def _fetch_raw(repo, branch, path):
    for br in (branch, "main", "master", "dev"):
        r = get(f"{RAW}/{repo}/{br}/{path}", timeout=60)
        if r is not None and r.status_code == 200:
            return r
    return None


def _ts(v):
    if v is None:
        return None
    try:
        return datetime.fromtimestamp(int(v), tz=timezone.utc).date().isoformat()
    except Exception:
        return None


def fetch_json_lists(health: dict) -> tuple[list[dict], list[str], set[str]]:
    """Returns (postings, all_urls_for_discovery, ok_sources)."""
    postings, urls, ok = [], [], set()
    for name, repo, br, path in JSON_LISTS + DISCOVERY_ONLY:
        r = _fetch_raw(repo, br, path)
        if r is None:
            health.setdefault("errors", []).append(f"list {repo}: fetch failed")
            continue
        try:
            data = r.json()
        except Exception as e:
            health.setdefault("errors", []).append(f"list {repo}: bad json {e}")
            continue
        ok.add(name)
        health.setdefault("lists", {})[name] = len(data)
        for x in data:
            if x.get("url"):
                urls.append(x["url"])
            if (name, repo, br, path) in DISCOVERY_ONLY:
                continue
            if not x.get("active") or not x.get("is_visible", True):
                continue
            terms = x.get("terms") or ([x["season"]] if x.get("season") else [])
            postings.append({
                "source": name,
                "company": x.get("company_name", "").strip(),
                "title": x.get("title", "").strip(),
                "url": x["url"],
                "locations": x.get("locations") or [],
                "posted_at": _ts(x.get("date_posted")),
                "list_terms": terms,
                "list_category": x.get("category") or "",
                "sponsorship": x.get("sponsorship") or "",
            })
    return postings, urls, ok


_ROW = re.compile(r"^\|(.+)\|\s*$")
_A = re.compile(r'href="([^"]+)"')
_STRONG = re.compile(r"<strong>(.*?)</strong>")


def fetch_md_lists(health: dict) -> tuple[list[dict], set[str]]:
    postings, ok = [], set()
    for name, repo, br, path in MD_LISTS:
        r = _fetch_raw(repo, br, path)
        if r is None:
            health.setdefault("errors", []).append(f"list {repo}: fetch failed")
            continue
        ok.add(name)
        n = 0
        section = ""
        for line in r.text.splitlines():
            if line.startswith("### "):
                section = line[4:].strip()
            m = _ROW.match(line)
            if not m:
                continue
            cells = [c.strip() for c in m.group(1).split("|")]
            if len(cells) < 4 or cells[0] in ("Company", "---") or set(cells[0]) <= set("-: "):
                continue
            company = _STRONG.search(cells[0])
            company = re.sub(r"<[^>]+>", "", company.group(1) if company else cells[0]).strip()
            links = _A.findall(cells[3])
            if not links:
                continue  # closed postings have no apply link
            locs = re.split(r"<br\s*/?>|;|</?details>|</?summary>", cells[2])
            locs = [re.sub(r"<[^>]+>|\*\*", "", l).strip() for l in locs]
            postings.append({
                "source": name,
                "company": company,
                "title": re.sub(r"<[^>]+>", "", cells[1]).strip(),
                "url": links[0],
                "locations": [l for l in locs if l and not re.match(r"^\d+ locations?$", l, re.I)],
                "posted_at": None,
                "list_terms": [],
                "list_category": "Quant" if "quant" in section.lower() else "",
                "sponsorship": "",
            })
            n += 1
        health.setdefault("lists", {})[name] = n
    return postings, ok
