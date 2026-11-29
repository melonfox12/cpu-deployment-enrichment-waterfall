# Free sources for decision-maker names and titles (jobs, social, reviews, news, associations, records, website signals) for independent medical/dental practices in Hartford County CT and Hampden County MA

Research date: 2026-11-28. About 17 tool calls; many claims rest on third-party summaries, and those are marked. No personal data was collected. Person names that came up in search results (for example on association board pages) are left out on purpose.

Verdict key: **U** = usable, **UL** = usable with limits, **NU** = not usable (reason given). Project rules from CLAUDE.md apply throughout: no LinkedIn fetches, no Google Maps scraping, no CAPTCHA or proxy workarounds, and every name must pass the evidence rule (shown next to a target title on the practice's own site, or in its NPPES record).

## 1. Job boards and hiring sources

### Takeaway
Big job boards are poor or off-limits for automation. Indeed's public search API is retired and its robots.txt disallows `/viewjob`, and Craigslist bans scraping and has sued scrapers. The best hiring sources are the practice's own career page and public ATS JSON feeds (Greenhouse and Lever confirmed keyless), but small CT/MA practices rarely use an ATS, and postings seldom name the office manager.

### Cited Findings
- **Indeed, public job-search Publisher API:** reported retired. Third-party guides disagree on when (2023 or 2024), and I found no primary Indeed deprecation notice. The publisher.indeed.com widget is an iframe display product you cannot read postings out of — [100hires guide](https://100hires.com/indeed-api.html); [JobsPipe](https://jobspipe.dev/blog/indeed-publisher-api); [JobsPipe sources page](https://jobspipe.dev/sources/indeed)
- **Indeed, official 2026 API docs:** cover employer-side APIs only (Job Sync, Job Update, Sponsored Jobs). Nothing for job search — [Indeed release notes](https://docs.indeed.com/release-notes); [2026-05-15 notes](https://docs.indeed.com/release-notes/2026/2026-05-15)
- **Indeed robots.txt:** `User-agent: *` disallows `/viewjob`, `/jobs/US/`, `/jobs/title`, `/cmp/_rpc/`, `/cmp/Login*` and `/cmp/*/people`. Scrapy and several scraper bots are blocked from the whole site. AI training bots are disallowed from `/cmp/`, `/jobs` and `/viewjob` — [indeed.com/robots.txt](https://www.indeed.com/robots.txt)
- **Craigslist:** its Terms of Use ban collecting content with robots, spiders, scrapers or crawlers. Craigslist won a $60M judgment against RadPad and an injunction against Instamotor over scraping — [Craigslist terms](https://www.craigslist.org/about/terms.of.use.html); [Apify case review](https://blog.apify.com/craigslist-v-radpad/); [Proskauer](https://www.proskauer.com/blog/ending-data-scraping-dispute-craigslist-reaches-31m-settlement-with-instamotor-08-24-2017)
- **Craigslist RSS:** whether RSS feeds were removed is unverified. Its 2012 cease-and-desist to PadMapper listed RSS among prohibited intermediaries — [Craigslist v. 3Taps](https://www.wikipedia.com/wiki/Craigslist_v._3Taps); [HN discussion, opinion only](https://news.ycombinator.com/item?id=8044735)
- **Greenhouse:** public Job Board API, read without auth at `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` — [dev.to integration](https://dev.to/zsevic/integration-with-greenhouse-public-jobs-api-1lj3); [dev.to comparison 2026](https://dev.to/chaazee/comparing-the-job-posting-apis-of-greenhouse-lever-ashby-smartrecruiters-and-recruitee-2026-4b60)
- **Lever:** public postings at `api.lever.co/v0/postings/{slug}?mode=json`, no auth — [dev.to](https://dev.to/ronin13/skip-linkedinindeed-most-companies-job-boards-have-a-public-json-api-48b)
- **Workable and BambooHR:** Workable boards live at `apply.workable.com/<company>`; I didn't confirm an exact endpoint. One vendor says BambooHR has no public board JSON. Both are unconfirmed — [Apify vendor listing](https://apify.com/sturdydata/job-postings-scraper); [Apify ATS scraper](https://apify.com/insight.solutions/ats-jobs-api)

### Inferences
- **Indeed:** NU. Search API retired, robots disallows job pages, and LinkedIn-style ToS risk.
- **ZipRecruiter, Glassdoor, LinkedIn Jobs:** NU (not separately verified this session). They are login-gated or anti-bot heavy, LinkedIn is barred by the project rule, and Glassdoor needs a login to browse.
- **DentalPost, iHireDental:** NU or untested. They are niche dental boards with likely member gating. Their robots.txt and ToS were not checked, so this is a gap.
- **Craigslist:** NU. Explicit scraping ban and active litigation.
- **Google for Jobs:** UL. It is just `JobPosting` JSON-LD on the employer's own pages. Parse it during the Step 4 site crawl, since Google itself must not be scraped. Its `hiringOrganization` and `applicationContact` fields sometimes carry a contact name or email.
- **Greenhouse and Lever:** UL. Keyless and ToS-friendly, but small independent practices rarely use them. Expect low coverage (likely under 2% of targets, unmeasured). The cheap check is to detect ATS links on practice sites during the crawl, then call the feed.
- **Practice career pages:** U, as part of the Step 4 crawl. Postings like "send resume to [name], Office Manager" pass the evidence rule because they are on the practice's own site. They also feed the "hiring office staff" buyer signal.

### Gaps
- No primary Indeed deprecation notice found.
- DentalPost, iHireDental, ZipRecruiter and Glassdoor robots/ToS not fetched.
- No data on how often small-practice postings name a hiring contact.

## 2. Social platforms

### Takeaway
Facebook bans automated collection without permission. Its Page Public Content Access (PPCA) feature needs Meta app review and is meant for other purposes, so it isn't a realistic path. X's API is now pay-per-use (not free). LinkedIn must be avoided under both the project rule and the hiQ precedent. In practice the only usable "social" input is search-engine snippets (ddgs or Brave) used as leads, then confirmed on the practice's own site.

### Cited Findings
- **Meta Automated Data Collection Terms:** "You may not access or collect data from our Products using automated means (without our prior permission)", and the terms apply even if your attempts fail — [Meta Automated Data Collection Terms](https://developers.facebook.com/docs/development/terms-and-policies/automated-data-collection/)
- **Meta v. Bright Data (2024):** a California court found Meta's terms did not cover logged-out scraping of public data. Commentators call the ruling very fact-specific — [Zyte](https://www.zyte.com/blog/california-court-meta-ruling/)
- **PPCA (docs updated 2026):** reading other Pages' public content needs PPCA approved through app review. A live-mode app sees no Page public content without it — [Meta PPCA](https://developers.facebook.com/docs/features-reference/page-public-content-access)
- **Graph API versions:** v25 released Feb 2026 and v26 on 2026-07-29. I found no PPCA-specific change in those results — [v26 blog](https://developers.facebook.com/blog/post/2026/07/29/introducing-graph-api-v26-and-marketing-api-v26/); [v25 changelog](https://developers.facebook.com/docs/graph-api/changelog/version25.0)
- **X API pricing:** pay-per-use credits, no subscriptions — [X docs pricing](https://docs.x.com/x-api/getting-started/pricing)
- **X free tier:** third parties say it is closed to new developers, with existing free users moved to pay-per-use with a one-time $10 voucher. They report reads at about $0.005 per post and a monthly cap of 2–3M reads (sources conflict) — [OpenTweet](https://opentweet.io/x-api-pricing); [postproxy](https://www.postproxy.dev/blog/x-api-pricing-2026/); [Open Terms Archive](https://opentermsarchive.org/en/memos/x-replaces-its-dollar200-entry-level-api-plan-with-a-pay-per-use-model/); [TechCrunch 2025](https://techcrunch.com/2025/10/21/x-is-testing-a-pay-per-use-pricing-model-for-its-api)
- **LinkedIn v. hiQ, 2022 ruling:** in Nov 2022 the court held that hiQ breached LinkedIn's User Agreement and that anti-scraping clauses are enforceable — [LinkedIn news](https://news.linkedin.com/2022/november/court-order-affirms-linkedin-s-legal-positions-against-hiq-in-da); [Morgan Lewis](https://www.morganlewis.com/blogs/sourcingatmorganlewis/2022/12/linkedin-v-hiq-landmark-data-scraping-suit-provides-guidance-to-data-scrapers-and-web-operators)
- **LinkedIn v. hiQ, settlement:** a permanent injunction bars hiQ from scraping, logged in or not. The settlement has no precedential value, so the law on scraping public data is still unsettled — [LinkedIn news](https://news.linkedin.com/2022/december/hiqlinkedinlawsuit-); [ZwillGen](https://www.zwillgen.com/alternative-data/hiq-v-linkedin-wrapped-up-web-scraping-lessons-lea)

### Inferences
- **Facebook pages:** NU for scraping (explicit ToS ban, and Meta has disabled researchers' accounts). PPCA through the Graph API is NU in practice: it needs app review with a qualifying use case, and lead generation is unlikely to pass (my inference, not confirmed). Facebook links found on practice sites can still be recorded as a social presence signal, without fetching the pages.
- **Instagram business profiles:** NU. Same Meta terms. The Instagram Graph API's business discovery needs an approved app and a connected business account.
- **LinkedIn:** off-limits for fetching (project rule and the hiQ precedent). Search-engine snippets such as "Name – Office Manager – Practice | LinkedIn" are UL as a lead only. The name must then be confirmed on the practice site or in NPPES.
- **X/Twitter:** NU. Not free in 2026, and small CT/MA practices are rarely active there.
- **YouTube Data API v3:** UL but low value. It needs a free key with a daily quota; I did not verify the current quota. Channel descriptions rarely name office managers.
- **TikTok:** NU. The Research API is limited to academic researchers and commercial scraping is banned (from prior knowledge, not verified this session).

### Gaps
- PPCA eligibility criteria for commercial lead-gen apps not confirmed.
- YouTube quota and TikTok research-API terms not checked this session.

## 3. Reviews and Q&A (owner responses)

### Takeaway
Owner replies to reviews, which are sometimes signed "– [Name], Office Manager", are hard to get for free. The Google Places API (New) does not appear to return owner replies (that field lives in the Business Profile API, which only the owner can use). Yelp Fusion is no longer free. Healthgrades has no public API.

### Cited Findings
- **Google Business Profile API:** owner replies are a `reviewReply` object, only reachable by the account that manages the location — [Business Profile API reviews](https://developers.google.com/my-business/reference/rest/v4/accounts.locations.reviews)
- **Google Places API (New):** reviews return name, rating, text, `flagContentUri` and `googleMapsUri`. My search found no reply field (not confirmed against the full reference) — [Places migrate-response](https://developers.google.com/maps/documentation/places/web-service/migrate-response); [content reporting](https://developers.google.com/maps/documentation/places/web-service/content-reporting)
- **Yelp Fusion:** Yelp ended free access in 2024. Plans reportedly start around $229/month after a 30-day trial, and the reviews endpoint returns only 3–7 excerpts. Sources conflict on trial availability — [TechCrunch 2024](https://techcrunch.com/2024/08/02/yelps-lack-of-transparency-around-api-charges-angers-developers); [Supergood report card](https://supergood.ai/api-report-card/yelp); [AppDeveloperMagazine](https://appdevelopermagazine.com/yelp-fusion-api-outrageous-new-pricing/)

### Inferences
- **Google reviews:** NU. No free reply field, the Places API is paid past its free credit, and Google Maps scraping is a documented dead end.
- **Yelp:** NU. Paid, excerpts only, and Yelp's ToS bans scraping.
- **Healthgrades, Zocdoc, Vitals:** NU. No public API, they are directories, and they belong on the Step 3 exclusion list anyway.
- Even where available, review responders are often unnamed or are the doctor, so the value is low.

### Gaps
- Healthgrades and Zocdoc robots/ToS were not fetched this session.

## 4. News, press releases and announcements

### Takeaway
Free keyless news search exists. GDELT DOC 2.0 and Google News RSS can surface new-practice openings, ribbon cuttings and expansions, which work as buying signals and sometimes name the owner. Coverage of small CT/MA practices is thin, and named non-physician managers rarely appear. Best use: buying signals, plus owner names to cross-check against NPPES.

### Cited Findings
- **GDELT DOC 2.0:** full-text search across 65 machine-translated languages using English keywords, returning article lists, timelines and tone — [GDELT blog](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/)
- **GDELT search window:** the blog says it was extended to 2017–present, while a third-party page says a rolling 3 months. Unresolved — [GDELT blog](https://blog.gdeltproject.org/doc-2-0-updates-1-5-year-searching-and-updated-mobile-interface/); [Jentic](https://jentic.com/apis/api.gdeltproject.org/gdelt)
- **GDELT access:** no API key per third parties, and a Python client (`gdeltdoc`, MIT license) exists — [Jentic](https://jentic.com/apis/api.gdeltproject.org/gdelt.md); [gdeltdoc on libraries.io](https://libraries.io/pypi/gdeltdoc/1.8.0)

### Inferences
- **GDELT DOC API:** UL. Free and keyless, with a "practice name + town" query per lead in a script. Results are article URLs and titles only; reading the article means fetching the publisher page under its robots.txt. Coverage of small local practices is likely low.
- **Google News RSS** (`news.google.com/rss/search?q=...`): UL. A free, widely used keyless feed. Its ToS on automated use was not verified this session; use low volume and cache results.
- **Hartford Courant, Springfield Republican/MassLive (Advance):** UL to NU. Paywalled or metered with heavy anti-bot measures. Use them only through GDELT or Google News RSS headlines and snippets, never paywall workarounds.
- **Hartford Business Journal, Patch (Hartford-area and Springfield-area towns):** UL. HBJ's "new business" and people-on-the-move items and Patch's local announcements can name owners. Check robots.txt first (not checked here).
- **PR Newswire, Business Wire, EIN Presswire:** UL. They publish RSS feeds by category, but small practices rarely issue wire releases. These mostly cover DSOs and chains, which are excluded targets anyway.
- **Chamber ribbon-cutting posts:** UL. These are usually on chamber websites or Facebook (Facebook is NU). See section 5.

### Gaps
- Robots/ToS for Patch, HBJ, MassLive and Google News RSS not fetched.
- No measured hit rate for small CT/MA practices in GDELT.

## 5. Associations and community groups

### Takeaway
Member directories (chambers, BNI) often list a contact name for each member business, but many are JavaScript-rendered member portals (ChamberMaster/GrowthZone) and their ToS vary. Professional associations (MGMA state chapters, AADOM) publish only board leaders, not member rosters, so they reach very few practices.

### Cited Findings
- **MGMA state chapters:** MGMA has state-affiliate pages and a Massachusetts/Rhode Island board-of-directors page, which lists only a 2024–2025 board. Connecticut search results showed only membership-sale pages and no public CT chapter roster — [MGMA MA-RI board](https://mgma.com/massachusetts-rhode-island/about/board-of-directors); [MGMA state leaders](https://www.mgma.com/about/state-affiliates/state-leaders); [MGMA CT membership](https://www.mgma.com/membership/connecticut)

### Inferences
- **MGMA CT/MA chapters:** NU for coverage, since board lists name maybe 10–20 people statewide. A leader is useful only when they happen to manage a target practice, and the name still needs confirming on the practice site.
- **AADOM (dental office managers association):** NU or untested. I found nothing on a CT chapter, and the member directory is presumably login-only.
- **Chambers of commerce** (MetroHartford Alliance and town chambers in West Hartford, Glastonbury, Enfield and others; the Springfield Regional Chamber and town chambers in West Springfield, Westfield and others): UL. Public directories on ChamberMaster/GrowthZone often show a business name, a contact rep name and sometimes a title. Robots.txt and ToS must be checked per chamber, and coverage of medical practices is likely modest (dental is more common than medical). The "rep" may be a front-desk person or the owner.
- **BNI chapter rosters:** UL. Chapter pages on bni*.com list member name, company and profession. Usually one dentist or chiropractor per chapter, so coverage is small. Check BNI's robots.txt and ToS before use.
- **Rotary and dental study clubs:** NU. Rosters are member-only or unstructured.

### Gaps
- No chamber or BNI robots.txt or ToS fetched.
- No CT MGMA or AADOM CT chapter page found.

## 6. Public records

### Takeaway
The strongest free record source here is the **CT Business Registry – Principals** dataset (data.ct.gov `ka36-64k6`). It is updated daily, names officers, members and managers of each entity, and links to the master business dataset. It gives owner names for CT practice LLCs and PCs. It also contains residence addresses, which the pipeline should not use. Parcel owner names (CT CAMA, MassGIS) mostly return landlords. CLIA director names are restricted in the routine data.

### Cited Findings
- **CT Business Registry – Principals** (`ka36-64k6`): updated daily. Fields include Principal Name, First/Last Name, Designation (officer/director), business and residence address blocks, Type and CREATE_DT. It joins to the master dataset on Unique_Key. Designation is Officer/Director only, with no job titles — [data.ct.gov ka36-64k6](https://data.ct.gov/api/views/ka36-64k6)
- **MassGIS parcels:** the assessor extract has about 25 elements, including state use code, owner and owner address. Use codes are standard DOR codes — [MassGIS property tax parcels](https://www.mass.gov/info-details/massgis-data-property-tax-parcels); [MassGIS parcel standard](https://www.mass.gov/info-details/massgis-standard-for-digital-parcels-and-related-data-sets)
- **CMS CLIA:** CMS publishes a Provider of Services file for clinical labs with lab name, address and CCN. A CMS memo (expired 2025-12-04) told staff to redact the lab director's name and EIN on releasable CMS-116 forms. CMS's annual Laboratory Registry PDFs list directors only for sanctioned labs — [data.gov POS Clinical Labs](https://catalog.data.gov/dataset/provider-of-services-file-clinical-laboratories); [CMS memo](https://www.cms.gov/files/document/sc-10-11-clia-expired-2025-12-04.pdf); [2025 lab registry](https://www.cms.gov/files/document/2025-laboratory-registry.pdf)

### Inferences
- **CT Business Principals:** U for CT. Join the practice name to the business master dataset (normalizing LLC/PC/PLLC) and pull principals with an officer or member/manager designation.
- **CT Business Principals, privacy and evidence:** for a small practice the principal is usually the owner-dentist or owner-physician, a real decision maker. Use only names and designation, and never ingest the residence address fields (privacy; outside the sales use case). It is a government record, so tag it `dm_source = ct_sots_principal` and accept it at medium confidence. The CLAUDE.md evidence rule names only the practice site and NPPES, so the user should approve this source first.
- **CT CAMA owner** (`rny9-6ak2`) and **MassGIS OWNER1:** UL. Owners are usually a real-estate LLC or landlord, not the practice. A match between the parcel owner and the practice or principal is a positive "owns the building" signal. Not a decision-maker source.
- **UCC filings:** NU. CT search at business.ct.gov is an interactive search, not bulk; MA UCC is a per-search web interface; and secured-party data doesn't name managers (not verified this session).
- **Court records:** NU (off-limits). CT Judicial and MA Trial Court portals bar bulk automated access and have nothing to do with decision makers.
- **USPTO trademark API:** UL but negligible. A free key is needed, and few small practices file trademarks; the owner shown is the entity or attorney.
- **FDA and OSHA establishment data:** NU. FDA registration covers device and drug makers, and OSHA inspection data names employers, not people.
- **CLIA:** NU for names. POS files carry no director name, and Registry PDFs cover sanctioned labs only. Still useful as a "has an in-office lab" signal.
- **DEA:** NU (not public).
- **CT CON filings** (OHS docket) and **MA DoN:** UL with niche coverage. Only surgery centers and imaging centers file. Filings are PDFs that name an administrator or contact person.
- **MA business registry:** already a documented dead end in the playbook (no free bulk data).

### Gaps
- Whether the CLIA POS file carries a director field in 2026 was not confirmed by layout inspection.
- CT CON docket access format not checked.
- The exact MassGIS owner field name (OWNER1) was not confirmed from the state data dictionary; only a city's dictionary was found ([Newton GIS](https://newtonma.gov/government/information-technology/gis/gis-data-dictionary/property-boundaries)).

## 7. Website-level signals (the practice's own site)

### Takeaway
The practice's own site is the highest-yield free source that passes the evidence rule. Beyond team and staff pages, the HIPAA Notice of Privacy Practices (NPP) and privacy policy often name a "Privacy Officer" or "Contact Person", frequently the office manager. schema.org JSON-LD sometimes carries `founder`, `employee` or `contactPoint`. All of this can be captured in the existing Step 4 crawl at no extra cost.

### Cited Findings
- I found no external source this session that measures how often the privacy officer is named on NPP pages. HIPAA's Privacy Rule (45 CFR 164.520) requires an NPP to give a contact person or office, but practices may list a title only. This comes from prior regulatory knowledge, not a source fetched this session, so it needs verification.

### Inferences
- **Crawl targets to add to Step 4:** `/privacy`, `/hipaa`, `/notice-of-privacy-practices`, `/npp`, linked PDFs titled "Notice of Privacy Practices", `/careers`, `/employment`, `/join-our-team` and `/meet-the-team`.
- **NPP and privacy-policy patterns:** `Privacy Officer:\s*Name`, `Contact Person`, and `HIPAA Compliance Officer`. A name tied to "Privacy Officer" at a small practice is often the office manager or owner. Record `dm_title = Privacy Officer (likely office manager)` at medium confidence.
- **schema.org JSON-LD:** parse `Person`, `employee`, `founder`, `contactPoint.name` and `JobPosting.applicationContact`. It is cheap and machine-readable, but rare on small-practice sites.
- **PDF NPPs:** need a PDF text extractor (e.g. `pypdf`, free). Cap the size at a few MB.
- **Verdict:** U, the highest-priority waterfall layer.

### Gaps
- No measured frequency of named privacy officers on small-practice NPPs.
- 45 CFR 164.520 not fetched this session.
