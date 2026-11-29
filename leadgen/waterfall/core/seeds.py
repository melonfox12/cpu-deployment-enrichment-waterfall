"""Round-0 seed loader: FINAL csv -> prospects + seeds. Read-only on the input file."""
import json
import re
from pathlib import Path

import pandas as pd

from .normalize import domain_norm, email_norm, norm_for, PERSONAL_DOMAINS, phone10, zip5

SPLIT = re.compile(r"\s*[|;]\s*")


def _split(v):
    return [x.strip() for x in SPLIT.split(str(v or "")) if x.strip()]


def _principal_names(v):
    out = []
    for part in _split(v):
        nm = re.split(r"\s*[\(\[:\-–]\s*", part)[0].strip()
        if 2 <= len(nm.split()) <= 4:
            out.append(nm)
    return out


def load_prospects(path: Path, flt=None):
    d = pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")
    d["zip"] = d["zip"].map(zip5)
    flt = flt or {}
    if flt.get("states"):
        d = d[d["state"].isin(flt["states"])]
    if flt.get("tiers"):
        d = d[d["tier"].isin([str(t) for t in flt["tiers"]])]
    if flt.get("limit"):
        d = d.groupby("state", group_keys=False).head(max(1, int(flt["limit"]) // 2)).head(int(flt["limit"]))
    return d


def seeds_for(row):
    """-> list of (attr, value, origin). Minimum input = name + city + state; everything else adds surface."""
    S = []

    def add(attr, v, origin):
        v = str(v or "").strip()
        if v:
            S.append((attr, v, origin))

    add("business_name", row["name"], "input:name")
    for a in _split(row.get("registry_name", "")) if "|" in row.get("registry_name", "") else [row.get("registry_name", "")]:
        add("alias", a, "input:registry_name")
    add("street", row["street"], "input:street")
    add("city", row["city"], "input:city")
    add("state", row["state"], "input:state")
    add("zip", row["zip"], "input:zip")
    for col in ("main_phone", "dm_phone", "unknown_mobile", "auth_official_phone"):
        add("phone", row.get(col, ""), f"input:{col}")
    for col in ("phone_candidates", "all_phones"):
        for p in _split(row.get(col, "")):
            add("phone", p.split(":")[-1] if ":" in p else p, f"input:{col}")
    for col in ("all_emails", "dm_email", "practice_email", "registry_email"):
        for e in _split(row.get(col, "")) or [row.get(col, "")]:
            add("email", e, f"input:{col}")
    for col in ("website", "practice_domain"):
        add("website" if col == "website" else "domain", row.get(col, ""), f"input:{col}")
    dm = f"{row.get('dm_first_name', '')} {row.get('dm_last_name', '')}".strip()
    add("person_name", dm, "input:dm")
    add("person_title", row.get("dm_title", ""), "input:dm_title")
    add("person_name", row.get("auth_official_name", ""), "input:auth_official")
    for col in ("clinical_contacts",):
        for n in _split(row.get(col, "")):
            add("person_name", re.split(r"\s*[\(\[]", n)[0], f"input:{col}")
    for n in _principal_names(row.get("registry_principals", "")):
        add("person_name", n, "input:registry_principals")
    add("npi", row.get("npi", ""), "input:npi")
    add("ct_registry_id", row.get("registry_business_id", ""), "input:registry_business_id")
    add("lat", row.get("lat", ""), "input:lat")
    add("lon", row.get("lon", ""), "input:lon")
    return S


def load_seeds(db, df, caps=None):
    """Insert prospects and round-0 seeds. Returns counts per attr and cap-skipped counts."""
    caps = caps or {}
    cap_map = {"phone": "phone", "email": "email", "domain": "domain", "person_name": "person_name",
               "business_name": "business_name", "alias": "business_name"}
    counts, skipped = {}, {}
    prow, srow = [], []
    for _, r in df.iterrows():
        prow.append((r["lead_id"], r["name"], r["street"], r["city"], r["state"], r["zip"], r["county"],
                     r["facility_type"], r["tier"], json.dumps({k: v for k, v in r.items() if v}, ensure_ascii=False)))
        used = {}
        seen = set()
        for attr, val, origin in seeds_for(r):
            nv = norm_for(attr, val) if attr not in ("lat", "lon", "npi", "ct_registry_id", "city", "state") \
                else str(val).strip().lower()
            if not nv or (attr, nv) in seen:
                continue
            if attr == "email":  # also seed the email's domain unless it is a free mail provider
                dom = domain_norm(nv)
                if dom and dom not in PERSONAL_DOMAINS and ("email_domain", dom) not in seen:
                    seen.add(("email_domain", dom))
                    srow.append((r["lead_id"], "email_domain", dom, dom, "input:email", 0, "input"))
                    counts["email_domain"] = counts.get("email_domain", 0) + 1
            if attr == "website":
                dom = domain_norm(nv)
                if dom and ("domain", dom) not in seen:
                    seen.add(("domain", dom))
                    srow.append((r["lead_id"], "domain", dom, dom, "input:website", 0, "input"))
                    counts["domain"] = counts.get("domain", 0) + 1
            seen.add((attr, nv))
            cap_key = cap_map.get(attr)
            if cap_key and caps.get(cap_key):
                used[cap_key] = used.get(cap_key, 0) + 1
                if used[cap_key] > caps[cap_key]:
                    skipped[attr] = skipped.get(attr, 0) + 1
                    continue
            srow.append((r["lead_id"], attr, str(val).strip(), nv, origin, 0, "input"))
            counts[attr] = counts.get(attr, 0) + 1
    db.many("INSERT OR REPLACE INTO prospects VALUES(?,?,?,?,?,?,?,?,?,?)", prow)
    db.many("INSERT OR IGNORE INTO seeds(lead_id,attr,value,norm_value,origin,round,trust) VALUES(?,?,?,?,?,?,?)", srow)
    return counts, skipped
