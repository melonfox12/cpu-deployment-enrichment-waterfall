"""Source 7: CT Registry Principals (names + designation only, joined on business_id). CT only.
Evidence, not decision makers by themselves (CLAUDE.md 2.3)."""
from .base import Source, store_findings
from . import local_data


class CtPrincipals(Source):
    name, kind, states, accepts = "ct_principals", "bulk", {"CT"}, ("ct_registry_id",)

    def warm(self, ctx):
        local_data.principals(str(ctx.raw_cache))

    def query(self, ctx, lead_id, seed):
        d = local_data.principals(str(ctx.raw_cache))
        m = d[d["business_id"] == seed["value"]]
        sid = ctx.source_ids[self.name]
        fid = ctx.http._log(sid, lead_id, f"local:ct_principals:{seed['value']}", "LOCAL", 200, "ok" if len(m) else "empty", "", 0)
        total = 0
        for _, r in m.head(15).iterrows():
            nm = f"{r['firstname']} {r['lastname']}".strip()
            if len(nm.split()) < 2:
                continue
            items = [dict(attr="person_name", value=nm, context=f"principal of CT business {seed['value']} ({r['type']})",
                          dom_path="principal"),
                     dict(attr="person_title", value=r["designation"] or r["type"] or "principal", context=nm,
                          dom_path="designation")]
            n, _ = store_findings(ctx, lead_id, sid, fid, f"ct_principals:{seed['value']}", items, [(0, 1, "same_record", 1)],
                                  forced_strength=100)
            total += n
        return total, fid
