"""
OTHER-INDUSTRIES COPY (generated from leadgen/02_filter_geo_icp.py): runs inside leadgen/other_industries/ on the non-medical
leads of the owner's existing list. Paths resolve to this folder. Free sources only.

Step 2: geography + fit filter + home-based check.

Run:  python 02_filter_geo_icp.py
Reads:  data/01_raw_leads.csv
Writes: data/02_filtered_leads.csv, data/02_removed.csv (with removed_reason)
Caches: data/raw_cache/ct_parcels_hartford.csv, data/raw_cache/ma_parcel_progress.csv

1. County: Hartford County CT (29 towns) + Hampden County MA (23 towns), by ZIP, else town + state.
2. Fit: drop hospital systems / hospital units, mental health, massage / wellness, home health,
   billing / mail order / supplies / pharmacies, national chains, large public orgs.
3. Home-based: CT assessor parcels (rny9-6ak2, only columns containing "use") and MassGIS USE_CODE.
   Keep commercial / mixed / institutional / industrial parcels, plus unmatched addresses that look
   like offices (suite/unit/floor, or an address shared by 2+ businesses).
Adapted from property_filter_v3.py and service_area_1_industries.py.
"""
import os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

BASE = Path(__file__).resolve().parent
DATA, CACHE, LOGS = BASE / "data", BASE / "data" / "raw_cache", BASE / "logs"
for d in (DATA, CACHE, LOGS):
    d.mkdir(parents=True, exist_ok=True)
INP, OUT, REM = DATA / "01_raw_leads.csv", DATA / "02_filtered_leads.csv", DATA / "02_removed.csv"
CT_FILE, MA_PROG = CACHE / "ct_parcels_hartford.csv", CACHE / "ma_parcel_progress.csv"
LOG = LOGS / f"02_filter_{datetime.now():%Y%m%d_%H%M%S}.log"
UA = {"User-Agent": "lead-research-script/1.0 (contact: intelldraw@gmail.com)"}
T0 = time.time()


def log(m):
    line = f"[{time.time()-T0:6.0f}s] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ----------------------------------------------------------------- geography
HARTFORD_CT = """Avon, Berlin, Bloomfield, Bristol, Burlington, Canton, East Granby, East Hartford, East Windsor,
Enfield, Farmington, Glastonbury, Granby, Hartford, Hartland, Manchester, Marlborough, New Britain, Newington,
Plainville, Rocky Hill, Simsbury, South Windsor, Southington, Suffield, West Hartford, Wethersfield, Windsor,
Windsor Locks, Plantsville, Milldale, Marion, Kensington, East Berlin, Unionville, Weatogue, West Simsbury,
Tariffville, Collinsville, Forestville, Broad Brook, South Glastonbury, Poquonock, Wilson, Elmwood, Buckland,
West Suffield, East Glastonbury, North Granby, West Granby, Melrose, Hazardville, Pleasant Valley, East Hartland,
West Hartland, East Grandby, East Hartfod, Htfd, New Britian, Planiville, Planstville, Rockyhill, S Windsor,
So Glastonbury, Tarfville, W Hartford, E Hartford, So Windsor"""
HAMPDEN_MA = """Agawam, Blandford, Brimfield, Chester, Chicopee, East Longmeadow, Granville, Hampden, Holland,
Holyoke, Longmeadow, Ludlow, Monson, Montgomery, Palmer, Russell, Southwick, Springfield, Tolland, Wales,
West Springfield, Westfield, Wilbraham, Feeding Hills, Indian Orchard, Three Rivers, Thorndike, Bondsville,
Woronoco, E Longmeadow, W Springfield, Springifeld, Wilbram"""
HARTFORD_ZIPS = set("""06001 06002 06006 06010 06011 06013 06016 06019 06020 06022 06023 06025 06026 06027 06028
06030 06032 06033 06034 06035 06037 06040 06041 06042 06045 06050 06051 06052 06053 06059 06060 06062 06064 06065
06067 06070 06073 06074 06078 06080 06081 06082 06083 06085 06087 06088 06089 06090 06091 06092 06093 06095 06096
06101 06102 06103 06104 06105 06106 06107 06108 06109 06110 06111 06112 06114 06115 06117 06118 06119 06120 06123
06126 06127 06128 06129 06131 06132 06133 06134 06137 06138 06140 06141 06142 06143 06144 06145 06146 06147 06150
06151 06152 06153 06154 06155 06156 06160 06161 06167 06176 06180 06183 06199 06489""".split())
HAMPDEN_ZIPS = set("""01001 01008 01009 01010 01011 01013 01014 01020 01021 01022 01028 01030 01034 01036 01040
01041 01056 01057 01069 01071 01077 01079 01080 01081 01085 01086 01089 01090 01095 01097 01101 01102 01103 01104
01105 01106 01107 01108 01109 01111 01115 01116 01118 01119 01128 01129 01133 01138 01139 01144 01151 01152 01195
01199 01521""".split())
CT_TOWNS_UP = [t.strip().upper() for t in """AVON, BERLIN, BLOOMFIELD, BRISTOL, BURLINGTON, CANTON, EAST GRANBY, EAST HARTFORD,
EAST WINDSOR, ENFIELD, FARMINGTON, GLASTONBURY, GRANBY, HARTFORD, HARTLAND, MANCHESTER, MARLBOROUGH, NEW BRITAIN,
NEWINGTON, PLAINVILLE, ROCKY HILL, SIMSBURY, SOUTH WINDSOR, SOUTHINGTON, SUFFIELD, WEST HARTFORD, WETHERSFIELD,
WINDSOR, WINDSOR LOCKS""".replace("\n", " ").split(",")]


def norm_town(s):
    s = re.sub(r"[^a-z ]+", " ", (s or "").lower())
    s = re.sub(r"\s+(ct|conn|connecticut|ma|mass|massachusetts)\s*$", "", s.strip())
    return re.sub(r"\s+", " ", s).strip()


TOWNS = {"CT": {norm_town(t) for t in HARTFORD_CT.replace("\n", " ").split(",") if t.strip()},
         "MA": {norm_town(t) for t in HAMPDEN_MA.replace("\n", " ").split(",") if t.strip()}}


def zip5(z):
    d = re.sub(r"\D", "", str(z or ""))
    return d[:5].zfill(5) if d else ""


def county_of(row):
    z, st, town = zip5(row["zip"]), str(row["state"]).upper().strip(), norm_town(row["city"])
    if z in HARTFORD_ZIPS:
        return "Hartford County, CT", "CT", "zip"
    if z in HAMPDEN_ZIPS:
        return "Hampden County, MA", "MA", "zip"
    if st in TOWNS and town in TOWNS[st]:
        return ("Hartford County, CT" if st == "CT" else "Hampden County, MA"), st, "town"
    return "", st, ""


# ----------------------------------------------------------------- fit rules
R = lambda p: re.compile(p, re.I)
CHAIN = R(r"hartford ?health|hhc\b|starling|trinity health|saint francis|\bst\.? francis|mercy medical|baystate|"
          r"johnson memorial|connecticut children|uconn|university of connecticut|yale new haven|yale[- ]new|"
          r"yale medicine|mass general|brigham|beth israel|lahey|umass|prohealth|optum|nuvance|prospect medical|"
          r"bristol health|midstate|mount sinai rehab|cooley dickinson|noble hospital|holyoke medical|"
          r"wing memorial|health system|healthcare system|aspen dental|heartland dental|pacific dental|"
          r"western dental|bright now|great expressions|smile brands|dental care alliance|monarch dental|"
          r"affordable dentures|castle dental|concentra|minuteclinic|\bcvs\b|walgreens|walmart|quest diagnostics|"
          r"labcorp|fresenius|davita|american renal|athletico|select physical|physiotherapy associates|"
          r"citymd|gohealth|urgentmd|american family care|u\.?s\.? dermatology|affiliated dermatology|"
          r"visionworks|lenscrafters|pearle vision|america'?s best|planned parenthood|radnet|simonmed|"
          r"one medical|carbon health|atrius|kindercare|ymca|smilist|brightnow|dentalworks|"
          r"u\.?s\.? renal|dialysis clinic|pediatric medical group|connecticut orthopaedic|ct spine")
CHAIN_DOMAIN = R(r"hartfordhealthcare|trinityhealthofne|baystatehealth|starlingphysicians|echn\.org|prohealthmd|"
                 r"connecticutchildrens|mercycares|miracle-ear|ivyrehab|genesishcc|avada\.us|uconn\.edu|"
                 r"uchc\.edu|ynhh|yalemedicine|nuvance|optum|massgeneral|brighamandwomens|lahey|umassmemorial|"
                 r"concentra|minuteclinic|cvs\.com|aspendental|heartland|pacificdental|smilebrands|dentalcarealliance|"
                 r"quest ?diagnostics|labcorp|fmcna|davita|athletico|selectmedical|citymd|gohealth|visionworks|"
                 r"lenscrafters|pearlevision|planned ?parenthood|radnet|simonmed|bonsecours|steward|prospectmedical|"
                 r"mountsinai|hhchealth|bristolhealth|midstatemedical|johnsonmemorial|cooleydickinson|holyokemedical|"
                 r"noblehospital|wingmemorial")
HOSPITAL = R(r"\bhospital\b|\binpatient\b|emergency (room|department)|\bmedical center\b.*(hospital)|"
             r"behavioral health unit|\bER\b")
MENTAL = R(r"psych|counsel|mental health|behavioral|social work|addiction|substance|recovery|"
           r"psychotherap|autism|applied behavior|\baba\b|therapy associates of mind|family service|"
           r"\bdbt\b|emdr|neuropsych")
WELLNESS = R(r"massage|wellness|\bspa\b|reiki|yoga|acupunct|holistic|naturopath|aestheti|med ?spa|"
             r"weight ?loss|botox|cosmetic laser|skin care|lash|brow|tattoo|float|cryo|iv (therapy|lounge)")
HOMEHEALTH = R(r"home health|home care|hospice|visiting nurse|private duty|\bvna\b|in-home|nurse staffing")
BILLING = R(r"billing|mail order|medical supply|medical equipment|\bdme\b|pharmac|drug ?store|apothecary|"
            r"staffing|transcription|consulting|software|insurance|durable|ambulance|transport|courier")
LARGE_ORG = R(r"community health (center|services)|\bfqhc\b|health center inc|veterans|\bva medical|"
              r"department of|state of|town of|city of|university|college|campus health|school of|"
              r"public health|health district|visiting|housing authority|\bdcf\b|\bdph\b")
CHIRO = R(r"chiropract")
NOT_MED_CAT = R(r"nursing|assisted|veterin|child care|day care")


QUALIFIED = {"property_management", "law", "accounting_tax", "insurance", "fitness", "veterinary", "pet_care", "child_care"}
PRIORITY = {"child_care": 5, "fitness": 5, "veterinary": 5, "property_management": 4, "law": 3, "accounting_tax": 3,
            "insurance": 3, "pet_care": 3}
# corporate-run chains / large firms that buy cleaning centrally (owner-operated franchises are kept)
CHAIN_OTHER = R(r"kindercare|bright horizons|la petite|learning care group|childtime|tutor time|ymca|ywca|"
                r"boys (&|and) girls club|la fitness|life ?time fitness|equinox|24 hour fitness|banfield|\bvca\b|bluepearl|"
                r"medvet|thrive pet|petsmart|petco|h ?& ?r block|jackson hewitt|liberty tax|greystar|lincoln property|"
                r"\bcbre\b|\bjll\b|cushman|colliers|newmark|marcus (&|and) millichap|housing authority|hartford ?health|"
                r"trinity health|baystate|state of connecticut|commonwealth of")
HOLDING = R(r"realty trust|\bholdings?\b|\binvestments?\b|\bcapital\b|\bventures\b|\bfund\b|nominee|estate of|"
            r"family limited|\btrust\b")
FITNESS_DQ = R(r"yoga|pilates|barre|tai ?chi|qi ?gong|meditat|reiki|zumba|dance|ballet|studio|martial|karate|taekwondo|"
               r"tae ?kwon|jiu[ -]?jitsu|bjj|judo|kung ?fu|kick ?boxing|boxing|\bmma\b|krav|self[ -]?defen|personal train|"
               r"trainer|coach|boot ?camp|crossfit|cycl|\bspin|row(ing)?\b|stretch|cryo|float|sauna|wellness|golf|marina|"
               r"boat|yacht|bowl|lanes|skat|rink|swim|aquatic|pool|climb|boulder|trampoline|archery|shooting|gun club|"
               r"rifle|batting|tennis|pickleball|paintball|laser ?tag|mini ?golf|arcade|ninja|gymnastic|cheer|horse|"
               r"equestrian|riding|stable")


def fit_reason(r):
    ind, name, cat = r.get("industry", ""), str(r["name"]), str(r["category"])
    if ind not in QUALIFIED:
        return f"not_qualified_industry:{ind}"
    if CHAIN_OTHER.search(name) or CHAIN_OTHER.search(f'{r["website"]} {r["email"]}'):
        return "national_chain_or_corporate"
    if ind == "fitness" and FITNESS_DQ.search(f"{name} {cat}"):
        return "fitness_specialty_or_studio"
    if ind == "property_management" and HOLDING.search(name):
        return "holding_or_investment_entity"
    if not str(r["street"]).strip() and not str(r["phone"]).strip():
        return "no_address_or_phone"
    return ""


def tag_facility(r):
    ind = r.get("industry", "")
    pr = PRIORITY.get(ind, 2)
    multi = bool(re.search(r"\b(group|associates|partners|llp|agency|offices)\b", str(r["name"]), re.I))
    return ind, (min(5, pr + 1) if multi and ind in ("law", "accounting_tax", "insurance") else pr), ("multi" if multi else "")


# ----------------------------------------------------------------- parcel check
STREET_SUFFIXES = {"ST", "STREET", "RD", "ROAD", "AVE", "AV", "AVENUE", "DR", "DRIVE", "LN", "LANE", "CT", "COURT",
                   "CIR", "CIRCLE", "BLVD", "WAY", "PL", "PLACE", "TER", "TERRACE", "PKWY", "HWY", "TPKE", "TURNPIKE",
                   "SQ", "PLZ", "PLAZA", "EXT", "TRL", "N", "S", "E", "W", "NORTH", "SOUTH", "EAST", "WEST", "OLD",
                   "THE", "ROUTE", "RTE", "RT", "US", "STATE", "MT", "SAINT"}
SUITE_RE = re.compile(r"\b(?:suite|ste|unit|fl|floor|bldg|building|rm|room|plaza|ctr)\b|#", re.I)


def parse_address(street):
    s = str(street or "").upper()
    s = re.split(r"\b(SUITE|STE|UNIT|FL|FLOOR|BLDG|BUILDING|RM|ROOM|APT)\b|#|,", s)[0]
    m = re.match(r"\s*(\d+)[A-Z]?(?:\s*-\s*\d+[A-Z]?)?\s+(.*)", s)
    if not m:
        return "", ""
    words = [w for w in re.findall(r"[A-Z0-9]+", m.group(2)) if w not in STREET_SUFFIXES]
    if not words:
        words = re.findall(r"[A-Z0-9]+", m.group(2))[:1]
    return m.group(1), (max(words, key=len) if words else "").replace("'", "")


def classify_ct(t):
    t = (t or "").upper()
    if not t:
        return "UNKNOWN USE"
    if re.search(r"TOWN ?HOUSE|TOWN ?HOME|ROW ?HOUSE", t):
        return "RESIDENTIAL"
    if re.search(r"MIXED|MIX USE|RES/COM|COM/RES|STORE.*APT|APT.*STORE", t):
        return "MIXED-USE"
    if re.search(r"COMM|\bCOM\b|OFFICE|OFF\b|RETAIL|STORE|SHOP|MEDICAL|MED\b|BANK|REST|PROF|MALL|PLAZA|SERVICE|"
                 r"AUTO|GARAGE|WAREHOUSE|HOTEL|MOTEL|DAY ?CARE|NURSING|CLINIC", t):
        return "COMMERCIAL"
    if re.search(r"INDUST|MANUF|MFG|IND\b", t):
        return "INDUSTRIAL"
    if re.search(r"EXEMPT|CHURCH|RELIG|SCHOOL|MUNIC|TOWN|CITY|STATE|FEDERAL|CHARIT|INSTITUT|HOSP|LIBRARY|COLLEGE|"
                 r"NON.?PROFIT|PUBLIC", t):
        return "INSTITUTIONAL"
    if re.search(r"RES|SINGLE|ONE FAM|TWO FAM|THREE FAM|FAMILY|1 FAM|2 FAM|3 FAM|CONDO|DWELL|APART|APT|MOBILE|"
                 r"HOUSE|HOME", t):
        return "RESIDENTIAL"
    if re.search(r"VACANT|LAND|FOREST|FARM|AGRI|OPEN SPACE", t):
        return "OTHER (land/vacant)"
    return "UNKNOWN USE"


def classify_ma(code, desc=""):
    c = re.sub(r"\D", "", str(code or ""))
    if not c:
        return classify_ct(desc)
    return {"0": "MIXED-USE", "1": "RESIDENTIAL", "3": "COMMERCIAL", "4": "INDUSTRIAL", "9": "INSTITUTIONAL"}.get(
        c[0], "OTHER (land/vacant)")


KEEP_TYPES = {"COMMERCIAL", "MIXED-USE", "INSTITUTIONAL", "INDUSTRIAL"}


def combine(types):
    types = [t for t in types if t]
    if not types:
        return ""
    for pref in ("COMMERCIAL", "MIXED-USE", "INSTITUTIONAL", "INDUSTRIAL"):
        if pref in types:
            return pref
    return "RESIDENTIAL" if all(t == "RESIDENTIAL" for t in types) else types[0]


def get_json(url, params, tries=4):
    for a in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 ** a); continue
            if r.status_code != 200:
                return None
            return r.json()
        except Exception:
            time.sleep(2 ** a)
    return None


def download_ct_parcels():
    if CT_FILE.exists():
        return pd.read_csv(CT_FILE, dtype=str, encoding="utf-8-sig").fillna("")
    log("CT parcels: downloading Hartford County towns from data.ct.gov (once) ...")
    towns = ",".join(f"'{t}'" for t in CT_TOWNS_UP)
    cols = "address_number,street_name,location,property_city,property_zip,unit,state_use,state_use_description"
    rows, off = [], 0
    while True:
        j = get_json("https://data.ct.gov/resource/rny9-6ak2.json",
                     {"$select": cols, "$where": f"upper(property_city) in ({towns})",
                      "$order": "pid", "$limit": 50000, "$offset": off})
        if j is None:
            log("CT parcels: download failed; will rerun later (not cached)")
            return pd.DataFrame()
        rows.extend(j)
        log(f"   {len(rows):,} parcels")
        if len(j) < 50000:
            break
        off += 50000
    df = pd.DataFrame(rows).fillna("")
    tmp = CT_FILE.with_suffix(".tmp")
    df.to_csv(tmp, index=False, encoding="utf-8-sig")
    os.replace(tmp, CT_FILE)
    return df


def build_ct_index(df):
    idx = {}
    for p in df.to_dict("records"):
        num = re.sub(r"\D", "", str(p.get("address_number", "")).split(".")[0])
        if not num:
            continue
        p["_street"] = str(p.get("street_name", "") or p.get("location", "")).upper()
        p["_use"] = " | ".join(str(p.get(f, "")) for f in ("state_use", "state_use_description") if p.get(f))
        town = str(p.get("property_city", "")).upper().strip()
        z = zip5(str(p.get("property_zip", "")).split(".")[0])
        for k in {(num, town), (num, z)}:
            if k[1]:
                idx.setdefault(k, []).append(p)
    return idx


def ct_lookup(idx, street, city, z):
    num, core = parse_address(street)
    if not num or not core:
        return "", "", "unparseable"
    cands = idx.get((num, str(city).upper().strip()), []) + idx.get((num, z), [])
    seen, matches = set(), []
    for p in cands:
        if core in p["_street"] and id(p) not in seen:
            seen.add(id(p)); matches.append(p)
    if not matches:
        return "", "", "no_match"
    types = [classify_ct(p["_use"]) for p in matches[:25]]
    return combine(types), "; ".join(dict.fromkeys(p["_use"] for p in matches[:25] if p["_use"]))[:160], "matched"


MA_LAYER = ("https://services1.arcgis.com/hGdibHYSPO59RG1h/arcgis/rest/services/"
            "Massachusetts_Property_Tax_Parcels/FeatureServer/0/query")


def ma_lookup(args):
    """Spatial query (the attribute queries on this layer time out at ~55 s). A parcel only counts if
    its house number and street match the lead's address."""
    key, lat, lon = args
    street = key.split("|")[0]
    num, core = parse_address(street)
    if not num or not core:
        return key, "", "", "unparseable"
    if not lat or not lon:
        return key, "", "", "no_coords"
    j = get_json(MA_LAYER, {"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": "4326",
                            "spatialRel": "esriSpatialRelIntersects", "distance": 75, "units": "esriSRUnit_Meter",
                            "outFields": "USE_CODE,SITE_ADDR,ADDR_NUM,FULL_STR", "returnGeometry": "false",
                            "f": "json", "resultRecordCount": 60})
    if j is None or "error" in j:
        return key, "", "", "failed"
    hits = [f["attributes"] for f in j.get("features", [])
            if re.sub(r"\D", "", str(f["attributes"].get("ADDR_NUM") or "")) == num
            and core in str(f["attributes"].get("FULL_STR") or f["attributes"].get("SITE_ADDR") or "").upper()]
    if not hits:
        return key, "", "", "no_match"
    types = [classify_ma(a.get("USE_CODE")) for a in hits]
    return key, combine(types), "; ".join(dict.fromkeys(str(a.get("USE_CODE")) for a in hits))[:160], "matched"


GEO_CACHE = CACHE / "ma_geocode.csv"


def census_geocode(keys):
    """Free Census batch geocoder for MA addresses with no coordinates. Cached; failures not cached."""
    import io
    cache = {}
    if GEO_CACHE.exists():
        for r in pd.read_csv(GEO_CACHE, dtype=str, keep_default_na=False).itertuples():
            cache[r.key] = (r.lat, r.lon)
    todo = [k for k in keys if k not in cache]
    for i in range(0, len(todo), 1000):
        chunk = todo[i:i + 1000]
        buf = io.StringIO()
        for n, k in enumerate(chunk):
            st, city, z = k.split("|")
            st = re.split(r"\b(suite|ste|unit|fl|floor|bldg|building|rm|room|apt)\b|#|,", st, flags=re.I)[0].strip()
            buf.write(f'{n},"{st}","{city}",MA,{z}' + "\n")
        try:
            r = requests.post("https://geocoding.geo.census.gov/geocoder/locations/addressbatch",
                              files={"addressFile": ("a.csv", buf.getvalue())},
                              data={"benchmark": "Public_AR_Current"}, headers=UA, timeout=300)
            r.raise_for_status()
        except Exception as e:
            log(f"   census geocoder failed for a chunk ({type(e).__name__}); those stay un-geocoded")
            continue
        import csv as _csv
        for row in _csv.reader(io.StringIO(r.text)):
            if len(row) < 6:
                continue
            k = chunk[int(row[0])]
            if row[2] == "Match" and "," in row[5]:
                lon, lat = row[5].split(",")
                cache[k] = (lat, lon)
            else:
                cache[k] = ("", "")        # a definite no-match is cached
        pd.DataFrame([(k, *v) for k, v in cache.items()], columns=["key", "lat", "lon"]).to_csv(GEO_CACHE, index=False)
    return cache


def addr_key(street, z):
    s = re.sub(r"\b(suite|ste|unit|fl|floor|bldg|building|rm|room)\s*[\w-]+|#\s*[\w-]+", "", str(street).lower())
    return re.sub(r"[^a-z0-9]", "", s) + "|" + z


# ----------------------------------------------------------------- main
def main():
    log("Step 2 started")
    if not INP.exists():
        log("Missing data/01_raw_leads.csv - run 01_scrape_sources.py first"); sys.exit(1)
    df = pd.read_csv(INP, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    n_in = len(df)
    df["zip"] = df["zip"].map(zip5)
    log(f"input rows: {n_in}")
    removed = []

    def drop(mask, reason, label=None):
        nonlocal df
        if mask.any():
            r = df[mask].copy(); r["removed_reason"] = reason
            removed.append(r); df = df[~mask]

    # 1. county
    res = df.apply(county_of, axis=1, result_type="expand")
    df["county"], df["state"], df["county_basis"] = res[0], res[1], res[2]
    drop(df["county"] == "", "outside_county")
    # 2. fit
    df["_fit"] = df.apply(fit_reason, axis=1)
    for reason in df["_fit"].unique():
        if reason:
            drop(df["_fit"] == reason, reason)
    df = df.drop(columns=["_fit"])
    # 3. home-based
    df["_zip"] = df["zip"]
    df["_ak"] = [addr_key(s, z) for s, z in zip(df["street"], df["_zip"])]
    shared = df.groupby("_ak")["name"].transform(lambda s: s.map(lambda x: re.sub(r"[^a-z0-9]", "", x.lower())).nunique())
    df["shared_address"] = (shared >= 2) & (df["_ak"].str.split("|").str[0] != "")
    df["suite_in_address"] = df["street"].map(lambda s: bool(SUITE_RE.search(str(s))))
    df["property_type"], df["property_use"], df["lookup_status"] = "", "", ""

    ctdf = download_ct_parcels()
    if len(ctdf):
        idx = build_ct_index(ctdf)
        log(f"CT parcels indexed: {len(ctdf):,}")
        for i in df.index[df["state"] == "CT"]:
            t, u, s = ct_lookup(idx, df.at[i, "street"], df.at[i, "city"], df.at[i, "_zip"])
            df.at[i, "property_type"], df.at[i, "property_use"], df.at[i, "lookup_status"] = t, u, s
    else:
        df.loc[df["state"] == "CT", "lookup_status"] = "failed"

    ma = df[df["state"] == "MA"]
    coords = {}
    for s_, c_, z_, la, lo in zip(ma["street"], ma["city"], ma["_zip"], ma["lat"], ma["lon"]):
        k = f"{s_}|{c_}|{z_}"
        if la and lo and k not in coords:
            coords[k] = (la, lo)
    keys = sorted({f"{s_}|{c_}|{z_}" for s_, c_, z_ in zip(ma["street"], ma["city"], ma["_zip"])})
    need_geo = [k for k in keys if k not in coords]
    log(f"MA addresses: {len(keys)} ({len(keys)-len(need_geo)} with coordinates, {len(need_geo)} to geocode)")
    geo = census_geocode(need_geo)
    for k in need_geo:
        coords[k] = geo.get(k, ("", ""))
    prog = {}
    if MA_PROG.exists():
        for r in pd.read_csv(MA_PROG, dtype=str, keep_default_na=False).itertuples():
            prog[r.key] = (r.ptype, r.use, r.status)
    todo = [(k, *coords.get(k, ("", ""))) for k in keys if k not in prog]
    log(f"MA parcel lookups: {len(todo)} to query (8 workers)")
    save = lambda: pd.DataFrame([(a, *b) for a, b in prog.items()], columns=["key", "ptype", "use", "status"]).to_csv(MA_PROG, index=False)
    try:
        with ThreadPoolExecutor(8) as ex:
            for n, (k, t, u, s_) in enumerate(ex.map(ma_lookup, todo), 1):
                if s_ != "failed":                  # transient failures are not cached
                    prog[k] = (t, u, s_)
                if n % 200 == 0 or n == len(todo):
                    save(); log(f"   MA {n}/{len(todo)}")
    except KeyboardInterrupt:
        log("Ctrl+C: saving MA progress"); save()
    for i in df.index[df["state"] == "MA"]:
        k = f'{df.at[i, "street"]}|{df.at[i, "city"]}|{df.at[i, "_zip"]}'
        t, u, s = prog.get(k, ("", "", "failed"))
        df.at[i, "property_type"], df.at[i, "property_use"], df.at[i, "lookup_status"] = t, u, s

    office_like = df["suite_in_address"] | df["shared_address"]
    verdict = pd.Series("", index=df.index)
    verdict[df["property_type"].isin(KEEP_TYPES)] = "keep_non_residential_parcel"
    verdict[df["property_type"] == "RESIDENTIAL"] = "drop_residential_parcel"
    unm = verdict == ""
    verdict[unm & (df["lookup_status"] == "failed")] = "keep_lookup_failed"
    verdict[unm & (verdict == "") & office_like] = "keep_unmatched_office_like"
    verdict[verdict == ""] = "drop_unmatched_not_office_like"
    df["property_verdict"] = verdict
    drop(verdict == "drop_residential_parcel", "home_based_residential_parcel")
    drop(df["property_verdict"] == "drop_unmatched_not_office_like", "unmatched_address_not_office_like")

    # 4. tags
    tags = df.apply(tag_facility, axis=1, result_type="expand")
    df["facility_type"], df["priority"], df["multi_provider"] = tags[0], tags[1], tags[2]
    df = df.drop(columns=[c for c in df.columns if c.startswith("_")])
    df = df.sort_values(["priority", "name"], ascending=[False, True]).reset_index(drop=True)
    df.insert(0, "lead_id", [f"X{n:05d}" for n in range(1, len(df) + 1)])

    for path, frame in ((OUT, df), (REM, pd.concat(removed) if removed else pd.DataFrame())):
        tmp = path.with_suffix(".tmp")
        frame.to_csv(tmp, index=False, encoding="utf-8-sig")
        try:
            os.replace(tmp, path)
        except PermissionError:
            log(f"Close {path.name} in Excel and rerun"); sys.exit(1)
    rem = pd.concat(removed) if removed else pd.DataFrame({"removed_reason": []})
    log("---- SUMMARY ----")
    log(f"  input {n_in} -> kept {len(df)}, removed {len(rem)}")
    for k, v in rem["removed_reason"].value_counts().items():
        log(f"  removed {k:36s} {v:6d}")
    log(f"  kept by county: {df['county'].value_counts().to_dict()}")
    log(f"  kept by facility_type: {df['facility_type'].value_counts().to_dict()}")
    log(f"  kept by property_verdict: {df['property_verdict'].value_counts().to_dict()}")
    log(f"  lookup_status (kept): {df['lookup_status'].value_counts().to_dict()}")
    log(f"  fill phone {(df['phone']!='').mean()*100:.0f}% | website {(df['website']!='').mean()*100:.0f}% "
        f"| email {(df['email']!='').mean()*100:.0f}%  | time {time.time()-T0:.0f}s")


if __name__ == "__main__":
    main()
