# Daily Notion sync: instructions for the scheduled Claude run

Notion data source: `collection://42a6ab49-c7e9-81a0-803c-000b24cae85b` (database "Internships",
page "Internship Tracker 2027"). Never change a row's **Stage, Applied on, Next step, Next step date
or Notes**. Those belong to Tudor.

## Steps

1. `git pull`, then `pip install -r requirements.txt` (use `--break-system-packages` if needed).
   Read `data/health.json`. If `run_at` is older than 30 hours, the GitHub Action has stopped:
   say so in the digest and continue with the data you have.
2. `python -m tracker.notion_plan plan --max-create 300 --max-summaries 60` writes `sync/plan.json`.
3. If `plan.missing_options` is not empty, add those values to the named multi-select property with
   `notion-update-data-source` (`ALTER COLUMN ... SET MULTI_SELECT(...)` listing **all existing options plus the
   new ones**; read `sync/notion_options.json` for the existing list), then add them to that file.
4. **Create** rows: for each item in `plan.create`, take `properties` as-is. When `write_summary` is true,
   add a `"Summary"` property you write from `description`: 2–3 plain sentences, under 450 characters,
   covering (a) what the intern actually works on, (b) the hard requirements (degree level, graduation
   window, languages, work authorisation, duration/start), and (c) the deadline if one is stated. No hype.
   If the description doesn't say something, leave it out; don't guess.
   Create in batches of up to 100 pages with `notion-create-pages`
   (parent `data_source_id`, `allow_async: false`). Record each returned page id with its `job_id`
   (pages come back in the order sent).
5. **Close**: for each item in `plan.close`, update the page: `Posting` = "Likely closed",
   `date:Closed on:start` = `closed_on`. **Reopen**: for each in `plan.reopen`, set `Posting` = "Open" and clear
   `date:Closed on:start` (null).
6. **Summarize** backfill: for each item in `plan.summarize`, write a Summary as in step 4 and set it on `page`
   together with everything in `update_properties` (one `notion-update-page` call per row).
7. Write `sync/results.json`:
   `{"created":[{"job_id":..., "page":..., "summary": true|false}], "closed":[job_id...], "reopened":[job_id...], "summarized":[job_id...]}`
   then `python -m tracker.notion_plan apply sync/results.json`.
8. Commit `sync/ledger.json` and `sync/notion_options.json` (not plan.json/results.json) and push.
   If the push is rejected, `git pull --rebase` and push again.
9. Send Tudor a short digest (SendUserMessage, or as the final message if that tool is missing):
   how many new roles were added and how many closed, then a list of the **new roles worth a look**, at most
   15. Rank them: trading firms and Quant / Trading first, then roles whose Keywords hit C++ / low latency /
   FPGA / embedded / Rust, then the rest. Give each as "Company: Role (city) – deadline if any". Also flag
   any row where Tudor's Stage is Applied/OA/Interviewing/Final round and the posting just closed
   (query the closed page ids from step 5). End with the Notion link
   https://app.notion.com/p/42a6ab49c7e9810795e1ece0886b545c

If a Notion call fails validation, fix the value (usually a missing select option) and retry once.
Never delete Notion pages.
