"""Source plugin base class and shared storing helpers.

A source declares `name`, `kind`, `accepts` (seed attrs it can be queried with) and implements
query(ctx, lead_id, seed) -> number of findings stored (or raises Skip(reason)).
`ctx` carries db, http, browser, cfg, twilio line types, and helpers. Sources never pick winners.
"""
import json
import re
from datetime import datetime

from core.extract import extract_page, score_page
from core.normalize import domain_norm, norm_for, phone10


class Skip(Exception):
    def __init__(self, reason):
        self.reason = reason


class Source:
    name = "base"
    kind = "html"
    base_url = ""
    needs_key = 0
    accepts = ()
    states = None  # e.g. {"CT"} to limit to a state
    medical_only = False  # True: only meaningful for medical/dental practices (health registries, payer directories)
    dedupe_norm = False  # True: seeds of different attrs with the same normalized value (website/domain) run once per lead

    def warm(self, ctx):
        """Optional: build big local indexes once, before the worker threads start."""

    def applicable(self, prospect_state):
        return self.states is None or prospect_state in self.states

    def query(self, ctx, lead_id, seed):  # pragma: no cover
        raise NotImplementedError


class Ctx:
    def __init__(self, db, http, browser, cfg, line_types, raw_cache):
        self.db, self.http, self.browser, self.cfg = db, http, browser, cfg
        self.line_types, self.raw_cache = line_types, raw_cache
        self.source_ids = {}
        self._seeds = {}

    def now(self):
        return now()

    def seeds(self, lead_id, refresh=False):
        if refresh or lead_id not in self._seeds:
            self._seeds[lead_id] = [(r[0], r[1], r[2]) for r in
                                    self.db.q("SELECT seed_id,attr,norm_value FROM seeds WHERE lead_id=?", (lead_id,))]
        return self._seeds[lead_id]

    def scoring_seeds(self, lead_id):
        """Seeds that may add points to a page. A domain that is only a linked-weak candidate must not vouch for
        itself (the page would score +60 just because we are reading that very domain)."""
        weak = {r[0] for r in self.db.q("SELECT seed_id FROM seeds WHERE lead_id=? AND trust='linked-weak'", (lead_id,))}
        return [x for x in self.seeds(lead_id) if x[0] not in weak]

    def seed_value(self, lead_id, attr):
        return next((v for _, a, v in self.seeds(lead_id) if a == attr), "")

    def prospect(self, lead_id):
        r = self.db.q("SELECT name,street,city,state,zip FROM prospects WHERE lead_id=?", (lead_id,))[0]
        return dict(zip(("name", "street", "city", "state", "zip"), r))


def now():
    return datetime.now().isoformat(timespec="seconds")


def store_findings(ctx, lead_id, source_id, fetch_id, url, items, links=(), strength=0, matches=(),
                   forced_strength=None, basis=""):
    """Insert items as findings; item strength = page score, +20 when its card text holds a matched seed.
    Returns the count of new findings and the list of (attr, norm, strength) for round seeding."""
    ids, new, out = {}, 0, []
    sv = {i: v for i, _, v in ctx.seeds(lead_id)}
    for seed_id, attr, pts in matches:
        ctx.db.exec("INSERT OR IGNORE INTO page_seed_matches VALUES(?,?,?,?,?,?)",
                    (fetch_id, lead_id, seed_id, attr, sv.get(seed_id, attr), pts))
    matched_names = ",".join(sorted({a for _, a, p in matches if p > 0}))
    for idx, it in enumerate(items):
        nv = norm_for(it["attr"], it["value"]) or str(it["value"]).strip().lower()
        if not nv:
            continue
        st = forced_strength if forced_strength is not None else strength
        ctxt = it.get("context", "")
        bonus = 0
        if forced_strength is None and it.get("container") and any(
                (a == "phone" and v in re.sub(r"\D", "", ctxt)) or (a in ("email",) and v in ctxt.lower())
                for _, a, v in ctx.seeds(lead_id)):
            bonus = 20  # same card/block as one of the lead's own phones or emails
        st += bonus
        ltype = ctx.line_types.get(nv, "unverified") if it["attr"] == "phone" else ""
        cur = ctx.db.exec(
            "INSERT OR IGNORE INTO findings(lead_id,source_id,fetch_id,url,attr,value,norm_value,context,dom_path,"
            "matched_seeds,match_strength,block_bonus,phone_hint,line_type,basis,extracted_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (lead_id, source_id, fetch_id, url, it["attr"], str(it["value"]), nv, ctxt[:240], it.get("dom_path", ""),
             matched_names, st, bonus, it.get("phone_hint", ""), ltype, it.get("basis", basis), now()))
        fid = cur.lastrowid if cur.rowcount else ctx.db.q(
            "SELECT finding_id FROM findings WHERE lead_id=? AND source_id=? AND url=? AND attr=? AND norm_value=?",
            (lead_id, source_id, url, it["attr"], nv))[0][0]
        ids[idx] = fid
        new += cur.rowcount
        out.append((it["attr"], nv, st))
    rows = [(ids[a], ids[b], rel, d) for a, b, rel, d in links if a in ids and b in ids]
    if rows:
        ctx.db.many("INSERT OR IGNORE INTO links(finding_a,finding_b,relation,distance) VALUES(?,?,?,?)", rows)
    return new, out


def page_findings(ctx, lead_id, source_id, fetch_id, url, html):
    """Extract a page, score it against the lead's seeds, store everything (weak ones included)."""
    page = extract_page(html, url)
    seeds = ctx.scoring_seeds(lead_id)
    p = ctx.prospect(lead_id)
    seeds = seeds + [(0, "city", p["city"].lower()), (0, "state", p["state"].lower())]
    strength, hits, rejected = score_page(page["text"], seeds, domain_norm(url))
    if rejected:
        return 0, [], strength
    if not hits:
        hits = [(0, "none", -50)]  # recorded so the page's -50 is explained by a row, not hidden in the sum
    new, out = store_findings(ctx, lead_id, source_id, fetch_id, url, page["items"], page["links"], strength, hits)
    return new, out, strength
