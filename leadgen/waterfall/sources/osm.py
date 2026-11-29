"""Source 5: OpenStreetMap healthcare features, from the cached Overpass extract (no network).
Nominatim address checks are not built yet (would need 1 req/s + cache)."""
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from core.normalize import business_norm, domain_norm, email_norm, phone10, street_core, zip5
from .base import Source, store_findings


@lru_cache(maxsize=None)
def index(raw: str):
    recs, by_phone, by_addr, by_dom, by_name = [], defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    for e in json.load(open(Path(raw) / "osm_raw.json", encoding="utf-8")):
        t = e.get("tags", {})
        street = f"{t.get('addr:housenumber', '')} {t.get('addr:street', '')}".strip()
        rec = dict(id=f"{e.get('type')}/{e.get('id')}", name=t.get("name", ""), street=street, city=t.get("addr:city", ""),
                   zip=zip5(t.get("addr:postcode")), phone=phone10(t.get("phone") or t.get("contact:phone") or ""),
                   web=t.get("website") or t.get("contact:website") or "", email=email_norm(t.get("email") or t.get("contact:email") or ""))
        i = len(recs)
        recs.append(rec)
        if rec["phone"]:
            by_phone[rec["phone"]].append(i)
        if street and rec["zip"]:
            by_addr[(street_core(street), rec["zip"])].append(i)
        if rec["web"]:
            by_dom[domain_norm(rec["web"])].append(i)
        by_name[(business_norm(rec["name"]), rec["city"].lower())].append(i)
    return recs, by_phone, by_addr, by_dom, by_name


class Osm(Source):
    name, kind = "osm", "bulk"
    accepts = ("phone", "business_name", "alias", "street", "domain")

    def warm(self, ctx):
        index(str(ctx.raw_cache))

    def query(self, ctx, lead_id, seed):
        recs, by_phone, by_addr, by_dom, by_name = index(str(ctx.raw_cache))
        a, v, p = seed["attr"], seed["norm"], ctx.prospect(lead_id)
        table = {"phone": (by_phone.get(v, []), "phone", 100), "street": (by_addr.get((v, p["zip"]), []), "street+zip", 80),
                 "domain": (by_dom.get(v, []), "website domain", 60)}
        hit, why, st = table.get(a, (by_name.get((v, p["city"].lower()), []), "name+town", 35))
        sid = ctx.source_ids[self.name]
        fid = ctx.http._log(sid, lead_id, f"local:osm:{a}:{v[:40]}", "LOCAL", 200, "ok" if hit else "empty", "", 0)
        total = 0
        for i in hit[:5]:
            r = recs[i]
            items = [dict(attr="business_name", value=r["name"], context=f"OSM feature matched by {why}", dom_path="name")]
            if r["street"]:
                items.append(dict(attr="address", value=f"{r['street']}, {r['city']} {r['zip']}", context="OSM address", dom_path="addr:*"))
            for attr, val in (("phone", r["phone"]), ("website", r["web"]), ("email", r["email"])):
                if val:
                    items.append(dict(attr=attr, value=val, context=f"OSM {attr}", dom_path=attr))
            items = [it for it in items if it["value"]]
            links = [(0, j, "same_record", 1) for j in range(1, len(items))]
            n, _ = store_findings(ctx, lead_id, sid, fid, f"osm:{r['id']}", items, links, forced_strength=st)
            total += n
        return total, fid
