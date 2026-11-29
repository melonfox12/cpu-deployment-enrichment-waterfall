"""Behavior tests on made-up data (127.0.0.1 test server, synthetic leads). Run: python tests/test_run.py"""
import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pandas as pd
import yaml

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from core.cache import Cache
from core.db import DB
from core.extract import score_page
from core.http import Http

RESULTS = []
STARTS = []


def check(c, msg):
    RESULTS.append(bool(c))
    print(("ok   " if c else "FAIL ") + msg)


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/robots.txt":
            self.send_response(404)
            self.end_headers()
            return
        STARTS.append(time.time())
        if self.path.startswith("/slow"):
            time.sleep(0.6)
        pages = {
            "/form": "<html><head><script src=\"x\"></script></head><body><div class=\"g-recaptcha\"></div>contact us</body></html>",
            "/challenge": "<html><head><title>Just a moment...</title></head><body>cf-browser-verification</body></html>",
        }
        body = pages.get(self.path.split("?")[0], "<html><body>page " + self.path + " " + "x" * 50 + "</body></html>")
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body.encode())


def test_http(tmp):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    host = "127.0.0.1:%d" % srv.server_port
    base = "http://" + host
    db = DB(tmp / "h.db")
    h = Http(db, Cache(tmp / "c"), 0.3, {})
    STARTS.clear()
    t0 = time.time()
    ts = [threading.Thread(target=lambda i=i: h.get("t", "%s/slow%d" % (base, i), "L%d" % i, source_id=1)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    el = time.time() - t0
    st = sorted(STARTS)
    gaps = [b - a for a, b in zip(st, st[1:])]
    check(el < 4 * 0.6, "slow requests overlap (%.1fs, serial would be 2.4s)" % el)
    check(gaps and min(gaps) >= 0.25, "request starts spaced by the host delay (min gap %.2fs)" % min(gaps))
    check(Http(db, Cache(tmp / "c2"), 0.3, {}, scale=4).crawl_delay("x") > 1.1, "delay scales with shard count")
    _, out, _ = h.get("t", base + "/form", "L", source_id=1)
    check(out == "ok" and not h.parked(host), "reCAPTCHA contact form is ok, host not parked")
    _, out, _ = h.get("t", base + "/challenge", "L", source_id=1)
    check(out == "challenge", "challenge page detected")
    check(Http(db, Cache(tmp / "c3"), 0.3, {}).parked(host), "challenged host is still parked after a restart")
    n0 = len(STARTS)
    h.get("t", base + "/slow0", "L", source_id=1)
    check(len(STARTS) == n0, "cache hit makes no request")
    srv.shutdown()
    db.conn.close()


def test_cache_race(tmp):
    c, errs = Cache(tmp / "race"), []
    k = c.key("s", "same")

    def w():
        try:
            for _ in range(30):
                c.put(k, "body" * 1000)
        except Exception as e:
            errs.append(e)
    ts = [threading.Thread(target=w) for _ in range(16)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    check(not errs and c.get(k) == "body" * 1000, "16 threads writing one cache key: no collision")


def test_scoring():
    seeds = [(1, "street", "12 main st"), (2, "phone", "8605550100")]
    s, hits, _ = score_page("Visit us at 12 Main Street, Suite 4. Call 860-555-0100", seeds)
    check(s == 180, "12 Main Street matches seed '12 main st' (+80) with phone (+100)")
    s, _, _ = score_page("We are at 112 Main Street", seeds[:1])
    check(s == -50, "112 Main Street does not match 12 main st")
    s, _, _ = score_page("ids 186055501009 and 18605550", [(2, "phone", "8605550100")])
    check(s == -50, "phone digits inside a longer number do not match")


def test_end_to_end(tmp):
    rows = []
    for i in range(12):
        ct = i % 2 == 1
        rows.append(dict(lead_id="T%03d" % i, name="Example Practice %d LLC" % i, street="%d Test Street" % (10 + i),
                         city="Hartford" if ct else "Springfield", state="CT" if ct else "MA", zip="06103" if ct else "01103",
                         county="X", facility_type="dental", tier="5", main_phone="860555%04d" % i,
                         dm_first_name="Jane" if i % 3 == 0 else "", dm_last_name="Testperson" if i % 3 == 0 else "",
                         practice_domain="examplepractice%d.test" % i if i % 3 == 0 else "", website=""))
    csv = tmp / "in.csv"
    pd.DataFrame(rows).to_csv(csv, index=False, encoding="utf-8-sig")
    c = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
    off = ("overture", "osm", "ct_registry", "ct_principals", "email_patterns", "twilio_cache")
    c.pop("input_lists", None)  # the test's own synthetic file only, never the real lead lists
    c.update(input_csv=str(csv), db_file="e2e_test.db", export_dir="e2e_exports", rounds=2, processes=2, low_priority=True,
             sources={k: k in off for k in c["sources"]})
    conf = tmp / "c.yaml"
    conf.write_text(yaml.safe_dump(c), encoding="utf-8")
    env = dict(os.environ, WF_CONFIG=str(conf))
    for f in (HERE / "data").glob("e2e_test.db*"):
        f.unlink()
    r = subprocess.run([sys.executable, str(HERE / "run_parallel.py")], cwd=str(HERE), env=env, capture_output=True, text=True, timeout=600)
    check(r.returncode == 0, "run_parallel.py with 2 shards exits 0 " + (r.stderr[-300:] if r.returncode else ""))
    db = DB(HERE / "data" / "e2e_test.db")
    check(db.q("SELECT COUNT(*) FROM prospects")[0][0] == 12, "both shards loaded all 12 leads between them")
    n = db.q("SELECT COUNT(DISTINCT lead_id) FROM query_plan")[0][0]
    check(n == 12, "query_plan covers every lead (%d/12)" % n)
    bad = db.q("SELECT COUNT(*) FROM query_plan WHERE status NOT IN ('done','skipped') OR (status='skipped' AND skip_reason IS NULL)")[0][0]
    check(bad == 0, "every plan row is done or skipped with a reason")
    exp = HERE / "data" / "e2e_exports"
    check((exp / "page_seed_matches.csv").exists() and (exp / "evidence_long.csv").exists(), "exports written, incl. page_seed_matches.csv")
    f1 = db.q("SELECT COUNT(*) FROM fetches")[0][0]
    db.conn.close()
    r = subprocess.run([sys.executable, str(HERE / "run_parallel.py")], cwd=str(HERE), env=env, capture_output=True, text=True, timeout=600)
    db = DB(HERE / "data" / "e2e_test.db")
    f2 = db.q("SELECT COUNT(*) FROM fetches")[0][0]
    check(r.returncode == 0 and f2 == f1, "rerun resumes without redoing finished queries (fetches %d -> %d)" % (f1, f2))
    db.conn.close()
    for f in (HERE / "data").glob("e2e_test.db*"):
        f.unlink()
    shutil.rmtree(exp, ignore_errors=True)


class StubHttp:
    """Canned responses: only http://www.examplepractice.test/ answers; everything else is a connection failure."""
    def __init__(self, db, pages):
        self.db, self.pages, self.asked = db, pages, []

    def parked(self, host):
        return False

    def get(self, source, url, lead_id="", params=None, source_id=0, **kw):
        self.asked.append(url)
        fid = self._log(source_id, lead_id, url, "GET", 200, "ok", "", 0)
        if url in self.pages:
            return fid, "ok", self.pages[url]
        return fid, "transient_error", ""

    def _log(self, source_id, lead_id, req, method, status, outcome, key, ms):
        return self.db.exec("INSERT INTO fetches(source_id,lead_id,request,method,http_status,outcome,cache_key,fetched_at,ms) "
                            "VALUES(?,?,?,?,?,?,?,?,?)", (source_id, lead_id, req, method, status, outcome, key, "now", ms)).lastrowid


def test_website_and_promote(tmp):
    from core.seeds import load_seeds
    from run_waterfall import promote, run_lead
    from sources.base import Ctx
    from sources.website import Website
    db = DB(tmp / "w.db")
    df = pd.DataFrame([dict(lead_id="W1", name="Example Practice", street="12 Main Street", city="Hartford", state="CT", zip="06103",
                            county="Hartford", facility_type="dental", tier="5", main_phone="8605550100", website="examplepractice.test")])
    load_seeds(db, df)
    home = ("<html><body><footer>Example Practice, 12 Main Street, Hartford, CT. Phone 860-555-0100</footer>"
            "<a href=\"/team\">Our Team</a><a href=\"https://boards.greenhouse.io/examplepractice\">Careers</a>"
            + "text " * 200 + "</body></html>")
    team = ("<html><body><div class=\"c\"><h3>Jane Testperson</h3><p>Office Manager</p><p>Cell 860-555-0142</p>"
            "<a href=\"mailto:jane@examplepractice.test\">mail</a></div><footer>12 Main Street, Hartford. 860-555-0100</footer>" + "text " * 200 + "</body></html>")
    pages = {"http://www.examplepractice.test/": home, "http://www.examplepractice.test/team": team}
    ctx = Ctx(db, StubHttp(db, pages), None, {}, {}, tmp)
    src = Website()
    ctx.source_ids["website"] = db.source_id("website")
    run_lead(ctx, [src], "W1", 1, "CT")
    check(ctx.http.asked[:4] == ["https://examplepractice.test/", "https://www.examplepractice.test/",
                                 "http://examplepractice.test/", "http://www.examplepractice.test/"],
          "home page tried on https/http and www/non-www until one answers")
    got = {(a, v) for a, v in db.q("SELECT attr, norm_value FROM findings WHERE lead_id='W1'")}
    check(("person_name", "jane testperson") in got and ("email", "jane@examplepractice.test") in got, "staff card found on the www/http site")
    check(("ats_board", "greenhouse:examplepractice") in got, "job board link on the practice site is detected")
    strength = db.q("SELECT match_strength, block_bonus FROM findings WHERE attr='person_name' AND lead_id='W1'")[0]
    check(strength[0] >= 100, "page that shows the lead's phone + street scores >= 100 (%s)" % (strength,))
    n_dup = db.q("SELECT COUNT(*) FROM query_plan WHERE skip_reason='duplicate_value'")[0][0]
    check(n_dup == 1, "website seed and domain seed with the same domain crawl once (%d duplicate marked)" % n_dup)
    spm = db.q("SELECT COUNT(*) FROM page_seed_matches WHERE lead_id='W1' AND match_points>0")[0][0]
    check(spm >= 2, "page_seed_matches rows written (%d)" % spm)
    from sources.job_boards import JobBoards
    jb = JobBoards()
    ctx.source_ids["job_boards"] = db.source_id("job_boards")
    pages["https://boards-api.greenhouse.io/v1/boards/examplepractice/jobs"] = '{"jobs": [{"title": "Front Desk Coordinator"}]}'
    run_lead(ctx, [jb], "W1", 1, "CT")
    sig = db.q("SELECT value FROM findings WHERE lead_id='W1' AND attr='signal' AND value LIKE 'opening%'")
    plans = db.q("SELECT status, COALESCE(skip_reason,'') FROM query_plan q JOIN sources s USING(source_id) WHERE s.name='job_boards'")
    check(len(sig) == 1 and sorted(plans) == [("done", ""), ("skipped", "duplicate_value")],
          "job board linked from the site is read once per lead (%d openings, plans %s)" % (len(sig), sorted(plans)))
    added = promote(ctx, ["W1"], 1, {"phone": 8, "email": 6, "domain": 4, "person_name": 12})
    seeds = {(a, v) for a, v in db.q("SELECT attr, norm_value FROM seeds WHERE lead_id='W1'")}
    check(("email_domain", "examplepractice.test") in seeds and ("person_name", "jane testperson") in seeds and added >= 2,
          "strong findings become round-2 seeds (person, email domain)")
    db.conn.close()


def test_menu(tmp):
    import builtins
    import json
    import menu
    base = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
    base["input_csv"] = str(tmp / "none.csv")
    answers = iter(["2", "8", "4", "6", "2", "n", "CT", "y", "y", "50", "12", "", "y"])
    real_input, real_stdin = builtins.input, sys.stdin

    class Tty:
        def isatty(self):
            return True
    builtins.input, sys.stdin = (lambda prompt="": next(answers)), Tty()
    try:
        path, cfg = menu.configure(base, tmp)
    finally:
        builtins.input, sys.stdin = real_input, real_stdin
    saved = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    check(saved["processes"] == 2 and saved["workers"] == 8 and saved["slow_workers"] == 4 and saved["browser_tabs"] == 6
          and saved["rounds"] == 2 and saved["low_priority"] is False, "menu answers become the run settings")
    check(saved["lead_filter"]["states"] == ["CT"] and saved["lead_filter"]["limit"] == 50, "menu: state and lead limit")
    check(saved["sources"]["job_boards"] is False and saved["sources"]["website"] is True, "menu: source 12 switched off, others untouched")
    check(yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))["sources"]["job_boards"] is True, "config.yaml itself is not edited")
    os.environ["WF_NONINTERACTIVE"] = "1"
    try:
        _, cfg2 = menu.configure(base, tmp)
    finally:
        del os.environ["WF_NONINTERACTIVE"]
    check(cfg2["processes"] == 2 and cfg2["sources"]["job_boards"] is False, "no terminal: last saved settings are reused")


def test_priority_and_lists(tmp):
    from core.seeds import load_leads, load_seeds
    from run_waterfall import run_lead
    from sources.base import Ctx
    from sources.nppes import Nppes
    def mk(prefix, kinds, col):
        rows = []
        for k, kind in enumerate(kinds):
            for i in range(3):
                rows.append({"lead_id": "%s%d%d" % (prefix, k, i), "name": "%s %s %d" % (prefix, kind, i), "street": "1 A St", "city": "Hartford",
                             "state": "CT", "zip": "06103", "county": "X", col: kind, "tier": str(5 - i), "priority": str(i)})
        return pd.DataFrame(rows)
    mk("M", ["dental", "laboratory"], "facility_type").assign(facility_type=lambda d: d["facility_type"]).to_csv(tmp / "m.csv", index=False, encoding="utf-8-sig")
    o = mk("O", ["law", "child_care"], "industry")
    o["facility_type"] = ""
    o.to_csv(tmp / "o.csv", index=False, encoding="utf-8-sig")
    cfg = {"input_lists": [{"name": "medical", "path": str(tmp / "m.csv"), "medical": True},
                           {"name": "other_industries", "path": str(tmp / "o.csv"), "medical": False}],
           "industry_priority": ["child_care", "dental", "law", "laboratory"], "lead_filter": {}}
    d = load_leads(cfg, tmp)
    check(list(dict.fromkeys(d["facility_type"])) == ["child_care", "dental", "law", "laboratory"], "leads sorted by industry priority across both lists")
    check(list(d[d["facility_type"] == "dental"]["lead_id"]) == ["M02", "M01", "M00"], "inside an industry: higher priority first")
    cfg["lead_filter"] = {"limit": 4}
    d = load_leads(cfg, tmp)
    check(len(d) == 4 and d["facility_type"].nunique() == 4, "trial limit takes one lead from each industry")
    cfg["lead_filter"] = {}
    cfg["input_lists"][1]["enabled"] = False
    check(set(load_leads(cfg, tmp)["industry_group"]) == {"medical"}, "a list can be switched off")
    db = DB(tmp / "p.db")
    cfg["input_lists"][1]["enabled"] = True
    d = load_leads(cfg, tmp)
    load_seeds(db, d)
    ctx = Ctx(db, None, None, {}, {}, tmp)
    src = Nppes()
    ctx.source_ids["nppes"] = db.source_id("nppes")
    run_lead(ctx, [src], "O00", 1, "CT", "other_industries")
    r = db.q("SELECT status, skip_reason FROM query_plan WHERE lead_id='O00'")
    check(r and all(x == ("skipped", "not_applicable_industry") for x in r), "NPPES/CMS/payer are skipped for non-medical leads")
    db.conn.close()


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t)
        test_scoring()
        test_cache_race(t)
        test_http(t)
        test_menu(t)
        test_priority_and_lists(t)
        test_website_and_promote(t)
        test_end_to_end(t)
    print("ALL OK" if all(RESULTS) else "FAILURES")
    sys.exit(0 if all(RESULTS) else 1)


main()
