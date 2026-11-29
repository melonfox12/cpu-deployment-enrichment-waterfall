"""Source 9: property owner + use code. CT CAMA (rny9-6ak2, by street) and MassGIS parcels (spatial point query only).

Owner is stored as `property_owner` (often a landlord, never a decision maker). Mailing addresses are never selected."""
import json

from .base import Source, Skip, store_findings

CT_URL = "https://data.ct.gov/resource/rny9-6ak2.json"
MA_URL = ("https://services1.arcgis.com/hGdibHYSPO59RG1h/arcgis/rest/services/"
          "Massachusetts_Property_Tax_Parcels/FeatureServer/0/query")


class Parcels(Source):
    name, kind, base_url, accepts = "parcels", "api", CT_URL, ("street", "lat")

    def query(self, ctx, lead_id, seed):
        p, sid = ctx.prospect(lead_id), ctx.source_ids[self.name]
        if p["state"] == "CT" and seed["attr"] == "street":
            core = seed["norm"].upper().replace("'", "''")
            city = p["city"].upper().replace("'", "''")
            fid, out, text = ctx.http.get(self.name, CT_URL, lead_id, source_id=sid, check_robots=False, params={
                "$select": "owner,state_use,state_use_description,location,property_city",
                "$where": f"upper(location) like '{core}%' AND upper(property_city)='{city}'", "$limit": "5"})
            rows = self._json(out, text, "")
            own, use = "owner", "state_use_description"
        elif p["state"] == "MA" and seed["attr"] == "lat":
            lon = ctx.seed_value(lead_id, "lon")
            if not lon:
                raise Skip("no_input")
            fid, out, text = ctx.http.get(self.name, MA_URL, lead_id, source_id=sid, check_robots=False, params={
                "geometry": f"{lon},{seed['norm']}", "geometryType": "esriGeometryPoint", "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects", "outFields": "OWNER1,USE_CODE,USE_DESC,SITE_ADDR,CITY",
                "returnGeometry": "false", "f": "json"})
            rows = [f.get("attributes", {}) for f in self._json(out, text, "features")]
            own, use = "OWNER1", "USE_DESC"
        else:
            raise Skip("not_applicable_state")
        if out == "transient_error":
            raise Skip("transient_retry")
        if not rows:
            return 0, fid
        r = rows[0]
        items = []
        if r.get(own):
            items.append(dict(attr="property_owner", value=r[own], context="property owner (often a landlord, not a decision maker)",
                              dom_path=own))
        if r.get(use):
            items.append(dict(attr="signal", value=f"parcel use: {r[use]} {r.get('USE_CODE', r.get('state_use', ''))}",
                              context="assessor use classification", dom_path=use))
        if not items:
            return 0, fid
        n, _ = store_findings(ctx, lead_id, sid, fid, f"parcel:{p['state']}:{lead_id}", items,
                              [(0, j, "same_record", 1) for j in range(1, len(items))], forced_strength=80)
        return n, fid

    @staticmethod
    def _json(out, text, key):
        if out != "ok":
            return []
        try:
            d = json.loads(text)
            return d.get(key, []) if key else d
        except ValueError:
            return []
