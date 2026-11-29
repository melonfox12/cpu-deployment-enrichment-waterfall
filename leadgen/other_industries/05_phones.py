"""
OTHER-INDUSTRIES COPY (generated from leadgen/05_phones.py): runs inside leadgen/other_industries/ on the non-medical
leads of the owner's existing list. Paths resolve to this folder. Free sources only.

Step 5: phones and line types.

Run:  python 05_phones.py
Reads:  data/04_enriched_leads.csv (+ data/raw_cache/crawl_results.jsonl for the pages Step 4 visited)
Writes: data/05_with_phones.csv    Cache: data/raw_cache/phone_results.jsonl

1. main_phone = the practice's known line; if missing, the phone evidence ladder on its verified website:
   tel:/callto: links -> schema.org telephone + meta -> data-phone / aria-label -> numbers next to
   Phone/Call/Tel/Office -> any phone-shaped number (fax skipped) -> embedded JSON.
2. dm_phone candidates: a number printed next to the decision maker's name on the site, or the NPPES
   authorized official's phone when that person is the decision maker and it differs from the main line.
3. Line type (mobile / landline / voip) needs Twilio Lookup (paid). Skipped unless TWILIO_ACCOUNT_SID and
   TWILIO_AUTH_TOKEN are set AND you approve a run; otherwise dm_phone_type = unknown.
OCR of screenshots (last resort) is not run: rapidocr / Tesseract are not installed.
"""
import json, os, re, sys, threading, time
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
INP, OUT = DATA / "04_enriched_leads.csv", DATA / "05_with_phones.csv"
CRAWL, RES = CACHE / "crawl_results.jsonl", CACHE / "phone_results.jsonl"
LOG = LOGS / f"05_phones_{datetime.now():%Y%m%d_%H%M%S}.log"
UA = {"User-Agent": "Mozilla/5.0 (compatible; lead-research-script/1.0; contact: intelldraw@gmail.com)"}
T0, LOCK = time.time(), threading.Lock()
PHONE = re.compile(r"(?<!\d)\(?([2-9]\d{2})\)?[\s.\-–]*([2-9]\d{2})[\s.\-–]*(\d{4})(?!\d)")


def log(m):
    line = f"[{time.time()-T0:6.0f}s] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def d10(s):
    d = re.sub(r"\D", "", str(s or ""))
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d if len(d) == 10 and d[0] in "23456789" else ""


_robots, _rl = {}, threading.Lock()


def allowed(url):
    h = urlparse(url); base = f"{h.scheme}://{h.netloc}"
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
        r = requests.get(url, headers=UA, timeout=(6, 12), stream=True)
        if r.status_code in (403, 404, 410):
            return "", "dead"
        if r.status_code >= 500 or r.status_code == 429:
            return "", "transient"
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


def not_fax(text, m):
    return "fax" not in text[max(0, m.start() - 14):m.start()].lower()


def ladder(html):
    """Phone evidence ladder -> (phone10, method) or ('', '')."""
    soup = BeautifulSoup(html, "lxml")
    for a in soup.find_all("a", href=True):                                   # 1 tel:/callto:
        if a["href"].lower().startswith(("tel:", "callto:")):
            p = d10(a["href"].split(":", 1)[1])
            if p:
                return p, "tel_link"
    for m in re.finditer(r'"telephone"\s*:\s*"([^"]+)"', html):                  # 2 schema.org
        p = d10(m.group(1))
        if p:
            return p, "schema_telephone"
    for mt in soup.find_all("meta"):
        if "phone" in (mt.get("name", "") + mt.get("property", "")).lower():
            p = d10(mt.get("content", ""))
            if p:
                return p, "meta"
    for el in soup.find_all(True):                                              # 3 data-phone / aria-label
        for att in ("data-phone", "data-tel", "aria-label"):
            v = el.get(att)
            if v and (att != "aria-label" or re.search(r"call|phone|tel", v, re.I)):
                p = d10(v)
                if p:
                    return p, att
    for s in list(soup(["script", "style", "noscript"])):
        if s.attrs is not None:
            s.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" "))
    for m in re.finditer(r"(phone|call|tel|office|appointments?)[:\s]{0,6}" + PHONE.pattern, text, re.I):   # 4 labelled
        if not_fax(text, m):
            return m.group(2) + m.group(3) + m.group(4), "labelled_text"
    for m in PHONE.finditer(text):                                              # 5 any phone-shaped number
        if not_fax(text, m):
            return m.group(1) + m.group(2) + m.group(3), "any_phone_text"
    for m in re.finditer(r'"(?:phone|tel|telephone|phoneNumber)"\s*:\s*"([^"]+)"', html, re.I):  # 6 embedded JSON
        p = d10(m.group(1))
        if p:
            return p, "embedded_json"
    return "", ""


def dm_direct(texts, name, known):
    """A phone within ~160 chars of the DM's name that is not a known practice line."""
    f, l = name.split()[0], name.split()[-1]
    for text in texts:
        for m in re.finditer(rf"{re.escape(f)}\s+(?:[A-Z]\.?\s+)?{re.escape(l)}", text):
            win = text[max(0, m.start() - 160): m.end() + 200]
            for pm in PHONE.finditer(win):
                p = pm.group(1) + pm.group(2) + pm.group(3)
                if p not in known and "fax" not in win[max(0, pm.start() - 14):pm.start()].lower():
                    return p
    return ""


def work(task):
    lead, urls, need_main, dm_name, known = task
    main, method, direct, texts, st_all = "", "", "", [], []
    for u in urls[:5]:
        html, st = fetch(u)
        st_all.append(st)
        if st != "ok":
            continue
        if need_main and not main:
            main, method = ladder(html)
        if dm_name and not direct:
            soup = BeautifulSoup(html, "lxml")
            for s in list(soup(["script", "style", "noscript"])):
                if s.attrs is not None:
                    s.decompose()
            texts.append(re.sub(r"\s+", " ", soup.get_text(" ")))
            direct = dm_direct(texts[-1:], dm_name, known)
        if (main or not need_main) and (direct or not dm_name):
            break
    if st_all and all(s == "transient" for s in st_all):
        return None
    return {"lead_id": lead["lead_id"], "main_phone_found": main, "main_phone_method": method, "dm_direct": direct}


def main():
    log("Step 5 started")
    df = pd.read_csv(INP, dtype=str, keep_default_na=False)
    crawl = {}
    if CRAWL.exists():
        for line in CRAWL.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line); crawl[r["domain"]] = r
            except ValueError:
                pass
    done = {}
    if RES.exists():
        for line in RES.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line); done[r["lead_id"]] = r
            except ValueError:
                pass
    tasks = []
    for l in df.to_dict("records"):
        if l["lead_id"] in done or not l["website"]:
            continue
        need_main = not d10(l["phone"])
        has_site_dm = l["dm_first_name"] and l["dm_source"] and "NPPES" not in l["dm_source"]
        if not (need_main or has_site_dm):
            continue
        urls = []
        if has_site_dm and l["dm_source"].startswith("http"):
            urls.append(l["dm_source"])
        urls += (crawl.get(l["practice_domain"], {}).get("pages_urls") or [])[:6]
        urls.append(l["website"])
        urls = list(dict.fromkeys(urls))
        known = {d10(l["phone"]), d10(l["auth_official_phone"])} | {d10(p) for p in l["all_phones"].split("|")}
        tasks.append((l, urls, need_main, f'{l["dm_first_name"]} {l["dm_last_name"]}'.strip() if has_site_dm else "", known - {""}))
    log(f"leads {len(df)}; pages to visit for {len(tasks)} leads (missing main phone, or DM direct-dial search)")
    try:
        for i in range(0, len(tasks), 120):
            with ThreadPoolExecutor(16) as ex:
                for r in ex.map(work, tasks[i:i + 120]):
                    if r:
                        done[r["lead_id"]] = r
                        with LOCK, open(RES, "a", encoding="utf-8") as f:
                            f.write(json.dumps(r) + "\n")
            log(f"   {min(i+120, len(tasks))}/{len(tasks)}")
    except KeyboardInterrupt:
        log("Ctrl+C: progress saved")

    twilio_ok = bool(os.environ.get("TWILIO_ACCOUNT_SID") and os.environ.get("TWILIO_AUTH_TOKEN"))
    rows = []
    for l in df.to_dict("records"):
        r = done.get(l["lead_id"], {})
        main = d10(l["phone"]) or r.get("main_phone_found", "")
        main_src = "source_data" if d10(l["phone"]) else (f"website:{r.get('main_phone_method')}" if main else "")
        dm_phone, dm_src = "", ""
        if r.get("dm_direct"):
            dm_phone, dm_src = r["dm_direct"], "website next to DM name"
        elif (l["dm_source"] == "NPPES authorized official" and d10(l["auth_official_phone"])
              and d10(l["auth_official_phone"]) != main):
            dm_phone, dm_src = d10(l["auth_official_phone"]), "NPPES authorized official phone"
        cands = [p for p in dict.fromkeys([main, d10(l["auth_official_phone"]), dm_phone] +
                                          [d10(p) for p in l["all_phones"].split("|")]) if p]
        rows.append({**l, "main_phone": main, "main_phone_source": main_src, "dm_phone": dm_phone,
                     "dm_phone_source": dm_src, "dm_phone_type": "unknown" if dm_phone else "",
                     "phone_candidates": " | ".join(cands)})
    out = pd.DataFrame(rows)
    tmp = OUT.with_suffix(".tmp")
    out.to_csv(tmp, index=False, encoding="utf-8-sig")
    try:
        os.replace(tmp, OUT)
    except PermissionError:
        log("Close 05_with_phones.csv in Excel and rerun"); sys.exit(1)
    n = len(out)
    log("---- SUMMARY ----")
    log(f"  leads {n}; main_phone {(out.main_phone!='').sum()} ({(out.main_phone!='').mean()*100:.1f}%) "
        f"(from ladder: {out.main_phone_source.str.startswith('website').sum()})")
    log(f"  dm_phone (direct, type unknown): {(out.dm_phone!='').sum()}; by source: {out.loc[out.dm_phone!='','dm_phone_source'].value_counts().to_dict()}")
    log(f"  mobile-verified dm_phone: 0 (Twilio {'keys set but run not approved' if twilio_ok else 'skipped: no keys set'})")
    log(f"  time {time.time()-T0:.0f}s")


if __name__ == "__main__":
    main()
