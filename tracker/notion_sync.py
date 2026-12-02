"""Write the Notion rows directly from the GitHub Action (needs the NOTION_TOKEN secret).

python -m tracker.notion_sync      creates new rows, marks closed / reopened rows, updates sync/ledger.json

Only the properties the scraper owns are written. Stage, Applied on, Next step, Next step date, Notes and Summary
are never touched here (Summary is written by the daily Claude run).
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

from .notion_plan import SYNC, TODAY, load_json, notion_props, plan

DATABASE_ID = os.environ.get("NOTION_DATABASE_ID", "42a6ab49c7e98191a9edf3f14bf2904f")
API = "https://api.notion.com/v1"
MAX_CREATE = int(os.environ.get("NOTION_MAX_CREATE", "1500"))

TEXT = {"Company", "Location", "Requirements", "Job ID", "Summary"}
SELECT = {"Posting", "Category", "Term"}
MULTI = {"Countries", "Tech", "Degree", "Keywords", "Sources"}


def to_api(props: dict) -> dict:
    out = {}
    for k, v in props.items():
        if k.startswith("date:"):
            name = k.split(":")[1]
            out[name] = {"date": {"start": v} if v else None}
        elif k == "Role":
            out[k] = {"title": [{"text": {"content": v[:2000]}}]}
        elif k in TEXT:
            out[k] = {"rich_text": [{"text": {"content": v[:2000]}}] if v else []}
        elif k in SELECT:
            out[k] = {"select": {"name": v} if v else None}
        elif k in MULTI:
            out[k] = {"multi_select": [{"name": x.replace(",", " ")[:100]} for x in json.loads(v)]}
        elif k == "Trading firm":
            out[k] = {"checkbox": v == "__YES__"}
        elif k == "Link":
            out[k] = {"url": v}
        elif k == "Open confidence":
            out[k] = {"number": v}
        else:
            raise KeyError(k)
    return out


class Notion:
    def __init__(self, token):
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28",
                               "Content-Type": "application/json"})
        self.last = 0.0

    def call(self, method, path, body=None):
        for attempt in range(5):
            wait = 0.36 - (time.time() - self.last)  # ~3 requests/second
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            r = self.s.request(method, API + path, json=body, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(float(r.headers.get("Retry-After", 2 * (attempt + 1))))
                continue
            return r
        return r


def main():
    token = os.environ.get("NOTION_TOKEN")
    if not token:
        print("NOTION_TOKEN not set; skipping (the daily Claude run will create rows instead)")
        return 0
    n = Notion(token)
    chk = n.call("GET", f"/databases/{DATABASE_ID}")
    if chk.status_code != 200:
        print(f"cannot open the Notion database ({chk.status_code}): {chk.text[:300]}")
        print("Share the 'Internship Tracker 2027' page with the integration (••• → Connections).")
        return 1
    plan(max_create=MAX_CREATE, max_summaries=0)
    p = json.loads((SYNC / "plan.json").read_text())
    ledger = load_json(SYNC / "ledger.json", {})
    jobs = {j["id"]: j for j in load_json(SYNC.parent / "data" / "jobs.json", [])}
    created = closed = reopened = errors = 0
    for item in p["create"]:
        props = to_api(item["properties"])
        props["Stage"] = {"status": {"name": "New"}}
        r = n.call("POST", "/pages", {"parent": {"database_id": DATABASE_ID}, "properties": props})
        if r.status_code == 200:
            created += 1
            ledger[item["job_id"]] = {"page": r.json()["id"], "posting": "Open", "summary": False,
                                      "url": jobs.get(item["job_id"], {}).get("url"), "added": TODAY}
        else:
            errors += 1
            print("create failed", item["job_id"], r.status_code, r.text[:200])
        if created and created % 100 == 0:
            print(f"  created {created}")
            (SYNC / "ledger.json").write_text(json.dumps(ledger, indent=1, ensure_ascii=False, sort_keys=True))
    for item in p["close"]:
        r = n.call("PATCH", f"/pages/{item['page']}", {"properties": {
            "Posting": {"select": {"name": "Likely closed"}}, "Closed on": {"date": {"start": item["closed_on"]}}}})
        if r.status_code == 200:
            closed += 1
            ledger[item["job_id"]]["posting"] = "Likely closed"
        else:
            errors += 1
            print("close failed", item["job_id"], r.status_code, r.text[:200])
    for item in p["reopen"]:
        r = n.call("PATCH", f"/pages/{item['page']}", {"properties": {
            "Posting": {"select": {"name": "Open"}}, "Closed on": {"date": None}}})
        if r.status_code == 200:
            reopened += 1
            ledger[item["job_id"]]["posting"] = "Open"
        else:
            errors += 1
    (SYNC / "ledger.json").write_text(json.dumps(ledger, indent=1, ensure_ascii=False, sort_keys=True))
    status = {"ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "created": created,
              "closed": closed, "reopened": reopened, "errors": errors, "ledger_rows": len(ledger)}
    (SYNC / "notion_sync.json").write_text(json.dumps(status, indent=1))
    print(json.dumps(status))
    return 0


if __name__ == "__main__":
    sys.exit(main())
