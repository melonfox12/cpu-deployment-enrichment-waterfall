"""Page extraction with DOM-level linking, plus page-level seed scoring (website_resolver style).

extract_page(html, url) -> {"items": [...], "links": [(i, j, relation, distance)], "text": str}
Each item: {attr, value, context, dom_path, container}. `container` groups items that sit in the same card.
"""
import html as htmllib
import json
import re

from bs4 import BeautifulSoup

from .normalize import EMAIL_RE, JUNK_EMAIL, PHONE_RE, abbr_text, find_phones, phone10, email_norm

TITLE_RE = re.compile(
    r"\b(office manager|practice manager|practice administrator|administrator|operations manager|"
    r"facilit(?:y|ies) manager|managing partner|owner|founder|director|administrative director|"
    r"business manager|privacy officer|privacy contact|contact person|hr manager|billing manager|"
    r"general manager|principal|president|ceo)\b", re.I)
PHONE_HINT = [("mobile", re.compile(r"\b(mobile|cell|cellular)\b", re.I)), ("text", re.compile(r"\btext\b", re.I)),
              ("fax", re.compile(r"\bfax\b", re.I)), ("direct", re.compile(r"\bdirect\b", re.I)),
              ("office", re.compile(r"\b(office|main|phone|call|tel)\b", re.I))]
NAME_RE = re.compile(r"\b(?:Dr\.?\s+)?([A-Z][a-z'’\-]+(?:\s+[A-Z]\.?)?\s+[A-Z][a-zA-Z'’\-]+)\b")
STOP = set("""office manager practice administrator dental care center health medical group family
 contact about team staff our services patient patients new appointment request hours monday tuesday wednesday
 thursday friday saturday sunday phone email fax address street road avenue suite north south east west
 privacy notice policy terms welcome home director owner founder privacy officer billing insurance""".split())
CRED = r"(?:DDS|DMD|MD|DO|DPM|DC|OD|RN|NP|PA-C|PA|PhD|MBA|CPA|Esq|JD|DVM|BSN|RDH|CMA|LPN)"
CARD_TAGS = ("li", "tr", "article", "section", "div")
ATS_RE = re.compile(r"(greenhouse|lever)\.(?:io|co)/([A-Za-z0-9_\-]+)", re.I)


def hint_for(ctx):
    for name, rx in PHONE_HINT:
        if rx.search(ctx):
            return name
    return "none"


def valid_name(raw):
    s = re.sub(rf",?\s*{CRED}\b\.?", "", raw or "")
    s = re.sub(r"^(Dr\.?|Doctor|Mr\.?|Mrs\.?|Ms\.?)\s+", "", s.strip())
    toks = s.split()
    if not 2 <= len(toks) <= 3:
        return ""
    if any(t.strip(".,").lower() in STOP for t in toks):
        return ""
    if not all(re.match(r"^[A-Z][a-zA-Z'’\-\.]+$", t) for t in toks):
        return ""
    return " ".join(toks)


def decode_cf(h):
    try:
        k = int(h[:2], 16)
        return "".join(chr(int(h[i:i + 2], 16) ^ k) for i in range(2, len(h), 2))
    except ValueError:
        return ""


def _path(el):
    parts = []
    for p in list(el.parents)[:4][::-1] + [el]:
        if getattr(p, "name", None) and p.name not in ("[document]", "html"):
            parts.append(p.name)
    return ">".join(parts)[-80:]


def _jsonld(soup, items):
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(s.string or "")
        except (ValueError, TypeError):
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            o = stack.pop()
            if isinstance(o, list):
                stack.extend(o)
                continue
            if not isinstance(o, dict):
                continue
            stack.extend(v for v in o.values() if isinstance(v, (dict, list)))
            t = str(o.get("@type", ""))
            grp = f"jsonld:{id(o)}"
            if re.search(r"Person|Organization|Business|Dentist|Physician|Medical|Employee|ContactPoint|JobPosting", t):
                nm = valid_name(str(o.get("name", ""))) if "Person" in t else ""
                if nm:
                    items.append(dict(attr="person_name", value=nm, context=json.dumps(o)[:240], dom_path="jsonld",
                                      container=grp))
                    if o.get("jobTitle"):
                        items.append(dict(attr="person_title", value=str(o["jobTitle"])[:80], context=nm, dom_path="jsonld",
                                          container=grp))
                for k in ("telephone", "faxNumber"):
                    p = phone10(o.get(k, ""))
                    if p and k == "telephone":
                        items.append(dict(attr="phone", value=p, context=f"{t} telephone", dom_path="jsonld", container=grp))
                if o.get("email"):
                    e = email_norm(str(o["email"]).replace("mailto:", ""))
                    if e:
                        items.append(dict(attr="email", value=e, context=f"{t} email", dom_path="jsonld", container=grp))


def extract_page(html, url=""):
    soup = BeautifulSoup(html or "", "lxml")
    items = []
    _jsonld(soup, items)
    for el in soup.select("[data-cfemail]"):
        e = email_norm(decode_cf(el.get("data-cfemail", "")))
        if e:
            items.append(dict(attr="email", value=e, context="cloudflare-encoded", dom_path=_path(el), container=_cid(el)))
    for a in soup.find_all("a", href=True):
        h = a["href"].strip()
        if h.lower().startswith("mailto:"):
            for e in EMAIL_RE.findall(htmllib.unescape(h[7:]).split("?")[0]):
                e = email_norm(e)
                if e:
                    items.append(dict(attr="email", value=e, context=_ctx(a), dom_path=_path(a), container=_cid(a)))
        elif ATS_RE.search(h):
            m = ATS_RE.search(h)
            items.append(dict(attr="ats_board", value=f"{m.group(1).lower()}:{m.group(2).lower()}", context=_ctx(a),
                              dom_path=_path(a), container=None))
        elif h.lower().startswith(("tel:", "callto:", "sms:")):
            p = phone10(re.sub(r"^[a-z]+:", "", h, flags=re.I))
            if p:
                prev = a.previous_sibling if isinstance(a.previous_sibling, str) else ""
                items.append(dict(attr="phone", value=p, context=_ctx(a), dom_path=_path(a), container=_cid(a),
                                  hint=("text" if h.lower().startswith("sms:")
                                        else hint_for(a.get_text(" ", strip=True) + " " + prev[-14:]))))
    for s in soup(["script", "style", "noscript"]):
        s.decompose()
    # text-level: names next to titles, phones, emails, per card container
    for el in soup.find_all(CARD_TAGS):
        if el.find(CARD_TAGS):  # only leaf-most card blocks
            continue
        txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True))
        if not txt or len(txt) > 400:
            continue
        cid = _cid(el)
        tm = TITLE_RE.search(txt)
        if tm:
            name = ""
            for m in NAME_RE.finditer(txt):
                name = valid_name(m.group(0))
                if name:
                    break
            if name:
                items.append(dict(attr="person_name", value=name, context=txt[:240], dom_path=_path(el), container=cid))
                items.append(dict(attr="person_title", value=tm.group(0).title(), context=txt[:240], dom_path=_path(el), container=cid))
                for p in find_phones(txt):
                    items.append(dict(attr="phone", value=p, context=txt[:240], dom_path=_path(el), container=cid))
                for e in EMAIL_RE.findall(txt):
                    e = email_norm(e)
                    if e:
                        items.append(dict(attr="email", value=e, context=txt[:240], dom_path=_path(el), container=cid))
    flat = re.sub(r"\s+", " ", soup.get_text(" "))
    for m in PHONE_RE.finditer(flat):
        i, p = m.start(), m.group(1) + m.group(2) + m.group(3)
        items.append(dict(attr="phone", value=p, context=flat[max(0, i - 40):i + 60], dom_path="text", container=None,
                          hint=hint_for(flat[max(0, i - 14):i])))  # label right before the number only
    for e in EMAIL_RE.findall(flat):
        e = email_norm(e)
        if e:
            items.append(dict(attr="email", value=e, context="page text", dom_path="text", container=None))
    items = _dedupe(items)
    for it in items:
        if it["attr"] == "phone":
            it["phone_hint"] = it.pop("hint", None) or hint_for(it["context"])
    return {"items": items, "links": _links(items), "text": flat[:60000]}


def _cid(el):
    p = el
    for _ in range(3):
        if p.parent is not None and p.parent.name not in ("body", "[document]", "html"):
            if p.parent.name in CARD_TAGS:
                p = p.parent
    return f"dom:{id(p)}"


def _ctx(a):
    t = a.parent.get_text(" ", strip=True) if a.parent else a.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", t)[:240]


def _dedupe(items):
    seen, out = {}, []
    for it in items:
        k = (it["attr"], it["value"])
        if k in seen:
            if it.get("container") and not seen[k].get("container"):
                seen[k]["container"] = it["container"]
                seen[k]["context"] = it["context"]
            continue
        seen[k] = it
        out.append(it)
    return out


def _links(items):
    """Pair every item with the others sharing a container (same_card), distance = index gap."""
    groups = {}
    for i, it in enumerate(items):
        if it.get("container"):
            groups.setdefault(it["container"], []).append(i)
    out = []
    for g in groups.values():
        for x in range(len(g)):
            for y in range(x + 1, len(g)):
                out.append((g[x], g[y], "same_card", abs(y - x)))
    return out


# ---------------------------------------------------------------- page-level seed scoring
PARKED = re.compile(r"domain (is )?for sale|buy this domain|this domain may be for sale|parked (free )?at|"
                    r"sedo\.com|hugedomains|godaddy\.com/domain", re.I)
SEED_POINTS = {"phone": 100, "npi": 100, "ct_registry_id": 100, "street": 80, "email": 60, "email_domain": 60,
               "domain": 60}


def score_page(text, seeds, page_domain=""):
    """seeds: [(seed_id, attr, norm_value)]. -> (strength, [(seed_id, attr, points)], rejected).
    Phones are compared as whole numbers found on the page (not as digit substrings), streets on word boundaries
    after both sides are abbreviated the same way, ids on word boundaries. Business name: any of the lead's names."""
    if PARKED.search(text[:5000]):
        return 0, [], True
    low = text.lower()
    ab = " " + abbr_text(text) + " "
    page_phones = set(find_phones(text))
    hits, names = [], []
    town = state = ""
    for sid, attr, nv in seeds:
        if not nv:
            continue
        if attr == "phone" and nv in page_phones:
            hits.append((sid, attr, 100))
        elif attr == "street" and f" {nv} " in ab:
            hits.append((sid, attr, 80))
        elif attr == "email" and nv in low:
            hits.append((sid, attr, 60))
        elif attr in ("domain", "email_domain") and page_domain and (page_domain == nv or page_domain.endswith("." + nv)):
            hits.append((sid, attr, 60))
        elif attr in ("npi", "ct_registry_id") and re.search(r"(?<![\w])" + re.escape(nv) + r"(?![\w])", low):
            hits.append((sid, attr, 100))
        elif attr in ("business_name", "alias"):
            names.append(nv)
        elif attr == "city":
            town = nv
        elif attr == "state":
            state = nv
    plain = re.sub(r"[^\w\s]", " ", low)
    plain = re.sub(r"\s+", " ", plain)
    if any(n and n in plain for n in names):
        if town and re.search(r"" + re.escape(town) + r"", low):
            hits.append((0, "business_name+town", 35))
        elif state and re.search(r"" + re.escape(state) + r"", low):
            hits.append((0, "business_name+state", 20))
    total = sum(p for _, _, p in hits)
    if not hits:
        total = -50
    return total, hits, False
