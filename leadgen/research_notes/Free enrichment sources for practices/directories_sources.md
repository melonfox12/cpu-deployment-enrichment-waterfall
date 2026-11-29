# Healthcare and business directories as enrichment sources for small independent medical/dental practices (Hartford County CT, Hampden County MA)

Method note: on 2026-11-28 I fetched `https://<domain>/robots.txt` for about 60 domains with a plain, honest bot User-Agent (`Mozilla/5.0 (compatible; research-bot/1.0)`). I recorded the HTTP status, the anti-bot response headers (CF-Ray = Cloudflare, X-DataDome = DataDome, X-Amz-Cf = AWS CloudFront) and the `User-agent: *` group. I also spot-checked a handful of public city listing pages. I did not retry blocked sites with a spoofed browser UA, so a "403" below means the site blocks honest bots. Robots quotes are taken verbatim from those fetches. Cited URLs point to each domain's robots.txt as fetched. ToS text could only be checked for a few sites (see Gaps).

## Q1. Source-by-source catalog (fields, access, robots, ToS, anti-bot, coverage, verdict)

### Takeaway
None of the big consumer doctor directories (Healthgrades, Zocdoc, Vitals/WebMD, Yelp, YellowPages/Superpages, MapQuest, Nextdoor, Alignable, Manta, BBB) is a clean free source. Each one either blocks all bots in robots.txt, returns 403 to an honest bot, or sits behind Cloudflare, DataDome or Turnstile, and their ToS (where checked) forbid robots. The few usable options are:
- the Delta Dental public "find-a-dentist" city pages (static, with tel links and JSON-LD);
- profile pages on DocSpot, RateMDs, Doximity and Castle Connolly, which robots.txt allows;
- the small society locators (AOA, APMA, AAOMS/MyOMS, AAO, ACA), which carry little useful contact data.

The official, low-friction paths are NPPES (already in the pipeline), Overture, and the paid Google Places API as an optional, approval-gated website/phone lookup.

### Cited Findings

#### Healthcare directories
- **Healthgrades** (healthgrades.com). Served from AWS CloudFront/S3. robots.txt `User-agent: *` includes `Disallow: /provider-search-directory/`, `Disallow: /facility-search-directory/`, `Disallow: /dir/`, `Disallow: /Appointment`, `Disallow: /autosuggest`, `Disallow: /uisvc/v1_0/EPPUIService/`. It also has 4 AI-bot-specific UA groups. Profile pages (`/dentist/...`, `/physician/...`) are not disallowed for `*`. — [robots.txt](https://www.healthgrades.com/robots.txt)
  - The old city directory URL format `/dentistry-directory/ct-connecticut/hartford` now returns HTTP 410 "This page is gone". Search/listing pages are not crawlable as static HTML. — [Healthgrades page](https://www.healthgrades.com/dentistry-directory/ct-connecticut/hartford)
  - A third-party API report says the Healthgrades ToS prohibits scraping and is enforced with IP blocking and rate limiting. This is secondary and does not quote the clause. — [Supergood API report card](https://supergood.ai/api-report-card/healthgrades)
  - Verdict: **not usable** (listing paths disallowed or gone; ToS reportedly bans scraping; profiles show phone and provider names but not office manager or email).
- **Zocdoc** (zocdoc.com). robots.txt itself returns **403** with `X-DataDome` headers and a "Please enable JS and disable any ad blocker" DataDome challenge. — [robots.txt](https://www.zocdoc.com/robots.txt)
  - A third-party scraper developer reports Zocdoc is "fronted by DataDome" and returned 0 records even from residential US proxies (self-reported, may be stale). — [Apify actor notes](https://apify.com/crawlerbros/zocdoc-healthgrades-scraper)
  - Verdict: **not usable** (bot wall; getting past it would mean bypassing anti-bot, which is out of bounds).
- **Vitals** (vitals.com, a WebMD Ignite property). Cloudflare (CF-Ray). robots.txt has `Disallow: /search`, `Disallow: /providers`, `Disallow: /doctors/*/office-locations`, `Disallow: /dentists/*/office-locations`, `Disallow: /dentists/*/credentials`, plus the same pattern for podiatrists/optometrists/chiropractors. — [robots.txt](https://www.vitals.com/robots.txt)
  - The city page `/dentists/ct/hartford` returned 200, but with Cloudflare `challenge-platform` scripts and an embedded `cfbotscore: 2` (Cloudflare flagged the request as a bot). It had 0 `tel:` links. — [Vitals Hartford page](https://www.vitals.com/dentists/ct/hartford)
  - Verdict: **not usable** (office-location pages disallowed; Cloudflare bot scoring).
- **WebMD Care / doctor.webmd.com**. Cloudflare. robots.txt has `Disallow: /api/`, `Disallow: /kapi/`, `Disallow: /doctor/.*/claim`, `Disallow: /*?*write-review`; profile pages are otherwise not disallowed. 1 AI-bot UA group (www.webmd.com has 3). — [robots.txt](https://doctor.webmd.com/robots.txt)
  - Verdict: **usable with limits / low value**. It is clinician-centric (phone and address of the practice location, no office manager, no email). The same owner and Cloudflare stack as Vitals means a bot challenge is likely.
- **Doximity** (doximity.com). CloudFront. robots.txt disallows `/sign_ups/`, `/oauth/`, `/admin/`, `/talent_finder/free/new`, `/*?noindex=*`; public `/pub/` physician profiles are not disallowed. — [robots.txt](https://www.doximity.com/robots.txt)
  - Verdict: **usable with limits / low value**. Physician-only profiles (name, specialty, office phone/address); no office manager, no email, no dentists.
- **US News Doctors** (health.usnews.com). The `User-agent: *` group only has `Disallow: /search` and `Disallow: /emailprefs`. The file has ~30 named AI/crawler UA groups (GPTBot, ClaudeBot, Anthropic-ai, CCBot, DataForSeoBot, etc.). — [robots.txt](https://health.usnews.com/robots.txt)
  - Verdict: **usable with limits / low value**. Physician-centric data sourced from Doximity; search is disallowed, so profiles can only be reached via sitemaps.
- **Sharecare** (sharecare.com). robots.txt is `User-agent: *` / `Allow: /` and explicitly allows GPTBot, ClaudeBot and PerplexityBot. — [robots.txt](https://www.sharecare.com/robots.txt)
  - Verdict: **usable with limits** (robots-permissive; its provider directory data is generic NPPES-style; ToS not checked).
- **RateMDs** (ratemds.com). Apache, no CDN bot header seen. robots.txt only disallows `/api/`, `/admin/`, `/plans/`, `/reports/`, `/doctors/*/dashboard/`, `*/*?*text=`. — [robots.txt](https://www.ratemds.com/robots.txt)
  - Verdict: **usable with limits** (robots-permissive; Canadian-centric, so sparse US small-practice coverage expected; phone/address only; ToS page at `/terms-of-use/` returned 404 and was not reviewed).
- **CareDash** (caredash.com). The robots.txt request failed to connect (HTTP 000). — [caredash.com](https://www.caredash.com/robots.txt)
  - Verdict: **not usable** (site unreachable on 2026-11-28; possibly defunct, unconfirmed).
- **Castle Connolly** (castleconnolly.com). CloudFront. robots.txt has `Disallow: /search?`, `Disallow: /top-doctors/search?`, `Disallow: /cms/`. — [robots.txt](https://www.castleconnolly.com/robots.txt)
  - Verdict: **usable with limits / low value** (only "Top Doctors", mostly hospital-affiliated specialists; few small independent practices).
- **DocSpot** (docspot.com). robots.txt has `Crawl-delay: 1`, `Disallow: /find`, `Disallow: /contact`, `Disallow: /visit`, `Disallow: /review`, `Disallow: /d/name/`, `Allow: /d/`, `Allow: /p/`. — [robots.txt](https://www.docspot.com/robots.txt)
  - My guess at a city URL (`/d/hartford-ct/dentist`) returned 404, so the real URL pattern needs to come from its sitemap. — [DocSpot](https://www.docspot.com/d/hartford-ct/dentist)
  - Verdict: **usable with limits**. It is an aggregator that often links a practice's own website (unverified). Only `/d/` and `/p/` paths are allowed, with a 1 s crawl delay. `/visit` (likely the outbound website redirect) is disallowed.
- **Doctor.com** (doctor.com). Cloudflare. robots.txt has `Disallow: /Find-A-Doctor.php`, `Disallow: /index.php`, `Disallow: /*.pdf`. — [robots.txt](https://www.doctor.com/robots.txt)
  - Verdict: **not usable** (the finder is disallowed; it is mainly a provider-marketing platform).
- **MDLinx** (mdlinx.com). robots.txt is `Allow: /` with `Disallow: /api/`, plus 5 AI-bot UA groups. — [robots.txt](https://www.mdlinx.com/robots.txt)
  - Verdict: **not usable** (a clinician news site, not a practice directory).
- **Medicare Care Compare (web)** (medicare.gov). robots.txt has `Disallow: /search/`, `Disallow: /medicare-search/`, `Disallow: /node/`. — [robots.txt](https://www.medicare.gov/robots.txt)
  - Verdict: **do not scrape the web UI; use the CMS bulk datasets instead**. The same data is downloadable from data.cms.gov provider-data, which is already in pipeline Step 1 and has no ToS problem.
- **Hartford HealthCare find-a-doctor** (hartfordhealthcare.org). IIS. robots.txt has `Disallow: /search/`, `Disallow: /webservice/`, and 1 AI-bot UA group. — [robots.txt](https://www.hartfordhealthcare.org/robots.txt)
- **Trinity Health Of New England** (trinityhealthofne.org). Drupal. robots.txt has `Disallow: /search/`. — [robots.txt](https://www.trinityhealthofne.org/robots.txt)
- **Baystate Health** (baystatehealth.org). robots.txt is `User-agent: *` / `Allow: /`. — [robots.txt](https://www.baystatehealth.org/robots.txt)
  - Verdict for all three hospital finders: **usable only as an exclusion list**. They list affiliated (system-owned or contracted) practices, which CLAUDE.md says to remove. Use their address/phone sets to flag and drop system-affiliated leads, not as lead sources.

#### Dental directories
- **ADA Find-a-Dentist** (findadentist.ada.org). Cloudflare. robots.txt has `Allow: /`, `Disallow: /*?*`, `Disallow: /terms-of-use`, `Disallow: /block`, plus 5 AI-bot UA groups. — [robots.txt](https://findadentist.ada.org/robots.txt)
  - Its terms-of-use page returned **403** to my honest bot UA (Cloudflare block). — [ADA ToS](https://findadentist.ada.org/terms-of-use)
  - Verdict: **not usable**. Search results need query strings, which are disallowed, and Cloudflare blocks bots. Profiles show the dentist's name, practice address and phone.
- **Massachusetts Dental Society** (massdental.org). It has a public Find-a-Dentist page that filters by location, dentist type, languages and payment, and it also points the public to ADA Find-a-Dentist. — [MDS find a dentist](https://www.massdental.org/find-a-dentist)
  - robots.txt has `Crawl-delay: 120`, `Disallow: /search`, `Disallow: /*?*`, `Disallow: /*.php$`. — [robots.txt](https://www.massdental.org/robots.txt)
  - Verdict: **not usable** (query-string results disallowed; a 120 s crawl delay is impractical).
- **Connecticut State Dental Association** (csda.com). Its robots.txt returned a "Site is Down for Maintenance" HTML page on 2026-11-28. I found no current public CSDA find-a-dentist page; the only lead was a 2005 CT DPH document listing CSDA (860-278-5550) as the referral contact. — [csda.com](https://www.csda.com/robots.txt); [CT DPH 2005 doc](https://PORTAL.CT.GOV/-/media/departments-and-agencies/dph/dph/oral_health/pdf/dentalsafetynet051105pdf.pdf)
  - Verdict: **not usable / unknown** (site down; no public directory confirmed).
- **1-800-Dentist** (1800dentist.com). Cloudflare, WordPress. robots.txt has `Crawl-delay: 10` and `Disallow: /wp-admin/`. — [robots.txt](https://www.1800dentist.com/robots.txt)
  - Verdict: **not usable** (a phone/referral matching service, not a browsable directory of member practices; not verified further).
- **Opencare** (opencare.com). robots.txt has `Disallow: /clinic/`, `Disallow: /doctor/`, `Disallow: /provider/`, `Disallow: /chiropractors/`, `Disallow: /physiotherapists/`. — [robots.txt](https://www.opencare.com/robots.txt)
  - Its ToS forbids users to "use any data mining, robots, or similar data gathering or extraction methods". — [Opencare terms](https://www.opencare.com/terms/)
  - Verdict: **not usable**.
- **Dentistry.com**. Cloudflare, WordPress. robots.txt has `Crawl-delay: 10` and `Disallow: /wp-admin/`. — [robots.txt](https://www.dentistry.com/robots.txt)
  - Verdict: **unknown / low value** (directory content not confirmed).
- **Delta Dental national find-a-dentist** (deltadental.com). It has static SEO city pages such as `/member/find-a-dentist/connecticut/hartford-dentists`. That page returned **200** with no CAPTCHA/challenge markers, 11 `tel:` links and 9 JSON-LD blocks (fetched as a one-off structure check). — [Delta Dental Hartford page](https://www.deltadental.com/member/find-a-dentist/connecticut/hartford-dentists)
  - `/robots.txt` returned a ~105 KB HTML page instead of a robots file, so no robots rules were published at that path on 2026-11-28. — [deltadental.com/robots.txt](https://www.deltadental.com/robots.txt)
  - **Delta Dental of MA** (deltadentalma.com) robots.txt only disallows `/sitecore/` paths. — [robots.txt](https://www.deltadentalma.com/robots.txt)
  - Verdict: **usable with limits**. Network dentists only; gives practice name, address and phone. The ToS was not reviewed and must be checked before use.
- **Cigna dental directory** (cigna.com). robots.txt is Drupal-style (`Disallow: /core/`, `/profiles/`, `/user/login`). The provider directory is a separate app (not checked). — [robots.txt](https://www.cigna.com/robots.txt)
  - Verdict: **unknown** (the directory host/robots for hcpdirectory was not checked).

#### Specialty societies
- **AAO (orthodontists)**: aaoinfo.org robots.txt is `User-agent: *` / `Disallow:` (nothing disallowed), on Cloudflare. — [robots.txt](https://www.aaoinfo.org/robots.txt)
  - The consumer locator domain mylifemysmile.org did not connect (HTTP 000). — [mylifemysmile.org](https://mylifemysmile.org/robots.txt)
  - Verdict: **usable with limits** (if the locator loads; the locator UX was not checked).
- **AAPD** (aapd.org): only admin/testing paths are disallowed; Cloudflare. — [robots.txt](https://www.aapd.org/robots.txt)
  - Verdict: **usable with limits** (the Find-a-Pediatric-Dentist tool was not checked).
- **AAOMS / MyOMS** (oral surgeons): `Crawl-delay: 10`, `Disallow: /wp-admin/`; Cloudflare. — [myoms.org robots.txt](https://myoms.org/robots.txt); [aaoms.org robots.txt](https://www.aaoms.org/robots.txt)
  - Verdict: **usable with limits** (10 s crawl delay; only a few dozen oral surgeons in these counties expected).
- **APTA Find a PT** (aptaapps.apta.org; consumer site choosept.com): aptaapps returned 404 for robots.txt, which means no rules; choosept.com only disallows `/EPiServer/CMS/` and `/Util/`. — [aptaapps](https://aptaapps.apta.org/robots.txt); [choosept robots.txt](https://www.choosept.com/robots.txt)
  - Verdict: **usable with limits** (member PTs; the locator is likely a form/JS app, not verified).
- **ACA chiropractor finder** (acatoday.org, handsdownbetter.org) and **ICA** (chiropractic.org): `Disallow:` (nothing) or only `/wp-admin/`; ACA is on Cloudflare. — [acatoday](https://www.acatoday.org/robots.txt); [handsdownbetter](https://handsdownbetter.org/robots.txt); [chiropractic.org](https://www.chiropractic.org/robots.txt)
  - **Massachusetts Chiropractic Society** (masschiro.org): only WooCommerce/wp-admin paths are disallowed. — [robots.txt](https://www.masschiro.org/robots.txt)
  - The CT chiro association domain I guessed (ctchiro.org) did not connect; the correct domain was not confirmed.
  - Verdict: **usable with limits**.
- **AOA Doctor Locator** (aoa.org): `Crawl-delay: 5`, `Disallow: /Search`, `Disallow: /sign-in`, `Disallow: /login`, `Disallow: /Affiliates/MA/Documents/`. — [robots.txt](https://www.aoa.org/robots.txt)
  - Verdict: **usable with limits** (results must not come via `/Search`; check whether the locator is on a separate host).
- **APMA podiatrist finder** (apma.org): `Crawl-Delay: 5`, `Disallow: /admin/`, `/tasks/`, `/config/`. — [robots.txt](https://www.apma.org/robots.txt)
  - Verdict: **usable with limits**.
- **ASHA ProFind** (find.asha.org): robots.txt is 404 (no rules), on Cloudflare. — [find.asha.org](https://find.asha.org/robots.txt)
  - Verdict: **usable with limits** (Cloudflare may challenge; not tested).
- **AAD Find a Dermatologist** (find-a-derm.aad.org): `Disallow: /search`. — [robots.txt](https://find-a-derm.aad.org/robots.txt)
  - Verdict: **not usable** (results live under `/search`).
- **CSMS** (csms.org): robots.txt returned 404 (no rules). — [csms.org](https://www.csms.org/robots.txt)
  - **MMS** (massmed.org): `Disallow: /workarea/`, `/widgets/`. — [robots.txt](https://www.massmed.org/robots.txt)
  - Verdict: **unknown** (I found no public physician directory on either; membership directories are usually member-only, unconfirmed).

#### General business directories
- **Google Business Profile via Places API (New)**: `websiteUri` and `nationalPhoneNumber` are Enterprise-tier fields, and asking for any Enterprise field bills the whole request at the Enterprise SKU. — [Place Data Fields](https://developers.google.com/maps/documentation/places/web-service/data-fields?authuser=3); [Places SKU details](https://developers.google.com/maps/billing-and-pricing/sku-details/places)
  - Each Enterprise SKU has 1,000 free requests per month (since March 1, 2025, replacing the $200 credit). — [Pricing categories](https://developers.google.com/maps/billing-and-pricing/pricing-categories); [March 2025 changes](https://developers.google.com/maps/billing-and-pricing/march-2025)
  - Policy: you must not pre-fetch, cache or store Places content beyond the allowed exceptions; `place_id` may be stored indefinitely. — [Places policies](https://developers.google.com/maps/documentation/places/web-service/policies?authuser=6)
  - Verdict: **usable with limits (needs a key, billing account and the user's approval: not on CLAUDE.md's approved list)**. Best source for a practice's own website URL and phone, but the storage terms conflict with keeping results in a CSV.
- **Yelp**: the site robots.txt is `User-Agent: *` / `Disallow: /`, allowing only named search/social bots (Googlebot, BingPreview, LinkedInBot, etc.). — [robots.txt](https://www.yelp.com/robots.txt)
  - The Fusion API (now the "Yelp Places API") allows caching content for at most 24 hours; business IDs may be stored indefinitely. — [Yelp Fusion FAQ](https://yelp-developers.readme.io/docs/fusion-faq)
  - Pricing is reported as monthly plans of $229 / $299 / $643 with a 30-day, 5,000-call trial, read via a mirror of Yelp's page, so it needs confirming. — [Yelp Places API (mirror)](https://scriptagc.wasmer.app/https_business_yelp_com/data/products/fusion)
  - Earlier, in 2024, Yelp ended free access, which angered developers. — [TechCrunch 2024](https://techcrunch.com/2024/08/02/yelps-lack-of-transparency-around-api-charges-angers-developers)
  - Verdict: **not usable** (site disallows all; the API is paid and needs approval, and its 24 h caching cap conflicts with the pipeline).
- **BBB** (bbb.org). Cloudflare. robots.txt has `Disallow: /*?`, `Disallow: /accredited-business-directory/*?`, `Disallow: /business-reviews/*`, `Allow: /us/*/*/profile/*/*?`, plus 6 AI-bot UA groups. — [robots.txt](https://www.bbb.org/robots.txt)
  - The category page `/us/ct/hartford/category/dentist` returned 200 with 16 `tel:` links, but the HTML contains CAPTCHA/`challenge-platform` markers (Cloudflare). — [BBB Hartford dentists](https://www.bbb.org/us/ct/hartford/category/dentist)
  - Verdict: **usable with limits**. Profiles sometimes list the business website and a named "Business Management" contact (owner/manager), which is a rare source of names. Pagination via `?page=` is disallowed and Cloudflare may challenge, so expect low throughput.
- **MetroHartford Alliance** (metrohartford.com, Squarespace): `Disallow: /search`, `/api/`, `/*?format=json`, plus 4 AI-bot UA groups. — [robots.txt](https://www.metrohartford.com/robots.txt)
- **Springfield Regional Chamber** (springfieldregionalchamber.com): `User-agent: *` / `Disallow:` (nothing disallowed). — [robots.txt](https://www.springfieldregionalchamber.com/robots.txt)
  - Verdict for both chambers: **usable with limits**. Member listings usually show the website, phone and sometimes a named contact, but only cover dues-paying members (few small medical practices). Directory structure not checked.
- **Manta** (manta.com). Cloudflare. robots.txt has `Disallow: /search`, `/mb*`, `/profile/`, `/claim/`, `/member`; it allows `/c/*` and `/ic/*` company pages; 3 AI-bot UA groups. — [robots.txt](https://www.manta.com/robots.txt)
  - The ToS page returned **403** to an honest bot. — [Manta ToS](https://www.manta.com/terms-of-service)
  - Verdict: **not usable** (Cloudflare blocks honest bots; data is often stale).
- **YellowPages** and **Superpages** (both Thryv): robots.txt itself returned **403** from Cloudflare to an honest bot. — [yellowpages robots](https://www.yellowpages.com/robots.txt); [superpages robots](https://www.superpages.com/robots.txt)
  - Verdict: **not usable**.
- **Yahoo Local** (local.yahoo.com): `Disallow: /local`, `/search`, `/reviews`, `/api/`, `/_px/api/` (the last indicates PerimeterX); Cloudflare; 6 AI-bot UA groups. — [robots.txt](https://local.yahoo.com/robots.txt)
  - Verdict: **not usable**.
- **MapQuest**: `User-agent: *` / `Disallow: /`, allowing only named bots (Googlebot, bingbot, Applebot, social). — [robots.txt](https://www.mapquest.com/robots.txt)
  - Verdict: **not usable**.
- **Bing** (bing.com): `Disallow: /local`, `Disallow: /entities/search`, `Disallow: /api/`, with `Allow: /api/maps/`. — [robots.txt](https://www.bing.com/robots.txt)
  - Verdict: **not usable via the website**. The paid Bing Search/Maps APIs were not evaluated (Bing Search API retirement status not checked).
- **Nextdoor**: `User-agent: *` / `Disallow: /` (only `/link_preview_image/` and `/for_sale_and_free/` allowed). — [robots.txt](https://nextdoor.com/robots.txt)
  - Verdict: **not usable**.
- **Alignable**: `User-Agent: *` / `Disallow: /`. — [robots.txt](https://www.alignable.com/robots.txt)
  - Verdict: **not usable** (it would otherwise be a good source of owner names).
- **BNI** (bni.com): `Disallow:` (nothing disallowed). — [robots.txt](https://www.bni.com/robots.txt)
  - bniconnect.com did not connect. — [bniconnect.com](https://www.bniconnect.com/robots.txt)
  - Verdict: **usable with limits** (chapter rosters show member name + business + profession; one dentist/chiro per chapter at most, so tiny coverage; structure not checked).
- **Angi**: robots.txt allows `/` and disallows `/companylist/t/`, `/write-review/`, `/*?postalCode=`. — [robots.txt](https://www.angi.com/robots.txt)
  - Verdict: **n/a** (home services, not medical).
- **NPIdb** (npidb.org): robots.txt returned **403** from Cloudflare. — [npidb.org](https://www.npidb.org/robots.txt)
  - Verdict: **not usable** (and unnecessary: it is a mirror of NPPES).
- **Apple Maps**: no public listing site to scrape. The Apple Maps Server API needs an Apple Developer account (not researched further). Verdict: **not usable** without an account.

### Inferences
- The robots/anti-bot pattern confirms the CLAUDE.md rule that directories are evidence hints, not "the website". The only directories that can be read at scale without breaking robots.txt or bot walls are Delta Dental's static city pages, DocSpot `/d/` and `/p/` pages, BBB profiles (low throughput), the Springfield chamber, and the society locators. Each covers a small slice of the target list.
- **Directories that show a practice's own website URL** (useful for website discovery, still to be verified under the evidence rule): Google Places (`websiteUri`, paid), Yelp API (paid), BBB profiles, chamber member listings, DocSpot, Healthgrades/Vitals/WebMD profiles (often present, but those are off-limits), Manta, and YellowPages (off-limits). Delta Dental city pages carry website links in their JSON-LD (the "website"/"url" hint count was 30 on the Hartford page, but I did not confirm these are practice-site URLs).
- **Directories that show an owner or office manager name**: realistically only BBB ("Business Management" / principal contacts on profiles), chamber listings (named member rep), BNI rosters, and Alignable (blocked). Clinical directories (Healthgrades, Zocdoc, Vitals, ADA, society locators) show **provider names only**, never office managers or emails. For decision makers, the practice's own site plus the NPPES authorized official stay the main sources.
- None of the directories shows staff emails, so email discovery must come from crawling practice websites (Step 4).
- Hospital "find a doctor" sites (HHC, Trinity Health Of New England, Baystate) are best used to build an exclusion list of system-affiliated addresses and phones. This fits the Step 2 removal rule.

### Gaps
- I could not retrieve primary ToS text for Healthgrades, Vitals/WebMD (the fetch returned only CSS), Doximity, RateMDs, Castle Connolly, Manta (403) or ADA (403). Their ToS stance is unverified apart from the Healthgrades secondary report and Opencare's explicit robots ban.
- I did not test whether the society locators (AAO, AAPD, AOA, APMA, ASHA, APTA, ACA) are JS apps or static HTML, or what fields they show (website/phone).
- The CT Chiropractic Council and CSDA domains/directories were not confirmed (csda.com was in maintenance; ctchiro.org didn't resolve).
- The Delta Dental ToS was not reviewed. The absence of robots.txt does not mean the ToS permits scraping.
- Yelp's current pricing comes from a mirror of Yelp's page and needs confirming on business.yelp.com.
- Coverage figures for small CT/MA practices in each directory were not measured (that would need per-lead lookups, which CLAUDE.md forbids outside scripts). The coverage notes above are qualitative.
- Bing Search API and Apple Maps Server API availability and terms as of Nov 2026 were not researched.
