"""Source 2: NPPES API v2.1 (free, no key). Orgs by name + city/state, or by NPI."""
import json

from core.normalize import business_norm, phone10, street_core
from .base import Source, Skip, store_findings

URL = "https://npiregistry.cms.hhs.gov/api/"


class Nppes(Source):
    medical_only = True
    name, kind, base_url, accepts = "nppes", "api", URL, ("npi", "business_name", "alias")

    def query(self, ctx, lead_id, seed):
        p = ctx.prospect(lead_id)
        prm = {"version": "2.1", "limit": "20"}
        if seed["attr"] == "npi":
            prm["number"] = seed["value"]
        else:
            prm.update(organization_name=seed["value"], state=p["state"], enumeration_type="NPI-2", city=p["city"])
        sid = ctx.source_ids[self.name]
        fid, out, text = ctx.http.get(self.name, URL, lead_id, params=prm, source_id=sid, check_robots=False)
        if out == "transient_error":
            raise Skip("transient_retry")
        if out != "ok":
            return 0, fid
        try:
            res = json.loads(text).get("results", [])
        except ValueError:
            return 0, fid
        total, mystreet = 0, ctx.seed_value(lead_id, "street")
        myname = ctx.seed_value(lead_id, "business_name")
        for r in res:
            b = r.get("basic", {})
            org = b.get("organization_name") or ""
            addrs = [a for a in r.get("addresses", []) if a.get("address_purpose") == "LOCATION"]
            street_ok = any(street_core(a.get("address_1", "")) == mystreet for a in addrs)
            name_ok = business_norm(org) == myname
            npi_ok = seed["attr"] == "npi"
            st = 100 if npi_ok else (80 if street_ok else (35 if name_ok else 0))
            if st == 0:
                continue
            npi = str(r.get("number", ""))
            items = [dict(attr="npi", value=npi, context=f"{org} ({'npi' if npi_ok else 'name/address'} match)", dom_path="number"),
                     dict(attr="business_name", value=org, context="NPPES organization", dom_path="organization_name")]
            ao = " ".join(x for x in (b.get("authorized_official_first_name"), b.get("authorized_official_last_name")) if x)
            if ao:
                items += [dict(attr="person_name", value=ao, context="NPPES authorized official", dom_path="authorized_official"),
                          dict(attr="person_title", value=b.get("authorized_official_title_or_position", "") or "authorized official",
                               context=ao, dom_path="authorized_official_title")]
                ph = phone10(b.get("authorized_official_telephone_number", ""))
                if ph:
                    items.append(dict(attr="phone", value=ph, context=f"authorized official phone ({ao})",
                                      dom_path="authorized_official_telephone", phone_hint="direct"))
            for a in addrs[:1]:
                ph = phone10(a.get("telephone_number", ""))
                if ph:
                    items.append(dict(attr="phone", value=ph, context="NPPES practice location phone",
                                      dom_path="location.telephone"))
            links = [(i, j, "same_record", 1) for i in range(len(items)) for j in range(i + 1, len(items))]
            n, _ = store_findings(ctx, lead_id, sid, fid, f"nppes:{npi}", items, links, forced_strength=st)
            total += n
        return total, fid
