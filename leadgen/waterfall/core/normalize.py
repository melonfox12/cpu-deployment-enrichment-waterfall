"""Normalizers for phones, emails, domains, names, business names and addresses."""
import re
from urllib.parse import urlparse

SUFFIX = re.compile(r"\b(llc|l l c|inc|incorporated|corp|corporation|pllc|pc|p c|pa|llp|ltd|co|company|dba)\b\.?", re.I)
STREET_ABBR = {
    "street": "st", "avenue": "ave", "road": "rd", "drive": "dr", "boulevard": "blvd", "lane": "ln",
    "court": "ct", "place": "pl", "highway": "hwy", "route": "rt", "turnpike": "tpke", "parkway": "pkwy",
    "north": "n", "south": "s", "east": "e", "west": "w", "suite": "ste", "square": "sq",
}
PERSONAL_DOMAINS = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com", "icloud.com", "msn.com",
                    "comcast.net", "live.com", "me.com", "sbcglobal.net", "verizon.net", "att.net", "optonline.net",
                    "cox.net", "protonmail.com"}
JUNK_EMAIL = re.compile(r"\.(png|jpe?g|gif|svg|webp|css|js)$|sentry|wixpress|example\.|@2x|u00", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.\-]?)?\(?([2-9]\d{2})\)?[\s.\-]?([2-9]\d{2})[\s.\-]?(\d{4})(?!\d)")


def phone10(s):
    """-> 10-digit string or ''."""
    d = re.sub(r"\D", "", str(s or ""))
    if len(d) == 11 and d[0] == "1":
        d = d[1:]
    return d if len(d) == 10 and d[0] in "23456789" else ""


def find_phones(text):
    return [a + b + c for a, b, c in PHONE_RE.findall(text or "")]


def email_norm(e):
    e = str(e or "").strip().lower().strip(".,;:<>()[]\"'")
    return e if EMAIL_RE.fullmatch(e) and not JUNK_EMAIL.search(e) else ""


def domain_norm(u):
    u = str(u or "").strip().lower()
    if not u:
        return ""
    if "@" in u and "/" not in u:
        u = u.split("@", 1)[1]
    if "//" not in u:
        u = "//" + u
    h = urlparse(u).netloc.split(":")[0]
    h = h[4:] if h.startswith("www.") else h
    return h if "." in h else ""


def business_norm(n):
    s = re.sub(r"[^\w\s&]", " ", str(n or "").lower().replace("&", " and "))
    s = SUFFIX.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def street_core(street):
    """'123 Main Street, Suite 4' -> '123 main st' (house number + street core, no unit)."""
    s = re.sub(r"[^\w\s]", " ", str(street or "").lower())
    s = re.sub(r"\b(ste|suite|unit|apt|floor|fl|rm|room|bldg|building|#)\s*\w*\b.*$", " ", s)
    toks = [STREET_ABBR.get(t, t) for t in s.split()]
    return " ".join(toks).strip()


def abbr_text(text):
    """Lower-case page text with punctuation removed and street words abbreviated the same way street_core does,
    so '12 Main Street' on a page matches the seed '12 main st'."""
    s = re.sub(r"[^\w\s]", " ", str(text or "").lower())
    return " ".join(STREET_ABBR.get(t, t) for t in s.split())


def zip5(z):
    d = re.sub(r"\D", "", str(z or ""))
    return d[:5].zfill(5) if d else ""


def person_norm(n):
    s = re.sub(r"[^\w\s\-']", " ", str(n or "").lower())
    s = re.sub(r"\b(dr|mr|mrs|ms|dds|dmd|md|do|dpm|dc|od|rn|np|pa|phd|esq|jd|cpa|dvm)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_for(attr, value):
    if attr in ("phone",):
        return phone10(value)
    if attr in ("email",):
        return email_norm(value)
    if attr in ("domain", "website", "email_domain"):
        return domain_norm(value)
    if attr in ("business_name", "alias"):
        return business_norm(value)
    if attr == "street":
        return street_core(value)
    if attr == "zip":
        return zip5(value)
    if attr == "person_name":
        return person_norm(value)
    return re.sub(r"\s+", " ", str(value or "").strip().lower())
