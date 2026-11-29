"""
OTHER-INDUSTRIES COPY (generated from leadgen/03e_render_and_address_match.py): runs inside leadgen/other_industries/ on the non-medical
leads of the owner's existing list. Paths resolve to this folder. Free sources only.

Step 3e: recover more websites for leads still without one (free).
  1. Overture places of ANY category with a website at the same house number + street + ZIP as the lead
  2. Playwright re-render (12 tabs, timeout on page load only, scroll to bottom) of every candidate that loaded
     but showed none of the practice's details: JS-built sites (Wix, Squarespace, GoDaddy) look empty to requests
Same evidence scoring as Step 3 (confirmed >= 80, likely >= 35). Updates data/03_with_websites.csv.
Run:  python 03e_render_and_address_match.py

Step 3 text follows -- find and VERIFY a practice website for every lead.

Run:  python 03_find_websites.py
Reads:  data/02_filtered_leads.csv
Writes: data/03_with_websites.csv  (website, website_source, website_confidence, website_evidence, ...)
Caches: data/raw_cache/web_progress.csv (verified candidates), data/raw_cache/ddgs_cache.jsonl (searches)

Stages (cheapest first, each resumable):
  A. website already in the data, and the domain of the lead's email
  B. DNS-checked name guesses (practicename.com ...)
  C. ddgs search for what's left (slow, polite; stops if blocked)
  (Brave Search is skipped: no BRAVE_API_KEY and it needs your cost approval first.)
Every candidate is visited and scored (website_resolver.py scoring):
  phone shown +100, street address shown +80, same domain as lead email +60, listed by Overture/OSM +50,
  name+town +35 (name+state +20), none of the practice's details shown -50, parked/directory rejected.
  Confirmed >= 80, Likely >= 35, anything lower is cleared (old value kept in previous_website).
(Wikidata +40 and RDAP +15 are not used: negligible for small practices.)
"""
import asyncio, csv, json, math, os, random, re, socket, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

BASE = Path(__file__).resolve().parent
DATA, CACHE, LOGS = BASE / "data", BASE / "data" / "raw_cache", BASE / "logs"
INP, OUT = DATA / "02_filtered_leads.csv", DATA / "03_with_websites.csv"
PROG, SEARCH = CACHE / "web_progress.csv", CACHE / "ddgs_cache.jsonl"
LOG = LOGS / f"03_websites_{datetime.now():%Y%m%d_%H%M%S}.log"
UA = {"User-Agent": "Mozilla/5.0 (compatible; lead-research-script/1.0; contact: intelldraw@gmail.com)"}
WORKERS, CHUNK, T0 = 16, 150, time.time()
SEARCH_BUDGET_MIN = 100
DDGS_DISABLED = True   # ddgs throttled/timed out repeatedly on 2026-11-27 (dead end): only cached searches are reused
LOCK = threading.Lock()
socket.setdefaulttimeout(6)


def log(m):
    line = f"[{time.time()-T0:6.0f}s] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


PERSONAL_EMAIL = {"gmail.com", "yahoo.com", "hotmail.com", "aol.com", "outlook.com", "icloud.com", "msn.com",
                  "comcast.net", "sbcglobal.net", "att.net", "verizon.net", "live.com", "me.com", "cox.net",
                  "optonline.net", "snet.net", "charter.net", "mac.com", "protonmail.com", "earthlink.net"}
DIRECTORY = re.compile(
    r"facebook|instagram|twitter|x\.com|linkedin|youtube|yelp|healthgrades|webmd|zocdoc|vitals\.com|npidb|npino|"
    r"npiprofile|mapquest|yellowpages|yp\.com|bbb\.org|doximity|ratemds|usnews|psychologytoday|google\.|bing\.|"
    r"wikipedia|cityfos|manta\.com|chamberofcommerce|superpages|buzzfile|dnb\.com|zoominfo|opencorporates|bizapedia|"
    r"birdeye|sharecare|wellness\.com|caredash|hospitaldata|findatopdoc|doctor\.com|medicare\.gov|cms\.gov|"
    r"data\.ct\.gov|opengovus|corporationwiki|mass\.gov|ct\.gov|cylex|foursquare|nextdoor|alignable|tripadvisor|"
    r"pinterest|tiktok|indeed|glassdoor|ziprecruiter|careers|dentistfinder|1800dentist|opencare|dentalplans|"
    r"aetna|cigna|anthem|bcbs|humana|uhc|unitedhealthcare|kareo|business\.site|sites\.google|carecredit|"
    r"allbiz|merchantcircle|local\.com|citysearch|showmelocal|clinicsearch|usa\.com|chamberofcommerce|"
    r"hartfordbusiness|patch\.com|loopnet|crexi|zillow|realtor|trulia|apartments|city-data|lawyers\.com|avvo|"
    r"justia|findlaw|ancestry|whitepages|radaris|spokeo|mylife|cybo|ctbusinessregistry|dandb|nuwber|beenverified")
PARKED = re.compile(r"domain is for sale|buy this domain|this domain (may be|is) for sale|domain parking|parked (free|domain)|"
                    r"sedo\.com|hugedomains|godaddy\.com/domainsearch|coming soon|under construction|"
                    r"website (is )?(expired|suspended)|account suspended|this site can.t be reached", re.I)
GENERIC = {"law", "legal", "lawyer", "lawyers", "attorney", "attorneys", "firm", "offices", "insurance", "agency", "agencies", "cpa", "cpas", "accounting", "accountants", "tax", "taxes", "bookkeeping", "realty", "real", "estate", "properties", "property", "management", "managers", "rentals", "apartments", "fitness", "gym", "club", "training", "veterinary", "animal", "hospital", "pet", "pets", "grooming", "kennel", "child", "children", "childrens", "learning", "academy", "daycare", "preschool", "early", "kids", "school", "nursery", "development", "group", "dental", "dentistry", "dentist", "medical", "medicine", "associates", "associate", "group", "center", "centre",
           "clinic", "health", "healthcare", "care", "family", "practice", "office", "the", "and", "of", "llc", "inc", "pc",
           "pllc", "llp", "corp", "dds", "dmd", "md", "do", "physicians", "physician", "services", "specialists",
           "specialist", "pediatric", "pediatrics", "physical", "therapy", "rehab", "chiropractic", "chiropractor",
           "optometry", "eye", "vision", "orthodontics", "orthopedic", "orthopaedic", "surgery", "surgical", "urgent",
           "imaging", "radiology", "laboratory", "foot", "ankle", "hearing", "audiology", "wellness", "podiatry",
           "ct", "ma", "of", "llc.", "p.c.", "dr", "dr."}


# ---------------------------------------------------------------- helpers
def digits10(s):
    d = re.sub(r"\D", "", str(s or ""))
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d if len(d) == 10 else ""


def host_of(url):
    h = urlparse(url if "//" in url else "//" + url).netloc.lower().split(":")[0]
    return h[4:] if h.startswith("www.") else h


def sig_tokens(name):
    toks = [t for t in re.findall(r"[a-z0-9]+", str(name).lower()) if len(t) >= 3 and t not in GENERIC]
    return toks or [t for t in re.findall(r"[a-z0-9]+", str(name).lower()) if len(t) >= 3]


STREET_SUFFIXES = {"ST", "STREET", "RD", "ROAD", "AVE", "AV", "AVENUE", "DR", "DRIVE", "LN", "LANE", "CT", "COURT", "CIR",
                   "CIRCLE", "BLVD", "WAY", "PL", "PLACE", "TER", "TERRACE", "PKWY", "HWY", "TPKE", "TURNPIKE", "SQ",
                   "PLZ", "PLAZA", "EXT", "TRL", "N", "S", "E", "W", "NORTH", "SOUTH", "EAST", "WEST", "OLD", "THE",
                   "ROUTE", "RTE", "RT", "US", "STATE", "MT", "SAINT"}


def parse_address(street):
    s = str(street or "").upper()
    s = re.split(r"\b(SUITE|STE|UNIT|FL|FLOOR|BLDG|BUILDING|RM|ROOM|APT)\b|#|,", s)[0]
    m = re.match(r"\s*(\d+)[A-Z]?(?:\s*-\s*\d+[A-Z]?)?\s+(.*)", s)
    if not m:
        return "", ""
    words = [w for w in re.findall(r"[A-Z0-9]+", m.group(2)) if w not in STREET_SUFFIXES]
    if not words:
        words = re.findall(r"[A-Z0-9]+", m.group(2))[:1]
    return m.group(1), (max(words, key=len) if words else "").lower()


# ---------------------------------------------------------------- fetching
_robots, _rlock = {}, threading.Lock()


def allowed(url):
    h = urlparse(url)
    base = f"{h.scheme}://{h.netloc}"
    with _rlock:
        rp = _robots.get(base)
    if rp is None:
        rp = robotparser.RobotFileParser()
        try:
            r = requests.get(base + "/robots.txt", headers=UA, timeout=8)
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except requests.RequestException:
            rp.parse([])
        with _rlock:
            _robots[base] = rp
    try:
        return rp.can_fetch(UA["User-Agent"], url)
    except Exception:
        return True


def fetch(url):
    """-> (html, final_url, status). status: ok | blocked | dead (definitive) | transient (retry later)."""
    try:
        if not allowed(url):
            return "", url, "blocked"
        r = requests.get(url, headers=UA, timeout=(6, 12), stream=True, allow_redirects=True)
        if r.status_code in (403, 404, 410):
            return "", url, "dead"
        if r.status_code >= 500 or r.status_code == 429:
            return "", url, "transient"
        ct = r.headers.get("Content-Type", "")
        if "html" not in ct and "text" not in ct:
            return "", url, "dead"
        raw = b""
        for chunk in r.iter_content(65536):
            raw += chunk
            if len(raw) >= 800_000:
                break
        r.close()
        return raw.decode(r.encoding or "utf-8", "ignore"), r.url, "ok"
    except (requests.exceptions.SSLError, requests.exceptions.TooManyRedirects):
        return "", url, "dead"
    except requests.RequestException:
        return "", url, "transient"


def fetch_site(domain):
    """Try https/http and www/non-www; return first good page."""
    status = "dead"
    for scheme in ("https", "http"):
        for pre in ("", "www."):
            html, final, st = fetch(f"{scheme}://{pre}{domain}/")
            if st == "ok":
                return html, final, "ok"
            if st == "transient":
                status = "transient"
            if st == "blocked":
                return "", final, "blocked"
        if status == "transient" and scheme == "https":
            continue
    return "", "", status


PHONE_RE = re.compile(r"\(?\b(\d{3})\)?[\s.\-–]*(\d{3})[\s.\-–]*(\d{4})\b")


def page_info(html):
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    tels = " ".join(a.get("href", "") for a in soup.find_all("a", href=True) if a["href"].lower().startswith(("tel:", "callto:")))
    contact = ""
    for a in soup.find_all("a", href=True):
        t = (a.get_text(" ", strip=True) + " " + a["href"]).lower()
        if re.search(r"contact|location|about|find-us|visit", t) and not a["href"].startswith(("mailto:", "tel:", "#")):
            contact = a["href"]; break
    for s in list(soup(["script", "style", "noscript"])):
        if s.attrs is not None and s.attrs.get("type") != "application/ld+json":
            s.decompose()
    text = soup.get_text(" ", strip=True)
    return title, text, tels, contact


def evidence(lead, domain, texts, titles, tels, source):
    """Score a candidate with the website_resolver evidence table."""
    blob = " ".join(texts).lower()
    ttl = " ".join(titles).lower()
    found = {m.group(1) + m.group(2) + m.group(3) for m in PHONE_RE.finditer(blob + " " + " ".join(tels))}
    found |= {digits10(t) for t in tels if digits10(t)}
    mine = {digits10(lead[c]) for c in ("phone", "auth_official_phone") if digits10(lead[c])}
    mine |= {digits10(p) for p in str(lead.get("all_phones", "")).split("|") if digits10(p)}
    ev, score = [], 0
    phone_hit = bool(mine & found)
    num, core = parse_address(lead["street"])
    addr_hit = bool(num and core and re.search(rf"\b{num}\b[^a-z0-9]{{0,3}}(?:[a-z]+\.? ){{0,3}}{re.escape(core)}", blob))
    toks = sig_tokens(lead["name"])
    need = max(1, math.ceil(0.6 * len(toks)))
    name_hit = sum(t in blob or t in ttl for t in toks) >= need and len(toks) > 0
    town = str(lead["city"]).lower()
    town_hit = bool(town) and town in blob
    state_hit = bool(re.search(rf"\b{lead['state'].lower()}\b|connecticut|massachusetts", blob))
    em = str(lead.get("email", "")).lower()
    if phone_hit:
        score += 100; ev.append("phone")
    if addr_hit:
        score += 80; ev.append("address")
    if "@" in em and em.split("@")[-1] == domain:
        score += 60; ev.append("email_domain")
    if source in ("existing_site", "email_domain") and re.search(r"Overture|OSM", str(lead.get("sources", ""))) and name_hit:
        score += 50; ev.append("listed_overture_osm")
    if name_hit and town_hit:
        score += 35; ev.append("name+town")
    elif name_hit and state_hit:
        score += 20; ev.append("name+state")
    if not (phone_hit or addr_hit or name_hit):
        score -= 50; ev.append("no_details_shown")
    return score, ev


def verify(lead, domain, source):
    """-> dict(status, score, evidence, url). Visits home page (+ one contact page if needed)."""
    if DIRECTORY.search(domain):
        return {"status": "rejected", "score": -999, "evidence": "directory_domain", "url": ""}
    html, final, st = fetch_site(domain)
    if st != "ok":
        return {"status": st, "score": -999, "evidence": st, "url": ""}
    title, text, tels, contact = page_info(html)
    if PARKED.search(text[:4000]) and len(text) < 3000:
        return {"status": "rejected", "score": -999, "evidence": "parked", "url": final}
    if DIRECTORY.search(host_of(final)):
        return {"status": "rejected", "score": -999, "evidence": "redirects_to_directory", "url": final}
    texts, titles, tl = [text], [title], list(tels.split())
    score, ev = evidence(lead, domain, texts, titles, tl, source)
    if score < 80 and contact:
        h2, f2, s2 = fetch(urljoin(final, contact))
        if s2 == "ok":
            t2, x2, tel2, _ = page_info(h2)
            texts.append(x2); titles.append(t2); tl += tel2.split()
            score, ev = evidence(lead, domain, texts, titles, tl, source)
    return {"status": "ok", "score": score, "evidence": "+".join(ev), "url": final}


# ---------------------------------------------------------------- progress
def load_progress():
    d = {}
    if PROG.exists():
        for r in pd.read_csv(PROG, dtype=str, keep_default_na=False).itertuples(index=False):
            d[r.key] = r._asdict()
    return d


def save_progress(d):
    tmp = PROG.with_suffix(".tmp")
    pd.DataFrame(list(d.values())).to_csv(tmp, index=False, encoding="utf-8-sig")
    os.replace(tmp, PROG)


def run_candidates(cands, prog):
    """cands: list of (lead dict, domain, source). Verifies in chunks, caches non-transient results."""
    todo = [c for c in cands if f"{c[0]['lead_id']}|{c[1]}" not in prog]
    log(f"   verifying {len(todo)} candidates ({len(cands)-len(todo)} already cached)")
    try:
        for i in range(0, len(todo), CHUNK):
            chunk = todo[i:i + CHUNK]
            with ThreadPoolExecutor(WORKERS) as ex:
                res = list(ex.map(lambda c: verify(c[0], c[1], c[2]), chunk))
            for (lead, dom, src), r in zip(chunk, res):
                if r["status"] == "transient":
                    continue                                     # retry on a later run
                prog[f"{lead['lead_id']}|{dom}"] = {"key": f"{lead['lead_id']}|{dom}", "lead_id": lead["lead_id"],
                                                    "domain": dom, "source": src, **{k: r[k] for k in ("status", "score", "evidence", "url")}}
            save_progress(prog)
            log(f"   {min(i+CHUNK, len(todo))}/{len(todo)} verified")
    except KeyboardInterrupt:
        save_progress(prog); log("Ctrl+C: progress saved"); raise


def best_for(lead_id, prog):
    best = None
    for k, v in prog.items():
        if v["lead_id"] == lead_id and v["status"] == "ok" and float(v["score"]) >= 35:
            if best is None or float(v["score"]) > float(best["score"]):
                best = v
    return best


# ---------------------------------------------------------------- name guesses + search
def dns_ok(domain):
    try:
        socket.gethostbyname(domain)
        return True
    except OSError:
        return False


def name_guesses(lead):
    nm = re.sub(r"\b(llc|inc|pc|pllc|llp|dds|dmd|md|do|corp|ltd)\b\.?", " ", str(lead["name"]).lower())
    nm = re.sub(r"&", " and ", nm)
    words = re.findall(r"[a-z0-9]+", nm)
    if not words:
        return []
    full = "".join(words)
    nogen = "".join(w for w in words if w not in ("the", "and", "of"))
    sig = "".join(sig_tokens(lead["name"])[:3])
    city = re.sub(r"[^a-z]", "", str(lead["city"]).lower())
    st = lead["state"].lower()
    bases = list(dict.fromkeys(b for b in (full, nogen, sig, "-".join(words), sig + city, sig + st, full + st) if 5 <= len(b) <= 40))
    return [b + t for b in bases[:6] for t in (".com", ".org")][:10]


def domain_matches_name(domain, name):
    lab = re.sub(r"[^a-z0-9]", "", domain.split(".")[0])
    toks = sig_tokens(name)
    return bool(toks) and (any(len(t) >= 4 and t in lab for t in toks) or
                           sum(t in lab for t in toks) >= max(1, math.ceil(0.5 * len(toks))))


def ddgs_search(query, cache):
    if query in cache:
        return cache[query]
    if DDGS_DISABLED:
        raise LookupError("ddgs disabled")
    from ddgs import DDGS
    try:
        res = list(DDGS().text(query, max_results=8, region="us-en"))
    except Exception as e:
        if "No results found" in str(e):          # an empty answer, not a block
            res = []
        else:
            raise
    out = [{"href": r.get("href", ""), "title": r.get("title", ""), "body": r.get("body", "")} for r in res]
    cache[query] = out
    with open(SEARCH, "a", encoding="utf-8") as f:
        f.write(json.dumps({"q": query, "r": out}) + "\n")
    return out


def run_candidates_quiet(cl, prog):
    for lead, dom, src in cl:
        k = f"{lead['lead_id']}|{dom}"
        if k in prog:
            continue
        r = verify(lead, dom, src)
        if r["status"] != "transient":
            prog[k] = {"key": k, "lead_id": lead["lead_id"], "domain": dom, "source": src,
                       **{x: r[x] for x in ("status", "score", "evidence", "url")}}


def write_output(df, byid, prog):
    out = df.copy()
    out["previous_website"] = out["website"]
    cols = {"website": [], "website_source": [], "website_confidence": [], "website_evidence": [], "website_score": [], "practice_domain": []}
    for lid in out["lead_id"]:
        b = best_for(lid, prog)
        if b:
            sc = float(b["score"])
            site = b["url"] or f"https://{b['domain']}/"
            vals = (site, b["source"], "confirmed" if sc >= 80 else "likely", b["evidence"], int(sc), b["domain"])
        else:
            vals = ("", "", "", "", "", "")
        for k, v in zip(cols, vals):
            cols[k].append(v)
    for k, v in cols.items():
        out[k] = v
    out.loc[out["website"] == out["previous_website"], "previous_website"] = ""
    tmp = OUT.with_suffix(".tmp")
    out.to_csv(tmp, index=False, encoding="utf-8-sig")
    try:
        os.replace(tmp, OUT)
    except PermissionError:
        log("Close 03_with_websites.csv in Excel and rerun"); sys.exit(1)


def summary(df, byid, prog, blocked):
    out = pd.read_csv(OUT, dtype=str, keep_default_na=False)
    n, w = len(out), (out["website"] != "").sum()
    log("---- SUMMARY ----")
    log(f"  leads {n}; verified website {w} ({w/n*100:.1f}%) [target 70%]")
    log(f"  confidence: {out['website_confidence'].value_counts().to_dict()}")
    log(f"  by source: {out['website_source'].value_counts().to_dict()}")
    log(f"  cleared (had a website, failed verification): {((out['previous_website']!='') & (out['website']=='')).sum()}")
    log(f"  replaced with a different verified site: {((out['previous_website']!='') & (out['website']!='')).sum()}")
    log(f"  ddgs blocked: {blocked}; Brave skipped (no key); time {time.time()-T0:.0f}s")




# ---------------------------------------------------------------- 03e main
OV_ALL = CACHE / "overture_all_bbox.json"
RENDER_TABS = 12


def jl(v):
    if v in (None, "", "null"):
        return []
    if isinstance(v, (list, dict)):
        return v
    try:
        return json.loads(v)
    except Exception:
        return []


def zip5(z):
    d = re.sub(r"\D", "", str(z or ""))
    return d[:5].zfill(5) if d else ""


def address_candidates(left):
    """Overture places (any category) with a website at the SAME house number + street + ZIP as the lead."""
    if not OV_ALL.exists():
        log("   overture_all_bbox.json missing (run 03d first); address match skipped")
        return []
    idx = {}
    for p in json.loads(OV_ALL.read_text(encoding="utf-8")):
        web = next(iter(jl(p.get("websites"))), "")
        dom = host_of(web) if web else ""
        if not dom or DIRECTORY.search(dom):
            continue
        for a in jl(p.get("addresses")):
            num, core = parse_address(a.get("freeform") or "")
            z = zip5(a.get("postcode"))
            if num and core and z:
                idx.setdefault((num, core, z), set()).add(dom)
    out = []
    for l in left:
        num, core = parse_address(l["street"])
        doms = idx.get((num, core, zip5(l["zip"])), set()) if num and core else set()
        if len(doms) <= 6:          # big buildings with many tenants: too ambiguous to try every site
            out += [(l, d, "overture_address") for d in sorted(doms)]
    return out


async def render_all(items):
    """items: list of (key, lead, domain). Returns {key: (html_pages, final_url)} for pages that rendered."""
    from playwright.async_api import async_playwright
    sem = asyncio.Semaphore(RENDER_TABS)
    out = {}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)

        async def render(url):
            ctx = await browser.new_context(user_agent=UA["User-Agent"])
            page = await ctx.new_page()
            try:
                await page.goto(url, timeout=35000, wait_until="domcontentloaded")   # timeout applies to loading only
                await page.evaluate("async()=>{for(let i=0;i<10;i++){window.scrollBy(0,document.body.scrollHeight);"
                                    "await new Promise(r=>setTimeout(r,300));}}")
                await page.wait_for_timeout(700)
                return await page.content(), page.url
            except Exception:
                return "", ""
            finally:
                await ctx.close()

        async def one(key, lead, dom):
            async with sem:
                url = f"https://{dom}/"
                if not allowed(url):
                    return
                html, final = await render(url)
                if not html:
                    html, final = await render(f"http://{dom}/")
                if not html:
                    return
                pages = [html]
                _, _, _, contact = page_info(html)
                if contact:
                    h2, _ = await render(urljoin(final, contact))
                    if h2:
                        pages.append(h2)
                out[key] = (pages, final)

        await asyncio.gather(*[one(*it) for it in items])
        await browser.close()
    return out


def main():
    import asyncio as _a
    globals()["asyncio"] = _a
    log("Step 3e started")
    df = pd.read_csv(OUT, dtype=str, keep_default_na=False)
    leads = df.to_dict("records")
    byid = {l["lead_id"]: l for l in leads}
    before = sum(1 for l in leads if l["website"])
    left = [l for l in leads if not l["website"]]
    prog = load_progress()

    # stage 1: same-address Overture places
    cands = address_candidates(left)
    log(f"Stage 3e-1: {len(cands)} same-address Overture candidates for {len({c[0]['lead_id'] for c in cands})} leads")
    run_candidates(cands, prog)

    # stage 2: Playwright re-render of candidates that loaded but showed no practice details
    still = {l["lead_id"] for l in left if not best_for(l["lead_id"], prog)}
    weak = [(k, byid[v["lead_id"]], v["domain"]) for k, v in prog.items()
            if v["lead_id"] in still and v["status"] == "ok" and float(v["score"]) < 35 and "rendered" not in v.get("evidence", "")]
    log(f"Stage 3e-2: rendering {len(weak)} weak candidates for {len({w[1]['lead_id'] for w in weak})} leads ({RENDER_TABS} tabs)")
    done = 0
    try:
        for i in range(0, len(weak), 240):
            chunk = weak[i:i + 240]
            res = asyncio.run(render_all(chunk))
            for key, lead, dom in chunk:
                if key not in res:
                    prog[key]["evidence"] = (prog[key]["evidence"] + "+rendered_failed").strip("+")
                    continue
                pages, final = res[key]
                infos = [page_info(h) for h in pages]
                if PARKED.search(infos[0][1][:4000]) and len(infos[0][1]) < 3000:
                    prog[key].update(status="rejected", score=-999, evidence="parked+rendered")
                    continue
                if DIRECTORY.search(host_of(final or dom)):
                    prog[key].update(status="rejected", score=-999, evidence="redirects_to_directory+rendered")
                    continue
                score, ev = evidence(lead, dom, [x[1] for x in infos], [x[0] for x in infos],
                                     [t for x in infos for t in x[2].split()], prog[key]["source"])
                prog[key].update(score=score, evidence="+".join(ev) + "+rendered", url=final or prog[key]["url"])
            save_progress(prog)
            done += len(chunk)
            got = sum(1 for lid in still if best_for(lid, prog))
            log(f"   rendered {done}/{len(weak)}; leads recovered so far {got}")
    except KeyboardInterrupt:
        save_progress(prog); log("Ctrl+C: progress saved")
    base = pd.read_csv(INP, dtype=str, keep_default_na=False)
    write_output(base, byid, prog)
    out = pd.read_csv(OUT, dtype=str, keep_default_na=False)
    now = (out["website"] != "").sum()
    log("---- SUMMARY (3e) ----")
    log(f"  verified websites: {before} -> {now} (+{now-before}; {before/len(out)*100:.1f}% -> {now/len(out)*100:.1f}%)")
    log(f"  by source: {out['website_source'].value_counts().to_dict()}")
    log(f"  confidence: {out['website_confidence'].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
