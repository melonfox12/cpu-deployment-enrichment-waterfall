"""Source 6: CT Business Registry master (local cache of n7gp-d28j). CT leads only."""
from .base import Source, store_findings
from . import local_data


class CtRegistry(Source):
    name, kind, states = "ct_registry", "bulk", {"CT"}
    accepts = ("business_name", "alias", "street", "email", "email_domain", "ct_registry_id")

    def warm(self, ctx):
        local_data.registry(str(ctx.raw_cache))

    def query(self, ctx, lead_id, seed):
        d = local_data.registry(str(ctx.raw_cache))
        city, a, v = ctx.prospect(lead_id)["city"].lower().strip(), seed["attr"], seed["norm"]
        if a in ("business_name", "alias"):
            m, why, st = d[(d["nname"] == v) & (d["ncity"] == city)], "name+town", 35
        elif a == "street":
            m, why, st = d[(d["nstreet"] == v) & (d["ncity"] == city)], "street+town", 80
        elif a == "email":
            m, why, st = d[d["nemail"] == v], "email", 60
        elif a == "email_domain":
            m, why, st = d[d["ndom"] == v], "email domain", 60
        else:
            m, why, st = d[d["id"] == seed["value"]], "registry id", 100
        sid = ctx.source_ids[self.name]
        fid = ctx.http._log(sid, lead_id, f"local:ct_registry:{a}:{v[:40]}", "LOCAL", 200, "ok" if len(m) else "empty", "", 0)
        total = 0
        for _, r in m.head(5).iterrows():
            items = [dict(attr="ct_registry_id", value=r["id"], context=f"{r['name']} (matched by {why})", dom_path="id"),
                     dict(attr="business_name", value=r["name"], context=f"matched by {why}", dom_path="name"),
                     dict(attr="address", value=f"{r['billingstreet']}, {r['billingcity']}", context="registry address", dom_path="billing")]
            if r["nemail"]:
                items.append(dict(attr="email", value=r["nemail"], context="registered business email",
                                  dom_path="business_email_address"))
            links = [(i, j, "same_record", 1) for i in range(len(items)) for j in range(i + 1, len(items))]
            n, _ = store_findings(ctx, lead_id, sid, fid, f"ct_registry:{r['id']}", items, links, forced_strength=st)
            total += n
        return total, fid
