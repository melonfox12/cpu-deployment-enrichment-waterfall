"""Source 4: Overture Places, from the local DuckDB extracts (all categories). No network.

overture_all_bbox.json: name/addresses/phones/websites; overture_raw.json adds id, emails, lat/lon, confidence."""
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from core.normalize import business_norm, domain_norm, email_norm, phone10, street_core, zip5
from .base import Source, store_findings


def _j(s):
    try:
        v = json.loads(s) if isinstance(s, str) else (s or [])
        return v if isinstance(v, list) else []
    except ValueError:
        return []


@lru_cache(maxsize=None)
def index(raw: str):
    recs, by_phone, by_addr, by_dom, by_name = [], defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    seen = set()
    for fn in ("overture_raw.json", "overture_all_bbox.json"):
        for r in json.load(open(Path(raw) / fn, encoding="utf-8")):
            ad = (_j(r.get("addresses")) or [{}])[0]
            rec = dict(id=r.get("id", ""), name=r.get("name") or "", street=ad.get("freeform") or "", city=ad.get("locality") or "",
                       zip=zip5(ad.get("postcode")), region=ad.get("region") or "",
                       phones=[p for p in map(phone10, _j(r.get("phones"))) if p],
                       websites=[d for d in map(domain_norm, _j(r.get("websites"))) if d],
                       emails=[e for e in map(email_norm, _j(r.get("emails"))) if e], raw_sites=_j(r.get("websites")))
            key = (business_norm(rec["name"]), street_core(rec["street"]), rec["zip"])
            if key in seen:
                continue
            seen.add(key)
            i = len(recs)
            recs.append(rec)
            for p in rec["phones"]:
                by_phone[p].append(i)
            if rec["street"] and rec["zip"]:
                by_addr[(street_core(rec["street"]), rec["zip"])].append(i)
            for d in rec["websites"]:
                by_dom[d].append(i)
            for e in rec["emails"]:
                by_dom[e.split("@")[1]].append(i)
            by_name[(business_norm(rec["name"]), rec["city"].lower())].append(i)
    return recs, by_phone, by_addr, by_dom, by_name


class Overture(Source):
    name, kind = "overture", "bulk"
    accepts = ("phone", "business_name", "alias", "street", "domain", "email")

    def warm(self, ctx):
        index(str(ctx.raw_cache))

    def query(self, ctx, lead_id, seed):
        recs, by_phone, by_addr, by_dom, by_name = index(str(ctx.raw_cache))
        a, v = seed["attr"], seed["norm"]
        p = ctx.prospect(lead_id)
        if a == "phone":
            hit, why, st = by_phone.get(v, []), "phone", 100
        elif a == "street":
            hit, why, st = by_addr.get((v, p["zip"]), []), "street+zip", 80
        elif a == "domain":
            hit, why, st = by_dom.get(v, []), "website domain", 60
        elif a == "email":
            hit, why, st = [i for i in by_dom.get(v.split("@")[-1], []) if v in recs[i]["emails"]], "email", 60
        else:
            hit, why, st = by_name.get((v, p["city"].lower()), []), "name+town", 35
        sid = ctx.source_ids[self.name]
        fid = ctx.http._log(sid, lead_id, f"local:overture:{a}:{v[:40]}", "LOCAL", 200, "ok" if hit else "empty", "", 0)
        total = 0
        for i in hit[:5]:
            r = recs[i]
            items = [dict(attr="business_name", value=r["name"], context=f"Overture place matched by {why}", dom_path="name"),
                     dict(attr="address", value=f"{r['street']}, {r['city']} {r['zip']}", context="Overture address", dom_path="addresses")]
            items += [dict(attr="phone", value=x, context="Overture phone", dom_path="phones") for x in r["phones"]]
            items += [dict(attr="website", value=w, context="Overture website", dom_path="websites") for w in r["raw_sites"][:2]]
            items += [dict(attr="email", value=e, context="Overture email", dom_path="emails") for e in r["emails"]]
            links = [(0, j, "same_record", 1) for j in range(1, len(items))]
            n, _ = store_findings(ctx, lead_id, sid, fid, f"overture:{r['id'] or i}", items, links, forced_strength=st)
            total += n
        return total, fid
