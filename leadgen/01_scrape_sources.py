"""
Step 1: collect raw medical / dental leads for Hartford County CT + Hampden County MA.

Run:  python 01_scrape_sources.py
Writes: data/01_raw_leads.csv   (+ cached raw pulls in data/raw_cache/, log in logs/)

Sources (each cached; delete data/raw_cache/<file> to refresh one):
  existing file, NPPES (NPI-2, per ZIP), Overture Places (DuckDB), OSM Overpass,
  CMS Doctors & Clinicians (group practices), CT outpatient clinic licenses.
Adapted from lead_scraper.py (NPPES, merge) and hampden_businesses.py (Overture).
"""
import csv, json, os, re, sys, time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
CACHE = DATA / "raw_cache"
LOGS = BASE / "logs"
EXISTING = BASE / "existing" / "service_area_1_leads.csv"
OUT = DATA / "01_raw_leads.csv"
for d in (DATA, CACHE, LOGS):
    d.mkdir(parents=True, exist_ok=True)
LOG = LOGS / f"01_scrape_sources_{datetime.now():%Y%m%d_%H%M%S}.log"

UA = {"User-Agent": "lead-research-script/1.0 (contact: intelldraw@gmail.com)"}
PAUSE = 0.3
T0 = time.time()


def log(msg):
    line = f"[{time.time()-T0:7.0f}s] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


HARTFORD_ZIPS = """
06001 06002 06006 06010 06011 06013 06016 06019 06020 06022 06023 06025 06026 06027 06028
06030 06032 06033 06034 06035 06037 06040 06041 06042 06045 06050 06051 06052 06053 06059
06060 06062 06064 06065 06067 06070 06073 06074 06078 06080 06081 06082 06083 06085 06087
06088 06089 06090 06091 06092 06093 06095 06096 06101 06102 06103 06104 06105 06106 06107
06108 06109 06110 06111 06112 06114 06115 06117 06118 06119 06120 06123 06126 06127 06128
06129 06131 06132 06133 06134 06137 06138 06140 06141 06142 06143 06144 06145 06146 06147
06150 06151 06152 06153 06154 06155 06156 06160 06161 06167 06176 06180 06183 06199 06489
""".split()
HAMPDEN_ZIPS = """
01001 01008 01009 01010 01011 01013 01014 01020 01021 01022 01028 01030 01034 01036 01040
01041 01056 01057 01069 01071 01077 01079 01080 01081 01085 01086 01089 01090 01095 01097
01101 01102 01103 01104 01105 01106 01107 01108 01109 01111 01115 01116 01118 01119 01128
01129 01133 01138 01139 01144 01151 01152 01195 01199 01521
""".split()
ALL_ZIPS = [("CT", z) for z in HARTFORD_ZIPS] + [("MA", z) for z in HAMPDEN_ZIPS]
ZIPSET = set(HARTFORD_ZIPS) | set(HAMPDEN_ZIPS)

# columns of the unified raw file
COLS = ["name", "street", "city", "state", "zip", "phone", "website", "email", "category",
        "taxonomy", "source", "source_id", "npi", "enumeration_date", "auth_official_name",
        "auth_official_title", "auth_official_phone", "confidence", "lat", "lon", "provider_count"]


def blank(**kw):
    r = {c: "" for c in COLS}
    r.update({k: ("" if v is None else v) for k, v in kw.items()})
    return r


def digits10(s):
    d = re.sub(r"\D", "", str(s or ""))
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d if len(d) == 10 else ""


def zip5(z):
    d = re.sub(r"\D", "", str(z or ""))
    return d[:5].zfill(5) if d else ""


def title(s):
    return str(s or "").strip().title()


def get_json(url, params=None, retries=4, timeout=90, method="get", data=None):
    """GET/POST with backoff. Transient failures return None (never cached by callers)."""
    for a in range(retries):
        try:
            if method == "post":
                r = requests.post(url, data=data, headers=UA, timeout=timeout)
            else:
                r = requests.get(url, params=params, headers=UA, timeout=timeout)
            if r.status_code in (429, 502, 503, 504):
                time.sleep(2 ** (a + 1))
                continue
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            if a == retries - 1:
                log(f"   request failed: {url[:70]} ({str(e)[:80]})")
                return None
            time.sleep(2 ** a)
    return None


# ------------------------------------------------------------------ medical taxonomy rules
MED_INCLUDE = re.compile(
    r"dentist|dental|orthodont|endodont|periodont|oral|chiropract|physical therap|occupational therap|"
    r"speech|audiolog|optometr|ophthalmolog|podiatr|medicine|pediatr|dermatolog|obstetric|gynecolog|"
    r"orthop|otolaryngolog|allergy|urolog|neurolog|cardiolog|gastroenterolog|oncolog|nephrolog|pulmon|"
    r"rheumatolog|endocrin|physician|general practice|sleep|pain|surgery|surgical|radiolog|imaging|"
    r"clinic/center|laborator|urgent|ambulatory|endoscop|dialysis|plastic|physiatr|vascular|"
    r"hematolog|infectious|geriatric|neonat|sports med|pathology|anesthes|midwi|nurse practitioner|"
    r"hearing|optic", re.I)
MED_EXCLUDE = re.compile(
    r"mail order|home infusion|long term care|nuclear|military|internet pharmacy|managed care|"
    r"institutional|hospital|mental|psych|substance|counsel|behavior|social work|addiction|"
    r"rehabilitation, substance|home health|nursing facility|assisted living|hospice|"
    r"transport|ambulance|medical supply|equipment|pharmacy|school|residential treatment|"
    r"intellectual|developmental disab|day training|adult day|community based", re.I)


# ------------------------------------------------------------------ source: existing file
def load_existing():
    if not EXISTING.exists():
        log("existing: file not found, skipped")
        return []
    df = pd.read_csv(EXISTING, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    med = re.compile(r"dent|medic|physic|clinic|chiro|therap|optom|podiat|audiol|urgent|surg|imaging|"
                     r"radiol|laborator|orthop|pediat|dermat|ophthalm|gynec|urolog|cardiol|neurolog|"
                     r"allerg|otolaryng|internal|family|hearing|sleep", re.I)
    notmed = re.compile(r"lessors|property manag|child|day care|nursing|assisted|mental|psych|counsel|"
                        r"pharmac|veterin|home health", re.I)
    keep = df[df["Category"].map(lambda c: bool(med.search(c)) and not notmed.search(c))]
    log(f"existing: {len(df)} rows, {len(keep)} look medical/dental")
    rows = []
    for _, r in keep.iterrows():
        d = blank(name=r["Company"], street=r["Street"], city=title(r["City"]), state=r["State"],
                  zip=zip5(r["Zip"]), phone=digits10(r["Phone Number"]) or digits10(r["Phone"]),
                  website=r["Website"], email=r["Email"], category=r["Category"],
                  source="existing", source_id=r["Source_ID"],
                  auth_official_name=r["Prospect"])
        for c in df.columns:
            if c not in ("Company", "Street", "City", "State", "Zip"):
                d["ex_" + c] = r[c]
        rows.append(d)
    return rows


# ------------------------------------------------------------------ source: NPPES
NPPES_URL = "https://npiregistry.cms.hhs.gov/api/"
NPPES_TAX = ["Dentist*", "Chiropractor*", "Physical Therapist*", "Occupational Therapist*",
             "Optometrist*", "Podiatrist*", "Audiologist*", "Family Medicine*", "Internal Medicine*",
             "Pediatrics*", "Dermatology*", "Obstetrics & Gynecology*", "Ophthalmology*",
             "Orthopaedic Surgery*", "Otolaryngology*", "Allergy & Immunology*", "Urology*",
             "Clinic/Center*", "Clinical Medical Laboratory*", "Speech-Language*", "Neurology*",
             "Radiology*", "Surgery*", "Physician*"]


def nppes_query(zip_, tax=None):
    out = []
    for skip in range(0, 1001, 200):
        p = {"version": "2.1", "enumeration_type": "NPI-2", "postal_code": f"{zip_}*",
             "address_purpose": "LOCATION", "limit": 200, "skip": skip}
        if tax:
            p["taxonomy_description"] = tax
        j = get_json(NPPES_URL, params=p)
        if j is None:
            return None, False
        page = j.get("results", []) or []
        out.extend(page)
        time.sleep(PAUSE)
        if len(page) < 200:
            return out, False
    return out, True      # hit the cap


def nppes_rows(results, state_hint):
    rows = []
    for r in results:
        basic = r.get("basic", {}) or {}
        loc = next((a for a in r.get("addresses", []) or [] if a.get("address_purpose") == "LOCATION"), {}) or {}
        if (loc.get("state") or "").upper() not in ("CT", "MA"):
            continue
        taxes = r.get("taxonomies", []) or []
        prim = next((t for t in taxes if t.get("primary")), taxes[0] if taxes else {})
        desc = prim.get("desc") or ""
        if not MED_INCLUDE.search(desc) or MED_EXCLUDE.search(desc):
            continue
        off = " ".join(x for x in [basic.get("authorized_official_first_name", ""),
                                   basic.get("authorized_official_last_name", "")] if x)
        rows.append(blank(
            name=title(basic.get("organization_name")),
            street=" ".join(x for x in [loc.get("address_1", ""), loc.get("address_2", "")] if x).strip(),
            city=title(loc.get("city")), state=loc.get("state", "").upper(),
            zip=zip5(loc.get("postal_code")), phone=digits10(loc.get("telephone_number")),
            category=desc, taxonomy=desc, source="NPPES", source_id=str(r.get("number")),
            npi=str(r.get("number")), enumeration_date=str(basic.get("enumeration_date", ""))[:10],
            auth_official_name=title(off),
            auth_official_title=title(basic.get("authorized_official_title_or_position")),
            auth_official_phone=digits10(basic.get("authorized_official_telephone_number"))))
    return rows


def load_nppes():
    f = CACHE / "nppes_rows.jsonl"
    done = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            done[d["zip"]] = d["rows"]
    capped = 0
    with open(f, "a", encoding="utf-8") as fh:
        for i, (st, z) in enumerate(ALL_ZIPS):
            if z in done:
                continue
            res, hit = nppes_query(z)
            if res is None:
                continue                      # transient failure: not cached, retried next run
            if hit:
                capped += 1
                seen, res = set(), []
                for t in NPPES_TAX:
                    r2, _ = nppes_query(z, t)
                    for x in (r2 or []):
                        if x.get("number") not in seen:
                            seen.add(x.get("number")); res.append(x)
            rows = nppes_rows(res, st)
            done[z] = rows
            fh.write(json.dumps({"zip": z, "rows": rows}) + "\n"); fh.flush()
            if i % 20 == 0:
                log(f"NPPES: {i}/{len(ALL_ZIPS)} ZIPs, {sum(len(v) for v in done.values())} practices so far")
    if capped:
        log(f"NPPES: {capped} ZIPs hit the cap and were split by taxonomy")
    return [r for v in done.values() for r in v]


# ------------------------------------------------------------------ source: Overture
OV_MED = (r"dentist|dental|orthodont|endodont|periodont|oral_surgeon|doctor|physician|medical_center|"
          r"medical_clinic|^clinic$|urgent_care|family_practice|internal_medicine|pediatric|dermatolog|"
          r"cardiolog|gastroenterolog|urolog|obstetric|gynecolog|orthopedic|allerg|otolaryngolog|"
          r"ear_nose|neurolog|oncolog|ophthalmolog|optometr|eye_care|eye_doctor|podiatr|foot_care|"
          r"chiropract|physical_therap|physiotherap|occupational_therap|speech_therap|audiolog|hearing|"
          r"medical_lab|laborator|diagnostic|imaging|radiolog|surgical_center|surgery_center|ambulatory|"
          r"dialysis|sleep_clinic|plastic_surgeon|cosmetic_surgeon|medical_spa|health_and_medical|"
          r"healthcare|health_care|clinic")
OV_DROP = (r"mental_health|psychiatr|psycholog|psychotherap|counsel|^therapist$|marriage|behavior|"
           r"addiction|substance|rehab_center|recovery_center|massage|mobile|in_home|home_health|home_care|"
           r"virtual|online|nursing_home|assisted_living|hospital|pharmacy|drugstore|veterinar|animal|"
           r"funeral|government|dental_supply|medical_supply|equipment|wholesale|manufactur|school|"
           r"college|university|cosmetic_and_beauty|beauty|nail|hair|spa$|day_spa|weight_loss|"
           r"alternative_medicine|acupunct|naturopath|hypnosis|tattoo")
OV_MED_RE, OV_DROP_RE = re.compile(OV_MED), re.compile(OV_DROP)
BBOX = {"xmin": -73.15, "xmax": -72.05, "ymin": 41.50, "ymax": 42.32}   # both counties (+ margin)


def jl(v, default):
    if v in (None, "", "null"):
        return default
    if isinstance(v, (list, dict)):
        return v
    try:
        return json.loads(v)
    except Exception:
        return default


def overture_download():
    raw = CACHE / "overture_raw.json"
    if raw.exists():
        log("Overture: using cached download")
        return json.loads(raw.read_text(encoding="utf-8"))
    import duckdb
    release = "2026-11-18.0"
    try:
        cat = requests.get("https://stac.overturemaps.org/catalog.json", timeout=30).json()
        ids = sorted({m.group(1) for m in (re.search(r"(\d{4}-\d{2}-\d{2}\.\d+)", l.get("href", ""))
                                           for l in cat.get("links", [])) if m})
        release = ids[-1] if ids else release
    except Exception:
        pass
    src = (f"read_parquet('s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*', "
           f"hive_partitioning=1)")
    log(f"Overture: downloading release {release} (several minutes, once) ...")
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    have = {r[0] for r in con.execute(f"DESCRIBE SELECT * FROM {src}").fetchall()}
    log(f"Overture: columns = {sorted(have)}")
    col = lambda n, e: e if n in have else "NULL"
    q = f"""
      SELECT id, names.primary AS name,
        {col('taxonomy','to_json(taxonomy)')} AS taxonomy,
        {col('basic_category','basic_category')} AS basic_category,
        {col('categories','to_json(categories)')} AS categories,
        {col('confidence','confidence')} AS confidence,
        {col('operating_status','operating_status')} AS operating_status,
        {col('addresses','to_json(addresses)')} AS addresses,
        {col('phones','to_json(phones)')} AS phones,
        {col('websites','to_json(websites)')} AS websites,
        {col('emails','to_json(emails)')} AS emails,
        {col('brand','to_json(brand)')} AS brand,
        (bbox.xmin+bbox.xmax)/2 AS lon, (bbox.ymin+bbox.ymax)/2 AS lat
      FROM {src}
      WHERE bbox.xmin BETWEEN {BBOX['xmin']} AND {BBOX['xmax']}
        AND bbox.ymin BETWEEN {BBOX['ymin']} AND {BBOX['ymax']}
        AND regexp_matches(lower(coalesce(CAST({col('basic_category','basic_category')} AS VARCHAR),'')||' '||
              coalesce(CAST({col('taxonomy','to_json(taxonomy)')} AS VARCHAR),'')||' '||
              coalesce(CAST({col('categories','to_json(categories)')} AS VARCHAR),'')),
            'dent|doctor|physician|clinic|medical|health|chiropract|therap|optom|ophthalm|podiat|audiolog|hearing|surg|imaging|radiolog|laborator|diagnostic|urgent|pediatr|dermatolog|orthop|cardiolog|urolog|gynec|obstetric|allerg|neurolog|oncolog|gastro')
    """
    cur = con.execute(q)
    names = [d[0] for d in cur.description]
    rows = [dict(zip(names, r)) for r in cur.fetchall()]
    raw.write_text(json.dumps(rows, default=str), encoding="utf-8")
    log(f"Overture: {len(rows):,} candidate places downloaded")
    return rows


def load_overture():
    stats = {"closed": 0, "low_conf": 0, "brand": 0, "not_medical": 0, "not_ct_ma": 0}
    out = []
    for p in overture_download():
        if str(p.get("operating_status") or "").lower() in ("permanently_closed", "closed"):
            stats["closed"] += 1; continue
        try:
            if p.get("confidence") is not None and float(p["confidence"]) < 0.35:
                stats["low_conf"] += 1; continue
        except (TypeError, ValueError):
            pass
        br = jl(p.get("brand"), {}) or {}
        if br and (((br.get("names") or {}).get("primary")) or br.get("wikidata")):
            stats["brand"] += 1; continue
        tax = jl(p.get("taxonomy"), {}) or {}
        cats = jl(p.get("categories"), {}) or {}
        basic = p.get("basic_category") or ""
        primary = tax.get("primary") or cats.get("primary") or basic or ""
        match_on = [c.lower() for c in [primary, basic] + list(tax.get("hierarchy") or []) +
                    list(tax.get("alternates") or []) if c]
        drop_on = [c.lower() for c in (primary, basic) if c]
        if any(OV_DROP_RE.search(c) for c in drop_on) or not any(OV_MED_RE.search(c) for c in match_on):
            stats["not_medical"] += 1; continue
        addr = None
        for a in jl(p.get("addresses"), []) or []:
            reg = str(a.get("region") or "").upper().replace("US-", "")
            if reg in ("CT", "MA") or zip5(a.get("postcode"))[:2] in ("06", "01"):
                addr = a; break
        if not addr:
            stats["not_ct_ma"] += 1; continue
        reg = str(addr.get("region") or "").upper().replace("US-", "")
        z = zip5(addr.get("postcode"))
        st = reg if reg in ("CT", "MA") else ("CT" if z.startswith("06") else "MA")
        ph = next((digits10(x) for x in (jl(p.get("phones"), []) or []) if digits10(x)), "")
        web = next(iter(jl(p.get("websites"), []) or []), "")
        em = next(iter(jl(p.get("emails"), []) or []), "")
        out.append(blank(name=p.get("name"), street=addr.get("freeform") or "", city=title(addr.get("locality")),
                         state=st, zip=z, phone=ph, website=web, email=em, category=primary,
                         taxonomy=" > ".join(tax.get("hierarchy") or []), source="Overture",
                         source_id=p.get("id"), confidence=p.get("confidence"), lat=p.get("lat"), lon=p.get("lon")))
    log(f"Overture: kept {len(out)}; dropped {stats}")
    return out


# ------------------------------------------------------------------ source: OSM Overpass
def load_osm():
    f = CACHE / "osm_raw.json"
    if f.exists():
        els = json.loads(f.read_text(encoding="utf-8"))
    else:
        els = []
        boxes = [("CT", "41.55,-73.05,42.05,-72.40"), ("MA", "41.98,-73.10,42.32,-72.08")]
        for st, bb in boxes:
            q = (f'[out:json][timeout:240];(nwr["amenity"~"^(clinic|dentist|doctors)$"]({bb});'
                 f'nwr["healthcare"]({bb}););out center tags;')
            ok = None
            for url in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
                j = get_json(url, method="post", data={"data": q}, timeout=300, retries=2)
                if j:
                    ok = j; break
            if ok is None:
                log(f"OSM: {st} bbox failed (not cached, rerun later)")
                return []
            els.extend(ok.get("elements", []))
            time.sleep(5)
        f.write_text(json.dumps(els), encoding="utf-8")
    out = []
    for e in els:
        t = e.get("tags", {}) or {}
        name = t.get("name")
        z = zip5(t.get("addr:postcode"))
        if not name or not z or z not in ZIPSET:
            continue
        hc = (t.get("healthcare") or "") + " " + (t.get("amenity") or "") + " " + (t.get("healthcare:speciality") or "")
        if re.search(r"hospital|pharmacy|psych|mental|counsel|nursing|veterin|alternative|massage|social", hc + name, re.I):
            continue
        center = e.get("center") or {}
        out.append(blank(
            name=name, street=" ".join(x for x in [t.get("addr:housenumber", ""), t.get("addr:street", "")] if x),
            city=title(t.get("addr:city")), state=(t.get("addr:state") or ("CT" if z.startswith("06") else "MA")).upper(),
            zip=z, phone=digits10(t.get("phone") or t.get("contact:phone")),
            website=t.get("website") or t.get("contact:website") or "", email=t.get("email") or t.get("contact:email") or "",
            category=hc.strip(), source="OSM", source_id=f"{e.get('type')}/{e.get('id')}",
            lat=e.get("lat") or center.get("lat") or "", lon=e.get("lon") or center.get("lon") or ""))
    log(f"OSM: {len(els)} elements, {len(out)} with name + county ZIP")
    return out


# ------------------------------------------------------------------ source: CMS Doctors & Clinicians
CMS_URL = "https://data.cms.gov/provider-data/api/1/datastore/query/mj5m-pzi6/0"


def load_cms():
    f = CACHE / "cms_zip_rows.jsonl"
    done = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            d = json.loads(line); done[d["zip"]] = d["rows"]
    with open(f, "a", encoding="utf-8") as fh:
        for i, (st, z) in enumerate(ALL_ZIPS):
            if z in done:
                continue
            rows, off, failed = [], 0, False
            while True:
                p = {"conditions[0][property]": "zip_code", "conditions[0][value]": z,
                     "conditions[0][operator]": "starts with", "limit": 1500, "offset": off}
                j = get_json(CMS_URL, params=p)
                if j is None:
                    failed = True; break
                res = j.get("results", []) or []
                rows.extend(res)
                if len(res) < 1500:
                    break
                off += 1500
            if failed:
                continue
            groups = {}
            for r in rows:
                fac = (r.get("facility_name") or "").strip()
                if not fac or not str(r.get("state", "")).upper() in ("CT", "MA"):
                    continue
                k = (fac.lower(), (r.get("adr_ln_1") or "").lower(), zip5(r.get("zip_code")))
                g = groups.setdefault(k, {"r": r, "n": 0})
                g["n"] += 1
            out = [blank(name=title(g["r"]["facility_name"]),
                         street=" ".join(x for x in [g["r"].get("adr_ln_1", ""), g["r"].get("adr_ln_2", "")] if x).strip(),
                         city=title(g["r"].get("citytown")), state=str(g["r"]["state"]).upper(), zip=zip5(g["r"].get("zip_code")),
                         phone=digits10(g["r"].get("telephone_number")), category=g["r"].get("pri_spec", ""),
                         source="CMS", source_id=str(g["r"].get("org_pac_id", "")), provider_count=g["n"])
                   for g in groups.values()]
            done[z] = out
            fh.write(json.dumps({"zip": z, "rows": out}) + "\n"); fh.flush()
            if i % 30 == 0:
                log(f"CMS: {i}/{len(ALL_ZIPS)} ZIPs")
    return [r for v in done.values() for r in v]


# ------------------------------------------------------------------ source: CT outpatient clinic licenses
def load_ct_licenses():
    f = CACHE / "ct_outpatient_clinics.json"
    if f.exists():
        rows = json.loads(f.read_text(encoding="utf-8"))
    else:
        rows, off = [], 0
        while True:
            j = get_json("https://data.ct.gov/resource/6wh6-dmxt.json",
                         params={"$limit": 5000, "$offset": off, "$where": "upper(status) like 'ACTIVE%'"})
            if j is None:
                log("CT licenses: failed (not cached)"); return []
            rows.extend(j)
            if len(j) < 5000:
                break
            off += 5000
        f.write_text(json.dumps(rows), encoding="utf-8")
    out = []
    for r in rows:
        z = zip5(r.get("zip"))
        if z not in ZIPSET:
            continue
        out.append(blank(name=title(r.get("dba") or r.get("businessname") or r.get("name")),
                         street=r.get("address", ""), city=title(r.get("city")), state="CT", zip=z,
                         category=r.get("credential", "Outpatient Clinic"), source="CT Licenses",
                         source_id=str(r.get("credentialid", ""))))
    log(f"CT licenses: {len(rows)} active, {len(out)} in Hartford County ZIPs")
    return out


# ------------------------------------------------------------------ dedup / merge
def nname(s):
    s = re.sub(r"\b(llc|inc|corp|corporation|co|ltd|pc|pllc|llp|dmd|dds|md|the|of|and)\b", " ", str(s or "").lower())
    return re.sub(r"[^a-z0-9]", "", s)


def nstreet(s):
    s = str(s or "").lower()
    s = re.sub(r"\b(suite|ste|unit|fl|floor|apt|room|rm)\.?\s*[\w-]+", " ", s)
    s = re.sub(r"#\s*\w+", " ", s)
    for a, b in (("street", "st"), ("avenue", "ave"), ("road", "rd"), ("drive", "dr"), ("boulevard", "blvd"),
                 ("lane", "ln"), ("route", "rt"), ("turnpike", "tpke"), ("highway", "hwy"), ("north", "n"),
                 ("south", "s"), ("east", "e"), ("west", "w")):
        s = re.sub(rf"\b{a}\b", b, s)
    return re.sub(r"[^a-z0-9]", "", s)


def dedupe(df):
    from rapidfuzz import fuzz
    n = len(df)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    seen = {}
    for i, r in enumerate(df.itertuples(index=False)):
        keys = []
        if r.phone:
            keys.append("p" + r.phone)
        nm, st = nname(r.name), nstreet(r.street)
        if nm and st:
            keys.append(f"a{nm}|{st}|{r.zip}")
        for k in keys:
            if k in seen:
                union(seen[k], i)
            else:
                seen[k] = i
    df = df.copy()
    df["_c"] = [find(i) for i in range(n)]
    prio = {"NPPES": 0, "existing": 1, "Overture": 2, "CMS": 3, "OSM": 4, "CT Licenses": 5}
    df["_p"] = df["source"].map(lambda s: prio.get(s, 9))
    df["_hp"] = (df["phone"] == "").astype(int)
    df = df.sort_values(["_c", "_hp", "_p"], kind="stable")
    merged = []
    for _, g in df.groupby("_c", sort=False):
        recs = g.to_dict("records")
        base = dict(recs[0])
        bn = nname(base["name"])
        srcs = list(dict.fromkeys(r["source"] for r in recs))
        ids = list(dict.fromkeys(f'{r["source"]}:{r["source_id"]}' for r in recs if r["source_id"]))
        phones = list(dict.fromkeys(r["phone"] for r in recs if r["phone"]))
        for r in recs[1:]:
            if fuzz.token_set_ratio(bn, nname(r["name"])) < 85 and bn[:6] != nname(r["name"])[:6]:
                continue                                   # different name: collapse row, but don't borrow its fields
            for c, v in r.items():
                if c[0] != "_" and base.get(c, "") in ("", None) and v not in ("", None):
                    base[c] = v
        base["source"] = " + ".join(srcs)
        base["sources"] = " + ".join(srcs)
        base["source_ids"] = " | ".join(ids)
        base["all_phones"] = " | ".join(phones)
        base["cluster_size"] = len(recs)
        merged.append(base)
    out = pd.DataFrame(merged)
    return out.drop(columns=[c for c in out.columns if c.startswith("_")])


# ------------------------------------------------------------------ main
def main():
    log(f"Step 1 started. log: {LOG.name}")
    sources = [("existing", load_existing), ("NPPES", load_nppes), ("Overture", load_overture),
               ("OSM", load_osm), ("CMS", load_cms), ("CT Licenses", load_ct_licenses)]
    allrows, per = [], {}
    try:
        for name, fn in sources:
            try:
                rows = fn()
            except Exception as e:
                log(f"{name}: FAILED with {type(e).__name__}: {str(e)[:150]}")
                rows = []
            per[name] = len(rows)
            allrows.extend(rows)
            log(f"== {name}: {len(rows)} rows")
    except KeyboardInterrupt:
        log("Ctrl+C: caches are already saved; combining what we have")
    df = pd.DataFrame(allrows).fillna("")
    for c in COLS:
        if c not in df.columns:
            df[c] = ""
    df = df[df["name"].astype(str).str.strip() != ""].reset_index(drop=True)
    total = len(df)
    ddf = dedupe(df)
    tmp = OUT.with_suffix(".tmp")
    try:
        ddf.to_csv(tmp, index=False, encoding="utf-8-sig")
        os.replace(tmp, OUT)
    except PermissionError:
        log("Could not write the output (is it open in Excel?)"); sys.exit(1)
    log("---- SUMMARY ----")
    for k, v in per.items():
        log(f"  {k:12s} {v:7d} rows")
    log(f"  combined before dedup: {total}")
    log(f"  unique after dedup:    {len(ddf)}")
    for c in ("phone", "website", "email", "auth_official_name", "npi"):
        log(f"  fill {c:20s} {(ddf[c].astype(str).str.strip() != '').mean()*100:5.1f}%")
    multi = ddf["sources"].str.contains(r"\+").mean() * 100
    log(f"  rows seen in 2+ sources: {multi:.1f}%")
    log(f"  by state: {ddf['state'].value_counts().to_dict()}")
    log(f"  output: {OUT}   time: {time.time()-T0:.0f}s")


if __name__ == "__main__":
    main()
