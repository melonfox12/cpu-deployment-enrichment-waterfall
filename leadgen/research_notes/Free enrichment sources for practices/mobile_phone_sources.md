# Free Sources for Decision-Maker Mobile Numbers and Line-Type Checks (Hartford County CT / Hampden County MA practices)

Research date: 2026-11-28. Budget-limited pass (about 17 tool calls). Several sites (TruePeopleSearch, FastPeopleSearch, Whitepages) refused automated fetches of even their robots.txt, which is itself a finding. No real person's number was looked up or recorded.

## People-search sites (TruePeopleSearch, FastPeopleSearch, Whitepages, Spokeo, BeenVerified, ThatsThem, Nuwber, Radaris, USPhoneBook, PeopleFinders, Intelius, CyberBackgroundChecks, SearchPeopleFree, ZabaSearch, 411.com, AnyWho)

### Takeaway
None of these is usable for an automated waterfall under the pipeline's rules (CLAUDE.md 2.4: no CAPTCHA solving, no proxy rotation, no getting around blocks). The free ones that show phones sit behind Cloudflare. Scraper vendors say they need residential proxies and escalate to CAPTCHAs. Connecticut's 2025-2026 privacy amendments also target people-search data specifically. Verdict for every site in this group: **not usable** for automation. At most, a human rep could do a manual lookup on a website, within each site's ToS, and that is outside this pipeline's scope.

### Cited Findings
- TruePeopleSearch and FastPeopleSearch are behind Cloudflare. A scraping-vendor guide rates TruePeopleSearch "Medium" difficulty and says the sites "escalate to traditional CAPTCHAs when they detect automated patterns." Non-US IPs are blocked, and datacenter IPs and VPNs fail Cloudflare's IP-reputation check. — [scrape.do: TruePeopleSearch scraping](https://scrape.do/blog/true-people-search-scraping); [scrape.do: FastPeopleSearch scraping](https://scrape.do/blog/fast-people-search-scraping)
- An Apify actor listing says FastPeopleSearch, TruePeopleSearch and That'sThem "are protected by Cloudflare and block datacenter IPs," and real data needs a residential proxy group. Standard approaches get HTTP 403. — [Apify skip-tracer actor](https://apify.com/datasiphon/skip-tracer); [Apify FastPeopleSearch actor](https://apify.com/jungle_synthesizer/fastpeoplesearch-people-search-scraper)
- Users report Cloudflare "Access Denied (Error: 1020)" firewall-rule blocks on fastpeoplesearch.com. — [Cloudflare Community](https://community.cloudflare.com/t/please-help-fastpeoplesearch-com/289986)
- A third-party reviewer found that truepeoplesearch.com/removal and /terms "both returned a persistent Cloudflare challenge," so even the ToS could not be read. — [RecordingLaw opt-out guide (2026)](https://www.recordinglaw.com/us-laws/data-privacy-laws/data-broker-opt-out/truepeoplesearch-opt-out/)
- Direct check in this research: the fetch tool could not retrieve robots.txt for truepeoplesearch.com, fastpeoplesearch.com or whitepages.com. All three were refused. — (first-hand observation, 2026-11-28)
- Connecticut CTDPA, 2025 amendments (SB 1295, effective July 1, 2026): these narrowed "publicly available information." The 2026 omnibus (SB 4, signed May 27, 2026) excludes data created by combining personal data with public information from "publicly available." It extends deletion rights to public information compiled into a freely available consumer profile. It also creates a data-broker registry ($2,500 a year) with centralized deletion. — [FPF](https://fpf.org/blog/third-times-the-charm-connecticut-enacts-annual-privacy-update/); [Mintz 2026-06-18](https://www.mintz.com/insights-center/viewpoints/2826/2026-06-18-connecticut-adopts-far-reaching-amendments-its); [Hunton](https://www.hunton.com/privacy-and-cybersecurity-law-blog/connecticut-privacy-law-updates-data-broker-rules-geolocation-sale-ban-surveillance-pricing-restrictions-and-genetic-data-regulations); [WilmerHale 2026-07-31](https://www.wilmerhale.com/en/insights/blogs/wilmerhale-privacy-and-cybersecurity-law/20260731-connecticut-amends-its-data-privacy-act-to-increase-data-protections)
- The CT AG's privacy report flagged people-search sites and the "publicly available" exemption, and recommended narrowing it so these entities are covered. Practitioner summaries say the 2026 amendments narrow that exemption to reduce people-search reliance on it. — [Kelley Drye snapshot of CT AG report](https://s3.amazonaws.com/cdn.kelleydrye.com/content/uploads/pdf-snapshots/connecticuts-privacy-report-highlights-rising-expectations-for-businesses-20260302100605.pdf); [Inside Privacy](https://www.insideprivacy.com/state-privacy/connecticut-enacts-omnibus-privacy-law/)

### Inferences
- Getting through Cloudflare at scale would take residential proxies or challenge solving, which CLAUDE.md 2.4 prohibits. The free people-search sites are therefore a **dead end** for this pipeline and should be logged as one.
- Compiling people-search phone data with practice data into a call list is arguably "combining personal data with public information." After SB 4 that may no longer count as exempt "publicly available" data under the CTDPA. The CTDPA has applicability thresholds (number of consumers processed), so whether it reaches a small cleaning company is a separate question for counsel.
- People-search data is mostly consumer and residential data (home landlines, personal cells). For an owner's personal cell it may be accurate, but tying it to the practice fails the pipeline's evidence rule (2.3) unless the same number also appears on a practice source.
- Whitepages Pro / Ekata (now Mastercard Identity) is an enterprise paid API, so it is excluded under "free only." This is from background knowledge; no pricing page was verified in this pass.

### Gaps
- I could not read the robots.txt or ToS for any of the 16 sites (fetches blocked, budget exhausted). Most people-search ToS are believed to ban automated access and FCRA-purpose use, but this is **unverified** here. Someone should read each ToS manually in a browser.
- I found no source on bot protection for Spokeo, BeenVerified, Nuwber, Radaris, USPhoneBook, PeopleFinders, Intelius, CyberBackgroundChecks, SearchPeopleFree, ZabaSearch, 411.com or AnyWho beyond the Cloudflare reports above.
- FCRA: I found no source on whether people-search data used for B2B telemarketing (not eligibility decisions) triggers the FCRA. Massachusetts has no comprehensive privacy act equivalent to the CTDPA in force (not verified in this pass).
- I found no hit-rate data for CT/MA small-business owners.

## Phone intelligence APIs (line type, carrier, CNAM)

### Takeaway
For a "is this a mobile?" check, **Twilio Lookup v2 Line Type Intelligence ($0.008)** remains the approved and best option. Formatting and validation are free, but line type is not. **Numverify's free plan (100 requests a month, with carrier and line type)** is the only verified truly free line-type source, and it is useful only for testing. **Telnyx** is cheaper for CNAM ($0.003) but has no free tier. For mobiles, CNAM usually returns little (inference below).

### Cited Findings
- Twilio Lookup v2 prices: Formatting and validation **free**; Line Type Intelligence **$0.008** per request; Caller Name (CNAM) **$0.01** per request (US only); Identity Match $0.10; Line Status $0.007 → $0.00385 tiered; Reassigned Number $0.02 → $0.0015 tiered; SMS Pumping Risk free in North America; SIM swap and call forwarding through sales. — [Twilio Lookup pricing](https://www.twilio.com/en-us/user-authentication-identity/pricing/lookup)
- Twilio offers a general free trial ("no credit card required"). No Lookup-specific free tier is listed. — [Twilio pricing](https://www.twilio.com/en-us/user-authentication-identity/pricing)
- Telnyx Number Lookup prices: LRN $0.0015 per query; MCC/MNC (carrier) $0.0025; CNAM $0.003; Enhanced Caller Name $0.02; Caller Identity $0.044. No free tier or credits listed, $0 platform fee, free sign-up. — [Telnyx Number Lookup pricing](https://telnyx.com/pricing/number-lookup)
- Numverify (APILayer) free plan: 100 requests a month with no time limit, HTTPS on all plans, and "Carrier & Line Type Detection" included. Basic paid plan is $14.99 a month. — [Numverify product page](https://numverify.com/product)

### Inferences
- Telnyx MCC/MNC ($0.0025) gives the carrier and can show whether a number is wireless from the carrier's network type, at a third of Twilio's price. It is still paid, so it needs approval.
- CNAM on US mobiles usually returns blank, "WIRELESS CALLER," or a city/state, because carriers rarely publish wireless subscriber names to CNAM databases. Background knowledge; not verified with a source in this pass. CNAM is not a reliable way to tie a mobile to a named decision maker, so treat a CNAM name match as a bonus signal only.
- Numverify's line-type data comes from number-block assignment (original carrier), so ported numbers (landline to VoIP or mobile) may be misclassified. Twilio's ported-number awareness should be better (inference).

### Gaps
- Not checked in this pass: Abstract API Phone Validation, Veriphone, NumLookupAPI, OpenCNAM, Plivo Lookup, Vonage Number Insight, freecarrierlookup.com (free tiers, ToS, CAPTCHA). From background knowledge, Abstract and Veriphone have small free monthly tiers (around 100-1,000) and freecarrierlookup.com uses a CAPTCHA and bans automation. These are unverified and should be checked before use.

## Business sources that sometimes list owner cell numbers

### Takeaway
I did not verify this group with sources in this pass. Based on the pipeline playbook context and background knowledge, the best free, compliant mobile sources are (1) the **NPPES authorized-official phone**, which is free bulk data and sometimes a personal cell, confirmed with a Twilio line-type check; (2) **practice-website direct or "text us" numbers** next to a named decision maker; and (3) **job postings**. All need a line-type check and the evidence rule.

### Cited Findings
- No sources were retrieved for this question in this pass (tool budget).

### Inferences (unverified, background knowledge; verify before relying on them)
- **NPPES authorized-official phone** (bulk NPI file column "Authorized Official Telephone Number"): free, public, and allowed for automated use (CMS provides bulk downloads). It is often the practice main line, sometimes the owner's cell. Verdict: **usable**, the best free mobile candidate. Run Twilio line type to classify it.
- **CT business registry (CONCORD / data.ct.gov business master and principals)**: lists principal names and addresses. Phones are generally not included. Use for names, not mobiles.
- **CT DPH and MA board license lookups**: these return licensee name, license number, status and sometimes an address, not phones. Lookup forms may have bot terms. Use for names only.
- **SAM.gov entity POCs**: phones appear only in restricted or API-key data, and few small practices register. Low yield.
- **CMS Open Payments**: physician names and addresses, no phones. Not useful for mobiles.
- **Domain WHOIS/RDAP**: almost always privacy-redacted since GDPR (2018). Phones rarely appear. Low yield.
- **Google Business Profile, Facebook, Instagram contact buttons**: these usually show the main line. Scraping Google Maps is a documented dead end (CLAUDE.md 2.4), and Facebook/Instagram need logins and ban scraping. **Not usable** for automation.
- **Job postings (Indeed, Craigslist "call/text")**: Indeed bans scraping and uses bot protection. Craigslist ToS bans automated access. **Not usable** for automation.
- **Practice websites**: "text us" numbers are often SMS-enabled VoIP or landline numbers (practice software such as Weave or Podium), not personal mobiles. A direct cell next to a named manager is rare but the strongest evidence. **Usable** (already in Steps 4-5).

### Gaps
- I found no measured rate for how often NPPES authorized-official phones are mobiles. This could be measured on the project's own data with a small paid Twilio sample after approval.
- I did not confirm whether a CT business-principals dataset with phones exists on data.ct.gov.

## Contact-enrichment free tiers that return mobiles

### Takeaway
Free tiers are tiny: roughly **3-10 mobiles a month per account** (Apollo about 5-9, Lusha about 4-8, Kaspr 5, Datagma about 3, FullEnrich 5 once, Prospeo up to 10). Most need a business-email signup and are used through a web UI or extension, not a free API. For a list of hundreds of practices, free tiers serve only as a **manual spot-check** of Tier 2-3 leads. Verdict: **usable with limits** (manual only); not a scalable automated source.

### Cited Findings
- Comparison checked Nov 6, 2026: Apollo free plan about 5 mobile credits a month (third-party), 8 credits per mobile on paid plans. Lusha 40 credits a month, 5 credits per phone (8 via waterfall), up to 8 reveals. RocketReach free plan: phones only on paid Pro. Kaspr 5 phone credits a month. Seamless.AI 50 one-time credits. Swordfish trial ("unlimited" fair use, card reportedly required). FullEnrich 50 one-time credits, 10 per mobile, so up to 5 mobiles, and nothing charged when nothing is found. Datagma 100 credits a month at 30 per mobile, about 3 mobiles. LeadMagic: no free reveals. Prospeo 100 credits a month at 10 per mobile. Clay free plan excludes phone enrichment. Paid entry-plan mobiles cost about $0.50-0.80. — [Skipcall: free B2B phone numbers (Nov 2026)](https://skipcall.io/en/blog/free-b2b-phone-numbers)
- Sources disagree on Apollo: 75 credits a month, about 9 phones at 8 credits each, versus about 5 mobile credits a month. They also disagree on Lusha: 5 versus 10 credits per phone. — [ZoomInfo pipeline on Apollo pricing](https://pipeline.zoominfo.com/sales/apollo-pricing); [CASRAI Lusha pricing](https://www.casrai.org/guides/lusha-pricing); [Apollo vs Lusha](https://www.apollo.io/insights/apollo-vs-lusha)
- Apollo explains its credit usage (mobile credits are separate from email credits). — [Apollo Knowledge Base: credits](https://knowledge.apollo.io/hc/en-us/articles/9527776320781-What-Are-Credits)

### Inferences
- Creating several accounts to multiply free credits would likely breach these vendors' ToS. It also needs account creation, which needs user approval under CLAUDE.md section 5.
- These databases are built around LinkedIn-present professionals. Office managers at small CT/MA dental practices are often thin on LinkedIn, so hit rates are likely below vendors' headline figures (inference; no data found).

### Gaps
- I did not verify SignalHire or ContactOut free tiers (conflicting reviews).
- I did not check ToS terms on API or automation use of free plans. Free plans generally lack API access, per the absence of any statement in the comparison.
- I found no US small-business mobile hit-rate figures from any source.

## Compliance context for calling mobiles (TCPA, National DNC, CT 42-288a, MA c.159C, Reassigned Numbers Database)

### Takeaway
A live rep **manually dialing** a mobile avoids the TCPA autodialer and prerecorded-message consent rules. Wireless numbers can still be on the National DNC Registry, and the "business call" defense is weak when the number is the decision maker's personal cell. Connecticut's 2023 amendment (PA 23-98 / SB 1058) widened state telemarketing rules to any CT-area-code number. Massachusetts c.159C covers "consumers" buying goods "primarily for personal, family or household purposes," so a genuine B2B cleaning pitch arguably falls outside it. **Scrub every mobile against the National DNC list and the CT DNC list before calling** (already planned as `dnc_status = unscrubbed`). Consider the FCC Reassigned Numbers Database.

### Cited Findings
- The FCC's 2003 TCPA order applied the National DNC Registry to "residential subscribers" and does not bar calls to businesses. The FCC declined to add an express business-number exemption. — [FCC 2005 order via govinfo](https://www.govinfo.gov/content/pkg/FR-2005-04-13/html/05-7346.htm)
- The FCC's 2012 rules require prior express written consent for **autodialed or prerecorded** telemarketing calls to wireless numbers, and the established-business-relationship exemption does not cover wireless numbers. — [FCC 12-21 Report & Order](https://docs.fcc.gov/public/attachments/FCC-12-21A1_Rcd.pdf); [Federal Register 2012-06-11](https://www.govinfo.gov/content/pkg/FR-2012-06-11/html/2012-13862.htm)
- The FTC TSR exempts most business-to-business calls, but the exemption is limited (for example, it does not cover pivoting to a personal pitch). — [MarketingProfs on TSR B2B exemption](https://www.marketingprofs.com/articles/2018/34679/the-b2b-exemption-to-the-telemarketing-sales-rule); [2024 TSR final rule](https://www.federalregister.gov/documents/2024/04/16/2024-07180/telemarketing-sales-rule)
- Practitioner commentary notes that some state DNC laws lack a clear B2B exemption, so state law must be checked separately. — [Slideshare B2B TCPA webinar (weak source)](https://www.slideshare.net/slideshow/contact-center-compliance-b2b-non-profit-tcpa-webinar/56381238)
- Connecticut SB 1058 (Public Act 23-98, signed June 26, 2023) did the following: broadened the state's telemarketing and DNC laws; covers calls to a CT resident **or any number with a Connecticut area code**; created a rebuttable presumption that such calls happen in CT; added a state definition of prior express written consent stricter than the TCPA's. Sources disagree on the effective date (July 1 versus October 1, 2023). — [CT OLR 2023-R-0300](https://prdext3.cga.ct.gov/2023/rpt/pdf/2023-R-0300.pdf); [CT bill summary](https://www.cga.ct.gov/2023/SUM/PDF/2023SUM00098-R03SB-01058-SUM.PDF); [Manatt on SB 1058](https://www.manatt.com/insights/newsletters/tcpa-connect/connecticut-senate-bill-1058); [Mondaq](https://webiis10.mondaq.com/unitedstates/telecoms-mobile-cable-communications/1337016/connecticut-broadens-its-telemarketing-laws)
- The authoritative text of CGS 42-288a is chapter 743m at cga.ct.gov. The fetch failed on a certificate error, so I did not quote it. — [CGS chap. 743m](https://www.cga.ct.gov/CURRENT/PUB/chap_743m.htm)
- MA G.L. c.159C §1: "consumer" means an individual MA resident who is a prospective recipient of consumer goods or services, defined as those "primarily for personal, family or household purposes." The definitions do not mention wireless numbers. — [MA G.L. c.159C §1](https://malegislature.gov/Laws/GeneralLaws/PartI/TitleXXII/Chapter159C/Section1)
- FCC Reassigned Numbers Database (reassigned.us): it gives a TCPA safe harbor to callers who have consent and query the database. Queries can be single numbers (up to 50) or batches (up to 250,000). Pricing reported in 2022 included an extra-small tier of $10 a month for up to 1,000 queries. Current fees are not verified. — [FCC RND page](https://www.fcc.gov/reassigned-numbers-database); [TransNexus 2022 price changes](https://transnexus.com/blog/2022/reassigned-numbers-database-price-changes/)

### Inferences
- The RND safe harbor depends on *consent*. Cold B2B manual calls have no consent, so the RND mainly helps catch stale numbers. Twilio's Reassigned Number add-on ($0.02, tiered) is an alternative.
- CT's area-code rule means a practice owner with an 860/959 cell is covered by CT rules even if they live in Massachusetts. Treat every lead under the stricter CT standard.
- A cleaning service sold to a practice is a business purchase, which supports B2B treatment under MA c.159C and the TSR. A personal cell, though, may be registered on the National DNC list as a "residential subscriber," and the FCC applies the DNC rules to wireless numbers. Scrubbing is the safe default. Confirm with counsel.

### Gaps
- I did not retrieve the current text of CGS 42-288a (certificate error): exact calling hours, the B2B exemption, and whether it covers business-to-business calls.
- I did not verify MA c.159C calling-hour rules or the MA DNC list's coverage of wireless numbers.
- I did not confirm the National DNC Registry access fee for 2026 (SAN subscription; the first five area codes are traditionally free).
- I did not verify current RND fees.

## Summary verdict table (for the waterfall)

| Source | Returns | Access | Free tier | Anti-bot / ToS | Verdict |
|---|---|---|---|---|---|
| NPPES authorized-official phone | Phone (sometimes cell) | Bulk file / API | Free | Public data, automation OK | **Usable** (unverified mobile rate) |
| Practice website direct numbers | Direct line / cell next to DM | HTML/JS | Free | Respect robots.txt | **Usable** |
| Twilio Lookup v2 line type | Mobile/landline/VoIP, carrier | API | Validation free; line type $0.008 | Approved paid | **Usable (paid, ask first)** |
| Twilio CNAM | Caller name (weak on mobiles) | API | $0.01 | Approved paid | Usable with limits |
| Telnyx Number Lookup | Carrier, CNAM $0.003 | API | None | Account needed | Not free; needs approval |
| Numverify | Line type, carrier | API | 100 a month | Key needed | Usable with limits (testing only) |
| Apollo/Lusha/Kaspr/Datagma/FullEnrich/Prospeo free tiers | Mobile | Web UI/extension | about 3-10 mobiles a month | Account needed; multi-account likely a ToS breach | Usable with limits (manual only) |
| RocketReach, LeadMagic, Clay free | none | n/a | No free phones | n/a | Not usable |
| TruePeopleSearch / FastPeopleSearch / ThatsThem | Consumer phones | HTML | Free to view | Cloudflare, CAPTCHA escalation, residential proxies needed | **Not usable** (anti-bot; CTDPA risk) |
| Whitepages (and Pro/Ekata) | Consumer phones / enterprise API | HTML / paid API | Paid | robots.txt fetch refused | **Not usable** |
| Other people-search sites (Spokeo, BeenVerified, etc.) | Consumer phones | HTML, mostly paywalled | Mostly paid | Not verified | **Not usable** (paid/login or unverified) |
| Google Maps/GBP, Facebook, Instagram, Indeed, Craigslist | Main lines | JS/login | n/a | Login and anti-scraping ToS; Maps is a documented dead end | **Not usable** |
| WHOIS/RDAP, Open Payments, SAM.gov, license lookups | Rarely phones | API/HTML | Free | n/a | Names only; no mobile value |
