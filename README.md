# internship-tracker

Finds **open internships in Europe, the UK and Switzerland** and keeps a Notion tracker up to date.

```
GitHub Action (every 6h)                         Claude scheduled task (daily)
────────────────────────                         ─────────────────────────────
curated lists (Simplify, vanshb03, speedyapply)   reads data/jobs.json
  + ~4,000 company job boards discovered from     → adds new rows to Notion with a summary
    those lists (Greenhouse, Lever, Ashby,        → marks vanished postings "Likely closed"
    Workday, SmartRecruiters, Workable, …)        → sends a digest of the best new roles
  + extra companies in companies.yaml
→ filter: internship × Europe × 2027 term
→ data/jobs.json, data/jobs.csv, data/closed.json
```

## Files you might edit

| file | what |
|---|---|
| `config.yaml` | keywords to tag, which terms/categories go to Notion, title patterns to drop |
| `companies.yaml` | extra companies to watch (probed on every supported job board) |

## How "open" is judged

* **95%**: the posting is live right now on the company's own job board API.
* **80%**: a community list marks it open, but its board can't be queried (custom career site).
* **50%**: a list says open, but its job board was fetched fine and the posting isn't there. These aren't synced.
* A posting is only marked closed when the source that listed it was fetched successfully, so an outage
  never closes anything.

## Outputs

* `data/jobs.json`: every open European internship with requirements, tech, degree, keywords, and the description
* `data/jobs.csv`: the same as a spreadsheet
* `data/health.json`: last run stats, failed boards, counts per category/term
* `sync/ledger.json`: which jobs are already in Notion (written by the Claude sync)

Run locally: `pip install -r requirements.txt && python -m tracker.run`
