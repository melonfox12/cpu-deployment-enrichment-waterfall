"""Source 13: email pattern inference (no network except cached DNS MX labels). match_strength is 0 by design.

For each (person_name, domain) pair: if a personal email for this lead already shows a pattern, apply it first;
otherwise list first@, flast@, first.last@, firstl@ (first@ first for small practices). Never probes mail servers."""
import re

from core.normalize import PERSONAL_DOMAINS, domain_norm
from .base import Source, Skip, store_findings

ROLE = re.compile(r"^(info|office|admin|contact|frontdesk|reception|appointments?|billing|manager|hello|mail|support)$")


def candidates(first, last):
    f, l = first.lower(), last.lower()
    return {"first": f"{f}", "flast": f"{f[0]}{l}", "first.last": f"{f}.{l}", "firstl": f"{f}{l[0]}"}


def detect(local, first, last):
    for k, v in candidates(first, last).items():
        if local == v:
            return k
    return ""


class EmailPatterns(Source):
    name, kind = "email_patterns", "inference"
    accepts = ("person_name",)

    def query(self, ctx, lead_id, seed):
        parts = re.sub(r"[^a-z\s'-]", "", seed["norm"]).split()
        if len(parts) < 2 or len(parts[0]) < 2:
            raise Skip("no_input")
        first, last = parts[0], parts[-1]
        doms = [r[0] for r in ctx.db.q("SELECT DISTINCT norm_value FROM seeds WHERE lead_id=? AND attr IN ('domain','email_domain')",
                                       (lead_id,)) if r[0] and r[0] not in PERSONAL_DOMAINS]
        if not doms:
            raise Skip("no_input")
        # pattern evidence: any personal-looking email at the domain whose local part fits a known person of this lead
        names = [r[0].split() for r in ctx.db.q("SELECT DISTINCT norm_value FROM seeds WHERE lead_id=? AND attr='person_name'", (lead_id,))]
        seen_pat = {}
        for (e,) in ctx.db.q("SELECT DISTINCT norm_value FROM findings WHERE lead_id=? AND attr='email'", (lead_id,)):
            loc, _, dom = e.partition("@")
            if ROLE.match(loc):
                continue
            for n in names:
                if len(n) >= 2 and detect(loc, n[0], n[-1]):
                    seen_pat[dom] = detect(loc, n[0], n[-1])
        order = ["first", "flast", "first.last", "firstl"]
        sid = ctx.source_ids[self.name]
        fid = ctx.http._log(sid, lead_id, f"inference:email_pattern:{seed['norm']}", "LOCAL", 200, "ok", "", 0)
        cand, total = candidates(first, last), 0
        for dom in doms[:4]:
            pat = seen_pat.get(dom)
            ranks = ([pat] if pat else []) + [o for o in order if o != pat]
            items = []
            for k in ranks:
                basis = f"pattern '{pat}' seen at {dom}" if pat and k == pat else (
                    "no pattern seen; common format" if not pat else "alternate format")
                items.append(dict(attr="email", value=f"{cand[k]}@{dom}", context=f"{seed['value']} via {k}",
                                  dom_path="inference", basis=basis))
            n, _ = store_findings(ctx, lead_id, sid, fid, f"email_patterns:{dom}:{seed['norm']}", items, forced_strength=0)
            total += n
        return total, fid
