"""Source 3: CMS Doctors & Clinicians national file (data.cms.gov provider-data datastore mj5m-pzi6, no key).
Returns clinician names (never titles), group name, org PAC id, member count and the practice phone."""
import json

from core.normalize import business_norm, phone10, street_core
from .base import Source, Skip, store_findings

URL = "https://data.cms.gov/provider-data/api/1/datastore/query/mj5m-pzi6/0"


def cond(prop, value, op="="):
    return {"conditions[0][property]": prop, "conditions[0][value]": value, "conditions[0][operator]": op}


class CmsClinicians(Source):
    medical_only = True
    name, kind, base_url = "cms_clinicians", "api", URL
    accepts = ("npi", "phone", "street", "business_name")

    def query(self, ctx, lead_id, seed):
        p, a = ctx.prospect(lead_id), seed["attr"]
        if a == "npi":
            prm, why, st = cond("npi", seed["value"]), "npi", 100
        elif a == "phone":
            # telephone_number is unindexed on the datastore (~14 s per scan); phones are matched on street+zip results instead
            raise Skip("unsupported_query")
        elif a == "street":
            core = " ".join(seed["norm"].split()[:2]).upper()
            prm, why, st = cond("adr_ln_1", core + "%", "like"), "street+zip", 80
            prm["conditions[1][property]"], prm["conditions[1][value]"] = "zip_code", p["zip"] + "%"
            prm["conditions[1][operator]"] = "like"
        else:
            tok = " ".join(seed["value"].upper().split()[:2])
            prm, why, st = cond("facility_name", "%" + tok + "%", "like"), "name+state", 20
            prm["conditions[1][property]"], prm["conditions[1][value]"] = "state", p["state"]
        prm["limit"] = "100"
        sid = ctx.source_ids[self.name]
        fid, out, text = ctx.http.get(self.name, URL, lead_id, params=prm, source_id=sid, check_robots=False)
        if out == "transient_error":
            raise Skip("transient_retry")
        if out != "ok":
            return 0, fid
        try:
            rows = json.loads(text).get("results", [])
        except ValueError:
            return 0, fid
        mystreet, myzip, total = ctx.seed_value(lead_id, "street"), p["zip"], 0
        by_group = {}
        for r in rows:
            by_group.setdefault((r.get("org_pac_id") or r.get("adrs_id"), r.get("adr_ln_1"), r.get("zip_code")), []).append(r)
        for (grp, adr, zp), rs in list(by_group.items())[:5]:
            same_addr = street_core(adr or "") == mystreet and (zp or "")[:5] == myzip
            gst = 80 if same_addr and st < 80 else st
            if a == "business_name" and not same_addr and business_norm(rs[0].get("facility_name", "")) != ctx.seed_value(lead_id, "business_name"):
                continue
            items = [dict(attr="business_name", value=rs[0].get("facility_name") or "(individual practice)",
                          context=f"CMS group, {rs[0].get('num_org_mem', '?')} members; matched by {why}", dom_path="facility_name"),
                     dict(attr="provider_count", value=rs[0].get("num_org_mem") or len(rs), context="CMS org member count", dom_path="num_org_mem")]
            ph = phone10(rs[0].get("telephone_number", ""))
            if ph:
                items.append(dict(attr="phone", value=ph, context="CMS practice phone", dom_path="telephone_number"))
            for r in rs[:40]:
                nm = f"{r.get('provider_first_name', '').title()} {r.get('provider_last_name', '').title()}".strip()
                if len(nm.split()) >= 2:
                    items.append(dict(attr="person_name", value=nm, context=f"CMS clinician ({r.get('pri_spec', '')}) at {adr}",
                                      dom_path="clinician"))
            links = [(0, j, "same_record", 1) for j in range(1, len(items))]
            n, _ = store_findings(ctx, lead_id, sid, fid, f"cms:{grp}:{zp}", items, links, forced_strength=gst)
            total += n
        return total, fid
