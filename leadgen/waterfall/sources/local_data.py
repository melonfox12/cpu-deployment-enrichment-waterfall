"""Shared loaders for read-only local caches (loaded once per process)."""
from functools import lru_cache
from pathlib import Path

import pandas as pd

from core.normalize import business_norm, domain_norm, email_norm, street_core


@lru_cache(maxsize=None)
def registry(raw: str):
    d = pd.read_csv(Path(raw) / "ct_registry_all.csv", dtype=str, encoding="utf-8-sig").fillna("")
    d["nname"] = d["name"].map(business_norm)
    d["nstreet"] = d["billingstreet"].map(street_core)
    d["ncity"] = d["billingcity"].str.lower().str.strip()
    d["nemail"] = d["business_email_address"].map(email_norm)
    d["ndom"] = d["nemail"].map(domain_norm)
    return d


@lru_cache(maxsize=None)
def principals(raw: str):
    # explicit columns only: no residence or other personal fields are ever read
    return pd.read_csv(Path(raw) / "ct_principals.csv", dtype=str, encoding="utf-8-sig",
                       usecols=["business_id", "firstname", "lastname", "designation", "type"]).fillna("")
