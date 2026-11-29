"""
OTHER-INDUSTRIES COPY (generated from leadgen/04c_sitemap_emails.py): runs inside leadgen/other_industries/ on the non-medical
leads of the owner's existing list. Paths resolve to this folder. Free sources only.

Step 4c: more emails (free). Supersedes 04b; reuses data/raw_cache/crawl_results.jsonl.
  1. crawl any newly verified websites (as Step 4)
  2. Playwright render of every site that has yielded no email yet (12 tabs)
  3. sitemap pass: pages listed in sitemap.xml / robots.txt Sitemap: that look like contact, about, team,
     new-patient, forms, privacy or careers pages and were not reachable from the menu (JS menus)
Rewrites data/04_enriched_leads.csv.   Run:  python 04c_sitemap_emails.py

Step 4: decision makers, emails and buyer signals from each verified practice website.

Run:  python 04_enrich_contacts.py
Reads:  data/03_with_websites.csv
Writes: data/04_enriched_leads.csv
Caches: data/raw_cache/crawl_results.jsonl (one line per domain; transient failures not cached)

Pass 1: plain requests crawl (home + /about /team /staff /leadership /contact /providers ... depth 2), 16 workers.
Pass 2: Playwright (max 12 tabs, timeout on page load only, scrolls to bottom) for JS sites with little text.
Per site it extracts: people next to target titles, all emails (incl. mailto: and Cloudflare-obfuscated),
clinicians, and the buyer signals. Then per lead it builds the decision maker, the email pattern for the
practice, and the best DM email (scraped > pattern_matched > guessed). No mail servers are probed (MX lookup only).
"""
import asyncio, html as htmllib, json, os, re, sys, threading, time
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
INP, OUT, RES = DATA / "03_with_websites.csv", DATA / "04_enriched_leads.csv", CACHE / "crawl_results.jsonl"
LOG = LOGS / f"04_contacts_{datetime.now():%Y%m%d_%H%M%S}.log"
UA = {"User-Agent": "Mozilla/5.0 (compatible; lead-research-script/1.0; contact: intelldraw@gmail.com)"}
WORKERS, CHUNK, MAX_PAGES, T0 = 16, 120, 9, time.time()
LOCK = threading.Lock()


def log(m):
    line = f"[{time.time()-T0:6.0f}s] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ------------------------------------------------------------------ rules
TITLES = [  # (rank, normalized title, regex) - lower rank = better decision maker for cleaning (all 8 industries)
    (1, "Office Manager", r"office manager|office administrator|office coordinator|business office manager"),
    (1, "Firm/Practice Administrator", r"firm administrator|legal administrator|law office manager|practice manager|"
                                       r"practice administrator|hospital manager|clinic manager"),
    (1, "Center/Club Director", r"center director|program director|school director|child ?care director|club manager|"
                                r"general manager|facility director|facilities manager|facility manager|site director"),
    (1, "Property/Facilities Manager", r"property manager|community manager|building manager|portfolio manager|"
                                       r"maintenance (manager|director|supervisor)|director of property management"),
    (2, "Operations Manager", r"operations manager|director of operations|operations director|\bcoo\b|"
                              r"chief operating officer|business manager"),
    (2, "Administrator", r"\badministrator\b|administrative director"),
    (3, "Managing Partner/Principal", r"managing partner|managing member|managing director|managing attorney|"
                                      r"\bprincipal\b|senior partner|founding partner|name partner|agency principal"),
    (3, "Owner", r"\bowner\b|co-?owner|\bfounder\b|co-?founder|proprietor|agency owner|broker/owner|broker owner"),
    (4, "President/CEO", r"\bpresident\b|\bceo\b|chief executive"),
    (4, "Director", r"executive director|\bdirector\b"),
]
TITLE_RES = [(r, t, re.compile(p, re.I)) for r, t, p in TITLES]
ANY_TITLE = re.compile("|".join(p for _, _, p in TITLES), re.I)
CRED = r"(?:D\.?D\.?S\.?|D\.?M\.?D\.?|M\.?D\.?|D\.?O\.?|D\.?C\.?|O\.?D\.?|D\.?P\.?M\.?|D\.?P\.?T\.?|P\.?T\.?|O\.?T\.?R?\.?|Au\.?D\.?|P\.?A\.?-?C?|N\.?P\.?|A\.?P\.?R\.?N\.?|R\.?N\.?|F\.?A\.?C\.?[A-Z]*|M\.?S\.?|M\.?B\.?A\.?|Ph\.?D\.?|C\.?P\.?A\.?|Esq\.?|J\.?D\.?|D\.?V\.?M\.?|C\.?M\.?P\.?M?\.?|F\.?A\.?A\.?[A-Z]*)"
CLIN_RE = re.compile(rf"\b(dr\.?|doctor)\s+[A-Z]|,\s*{CRED}\b", re.I)
NAME_RE = re.compile(r"(?:Dr\.?\s+)?([A-Z][a-zA-Z'’\-]{1,15}(?:\s+[A-Z]\.?)?(?:\s+(?:Mc|Mac|De|Van|Di|La|Le|St\.?)?[A-Z][a-zA-Z'’\-]{1,18}){1,2})")
STOP = set("""office manager practice administrator dental medical our team staff meet the contact us about insurance patient patients
services care health group center and of new welcome family physical therapy director operations owner managing partner billing
front desk hygienist assistant receptionist coordinator specialist doctor doctors location locations hours monday tuesday
wednesday thursday friday saturday sunday street suite avenue road learn more read bio view profile email phone call now
schedule appointment book online request our your with for from home page menu skip main content privacy policy terms
hartford springfield connecticut massachusetts west east north south new england general family pediatric orthodontics
orthodontist dentist dentistry chiropractic chiropractor optometry eye vision care clinic hospital associates lead senior
registered nurse certified licensed board president ceo founder chief executive officer medical dentistry cosmetic implants
emergency urgent specialties specialty treatment treatments procedures technology technologies sedation hygiene
join careers career employment opportunities testimonials reviews gallery blog news resources forms financing payment
accepted accepting insurances faq faqs map directions parking accessibility spanish espanol follow facebook instagram twitter""".split())
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9\-]{1,63}(?:\.[A-Za-z0-9\-]{1,63}){1,4}")
JUNK_EMAIL = re.compile(r"\.(png|jpe?g|gif|svg|webp|css|js|ico|woff2?)$|sentry|wixpress|example\.|domain\.com|"
                        r"yourname|your@|email@|name@|user@|test@|@2x|godaddy|squarespace|wordpress|shopify|"
                        r"cloudflare|schema\.org|w3\.org|mysite\.com|company\.com|sample", re.I)
GENERIC_LOCAL = {"info", "contact", "hello", "mail", "support", "general", "inquiries", "inquiry", "webmaster", "enquiries", "sales"}
ROLE_LOCAL = {"office", "admin", "manager", "frontdesk", "front.desk", "reception", "appointments", "appointment", "scheduling",
              "billing", "hr", "careers", "jobs", "referrals", "help", "patients", "patient", "service", "services", "team",
              "staff", "practice", "dental", "doctor", "dr", "newpatients", "records", "insurance", "marketing", "accounting",
              "payroll", "intake", "clinic", "nurse", "frontoffice", "officemanager", "administrator", "request", "requests", "booking"}
PAGE_HINT = re.compile(r"about|team|staff|leader|our-practice|contact|provider|administrat|meet|doctor|physician|people|"
                       r"our-office|who-we-are|management|directory|careers|employ|location", re.I)
SIGNALS = {
    "newly_opened": r"(now open|newly opened|grand opening|recently opened|just opened|new practice|opening soon|now accepting new patients at our new)",
    "moved_expanded": r"(we(?:'ve| have)? moved|new location|new office|relocat|expanded|expansion|moving to|our new home|new larger)",
    "hygiene_focus": r"(sterili[sz]|infection control|cleanliness|hygien(?!ist)|sanitiz|disinfect|spotless|clean environment|osha)",
    "hiring": r"(we(?:'re| are) hiring|join our team|career opportunities|now hiring|open positions|employment opportunities|job openings)",
    "hiring_office_staff": r"(front (desk|office)|receptionist|office manager|patient (care )?coordinator|scheduler|administrative assistant|medical assistant|billing)[^.]{0,80}(hiring|position|opening|apply|wanted)|(hiring|position|opening|apply|wanted)[^.]{0,80}(front (desk|office)|receptionist|office manager|patient (care )?coordinator|scheduler|administrative assistant|medical assistant)",
    "own_cleaners": r"(in-?house (cleaning|janitorial)|our (janitorial|housekeeping|cleaning) (staff|crew|team)|we clean (our|the) office)",
    "remote_or_mobile": r"(mobile (dentist|clinic|practice|service)|house calls|home visits?|we come to you|telehealth only|virtual (only|practice)|online only)",
    "coworking": r"(coworking|co-working|shared office space|executive suite|virtual office)",
    "weekend_hours": r"(saturday|sunday)[^a-z]{0,10}\d",
    "evening_hours": r"(\b[5-8]:?\d{0,2}\s?(pm|p\.m\.)|evening (hours|appointments))",
}
SIG_RE = {k: re.compile(v, re.I) for k, v in SIGNALS.items()}
YEAR_RE = re.compile(r"(?:established|founded|since|serving[^.]{0,40}since|opened in|in practice since)\s*(?:in\s*)?((?:19[5-9]|20[0-2])\d)", re.I)

_robots, _rl = {}, threading.Lock()


def allowed(url):
    h = urlparse(url)
    base = f"{h.scheme}://{h.netloc}"
    with _rl:
        rp = _robots.get(base)
    if rp is None:
        rp = robotparser.RobotFileParser()
        try:
            r = requests.get(base + "/robots.txt", headers=UA, timeout=8)
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except requests.RequestException:
            rp.parse([])
        with _rl:
            _robots[base] = rp
    try:
        return rp.can_fetch(UA["User-Agent"], url)
    except Exception:
        return True


def fetch(url):
    try:
        if not allowed(url):
            return "", "blocked"
        r = requests.get(url, headers=UA, timeout=(6, 12), stream=True, allow_redirects=True)
        if r.status_code in (403, 404, 410):
            return "", "dead"
        if r.status_code >= 500 or r.status_code == 429:
            return "", "transient"
        if "html" not in r.headers.get("Content-Type", "") and "text" not in r.headers.get("Content-Type", ""):
            return "", "dead"
        raw = b""
        for c in r.iter_content(65536):
            raw += c
            if len(raw) >= 800_000:
                break
        r.close()
        return raw.decode(r.encoding or "utf-8", "ignore"), "ok"
    except (requests.exceptions.SSLError, requests.exceptions.TooManyRedirects):
        return "", "dead"
    except requests.RequestException:
        return "", "transient"


# ------------------------------------------------------------------ extraction
def decode_cf(hexstr):
    try:
        k = int(hexstr[:2], 16)
        return "".join(chr(int(hexstr[i:i + 2], 16) ^ k) for i in range(2, len(hexstr), 2))
    except ValueError:
        return ""


def valid_name(raw):
    """-> cleaned 'First Last' or ''. Heuristic: 2-3 capitalised tokens, none in STOP."""
    s = re.sub(rf",?\s*{CRED}\b\.?", "", raw)
    s = re.sub(r"^(Dr\.?|Doctor|Mr\.?|Mrs\.?|Ms\.?)\s+", "", s.strip())
    toks = [t for t in re.split(r"\s+", s.strip()) if t]
    if not 2 <= len(toks) <= 3:
        return ""
    for t in toks:
        w = t.strip(".,").lower()
        if w in STOP or len(w) < 2 and not (len(t) == 2 and t.endswith(".")):
            return ""
        if not re.match(r"^[A-Z][a-zA-Z'’\-\.]+$", t):
            return ""
    if len(toks[0].strip(".")) < 2:
        return ""
    return " ".join(toks)


def find_name_near(lines, i, title_re):
    """Name on the same line as the title, else the 1-2 lines before, else the line after."""
    line = lines[i]
    rest = title_re.sub(" | ", line)
    for part in re.split(r"[|,:–—\-/•]| - ", rest):
        for m in NAME_RE.finditer(part.strip()):
            n = valid_name(m.group(0))
            if n:
                return n
    for j in (i - 1, i - 2, i + 1):
        if 0 <= j < len(lines) and len(lines[j]) < 70 and not ANY_TITLE.search(lines[j]):
            for m in NAME_RE.finditer(lines[j]):
                n = valid_name(m.group(0))
                if n:
                    return n
    return ""


def extract_page(html, url):
    soup = BeautifulSoup(html, "lxml")
    emails, links = set(), []
    for el in soup.select("[data-cfemail]"):
        e = decode_cf(el.get("data-cfemail", ""))
        if e:
            emails.add(e.lower())
    for a in soup.find_all("a", href=True):
        h = a["href"].strip()
        if h.lower().startswith("mailto:"):
            for e in EMAIL_RE.findall(htmllib.unescape(h[7:]).split("?")[0]):
                emails.add(e.lower())
        elif not h.lower().startswith(("tel:", "javascript:", "#", "mailto:")):
            links.append((urljoin(url, h), a.get_text(" ", strip=True)))
    for s in list(soup(["script", "style", "noscript"])):
        if s.attrs is not None and s.attrs.get("type") != "application/ld+json":
            s.decompose()
    text_nl = soup.get_text("\n")
    lines = [re.sub(r"\s+", " ", l).strip() for l in text_nl.split("\n")]
    lines = [l for l in lines if l and len(l) < 140]
    flat = re.sub(r"\s+", " ", soup.get_text(" "))
    for e in EMAIL_RE.findall(flat):
        emails.add(e.lower())
    emails = {e.strip(".") for e in emails if not JUNK_EMAIL.search(e) and len(e) < 70}
    people, clinical = [], []
    for i, l in enumerate(lines):
        for rank, ttl, rx in TITLE_RES:
            if rx.search(l) and len(l) < 110:
                n = find_name_near(lines, i, rx)
                if n:
                    people.append({"name": n, "title": ttl, "rank": rank, "raw": l[:80], "url": url})
                break
        if CLIN_RE.search(l) and len(l) < 90:
            for m in NAME_RE.finditer(l):
                n = valid_name(m.group(0))
                if n:
                    clinical.append(n)
                    break
    return {"emails": sorted(emails), "people": people, "clinical": clinical, "links": links[:300], "text": flat[:60000],
            "lines_n": len(lines)}


def signals_from(text):
    s = {k: int(bool(rx.search(text))) for k, rx in SIG_RE.items()}
    m = YEAR_RE.search(text)
    s["year_founded"] = int(m.group(1)) if m else ""
    return s


def pick_links(base_url, links, seen):
    host = urlparse(base_url).netloc.lower().replace("www.", "")
    out = []
    for u, t in links:
        p = urlparse(u)
        if p.netloc.lower().replace("www.", "") != host or u in seen:
            continue
        if re.search(r"\.(pdf|jpg|png|zip|docx?)($|\?)", p.path, re.I):
            continue
        if PAGE_HINT.search(p.path) or PAGE_HINT.search(t):
            out.append(u.split("#")[0])
    return list(dict.fromkeys(out))


def crawl(domain, home_url):
    """Plain-requests crawl: home page + hinted internal pages (depth 2, max MAX_PAGES)."""
    seen, queue, pages, statuses = set(), [(home_url, 0)], [], []
    while queue and len(pages) < MAX_PAGES:
        url, depth = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        html, st = fetch(url)
        statuses.append(st)
        if st != "ok":
            if not pages and st == "transient" and url == home_url:
                alt = home_url.replace("https://", "http://") if home_url.startswith("https") else home_url
                html, st = fetch(alt)
                if st != "ok":
                    continue
            else:
                continue
        pg = extract_page(html, url)
        pg["url"] = url
        pages.append(pg)
        if depth < 2:
            for u in pick_links(url, pg["links"], seen)[:8]:
                queue.append((u, depth + 1))
    return pages, statuses


def summarize(domain, pages):
    emails, people, clinical, text = set(), [], [], ""
    for p in pages:
        emails |= set(p["emails"])
        people += p["people"]
        clinical += p["clinical"]
        text += " " + p["text"]
    sig = signals_from(text)
    sig["office_manager_named"] = int(any(x["rank"] == 1 for x in people))
    sig["providers_count"] = len(set(clinical))
    sig["staff_count"] = len({x["name"] for x in people} | set(clinical))
    sig["locations_count"] = len(set(re.findall(r"\b\d{2,5}\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Dr|Drive|Ln|Lane|Tpke|Turnpike|Way|Pkwy)\b", text)))
    sig["multiple_locations"] = int(sig["locations_count"] >= 2 or bool(re.search(r"our locations|multiple locations|\d+ locations", text, re.I)))
    return {"domain": domain, "emails": sorted(emails), "people": people[:30], "clinical": sorted(set(clinical))[:25],
            "signals": sig, "text_len": len(text), "pages": len(pages),
            "pages_urls": [p["url"] for p in pages][:12]}


# ------------------------------------------------------------------ crawl driver
def load_results():
    d = {}
    if RES.exists():
        for line in RES.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line); d[r["domain"]] = r
            except ValueError:
                pass
    return d


def append_result(r):
    with LOCK, open(RES, "a", encoding="utf-8") as f:
        f.write(json.dumps(r) + "\n")


def crawl_one(item):
    domain, url = item
    pages, statuses = crawl(domain, url)
    if not pages:
        if statuses and all(s == "transient" for s in statuses):
            return None                                      # transient: retry next run
        return {"domain": domain, "emails": [], "people": [], "clinical": [], "signals": {}, "text_len": 0,
                "pages": 0, "pages_urls": [], "dead": True}
    return summarize(domain, pages)


async def js_pass(items, results):
    from playwright.async_api import async_playwright
    sem = asyncio.Semaphore(12)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)

        async def render(url):
            async with sem:
                ctx = await browser.new_context(user_agent=UA["User-Agent"])
                page = await ctx.new_page()
                try:
                    await page.goto(url, timeout=35000, wait_until="domcontentloaded")
                    await page.evaluate("async()=>{for(let i=0;i<12;i++){window.scrollBy(0,document.body.scrollHeight);await new Promise(r=>setTimeout(r,350));}}")
                    await page.wait_for_timeout(800)
                    return await page.content()
                except Exception:
                    return ""
                finally:
                    await ctx.close()

        async def one(domain, url, old):
            pages = []
            html = await render(url)
            if html:
                pg = extract_page(html, url); pg["url"] = url; pages.append(pg)
                for u in pick_links(url, pg["links"], {url})[:4]:
                    h2 = await render(u)
                    if h2:
                        p2 = extract_page(h2, u); p2["url"] = u; pages.append(p2)
            if pages:
                r = summarize(domain, pages)
                if r["text_len"] > old.get("text_len", 0):
                    r["js_rendered"] = True
                    return r
            return None

        out = await asyncio.gather(*[one(d, u, results[d]) for d, u in items])
        await browser.close()
    return out


# ------------------------------------------------------------------ per-lead decision maker + email
FORMATS = {
    "first": lambda f, l: f, "last": lambda f, l: l, "firstlast": lambda f, l: f + l, "first.last": lambda f, l: f"{f}.{l}",
    "first_last": lambda f, l: f"{f}_{l}", "flast": lambda f, l: f[0] + l, "firstl": lambda f, l: f + l[0],
    "f.last": lambda f, l: f"{f[0]}.{l}", "lastfirst": lambda f, l: l + f, "last.first": lambda f, l: f"{l}.{f}",
    "lastf": lambda f, l: l + f[0], "lfirst": lambda f, l: l[0] + f,
}
GUESS_ORDER = ["first.last", "flast", "first", "firstl"]


def split_name(n):
    toks = [t.strip(".") for t in n.split() if t.strip(".")]
    toks = [t for t in toks if len(t) > 1] or toks
    return (toks[0], toks[-1]) if len(toks) >= 2 else (toks[0] if toks else "", "")


def clean(s):
    return re.sub(r"[^a-z]", "", s.lower())


def email_type(e, owners):
    local = e.split("@")[0].lower()
    if local in GENERIC_LOCAL:
        return "generic"
    if local in ROLE_LOCAL or any(local.startswith(r) for r in ("office", "front", "admin", "appoint", "schedul", "billing", "new")):
        return "role"
    if e in owners:
        return "personal"
    return "personal" if re.match(r"^[a-z][a-z._\-]{2,24}$", local) else "role"


def match_owner(email, names):
    """Which known person (name) does this email belong to, and by which format?"""
    local = clean(email.split("@")[0].replace(".", "").replace("_", "").replace("-", ""))
    raw_local = email.split("@")[0].lower()
    for n in names:
        f, l = clean(split_name(n)[0]), clean(split_name(n)[1])
        if not f or not l:
            continue
        for fmt, fn in FORMATS.items():
            cand = fn(f, l)
            if cand and (raw_local == cand or local == clean(cand)):
                if fmt in ("first", "last") and len(cand) < 3:
                    continue
                return n, fmt
    return None, None


_mx = {}


def has_mx(domain):
    if domain in _mx:
        return _mx[domain]
    try:
        import dns.resolver
        dns.resolver.resolve(domain, "MX", lifetime=4)
        ok = True
    except Exception as e:
        ok = type(e).__name__ not in ("NXDOMAIN", "NoAnswer")      # timeouts stay "assume ok"
    _mx[domain] = ok
    return ok


def build_lead(lead, res):
    """-> dict of new columns for one lead."""
    out = {k: "" for k in ("dm_first_name", "dm_last_name", "dm_title", "dm_source", "dm_confidence", "dm_email",
                           "dm_email_confidence", "dm_email_alternates", "practice_email", "all_emails", "email_type",
                           "clinical_contacts", "dm_title_rank", "email_pattern")}
    domain = lead.get("practice_domain", "")
    emails = res.get("emails", []) if res else []
    people = res.get("people", []) if res else []
    clinical = res.get("clinical", []) if res else []
    # emails: prefer the practice's own domain, but keep every one found
    own = [e for e in emails if domain and (e.split("@")[-1] == domain or e.split("@")[-1].endswith("." + domain) or domain.endswith(e.split("@")[-1]))]
    names_known = list({p["name"] for p in people} | set(clinical))
    if lead.get("auth_official_name"):
        names_known.append(lead["auth_official_name"])
    owners = {}
    pattern_votes = {}
    for e in own:
        n, fmt = match_owner(e, names_known)
        if n:
            owners[e] = n
            pattern_votes[fmt] = pattern_votes.get(fmt, 0) + 1
    pattern = max(pattern_votes, key=pattern_votes.get) if pattern_votes else ""
    out["email_pattern"] = pattern
    out["all_emails"] = " | ".join(emails)
    types = {e: email_type(e, owners) for e in emails}
    order = {"personal": 0, "role": 1, "generic": 2}
    own_sorted = sorted(own, key=lambda e: order[types[e]])
    out["practice_email"] = next((e for e in own_sorted if types[e] != "personal"), "")
    if emails:
        best = min(emails, key=lambda e: (order[types[e]], 0 if e in own else 1))
        out["email_type"] = types[best]

    # decision maker: best-ranked person on site; else NPPES authorized official
    cand = sorted(people, key=lambda p: p["rank"])
    dm = None
    if cand:
        top = cand[0]
        dm = {"name": top["name"], "title": top["title"], "rank": top["rank"], "source": top["url"], "conf": "high"}
    elif lead.get("auth_official_name"):
        t = lead.get("auth_official_title", "")
        if t and re.search(r"owner|president|ceo|administrator|manager|director|partner|member|managing|practice|officer|principal|dds|dmd|md\b|physician|doctor", t, re.I):
            nm = valid_name(re.sub(r"\b(Jr|Sr|II|III|IV)\.?$", "", lead["auth_official_name"]).strip()) or ""
            if nm:
                dm = {"name": nm, "title": t[:40], "rank": 5, "source": "NPPES authorized official", "conf": "medium"}
    if dm and lead.get("auth_official_name") and dm["source"] != "NPPES authorized official":
        a = clean(lead["auth_official_name"]); b = clean(dm["name"])
        if a and b and (a == b or split_name(lead["auth_official_name"])[1].lower() == split_name(dm["name"])[1].lower()):
            dm["conf"] = "high_nppes_confirmed"
    out["clinical_contacts"] = " | ".join(sorted(set(clinical))[:6])
    if dm:
        f, l = split_name(dm["name"])
        out.update(dm_first_name=f, dm_last_name=l, dm_title=dm["title"], dm_source=dm["source"],
                   dm_confidence=dm["conf"], dm_title_rank=dm["rank"])
        fcl, lcl = clean(f), clean(l)
        # 1) scraped personal email that belongs to the DM
        mine = [e for e, n in owners.items() if clean(split_name(n)[1]) == lcl and clean(split_name(n)[0])[:1] == fcl[:1]]
        if mine:
            out["dm_email"], out["dm_email_confidence"] = mine[0], "scraped"
            out["dm_email_alternates"] = " | ".join(e for e in emails if e != mine[0])[:300]
        elif domain and fcl and lcl and len(fcl) > 1:
            if pattern in FORMATS:                         # 2) practice pattern applied to the DM
                e = f"{FORMATS[pattern](fcl, lcl)}@{domain}"
                out["dm_email"], out["dm_email_confidence"] = e, "pattern_matched"
                out["dm_email_alternates"] = " | ".join(f"{FORMATS[g](fcl, lcl)}@{domain}" for g in GUESS_ORDER
                                                          if f"{FORMATS[g](fcl, lcl)}@{domain}" != e)
            elif has_mx(domain):                           # 3) guessed formats (MX proves the domain only)
                gs = [f"{FORMATS[g](fcl, lcl)}@{domain}" for g in GUESS_ORDER]
                out["dm_email"], out["dm_email_confidence"] = gs[0], "guessed"
                out["dm_email_alternates"] = " | ".join(gs[1:])
    return out


def write_output(df, results):
    rows = []
    for l in df.to_dict("records"):
        res = results.get(l.get("practice_domain", "")) if l.get("website") else None
        new = build_lead(l, res)
        sig = (res or {}).get("signals", {})
        for k in ("newly_opened", "moved_expanded", "multiple_locations", "providers_count", "staff_count", "hygiene_focus",
                  "office_manager_named", "hiring", "hiring_office_staff", "own_cleaners", "remote_or_mobile", "coworking",
                  "weekend_hours", "evening_hours", "year_founded", "locations_count"):
            new["sig_" + k] = sig.get(k, "")
        new["site_crawled"] = int(bool(res and not res.get("dead")))
        new["site_pages"] = (res or {}).get("pages", "")
        new["site_js_rendered"] = int(bool(res and res.get("js_rendered")))
        rows.append({**l, **new})
    out = pd.DataFrame(rows)
    tmp = OUT.with_suffix(".tmp")
    out.to_csv(tmp, index=False, encoding="utf-8-sig")
    try:
        os.replace(tmp, OUT)
    except PermissionError:
        log("Close 04_enriched_leads.csv in Excel and rerun"); sys.exit(1)
    n = len(out)
    has_site = (out["website"] != "").sum()
    pct = lambda m: f"{m.sum()} ({m.sum()/n*100:.1f}%)"
    named = out["dm_first_name"] != ""
    log("---- SUMMARY ----")
    log(f"  leads {n}; with website {has_site}; crawled ok {out['site_crawled'].sum()}")
    log(f"  named decision maker:              {pct(named)}   [target 40%]")
    log(f"  DM source: {out.loc[named, 'dm_source'].map(lambda s: 'NPPES' if 'NPPES' in s else 'website').value_counts().to_dict()}")
    log(f"  DM + scraped personal email:       {pct(named & (out['dm_email_confidence']=='scraped'))}")
    log(f"  DM email confidence: {out.loc[named, 'dm_email_confidence'].replace('', 'none').value_counts().to_dict()}")
    log(f"  any scraped email (all_emails):    {pct(out['all_emails'] != '')}   [target 50%]")
    log(f"  email_type: {out['email_type'].replace('', 'none').value_counts().to_dict()}")
    log(f"  practices with a learned email pattern: {pct(out['email_pattern'] != '')}")
    log(f"  JS-rendered sites: {out['site_js_rendered'].sum()}; time {time.time()-T0:.0f}s")




# ------------------------------------------------------------------ 04c: sitemap pass for sites with no emails
EMAIL_PAGE = re.compile(r"contact|about|team|staff|new-?patient|patient-?(info|forms|resources)|appointment|forms|privacy|"
                        r"careers|employ|location|office|meet|doctor|provider|insurance|billing|hipaa|notice|policy|faq", re.I)


def sitemap_urls(home):
    """URLs from robots.txt Sitemap: lines or the usual sitemap paths (an index is followed 1 level, max 3 children)."""
    p = urlparse(home)
    base = f"{p.scheme}://{p.netloc}"
    maps = []
    try:
        r = requests.get(base + "/robots.txt", headers=UA, timeout=8)
        if r.status_code == 200:
            maps = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", r.text)
    except requests.RequestException:
        pass
    maps = maps or [base + "/sitemap.xml", base + "/sitemap_index.xml", base + "/wp-sitemap.xml"]
    locs = []
    for sm in maps[:3]:
        xml, st = fetch(sm) if allowed(sm) else ("", "blocked")
        if st != "ok" and not xml:
            try:
                r = requests.get(sm, headers=UA, timeout=10)
                xml = r.text if r.status_code == 200 else ""
            except requests.RequestException:
                xml = ""
        found = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml or "")
        kids = [u for u in found if u.lower().endswith(".xml")]
        locs += [u for u in found if not u.lower().endswith(".xml")]
        for k in kids[:3]:
            try:
                r = requests.get(k, headers=UA, timeout=10)
                locs += [u for u in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", r.text) if not u.lower().endswith(".xml")]
            except requests.RequestException:
                pass
        if locs:
            break
    return list(dict.fromkeys(locs))


def sitemap_one(item):
    domain, home, old = item
    urls = [u for u in sitemap_urls(home) if EMAIL_PAGE.search(urlparse(u).path) and u not in set(old.get("pages_urls", []))]
    urls = [u for u in urls if not re.search(r"\.(pdf|jpg|png|zip|docx?)($|\?)", u, re.I)][:8]
    if not urls:
        return None
    new_e, new_p, new_c, txt, got = set(), [], [], 0, []
    for u in urls:
        html, st = fetch(u)
        if st != "ok":
            continue
        pg = extract_page(html, u)
        new_e |= set(pg["emails"]); new_p += pg["people"]; new_c += pg["clinical"]; txt += len(pg["text"]); got.append(u)
    if not got:
        return None
    r = dict(old)
    r["emails"] = sorted(set(old.get("emails", [])) | new_e)
    r["people"] = (old.get("people", []) + new_p)[:30]
    r["clinical"] = sorted(set(old.get("clinical", [])) | set(new_c))[:25]
    sig = dict(old.get("signals", {}))
    sig["office_manager_named"] = int(any(x["rank"] == 1 for x in r["people"]))
    sig["providers_count"] = len(set(r["clinical"]))
    sig["staff_count"] = len({x["name"] for x in r["people"]} | set(r["clinical"]))
    r["signals"] = sig
    r["text_len"] = old.get("text_len", 0) + txt
    r["pages_urls"] = (old.get("pages_urls", []) + got)[:20]
    r["sitemap_done"] = True
    return r


def main():
    log("Step 4c started (crawl new sites + JS pass for no-email sites + sitemap pass)")
    df = pd.read_csv(INP, dtype=str, keep_default_na=False)
    sites = {}
    for l in df.itertuples(index=False):
        if l.website and l.practice_domain and l.practice_domain not in sites:
            sites[l.practice_domain] = l.website
    results = load_results()
    todo = [(d, u) for d, u in sites.items() if d not in results]
    log(f"sites with a verified website {len(sites)}; new to crawl {len(todo)}")
    for i in range(0, len(todo), CHUNK):
        with ThreadPoolExecutor(WORKERS) as ex:
            for r in ex.map(crawl_one, todo[i:i + CHUNK]):
                if r is not None:
                    results[r["domain"]] = r; append_result(r)
        log(f"   crawled {min(i+CHUNK, len(todo))}/{len(todo)}")
    weak = [(d, sites[d]) for d in sites if d in results and not results[d].get("dead") and not results[d].get("js_rendered")
            and not results[d]["emails"]]
    log(f"JS pass candidates (no emails yet): {len(weak)}")
    if weak:
        try:
            for r in asyncio.run(js_pass(weak, results)):
                if r:
                    results[r["domain"]] = r; append_result(r)
        except Exception as e:
            log(f"JS pass failed ({type(e).__name__}); continuing")
    items = [(d, sites[d], results[d]) for d in sites if d in results and not results[d].get("dead")
             and not results[d]["emails"] and not results[d].get("sitemap_done")]
    log(f"sitemap pass: {len(items)} sites still without an email")
    n_up = 0
    for i in range(0, len(items), CHUNK):
        with ThreadPoolExecutor(WORKERS) as ex:
            for r in ex.map(sitemap_one, items[i:i + CHUNK]):
                if r:
                    results[r["domain"]] = r; append_result(r)
                    n_up += bool(r["emails"])
        log(f"   sitemap {min(i+CHUNK, len(items))}/{len(items)}; sites that now have an email: {n_up}")
    write_output(df, results)


if __name__ == "__main__":
    main()
