# Free open-data, domain-data and search sources for finding small medical/dental practice websites (Hartford County CT, Hampden County MA)

Research date: 2026-11-28. Items not confirmed by a fetched source are in the Gaps sections. Several pricing figures come from third-party blogs; they are flagged as such.

## Open POI datasets (Overture, OSM, Foursquare OS Places, Wikidata, AllThePlaces, Common Crawl, others)

### Takeaway
Overture Maps Places is still the best free bulk source with website, phone, email and social fields. You can query it anonymously from S3 with DuckDB, and the latest release is 2026-11-18.0. Foursquare OS Places is still free under Apache 2.0, but the public S3 bucket has been replaced by a gated Hugging Face copy and a token-based Places Portal. That is a "free account needed" source, so ask the user first under CLAUDE.md section 5. OSM/Nominatim is usable within strict rate rules. Common Crawl's URL index can confirm that a candidate domain exists and was crawled, but it cannot look up a domain by business name or phone.

### Cited Findings
**Overture Maps Places (verdict: usable, primary source)**
- Places fields: `id` (GERS), `names`, `websites`, `socials`, `emails`, `phones`, `brand`, `addresses`, `geometry`, `confidence` (0 to 1 existence score, independent of `operating_status`), `basic_category` (about 280 labels), `taxonomy` (`primary`, `hierarchy`, `alternates`), `sources` — [Overture Places guide](https://docs.overturemaps.org/guides/places/)
- `categories` was removed in the September 2026 release. `taxonomy` arrived in December 2025 and `basic_category` in an October release. Migrate `categories.primary` to `taxonomy.primary` — [Overture Places guide](https://docs.overturemaps.org/guides/places/)
- Latest release is 2026-11-18.0 (monthly cadence). Path: `s3://overturemaps-us-west-2/release/2026-11-18.0/theme=places/type=place/*`. The DuckDB recipe loads `spatial` and `httpfs`, sets `s3_region='us-west-2'` and filters on bbox — [Overture Places guide](https://docs.overturemaps.org/guides/places/)
- AllThePlaces is a source inside Overture (CC0-1.0, about 1.93M records, table dated October 2026) — search-result snippet of [Overture Places guide](https://docs.overturemaps.org/guides/places)
- Access: anonymous S3 or Azure, no key, no robots issue because these are bulk files.

**OpenStreetMap Nominatim (verdict: usable with limits; only for geocoding or address checks, not website discovery)**
- Absolute maximum 1 request per second. Bulk geocoding is discouraged; small one-time jobs are allowed on a single thread on one machine. Scripts that run longer than a day or on a schedule are capped at 4 requests per minute. Stock library User-Agents are not accepted. You must cache results, autocomplete is forbidden, and systematic queries or scraping detail pages are prohibited — [OSMF Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/)

**Foursquare OS Places (verdict: usable with limits; needs a free account or HF agreement, so ask the user first)**
- The Hugging Face dataset `foursquare/fsq-os-places` is gated: you must agree to share contact information. A 2026-01-12 release is listed — [Hugging Face](https://huggingface.co/datasets/foursquare/fsq-os-places)
- It is now delivered through the Foursquare Places Portal as an Iceberg catalog, not the legacy public S3 bucket. You sign up and generate access tokens in the portal. Snowflake Marketplace is another option. License is Apache 2.0 with attribution — [Foursquare docs: Access FSQ OS Places](https://docs.foursquare.com/data-products/docs/access-fsq-os-places); [Foursquare blog: Evolving FSQ OS Places](https://foursquare.com/resources/blog/data/evolving-fsq-open-source-places/)
- A community mirror exists at Source Cooperative (`fused/fsq-os-places`). Its freshness was not verified — [source.coop](https://source.coop/fused/fsq-os-places)

**AllThePlaces (verdict: low value for this target)**
- Native output is a large ZIP of GeoJSON files per spider run from alltheplaces-data.openaddresses.io (one run: 1.4 GB zipped, 4,367 files) — [Mark Litwintschik blog](https://tech.marksblogg.com/alltheplaces.html)
- It is already folded into Overture — [Overture Places guide](https://docs.overturemaps.org/guides/places)

**Common Crawl URL index (formerly "columnar index") (verdict: usable with limits, as a domain-existence or page-discovery check only)**
- The Columnar Index was renamed the URL Index (announced June 3, 2026) and sits alongside the CDXJ index — [Common Crawl blog](https://blog.commoncrawl.org/blog/the-columnar-index-is-now-the-url-index)
- Schema includes `url_host_name`, `url_host_registered_domain`, `url_host_tld` and `url_host_name_reversed` (added for efficient host queries) — [Common Crawl blog: columnar format](https://commoncrawl.org/blog/index-to-warc-files-and-urls-in-columnar-format)
- DuckDB can read the index Parquet straight from S3 (`cc-main/...crawl=.../subset=warc`) using HTTP range requests — [MotherDuck blog](https://motherduck.com/blog/querying-the-entire-internet-100-billion-rows-with-motherduck/)
- The April 2026 crawl (CC-MAIN-2026-17) index is also on a Hugging Face Storage Bucket and can be queried with DuckDB over `hf://` — [HF Space](https://davanstrien-common-crawl-april-2026.static.hf.space/index.html)
- Common Crawl posted an apology for rate limiting (503s) on its servers. Its date was not checked — [Common Crawl Google Group](https://groups.google.com/g/common-crawl/c/BvMGYUY-dro)

### Inferences
- Overture is the first rung of the waterfall: free, no key, and with phones and websites. Websites can be stale, so Step 3 verification is still needed, matching CLAUDE.md.
- Common Crawl has no business-name or phone column, so it cannot find the domain for a name. It can answer "does `smithdental.com` exist with crawled pages?" cheaply and in bulk, and it can list a known domain's URLs (`/about`, `/team`) without hitting the site. Searching WARC text for a phone number would mean scanning terabytes, which is not practical for free.
- Foursquare needs an account or agreement, so under CLAUDE.md section 5 it requires the user's OK. It mostly overlaps Overture, which already ingests Foursquare-like sources, so its marginal value is uncertain.

### Gaps
- Overpass API usage policy (fair-use limits, about 10k queries/day guidance) was not fetched this round. Check https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances before use.
- Wikidata SPARQL: not researched. Small private practices are very rarely in Wikidata, so expected coverage is near zero. Query-service limits (60 s timeout, User-Agent required) are from memory and unverified.
- SafeGraph/Dewey free tiers, OpenAddresses (addresses only, no websites) and GDELT (news, no POI websites) were not researched for current terms. All are low expected value for this task.
- Overture website, phone and email fill rates for CT/MA medical POIs are unknown. Measure them in Step 1 with a fill-rate count.

## Domain data (RDAP, WHOIS privacy, certificate transparency, DNS, CZDS zone files, passive DNS, Tranco)

### Takeaway
These sources verify or enrich a candidate domain. None of them can find a domain from a practice name or phone. rdap.org (10 requests per 10 s) and crt.sh (about 5 requests per minute on HTTPS) are free but tightly throttled. ICANN CZDS zone files are free but need an ICANN account and registry approval, and they list domains only (no owner data). They would let you do offline keyword matching of practice names against all .com domains, which is the one "domain search by keyword" method that is free and compliant.

### Cited Findings
**rdap.org (verdict: usable with limits)**
- A bootstrap server that 302-redirects `https://rdap.org/domain/<name>` to the authoritative registry or registrar RDAP. Cloudflare limit: 10 requests per 10 seconds, then HTTP 429. Abusive clients get a 403. Heavy users should use the IANA bootstrap registries (RFC 9224) directly — [about.rdap.org](https://about.rdap.org/)
- It references RFC 9537 (redacted fields in RDAP responses), meaning registrant data is often redacted — [about.rdap.org](https://about.rdap.org/)

**crt.sh certificate transparency (verdict: usable with limits; low value for discovery)**
- A 2023 Sectigo staff post on the crt.sh group gives 5 requests per minute per IP on HTTPS and 5 concurrent connections per IP on the public Postgres (port 5432) — [crt.sh Google Group](https://groups.google.com/g/crtsh/c/QXQFoy331pE). An earlier 2020 post said 60 per minute, which is now outdated — [crt.sh Google Group](https://groups.google.com/g/crtsh/c/NZJntKrBdmg)
- JSON output (`?output=json`) is unofficial, with no SLA. Heavy queries can return 502s or empty results instead of 429 — [cert.imfht.com](https://cert.imfht.com/crt-sh-rate-limit) (third-party, promotes a paid alternative)

**ICANN CZDS zone files (verdict: usable with limits; needs a free ICANN account, so ask the user first)**
- You need ICANN Account credentials and a CZDS profile, then you request each TLD. Files can be downloaded only after the registry approves. Approved access lasts at least 3 months, with one download per 24 hours. Registries have no deadline for approving requests — [CZDS help](https://czdap.icann.org/help); [ICANN CZDS](https://www.icann.org/resources/registries/czds)

### Inferences
- A WHOIS/RDAP registrant name rarely shows a small practice's name in 2026 because of redaction. That fits CLAUDE.md's low +15 weight for "RDAP registrant names the practice". Use RDAP mostly for creation date (new-practice signal) and nameservers. Run it only on candidate domains, at 1 per second or slower.
- DNS A/MX lookups (dnspython, own resolver) need no third-party ToS and are the cheapest test of whether a guess like `{name}dental.com` exists. They are unthrottled apart from resolver politeness.
- With CZDS .com and .net files, you could fuzzy-match normalized practice names (for example "brightsmilesdental") against about 160M domain labels offline. This produces candidates only; each must pass the site-visit evidence score.

### Gaps
- Tranco list: not researched this round. It ranks only about the top 1M domains, so small practices will almost never appear. Expected value is near zero.
- Passive DNS free tiers (SecurityTrails, VirusTotal, CIRCL) were not researched. Most need accounts and have small quotas.
- Verisign-specific CZDS approval time for .com in 2026 was not found.

## Search engines and search APIs (late 2026)

### Takeaway
The free API landscape has shrunk. Bing Web Search API was retired on August 11, 2025, and Google Custom Search JSON API is closed to new customers and shuts down on January 1, 2027. Brave dropped its free plan in about February 2026; it now bills $5 per 1,000 requests with $5 of monthly credit, about 1,000 free searches a month, and requires a card. ddgs (v9.16.1) is now a meta-scraper over many engines. DuckDuckGo's `html.duckduckgo.com/robots.txt` allows everything, but the main domain disallows `/html` and `/lite`, and the other backends (Google, Bing, Yandex) are scraped against their ToS. Small free-credit APIs (Tavily 1,000 per month, SerpApi 250 per month, Serper 2,500 one-time, Exa about $10 per month) are allowed automated use, but each needs an account and key, so ask the user first.

### Cited Findings
**Brave Search API (verdict: usable with limits; already approved by user)**
- No free plan. Search costs $5.00 per 1,000 requests with $5 in credits included each month — [Brave API pricing](https://api-dashboard.search.brave.com/documentation/pricing)
- Third-party reporting says the free tier was dropped in February 2026 and every account now needs a credit card — [Implicator.ai](https://www.implicator.ai/brave-drops-free-search-api-tier-puts-all-developers-on-metered-billing/); [Activepieces](https://www.activepieces.com/blog/brave-search-api-pricing-plans-limits-cost-2026)

**Google Programmable Search / Custom Search JSON API (verdict: not usable)**
- Not available for new customers. Existing customers until it shuts down on January 1, 2027 — [Google developers overview](https://developers.google.com/custom-search/v1/overview?hl=en); [heise](https://heise.de/-11152411)

**Bing Web Search API (verdict: not usable; retired)**
- Bing Search and Custom Search APIs were retired on August 11, 2025, with no new signups. The suggested replacement is "Grounding with Bing Search" in Azure AI Agents — [Microsoft Lifecycle](https://learn.microsoft.com/en-us/lifecycle/announcements/bing-search-api-retirement)
- Grounding does not give developers the raw results — [Neowin](https://www.neowin.net/news/microsoft-pulls-plug-on-bing-search-apis/)

**DuckDuckGo / ddgs library (verdict: usable with limits for the DuckDuckGo HTML backend only; flagged)**
- `https://duckduckgo.com/robots.txt` disallows `/html` and `/lite` for `*`. Root `/?q=` is allowed via `Allow: /?*` — [duckduckgo.com/robots.txt](https://duckduckgo.com/robots.txt)
- `https://html.duckduckgo.com/robots.txt` says `User-agent: * / Allow: /`, with a comment that this is so noindex tags are respected — [html.duckduckgo.com/robots.txt](https://html.duckduckgo.com/robots.txt)
- ddgs 9.16.1 (October 23, 2026). Text backends: bing, brave, duckduckgo, google, grokipedia, mojeek, startpage, yandex, yahoo, wikipedia. `backend="auto"` is the default. It supports a proxy argument, its default timeout is 5 s, and it says it is "for educational purposes only" — [PyPI ddgs](https://pypi.org/project/ddgs/)
- Throttling shows up as HTTP 202, raised as `RatelimitException`. Allowed volume is undocumented — [MetaGPT issue](https://github.com/FoundationAgents/MetaGPT/issues/1567); [Agno forum](https://community.agno.com/t/duckduckgo-search-rate-limit-issue/1021)

**Mojeek API (verdict: usable with limits; paid PAYG, so ask the user)**
- Startup plan £2 per 1,000 requests, 5 QPS, 100k/day, no minimum commitment — [Mojeek API](https://www.mojeek.com/services/search/web-search-api/)
- A 2023 blog said new keys could claim free credits. Whether that is still true in 2026 is unverified — [Mojeek blog](https://blog.mojeek.com/2023/03/reasons-to-use-the-mojeek-search-api.html)

**Marginalia Search API (verdict: usable with limits; tiny independent index, poor local-business coverage expected)**
- There is a shared public key for development that often hits rate limits (HTTP 503). A real key is a metered commercial purchase — [Marginalia API docs](https://about.marginalia-search.com/article/api)

**Free-credit LLM search APIs (verdict: usable with limits; each needs an account, so ask the user)**
- Tavily: 1,000 credits per month free. SerpApi: 250 searches per month (50 per hour). Serper: 2,500 one-time signup credits. Exa: sources conflict ($10 per month plus $20 at signup vs older figures) — [Firecrawl](https://www.firecrawl.dev/blog/best-free-web-search-apis); [Parallel.ai](https://parallel.ai/articles/best-free-web-search-api.md); [dev.to](https://dev.to/build996/tavily-vs-brave-vs-exa-free-search-apis-for-ai-agents-59m1). All are vendor or affiliate content, so verify on each pricing page.

### Inferences
- Compliance posture for the waterfall:
  - Pin ddgs to `backend="duckduckgo"` (which uses html.duckduckgo.com, allowed by that host's robots.txt) rather than `auto`. `auto` also scrapes Google, Bing, Yandex and Startpage, whose ToS forbid automated queries.
  - Never pass a proxy; CLAUDE.md bans proxy rotation.
  - On repeated 202s, stop and record a dead end.
  - DuckDuckGo's ToS on automated use was not fetched, so treat it as a grey area.
- SerpApi and Serper resell Google results. Their ToS allow API use by customers, but the legality burden sits with the vendor. Each still needs a new account under CLAUDE.md section 5.
- Brave's roughly 1,000 free searches a month line up with the existing CLAUDE.md cap of 1,000 per run (about $0 if within the monthly credit). Still report the call count before the run.

### Gaps
- Kagi, You.com and Yandex Search API: current free tiers not researched. Kagi has no free API to my knowledge (unverified).
- Self-hosted SearXNG: not researched. It scrapes upstream engines (Google, Bing, DDG and others) on your behalf, so it inherits their ToS problems. Not a compliance workaround.
- robots.txt for Yahoo, Startpage, Qwant and Yandex `/search` not fetched.
- DuckDuckGo Terms of Service text on automated queries not fetched.

## Google Places API (New) and Yelp Fusion

### Takeaway
Google Places (New) does return `websiteUri` and phone numbers, but those fields trigger the Enterprise SKU. Free use is 1,000 events per month per Enterprise SKU (Pro: 5,000; Essentials: 10,000), and a billing account is needed. Yelp no longer has a meaningful free tier: a 30-day trial with 5,000 calls, then $229+/month. Both have restrictive storage terms. Google is "usable with limits, needs account and card, ask first"; Yelp is not usable.

### Cited Findings
- Since March 1, 2025, the $200 monthly credit was replaced by free monthly caps per SKU: Essentials 10,000, Pro 5,000, Enterprise 1,000 billable events — [Google Maps billing FAQ](https://developers.google.com/maps/billing-and-pricing/faq); [March 2025 changes](https://developers.google.com/maps/billing-and-pricing/march-2025)
- `websiteUri`, `nationalPhoneNumber` and `internationalPhoneNumber` are billed at the Enterprise SKU for Place Details, Text Search and Nearby Search (New) — [Places data fields](https://developers.google.com/maps/documentation/places/web-service/data-fields)
- Yelp Places API: 30-day free trial with 5,000 calls; plans start at $229/month — search-result summary of [Yelp developer page](https://scriptagc.wasmer.app/https_business_yelp_com/data/products/fusion) (mirror). In 2024 Yelp ended free access — [TechCrunch](https://techcrunch.com/2024/08/02/yelps-lack-of-transparency-around-api-charges-angers-developers)

### Inferences
- About 1,000 free Enterprise Text Search calls a month could resolve websites for a few hundred hard leads. CLAUDE.md does not pre-approve this and it needs a billing account, so it requires explicit user approval.
- Prior knowledge, unverified this round: Google Maps Platform terms bar caching or storing Places content apart from `place_id`. That conflicts with building a stored lead file. Verify before proposing.

### Gaps
- Google Maps Platform Service Specific Terms on caching were not fetched.
- Yelp's own current pricing page was seen only via a mirror or snippet.

## Other free website-discovery approaches (Wayback CDX, email domains, Facebook)

### Takeaway
The Wayback CDX API works for checking whether a candidate domain historically hosted the practice, and for recovering URLs or phones from old snapshots. It is throttled to about 24 to 30 requests per minute and has tighter anti-bot protections since September 2026. Email-domain mining from data already collected (Overture `emails`, NPPES has none) is free and has strong evidence value. Facebook pages should not be fetched.

### Cited Findings
- The `wayback` Python client lowered its default to 24 requests per minute "to match the actual hard limits" on Wayback servers (release notes dated June 19, 2026) — [wayback release history](https://wayback.readthedocs.io/en/latest/release-history.html)
- Bright Data says it is 30 per minute shared between CDX and timemap — [Bright Data](https://brightdata.com/blog/web-data/internet-archive-vs-common-crawl-vs-web-archive) (third-party). An older GitHub issue said 60 per minute averaged over 5 minutes — [edgi wayback issue](https://github.qingwei-s.workers.dev/edgi-govdata-archiving/wayback/issues/137)
- September 15, 2026: the Internet Archive added protections against "waves of high-volume automated traffic," rewrote its 429 block message and admits false positives. No numeric limits were published — [Internet Archive blog](https://blog.archive.org/2026/09/15/an-update-on-wayback-machine-access/)
- The CDX server API format (`/cdx/search/cdx?url=...&output=json`) is documented — [internetarchive/wayback CDX README](https://raw.githubusercontent.com/internetarchive/wayback/master/wayback-cdx-server/README.md)

### Inferences
- Use CDX only on candidate domains, at 20 per minute or less, with backoff and an aborted run on repeated 429s. It is good for spotting parked or expired domains: if the last good snapshot is old and the site is now parked, reject it.
- Email domains in Overture `emails` and the practice's own site are among the strongest verifiers (+60 in the CLAUDE.md scoring) and cost nothing.
- Facebook "website" fields: CLAUDE.md already skips social domains, and Meta's terms forbid automated collection. Not usable.

### Gaps
- No official Internet Archive rate-limit number exists. Figures are third-party.
- Meta's automated data collection terms were not fetched this round. The verdict rests on CLAUDE.md policy plus general knowledge.
