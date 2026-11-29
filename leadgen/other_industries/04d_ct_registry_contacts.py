"""
OTHER-INDUSTRIES COPY (generated from leadgen/04d_ct_registry_contacts.py): runs inside leadgen/other_industries/ on the non-medical
leads of the owner's existing list. Paths resolve to this folder. Free sources only.

Step 4d: CT Business Registry emails + principals for Connecticut leads (free, data.ct.gov).

Run:  python 04d_ct_registry_contacts.py
Reads / rewrites: data/04_enriched_leads.csv
Caches: data/raw_cache/ct_registry_all.csv, data/raw_cache/ct_principals.csv

1. Match each CT lead to its registry record (n7gp-d28j): same normalized name in the same town (exact), or a
   near-identical name (token_set_ratio >= 92) in the same town, or a similar name (>= 85) at the same street address.
2. registry_email = the business email the practice registered with the state. It is added to all_emails. If it
   belongs to the named decision maker (first.last@, flast@ ...), it becomes dm_email with confidence
   "registry_matched" (Tier 2, same as a scraped personal email).
3. registry_principals = officers / members on file (ka36-64k6). Kept in their own column. They are NOT promoted to
   decision maker (CLAUDE.md evidence rule: DM must be on the practice's site next to a title, or from NPPES); when a
   principal is the same person as the current DM, dm_confidence gets "+registry".
   Residence addresses are never downloaded.
MA has no free bulk registry (documented dead end), so MA leads are skipped.
"""
import os, re, sys, time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
from rapidfuzz import fuzz

BASE = Path(__file__).resolve().parent
DATA, CACHE, LOGS = BASE / "data", BASE / "data" / "raw_cache", BASE / "logs"
INP = DATA / "04_enriched_leads.csv"
REG, PRIN = CACHE / "ct_registry_all.csv", CACHE / "ct_principals.csv"
LOG = LOGS / f"04d_registry_{datetime.now():%Y%m%d_%H%M%S}.log"
UA = {"User-Agent": "lead-research-script/1.0 (contact: intelldraw@gmail.com)"}
T0 = time.time()
TOWNS = ["AVON", "BERLIN", "BLOOMFIELD", "BRISTOL", "BURLINGTON", "CANTON", "EAST GRANBY", "EAST HARTFORD", "EAST WINDSOR",
         "ENFIELD", "FARMINGTON", "GLASTONBURY", "GRANBY", "HARTFORD", "HARTLAND", "MANCHESTER", "MARLBOROUGH", "NEW BRITAIN",
         "NEWINGTON", "PLAINVILLE", "ROCKY HILL", "SIMSBURY", "SOUTH WINDSOR", "SOUTHINGTON", "SUFFIELD", "WEST HARTFORD",
         "WETHERSFIELD", "WINDSOR", "WINDSOR LOCKS", "PLANTSVILLE", "KENSINGTON", "UNIONVILLE", "COLLINSVILLE", "FORESTVILLE",
         "WEATOGUE", "BROAD BROOK", "SOUTH GLASTONBURY", "WEST SIMSBURY", "TARIFFVILLE", "MILLDALE", "EAST BERLIN", "HAZARDVILLE"]
GENERIC = {"info", "contact", "hello", "mail", "support", "general", "inquiries", "office", "admin", "frontdesk", "reception",
           "appointments", "billing", "manager", "staff", "team", "practice"}
FORMATS = {"first.last": lambda f, l: f"{f}.{l}", "flast": lambda f, l: f[0] + l, "firstlast": lambda f, l: f + l,
           "first": lambda f, l: f, "firstl": lambda f, l: f + l[0], "f.last": lambda f, l: f"{f[0]}.{l}",
           "first_last": lambda f, l: f"{f}_{l}", "lastf": lambda f, l: l + f[0], "last": lambda f, l: l}


def log(m):
    line = f"[{time.time()-T0:6.0f}s] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def socrata(dataset, params, label):
    rows, off = [], 0
    while True:
        p = dict(params, **{"$limit": 50000, "$offset": off})
        for a in range(4):
            try:
                r = requests.get(f"https://data.ct.gov/resource/{dataset}.json", params=p, headers=UA, timeout=180)
                if r.status_code in (429, 500, 502, 503, 504):
                    time.sleep(2 ** (a + 1)); continue
                r.raise_for_status()
                j = r.json(); break
            except requests.RequestException:
                time.sleep(2 ** (a + 1)); j = None
        if j is None:
            raise RuntimeError(f"{label}: download failed (not cached; rerun later)")
        rows += j
        if len(j) < 50000:
            return rows
        off += 50000
        log(f"   {label}: {len(rows):,}")


def nname(s):
    s = re.sub(r"\b(llc|inc|corp|corporation|co|ltd|pc|pllc|llp|dmd|dds|md|the|of|and|p c|l l c|professional)\b", " ",
               str(s or "").lower())
    return re.sub(r"[^a-z0-9]", "", s)


def ntown(s):
    return re.sub(r"[^a-z]", "", str(s or "").lower())


def nstreet(s):
    s = re.split(r"\b(suite|ste|unit|fl|floor|bldg|rm|room|apt)\b|#|,", str(s or "").lower())[0]
    m = re.match(r"\s*(\d+)\s+(.*)", s)
    if not m:
        return ""
    words = [w for w in re.findall(r"[a-z0-9]+", m.group(2)) if w not in
             {"st", "street", "rd", "road", "ave", "avenue", "dr", "drive", "ln", "lane", "blvd", "tpke", "turnpike", "way",
              "n", "s", "e", "w", "north", "south", "east", "west", "rte", "route", "ct", "court", "pl", "place"}]
    return m.group(1) + "|" + (max(words, key=len) if words else "")


def clean(s):
    return re.sub(r"[^a-z]", "", str(s).lower())


def email_belongs(email, first, last):
    local = email.split("@")[0].lower()
    f, l = clean(first), clean(last)
    if not f or not l:
        return False
    for fmt, fn in FORMATS.items():
        c = fn(f, l)
        if fmt in ("first", "last") and len(c) < 4:
            continue
        if local == c or clean(local) == clean(c):
            return True
    return False


def main():
    log("Step 4d started")
    df = pd.read_csv(INP, dtype=str, keep_default_na=False)
    for c in ("registry_business_id", "registry_name", "registry_email", "registry_principals", "registry_match"):
        df[c] = ""
    ct = df[df["state"] == "CT"]
    # ---- registry (active businesses in Hartford County towns)
    if REG.exists():
        reg = pd.read_csv(REG, dtype=str, keep_default_na=False)
    else:
        towns = ",".join(f"'{t}'" for t in TOWNS)
        rows = socrata("n7gp-d28j", {"$select": "id,name,billingstreet,billingcity,business_email_address",
                                     "$where": f"upper(billingcity) in ({towns}) AND upper(status)='ACTIVE'", "$order": "id"},
                       "registry")
        reg = pd.DataFrame(rows).fillna("")
        reg.to_csv(REG, index=False, encoding="utf-8-sig")
    log(f"registry records in Hartford County towns: {len(reg):,}")
    by_town, by_name, by_street = {}, {}, {}
    for r in reg.to_dict("records"):
        t, n, s = ntown(r.get("billingcity")), nname(r.get("name")), nstreet(r.get("billingstreet"))
        by_town.setdefault(t, []).append(r)
        by_name.setdefault((n, t), []).append(r)
        if s:
            by_street.setdefault(s, []).append(r)
    matched = {}
    kinds = {"name_exact": 0, "name_fuzzy": 0, "address_name": 0}
    for i, l in ct.iterrows():
        n, t = nname(l["name"]), ntown(l["city"])
        hit, kind = None, ""
        if n and by_name.get((n, t)):
            hit, kind = by_name[(n, t)][0], "name_exact"
        if hit is None and len(n) >= 8:
            best = max(((fuzz.token_set_ratio(l["name"].lower(), r["name"].lower()), r) for r in by_town.get(t, [])),
                       default=(0, None), key=lambda x: x[0])
            if best[0] >= 92:
                hit, kind = best[1], "name_fuzzy"
        if hit is None:
            for r in by_street.get(nstreet(l["street"]), []):
                if fuzz.token_set_ratio(l["name"].lower(), r["name"].lower()) >= 85:
                    hit, kind = r, "address_name"; break
        if hit is not None:
            matched[i] = hit
            kinds[kind] += 1
            df.at[i, "registry_business_id"] = hit["id"]
            df.at[i, "registry_name"] = hit["name"]
            df.at[i, "registry_email"] = str(hit.get("business_email_address", "")).lower().strip()
            df.at[i, "registry_match"] = kind
    log(f"CT leads {len(ct)}; matched to a registry record {len(matched)} {kinds}")
    # ---- principals for the matched businesses only (no residence fields)
    ids = sorted({r["id"] for r in matched.values() if r.get("id")})
    if PRIN.exists():
        prin = pd.read_csv(PRIN, dtype=str, keep_default_na=False)
        have = set(prin["business_id"])
        ids_new = [x for x in ids if x not in have]
    else:
        prin, ids_new = pd.DataFrame(columns=["business_id", "firstname", "lastname", "designation", "type"]), ids
    rows = []
    for k in range(0, len(ids_new), 150):
        batch = ",".join(f"'{x}'" for x in ids_new[k:k + 150])
        rows += socrata("ka36-64k6", {"$select": "business_id,firstname,lastname,designation,type",
                                      "$where": f"business_id in ({batch})"}, "principals")
    if rows:
        prin = pd.concat([prin, pd.DataFrame(rows).fillna("")], ignore_index=True)
        prin.to_csv(PRIN, index=False, encoding="utf-8-sig")
    pmap = {}
    for r in prin.to_dict("records"):
        nm = f"{str(r.get('firstname','')).strip().title()} {str(r.get('lastname','')).strip().title()}".strip()
        if nm and len(nm.split()) >= 2:
            d = r.get("designation") or r.get("type") or ""
            pmap.setdefault(r["business_id"], []).append(f"{nm} ({d})" if d else nm)
    # ---- write principals + emails into the lead rows
    n_email_new = n_dm_email = n_prin = n_conf = 0
    for i in matched:
        bid = df.at[i, "registry_business_id"]
        ps = list(dict.fromkeys(pmap.get(bid, [])))[:5]
        if ps:
            df.at[i, "registry_principals"] = " | ".join(ps); n_prin += 1
            dm_last = clean(df.at[i, "dm_last_name"])
            if dm_last and any(clean(p.split(" (")[0].split()[-1]) == dm_last and
                               clean(p.split()[0])[:1] == clean(df.at[i, "dm_first_name"])[:1] for p in ps):
                df.at[i, "dm_confidence"] = (df.at[i, "dm_confidence"] + "+registry").strip("+"); n_conf += 1
        em = df.at[i, "registry_email"]
        if "@" not in em or len(em) > 80:
            continue
        allm = [e for e in df.at[i, "all_emails"].split(" | ") if e]
        if em not in allm:
            df.at[i, "all_emails"] = " | ".join(allm + [em]); n_email_new += 1
            if not df.at[i, "email_type"]:
                df.at[i, "email_type"] = "generic" if em.split("@")[0] in GENERIC else "personal"
        f, l = df.at[i, "dm_first_name"], df.at[i, "dm_last_name"]
        if f and l and df.at[i, "dm_email_confidence"] != "scraped" and email_belongs(em, f, l):
            old = df.at[i, "dm_email"]
            df.at[i, "dm_email"], df.at[i, "dm_email_confidence"] = em, "registry_matched"
            alts = [x for x in [old] + df.at[i, "dm_email_alternates"].split(" | ") if x and x != em]
            df.at[i, "dm_email_alternates"] = " | ".join(dict.fromkeys(alts))
            n_dm_email += 1
        elif not df.at[i, "practice_email"] and em.split("@")[0] in GENERIC:
            df.at[i, "practice_email"] = em
    tmp = INP.with_suffix(".tmp")
    df.to_csv(tmp, index=False, encoding="utf-8-sig")
    try:
        os.replace(tmp, INP)
    except PermissionError:
        log("Close 04_enriched_leads.csv in Excel and rerun"); sys.exit(1)
    n = len(df)
    log("---- SUMMARY (4d) ----")
    log(f"  CT leads matched to the registry: {len(matched)} of {len(ct)}")
    log(f"  registry emails added to all_emails: {n_email_new}; now any email {(df.all_emails!='').sum()} ({(df.all_emails!='').mean()*100:.1f}%)")
    log(f"  DM email from registry (registry_matched): {n_dm_email}")
    log(f"  leads with registry principals: {n_prin}; current DM confirmed by registry: {n_conf}")
    log(f"  time {time.time()-T0:.0f}s")


if __name__ == "__main__":
    main()
