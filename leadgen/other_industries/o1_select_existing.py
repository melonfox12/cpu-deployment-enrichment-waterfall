"""
Other industries, step 1: take every NON-medical lead from the owner's earlier list
(leadgen/existing/service_area_1_leads.csv), tag its industry, deduplicate, and write it in the same
format as the medical pipeline's 01_raw_leads.csv so the adapted Steps 2-6 in this folder can run on it.

Run:  python o1_select_existing.py
Writes: data/01_raw_leads.csv   (+ log in logs/)

Industry groups (playbook section 4):
  qualified:     property_management, law, accounting_tax, insurance, fitness, veterinary, pet_care, child_care
  not qualified: restaurants_food, retail, auto, salons_barbers, religious, schools_training, museums, banks_lending,
                 hotels, laundry, nursing_assisted, home_health, mental_health, civic_associations, other_unclassified
  (Step 2 removes the not-qualified groups with a removed_reason, so nothing disappears silently.)
The medical/dental rows of the existing file are NOT taken here; they are already in the medical pipeline.
"""
import os, re, sys, time
from datetime import datetime
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
DATA, LOGS = BASE / "data", BASE / "logs"
EXISTING = BASE.parent / "existing" / "service_area_1_leads.csv"       # read-only
OUT = DATA / "01_raw_leads.csv"
for d in (DATA, LOGS):
    d.mkdir(parents=True, exist_ok=True)
LOG = LOGS / f"o1_select_{datetime.now():%Y%m%d_%H%M%S}.log"
T0 = time.time()


def log(m):
    line = f"[{time.time()-T0:6.0f}s] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# same rule the medical pipeline used to take the existing file's medical rows (01_scrape_sources.load_existing)
MED = re.compile(r"dent|medic|physic|clinic|chiro|therap|optom|podiat|audiol|urgent|surg|imaging|radiol|laborator|orthop|"
                 r"pediat|dermat|ophthalm|gynec|urolog|cardiol|neurolog|allerg|otolaryng|internal|family|hearing|sleep", re.I)
NOTMED = re.compile(r"lessors|property manag|child|day care|nursing|assisted|mental|psych|counsel|pharmac|veterin|home health", re.I)

# (industry, NAICS prefixes, text regex) - first match wins; NAICS checked before text
INDUSTRIES = [
    ("pharmacy_eyewear_retail", ("446", "456"), r"pharmac|eyewear|optician"),
    ("wellness_misc_health", ("621399",), r"miscellaneous health pra"),
    ("mental_health", ("62133", "621420", "621112"), r"mental|psych|counsel|social work|behavior|substance|addiction"),
    ("medical_missed", ("621498", "62131", "62132", "62134", "621391"), r"outpatient care cent|speech-language|"
                       r"general practice|pathology|early intervention|community health worker|^specialist$"),
    ("home_health", ("6216",), r"home health|home care|hospice"),
    ("nursing_assisted", ("6231", "6232", "6233", "6239"), r"nursing|assisted living|skilled|residential care"),
    ("child_care", ("624410",), r"child ?care|day ?care|preschool|nursery school|early (learning|childhood)"),
    ("veterinary", ("541940",), r"veterin|animal hospital|animal clinic"),
    ("pet_care", ("812910",), r"pet (groom|boarding|care|sitting)|kennel|dog (daycare|groom)"),
    ("property_management", ("531",), r"lessor|property manag|real estate|realty|apartment|condominium"),
    ("law", ("5411",), r"\blegal\b|lawyer|attorney|law office|law firm|notar"),
    ("accounting_tax", ("5412",), r"accounting|bookkeep|tax prep|payroll|\bcpa\b|auditing"),
    ("insurance", ("5242", "5241"), r"insurance"),
    ("fitness", ("71394",), r"fitness|\bgym\b|health club|recreation center"),
    ("restaurants_food", ("722",), r"restaurant|food|caterer|bakery|bar\b|cafe"),
    ("retail", ("44", "45"), r"store|retail|shop"),
    ("auto", ("8111", "441", "457"), r"auto|car wash|gas station|tire"),
    ("salons_barbers", ("8121",), r"salon|barber|nail|beauty|spa\b"),
    ("laundry", ("8123",), r"laundr|dry ?clean"),
    ("religious", ("8131",), r"church|religious|ministry|temple|mosque|synagogue"),
    ("civic_associations", ("8132", "8133", "8134", "8139"), r"civic|association|union|club"),
    ("schools_training", ("611",), r"school|tutor|training|academy|college"),
    ("museums", ("712",), r"museum|historic"),
    ("banks_lending", ("5221", "5222", "5223"), r"bank|credit union|loan|mortgage"),
    ("hotels", ("721",), r"hotel|motel|inn\b|lodging"),
    ("other_recreation", ("713",), r"amusement|bowling|golf|marina|skating"),
]


def industry_of(cat, source):
    m = re.search(r"\((\d{6})\)", cat or "")
    naics = m.group(1) if m else ""
    if naics:
        for ind, prefixes, _ in INDUSTRIES:
            if any(naics.startswith(p) for p in prefixes):
                return ind, naics
    if "Child Care" in (source or ""):
        return "child_care", naics
    for ind, _, rx in INDUSTRIES:
        if re.search(rx, cat or "", re.I):
            return ind, naics
    return "other_unclassified", naics


# columns the adapted Steps 2-6 expect (same as the medical 01_raw_leads.csv)
COLS = ["name", "street", "city", "state", "zip", "phone", "website", "email", "category", "taxonomy", "source", "source_id",
        "npi", "enumeration_date", "auth_official_name", "auth_official_title", "auth_official_phone", "confidence", "lat",
        "lon", "provider_count"]


def digits10(s):
    d = re.sub(r"\D", "", str(s or ""))
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d if len(d) == 10 else ""


def zip5(z):
    d = re.sub(r"\D", "", str(z or ""))
    return d[:5].zfill(5) if d else ""


# ---- dedup (copied from 01_scrape_sources.py)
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
    seen = {}
    for i, r in enumerate(df.itertuples(index=False)):
        keys = (["p" + r.phone] if r.phone else []) + ([f"a{nname(r.name)}|{nstreet(r.street)}|{r.zip}"]
                                                       if nname(r.name) and nstreet(r.street) else [])
        for k in keys:
            if k in seen:
                ra, rb = find(seen[k]), find(i)
                if ra != rb:
                    parent[rb] = ra
            else:
                seen[k] = i
    df = df.copy()
    df["_c"] = [find(i) for i in range(n)]
    df["_hp"] = (df["phone"] == "").astype(int)
    df = df.sort_values(["_c", "_hp"], kind="stable")
    merged = []
    for _, g in df.groupby("_c", sort=False):
        recs = g.to_dict("records")
        base = dict(recs[0])
        bn = nname(base["name"])
        for r in recs[1:]:
            if fuzz.token_set_ratio(bn, nname(r["name"])) < 85 and bn[:6] != nname(r["name"])[:6]:
                continue                     # different name sharing a phone: collapse, but don't borrow fields
            for c, v in r.items():
                if c[0] != "_" and base.get(c, "") in ("", None) and v not in ("", None):
                    base[c] = v
        base["sources"] = "existing"
        base["source_ids"] = " | ".join(dict.fromkeys(f"existing:{r['source_id']}" for r in recs if r["source_id"]))
        base["all_phones"] = " | ".join(dict.fromkeys(r["phone"] for r in recs if r["phone"]))
        base["cluster_size"] = len(recs)
        merged.append(base)
    out = pd.DataFrame(merged)
    return out.drop(columns=[c for c in out.columns if c.startswith("_")])


def main():
    log("Other industries step 1 started")
    df = pd.read_csv(EXISTING, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    is_med = df["Category"].map(lambda c: bool(MED.search(c)) and not NOTMED.search(c))
    other = df[~is_med]
    log(f"existing rows {len(df)}; medical/dental (already in the medical pipeline) {is_med.sum()}; other industries {len(other)}")
    rows = []
    for _, r in other.iterrows():
        ind, naics = industry_of(r["Category"], r["Source"])
        d = {c: "" for c in COLS}
        d.update(name=r["Company"], street=r["Street"], city=str(r["City"]).strip().title(), state=r["State"],
                 zip=zip5(r["Zip"]), phone=digits10(r["Phone Number"]) or digits10(r["Phone"]), website=r["Website"],
                 email=r["Email"], category=r["Category"], taxonomy=naics, source="existing", source_id=r["Source_ID"],
                 auth_official_name=r["Prospect"])
        d["industry"] = ind
        for c in df.columns:
            if c not in ("Company", "Street", "City", "State", "Zip"):
                d["ex_" + c] = r[c]
        rows.append(d)
    raw = pd.DataFrame(rows).fillna("")
    raw = raw[raw["name"].str.strip() != ""].reset_index(drop=True)
    out = dedupe(raw)
    tmp = OUT.with_suffix(".tmp")
    out.to_csv(tmp, index=False, encoding="utf-8-sig")
    try:
        os.replace(tmp, OUT)
    except PermissionError:
        log("Close 01_raw_leads.csv in Excel and rerun"); sys.exit(1)
    log("---- SUMMARY ----")
    log(f"  other-industry rows {len(raw)} -> unique after dedup {len(out)}")
    log(f"  by industry: {out['industry'].value_counts().to_dict()}")
    log(f"  fill: phone {(out.phone!='').mean()*100:.0f}% | website {(out.website!='').mean()*100:.0f}% | "
        f"email {(out.email!='').mean()*100:.0f}% | by state {out.state.value_counts().to_dict()}")


if __name__ == "__main__":
    main()
