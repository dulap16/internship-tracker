"""Entry point: python -m tracker.run"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import yaml

from . import classify as C
from .http import get, last_status
from .sources_ats import FETCHERS, board_from_url, board_key, fetch_detail, posting_key, probe
from .sources_lists import fetch_json_lists, fetch_md_lists

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TODAY = date.today().isoformat()
NOW = datetime.now(timezone.utc).isoformat(timespec="seconds")
WORKERS = int(os.environ.get("TRACKER_WORKERS", "48"))
BOARD_BUDGET_S = int(os.environ.get("TRACKER_BOARD_BUDGET_S", str(50 * 60)))   # board fetching stops after this
DETAIL_BUDGET_S = int(os.environ.get("TRACKER_DETAIL_BUDGET_S", str(12 * 60)))
SHORTLINK_HOSTS = ("go.vansh.nyc", "simplify.jobs/p", "bit.ly", "tinyurl.com")


def load(name, default):
    p = DATA / name
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            pass
    return default


def save(name, obj):
    (DATA / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=isinstance(obj, dict)))


def log(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


def norm_url(u: str) -> str:
    p = urlparse(u)
    q = "&".join(x for x in p.query.split("&") if x and not x.startswith(("utm_", "ref=", "source=", "src=", "gh_src")))
    return urlunparse((p.scheme, p.netloc.lower(), p.path.rstrip("/"), "", q, ""))


def norm_text(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def resolve_shortlinks(urls: list[str], cache: dict, budget: int) -> None:
    todo = [u for u in dict.fromkeys(urls) if u not in cache and any(h in u for h in SHORTLINK_HOSTS)][:budget]
    if not todo:
        return
    log(f"resolving {len(todo)} shortlinks")

    def res(u):
        r = get(u, allow_redirects=True, timeout=20, retries=1)
        return u, (r.url if r is not None else None)

    with ThreadPoolExecutor(WORKERS) as ex:
        for u, final in ex.map(res, todo):
            if final:
                cache[u] = final


def main():
    DATA.mkdir(exist_ok=True)
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    comp = yaml.safe_load((ROOT / "companies.yaml").read_text()) or {}
    boards: dict = load("boards.json", {})
    state: dict = load("state.json", {})
    url_cache: dict = load("url_cache.json", {})
    details: dict = load("details_cache.json", {})
    meta: dict = load("meta.json", {})
    health = {"run_at": NOW, "errors": []}
    excl = [re.compile(p, re.I) for p in cfg.get("exclude_title_patterns", [])]
    t0 = time.time()

    # 1. curated lists ------------------------------------------------------
    list_posts, disc_urls, ok_lists = fetch_json_lists(health)
    md_posts, ok_md = fetch_md_lists(health)
    list_posts += md_posts
    ok_lists |= ok_md
    log(f"lists: {len(list_posts)} active postings, {len(disc_urls)} urls for discovery")

    # resolve shortlinks: all active list postings first, then discovery urls (cached forever)
    if not os.environ.get("TRACKER_SKIP_BOARDS"):
        resolve_shortlinks([p["url"] for p in list_posts], url_cache, budget=6000)
        resolve_shortlinks(disc_urls, url_cache, budget=1500)
    for p in list_posts:
        p["url"] = url_cache.get(p["url"], p["url"])

    # 2. board discovery ----------------------------------------------------
    company_for_url = {}
    for p in list_posts:
        company_for_url[p["url"]] = p["company"]
    new_boards = 0
    for u in disc_urls + [p["url"] for p in list_posts]:
        u2 = url_cache.get(u, u)
        b = board_from_url(u2)
        if not b:
            continue
        k = board_key(b)
        if k not in boards:
            b["company"] = company_for_url.get(u2)
            b["via"] = "lists"
            b["added"] = TODAY
            boards[k] = b
            new_boards += 1
        elif not boards[k].get("company") and company_for_url.get(u2):
            boards[k]["company"] = company_for_url[u2]
    for b in comp.get("pinned") or []:
        b = dict(b)
        b.setdefault("via", "pinned")
        boards.setdefault(board_key(b), b)
    # probe seed names weekly (or when new names were added)
    seeds = [s.lower() for s in comp.get("probe") or []]
    probed = meta.get("probed", {})
    due = [s for s in seeds if s not in probed or probed[s] < (date.today() - timedelta(days=7)).isoformat()]
    skip_boards = bool(os.environ.get("TRACKER_SKIP_BOARDS"))  # for local testing without network access
    if skip_boards:
        due = []
    if due:
        log(f"probing {len(due)} seed companies on 9 ATS each")
        with ThreadPoolExecutor(WORKERS) as ex:
            for s, found in zip(due, ex.map(probe, due)):
                probed[s] = TODAY
                for b in found:
                    b["via"] = "probe"
                    b["added"] = TODAY
                    boards.setdefault(board_key(b), b)
        meta["probed"] = probed
    log(f"boards: {len(boards)} ({new_boards} newly discovered)")

    # 3. fetch every board --------------------------------------------------
    raw, ok_boards = [], set()

    def fetch(item):
        k, b = item
        try:
            ok, posts = FETCHERS[b["ats"]](b)
            return k, ok, posts, last_status()
        except Exception as e:
            return k, False, [], f"exception {repr(e)[:120]}"

    fails = []
    # oldest-fetched first, so a run that hits the time budget still rotates through every board
    order = sorted((it for it in boards.items() if not it[1].get("disabled") and not skip_boards),
                   key=lambda it: (it[1].get("last_tried", ""), it[0]))
    deadline = time.time() + BOARD_BUDGET_S
    ex = ThreadPoolExecutor(WORKERS)
    futs = [ex.submit(fetch, it) for it in order]
    done_n = 0
    try:
        for i, f in enumerate(as_completed(futs, timeout=max(1, deadline - time.time()))):
            k, ok, posts, status = f.result()
            done_n += 1
            boards[k]["last_tried"] = NOW
            b = boards[k]
            if ok:
                ok_boards.add(k)
                b["last_ok"] = TODAY
                b["fails"] = 0
                for p in posts:
                    p["board"] = k
                    if b.get("company") and p["company"] in (b.get("slug"), b.get("tenant")):
                        p["company"] = b["company"]
                raw += posts
            else:
                b["fails"] = b.get("fails", 0) + 1
                b["last_status"] = status
                fails.append(k)
                # boards that keep failing for 2 weeks (56 runs) get parked; re-enable by deleting "disabled"
                if b["fails"] >= 56:
                    b["disabled"] = TODAY
            if i % 200 == 0:
                log(f"  boards fetched: {i}/{len(futs)}, postings so far {len(raw)}")
    except TimeoutError:
        log(f"board time budget reached after {done_n}/{len(futs)} boards; the rest go first next run")
    ex.shutdown(wait=False, cancel_futures=True)
    health["boards_attempted_this_run"] = done_n
    health["boards_total"] = len(boards)
    health["boards_ok"] = len(ok_boards)
    health["boards_failed"] = sorted(fails)[:500]
    health["fail_status"] = _count([{"s": f"{boards[k]['ats']}:{boards[k].get('last_status')}"} for k in fails], "s")
    log(f"board postings: {len(raw)} from {len(ok_boards)} boards ({len(fails)} failed)")

    # 4. filter board postings: internship in Europe -----------------------
    cand = [p for p in raw if p.get("title") and p.get("url") and C.is_internship(p["title"])]
    log(f"internship-titled board postings: {len(cand)}")

    def need_detail(p):
        return bool(p.get("_detail")) and (p.get("multi_location") or C.europe_countries(p["locations"]))

    todo = [p for p in cand if need_detail(p)]
    for p in todo:
        d = details.get(p["key"])
        if d:
            p.update({k: v for k, v in d.items() if v})
    todo = [p for p in todo if p["key"] not in details]
    log(f"fetching {len(todo)} posting details")
    dl = time.time() + DETAIL_BUDGET_S
    ex2 = ThreadPoolExecutor(WORKERS)
    dfuts = {ex2.submit(fetch_detail, p["_detail"]): p for p in todo}
    pairs = []
    try:
        for f in as_completed(dfuts, timeout=max(1, dl - time.time())):
            pairs.append((dfuts[f], f.result()))
    except TimeoutError:
        log(f"detail budget reached after {len(pairs)}/{len(todo)}")
    ex2.shutdown(wait=False, cancel_futures=True)
    if True:
        for p, d in pairs:
            if d:
                d = {k: v for k, v in d.items() if v}
                details[p["key"]] = {k: d[k] for k in ("description", "locations", "url", "posted_at") if k in d}
                p.update(details[p["key"]])

    jobs: dict[str, dict] = {}

    def add(p, source, confidence):
        countries = C.europe_countries(p["locations"])
        if not countries:
            return
        key = posting_key(p["url"]) or p.get("key") or "url:" + norm_url(p["url"])
        if key in jobs:
            j = jobs[key]
            if source not in j["sources"]:
                j["sources"].append(source)
            j["confidence"] = max(j["confidence"], confidence)
            if not j["description"] and p.get("description"):
                j["description"] = p["description"]
            return
        jobs[key] = {
            "id": key, "company": p["company"].strip(), "title": p["title"].strip(), "url": p["url"],
            "locations": [l for l in dict.fromkeys(p["locations"]) if l][:8], "countries": countries,
            "posted_at": p.get("posted_at"), "description": p.get("description", ""), "sources": [source],
            "confidence": confidence, "dept": p.get("dept", ""), "list_category": p.get("list_category", ""),
            "list_terms": p.get("list_terms", []), "board": p.get("board"),
        }

    raw_keys = {posting_key(p["url"]) or p.get("key") for p in raw if p.get("url")}
    for p in cand:
        add(p, "job board API", 0.95)
    for p in list_posts:
        if not C.is_internship(p["title"]) and not p["list_terms"]:
            continue
        conf = 0.8 if p["source"] != "speedyapply" else 0.75
        # a list entry whose own board was fetched fine but no longer contains it is probably closed
        b = board_from_url(p["url"])
        if b and board_key(b) in ok_boards and posting_key(p["url"]) and posting_key(p["url"]) not in raw_keys:
            conf = 0.5
        add(p, p["source"], conf)

    # secondary de-dup: same company + title + country
    seen = {}
    for k in sorted(jobs, key=lambda k: (-jobs[k]["confidence"], k)):
        j = jobs[k]
        sig = (norm_text(j["company"]).split(" ")[0], norm_text(j["title"]), tuple(j["countries"][:1]))
        if sig in seen:
            o = jobs[seen[sig]]
            for s in j["sources"]:
                if s not in o["sources"]:
                    o["sources"].append(s)
            j["dup_of"] = seen[sig]
        else:
            seen[sig] = k
    jobs = {k: j for k, j in jobs.items() if "dup_of" not in j}

    # 5. classify -----------------------------------------------------------
    sync_terms, sync_cats = set(cfg["sync_terms"]), set(cfg["sync_categories"])
    for j in jobs.values():
        desc = j["description"]
        j["term"] = C.classify_term(j["title"], desc)
        if j["term"] == "Unspecified" and j["list_terms"]:
            lt = " ".join(j["list_terms"])
            if "2027" in lt:
                j["term"] = "Summer 2027" if "Summer 2027" in lt else "Off-cycle 2027"
            elif "2028" in lt:
                j["term"] = "2028"
        j["category"] = C.classify_category(j["title"], desc, j["list_category"] + " " + j["dept"])
        j["trading_firm"] = bool(C.TRADING_FIRMS.search(j["company"]))
        if j["trading_firm"] and j["category"] == "Other tech" and re.search(r"tech|engineer|develop|quant|research", j["title"], re.I):
            j["category"] = "Quant / Trading"
        r = C.extract_requirements(desc)
        j.update(r)
        j["keywords"] = C.match_keywords(j["title"] + "\n" + desc, cfg.get("keywords", []))
        if j["posted_at"] and j["posted_at"] < (date.today() - timedelta(days=150)).isoformat() and "job board API" not in j["sources"]:
            j["confidence"] = round(j["confidence"] - 0.15, 2)
        j["excluded_title"] = any(rx.search(j["title"]) for rx in excl)
        j["sync"] = (j["term"] in sync_terms and j["category"] in sync_cats and not j["excluded_title"] and j["confidence"] >= 0.6)
        j["description"] = desc[:6000]
        for k in ("list_category", "list_terms", "dept"):
            j.pop(k, None)

    # 6. open/closed bookkeeping ---------------------------------------------
    current = set(jobs)
    for k, j in jobs.items():
        s = state.setdefault(k, {"first_seen": TODAY})
        s["last_seen"] = TODAY
        s.pop("closed_at", None)
        j["first_seen"], j["last_seen"] = s["first_seen"], TODAY
    for k, s in state.items():
        if k in current or s.get("closed_at"):
            continue
        # only mark closed if the source that knew about it was fetched successfully this run
        srcs = s.get("sources", [])
        b = s.get("board")
        board_ok = (b in ok_boards) if b else True
        lists_ok = all(x in ok_lists for x in srcs if x != "job board API")
        if board_ok and lists_ok:
            s["closed_at"] = TODAY
    for k, j in jobs.items():
        state[k]["sources"] = j["sources"]
        state[k]["board"] = j.get("board")
        state[k]["title"] = j["title"]
        state[k]["company"] = j["company"]
        state[k]["url"] = j["url"]
    # forget long-closed entries
    cutoff = (date.today() - timedelta(days=60)).isoformat()
    state = {k: s for k, s in state.items() if not s.get("closed_at") or s["closed_at"] >= cutoff}
    closed = [{"id": k, **{f: s.get(f) for f in ("company", "title", "url", "first_seen", "last_seen", "closed_at")}}
              for k, s in state.items() if s.get("closed_at")]

    # 7. write outputs ------------------------------------------------------
    out = sorted(jobs.values(), key=lambda j: (j["first_seen"], j["company"].lower(), j["title"]), reverse=True)
    save("jobs.json", out)
    save("closed.json", sorted(closed, key=lambda c: c["closed_at"], reverse=True))
    save("state.json", state)
    save("boards.json", boards)
    save("url_cache.json", url_cache)
    # keep detail cache only for postings still open
    save("details_cache.json", {k: v for k, v in details.items() if k in current})
    save("meta.json", meta)
    with open(DATA / "jobs.csv", "w", newline="") as f:
        cols = ["first_seen", "company", "title", "category", "term", "countries", "locations", "confidence",
                "sync", "keywords", "tech", "degree", "deadline_text", "url", "id"]
        w = csv.writer(f)
        w.writerow(cols)
        for j in out:
            w.writerow(["; ".join(j[c]) if isinstance(j[c], list) else j[c] for c in cols])
    health.update({
        "seconds": round(time.time() - t0),
        "open_europe_internships": len(out),
        "synced_to_notion": sum(j["sync"] for j in out),
        "new_today": sum(j["first_seen"] == TODAY for j in out),
        "closed_last_60d": len(closed),
        "by_category": _count(out, "category"),
        "by_term": _count(out, "term"),
        "by_source": _count([{"s": s} for j in out for s in j["sources"]], "s"),
    })
    save("health.json", health)
    log(json.dumps({k: v for k, v in health.items() if k != "boards_failed"}, indent=1))


def _count(rows, key):
    d = {}
    for r in rows:
        d[r[key]] = d.get(r[key], 0) + 1
    return dict(sorted(d.items(), key=lambda x: -x[1]))


if __name__ == "__main__":
    sys.exit(main())
