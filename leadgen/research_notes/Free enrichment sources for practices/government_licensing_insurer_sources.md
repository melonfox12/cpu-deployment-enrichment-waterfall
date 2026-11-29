# Free government, licensing and insurer data sources for decision-maker enrichment (Hartford County CT / Hampden County MA medical and dental practices)

Research date: 2026-11-28. About 26 tool calls. Several official pages returned HTTP 403 to the fetch tool (uhc.com, several mass.gov pages), so some points rely on search snippets. Those are flagged. Anything marked "Inference" is not directly cited and should be verified before you build on it.

Quick verdict table (details and citations below):

| Source | DM name/title | Phone (mobile possible?) | Email | Website | Access | Verdict |
|---|---|---|---|---|---|---|
| NPPES NPI API v2.1 | Authorized official name + title | AO phone (can be a mobile) + practice phone | Endpoints only (rare) | No | REST, no key | Usable (core) |
| NPPES monthly bulk V.2 | Same + Other Name/Endpoint/Location files | Same | Endpoint file (rare, mostly Direct HISP domains) | No | ZIP/CSV, about 1.08 GB | Usable (best for full county pulls) |
| CT Business Registry Master (n7gp-d28j) | No (joins to principals) | No | `business_email_address` | Via email domain | Socrata API | Usable (CT only) |
| CT Business Registry Principals (ka36-64k6) | Officer/member/manager names + designation | No | No | No | Socrata API, daily | Usable (CT only, best free owner-name source) |
| CT State Licenses and Credentials (ngch-56tr) | Licensee name, business name, DBA | No | No | No | Socrata API, daily | Usable with limits (address match only) |
| CT Parcel + CAMA 2025 (rny9-6ak2) | Owner name (often an LLC) | No | No | No | Socrata | Usable with limits (owner-to-LLC link, home-based check) |
| MA BHPL license site (checkahealthlicense.mass.gov) | Licensee names | Unclear | Unclear | No | HTML + "Download License Data" | Usable with limits (verify ToS first) |
| MA Corporations Division search | Officers/directors | No | No | No | JS/cookie HTML search, no free bulk | Not usable for bulk (documented dead end) |
| MassGIS Property Tax Parcels | Owner name fields (to verify) | No | No | No | Bulk GIS / ArcGIS REST | Usable with limits (like CT CAMA) |
| CMS Doctors & Clinicians NDF (mj5m-pzi6) | Clinician names only | Practice phone (inference) | No | No | CSV/API | Usable for phone/address/group size |
| CMS PPEF / Reassignment | No titles | No (inference) | No | No | CSV/API | Usable with limits (group-to-clinician links) |
| Payer FHIR directories (Cigna, UHC, Humana, Centene, Molina) | Practitioner names, no admin titles | Location/org phones | Rare | Sometimes `telecom` url (inference) | FHIR R4, no auth | Usable with limits (phone/address cross-check) |
| Aetna, Anthem/Elevance FHIR | Same | Same | Same | Same | OAuth/registration or 401 | Not usable without registration |
| SAM.gov Entity API (public tier) | POC name + title | Not in public tier | Not in public tier | Entity URL field (inference) | REST, free key, 10 req/day without a role | Usable with limits (low coverage) |
| NPI mirrors (npidb etc.) | Nothing beyond NPPES | Same as NPPES | No | No | HTML | Not needed (use NPPES directly) |

---

## NPPES NPI Registry: API v2.1 vs monthly bulk file

### Takeaway
NPPES is the core free decision-maker source. Every Type 2 (organization) NPI has an authorized official first/last name, credential, title/position and telephone number, plus practice-location address and phone. The API returns these as JSON with no key. The monthly V.2 bulk file (about 1.08 GB zipped, Nov 9 2026 release) carries the same fields plus companion Endpoint, Other Name and Practice Location files. The endpoint file is mainly useful as a rare domain hint, not as an email source.

### Cited Findings
- A live API query (`version=2.1&enumeration_type=NPI-2&postal_code=06103`) returns per-result keys `addresses`, `basic`, `created_epoch`, `endpoints`, `enumeration_type`, `identifiers`, `last_updated_epoch`, `number`, `other_names`, `practiceLocations`, `taxonomies` — [NPPES API live response](https://npiregistry.cms.hhs.gov/api/?version=2.1&enumeration_type=NPI-2&postal_code=06103&limit=2)
- `basic` for organizations includes `authorized_official_first_name`, `authorized_official_last_name`, `authorized_official_middle_name`, `authorized_official_name_prefix`, `authorized_official_credential`, `authorized_official_title_or_position`, `authorized_official_telephone_number`, `organization_name`, `organizational_subpart`, `enumeration_date`, `last_updated`, `status` — [NPPES API live response](https://npiregistry.cms.hhs.gov/api/?version=2.1&enumeration_type=NPI-2&postal_code=06103&limit=2)
- Address items include `address_purpose` (location/mailing), `address_1/2`, `city`, `state`, `postal_code`, `telephone_number`, `fax_number`. Taxonomy items include `code`, `desc`, `primary`, `license`, `state` — [NPPES API live response](https://npiregistry.cms.hhs.gov/api/?version=2.1&enumeration_type=NPI-2&postal_code=06103&limit=2)
- In the two sampled Hartford results, `endpoints`, `other_names` and `practiceLocations` were empty arrays, so these are sparsely populated — [NPPES API live response](https://npiregistry.cms.hhs.gov/api/?version=2.1&enumeration_type=NPI-2&postal_code=06103&limit=2)
- Bulk downloads: the monthly full file "NPPES Data Dissemination V.2" is dated November 09, 2026 (1,079.11 MB). Weekly incremental files are about 6 MB. A monthly deactivation file is also published — [CMS NPPES Downloadable Files](https://download.cms.gov/nppes/NPI_Files.html)
- Each monthly and weekly ZIP includes an Endpoint file ("all Endpoints associated with Type 1 and Type 2 NPIs"), an Other Name file ("additional Other Names for Type 2 NPIs", that is, DBAs) and a Practice Location file (non-primary locations) — [CMS NPPES Downloadable Files](https://download.cms.gov/nppes/NPI_Files.html)
- Version 1 files stopped being supported on 03/03/2026. V.2 has longer field lengths (for example, Legal Business Name) — [CMS NPPES Downloadable Files](https://download.cms.gov/nppes/NPI_Files.html)
- The API documentation page (`/api-page`) is JavaScript-rendered and returned no text to the fetch tool — [NPPES API page](https://npiregistry.cms.hhs.gov/api-page)

### Inferences
- The authorized official phone is self-reported at enrollment. For small practices it is often the owner-doctor's or office manager's direct line, and sometimes a mobile. It is the best free candidate for `dm_phone` and should go through Twilio Lookup for line type. Expect many to equal the main practice line.
- The authorized official title is free text ("Owner", "President", "Office Manager", "Practice Administrator", "CEO", "DDS"), so it needs normalizing. It meets the CLAUDE.md evidence rule because it comes from the practice's own NPPES record.
- For two counties, the bulk file filtered on practice-location state + ZIP avoids the API's roughly 1,200-results-per-query cap and gives Other Name/DBA data. The API is fine for incremental refreshes.
- Endpoint file: most endpoints are Direct secure-messaging addresses on EHR/HISP domains (for example, a vendor's direct domain), not the practice's own domain. Use only to parse a practice-owned domain when one appears. Low yield expected.
- Type 1 (individual) NPIs at the same address can be linked to the org by address/phone to count providers (a buyer signal).

### Gaps
- I could not retrieve the API page's official rate-limit or terms text (JavaScript page). No published per-day cap was found. Use polite rates.
- Exact Endpoint file column list (endpoint type, endpoint URL, affiliation fields) not confirmed. It is in the Data Dissemination Readme on the downloads page.
- No measured fill rate for AO phone or endpoints in CT/MA.

---

## CMS datasets (Doctors & Clinicians, PECOS/PPEF, Open Payments, Order & Referring, Part B/D, ownership)

### Takeaway
CMS datasets give org names, group (PAC) IDs, addresses, clinician rosters and probably practice phones, but **no decision-maker titles, emails or owner names for physician/dental groups**. CMS ownership datasets exist for institutional provider types (hospitals, SNFs, hospices, RHCs, FQHCs), not clinic or group practices. Use them for provider counts, group membership and phone cross-checks.

### Cited Findings
- Doctors and Clinicians "National Downloadable File" (dataset `mj5m-pzi6`): each line is unique at the clinician / enrollment / group / address level. Modified 2026-10-30, next update scheduled 2026-12-17. Direct CSV download is available — [CMS Provider Data metastore](https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/mj5m-pzi6?show-reference-ids=false)
- An official data dictionary exists: [DOC Data Dictionary PDF](https://data.cms.gov/provider-data/sites/default/files/data_dictionaries/DOC_Data_Dictionary.pdf). The column names were not confirmed in this research — [data.gov catalog](https://catalog.data.gov/dataset/national-downloadable-file)
- PECOS stores ownership, billing agency, reassignment and related-organization data. The public Provider Enrollment File (PPEF) is published as relational files ENROLLMENT, REASSIGNMENT, PRACTICE_LOCATION, SECONDARY_SPECIALTY, ADDITIONAL_NPIS — [PPEF Data Guidance](https://data.cms.gov/sites/default/files/2026-07/PPEF_Data_Guidance.pdf); [PPEF Methodology](https://data.cms.gov/sites/default/files/2025-03/ee1336c2-7b56-4f34-a708-3e67f37bb314/Medicare%20Fee%20For%20Service%20Public%20Provider%20Enrollment%20Files%20Methodology.pdf)
- "Revalidation Clinic Group Practice Reassignment" links individual physicians to the group practice they reassign billing to, with counts of employer associations. Updated monthly — [data.gov catalog](https://catalog.data.gov/dataset/revalidation-clinic-group-practice-reassignment-10d3c)
- CMS publishes ownership and change-of-ownership data guidance for hospitals, RHCs, hospices and SNFs (institutional types) — [Hospital Data Guidance](https://data.cms.gov/sites/default/files/2026-07/Hospital_Data_Guidance.pdf); [RHC Data Guidance](https://data.cms.gov/sites/default/files/2026-07/RHC_Data_Guidance.pdf); [Hospital CHOW Data Guidance](https://data.cms.gov/sites/default/files/2026-07/Hospital_CHOW_Data_Guidance.pdf)
- Open Payments covers "covered recipients" (physicians, other practitioners, teaching hospitals). The January 2026 methodology includes a Covered Recipient Profile Supplement file — [Open Payments methodology Jan 2026](https://www.cms.gov/files/document/open-payments-methodology-data-dictionary-document-january-2026.pdf)

### Inferences
- From memory, not verified this session: the DAC National Downloadable File has columns such as facility/organization name, `org_pac_id`, `num_org_mem` (number of group members), address lines, city, state, ZIP and a telephone number. If confirmed, it gives the group's main phone and provider count (the "providers" buyer signal) for Medicare-enrolled practices. Check against the DOC Data Dictionary before coding.
- PPEF and reassignment files do not appear to include phones, emails or titles. They are useful for linking clinicians to a group and spotting multi-location groups.
- Open Payments, Order & Referring, and Part B/Part D by-provider files are individual-clinician files (name, NPI, address, specialty). They add no decision-maker title or email. Low priority, except that a practice's address could confirm a provider count.
- Dental-only practices are poorly covered by Medicare data (few dentists enroll in Medicare FFS). Expect DAC/PPEF coverage to be much lower for dental than medical.
- There is no public CMS "owners" dataset for physician or dental groups. Do not plan on CMS for owner names.

### Gaps
- DAC column list, and whether its phone field is populated for all rows, not verified.
- Fields of the "Medicare Fee-For-Service Public Provider Enrollment" files (whether there is any phone) not verified.
- CLIA lab database (facility name, director, phone) and HRSA FQHC lists not researched in depth. FQHCs are typically larger nonprofits, and CLIA lab directors are often physicians, which may add a name for labs.

---

## Payer FHIR Provider Directory APIs (CMS Interoperability rule)

### Takeaway
Of the national payers serving CT/MA, Cigna, UnitedHealthcare, Humana, Centene and Molina expose working **unauthenticated** Plan-Net FHIR directories (verified live by a community project on 2026-11-19). Aetna needs OAuth registration, and Anthem/Elevance returned 401. No public FHIR directory was found for ConnectiCare, Harvard Pilgrim/Tufts (Point32Health), BCBS of MA, HUSKY or MassHealth. These directories provide Organization/Location phones and addresses and practitioner names, not office-manager names or personal emails.

### Cited Findings
- CMS requires impacted payers (MA, Medicaid, CHIP managed care) to maintain a publicly accessible Provider Directory API without user authentication, though an API key/app registration may still be required. Required data include provider names, addresses, phone numbers and specialties — [CMS Provider Directory API FAQ](https://www.cms.gov/priorities/key-initiatives/burden-reduction/interoperability/frequently-asked-questions/provider-directory-api); [CMS best practices PDF](https://www.cms.gov/files/document/best-practices-payers-and-app-developers.pdf)
- CMS references the HL7 Da Vinci PDex Plan-Net IG (Organization, Practitioner, PractitionerRole, Location, HealthcareService, Endpoint, InsurancePlan) — [Plan-Net IG](https://hl7.org/fhir/us/davinci-pdex-plan-net/)
- Live, no-auth endpoints as verified 2026-11-19 by a community GitHub project:
  - Cigna `https://fhir.cigna.com/ProviderDirectory/v1` (search by name, then match NPI client-side; `Practitioner.identifier` not searchable)
  - UnitedHealthcare `https://flex.optum.com/fhirpublic/R4` (`Practitioner?identifier=` works; the `fhirpublic2025` path returned 502)
  - Humana `https://fhir.humana.com/api`
  - Centene `https://iopc-pd.api.centene.com/iopc/pd/fhir/providerdirectory`
  - Molina `https://api.interop.molinahealthcare.com/providerdirectory`

  — [scottg7777/provider-status-api](https://github.com/scottg7777/provider-status-api)
- Same source: Aetna requires OAuth 2.0 client credentials and developer-portal registration. Anthem/Elevance/Wellpoint TotalView metadata returned HTTP 401, and fhir.anthem.com failed TLS. Several Blues plans had no verified no-auth URL — [scottg7777/provider-status-api](https://github.com/scottg7777/provider-status-api)
- Aetna publishes a Plan-Net capability statement at `https://apif1.aetna.com/fhir/v1/providerdirectory/metadata` (dated 2023, possibly outdated) — [Aetna metadata](https://apif1.aetna.com/fhir/v1/providerdirectory/metadata)
- Humana's developer docs list `https://fhir.humana.com/api` as the Provider Directory base (R4, Plan-Net) — [Humana developer docs](https://developers.humana.com/provider-directory-api/doc)
- UHC publishes a legal/interoperability page listing its public directory URLs (403 to the fetch tool, so only the snippet was seen) — [UHC interoperability page](https://www.uhc.com/legal/interoperability-apis/patient-access-api)
- A developer post warns that payer directory data quality and InsurancePlan modeling are inconsistent across payers — [jmandel, insurance plan interop cautionary tale](https://hackmd.io/@jmandel/insurance-plan-interop-cautionary-tale)
- Other community lists record many payer directory hosts returning 404s or errors — [FHIR-IQ/AINPI PR #182](https://github.com/FHIR-IQ/AINPI/pull/182); [fhir-scorecard PR #189](https://github.com/ChelseaKR/fhir-scorecard/pull/189)
- Searches for a Point32Health / Harvard Pilgrim / ConnectiCare / BCBS MA developer portal returned nothing relevant — (search returned no matching results; see Gaps)

### Inferences
- Plan-Net `Organization.telecom` and `Location.telecom` carry phones, and sometimes a `url` (website) and email. Expect phones to be main/scheduling lines, not mobiles. Websites, if present, are good Step 3 candidates (still verify).
- Best use: a no-cost phone/address corroboration and an "accepts insurance X" network signal. Query by NPI (UHC, Humana, Molina) or by name + city (Cigna, Centene). Cigna and UHC have the broadest commercial CT/MA footprint of the open ones.
- These are public APIs designed for third-party apps, so automated access is the intended use. Still rate-limit politely and cache by NPI.
- Medicaid (HUSKY in CT is a self-insured ASO model; MassHealth uses ACOs/MCOs) is likely only reachable through MCO directories (for example, Centene/WellSense) or HTML provider search pages. Not verified.

### Gaps
- No verified public FHIR endpoint for ConnectiCare, Harvard Pilgrim, Tufts Health Plan/Point32Health, BCBS of MA, HUSKY Health or MassHealth. Their portals were not found in search.
- Fill rate of `telecom` email/url on Organization/Location for small CT/MA practices not measured.
- Terms of use and rate limits for the Cigna, UHC and Humana public directories not retrieved.

---

## Connecticut state data (Business Registry, Principals, eLicense, DPH)

### Takeaway
Connecticut is unusually rich. The CT Business Registry on data.ct.gov (Socrata, free, daily) gives a **business email address** and NAICS per entity, and a separate **Principals** table gives officer/member/manager first and last names with designation and business address. The eLicense dataset gives licensee names with business name/DBA and address, but no phone or email. Together they are the strongest free owner-name and email source for Hartford County.

### Cited Findings
- Business Master `n7gp-d28j` columns include `name`, `business_type`, `status`, `billingstreet/city/state/postalcode` (business address), **`business_email_address`**, `category_survey_email_address`, **`naics_code`**, `naics_sub_code`, `date_registration`, mailing and office-jurisdiction addresses, and woman/veteran/minority-owned flags — [data.ct.gov n7gp-d28j metadata](https://data.ct.gov/api/views/n7gp-d28j)
- Principals `ka36-64k6`: "officers, directors, LLC members or managers, and limited liability partnership partners" reported to the Secretary of the State. Linkable to Business Master by the unique key. **Updated daily.** About 1.8M rows. Columns include `business_id`, `name__c`, `firstname`, `middlename`, `lastname`, `suffix`, `designation`, business street/city/state/ZIP, residence address fields, `type`, `create_dt` — [data.ct.gov ka36-64k6 metadata](https://data.ct.gov/api/views/ka36-64k6)
- State Licenses and Credentials `ngch-56tr`: "Licenses and Credentials recorded in Connecticut's eLicensing system", updated daily. Columns are `credentialid`, `name`, `type`, `businessname`, `dba`, `credentialtype`, `credentialnumber`, `credentialsubcategory`, `status`, `active`, `issuedate`, `effectivedate`, `expirationdate`, `address`, `city`, `state`, `zip`. **No phone or email column** — [data.ct.gov ngch-56tr metadata](https://data.ct.gov/api/views/ngch-56tr)
- A companion dataset `hips-b95a` lists the administering agency per credential type. Only credential types enabled for online lookup are included — [data.gov: State Licensing and Credentialing Organizations](https://catalog.data.gov/dataset/state-licensing-and-credentialing-organizations)
- DPH has released practitioner lists through records requests in the past (2021 MuckRock request) — [MuckRock](https://www.muckrock.com/foi/multirequest/connecticut-medicaid-provider-list-connecticut-state-licensed-healthcare-practitioner-list-98110/)

### Inferences
- Waterfall use: match the NPPES org legal name or DBA (or address) to Business Master → pull `business_email_address` (often the owner's personal or office email, as the filer entered it) → join Principals by `business_id` → people with designation (Member, Manager, President, Principal) = owner candidates. For a dental PC/LLC, the principal is usually the owner-dentist. That meets the evidence rule when the entity name matches the practice. Record source `ct_sots_principals`.
- `business_email_address` is the filer's email and may belong to a registered agent, accountant or law firm. Classify by domain (practice domain vs a filing service) before trusting it, and record it as `scraped`-equivalent only if it matches the practice domain or a principal's name.
- Residence address fields are personal data. Do not use or export them; use business address only.
- `ngch-56tr` is useful for confirming that a licensee practices at an address (it has business name/DBA + address). Some credential types (for example, dental and medical facility registrations) may name the facility. It cannot supply phones.
- The Socrata API (SoQL `$where`, `$limit`) needs no key for modest use. An app token raises throttling limits (general Socrata behavior, not verified here).

### Gaps
- Fill rate of `business_email_address` for medical/dental entities not measured. It may only be populated for filings after the 2021 CONCORD/Business Registry migration.
- Whether `ngch-56tr` addresses are practice or mailing addresses is not documented.
- data.ct.gov terms of use and robots not retrieved, though Socrata open data is published for reuse.
- The CT DPH eLicense lookup site (elicense.ct.gov) robots/ToS were not checked. The bulk dataset makes scraping it unnecessary.

---

## Massachusetts (BORIM, Dentistry/BHPL license lookup, Corporations Division)

### Takeaway
Massachusetts offers a **free "Download License Data" function** on the EOHHS/BHPL license verification site (covers boards such as Dentistry and allied health). That is the best MA bulk licensing source, though fields and terms were not confirmed. Physician licenses go through BORIM's separate lookup. The MA Corporations Division search exposes officers but only through a JavaScript- and cookie-dependent HTML search with no free bulk download. Treat it as not usable for bulk, consistent with the playbook dead end.

### Cited Findings
- checkahealthlicense.mass.gov offers "Lookup a License" and "Download License Data" for licenses issued by the Bureau of Health Professions Licensure (BHPL) — [MA License Verification Site](https://checkahealthlicense.mass.gov); [Check a health profession license](https://www.mass.gov/info-details/check-a-health-profession-license)
- The BHPL public records page (seen as a snippet; full page 403) says you may download a data file of all search-result records at no cost, with instructions in the License Verification User Manual — [Request public records from BHPL](https://www.mass.gov/how-to/request-public-records-from-the-bureau-of-health-professions-licensure)
- Physician and acupuncture licenses are verified separately through BORIM — [Verify a Physician or Acupuncture License](https://www.mass.gov/how-to/verify-a-physician-or-acupuncture-license)
- Mass.gov publishes a "MA Professional Licensing API Terms of Service" for EOTSS APIs (page 403 to the fetch tool; scope not confirmed) — [MA Professional Licensing API ToS](https://www.mass.gov/info-details/ma-professional-licensing-api-terms-of-service)
- The MA Corporations Division search (corp.sec.state.ma.us) searches by entity name, individual name or ID. Results include officers/directors, resident agent and principal office. It requires JavaScript and per-session cookies — [MA Corporations search](https://corp.sec.state.ma.us/CorpWeb/CorpSearch/CorpSearch.aspx); [search help](https://corp.sec.state.ma.us/corpweb/CorpSearch/SearchOnlineHelp.aspx)
- A vendor guide says there is no public API and no published bulk price for MA corporate data. A state "Corporations Book" page refers to an online search (it is a tax-oriented list and likely lacks officers) — [globaldatabase guide](https://www.globaldatabase.com/massachusetts-business-entity-search-free-lookup-fees-filing-guide) (vendor, lower reliability); [The Corporations Book](https://www.mass.gov/service-details/the-corporations-book)

### Inferences
- BHPL download: likely gives licensee name, license type/number/status and city/town, possibly a business address. Probably no phone or email. Useful for matching dentist names to Hampden addresses and confirming owner-dentist identity, not for contact data. Manual download is likely one file per board/search, so a script may not even be needed.
- BORIM physician profiles (HTML) include practice name/address/phone for physicians. Without verified robots/ToS and given per-physician lookups, use only as a confirmation fallback. NPPES/DAC cover the same ground.
- MA Corporations: per-entity HTML lookups for officers are technically possible but ASP.NET postback-based, and the playbook already lists MA business registry bulk as a dead end. Skip, or at most use it as a manual spot-check.

### Gaps
- CAPTCHA presence on corp.sec.state.ma.us, checkahealthlicense.mass.gov and BORIM not confirmed.
- Fields in the BHPL "Download License Data" file and its terms not confirmed (pages returned 403).
- robots.txt for mass.gov subdomains not retrieved.

---

## SAM.gov Entity Management API

### Takeaway
SAM.gov's public tier gives point-of-contact **names, titles and addresses**, but **not POC email or phone** (those are FOUO, restricted to federal use). With a free personal key, a non-federal user without a role gets only 10 requests/day. Coverage of small private practices is low: only those with federal contracts or grants (for example, VA Community Care or some FQHC-like entities) register. Usable with limits, low priority.

### Cited Findings
- Public data includes name, UEI, registration details, physical/mailing addresses, business types, NAICS, and POC first name, middle initial, last name, title and address. POC email, phone and fax are FOUO (CUI) — [GSA Entity Management API](https://open.gsa.gov/api/entity-api/)
- Rate limits: non-federal user with no SAM.gov role, 10 requests/day; with a role, 1,000/day; system account, 1,000/day — [GSA Entity Management API](https://open.gsa.gov/api/entity-api/)
- Filters include `physicalAddressProvinceOrStateCode`, `physicalAddressZipPostalCode`, `primaryNaics`/`naicsCode` — [GSA Entity Management API](https://open.gsa.gov/api/entity-api/)
- SAM terms prohibit disseminating sensitive/FOUO responses outside the US government — [SAM.gov Terms of Use](https://sam.gov/about/terms-of-use)
- The API key comes from the sam.gov profile page ("Public API Key") and requires a free SAM.gov account — [SAM Entity Extracts API](https://open.gsa.gov/api/sam-entity-extracts-api)

### Inferences
- One query can return up to 10 records per page (default API paging, not verified), so 10 requests/day is enough to pull only a small state+NAICS (621xxx) slice per day. The public monthly extract file may be more efficient (see the extracts API).
- Expect only a small share of independent dental and medical offices to have SAM registrations.

### Gaps
- Whether the public tier includes an entity URL/website field was not confirmed.
- No coverage statistics for small practices in CT/MA.

---

## NPI mirror sites (npiprofile, npidb, npino, hipaaspace, opennpi)

### Takeaway
Mirrors republish NPPES data and add little or nothing for decision makers. npidb's robots.txt allows generic crawlers on provider pages but blocks many named bots (Scrapy, GPTBot, CCBot, etc.). Since the NPPES API and bulk file are free and official, mirrors are unnecessary. Not needed.

### Cited Findings
- npidb.org robots.txt: `User-agent: *` disallows only `/icd-10/`, `/hcpcs/`, `/resources/`, `/cdn-cgi/`. It fully disallows a long list of named bots, including Scrapy, CCBot, GPTBot, AhrefsBot and others. It is served behind Cloudflare (`/cdn-cgi/` path) — [npidb robots.txt](https://npidb.org/robots.txt)
- Many commercial "NPI scraper" actors simply wrap the public NPPES registry, confirming the mirrors and scrapers add no unique source data — [Apify NPI scraper example](https://apify.com/parseforge/npi-registry-scraper) (vendor page)

### Inferences
- Some mirrors display a practice website or extra phones collected elsewhere, but provenance is unclear, so they would fail the evidence rule unless the site confirms it. Use NPPES directly.

### Gaps
- robots/ToS for npiprofile, npino, hipaaspace and opennpi not checked (budget).

---

## Property records with owner names (CT CAMA, MassGIS) and UCC filings

### Takeaway
CT's 2025 Parcel + CAMA dataset (rny9-6ak2) has `Owner`, `Co_Owner`, owner mailing address and a `State Use` code. It works for the home-based check and for linking a building to an owning LLC, which can then be joined to CT Principals. MassGIS parcels provide comparable assessor owner fields (field names to confirm in the standard). Owner names are usually the landlord, not the practice. Use them only when the owner LLC matches the practice or its principals.

### Cited Findings
- "2025 Connecticut Parcel and CAMA Data" (OPM), published about 2025-09-16. Columns include Location, Property City/Zip/County, **Owner**, **Co_Owner**, Mailing Address/City/State/Zip, assessed/appraised values, Zone, Zone Description, **State Use** ("Equivalent to state land use code", for example 100/101/1010) — [data.ct.gov rny9-6ak2](https://data.ct.gov/api/views/rny9-6ak2)
- MassGIS Property Tax Parcels: the TaxPar polygon layer links to assessor tax records. Field definitions are in Appendix A of the MassGIS parcel standard v3 — [MassGIS Property Tax Parcels](https://www.mass.gov/info-details/massgis-data-property-tax-parcels); [MassGIS parcel standard v3](https://www.mass.gov/doc/standard-for-digital-parcels-and-related-data-sets-version-3/download)

### Inferences
- From memory, not verified: the MassGIS assess table uses fields like `OWNER1`, `OWN_ADDR`, `OWN_CITY`, `USE_CODE`, `SITE_ADDR`. Confirm against Appendix A.
- An owner-occupied medical condo or building owned by "<Practice Name> Realty LLC" signals an owner-operator who also controls cleaning, a good targeting signal. When the owner mailing address equals the practice address, that strengthens the link.
- UCC filings (CT business.ct.gov, MA Corporations UCC search) list debtor/secured-party names, typically the entity and its lender (for example, dental equipment financing). They rarely give a person or contact data, and CT/MA UCC searches are per-record HTML. Low value, not researched further.

### Gaps
- The CT CAMA column list beyond "State Use" was truncated. Other use-code columns are unconfirmed.
- MassGIS owner field names and the 2025/2026 fiscal-year vintage for Hampden towns not confirmed.
- CT/MA UCC search access method and CAPTCHA status not verified.
