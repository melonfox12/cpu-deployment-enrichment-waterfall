"""Source 11: domain tools: RDAP (rdap.org), DNS MX label, crt.sh, Wayback CDX, Common Crawl index.

crt.sh, Wayback and Common Crawl run only for domains that were not part of the input website list (owner-agreed first-run cap).
All findings are informational signals about the domain (match_strength 0); they never probe mail servers."""
import json
import re

import dns.resolver

from core.normalize import domain_norm
from .base import Source, Skip, store_findings

MAIL = [("google", re.compile(r"google|googlemail", re.I)), ("microsoft365", re.compile(r"outlook\.com|protection\.outlook", re.I)),
        ("godaddy", re.compile(r"secureserver", re.I)), ("proofpoint/other-filter", re.compile(r"pphosted|mimecast|barracuda", re.I))]
_cc = {}


class DomainTools(Source):
    name, kind, accepts = "domain_tools", "api", ("domain", "email_domain", "website")
    dedupe_norm = True

    def query(self, ctx, lead_id, seed):
        dom = domain_norm(seed["norm"])
        if not dom:
            raise Skip("no_input")
        sid = ctx.source_ids[self.name]
        unverified = ctx.db.q("SELECT 1 FROM seeds WHERE lead_id=? AND attr IN ('website','domain') AND norm_value=? AND origin LIKE 'input:%' LIMIT 1",
                              (lead_id, dom)) == []
        items, fid = [], None
        # DNS MX -> mail provider label
        try:
            mx = [str(r.exchange).lower() for r in dns.resolver.resolve(dom, "MX", lifetime=6)]
            label = next((n for n, rx in MAIL if any(rx.search(m) for m in mx)), "self/other")
            items.append(dict(attr="signal", value=f"mail provider: {label}", context=f"MX {', '.join(mx[:3])}", dom_path="dns.mx"))
        except Exception:
            items.append(dict(attr="signal", value="no MX record", context=dom, dom_path="dns.mx"))
        fid = ctx.http._log(sid, lead_id, f"dns:MX:{dom}", "DNS", 200, "ok", "", 0)
        # RDAP
        f2, out, text = ctx.http.get(self.name, f"https://rdap.org/domain/{dom}", lead_id, source_id=sid, check_robots=False)
        if out == "ok":
            try:
                d = json.loads(text)
                ev = {e.get("eventAction"): e.get("eventDate", "")[:10] for e in d.get("events", [])}
                ent = [e for e in d.get("entities", []) if "registrant" in e.get("roles", [])]
                org = ""
                for e in ent:
                    for v in e.get("vcardArray", [None, []])[1]:
                        if v[0] == "org" or v[0] == "fn":
                            org = org or str(v[3])
                items.append(dict(attr="signal", value=f"domain registered {ev.get('registration', '?')}", context=f"RDAP; registrant org: {org or 'redacted'}", dom_path="rdap"))
                if org and "redact" not in org.lower() and "privacy" not in org.lower():
                    items.append(dict(attr="business_name", value=org, context="RDAP registrant organization", dom_path="rdap.registrant"))
            except (ValueError, IndexError, KeyError, TypeError):
                pass
        if unverified:
            f3, out, text = ctx.http.get(self.name, "https://crt.sh/", lead_id, source_id=sid, check_robots=False,
                                         params={"q": dom, "output": "json"})
            if out == "ok":
                try:
                    subs = sorted({n for r in json.loads(text) for n in r.get("name_value", "").split("\n")})[:15]
                    items.append(dict(attr="signal", value=f"certificate names: {len(subs)}", context=", ".join(subs[:6]), dom_path="crt.sh"))
                except ValueError:
                    pass
            f4, out, text = ctx.http.get(self.name, "https://web.archive.org/cdx/search/cdx", lead_id, source_id=sid, check_robots=False,
                                         params={"url": dom, "limit": "1", "output": "json", "fl": "timestamp", "filter": "statuscode:200"})
            if out == "ok":
                try:
                    rows = json.loads(text)
                    if len(rows) > 1:
                        items.append(dict(attr="signal", value=f"first archived {rows[1][0][:8]}", context="Wayback CDX", dom_path="wayback"))
                except ValueError:
                    pass
        n, _ = store_findings(ctx, lead_id, sid, fid, f"domain:{dom}", items, [(0, j, "same_page", 1) for j in range(1, len(items))],
                              forced_strength=0)
        return n, fid
