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


def load_leads(cfg, here: Path):
    """All enabled lead lists in one frame, sorted by industry priority (config `industry_priority`), then the list's own
    `priority` (high first), then `tier` (1 first). Falls back to the single `input_csv` of older configs.
    A trial limit takes the same number of leads from every industry, so a 50-lead trial covers all of them."""
    lists = cfg.get("input_lists") or [dict(name="medical", path=cfg["input_csv"], medical=True)]
    frames = []
    for L in lists:
        if L.get("enabled", True) is False:
            continue
        d = pd.read_csv((here / L["path"]).resolve(), dtype=str, encoding="utf-8-sig").fillna("")
        d["industry_group"] = L.get("name", "list")
        if not L.get("medical") and "industry" in d.columns:
            d["facility_type"] = d["industry"]  # the industry name is this list's label
        frames.append(d)
    if not frames:
        raise SystemExit("No lead list is enabled.")
    d = pd.concat(frames, ignore_index=True).fillna("")
    for col in ("facility_type", "tier", "county", "street", "zip", "state", "city"):  # loader needs these
        if col not in d.columns:
            d[col] = ""
    d["zip"] = d["zip"].map(zip5)
    flt = cfg.get("lead_filter") or {}
    if flt.get("states"):
        d = d[d["state"].isin(flt["states"])]
    if flt.get("tiers"):
        d = d[d["tier"].isin([str(t) for t in flt["tiers"]])]
    order = {k: i for i, k in enumerate(cfg.get("industry_priority") or [])}
    def num(col, missing):  # a list may lack the column entirely
        return pd.to_numeric(d[col], errors="coerce").fillna(missing) if col in d.columns else missing
    d = d.assign(_rank=d["facility_type"].map(lambda x: order.get(x, len(order))),
                 _prio=num("priority", 0), _tier=num("tier", 9))
    key = ["_rank", "_prio", "_tier"]
    d = d.sort_values(key, ascending=[True, False, True], kind="stable")
    if flt.get("limit"):
        # round-robin: every industry gets its best lead before any industry gets a second one
        d = d.assign(_pos=d.groupby("facility_type", sort=False).cumcount())
        d = d.sort_values(["_pos"] + key, ascending=[True, True, False, True], kind="stable").head(int(flt["limit"]))
        d = d.sort_values(key, ascending=[True, False, True], kind="stable").drop(columns="_pos")
    return d.drop(columns=key).reset_index(drop=True)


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
                     r["facility_type"], r["tier"], json.dumps({k: v for k, v in r.items() if v}, ensure_ascii=False),
                     r.get("industry_group", "medical")))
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
    db.many("INSERT OR REPLACE INTO prospects VALUES(?,?,?,?,?,?,?,?,?,?,?)", prow)
    db.many("INSERT OR IGNORE INTO seeds(lead_id,attr,value,norm_value,origin,round,trust) VALUES(?,?,?,?,?,?,?)", srow)
    return counts, skipped
