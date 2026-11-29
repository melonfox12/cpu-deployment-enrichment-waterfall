"""SQLite schema and helpers for the waterfall evidence collector."""
import os
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS prospects(
  lead_id TEXT PRIMARY KEY, name TEXT, street TEXT, city TEXT, state TEXT, zip TEXT,
  county TEXT, facility_type TEXT, tier TEXT, input_json TEXT, industry_group TEXT);
CREATE TABLE IF NOT EXISTS seeds(
  seed_id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT, attr TEXT, value TEXT, norm_value TEXT,
  origin TEXT, round INTEGER, trust TEXT,
  UNIQUE(lead_id, attr, norm_value));
CREATE TABLE IF NOT EXISTS sources(
  source_id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, kind TEXT, base_url TEXT,
  needs_key INTEGER DEFAULT 0, enabled INTEGER DEFAULT 1, robots_checked_at TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS fetches(
  fetch_id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER, lead_id TEXT, request TEXT,
  method TEXT, http_status INTEGER, outcome TEXT, cache_key TEXT, fetched_at TEXT, ms INTEGER);
CREATE INDEX IF NOT EXISTS ix_fetch_req ON fetches(source_id, request);
CREATE TABLE IF NOT EXISTS findings(
  finding_id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT, source_id INTEGER, fetch_id INTEGER,
  url TEXT, attr TEXT, value TEXT, norm_value TEXT, context TEXT, dom_path TEXT,
  matched_seeds TEXT, match_strength INTEGER, block_bonus INTEGER DEFAULT 0, phone_hint TEXT, line_type TEXT, basis TEXT,
  extracted_at TEXT,
  UNIQUE(lead_id, source_id, url, attr, norm_value));
CREATE INDEX IF NOT EXISTS ix_find_lead ON findings(lead_id, attr);
CREATE TABLE IF NOT EXISTS links(
  link_id INTEGER PRIMARY KEY AUTOINCREMENT, finding_a INTEGER, finding_b INTEGER,
  relation TEXT, distance INTEGER, UNIQUE(finding_a, finding_b, relation));
CREATE TABLE IF NOT EXISTS page_seed_matches(
  fetch_id INTEGER, lead_id TEXT, seed_id INTEGER, seed_attr TEXT, seed_value TEXT, match_points INTEGER,
  PRIMARY KEY(fetch_id, seed_id));
CREATE TABLE IF NOT EXISTS dead_ends(
  host TEXT, reason TEXT, first_seen TEXT, count INTEGER DEFAULT 1, PRIMARY KEY(host, reason));
CREATE TABLE IF NOT EXISTS query_plan(
  lead_id TEXT, seed_id INTEGER, source_id INTEGER, status TEXT, skip_reason TEXT,
  fetch_id INTEGER, round INTEGER, PRIMARY KEY(lead_id, seed_id, source_id));

CREATE VIEW IF NOT EXISTS v_candidates AS
 SELECT lead_id, attr, norm_value,
        COUNT(DISTINCT source_id) AS n_sources, MAX(match_strength) AS max_strength,
        GROUP_CONCAT(DISTINCT source_id) AS source_ids
 FROM findings GROUP BY lead_id, attr, norm_value;
CREATE VIEW IF NOT EXISTS v_coverage AS
 SELECT source_id, attr, COUNT(DISTINCT lead_id) AS leads_with_finding FROM findings GROUP BY source_id, attr;
"""


class DB:
    """One shared connection guarded by a lock (SQLite is the bottleneck-free part of this tool)."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False, timeout=60)
        # WAL: far fewer fsyncs (one commit per row otherwise) and several shard processes can share the file.
        # Set WF_JOURNAL=DELETE if the folder is synced by OneDrive (the -wal/-shm side files misbehave there).
        self.conn.execute("PRAGMA busy_timeout=60000")
        default = "DELETE" if "onedrive" in str(path.resolve()).lower() else "WAL"  # auto-detected; WF_JOURNAL overrides
        self.conn.execute(f"PRAGMA journal_mode={os.environ.get('WF_JOURNAL', default)}")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.lock = threading.RLock()
        with self.lock:
            self.conn.executescript(SCHEMA)
            cols = [r[1] for r in self.conn.execute("PRAGMA table_info(prospects)")]
            if "industry_group" not in cols:  # database created before the multi-list change
                self.conn.execute("ALTER TABLE prospects ADD COLUMN industry_group TEXT")
            self.conn.commit()

    def exec(self, sql, args=()):
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur

    def many(self, sql, rows):
        with self.lock:
            self.conn.executemany(sql, rows)
            self.conn.commit()

    def q(self, sql, args=()):
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    def done_set(self, lead_id):
        """{(seed_id, source_id)} already finished for this lead (one query instead of one per seed x source)."""
        return {(a, b) for a, b in self.q("SELECT seed_id, source_id FROM query_plan WHERE lead_id=? AND status='done'",
                                          (lead_id,))}

    def source_id(self, name, kind="html", base_url="", needs_key=0, notes=""):
        with self.lock:
            self.conn.execute(
                "INSERT OR IGNORE INTO sources(name,kind,base_url,needs_key,notes) VALUES(?,?,?,?,?)",
                (name, kind, base_url, needs_key, notes))
            self.conn.commit()
            return self.conn.execute("SELECT source_id FROM sources WHERE name=?", (name,)).fetchone()[0]

    def dead_end(self, host, reason, now):
        with self.lock:
            self.conn.execute(
                "INSERT INTO dead_ends(host,reason,first_seen,count) VALUES(?,?,?,1) "
                "ON CONFLICT(host,reason) DO UPDATE SET count=count+1", (host, reason, now))
            self.conn.commit()
