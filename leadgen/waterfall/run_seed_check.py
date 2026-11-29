"""Phase 2: load seeds from the FINAL csv into a scratch DB and print counts per attr only."""
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from core.db import DB
from core.seeds import load_prospects, load_seeds


def main():
    cfg = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
    df = load_prospects((HERE / cfg["input_csv"]).resolve(), cfg.get("lead_filter"))
    db = DB(HERE / "data" / "seedcheck.db")
    db.exec("DELETE FROM seeds")
    counts, skipped = load_seeds(db, df, cfg["caps_per_lead_per_round"])
    print(f"leads loaded: {len(df)}")
    for a, n in sorted(counts.items(), key=lambda x: -x[1]):
        print(f"  seeds {a}: {n}")
    print("  skipped by cap:", skipped or "none")
    per = db.q("SELECT COUNT(DISTINCT lead_id) FROM seeds WHERE attr='phone'")[0][0]
    print(f"  leads with >=1 phone seed: {per}; with person_name: "
          f"{db.q(chr(83)+'ELECT COUNT(DISTINCT lead_id) FROM seeds WHERE attr=?', ('person_name',))[0][0]}")


main()
