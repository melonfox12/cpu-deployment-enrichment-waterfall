"""Source 8: CT State Licenses & Credentials (ngch-56tr) and Outpatient Clinic Licenses (6wh6-dmxt), Socrata, no key. CT only.

Privacy: licensee addresses are never stored. A person-name-only hit has no tie to the practice, so it is stored
weak (strength 20) and only the credential + status are kept."""
import json

from core.normalize import business_norm, street_core
from .base import Source, Skip, store_findings

BASE = "https://data.ct.gov/resource/"
LIC, CLINIC = "ngch-56tr", "6wh6-dmxt"


def q(s):
    return str(s).upper().replace("'", "''")


class CtLicenses(Source):
    name, kind, base_url, states = "ct_licenses", "api", BASE, {"CT"}
    accepts = ("business_name", "alias", "person_name", "street")

    def _get(self, ctx, lead_id, ds, where, sid, select):
        fid, out, text = ctx.http.get(self.name, f"{BASE}{ds}.json", lead_id,
                                      params={"$where": where, "$select": select, "$limit": "20"}, source_id=sid,
                                      check_robots=False)
        if out == "transient_error":
            raise Skip("transient_retry")
        try:
            return fid, (json.loads(text) if out == "ok" else [])
        except ValueError:
            return fid, []

    def query(self, ctx, lead_id, seed):
        p, a, sid = ctx.prospect(lead_id), seed["attr"], ctx.source_ids[self.name]
        city = q(p["city"])
        items, st, fid = [], 0, None
        if a == "street":
            core = " ".join(seed["norm"].split()[:2])
            sel = "name,type,businessname,dba,credential,status,address,city"
            fid, rows = self._get(ctx, lead_id, LIC, f"upper(address) like '{q(core)}%' AND upper(city)='{city}' AND type!='INDIVIDUAL'", sid, sel)
            fid2, rows2 = self._get(ctx, lead_id, CLINIC, f"upper(address) like '{q(core)}%' AND upper(city)='{city}'", sid, sel)
            for r in rows + rows2:
                if street_core(r.get("address", "")) != seed["norm"]:
                    continue
                items += [dict(attr="business_name", value=r.get("businessname") or r.get("name", ""),
                               context=f"CT license {r.get('credential', '')} ({r.get('status', '')}); same street+town", dom_path="license")]
            st = 80
        elif a in ("business_name", "alias"):
            tok = " ".join(seed["value"].upper().split()[:2])
            sel = "name,type,businessname,dba,credential,status,city"
            fid, rows = self._get(ctx, lead_id, CLINIC, f"(upper(name) like '%{q(tok)}%' OR upper(businessname) like '%{q(tok)}%' OR upper(dba) like '%{q(tok)}%') AND upper(city)='{city}'", sid, sel)
            for r in rows:
                if seed["norm"] in (business_norm(r.get("name", "")), business_norm(r.get("businessname", "")), business_norm(r.get("dba", ""))):
                    items.append(dict(attr="business_name", value=r.get("businessname") or r.get("name", ""),
                                      context=f"CT outpatient clinic license {r.get('credential', '')} ({r.get('status', '')}); name+town",
                                      dom_path="license"))
            st = 35
        else:  # person_name: credential/status only, no address kept
            nm = q(seed["value"])
            fid, rows = self._get(ctx, lead_id, LIC, f"upper(name)='{nm}' AND type='INDIVIDUAL' AND upper(city)='{city}'", sid,
                                  "name,credential,status")
            for r in rows[:3]:
                items.append(dict(attr="signal", value=f"CT license: {r.get('credential', '')} ({r.get('status', '')})",
                                  context=f"licensee {r.get('name', '')} in same town; no address tie stored", dom_path="license"))
            st = 20
        if not items:
            return 0, fid
        n, _ = store_findings(ctx, lead_id, sid, fid, f"ct_licenses:{seed['norm'][:30]}", items,
                              [(0, j, "same_record", 1) for j in range(1, len(items))], forced_strength=st)
        return n, fid
