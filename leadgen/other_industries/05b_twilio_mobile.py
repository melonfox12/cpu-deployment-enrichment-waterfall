"""
OTHER-INDUSTRIES COPY (generated from leadgen/05b_twilio_mobile.py): runs inside leadgen/other_industries/ on the non-medical
leads of the owner's existing list. Paths resolve to this folder. Free sources only.

Step 5b (PAID, approved by the owner for the first 1,000 lookups): Twilio Lookup v2 line-type check.

Run:  python 05b_twilio_mobile.py
Reads keys from the environment or leadgen/.env (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN); never prints them.
Reads / rewrites: data/05_with_phones.csv      Cache: data/raw_cache/twilio_cache.csv (one row per number)

Cost: line_type_intelligence only, about $0.008 per number (caller_name is NOT requested).
MAX_TOTAL_LOOKUPS caps the numbers ever paid for (cache size); cached numbers are never paid for twice and
transient failures are not cached. Stops after 10 consecutive failures, or at once on an auth/balance error.

Numbers are checked in this order (most likely to be a decision maker's mobile first):
  1. dm_phone (number next to the DM on the site, or the NPPES authorized official's phone)
  2. NPPES authorized-official phones, including ones equal to the main line (a solo owner's cell)
  3. other alternate numbers for the practice
  4. main lines, best leads first
Only Twilio type "mobile" counts as a mobile. Landline / VoIP / other results are dropped from the DM phone
fields (kept for audit in phone_line_types). main_phone (the practice line for receptionist calls) is kept.
"""
import os, re, sys, time
from datetime import datetime
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
DATA, CACHE, LOGS = BASE / "data", BASE / "data" / "raw_cache", BASE / "logs"
INP, FINAL, TCACHE = DATA / "05_with_phones.csv", DATA / "FINAL_hartford_hampden_medical_leads.csv", CACHE / "twilio_cache.csv"
LOG = LOGS / f"05b_twilio_{datetime.now():%Y%m%d_%H%M%S}.log"
MAX_TOTAL_LOOKUPS = 0   # free only: reuse the copied twilio_cache.csv, never pay for a new lookup
COST_EACH = 0.008
T0 = time.time()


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


def keys():
    sid, tok = os.environ.get("TWILIO_ACCOUNT_SID", ""), os.environ.get("TWILIO_AUTH_TOKEN", "")
    env = BASE / ".env"
    if (not sid or not tok) and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if k.strip() == "TWILIO_ACCOUNT_SID" and not sid:
                    sid = v
                if k.strip() == "TWILIO_AUTH_TOKEN" and not tok:
                    tok = v
    return sid, tok


def load_cache():
    if TCACHE.exists():
        c = pd.read_csv(TCACHE, dtype=str, keep_default_na=False)
        return {r.phone: {"type": r.line_type, "carrier": r.carrier, "checked": r.checked} for r in c.itertuples()}
    return {}


def save_cache(c):
    tmp = TCACHE.with_suffix(".tmp")
    pd.DataFrame([{"phone": k, "line_type": v["type"], "carrier": v["carrier"], "checked": v["checked"]} for k, v in c.items()]) \
        .to_csv(tmp, index=False, encoding="utf-8-sig")
    os.replace(tmp, TCACHE)


def main():
    log("Step 5b (Twilio line type) started")
    sid, tok = keys()
    df = pd.read_csv(INP, dtype=str, keep_default_na=False)
    # best leads first, using the current FINAL ordering when it exists
    if FINAL.exists():
        order = {lid: i for i, lid in enumerate(pd.read_csv(FINAL, dtype=str, keep_default_na=False)["lead_id"])}
        df["_o"] = df["lead_id"].map(lambda x: order.get(x, 10 ** 6))
    else:
        df["_o"] = range(len(df))
    d = df.sort_values("_o")
    queue = []
    for col in ("dm_phone", "auth_official_phone"):
        queue += [d10(x) for x in d[col]]
    for x in d["phone_candidates"]:
        queue += [d10(p) for p in str(x).split("|")]
    queue += [d10(x) for x in d["main_phone"]]
    queue = [p for p in dict.fromkeys(queue) if p]
    cache = load_cache()
    budget = MAX_TOTAL_LOOKUPS - len(cache)
    todo = [p for p in queue if p not in cache][:max(budget, 0)]
    log(f"unique numbers {len(queue)}; already checked {sum(p in cache for p in queue)}; "
        f"to check now {len(todo)} (cap {MAX_TOTAL_LOOKUPS} total, est. ${len(todo)*COST_EACH:.2f})")
    paid = 0
    if todo and not (sid and tok):
        log("Twilio keys missing: lookups skipped")
        todo = []
    if todo:
        from twilio.rest import Client
        from twilio.base.exceptions import TwilioRestException
        client = Client(sid, tok)
        fails = 0
        try:
            for i, p in enumerate(todo, 1):
                try:
                    r = client.lookups.v2.phone_numbers(f"+1{p}").fetch(fields="line_type_intelligence")
                    lti = r.line_type_intelligence or {}
                    t = (lti.get("type") or ("invalid" if r.valid is False else "unknown")).lower()
                    cache[p] = {"type": t, "carrier": lti.get("carrier_name") or "", "checked": datetime.now().isoformat(timespec="seconds")}
                    paid += 1
                    fails = 0
                except TwilioRestException as e:
                    if e.code in (20003, 20005, 20008) or e.status in (401, 403):
                        # seen on 2026-11-27 as a temporary refusal mid-run (same keys worked again later):
                        # back off and retry this number; stop only if it keeps happening
                        auth_fails = locals().get("auth_fails", 0) + 1
                        if auth_fails > 4:
                            log(f"STOPPED: Twilio kept refusing requests (code {e.code}) after 4 back-offs"); break
                        wait = [15, 45, 120, 300][auth_fails - 1]
                        log(f"   Twilio refused (code {e.code}); backing off {wait}s and retrying ({auth_fails}/4)")
                        time.sleep(wait)
                        try:
                            r = client.lookups.v2.phone_numbers(f"+1{p}").fetch(fields="line_type_intelligence")
                            lti = r.line_type_intelligence or {}
                            t = (lti.get("type") or ("invalid" if r.valid is False else "unknown")).lower()
                            cache[p] = {"type": t, "carrier": lti.get("carrier_name") or "",
                                        "checked": datetime.now().isoformat(timespec="seconds")}
                            paid += 1
                            auth_fails = 0
                        except Exception:
                            pass                      # not cached; picked up again on the next run
                        continue
                    if e.status == 404:
                        cache[p] = {"type": "invalid", "carrier": "", "checked": datetime.now().isoformat(timespec="seconds")}
                        continue
                    fails += 1
                    time.sleep(min(30, 2 ** fails))
                except Exception as e:
                    fails += 1
                    log(f"   lookup error ({type(e).__name__}); not cached")
                    time.sleep(min(30, 2 ** fails))
                if fails >= 10:
                    log("STOPPED: 10 consecutive failures"); break
                if i % 100 == 0:
                    save_cache(cache); log(f"   {i}/{len(todo)} checked")
        except KeyboardInterrupt:
            log("Ctrl+C: saving cache")
        save_cache(cache)

    # ---- apply results to every lead
    t = lambda p: cache.get(p, {}).get("type", "") if p else ""
    rows = []
    for l in df.drop(columns=["_o"]).to_dict("records"):
        main, dm, ao = d10(l["main_phone"]), d10(l["dm_phone"]), d10(l["auth_official_phone"])
        cands = [p for p in dict.fromkeys([dm, ao, main] + [d10(x) for x in str(l["phone_candidates"]).split("|")]) if p]
        l["main_phone_line_type"] = t(main)
        l["phone_line_types"] = " | ".join(f"{p}:{t(p) or 'unchecked'}" for p in cands)
        # DM mobile: the DM's own number if mobile; else the NPPES official's number (even if it is the main line)
        # when the DM *is* that official and Twilio says mobile
        mob, src = "", ""
        if dm and t(dm) == "mobile":
            mob, src = dm, l["dm_phone_source"]
        elif ao and t(ao) == "mobile" and l["dm_source"] == "NPPES authorized official":
            mob, src = ao, "NPPES authorized official phone" + (" (also the main line)" if ao == main else "")
        if mob:
            l["dm_phone"], l["dm_phone_source"], l["dm_phone_type"] = mob, src, "mobile"
        else:
            checked = dm and t(dm)
            l["dm_phone"], l["dm_phone_source"] = "", ""
            l["dm_phone_type"] = "" if not dm else (f"discarded:{t(dm)}" if checked else "unchecked")
        # every other Twilio-confirmed mobile for this practice that is NOT confirmed as the DM's own number
        # (e.g. a mobile main line, or an NPPES official's mobile when that official is not the named DM)
        l["unknown_mobile"] = " | ".join(p for p in cands if t(p) == "mobile" and p != mob)
        l.pop("other_mobile", None)
        rows.append(l)
    out = pd.DataFrame(rows)
    tmp = INP.with_suffix(".tmp")
    out.to_csv(tmp, index=False, encoding="utf-8-sig")
    try:
        os.replace(tmp, INP)
    except PermissionError:
        log("Close 05_with_phones.csv in Excel and rerun"); sys.exit(1)
    types = pd.Series([v["type"] for v in cache.values()]).value_counts().to_dict()
    log("---- SUMMARY (5b) ----")
    log(f"  paid lookups this run: {paid} (~${paid*COST_EACH:.2f}); total numbers checked ever: {len(cache)} of cap {MAX_TOTAL_LOOKUPS}")
    log(f"  line types of checked numbers: {types}")
    log(f"  leads with a DM mobile (Tier 1 candidates): {(out.dm_phone_type=='mobile').sum()}")
    log(f"  DM numbers discarded as not mobile: {out.dm_phone_type.str.startswith('discarded').sum()}; still unchecked: {(out.dm_phone_type=='unchecked').sum()}")
    log(f"  main lines that are mobile: {(out.main_phone_line_type=='mobile').sum()}; leads with an unknown_mobile (not confirmed as the DM's): {(out.unknown_mobile!='').sum()}")


if __name__ == "__main__":
    main()
