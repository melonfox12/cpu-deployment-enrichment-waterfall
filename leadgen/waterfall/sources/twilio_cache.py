"""Source 14: attach line_type from the already-paid twilio_cache.csv (read-only, no lookups)."""
from .base import Source, store_findings


class TwilioCache(Source):
    name, kind, accepts = "twilio_cache", "bulk", ("phone",)

    def query(self, ctx, lead_id, seed):
        lt = ctx.line_types.get(seed["norm"])
        sid = ctx.source_ids[self.name]
        fid = ctx.http._log(sid, lead_id, f"local:twilio_cache:{seed['norm']}", "LOCAL", 200, "ok" if lt else "empty", "", 0)
        if not lt:
            return 0, fid
        n, _ = store_findings(ctx, lead_id, sid, fid, "local:twilio_cache.csv",
                              [dict(attr="phone", value=seed["norm"], context=f"line type {lt}", dom_path="twilio_cache")],
                              forced_strength=100)
        return n, fid
