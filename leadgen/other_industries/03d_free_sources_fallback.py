"""
OTHER-INDUSTRIES COPY (generated from leadgen/03d_free_sources_fallback.py): runs inside leadgen/other_industries/ on the non-medical
leads of the owner's existing list. Paths resolve to this folder. Free sources only.

Step 3d (fallback round 2): more FREE sources for leads still without a verified website.
  1. CT business registry (data.ct.gov n7gp-d28j) business emails -> email domain, matched by name + town
  2. Overture Places, ALL categories in the two counties (Step 1 only took medical-tagged places),
     matched by phone or name + town
  3. OpenStreetMap healthcare entries with a website, matched by phone or name + town (no ZIP needed)
Every candidate is verified with the same evidence rules as Step 3. Updates data/03_with_websites.csv.
Run:  python 03d_free_sources_fallback.py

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
import csv, json, math, os, random, re, socket, sys, threading, time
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




# ---------------------------------------------------------------- fallback 2 main
CT_REG = CACHE / "ct_registry_emails.csv"
OV_ALL = CACHE / "overture_all_bbox.json"
OSM_RAW = CACHE / "osm_raw.json"
CT_TOWNS = ["AVON", "BERLIN", "BLOOMFIELD", "BRISTOL", "BURLINGTON", "CANTON", "EAST GRANBY", "EAST HARTFORD", "EAST WINDSOR",
            "ENFIELD", "FARMINGTON", "GLASTONBURY", "GRANBY", "HARTFORD", "HARTLAND", "MANCHESTER", "MARLBOROUGH", "NEW BRITAIN",
            "NEWINGTON", "PLAINVILLE", "ROCKY HILL", "SIMSBURY", "SOUTH WINDSOR", "SOUTHINGTON", "SUFFIELD", "WEST HARTFORD",
            "WETHERSFIELD", "WINDSOR", "WINDSOR LOCKS", "PLANTSVILLE", "KENSINGTON", "UNIONVILLE", "COLLINSVILLE", "FORESTVILLE",
            "WEATOGUE", "BROAD BROOK", "SOUTH GLASTONBURY", "WEST SIMSBURY", "TARIFFVILLE", "MILLDALE", "EAST BERLIN"]
NOT_PRACTICE_DOMAIN = re.compile(r"(cpa|tax|account|legal|law|agent|filing|incorp|registered|corporat|bookkeep|payroll)")


def nname(s):
    s = re.sub(r"\b(llc|inc|corp|corporation|co|ltd|pc|pllc|llp|dmd|dds|md|the|of|and)\b", " ", str(s or "").lower())
    return re.sub(r"[^a-z0-9]", "", s)


def ntown(s):
    return re.sub(r"[^a-z]", "", str(s or "").lower())


def get_ct_registry():
    if CT_REG.exists():
        return pd.read_csv(CT_REG, dtype=str, keep_default_na=False)
    towns = ",".join(f"'{t}'" for t in CT_TOWNS)
    rows, off = [], 0
    while True:
        try:
            r = requests.get("https://data.ct.gov/resource/n7gp-d28j.json", headers=UA, timeout=180, params={
                "$select": "name,billingstreet,billingcity,billingpostalcode,business_email_address",
                "$where": f"upper(billingcity) in ({towns}) AND business_email_address IS NOT NULL AND upper(status)='ACTIVE'",
                "$order": "name", "$limit": 50000, "$offset": off})
            r.raise_for_status()
            j = r.json()
        except Exception as e:
            log(f"CT registry download failed ({type(e).__name__}); skipped this run (not cached)")
            return pd.DataFrame(columns=["name", "billingcity", "business_email_address"])
        rows += j
        log(f"   CT registry: {len(rows):,} rows")
        if len(j) < 50000:
            break
        off += 50000
    df = pd.DataFrame(rows).fillna("")
    df.to_csv(CT_REG, index=False, encoding="utf-8-sig")
    return df


def get_overture_all():
    if OV_ALL.exists():
        return json.loads(OV_ALL.read_text(encoding="utf-8"))
    import duckdb
    release = "2026-11-18.0"
    try:
        cat = requests.get("https://stac.overturemaps.org/catalog.json", timeout=30).json()
        ids = sorted({m.group(1) for m in (re.search(r"(\d{4}-\d{2}-\d{2}\.\d+)", l.get("href", ""))
                                           for l in cat.get("links", [])) if m})
        release = ids[-1] if ids else release
    except Exception:
        pass
    src = f"read_parquet('s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*', hive_partitioning=1)"
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    log(f"Overture (all categories, release {release}): downloading places with a website ...")
    q = f"""SELECT names.primary AS name, to_json(addresses) AS addresses, to_json(phones) AS phones,
                   to_json(websites) AS websites
            FROM {src}
            WHERE bbox.xmin BETWEEN -73.15 AND -72.05 AND bbox.ymin BETWEEN 41.50 AND 42.32
              AND websites IS NOT NULL"""
    cur = con.execute(q)
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    OV_ALL.write_text(json.dumps(rows, default=str), encoding="utf-8")
    log(f"   {len(rows):,} places with a website")
    return rows


def jl(v):
    if v in (None, "", "null"):
        return []
    if isinstance(v, (list, dict)):
        return v
    try:
        return json.loads(v)
    except Exception:
        return []


def main():
    from rapidfuzz import fuzz
    log("Step 3d started")
    df = pd.read_csv(OUT, dtype=str, keep_default_na=False)
    leads = df.to_dict("records")
    before = sum(1 for l in leads if l["website"])
    left = [l for l in leads if not l["website"]]
    prog = load_progress()
    ents = []          # (source, name, town, phones, domain)
    for r in get_ct_registry().to_dict("records"):
        em = str(r.get("business_email_address", "")).lower().strip()
        if "@" not in em:
            continue
        dom = em.split("@")[-1]
        if dom in PERSONAL_EMAIL or DIRECTORY.search(dom) or NOT_PRACTICE_DOMAIN.search(dom):
            continue
        ents.append(("ct_registry_email", r.get("name", ""), r.get("billingcity", ""), set(), dom))
    n_reg = len(ents)
    for p in get_overture_all():
        web = next(iter(jl(p.get("websites"))), "")
        dom = host_of(web) if web else ""
        if not dom or DIRECTORY.search(dom):
            continue
        town = next((a.get("locality") or "" for a in jl(p.get("addresses"))), "")
        phones = {digits10(x) for x in jl(p.get("phones")) if digits10(x)}
        ents.append(("overture_all", p.get("name") or "", town, phones, dom))
    n_ov = len(ents) - n_reg
    if OSM_RAW.exists():
        for e in json.loads(OSM_RAW.read_text(encoding="utf-8")):
            t = e.get("tags", {}) or {}
            web = t.get("website") or t.get("contact:website") or ""
            if not web or not t.get("name") or DIRECTORY.search(host_of(web)):
                continue
            ph = {digits10(t.get("phone") or t.get("contact:phone"))} - {""}
            ents.append(("osm_all", t["name"], t.get("addr:city", ""), ph, host_of(web)))
    log(f"entities with a website / email domain: CT registry {n_reg:,}, Overture {n_ov:,}, OSM {len(ents)-n_reg-n_ov:,}")
    by_phone, by_town = {}, {}
    for e in ents:
        for p in e[3]:
            by_phone.setdefault(p, []).append(e)
        by_town.setdefault(ntown(e[2]), []).append(e)
    cands, kinds = [], {"phone": 0, "name_exact": 0, "name_fuzzy": 0}
    for l in left:
        phones = {digits10(l["phone"])} | {digits10(p) for p in str(l.get("all_phones", "")).split("|")}
        phones.discard("")
        found = {}
        for p in phones:
            for e in by_phone.get(p, []):
                found[(e[4], e[0])] = "phone"
        ln = nname(l["name"])
        for e in by_town.get(ntown(l["city"]), []):
            en = nname(e[1])
            if not ln or not en:
                continue
            if en == ln:
                found.setdefault((e[4], e[0]), "name_exact")
            elif len(ln) >= 8 and fuzz.token_set_ratio(l["name"].lower(), str(e[1]).lower()) >= 92:
                found.setdefault((e[4], e[0]), "name_fuzzy")
        for (dom, src), kind in list(found.items())[:4]:
            cands.append((l, dom, src))
            kinds[kind] += 1
    cands = list({(c[0]["lead_id"], c[1]): c for c in cands}.values())
    log(f"Stage 3d: {len(cands)} candidates for {len({c[0]['lead_id'] for c in cands})} of {len(left)} leads; matched by {kinds}")
    run_candidates(cands, prog)
    base = pd.read_csv(INP, dtype=str, keep_default_na=False)
    write_output(base, {}, prog)
    out = pd.read_csv(OUT, dtype=str, keep_default_na=False)
    now = (out["website"] != "").sum()
    log("---- SUMMARY (3d) ----")
    log(f"  verified websites: {before} -> {now} (+{now-before}; {before/len(out)*100:.1f}% -> {now/len(out)*100:.1f}%)")
    log(f"  by source: {out['website_source'].value_counts().to_dict()}")
    log(f"  confidence: {out['website_confidence'].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
