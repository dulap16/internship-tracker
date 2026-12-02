"""Public job-board APIs. These only return live postings, so 'open' confidence is high."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from urllib.parse import parse_qs, urlparse

from .classify import html_to_text
from .http import get, post

# ------------------------------------------------------------------ discovery


def board_from_url(url: str) -> dict | None:
    """Map a posting URL to the job board it lives on."""
    try:
        u = urlparse(url)
    except Exception:
        return None
    host = (u.netloc or "").lower()
    parts = [p for p in u.path.split("/") if p]
    q = parse_qs(u.query)
    if "greenhouse.io" in host:
        region = "eu" if ".eu." in host else "us"
        slug = None
        if "for" in q:
            slug = q["for"][0]
        elif parts and parts[0] not in ("embed", "v1"):
            slug = parts[0]
        if slug:
            return {"ats": "greenhouse", "slug": slug.lower(), "region": region}
    if "lever.co" in host and parts:
        return {"ats": "lever", "slug": parts[0].lower(), "region": "eu" if ".eu." in host else "us"}
    if "ashbyhq.com" in host and parts:
        return {"ats": "ashby", "slug": parts[0]}
    if "smartrecruiters.com" in host and parts:
        return {"ats": "smartrecruiters", "slug": parts[0]}
    if host == "apply.workable.com" and parts:
        return {"ats": "workable", "slug": parts[0].lower()}
    if host.endswith(".recruitee.com"):
        return {"ats": "recruitee", "slug": host.split(".")[0]}
    if ".jobs.personio." in host:
        return {"ats": "personio", "slug": host.split(".")[0], "tld": host.rsplit(".", 1)[-1]}
    m = re.match(r"^([\w-]+)\.(wd\d+)\.myworkdayjobs\.com$", host)
    if m and parts:
        p = parts[1:] if re.match(r"^[a-z]{2}-[A-Z]{2}$", parts[0]) else parts
        if p and p[0] not in ("job", "wday"):
            return {"ats": "workday", "host": host, "tenant": m.group(1).lower(), "site": p[0]}
    m = re.match(r"^(wd\d+)\.myworkdaysite\.com$", host)
    if m and len(parts) >= 3 and parts[0] == "recruiting":
        return {"ats": "workday", "host": host, "tenant": parts[1].lower(), "site": parts[2]}
    return None


def board_key(b: dict) -> str:
    if b["ats"] == "workday":
        return f"workday:{b['host']}:{b['tenant']}:{b['site']}"
    if b["ats"] in ("greenhouse", "lever"):
        return f"{b['ats']}:{b.get('region', 'us')}:{b['slug']}"
    return f"{b['ats']}:{b['slug']}"


def posting_key(url: str) -> str | None:
    """Stable id for a posting URL across sources (so list + board duplicates merge)."""
    u = urlparse(url)
    host, path = u.netloc.lower(), u.path
    q = parse_qs(u.query)
    if "greenhouse" in host:
        jid = (q.get("gh_jid") or q.get("token") or [None])[0]
        if not jid:
            m = re.search(r"/jobs/(\d+)", path)
            jid = m.group(1) if m else None
        if jid:
            return f"gh:{jid}"
    if "gh_jid" in q:
        return f"gh:{q['gh_jid'][0]}"
    if "lever.co" in host:
        m = re.search(r"/([0-9a-f-]{36})", path)
        if m:
            return f"lever:{m.group(1)}"
    if "ashbyhq.com" in host:
        m = re.search(r"/([0-9a-f-]{36})", path)
        if m:
            return f"ashby:{m.group(1)}"
    if "smartrecruiters.com" in host:
        m = re.search(r"/(\d{6,})", path)
        if m:
            return f"sr:{m.group(1)}"
    if host == "apply.workable.com":
        m = re.search(r"/j/([A-Z0-9]+)", path)
        if m:
            return f"workable:{m.group(1)}"
    if "myworkday" in host:
        m = re.search(r"_([A-Za-z0-9-]+?)(?:-\d{1,2})?/?$", path)
        if m:
            tenant = host.split(".")[0]
            parts = [p for p in path.split("/") if p]
            if "myworkdaysite" in host and len(parts) >= 2 and parts[0] == "recruiting":
                tenant = parts[1].lower()
            return f"wd:{tenant}:{m.group(1)}"
    return None


# ------------------------------------------------------------------ fetchers
# Each returns (ok, postings). A posting: company, title, url, locations, posted_at,
# description (may be "" with a "_detail" tuple to fetch lazily), key.


def greenhouse(b):
    base = "https://boards-api.eu.greenhouse.io" if b.get("region") == "eu" else "https://boards-api.greenhouse.io"
    r = get(f"{base}/v1/boards/{b['slug']}/jobs?content=true", timeout=60)
    if (r is None or r.status_code != 200) and b.get("region") != "eu":
        r = get(f"https://boards-api.eu.greenhouse.io/v1/boards/{b['slug']}/jobs?content=true", timeout=60)
    if r is None or r.status_code != 200:
        return False, []
    company = b.get("company")
    if not company:
        meta = get(f"{base}/v1/boards/{b['slug']}")
        if meta is not None and meta.status_code == 200:
            company = meta.json().get("name")
    out = []
    for j in r.json().get("jobs", []):
        locs = [(j.get("location") or {}).get("name", "")]
        locs += [o.get("location") or o.get("name") or "" for o in j.get("offices") or []]
        out.append({
            "company": company or b["slug"], "title": j.get("title", ""), "url": j.get("absolute_url"),
            "locations": [l for l in locs if l], "posted_at": (j.get("first_published") or j.get("updated_at") or "")[:10] or None,
            "description": html_to_text(j.get("content")), "key": f"gh:{j['id']}",
            "dept": " ".join(d.get("name", "") for d in j.get("departments") or []),
        })
    return True, out


def lever(b):
    base = "https://api.eu.lever.co" if b.get("region") == "eu" else "https://api.lever.co"
    r = get(f"{base}/v0/postings/{b['slug']}?mode=json", timeout=60)
    if (r is None or r.status_code != 200) and b.get("region") != "eu":
        r = get(f"https://api.eu.lever.co/v0/postings/{b['slug']}?mode=json", timeout=60)
    if r is None or r.status_code != 200 or not isinstance(r.json(), list):
        return False, []
    out = []
    for j in r.json():
        cat = j.get("categories") or {}
        locs = cat.get("allLocations") or [cat.get("location", "")]
        if j.get("country"):
            locs = locs + [j["country"]]
        desc = (j.get("descriptionPlain") or "") + "\n"
        for lst in j.get("lists") or []:
            desc += lst.get("text", "") + "\n" + html_to_text(lst.get("content")) + "\n"
        desc += j.get("additionalPlain") or ""
        ts = j.get("createdAt")
        out.append({
            "company": b.get("company") or b["slug"], "title": j.get("text", ""), "url": j.get("hostedUrl"),
            "locations": [l for l in locs if l], "posted_at": _ms(ts), "description": desc.strip(),
            "key": f"lever:{j['id']}", "dept": f"{cat.get('team', '')} {cat.get('department', '')}",
        })
    return True, out


def ashby(b):
    r = get(f"https://api.ashbyhq.com/posting-api/job-board/{b['slug']}?includeCompensation=false", timeout=60)
    if r is None or r.status_code != 200:
        return False, []
    out = []
    for j in r.json().get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location", "")] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        addr = ((j.get("address") or {}).get("postalAddress") or {})
        if addr.get("addressCountry"):
            locs.append(addr["addressCountry"])
        out.append({
            "company": b.get("company") or b["slug"], "title": j.get("title", ""), "url": j.get("jobUrl"),
            "locations": [l for l in locs if l], "posted_at": (j.get("publishedAt") or "")[:10] or None,
            "description": j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml")),
            "key": f"ashby:{j['id']}", "dept": f"{j.get('department', '')} {j.get('team', '')}",
        })
    return True, out


def smartrecruiters(b):
    out, offset, ok = [], 0, False
    while offset < 2000:
        r = get(f"https://api.smartrecruiters.com/v1/companies/{b['slug']}/postings?limit=100&offset={offset}")
        if r is None or r.status_code != 200:
            break
        ok = True
        data = r.json()
        for j in data.get("content", []):
            loc = j.get("location") or {}
            locs = [", ".join(x for x in [loc.get("city"), loc.get("region"), loc.get("country")] if x)]
            if loc.get("fullLocation"):
                locs.append(loc["fullLocation"])
            out.append({
                "company": (j.get("company") or {}).get("name") or b["slug"], "title": j.get("name", ""),
                "url": f"https://jobs.smartrecruiters.com/{b['slug']}/{j['id']}", "locations": locs,
                "posted_at": (j.get("releasedDate") or "")[:10] or None, "description": "",
                "key": f"sr:{j['id']}", "_detail": ("smartrecruiters", b["slug"], j["id"]),
                "dept": (j.get("department") or {}).get("label", ""),
            })
        offset += 100
        if offset >= data.get("totalFound", 0):
            break
    return ok, out


def workable(b):
    # public widget API: one GET, includes descriptions
    r = get(f"https://apply.workable.com/api/v1/widget/accounts/{b['slug']}?details=true", timeout=45, retries=3)
    if r is not None and r.status_code == 200:
        try:
            data = r.json()
        except ValueError:
            data = None
        if data is not None:
            out = []
            for j in data.get("jobs", []):
                locs = [", ".join(x for x in [j.get("city"), j.get("state"), j.get("country")] if x)]
                locs += [", ".join(x for x in [l.get("city"), l.get("country")] if x) for l in j.get("locations") or []]
                code = j.get("shortcode") or ""
                out.append({
                    "company": data.get("name") or b.get("company") or b["slug"], "title": j.get("title", ""),
                    "url": j.get("url") or j.get("application_url") or f"https://apply.workable.com/{b['slug']}/j/{code}/",
                    "locations": [l for l in locs if l], "posted_at": (j.get("published_on") or j.get("created_at") or "")[:10] or None,
                    "description": html_to_text(j.get("description")), "key": f"workable:{code}",
                    "dept": j.get("department") or "",
                })
            return True, out
    # fallback: v3 search API
    out, token, ok = [], None, False
    for _ in range(20):
        body = {"query": "", "location": [], "department": [], "worktype": [], "remote": []}
        if token:
            body["token"] = token
        r = post(f"https://apply.workable.com/api/v3/accounts/{b['slug']}/jobs", json=body, retries=3)
        if r is None or r.status_code != 200:
            break
        ok = True
        data = r.json()
        for j in data.get("results", []):
            loc = j.get("location") or {}
            locs = [", ".join(x for x in [loc.get("city"), loc.get("region"), loc.get("country")] if x)]
            locs += [", ".join(x for x in [l.get("city"), l.get("country")] if x) for l in j.get("locations") or []]
            out.append({
                "company": b.get("company") or b["slug"], "title": j.get("title", ""),
                "url": f"https://apply.workable.com/{b['slug']}/j/{j['shortcode']}/", "locations": locs,
                "posted_at": (j.get("published") or "")[:10] or None, "description": "",
                "key": f"workable:{j['shortcode']}", "_detail": ("workable", b["slug"], j["shortcode"]),
                "dept": " ".join(j.get("department") or []) if isinstance(j.get("department"), list) else str(j.get("department") or ""),
            })
        token = data.get("nextPage")
        if not token:
            break
    return ok, out


def recruitee(b):
    r = get(f"https://{b['slug']}.recruitee.com/api/offers/")
    if r is None or r.status_code != 200:
        return False, []
    out = []
    for j in r.json().get("offers", []):
        locs = [j.get("location", ""), j.get("country", "")] + [
            ", ".join(x for x in [l.get("city"), l.get("country")] if x) for l in j.get("locations") or []]
        out.append({
            "company": j.get("company_name") or b["slug"], "title": j.get("title", ""), "url": j.get("careers_url"),
            "locations": [l for l in locs if l], "posted_at": (j.get("published_at") or "")[:10] or None,
            "description": html_to_text((j.get("description") or "") + "<p>" + (j.get("requirements") or "")),
            "key": f"recruitee:{b['slug']}:{j['id']}", "dept": j.get("department") or "",
        })
    return True, out


def personio(b):
    tld = b.get("tld", "de")
    r = get(f"https://{b['slug']}.jobs.personio.{tld}/xml?language=en")
    if (r is None or r.status_code != 200) and tld == "de":
        r = get(f"https://{b['slug']}.jobs.personio.com/xml?language=en")
        tld = "com"
    if r is None or r.status_code != 200 or b"<workzag-jobs" not in r.content[:500] and b"<position" not in r.content:
        return False, []
    try:
        root = ET.fromstring(r.content)
    except ET.ParseError:
        return False, []
    out = []
    for p in root.iter("position"):
        pid = p.findtext("id")
        desc = "\n".join(html_to_text((d.findtext("name") or "") + "<br>" + (d.findtext("value") or ""))
                         for d in p.iter("jobDescription"))
        locs = [p.findtext("office") or ""] + [o.text or "" for o in p.iter("additionalOffice")]
        out.append({
            "company": p.findtext("subcompany") or b.get("company") or b["slug"], "title": p.findtext("name") or "",
            "url": f"https://{b['slug']}.jobs.personio.{tld}/job/{pid}", "locations": [l for l in locs if l],
            "posted_at": (p.findtext("createdAt") or "")[:10] or None, "description": desc,
            "key": f"personio:{b['slug']}:{pid}", "dept": p.findtext("department") or "",
        })
    return True, out


WD_SEARCHES = ["intern", "praktikum", "placement", "stage", "werkstudent"]


def workday(b):
    base = f"https://{b['host']}/wday/cxs/{b['tenant']}/{b['site']}"
    seen, out, ok = set(), [], False
    for term in WD_SEARCHES:
        offset = 0
        while offset < 1000:
            r = post(f"{base}/jobs", json={"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": term},
                     headers={"Content-Type": "application/json"})
            if r is None or r.status_code != 200:
                break
            ok = True
            data = r.json()
            posts = data.get("jobPostings") or []
            for j in posts:
                path = j.get("externalPath")
                if not path or path in seen:
                    continue
                seen.add(path)
                loc = j.get("locationsText") or ""
                out.append({
                    "company": b.get("company") or b["tenant"], "title": j.get("title", ""),
                    "url": f"https://{b['host']}/{b['site']}{path}", "locations": [loc] if loc else [],
                    "multi_location": bool(re.match(r"^\d+ Locations?$", loc, re.I)),
                    "posted_at": None, "posted_text": j.get("postedOn") or "", "description": "",
                    "key": f"wd:{b['tenant']}:{re.sub(r'-[0-9]{1,2}$', '', path.rsplit('_', 1)[-1])}", "_detail": ("workday", base, path),
                    "dept": "",
                })
            offset += 20
            if offset >= (data.get("total") or 0) or not posts:
                break
    return ok, out


FETCHERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "smartrecruiters": smartrecruiters,
            "workable": workable, "recruitee": recruitee, "personio": personio, "workday": workday}


def fetch_detail(detail: tuple) -> dict:
    """Returns {"description": str, "locations": [...] (optional), "url": str (optional)}."""
    kind = detail[0]
    try:
        if kind == "workday":
            _, base, path = detail
            r = get(base + path)
            if r is None or r.status_code != 200:
                return {}
            info = r.json().get("jobPostingInfo") or {}
            locs = [info.get("location", "")] + list(info.get("additionalLocations") or [])
            if info.get("country"):
                c = info["country"]
                locs.append(c.get("descriptor", "") if isinstance(c, dict) else str(c))
            return {"description": html_to_text(info.get("jobDescription")), "locations": [l for l in locs if l],
                    "posted_at": info.get("startDate"), "url": info.get("externalUrl")}
        if kind == "smartrecruiters":
            _, slug, jid = detail
            r = get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{jid}")
            if r is None or r.status_code != 200:
                return {}
            j = r.json()
            secs = ((j.get("jobAd") or {}).get("sections") or {})
            desc = "\n".join(html_to_text((secs.get(k) or {}).get("title", "") + "<br>" + (secs.get(k) or {}).get("text", ""))
                             for k in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"))
            return {"description": desc, "url": j.get("postingUrl") or None}
        if kind == "workable":
            _, slug, code = detail
            r = get(f"https://apply.workable.com/api/v2/accounts/{slug}/jobs/{code}")
            if r is None or r.status_code != 200:
                return {}
            j = r.json()
            return {"description": html_to_text((j.get("description") or "") + "<p>Requirements</p>" +
                                                (j.get("requirements") or "") + "<p>Benefits</p>" + (j.get("benefits") or ""))}
    except Exception:
        return {}
    return {}


def probe(name: str) -> list[dict]:
    """Try a company name on every supported ATS; return boards that answered with jobs."""
    found = []
    cands = [
        {"ats": "greenhouse", "slug": name, "region": "us"},
        {"ats": "greenhouse", "slug": name, "region": "eu"},
        {"ats": "lever", "slug": name, "region": "us"},
        {"ats": "lever", "slug": name, "region": "eu"},
        {"ats": "ashby", "slug": name},
        {"ats": "smartrecruiters", "slug": name},
        {"ats": "workable", "slug": name},
        {"ats": "recruitee", "slug": name},
        {"ats": "personio", "slug": name, "tld": "de"},
    ]
    for b in cands:
        try:
            if b["ats"] == "greenhouse":
                base = "https://boards-api.eu.greenhouse.io" if b["region"] == "eu" else "https://boards-api.greenhouse.io"
                r = get(f"{base}/v1/boards/{name}/jobs", retries=0, timeout=15)
                if r is not None and r.status_code == 200 and r.json().get("jobs"):
                    found.append(b)
            elif b["ats"] == "lever":
                base = "https://api.eu.lever.co" if b["region"] == "eu" else "https://api.lever.co"
                r = get(f"{base}/v0/postings/{name}?mode=json&limit=1", retries=0, timeout=15)
                if r is not None and r.status_code == 200 and isinstance(r.json(), list) and r.json():
                    found.append(b)
            elif b["ats"] == "ashby":
                r = get(f"https://api.ashbyhq.com/posting-api/job-board/{name}", retries=0, timeout=15)
                if r is not None and r.status_code == 200 and r.json().get("jobs"):
                    found.append(b)
            elif b["ats"] == "smartrecruiters":
                r = get(f"https://api.smartrecruiters.com/v1/companies/{name}/postings?limit=1", retries=0, timeout=15)
                if r is not None and r.status_code == 200 and r.json().get("totalFound", 0) > 0:
                    found.append(b)
            elif b["ats"] == "workable":
                r = post(f"https://apply.workable.com/api/v3/accounts/{name}/jobs", json={"query": ""}, retries=0, timeout=15)
                if r is not None and r.status_code == 200 and r.json().get("results"):
                    found.append(b)
            elif b["ats"] == "recruitee":
                r = get(f"https://{name}.recruitee.com/api/offers/", retries=0, timeout=15)
                if r is not None and r.status_code == 200 and r.json().get("offers"):
                    found.append(b)
            elif b["ats"] == "personio":
                ok, posts = personio(b)
                if ok and posts:
                    found.append(b)
        except Exception:
            continue
    return found


def _ms(ts):
    if not ts:
        return None
    from datetime import datetime, timezone
    try:
        return datetime.fromtimestamp(int(ts) / 1000, tz=timezone.utc).date().isoformat()
    except Exception:
        return None
