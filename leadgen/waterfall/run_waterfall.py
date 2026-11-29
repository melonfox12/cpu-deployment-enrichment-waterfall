"""Waterfall evidence collector. Run: python run_waterfall.py   (settings in config.yaml, resumes from waterfall.db)

seed (round 0) -> rounds 1..N: every applicable source x every seed value -> exports. Collects evidence only.

Parallelism (see DEPLOY.md):
  * one process: `workers` threads walk the leads (fast lane); sources listed in `slow_sources` (strict per-host
    limits: GDELT, crt.sh, Wayback, payer directories) run in a second lane at the same time, so they never hold up
    the fast sources.
  * several processes: `python run_parallel.py` starts N copies of this file with WF_SHARD=i/N. Each copy takes the
    leads whose crc32(lead_id) % N == i. All copies share one SQLite file (WAL) and one response cache, and every
    per-host delay is multiplied by N, so the combined request rate to any host stays within the configured limit.
"""
import os
import signal
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sources as source_registry
from core.browser import Renderer
from core.cache import Cache
from core.db import DB
from core.http import Http
from core.normalize import domain_norm, PERSONAL_DOMAINS
from core.seeds import load_leads, load_seeds
from sources.base import Ctx, Skip

STRONG, WEAK = 80, 35
PROMOTE = {"phone", "email", "person_name", "npi"}
CAPPED = {"phone": "phone", "email": "email", "domain": "domain", "person_name": "person_name"}
STOP = {"flag": False}
LOG = None
LOG_LOCK = threading.Lock()


def log(m):
    line = f"[{time.strftime('%H:%M:%S')}] {m}"
    with LOG_LOCK:
        LOG.write(line + "\n")
        LOG.flush()


def shard_spec():
    i, _, n = os.environ.get("WF_SHARD", "0/1").partition("/")
    i, n = int(i or 0), int(n or 1)
    if not 0 <= i < n:
        raise SystemExit(f"bad WF_SHARD={os.environ.get('WF_SHARD')!r}; expected i/n with 0 <= i < n")
    return i, n


def load_line_types(path):
    p = Path(path)
    if not p.exists():
        return {}
    d = pd.read_csv(p, dtype=str, encoding="utf-8-sig").fillna("")
    pc = next((c for c in d.columns if "phone" in c.lower() or "number" in c.lower()), d.columns[0])
    tc = next((c for c in d.columns if "type" in c.lower()), d.columns[-1])
    from core.normalize import phone10
    return {phone10(a): b for a, b in zip(d[pc], d[tc]) if phone10(a)}


def plan(ctx, lead_id, seed_id, sid, status, reason, fid, rnd):
    ctx.db.exec("INSERT OR REPLACE INTO query_plan VALUES(?,?,?,?,?,?,?)", (lead_id, seed_id, sid, status, reason, fid, rnd))


def run_lead(ctx, srcs, lead_id, rnd, state, group="medical"):
    """Every applicable source x every seed value of one lead. One bad seed never stops the run."""
    done = ctx.db.done_set(lead_id)
    handled = {}  # (source, normalized value) -> fetch_id, for sources that treat website/domain/email_domain alike
    for src in srcs:
        if STOP["flag"]:
            return
        sid = ctx.source_ids[src.name]
        seeds = ctx.db.q("SELECT seed_id,attr,value,norm_value FROM seeds WHERE lead_id=? AND attr IN (%s)" %
                         ",".join("?" * len(src.accepts)), (lead_id, *src.accepts))
        for seed_id, attr, value, norm in seeds:
            if (seed_id, sid) in done:
                continue
            if not src.applicable(state):
                plan(ctx, lead_id, seed_id, sid, "skipped", "not_applicable_state", None, rnd)
                continue
            if src.medical_only and group != "medical":
                plan(ctx, lead_id, seed_id, sid, "skipped", "not_applicable_industry", None, rnd)
                continue
            key = (src.name, norm)
            if src.dedupe_norm and key in handled:
                plan(ctx, lead_id, seed_id, sid, "done", "duplicate_value", handled[key], rnd)
                continue
            try:
                n, fid = src.query(ctx, lead_id, dict(id=seed_id, attr=attr, value=value, norm=norm))
                plan(ctx, lead_id, seed_id, sid, "done", None, fid, rnd)
                if src.dedupe_norm:
                    handled[key] = fid
            except Skip as s:
                plan(ctx, lead_id, seed_id, sid, "skipped", s.reason, None, rnd)
            except Exception as e:
                log(f"  ERROR {src.name} {lead_id}: {type(e).__name__}: {str(e)[:80]}")
                plan(ctx, lead_id, seed_id, sid, "skipped", "transient_retry", None, rnd)


def run_lane(ctx, srcs, leads, rnd, workers, label, every, events, wait_for_fast=False):
    """Rolling pool over all leads (no batch barrier: a slow lead no longer idles the other workers).
    events[lead_id] is set when the fast lane has finished that lead; the slow lane waits for it, because some slow
    sources read what the fast ones found (news_jobs uses the job-board links the website crawl saw)."""
    if not srcs or not leads:
        return
    t0, finished = time.time(), 0

    def task(lid, st, grp):
        if wait_for_fast:
            while not events[lid].wait(1.0):
                if STOP["flag"]:
                    return
        run_lead(ctx, srcs, lid, rnd, st, grp)
        if not wait_for_fast:
            events[lid].set()

    with ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(task, lid, st, grp) for lid, st, grp in leads]  # submitted in priority order
        for f in as_completed(futs):
            try:
                f.result()
            except Exception as e:  # run_lead already isolates seeds; this is a last resort
                log(f"  ERROR lane {label}: {type(e).__name__}: {str(e)[:80]}")
            finished += 1
            if finished % every == 0 or finished == len(leads):
                el = time.time() - t0
                eta = el / finished * (len(leads) - finished) / 60
                log(f"  round {rnd} [{label}]: {finished}/{len(leads)} leads, {el / 60:.1f} min, ~{eta:.0f} min left")


def promote(ctx, lead_ids, rnd, caps):
    """Findings become next-round seeds. Strong (>= 80): phone, email, person_name, npi, and the domain of any
    website/email/domain finding (linked-strong). 35-79: only domain candidates (linked-weak; the crawl must verify
    them on its own). Per-lead caps from config apply, best-scored findings first."""
    added = 0
    for lead_id in lead_ids:
        rows = ctx.db.q("SELECT f.attr,f.value,f.norm_value,MAX(f.match_strength),s.name FROM findings f "
                        "JOIN sources s USING(source_id) WHERE f.lead_id=? AND f.match_strength>=? "
                        "AND f.attr IN ('phone','email','person_name','npi','domain','website') "
                        "GROUP BY f.attr,f.norm_value ORDER BY MAX(f.match_strength) DESC", (lead_id, WEAK))
        have = {}
        for a, c in ctx.db.q("SELECT attr, COUNT(*) FROM seeds WHERE lead_id=? GROUP BY attr", (lead_id,)):
            have[a] = c
        cand = []  # (attr, value, norm, strength, source)
        for attr, value, nv, st, src in rows:
            if not nv or src == "email_patterns":
                continue
            if attr in ("website", "domain"):
                dom = domain_norm(nv)
                if dom and dom not in PERSONAL_DOMAINS:
                    cand.append(("domain", dom, dom, st, src))
            else:
                if attr == "email":
                    dom = domain_norm(nv)
                    if dom and dom not in PERSONAL_DOMAINS:
                        cand.append(("email_domain", dom, dom, st, src))
                if st >= STRONG:
                    cand.append((attr, value, nv, st, src))
        for attr, value, nv, st, src in cand:
            cap = caps.get(CAPPED.get(attr, ""), 0)
            if cap and have.get(attr, 0) >= cap:
                continue
            cur = ctx.db.exec("INSERT OR IGNORE INTO seeds(lead_id,attr,value,norm_value,origin,round,trust) "
                              "VALUES(?,?,?,?,?,?,?)",
                              (lead_id, attr, value, nv, src, rnd, "linked-strong" if st >= STRONG else "linked-weak"))
            if cur.rowcount:
                have[attr] = have.get(attr, 0) + 1
                added += 1
        ctx._seeds.pop(lead_id, None)
    return added


def main():
    global LOG
    shard, nshards = shard_spec()
    cfg = yaml.safe_load(Path(os.environ.get("WF_CONFIG", HERE / "config.yaml")).read_text(encoding="utf-8"))
    (HERE / "logs").mkdir(exist_ok=True)
    tag = f"_shard{shard}of{nshards}" if nshards > 1 else ""
    LOG = open(HERE / "logs" / f"run_{datetime.now():%Y%m%d_%H%M%S}{tag}.log", "a", encoding="utf-8")
    t0 = time.time()
    db = DB(HERE / "data" / cfg.get("db_file", "waterfall.db"))
    cache = Cache(HERE / "cache")
    delays = cfg["rate_limits_seconds_per_host"]
    http = Http(db, cache, delays.get("default", 1.0), delays, scale=nshards,
                max_concurrent=cfg.get("max_concurrent_per_host", 4))
    raw = (HERE / cfg["raw_cache_dir"]).resolve()
    line_types = load_line_types(raw / "twilio_cache.csv")
    df = load_leads(cfg, HERE)
    if nshards > 1:
        df = df[[zlib.crc32(str(l).encode()) % nshards == shard for l in df["lead_id"]]]
    counts, skipped = load_seeds(db, df, cfg["caps_per_lead_per_round"])
    log(f"shard {shard + 1}/{nshards}: loaded {len(df)} leads; seeds {sum(counts.values())}; capped {skipped}")
    srcs, problems = source_registry.load(cfg["sources"])
    for p in problems:
        log(f"source not loaded: {p}")
    slow_names = set(cfg.get("slow_sources", []))
    fast = [s for s in srcs if s.name not in slow_names]
    slow = [s for s in srcs if s.name in slow_names]
    tabs = max(2, -(-int(cfg.get("browser_tabs", 12)) // nshards))  # this process's share of the Chromium tabs
    browser = Renderer(tabs) if any(s.name == "website" for s in srcs) else None
    if browser is not None and not browser.available:
        log(f"WARNING: Playwright/Chromium unavailable ({type(browser._err).__name__}); JavaScript sites will not be rendered")
    ctx = Ctx(db, http, browser, cfg, line_types, raw)
    for s in srcs:
        ctx.source_ids[s.name] = db.source_id(s.name, s.kind, s.base_url, s.needs_key)
    for s in srcs:
        s.warm(ctx)  # build the local Overture/OSM/CT indexes once, before any worker thread starts
    stop = lambda *_: STOP.update(flag=True)  # Ctrl+C / kill: finish current items, then save and exit
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    leads = [(r["lead_id"], r["state"], r.get("industry_group", "medical")) for _, r in df.iterrows()]
    mix = df["facility_type"].value_counts().reindex(list(dict.fromkeys(df["facility_type"]))).to_dict()
    log("priority order (first to last): " + ", ".join(f"{k} {v}" for k, v in mix.items()))
    every = max(1, cfg["batch_size"])
    try:
        for rnd in range(1, cfg["rounds"] + 1):
            log(f"=== round {rnd} ===")
            events = {lid: threading.Event() for lid, _, _ in leads}
            if not fast:
                for e in events.values():
                    e.set()
            lanes = [threading.Thread(target=run_lane, args=(ctx, fast, leads, rnd, cfg["workers"], "fast", every, events)),
                     threading.Thread(target=run_lane, args=(ctx, slow, leads, rnd, cfg.get("slow_workers", 8), "slow", every,
                                                             events, True))]
            for t in lanes:
                t.start()
            for t in lanes:
                t.join()
            if STOP["flag"]:
                raise KeyboardInterrupt
            added = promote(ctx, [l[0] for l in leads], rnd, cfg["caps_per_lead_per_round"])
            log(f"round {rnd}: {added} new linked seeds")
            if not added:
                break
    except KeyboardInterrupt:
        log("interrupted; progress is saved, rerun to resume")
    finally:
        if browser:
            browser.close()
    summary = ""
    if not os.environ.get("WF_NO_EXPORT"):
        from exports import export_all
        summary = export_all(db, HERE / "data" / cfg.get("export_dir", "exports"))
    print(f"shard {shard + 1}/{nshards} done in {time.time() - t0:.0f}s\n" + summary)
    log(f"finished in {time.time() - t0:.0f}s\n" + summary)


if __name__ == "__main__":
    if os.environ.get("WF_CHILD"):
        main()
    else:  # started by hand: go through the start-up menu / launcher so every entry point behaves the same
        import run_parallel
        run_parallel.main()
