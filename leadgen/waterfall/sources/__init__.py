"""Source registry in priority order. A module that fails to import is reported, not fatal."""
import importlib

ORDER = [("website", "website", "Website"), ("nppes", "nppes", "Nppes"), ("cms_clinicians", "cms", "CmsClinicians"),
         ("overture", "overture", "Overture"), ("osm", "osm", "Osm"), ("ct_registry", "ct_registry", "CtRegistry"),
         ("ct_principals", "ct_principals", "CtPrincipals"), ("ct_licenses", "ct_licenses", "CtLicenses"),
         ("parcels", "parcels", "Parcels"), ("payer_fhir", "payer_fhir", "PayerFhir"),
         ("domain_tools", "domain_tools", "DomainTools"), ("job_boards", "job_boards", "JobBoards"),
         ("email_patterns", "email_patterns", "EmailPatterns"), ("twilio_cache", "twilio_cache", "TwilioCache")]


def load(enabled):
    out, problems = [], []
    for key, mod, cls in ORDER:
        if not enabled.get(key, False):
            continue
        try:
            out.append(getattr(importlib.import_module(f"sources.{mod}"), cls)())
        except Exception as e:
            problems.append(f"{key}: {type(e).__name__}")
    return out, problems
