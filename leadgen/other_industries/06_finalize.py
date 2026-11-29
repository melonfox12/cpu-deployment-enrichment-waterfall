"""
OTHER-INDUSTRIES COPY (generated from leadgen/06_finalize.py): runs inside leadgen/other_industries/ on the non-medical
leads of the owner's existing list. Paths resolve to this folder. Free sources only.

Step 6: tiers, buyer score, compliance prep and export.

Run:  python 06_finalize.py
Reads:  data/05_with_phones.csv
Writes: data/FINAL_hartford_hampden_medical_leads.csv, data/dnc_scrub_upload.csv, data/enrichment_upload.csv

Tiers (built around calling the decision maker's mobile):
  1 named DM + verified mobile tied to them     2 named DM + scraped personal email
  3 named DM + pattern-matched email            4 named DM + guessed / role email only (or no email yet)
  5 no named DM
buyer_score (0-100, relative to this list; use for ordering only) follows the buyer_signal_scorer method:
  yes/no = 0/1; counts = log1p scaled to the list's 95th percentile; founded year fades 1 -> 0 over 6 years.
"""
import os, re, sys, time
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
DATA, LOGS = BASE / "data", BASE / "logs"
INP = DATA / "05_with_phones.csv"
FINAL, DNC, ENR = DATA / "FINAL_other_industries_all.csv", DATA / "dnc_scrub_upload.csv", DATA / "enrichment_upload.csv"
LOG = LOGS / f"06_finalize_{datetime.now():%Y%m%d_%H%M%S}.log"
T0 = time.time()


def log(m):
    line = f"[{time.time()-T0:6.0f}s] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


WEIGHTS = {  # signal: weight
    "newly_opened": 10, "moved_expanded": 9, "multiple_locations": 7, "providers": 7, "employees": 6, "hygiene_focus": 6,
    "staff": 5, "office_manager_named": 5, "recently_founded": 5, "hiring_office_staff": 4, "physical_space": 4,
    "hiring": 3, "remote_only": -10, "mobile": -8, "coworking": -6, "large_chain": -5, "home_based": -5, "own_cleaners": -4,
}
COUNTS = {"providers", "employees", "staff"}
REMOVED = DATA / "06_removed_chain_sites.csv"
# hospital systems / national chains, checked on the verified website DOMAIN only (Step 2 could not see sites found later)
CHAIN_DOMAIN = re.compile(r"(^|\.)(hartfordhealthcare|hartfordhealthcaremedicalgroup|trinityhealthofne|baystatehealth|starlingphysicians|"
                          r"echn|prohealthmd|connecticutchildrens|mercycares|miracle-ear|ivyrehab|genesishcc|avada|uchc|uconn|ynhh|"
                          r"yalemedicine|nuvance|optum|aspendental|heartlanddental|pacificdental|concentra|cvs|minuteclinic|"
                          r"questdiagnostics|labcorp|fmcna|davita|athletico|selectmedical|selectphysicaltherapy|citymd|gohealthuc|"
                          r"medexpress|visionworks|lenscrafters|pearlevision|plannedparenthood|radnet|simonmed|bristolhealth|"
                          r"midstatemedical|jmmc|holyokehealth|mountsinairehab|stfranciscare)\.(com|org|net|edu|us)$", re.I)


def num(s):
    return pd.to_numeric(s, errors="coerce")


def d10(s):
    d = re.sub(r"\D", "", str(s or ""))
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d if len(d) == 10 else ""


def main():
    log("Step 6 started")
    df = pd.read_csv(INP, dtype=str, keep_default_na=False)
    chain = df["practice_domain"].map(lambda d: bool(d) and bool(CHAIN_DOMAIN.search(d)))
    rem = df[chain].copy(); rem["removed_reason"] = "hospital_system_or_chain_website"
    rem.to_csv(REMOVED, index=False, encoding="utf-8-sig")
    df = df[~chain].reset_index(drop=True)
    log(f"removed {len(rem)} leads whose verified website is a hospital-system/chain domain -> {REMOVED.name}")
    n = len(df)
    # ---- tiers
    named = df["dm_first_name"] != ""
    conf = df["dm_email_confidence"]
    tier = pd.Series(5, index=df.index)
    tier[named] = 4
    tier[named & (conf == "pattern_matched")] = 3
    tier[named & conf.isin(["scraped", "registry_matched"])] = 2
    tier[named & (df["dm_phone_type"] == "mobile")] = 1
    df["tier"] = tier
    df["tier_label"] = df["tier"].map({1: "DM + verified mobile", 2: "DM + scraped/registry personal email", 3: "DM + pattern-matched email",
                                       4: "DM + guessed/role/no email", 5: "No named DM"})
    # ---- buyer score
    today = date.today()
    enum_recent = pd.to_datetime(df["enumeration_date"], errors="coerce").map(
        lambda d: int(pd.notna(d) and (today - d.date()).days <= 365))
    yr = num(df["sig_year_founded"])
    sig = pd.DataFrame(index=df.index)
    sig["newly_opened"] = ((num(df["sig_newly_opened"]).fillna(0) > 0) | (enum_recent > 0)).astype(float)
    sig["moved_expanded"] = (num(df["sig_moved_expanded"]).fillna(0) > 0).astype(float)
    sig["multiple_locations"] = (num(df["sig_multiple_locations"]).fillna(0) > 0).astype(float)
    sig["hygiene_focus"] = (num(df["sig_hygiene_focus"]).fillna(0) > 0).astype(float)
    sig["office_manager_named"] = (num(df["sig_office_manager_named"]).fillna(0) > 0).astype(float)
    sig["hiring_office_staff"] = (num(df["sig_hiring_office_staff"]).fillna(0) > 0).astype(float)
    sig["hiring"] = (num(df["sig_hiring"]).fillna(0) > 0).astype(float)
    sig["own_cleaners"] = (num(df["sig_own_cleaners"]).fillna(0) > 0).astype(float)
    sig["remote_only"] = (num(df["sig_remote_or_mobile"]).fillna(0) > 0).astype(float)
    sig["mobile"] = 0.0                      # same page signal as remote_only: counted once (as remote_only)
    sig["coworking"] = (num(df["sig_coworking"]).fillna(0) > 0).astype(float)
    sig["large_chain"] = 0.0                 # chains were removed in Step 2
    sig["home_based"] = 0.0                  # residential parcels were removed in Step 2
    sig["physical_space"] = (df["property_verdict"] == "keep_non_residential_parcel").astype(float)
    sig["recently_founded"] = ((yr - (today.year - 6)) / 6).clip(0, 1).fillna(0)
    for k, col in (("providers", "sig_providers_count"), ("staff", "sig_staff_count"), ("employees", "ex_Employees")):
        v = num(df[col]) if col in df else pd.Series(np.nan, index=df.index)
        v = v.fillna(0).clip(lower=0)
        p95 = np.percentile(v[v > 0], 95) if (v > 0).any() else 1
        sig[k] = (np.log1p(v) / np.log1p(max(p95, 1))).clip(0, 1)
    contrib = pd.DataFrame({k: sig[k] * w for k, w in WEIGHTS.items()})
    raw = contrib.sum(axis=1)
    rng = raw.max() - raw.min()
    df["buyer_score"] = ((raw - raw.min()) / rng * 100).round(1) if rng else 0.0
    df["top_signals"] = contrib.apply(lambda r: ", ".join(f"{k}({v:+.1f})" for k, v in r.abs().sort_values(ascending=False).head(3).items() if v > 0 and r[k] != 0), axis=1)
    df["dnc_status"] = "unscrubbed"
    df = df.sort_values(["tier", "buyer_score", "priority"], ascending=[True, False, False]).reset_index(drop=True)

    # ---- final phone dedup: Step 5 found new main phones after Step 1's dedup, so some practices now share one.
    # One phone = one call: keep the best row (best tier, then highest buyer_score) and drop the rest.
    # Blanks in the kept row are filled from a dropped row only when the names match.
    from rapidfuzz import fuzz
    key = df["main_phone"].map(d10)
    dup = (key != "") & key.duplicated(keep="first")
    keep_idx = {k: i for i, k in key[(key != "") & ~dup].items()}
    nn = lambda s: re.sub(r"[^a-z0-9 ]", "", str(s).lower())
    filled = 0
    df["merged_lead_ids"] = ""
    for i in df.index[dup]:
        j = keep_idx[key[i]]
        if fuzz.token_set_ratio(nn(df.at[j, "name"]), nn(df.at[i, "name"])) >= 85:
            for c in df.columns:
                if df.at[j, c] in ("", None) and df.at[i, c] not in ("", None):
                    df.at[j, c] = df.at[i, c]; filled += 1
        df.at[j, "merged_lead_ids"] = (str(df.at[j, "merged_lead_ids"]) + " " + df.at[i, "lead_id"]).strip() \
            if "merged_lead_ids" in df and df.at[j, "merged_lead_ids"] not in ("", None) else df.at[i, "lead_id"]
    dropped = df[dup].copy()
    dropped["removed_reason"] = "duplicate_main_phone"
    dropped["kept_lead_id"] = [df.at[keep_idx[key[i]], "lead_id"] for i in dropped.index]
    dropped.to_csv(DATA / "06_removed_dup_phones.csv", index=False, encoding="utf-8-sig")
    df = df[~dup].reset_index(drop=True)
    n = len(df)
    log(f"removed {len(dropped)} rows sharing a main phone with a better row ({filled} blank fields filled) -> 06_removed_dup_phones.csv")

    first = ["lead_id", "tier", "tier_label", "buyer_score", "top_signals", "name", "industry", "facility_type", "priority", "county", "street",
             "city", "state", "zip", "main_phone", "dm_first_name", "dm_last_name", "dm_title", "dm_source", "dm_confidence",
             "dm_email", "dm_email_confidence", "dm_email_alternates", "dm_phone", "unknown_mobile", "dm_phone_type",
             "dm_phone_source", "main_phone_line_type", "phone_line_types",
             "practice_email", "all_emails", "email_type", "website", "website_confidence", "practice_domain", "dnc_status"]
    first = [c for c in first if c in df.columns]
    df = df[first + [c for c in df.columns if c not in first]]
    # leads that include a record from the owner's earlier list (leadgen/existing/service_area_1_leads.csv)
    df.insert(df.columns.get_loc("tier_label") + 1, "from_existing_list",
              df["sources"].astype(str).str.contains("existing").map({True: "yes", False: "no"}))
    for path, frame in ((FINAL, df),):
        tmp = path.with_suffix(".tmp")
        frame.to_csv(tmp, index=False, encoding="utf-8-sig")
        try:
            os.replace(tmp, path)
        except PermissionError:
            log(f"Close {path.name} in Excel and rerun"); sys.exit(1)
    # ---- one file per industry
    for ind, g in df.groupby("industry"):
        p = DATA / f"FINAL_{ind}_leads.csv"
        g.to_csv(p.with_suffix(".tmp"), index=False, encoding="utf-8-sig")
        os.replace(p.with_suffix(".tmp"), p)
    log(f"  industry files: {df['industry'].value_counts().to_dict()}")
    # ---- compliance + enrichment exports
    unk = df["unknown_mobile"].str.split(r"\s*\|\s*").explode().map(d10) if "unknown_mobile" in df else pd.Series(dtype=str)
    phones = pd.unique(pd.concat([df["main_phone"].map(d10), df["dm_phone"].map(d10), unk]).replace("", np.nan).dropna())
    pd.DataFrame({"phone": phones}).to_csv(DNC, index=False, encoding="utf-8-sig")
    e = df[df["tier"].isin([2, 3, 4])]
    enr = pd.DataFrame({"first_name": e["dm_first_name"], "last_name": e["dm_last_name"], "title": e["dm_title"],
                        "email": e["dm_email"], "email_confidence": e["dm_email_confidence"],
                        "email_alternates": e["dm_email_alternates"], "company": e["name"], "domain": e["practice_domain"],
                        "city": e["city"], "state": e["state"], "main_phone": e["main_phone"], "lead_id": e["lead_id"]})
    enr.to_csv(ENR, index=False, encoding="utf-8-sig")

    log("---- FINAL SUMMARY ----")
    log(f"  leads {n}")
    log(f"  by tier: {df['tier'].value_counts().sort_index().to_dict()}")
    log(f"  DM email confidence (named DMs): {df.loc[df.dm_first_name != '', 'dm_email_confidence'].replace('', 'none').value_counts().to_dict()}")
    pc = lambda m: f"{m.mean()*100:.1f}%"
    log(f"  coverage: website {pc(df.website != '')} | named DM {pc(df.dm_first_name != '')} | DM+scraped email "
        f"{pc((df.dm_first_name != '') & (df.dm_email_confidence == 'scraped'))} | any scraped email {pc(df.all_emails != '')} "
        f"| main phone {pc(df.main_phone != '')} | DM direct phone {pc(df.dm_phone != '')}")
    log(f"  buyer_score: median {df.buyer_score.median():.0f}, top-decile cutoff {df.buyer_score.quantile(.9):.0f}")
    log(f"  files: {FINAL.name} ({len(df)} rows), {DNC.name} ({len(phones)} phones), {ENR.name} ({len(enr)} rows)")


if __name__ == "__main__":
    main()
