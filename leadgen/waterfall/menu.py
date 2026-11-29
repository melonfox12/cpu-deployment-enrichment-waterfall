"""Startup menu for run_parallel.py: asks for the run settings in the terminal (Linux, macOS, Windows; plain input(), so it
works over ssh and inside tmux). Nothing here runs a source; it only produces the settings for this run.

* Defaults come from config.yaml (and the machine's CPU count / RAM). config.yaml itself is never edited.
* The answers are written to data/run_config.yaml (used by this run) and data/last_settings.json (offered next time).
* No terminal attached (cron, nohup, systemd) or WF_NONINTERACTIVE=1: no questions; the last saved settings are used,
  or config.yaml as it is when there are none.
* WF_CONFIG=<file> skips the menu and uses that file exactly (used by the tests and for scripted runs).
"""
import copy
import json
import os
import shutil
import sys
import time
from pathlib import Path

import yaml

SOURCE_INFO = [  # key, what it does, time note shown in the menu
    ("website", "practice's own website (people, emails, phones)", ""),
    ("nppes", "NPPES registry (authorized official, NPI)", ""),
    ("cms_clinicians", "CMS Doctors & Clinicians", ""),
    ("overture", "Overture places (local file)", ""),
    ("osm", "OpenStreetMap (local file)", ""),
    ("ct_registry", "CT business registry (CT only)", ""),
    ("ct_principals", "CT registry principals (CT only)", ""),
    ("ct_licenses", "CT state licenses (CT only)", ""),
    ("parcels", "property owner / use code", ""),
    ("payer_fhir", "payer directories (Cigna, Optum, Humana)", "slow: ~1.5-2 h, runs beside the others"),
    ("domain_tools", "RDAP, DNS mail provider, crt.sh, Wayback", "slow: about {crt_h} h (crt.sh 5/min), runs beside the others"),
    ("news_jobs", "GDELT news + job boards", "SLOW: about {gdelt_h} h for this lead count (1 request / 5 s)"),
    ("email_patterns", "email format guesses (no network)", ""),
    ("twilio_cache", "line types from the cache (no network)", ""),
]


def machine():
    cpus = os.cpu_count() or 1
    ram_gb = None
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemTotal"):
                ram_gb = int(line.split()[1]) / 1024 / 1024
                break
    except OSError:
        pass
    if ram_gb is None and sys.platform == "win32":
        try:
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("pt", ctypes.c_ulonglong), ("pa", ctypes.c_ulonglong),
                            ("vt", ctypes.c_ulonglong), ("va", ctypes.c_ulonglong), ("ve", ctypes.c_ulonglong)]
            ms = MS()
            ms.l = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            ram_gb = ms.total / 1024 ** 3
        except Exception:
            pass
    return cpus, ram_gb


def suggest_processes(cpus, ram_gb):
    n = min(cpus, 8)
    if ram_gb:
        n = min(n, max(1, int(ram_gb // 2)))  # about 2 GB per shard (indexes + its share of Chromium tabs)
    return max(1, n)


def ask(prompt, default=""):
    try:
        v = input(f"{prompt} [{default}]: " if default != "" else f"{prompt}: ").strip()
    except EOFError:
        raise SystemExit("\nNo input available. Run it in a terminal, or set WF_NONINTERACTIVE=1 to use saved settings.")
    return v if v else str(default)


def ask_int(prompt, default, lo, hi):
    while True:
        v = ask(prompt, default)
        try:
            n = int(v)
            if lo <= n <= hi:
                return n
        except ValueError:
            pass
        print(f"  please enter a whole number from {lo} to {hi}")


def ask_yes(prompt, default=True):
    while True:
        v = ask(prompt + " (y/n)", "y" if default else "n").lower()
        if v in ("y", "yes"):
            return True
        if v in ("n", "no"):
            return False
        print("  please answer y or n")


def lead_count(cfg, here):
    try:
        sys.path.insert(0, str(here))
        from core.seeds import load_leads
        return len(load_leads(cfg, here))
    except Exception:
        return 0


def describe(cfg, n_leads):
    on = [k for k, v in cfg["sources"].items() if v]
    return [f"  processes (shards)        {cfg['processes']}",
            f"  worker threads per shard  {cfg['workers']} fast, {cfg['slow_workers']} slow",
            f"  Chromium tabs (total)     {cfg['browser_tabs']}",
            f"  rounds                    {cfg['rounds']}",
            f"  low priority              {'yes' if cfg.get('low_priority') else 'no'}",
            f"  leads                     {n_leads if n_leads else '?'}"
            f"  (states: {', '.join(cfg['lead_filter'].get('states') or []) or 'all'}, limit: {cfg['lead_filter'].get('limit') or 'none'})",
            f"  lead lists                {', '.join(L['name'] for L in cfg.get('input_lists') or [] if L.get('enabled', True)) or 'input_csv'}",
            f"  sources on                {len(on)} of {len(cfg['sources'])}"
            + ("" if cfg["sources"].get("news_jobs") else "   (GDELT news/jobs OFF)")]


def configure(base, here: Path):
    """-> (cfg_path, cfg). Writes data/run_config.yaml. Asks questions only when a terminal is attached."""
    data = here / "data"
    data.mkdir(exist_ok=True)
    last_file = data / "last_settings.json"
    cfg = copy.deepcopy(base)
    cfg.setdefault("processes", 4)
    cfg.setdefault("lead_filter", {})
    interactive = sys.stdin.isatty() and not os.environ.get("WF_NONINTERACTIVE")
    saved = {}
    if last_file.exists():
        try:
            saved = json.loads(last_file.read_text(encoding="utf-8"))
        except ValueError:
            saved = {}

    def apply(over):
        for k, v in over.items():
            if k == "sources":
                cfg["sources"].update(v)
            elif k == "lead_filter":
                cfg["lead_filter"].update(v)
            elif k == "lists_enabled":
                for L in cfg.get("input_lists") or []:
                    if L["name"] in v:
                        L["enabled"] = v[L["name"]]
            else:
                cfg[k] = v

    if not interactive:
        if saved:
            apply(saved)
            print("No terminal attached: using the settings saved from the last run.")
        else:
            print("No terminal attached: using config.yaml as it is.")
        return _write(cfg, data, last_file, save=False), cfg

    cpus, ram = machine()
    sug = suggest_processes(cpus, ram)
    print("\n=== Waterfall evidence collector: start-up settings ===")
    print(f"This machine: {cpus} CPUs" + (f", {ram:.1f} GB RAM" if ram else "") + f". Suggested processes: {sug}.")
    db = data / cfg.get("db_file", "waterfall.db")
    fresh = False
    if db.exists():
        n_done = 0
        try:
            import sqlite3
            c = sqlite3.connect(str(db))
            n_done = c.execute("SELECT COUNT(*) FROM query_plan WHERE status='done'").fetchone()[0]
            c.close()
        except Exception:
            pass
        print(f"\nAn earlier run exists ({n_done:,} finished queries in {db.name}).")
        fresh = not ask_yes("Resume it (keeps everything already done)?", True)
        if fresh:
            print("  The old database will be moved aside (not deleted); fetched web pages stay cached, so a fresh start is still quick.")
    if saved and ask_yes("\nReuse the settings from the last run?", True):
        apply(saved)
        print("\n".join(describe(cfg, lead_count(cfg, here))))
        if not ask_yes("\nStart with these settings?", True):
            saved = {}
            cfg = copy.deepcopy(base)
            cfg.setdefault("processes", 4)
            cfg.setdefault("lead_filter", {})
        else:
            return _finish(cfg, data, last_file, db, fresh, saved)
    print("\n-- Parallelism --")
    cfg["processes"] = ask_int("Parallel processes (shards, about one per CPU)", sug, 1, 16)
    cfg["workers"] = ask_int("Worker threads per process, fast lane", cfg["workers"], 1, 64)
    cfg["slow_workers"] = ask_int("Worker threads per process, slow lane (GDELT, payer, crt.sh)", cfg.get("slow_workers", 8), 1, 32)
    cfg["browser_tabs"] = ask_int("Chromium tabs in total for JavaScript sites (about 0.3 GB each)", cfg.get("browser_tabs", 12), 1, 48)
    cfg["rounds"] = ask_int("Rounds (each round also searches what the last one found)", cfg["rounds"], 1, 5)
    desktop = sys.platform != "linux"
    cfg["low_priority"] = ask_yes("Run at low priority so this computer stays responsive (and keep it awake)?" if desktop
                                  else "Run at low priority (nice 10)?", desktop)

    print("\n-- Which leads --")
    st = ask("States (CT, MA, or both)", ",".join(cfg["lead_filter"].get("states") or []) or "both").upper().replace(" ", "")
    cfg["lead_filter"]["states"] = [] if st in ("BOTH", "ALL", "") else [s for s in st.split(",") if s in ("CT", "MA")]
    for L in cfg.get("input_lists") or []:
        try:
            import pandas as pd
            n_rows = len(pd.read_csv((here / L["path"]).resolve(), usecols=[0], dtype=str, encoding="utf-8-sig"))
        except Exception:
            n_rows = 0
        L["enabled"] = ask_yes(f"Include the '{L['name']}' list ({n_rows:,} leads)?", L.get("enabled", True))
    if cfg.get("input_lists") and not any(L.get("enabled", True) for L in cfg["input_lists"]):
        raise SystemExit("No lead list selected. Nothing was started.")
    cfg["lead_filter"]["limit"] = ask_int("Only N leads, spread across industries (0 = all; a small number = trial run)",
                                          int(cfg["lead_filter"].get("limit") or 0), 0, 100000)
    n_leads = lead_count(cfg, here)
    full = copy.deepcopy(cfg)
    full["lead_filter"]["limit"] = 0
    try:
        sys.path.insert(0, str(here))
        from core.seeds import load_leads
        counts = load_leads(full, here)["facility_type"].value_counts(sort=False)
        order = list(dict.fromkeys(load_leads(full, here)["facility_type"]))
        print("\nEnrichment order (first to last): " + ", ".join(f"{k} {int(counts[k])}" for k in order))
        if not ask_yes("Keep this order?", True):
            want = [x.strip() for x in ask("Industries in the order you want, comma-separated (any you leave out go last)", ",".join(order)).split(",") if x.strip()]
            cfg["industry_priority"] = want + [k for k in order if k not in want]
            n_leads = lead_count(cfg, here)
    except Exception:
        pass
    gdelt_h = round(n_leads * 2.0 * 5 / 3600, 1) if n_leads else "?"   # about 2 GDELT queries per lead
    crt_h = round(n_leads * 0.22 * 12 / 3600, 1) if n_leads else "?"   # about 0.22 unverified domains per lead

    print("\n-- Sources --")
    while True:
        for i, (k, desc, note) in enumerate(SOURCE_INFO, 1):
            mark = "x" if cfg["sources"].get(k) else " "
            print(f"  {i:>2} [{mark}] {k:<15} {desc}" + (f"   <- {note.format(gdelt_h=gdelt_h, crt_h=crt_h)}" if note else ""))
        v = ask("Numbers to switch on/off (e.g. 12 or 10,11), Enter to continue", "")
        if not v:
            break
        for tok in v.replace(",", " ").split():
            if tok.isdigit() and 1 <= int(tok) <= len(SOURCE_INFO):
                k = SOURCE_INFO[int(tok) - 1][0]
                cfg["sources"][k] = not cfg["sources"].get(k)
            else:
                print(f"  ignored '{tok}'")
    if cfg["sources"].get("news_jobs"):
        print(f"\nGDELT news/jobs is ON: about {gdelt_h} hours for {n_leads or 'all'} leads (one request per 5 s in total, "
              "even with many processes). It runs beside the other sources, so the whole run takes about that long.")
        if ask_yes("Turn GDELT news/jobs off to finish much sooner?", False):
            cfg["sources"]["news_jobs"] = False

    print("\n-- Summary --")
    print("\n".join(describe(cfg, n_leads)))
    if not ask_yes("\nStart?", True):
        raise SystemExit("Cancelled. Nothing was started.")
    over = {k: cfg[k] for k in ("processes", "workers", "slow_workers", "browser_tabs", "rounds", "low_priority")}
    over["lead_filter"] = {"states": cfg["lead_filter"]["states"], "limit": cfg["lead_filter"]["limit"]}
    over["sources"] = dict(cfg["sources"])
    over["industry_priority"] = cfg.get("industry_priority", [])
    over["lists_enabled"] = {L["name"]: L.get("enabled", True) for L in cfg.get("input_lists") or []}
    return _finish(cfg, data, last_file, db, fresh, over)


def _finish(cfg, data, last_file, db, fresh, over):
    if fresh and db.exists():
        stamp = time.strftime("%Y%m%d_%H%M%S")
        for suf in ("", "-wal", "-shm"):
            f = Path(str(db) + suf)
            if f.exists():
                shutil.move(str(f), str(data / f"{db.stem}_before_{stamp}{db.suffix}{suf}"))
        print(f"Old database moved to data/{db.stem}_before_{stamp}{db.suffix}")
    last_file.write_text(json.dumps(over, indent=1), encoding="utf-8")
    return _write(cfg, data, last_file, save=False), cfg


def _write(cfg, data, last_file, save=False):
    p = data / "run_config.yaml"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    os.replace(tmp, p)
    return p
