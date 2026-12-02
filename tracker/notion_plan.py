"""Plan the Notion sync (run by the daily Claude task).

  python -m tracker.notion_plan plan  [--max-create N] [--max-summaries N]   -> writes sync/plan.json
  python -m tracker.notion_plan apply sync/results.json                      -> updates sync/ledger.json

The ledger maps job id -> Notion page, so the sync never needs to read the whole database.
Stage / notes / applied dates in Notion are never touched by the sync.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SYNC = ROOT / "sync"
TODAY = date.today().isoformat()

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9


def parse_deadline(text: str) -> str | None:
    if not text:
        return None
    t = text.lower()
    m = re.search(r"(\d{1,2})(st|nd|rd|th)?\s+(of\s+)?([a-z]{3,9})\.?,?\s+(20\d\d)", t)
    if m and m.group(4) in MONTHS:
        d, mo, y = int(m.group(1)), MONTHS[m.group(4)], int(m.group(5))
    else:
        m = re.search(r"([a-z]{3,9})\.?\s+(\d{1,2})(st|nd|rd|th)?,?\s+(20\d\d)", t)
        if m and m.group(1) in MONTHS:
            d, mo, y = int(m.group(2)), MONTHS[m.group(1)], int(m.group(4))
        else:
            m = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d\d)\b", t)
            if not m:
                return None
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))  # European order
    try:
        out = date(y, mo, d)
    except ValueError:
        return None
    return out.isoformat() if out.isoformat() >= TODAY else None


def clip(s: str, n: int) -> str:
    s = (s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def notion_props(j: dict) -> dict:
    p = {
        "Role": clip(j["title"], 200),
        "Company": clip(j["company"], 200),
        "Posting": "Open",
        "Category": j["category"],
        "Trading firm": "__YES__" if j.get("trading_firm") else "__NO__",
        "Term": j["term"] if j["term"] in ("Summer 2027", "Off-cycle 2027", "Working student", "Unspecified", "2028") else "Unspecified",
        "Countries": json.dumps(j["countries"][:6]),
        "Location": clip("; ".join(j["locations"]), 300),
        "Requirements": clip(" | ".join(x for x in [j.get("requirements", ""), " · ".join(j.get("notes", []))] if x), 1900),
        "Tech": json.dumps(j.get("tech", [])[:12]),
        "Degree": json.dumps(j.get("degree", [])),
        "Keywords": json.dumps(j.get("keywords", [])[:15]),
        "Link": j["url"],
        "Open confidence": round(float(j["confidence"]), 2),
        "Sources": json.dumps(j["sources"]),
        "date:First seen:start": j["first_seen"],
        "Job ID": j["id"],
    }
    dl = parse_deadline(j.get("deadline_text", ""))
    if dl:
        p["date:Deadline:start"] = dl
    return p


def load_json(p: Path, default):
    return json.loads(p.read_text()) if p.exists() else default


def plan(max_create: int = 400, max_summaries: int = 60, summaries_only: bool = False):
    jobs = load_json(ROOT / "data" / "jobs.json", [])
    closed = {c["id"]: c for c in load_json(ROOT / "data" / "closed.json", [])}
    ledger = load_json(SYNC / "ledger.json", {})
    summarized = set(load_json(SYNC / "summarized.json", []))  # written only by the Claude run
    for lid in ledger:
        if lid in summarized:
            ledger[lid]["summary"] = True
    by_id = {j["id"]: j for j in jobs}
    # a ledger row can also be matched by URL (protects against id changes)
    url_to_led = {v.get("url"): k for k, v in ledger.items() if v.get("url")}

    create, reopen, close, summarize = [], [], [], []
    for j in jobs:
        if not j.get("sync"):
            continue
        lid = j["id"] if j["id"] in ledger else url_to_led.get(j["url"])
        if lid is None:
            create.append(j)
        elif ledger[lid].get("posting") == "Likely closed":
            reopen.append({"job_id": lid, "page": ledger[lid]["page"]})
    for lid, row in ledger.items():
        if row.get("posting") == "Likely closed":
            continue
        # only close what the scraper positively saw disappear (never on a failed fetch)
        if lid in closed and row.get("url") not in {j["url"] for j in jobs}:
            close.append({"job_id": lid, "page": row["page"], "closed_on": closed[lid]["closed_at"]})

    if summaries_only:  # the GitHub Action already creates/closes rows
        create, reopen, close = [], [], []
    # newest + most relevant first
    pri = {"Quant / Trading": 0, "Software": 1, "Embedded / Hardware": 1, "ML / Data": 2, "Other tech": 3}
    create.sort(key=lambda j: (j["first_seen"] != TODAY, pri.get(j["category"], 4), -j["confidence"]))
    create = create[:max_create]
    budget = max_summaries
    new_rows = []
    for j in create:
        want_summary = budget > 0 and bool(j.get("description"))
        if want_summary:
            budget -= 1
        new_rows.append({
            "job_id": j["id"],
            "properties": notion_props(j),
            "write_summary": want_summary,
            "description": clip(j.get("description", ""), 3500) if want_summary else "",
        })
    # backfill summaries for rows created earlier without one
    for lid, row in ledger.items():
        if budget <= 0:
            break
        if row.get("summary") or row.get("posting") == "Likely closed" or lid not in by_id:
            continue
        if not by_id[lid].get("description"):
            continue
        j = by_id[lid]
        full = notion_props(j)
        upd = {k: full[k] for k in ("Requirements", "Tech", "Degree", "Keywords", "Sources", "Open confidence",
                                     "Category", "Term", "date:Deadline:start") if k in full}
        summarize.append({"job_id": lid, "page": row["page"], "title": j["title"], "company": j["company"],
                          "url": j["url"], "description": clip(j.get("description", ""), 3500),
                          "update_properties": upd})
        budget -= 1

    # multi-select values Notion doesn't know yet (e.g. a keyword added to config.yaml)
    known = load_json(SYNC / "notion_options.json", {})
    missing = {}
    for prop in ("Keywords", "Tech", "Countries"):
        vals = {v for r in new_rows for v in json.loads(r["properties"][prop])}
        vals |= {v for r in summarize for v in json.loads(r["update_properties"].get(prop, "[]"))}
        miss = sorted(vals - set(known.get(prop, [])))
        if miss:
            missing[prop] = miss

    # rows added to Notion since yesterday, for the digest
    from datetime import timedelta
    since = (date.today() - timedelta(days=1)).isoformat()
    digest = []
    for lid, row in ledger.items():
        if row.get("added", "") >= since and lid in by_id:
            j = by_id[lid]
            digest.append({k: j.get(k) for k in ("company", "title", "category", "trading_firm", "keywords", "locations", "deadline_text", "url")})
    digest += [{k: j.get(k) for k in ("company", "title", "category", "trading_firm", "keywords", "locations", "deadline_text", "url")}
               for j in create]
    closed_pages = [c["page"] for c in close] + [row["page"] for lid, row in ledger.items()
                    if row.get("posting") == "Likely closed" and closed.get(lid, {}).get("closed_at", "") >= since]

    out = {
        "generated": TODAY,
        "digest_new": digest,
        "recently_closed_pages": closed_pages,
        "missing_options": missing,  # add these to the Notion property (ALTER COLUMN, keep all existing options) BEFORE creating rows, then add them to sync/notion_options.json
        "counts": {"create": len(new_rows), "reopen": len(reopen), "close": len(close), "summarize": len(summarize),
                   "pending_create_after_this": max(0, sum(1 for j in jobs if j.get("sync") and j["id"] not in ledger) - len(new_rows))},
        "create": new_rows, "reopen": reopen, "close": close, "summarize": summarize,
    }
    SYNC.mkdir(exist_ok=True)
    (SYNC / "plan.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out["counts"]))


def apply(results_path: str):
    """results.json: {"created": [{"job_id", "page", "summary": bool}], "closed": [job_id],
                      "reopened": [job_id], "summarized": [job_id]}
    created/closed/reopened go to sync/ledger.json (only used when the GitHub Action has no NOTION_TOKEN);
    summary flags go to sync/summarized.json, which only the Claude run writes."""
    res = json.loads(Path(results_path).read_text())
    ledger = load_json(SYNC / "ledger.json", {})
    summarized = set(load_json(SYNC / "summarized.json", []))
    jobs = {j["id"]: j for j in load_json(ROOT / "data" / "jobs.json", [])}
    touched_ledger = False
    for c in res.get("created", []):
        touched_ledger = True
        ledger[c["job_id"]] = {"page": c["page"], "posting": "Open", "summary": False,
                               "url": jobs.get(c["job_id"], {}).get("url"), "added": TODAY}
        if c.get("summary"):
            summarized.add(c["job_id"])
    for jid in res.get("closed", []):
        if jid in ledger:
            ledger[jid]["posting"] = "Likely closed"
            touched_ledger = True
    for jid in res.get("reopened", []):
        if jid in ledger:
            ledger[jid]["posting"] = "Open"
            touched_ledger = True
    summarized |= set(res.get("summarized", []))
    if touched_ledger:
        (SYNC / "ledger.json").write_text(json.dumps(ledger, indent=1, ensure_ascii=False, sort_keys=True))
    (SYNC / "summarized.json").write_text(json.dumps(sorted(summarized), indent=0))
    print(f"ledger: {len(ledger)} rows, summarized: {len(summarized)}")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "plan":
        args = sys.argv[2:]
        kw = {}
        for flag, key in (("--max-create", "max_create"), ("--max-summaries", "max_summaries")):
            if flag in args:
                kw[key] = int(args[args.index(flag) + 1])
        if "--summaries-only" in args:
            kw["summaries_only"] = True
        plan(**kw)
    elif len(sys.argv) == 3 and sys.argv[1] == "apply":
        apply(sys.argv[2])
    else:
        print(__doc__)
        sys.exit(1)
