"""Source 1: the practice's own website (requests, Playwright fallback for thin/JS pages).

Pages: home + menu/sitemap links matching contact/about/team/staff/... Depth 2, <= 15 pages per site.
PDF text (privacy notice / new-patient forms) is not parsed yet: TODO via pypdf once http.get supports bytes."""
import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from core.normalize import domain_norm
from .base import Source, Skip, page_findings

PAGE_RE = re.compile(r"contact|about|team|staff|provider|doctor|physician|leadership|administration|career|job|"
                     r"new[-_ ]?patient|forms?|privacy|hipaa|notice|meet|our[-_ ]?(practice|people|office)", re.I)
SKIP_EXT = re.compile(r"\.(pdf|jpe?g|png|gif|svg|zip|docx?|xlsx?|mp4)(\?|$)", re.I)
SOCIAL = re.compile(r"facebook|instagram|twitter|x\.com|linkedin|youtube|yelp|healthgrades|zocdoc|google\.", re.I)
MAX_PAGES = 15


class Website(Source):
    name = "website"
    kind = "html"
    accepts = ("website", "domain", "email_domain")
    dedupe_norm = True

    def query(self, ctx, lead_id, seed):
        dom = domain_norm(seed["norm"])
        if not dom or SOCIAL.search(dom):
            raise Skip("no_input")
        if ctx.http.parked(dom) or ctx.http.parked("www." + dom):
            raise Skip("host_blocked")
        sid = ctx.source_ids[self.name]
        # home page: https apex, https www, http apex, http www (a site may only answer on one of them)
        homes = [f"https://{dom}/", f"https://www.{dom}/", f"http://{dom}/", f"http://www.{dom}/"]
        seen, queue, total, last_fid, outcomes = set(), [], 0, None, []
        home_ok = False
        for h in homes:
            fid, out, html = ctx.http.get(self.name, h, lead_id, source_id=sid)
            last_fid = fid
            outcomes.append(out)
            if out == "ok":
                queue, home_ok = [(h, 0, fid, html)], True
                break
            if out in ("robots_disallowed", "challenge", "blocked"):
                break  # a refusal on one spelling applies to the host; do not try the others
        if not home_ok:
            if "robots_disallowed" in outcomes:
                raise Skip("robots_disallowed")
            if "challenge" in outcomes or "blocked" in outcomes:
                raise Skip("host_blocked")
            if "transient_error" in outcomes:
                raise Skip("transient_retry")
            return 0, last_fid  # every spelling answered empty/404: nothing there
        while queue and len(seen) < MAX_PAGES:
            url, depth, fid, html = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            if fid is None:
                fid, out, html = ctx.http.get(self.name, url, lead_id, source_id=sid)
                if out != "ok":
                    continue
            last_fid = fid
            if len(re.sub(r"<[^>]+>|\s+", " ", html)) < 600 and ctx.browser and ctx.browser.available:
                o2, h2 = ctx.browser.render(url)
                if o2 == "ok":
                    html = h2
                    fid = ctx.http._log(sid, lead_id, url + "#render", "RENDER", 200, "ok", "", 0)
                elif o2 == "challenge":
                    ctx.db.dead_end(dom, "challenge", ctx.now())
            new, _, _ = page_findings(ctx, lead_id, sid, fid, url, html)
            total += new
            if depth == 0:
                queue.extend((u, 1, None, "") for u in self._more_links(ctx, dom, url, html, sid, lead_id))
        return total, last_fid

    def _more_links(self, ctx, dom, base, html, sid, lead_id):
        soup = BeautifulSoup(html, "lxml")
        urls = []
        for a in soup.find_all("a", href=True):
            u = urljoin(base, a["href"].split("#")[0])
            p = urlparse(u)
            if domain_norm(p.netloc) != dom or SKIP_EXT.search(u) or not p.scheme.startswith("http"):
                continue
            if PAGE_RE.search(p.path) or PAGE_RE.search(a.get_text(" ", strip=True)):
                urls.append(u)
        # sitemap.xml pages that match (robots Sitemap lines are covered by the same-host default)
        fid, out, xml = ctx.http.get(self.name, f"https://{dom}/sitemap.xml", lead_id, source_id=sid)
        if out == "ok":
            try:
                for loc in ET.fromstring(xml.encode("utf-8", "ignore")).iter():
                    if loc.tag.endswith("loc") and loc.text and PAGE_RE.search(loc.text) and not SKIP_EXT.search(loc.text):
                        urls.append(loc.text.strip())
            except ET.ParseError:
                pass
        out_urls, seen = [], set()
        for u in urls:
            if u not in seen:
                seen.add(u)
                out_urls.append(u)
        return out_urls[: MAX_PAGES - 1]
