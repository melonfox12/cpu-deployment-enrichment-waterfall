"""Source 10: no-auth payer FHIR provider directories (verified live 2026-11-28: Cigna, Optum/UHC, Humana).
Centene and Molina endpoints were not verified, so they are not queried (see dead_ends note in the run summary).

First-run cap (owner-agreed): only leads that have an NPI or a phone seed are queried."""
import json
import re

from core.normalize import business_norm, phone10, street_core, zip5
from .base import Source, Skip, store_findings

ENDPOINTS = {"cigna": "https://fhir.cigna.com/ProviderDirectory/v1/",
             "optum": "https://flex.optum.com/fhirpublic/R4/",
             "humana": "https://fhir.humana.com/api/"}


class PayerFhir(Source):
    medical_only = True
    name, kind, accepts = "payer_fhir", "api", ("npi", "business_name")

    def query(self, ctx, lead_id, seed):
        if not (ctx.seed_value(lead_id, "npi") or ctx.seed_value(lead_id, "phone")):
            raise Skip("no_input")
        p, sid = ctx.prospect(lead_id), ctx.source_ids[self.name]
        mystreet, myzip, myphones = ctx.seed_value(lead_id, "street"), p["zip"], {r[0] for r in ctx.db.q(
            "SELECT norm_value FROM seeds WHERE lead_id=? AND attr='phone'", (lead_id,))}
        total, last = 0, None
        for payer, base in ENDPOINTS.items():
            if ctx.http.parked(base.split("/")[2]):
                continue
            prm = {"_count": "20"}
            if seed["attr"] == "npi" and payer == "cigna":
                continue  # Cigna's Organization endpoint does not support identifier search (verified 2026-11-28)
            if seed["attr"] == "npi":
                prm["identifier"] = seed["value"]
            else:
                prm["name"] = " ".join(seed["value"].split()[:3])
            fid, out, text = ctx.http.get(self.name, base + "Organization", lead_id, params=prm, source_id=sid, check_robots=False)
            last = fid
            if out == "transient_error":
                raise Skip("transient_retry")
            if out != "ok":
                continue
            try:
                entries = json.loads(text).get("entry", [])
            except ValueError:
                continue
            for e in entries:
                o = e.get("resource", {})
                if o.get("resourceType") != "Organization":
                    continue
                addrs = o.get("address", []) or []
                a0 = next((a for a in addrs if (a.get("postalCode") or "")[:5] == myzip), addrs[0] if addrs else {})
                tel = [phone10(t.get("value", "")) for t in o.get("telecom", []) if t.get("system") == "phone"]
                street_ok = any(street_core(" ".join(a.get("line", []))) == mystreet and zip5(a.get("postalCode")) == myzip for a in addrs)
                npi_ok = any(i.get("value") == ctx.seed_value(lead_id, "npi") for i in o.get("identifier", []) if ctx.seed_value(lead_id, "npi"))
                phone_ok = bool(myphones & set(tel))
                name_ok = business_norm(o.get("name", "")) == ctx.seed_value(lead_id, "business_name") and a0.get("state") == p["state"]
                st = 100 if (npi_ok or phone_ok) else 80 if street_ok else 35 if name_ok else 0
                if not st:
                    continue
                items = [dict(attr="business_name", value=o.get("name", ""), context=f"{payer} directory organization", dom_path="name")]
                items += [dict(attr="phone", value=t, context=f"{payer} directory telecom", dom_path="telecom") for t in tel if t]
                items += [dict(attr="email", value=t["value"], context=f"{payer} directory telecom", dom_path="telecom")
                          for t in o.get("telecom", []) if t.get("system") == "email" and t.get("value")]
                items += [dict(attr="website", value=t["value"], context=f"{payer} directory telecom", dom_path="telecom")
                          for t in o.get("telecom", []) if t.get("system") == "url" and t.get("value")]
                n, _ = store_findings(ctx, lead_id, sid, fid, f"{payer}:Organization/{o.get('id', '')}", items,
                                      [(0, j, "same_record", 1) for j in range(1, len(items))], forced_strength=st)
                total += n
        return total, last
