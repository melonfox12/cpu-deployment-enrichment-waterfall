"""Source 12: Greenhouse and Lever public job boards, only for boards the practice's own website links to.

Runs after the website source in the same lane, so the job-board links that crawl found (ats_board findings) are there.
Board names are never guessed from the domain: an unrelated company with the same slug would be recorded as evidence
about this practice. Openings are stored as signals (hiring office staff is a buying signal)."""
import json

from .base import Source, Skip, store_findings


class JobBoards(Source):
    name, kind, accepts = "job_boards", "api", ("website", "domain", "email_domain")

    def query(self, ctx, lead_id, seed):
        sid = ctx.source_ids[self.name]
        # the boards belong to the lead, not to one domain seed: query them once per lead
        if ctx.db.q("SELECT 1 FROM query_plan WHERE lead_id=? AND source_id=? AND status='done' LIMIT 1", (lead_id, sid)):
            raise Skip("duplicate_value")
        boards = [r[0] for r in ctx.db.q("SELECT DISTINCT value FROM findings WHERE lead_id=? AND attr='ats_board'", (lead_id,))]
        if not boards:
            raise Skip("no_input")
        items, fid = [], None
        for board in boards[:3]:
            kind, _, label = board.partition(":")
            url = (f"https://boards-api.greenhouse.io/v1/boards/{label}/jobs" if kind == "greenhouse"
                   else f"https://api.lever.co/v0/postings/{label}?mode=json")
            fid, out, text = ctx.http.get(self.name, url, lead_id, source_id=sid, check_robots=False)
            if out == "transient_error":
                raise Skip("transient_retry")
            if out != "ok":
                continue
            try:
                d = json.loads(text)
            except ValueError:
                continue
            jobs = d.get("jobs", d) if isinstance(d, dict) else d
            for j in (jobs or [])[:5]:
                if isinstance(j, dict):
                    items.append(dict(attr="signal", value=f"opening ({kind}): {j.get('title') or j.get('text', '')}"[:120],
                                      context=f"{kind} job board linked from the practice site ({label})", dom_path=kind))
        if not items:
            return 0, fid
        n, _ = store_findings(ctx, lead_id, sid, fid, "job_boards:linked_from_site", items, forced_strength=80)
        return n, fid
