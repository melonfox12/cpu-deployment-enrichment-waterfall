"""Source 12: GDELT DOC 2.0 (1 request / 5 s), Greenhouse and Lever public job boards (only boards the practice site links to).

Evidence only: article titles and openings are stored as signals (strength 20 = name+state level; they do not tie a person
to the practice by themselves). Person-name queries are limited to the lead's own decision maker / authorized official."""
import json
import re

from core.normalize import domain_norm
from .base import Source, Skip, store_findings

GDELT = "https://api.gdeltproject.org/api/v2/doc/doc"
# Google News RSS is not used: robots.txt disallows /rss/search (recorded in dead_ends during the pilot).


class NewsJobs(Source):
    name, kind, accepts = "news_jobs", "api", ("business_name", "person_name", "domain")

    def query(self, ctx, lead_id, seed):
        p, sid, a = ctx.prospect(lead_id), ctx.source_ids[self.name], seed["attr"]
        items, fid = [], None
        if a == "domain":
            # Only job boards the practice's own site links to (ats_board findings). Board names are never guessed from
            # the domain: an unrelated company with the same slug would be recorded as evidence about this practice.
            boards = [r[0] for r in ctx.db.q("SELECT DISTINCT value FROM findings WHERE lead_id=? AND attr='ats_board'", (lead_id,))]
            if not boards:
                raise Skip("no_input")
            for board in boards[:3]:
                kind, _, label = board.partition(":")
                url = (f"https://boards-api.greenhouse.io/v1/boards/{label}/jobs" if kind == "greenhouse"
                       else f"https://api.lever.co/v0/postings/{label}?mode=json")
                fid, out, text = ctx.http.get(self.name, url, lead_id, source_id=sid, check_robots=False)
                if out == "transient_error":
                    raise Skip("transient_retry")
                if out == "ok":
                    try:
                        d = json.loads(text)
                        jobs = d.get("jobs", d) if isinstance(d, dict) else d
                        for j in (jobs or [])[:5]:
                            items.append(dict(attr="signal", value=f"opening ({kind}): {j.get('title') or j.get('text', '')}"[:120],
                                              context=f"{kind} job board linked from the practice site ({label})", dom_path=kind))
                    except ValueError:
                        pass
            st = 80
        else:
            if a == "person_name":
                origin = ctx.db.q("SELECT origin FROM seeds WHERE lead_id=? AND attr='person_name' AND norm_value=?", (lead_id, seed["norm"]))
                if not origin or not any(o[0] in ("input:dm", "input:auth_official") for o in origin):
                    raise Skip("cap")
                query = f'"{seed["value"]}" "{p["name"]}"'
            else:
                query = f'"{seed["value"]}" {p["city"]}'
            fid, out, text = ctx.http.get(self.name, GDELT, lead_id, source_id=sid, bad=lambda t: not t.lstrip().startswith(("{", "[")),
                                           params={"query": query, "mode": "artlist", "maxrecords": "5", "format": "json"})
            if out == "transient_error":
                raise Skip("transient_retry")
            if out == "ok":
                try:
                    for art in json.loads(text).get("articles", [])[:5]:
                        items.append(dict(attr="signal", value=f"news: {art.get('title', '')}"[:160], context=art.get("seendate", ""),
                                          dom_path="gdelt"))
                except ValueError:
                    pass
            st = 20
        if not items:
            return 0, fid
        n, _ = store_findings(ctx, lead_id, sid, fid, f"news_jobs:{a}:{seed['norm'][:30]}", items, forced_strength=st)
        return n, fid
