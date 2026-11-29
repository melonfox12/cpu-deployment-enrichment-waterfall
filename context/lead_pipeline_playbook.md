# Commercial Cleaning Lead Pipeline: Playbook & Script Map

Context for Claude (or any developer): how this lead-generation system was built end to end. It covers the data sources, the legal constraints, every Python script in the order it runs, what each one does internally, the hard-won lessons, and the conventions the owner expects in new scripts.

**Business:** commercial cleaning company. Prospects are reached mainly by **AI voice cold calls to business landlines**.
**Territory:**

- **Original area:** Hartford, Tolland, Litchfield and Windham counties (CT); Worcester, Hampden and Hampshire counties (MA).
- **Service Area 1:** Hartford County CT + Hampden County MA.
- **Service Area 2:** Area 1 + Tolland, Windham and Litchfield (CT) + Worcester and Berkshire (MA).

---

## 1. Ground rules the owner has set (follow these in every new script)

| Rule | Detail |
|---|---|
| Free data only | No LLM calls and no paid APIs. Exceptions: the **Brave Search API** (owner bought it, ~$5 / 1,000 searches) and **Twilio Lookup** (line-type screening). |
| Simplest command | `python script_name.py`. No CLI flags or options needed for the normal run. |
| Standalone | Each script must run on its own. Do **not** import other project `.py` files; copy the needed code in. |
| Input file | Newer scripts take **the alphabetically first `.csv` in the script's own folder** (case-insensitive) and print which file they picked. Older scripts use fixed names. |
| Outputs | Go into a **new subfolder next to the script** (e.g. `buyer_signal_results/`), so outputs never become the "first CSV". When outputs must sit beside the script, the picker explicitly skips them by name. |
| Never lose work | Progress/cache CSV saved every chunk; reruns resume; Ctrl+C saves first. Writes are atomic (`.tmp` then `os.replace`). Backup before overwriting an input in place. |
| Speed | Parallel (`ThreadPoolExecutor`, 16 workers typical; asyncio + semaphore for Playwright) and chunked (100–160 per chunk, save after each). |
| Excel-proof | Read with `encoding="utf-8-sig"`. Catch `PermissionError` ("close it in Excel and rerun"). Re-pad ZIPs Excel stripped (`zfill(5)`); New England ZIPs start with 0. |
| Credentials | The owner wants Twilio SID/token and the Brave key **hardcoded** in the scripts (he objected when they were removed). They are not reproduced in this document. |
| Readable output | Emoji progress lines, "~N min left", a summary at the end, and a version banner when there is a risk of running an old copy. |
| Windows | The owner runs on Windows in a OneDrive folder (`...\Documents\dental_leads`). Use `pathlib` with `Path(__file__).resolve().parent` as the base. |

---

## 2. Legal research (summary, not legal advice; have a lawyer confirm)

- **TCPA and AI voice.** The FCC's Feb 2024 declaratory ruling (FCC 24-17) says AI-generated voices are an *"artificial or prerecorded voice"* under the TCPA.
  - Calls to **cell phones** need prior express consent (written consent for telemarketing), **including B2B**. There is no business exemption for cells.
  - Artificial-voice calls to **residential** lines need consent too.
  - **Business landlines** are the workable target, hence all the landline screening.
- **Autodialer.** After *Facebook v. Duguid* (2021), a power dialer that dials from a list is generally not an ATDS. The artificial-voice rule still applies regardless.
- **Do Not Call.** Scrub against the National DNC Registry (download the area-code files) and keep an internal opt-out list. DNC technically protects residential subscribers, but scrubbing everything is the safe practice.
- **Connecticut.** Telemarketing law is in C.G.S. § 42-284 et seq. and § 42-288a (tightened in 2023). The "business-to-business contact" exclusion is **not clearly defined**, which is the main CT risk. Respect calling hours and identification requirements.
- **Massachusetts.** Telemarketing law is M.G.L. c. 159C (state DNC, calling-hour rules). Verify how it treats artificial-voice B2B calls before dialing MA numbers.
- **Practical screen:**
  1. Run a Twilio Lookup v2 check. `line_type_intelligence` costs about $0.008/number; `caller_name` (BUSINESS vs CONSUMER) about $0.01/number.
  2. Dial only `landline` + `BUSINESS`.
  3. Exclude mobile, non-fixed VoIP and Google Voice.
  4. Send unknowns to human review.
  5. Then apply DNC, internal suppression, and a wireless/porting scrub.

---

## 3. Data sources

### 3a. Used in the pipeline (all verified working)

| Source | What it gives | Access | Used by |
|---|---|---|---|
| **CT Business Registry** (data.ct.gov Socrata `n7gp-d28j`) | Every CT business: name, address, status, registration date, NAICS (stored as text like `Beauty Salons (812112)`; parse the 6 digits from the parentheses), email | `https://data.ct.gov/resource/n7gp-d28j.json` with SoQL `$where` / `$order` / `$limit` (≤50,000 per page); optional free `SOCRATA_APP_TOKEN` | `lead_scraper.py` |
| **NPPES NPI Registry** (CMS) | Medical/dental providers and organizations: practice address, phone, taxonomy, enumeration date | `https://npiregistry.cms.hhs.gov/api/?version=2.1` by `taxonomy_description` + `state`. Paged; the API caps results per query (about 200 per page, ~1,200 per query), so split queries by city/ZIP for big pulls, or use the monthly full bulk file | `lead_scraper.py` |
| **CT Child Care licensing** (data.ct.gov `h8mr-dn95`) | Licensed child care centers (keep "center" licenses; family/home care is residential) | Socrata | `lead_scraper.py` |
| **Boston approved building permits** (data.boston.gov CKAN) | Tenant fit-outs and build-outs ≥ $25k (fresh commercial spaces) | `https://data.boston.gov/api/3/action` | `lead_scraper.py` (outside the current territory; can be turned off) |
| **CT Parcel + CAMA 2025** (data.ct.gov `rny9-6ak2`) | Assessor land-use per parcel: commercial vs residential | Socrata; a local extract `ct_parcels_service_area.csv` is used for speed | `property_filter_v3.py` |
| **MassGIS Property Tax Parcels** | `USE_CODE` / `USE_DESC` per parcel (1xx residential, 3xx commercial, 4xx industrial, 0xx mixed) | ArcGIS FeatureServer `services1.arcgis.com/hGdibHYSPO59RG1h/.../Massachusetts_Property_Tax_Parcels/FeatureServer/0/query` | `property_filter_v3.py` |
| **Overture Maps Places** | ~70M+ POIs worldwide (Meta, Microsoft, BrightQuery, AllThePlaces…): name, category, address, phones, websites, emails, brand, confidence, operating_status. **Best free bulk business-listing source.** | DuckDB over S3: `s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*` (`INSTALL httpfs; SET s3_region='us-west-2'`), filtered by the `bbox` struct. Latest release id from `https://stac.overturemaps.org/catalog.json`. **Schema note:** `categories` was deprecated in Sept 2026; use `basic_category` and `taxonomy` (`primary`, `hierarchy[]`, `alternates[]`). Check columns with `DESCRIBE` first. | `website_resolver.py`, `hampden_businesses.py` |
| **OpenStreetMap** (Overpass API; Nominatim) | Businesses with website/phone tags; geocoding | Overpass bulk query by area; Nominatim max 1 request/sec | `website_resolver.py`, `fill_missing_phones.py` |
| **Wikidata SPARQL** | Organizations with an official website | `https://query.wikidata.org/sparql` | `website_resolver.py` |
| **RDAP** | Domain registrant (tie-breaker for website ownership) | `https://rdap.org/domain/{domain}` | `website_resolver.py` |
| **Business websites themselves** | Phone, buyer signals, schema.org JSON-LD | Plain `requests` (respect robots.txt) plus Playwright for JS-built sites (Wix, Squarespace, GoDaddy) | Many scripts |
| **Brave Search API** (paid, owner-approved) | Finds a business's own website | `https://api.search.brave.com/res/v1/web/search`; MAX_SEARCHES budget per run; cache every search | `website_finder.py` |
| **Twilio Lookup v2** (paid, owner-approved) | Line type + caller-name type | Twilio Python SDK | `filter_business_landlines.py`, `lead_scraper.py` |

### 3b. Dead ends (don't repeat)

- **Massachusetts business registry.** There is no free bulk download. The Secretary of the Commonwealth sells bulk data, and it has **no industry/NAICS codes**. Use Overture (plus NPPES and licensing data) for MA instead.
- **Google Maps scraping (Playwright).** It works briefly, then hits a **CAPTCHA/block**. It was slowed to 1 worker, 5–10 s pauses and 300/run. Do not build CAPTCHA or proxy evasion. Prefer Overture, Brave, or the paid Google Places API if the owner ever allows it.
- **Brave results without verification.** These produce false matches (e.g. a boutique or city-data.com page taken as a dentist's site). Always verify by evidence, as `website_resolver.py` does.

### 3c. Promising sources not yet used (verify before building on them)

- **Foursquare Open Source Places** (FSQ OS Places, Apache-2.0, ~100M POIs, released late 2024). A second free bulk POI set to cross-check Overture's phones and websites.
- **CT "State Licenses and Credentials"** (data.ct.gov). Licensed professionals and facilities from DCP/DPH, useful for dentists, salons and other licensed premises.
- **Massachusetts EEC licensed child care** program search/data, the MA counterpart to `h8mr-dn95`.
- **MA Board of Registration license lookups** (dentists, chiropractors, etc.). Check whether bulk export exists.
- **CMS Provider Data** (data.cms.gov). Nursing homes, dialysis centers and home-health providers with addresses.
- **Municipal open data / permit portals** (Hartford, Springfield, Worcester, ViewPoint/OpenGov town portals). New certificates of occupancy and tenant fit-outs are the strongest "new space" signal.
- **SAM.gov entity data** (free API key). Registered federal contractors with physical addresses.
- **Census County Business Patterns / ZIP Business Patterns.** Counts by NAICS and ZIP, for market sizing and checking coverage, not for leads.
- **Google Places API (New)** (paid). By far the best phone/website coverage if the budget ever allows. `fill_missing_phones.py` and `lead_scraper.py` already have optional hooks.

---

## 4. Industry qualification (what actually buys commercial cleaning from a cold call)

These are judgment calls the owner accepted.

**Qualified (keep):**

- **Medical / dental:** dentists, physicians, specialists, chiropractors, PT/OT/speech, optometry, podiatry, audiology, labs, imaging, urgent and surgery centers.
- **Professional offices:** law, insurance, CPA and tax.
- **Property management / real estate:** commercial landlords, residential and commercial property managers.
- **Fitness:** **real gyms and fitness centers only**. Drop yoga, pilates, barre, dance, "studio", martial arts, boxing, CrossFit, personal trainer, cycling, golf, marina, bowling, skating, swim, climbing, trampoline, tennis, gymnastics and equestrian (`FITNESS_DQ` regex on name *and* category).
- **Vets / pet care.**
- **Child care centers.**

**Not qualified (no exceptions).** They clean in-house, buy through HQ, procurement or RFPs, or rely on word of mouth:

- Restaurants and food
- Retail
- Auto (repair, dealers, gas stations, car washes)
- Salons and barbers
- Religious organizations
- Schools
- Museums and historic sites
- Banks
- Hotels
- Laundromats and dry cleaners
- Nursing homes and assisted living

**Removed earlier for poor fit** (`remove_industries.py` NAICS codes):

| NAICS | Industry |
|---|---|
| 455219, 459999 | All-other retail (online / drop-ship) |
| 812199 | Other personal care (lash, brow) |
| 621399 | Misc. health practitioners (massage, wellness) |
| 611410/420/430/513/620/630/691/699/710 | Coaching, tutoring, training |
| 459991 | Smoke / vape |
| 541219 | Bookkeepers |
| 522310 | Loan brokers |
| 457210 | Fuel dealers |
| 713990 | Misc. amusement |
| 8134xx/8139xx | Civic groups, associations, unions |
| 621112, 621420 | Mental health |
| 522320 | Payment processors |
| 522390 | Check cashing |
| 541214 | Payroll |
| 721211, 721214 | RV parks / camps |

The same script also removes NPPES psych / counselor / social-worker / behavior-analyst / addiction / NP / RN specialties and blank categories.

**Never target:**

- Janitorial and landscaping (NAICS 5617; competitors)
- Home health (6216)
- Food trucks (722330)
- Home-based, mobile, remote or virtual businesses
- National chains (detected via Overture `brand`, or chain-name lists)

---

## 5. The pipeline: scripts in order

Two tracks exist:

- **Track A** is the original CT+MA build from public registries, run in roughly the order below.
- **Track B** (Overture-first) is faster and is the recommended way to add a new county or state.

### Track A: registry-based (CT-heavy)

**Funnel achieved:**

1. `lead_scraper.py` → `leads_all.csv`
2. `service_area_filter.py` → in-area leads
3. `property_filter_v3.py` → **22,095 physical businesses**
4. `dedup_businesses.py` → **18,706** still missing a website or phone
5. `remove_industries.py` → **15,237** in good industries
6. Website and phone enrichment, then a phone-only filter, merge and dedup → **7,355** with phones (`enriched_combined.csv`)
7. `buyer_signal_scorer.py` → **5,402 scored**, **838 Tier A**
8. By location: Service Area 1 holds 4,835 of the 7,355; Service Area 2 holds 7,228.

#### Step 1: `lead_scraper.py` (collect raw leads)

- **Pulls:**
  - CT registry via Socrata pagination. `ct_registry_mode="all_active"` keeps every active business in allowlisted NAICS prefixes and drops excluded prefixes and keywords. NAICS is parsed from the text "(NNNNNN)".
  - NPPES, by 29 office-based taxonomies in CT/MA (drops mail-order, hospital, institutional and similar).
  - CT child care centers.
  - Boston permits (optional).
- **Filters:** residential-looking records, holding/trust/investment names, hospital systems, chains, shared central phone lines.
- **Merges** duplicates across sources.
- **Scores** signal strength: new registration ≤90 days, new NPI ≤365 days, permits ≤180 days.
- **Compliance stage** (`--screen-phones`):
  - Suppression files and a DNC folder.
  - Twilio screening with a cache. Failed lookups are *not* cached. It stops after 10 consecutive failures; Twilio error 20003 means the balance is empty.
  - Line classes A–G (G = Google Voice, excluded) and an area-code sanity check.
- **Outputs:**

| File | Contents |
|---|---|
| `leads_all.csv` | Every lead that passed the filters, scored |
| `leads_with_phone.csv` | Leads with a phone number |
| `leads_need_phone.csv` | Good leads with no phone yet |
| `leads_rejected.csv` | Everything filtered out, with the reason |
| `dialer_ready.csv` | Final call list |
| `needs_wireless_scrub.csv` | VoIP numbers to scrub before calling |
| `upload_to_scrub_vendor.csv` | One-column phone list for the scrub vendor |
| `review.csv` | Needs a human look (consumer-registered, unknown type) |
| `compliance_audit.csv` | Every phone lead with its status and reason |

- **Needs:** `requests pandas twilio`.
- **Note:** this is the only script with CLI flags (`--out`, `--screen-phones`, `--from-leads`, `--max-screen`). It predates the "no flags" rule.

#### Step 2: `service_area_filter.py` (territory)

- Embedded ZIP lists for the 7 original counties.
- Reads `leads/leads_all.csv` (or `leads_all.csv`) and writes `in_service_area.csv` (+ County column) and `outside_service_area.csv`.

#### Step 3: `property_filter_v3.py` (is it a real commercial space?)

- **CT:**
  - Matches each lead's address to the local parcel extract `ct_parcels_service_area.csv` (from `rny9-6ak2`).
  - Classifies using **only columns whose name contains "use"** (`ct_class_text`). Style columns like "Colonial" or "Garage" polluted the earlier version.
- **MA:** queries MassGIS online by address (16 workers) and classifies by `USE_CODE`.
- **Address match:** house number + normalized street + town.
- **KEEP:** commercial, mixed-use, institutional and industrial parcels, plus unmatched leads whose address strongly suggests an office (suite/unit/floor, or an address shared by 2+ businesses).
- **Outputs:**
  - `property_check_results/physical_businesses.csv` (keep)
  - `residential_dropped.csv` (home practices)
  - `no_match_review.csv`
  - `leads_property_checked.csv`
  - a progress cache
- Renamed to v3 and given a startup banner because the owner kept downloading stale copies.

#### Step 4: `website_phone_scraper.py` + `site_signals.py` (cheapest website source: the email domain)

- `info@brightsmilesdental.com` → `brightsmilesdental.com`.
- Skips personal email providers, formation/registered-agent services, and domains shared by many unrelated businesses.
- Visits each site (home + contact pages), extracts the phone (tel: links first, then page text, skipping fax), and scores buyer signals via `site_signals.py`. That file is the rule/regex signal library: keyword flags, provider and staff counts, schema.org JSON-LD, weights, Lead_Score 0–100 and Tier A–D.
- **Outputs:** `website_scrape_results/1_websites.csv` and `2_websites_phones.csv`.
- **Exception to the standalone rule:** this script imports `site_signals.py`.

#### Step 5: `dedup_businesses.py` (only work on gaps)

- `physical_businesses.csv` minus leads that already have both a website and a phone in `2_websites_phones.csv` → `dedup_businesses.csv` (18,706).
- Existing Website/Phone values are carried over so later scripts fill only the gaps.

#### Step 6: `list_industries.py` → `remove_industries.py` (industry cleanup)

- `list_industries.py` writes `industry_types.csv` (unique Category values with counts and sources), so you can decide what to cut.
- `remove_industries.py`:
  - Backs up to `dedup_businesses_before_industry_filter.csv`.
  - Drops the NAICS codes and specialty keywords from §4.
  - Rewrites `dedup_businesses.csv` in place, so downstream filenames don't change.
  - Writes `removed_by_industry.csv` with the reason.

#### Step 7: website discovery and confirmation (run on `dedup_businesses.csv`)

- **`website_finder.py`** (Brave):
  - Searches `"<name> <city> <state>"` and picks the business's *own* site. The domain must match the name, or the title must match the name **and** the town/state.
  - Never picks directories (Yelp, Facebook, YellowPages, Healthgrades, BBB, registry sites).
  - Visits the site for phone and score.
  - Budget is `MAX_SEARCHES` (1,000) per run; `search_progress.csv` means a lead is never paid for twice.
  - Output: `website_finder_results/leads_with_found_websites.csv`. Run twice, it found 2,215 websites.
- **`website_resolver.py`** (confirm or replace every website with evidence; free):
  - **Candidates:** the existing site, the email domain, Overture (DuckDB, CT+MA bbox, cached), an OSM Overpass bulk download, Wikidata SPARQL, and DNS-checked name guesses.
  - **Each candidate is visited and scored:**

| Evidence | Points |
|---|---|
| Known phone shown on the site | +100 |
| Street address shown on the site | +80 |
| Same domain as the business email | +60 |
| Listed by Overture or OSM | +50 |
| Listed by Wikidata | +40 |
| Name + town on the site | +35 (name + state only: +20) |
| RDAP registrant names the business | +15 |
| Site shows none of the business's details | −50 |
| Parked, for-sale or directory site | Rejected |

  - **Result:** Confirmed ≥80, Likely ≥35, otherwise the website is **cleared** and the old value is kept in `Previous_Website`.
  - Adds `Website_Confidence` and `Website_Evidence`.
  - Always reads from `dedup_businesses_backup.csv`, the original copy made on the first run.
- **Deprecated / avoid:**
  - `gmaps_website_phone_lookup.py`: Google Maps via Playwright with `--login`, WORKERS=1, pauses of 5–10 s, MAX_PER_RUN=300, BLOCKED vs not-found detection. It gets blocked.
  - `gmaps_phone_lookup.py`: an older version that needs the owner's own `scraper.py`.
  - `fill_missing_phones.py`: the earliest version; OSM Nominatim at 1 request/sec, plus an optional paid Google Places step behind `--google`.

#### Step 8: phone discovery for leads with a website but no phone

Order: the cheap pass, then the browser pass, then OCR.

- **`find_missing_numbers.py`** (for the Brave branch's `only_websites_scored.csv`):
  - **Pass 1:** `requests`, 16 parallel, home + up to 6 contact/location/about pages; site limit 45 s.
  - **Pass 2:** Playwright render of the home and contact pages for JS sites; site limit 75 s.
  - **Evidence ladder:** tel:/callto: links, then schema.org `telephone` and meta tags, then data-phone and aria-label attributes, then numbers next to Phone/Call/Tel/Office, then any phone-shaped number (fax skipped), then embedded JSON (Wix etc.).
  - Output: `only_website_NoNumber.csv` (progress in `nonumber_progress_v2.csv`).
- **`ocr_phone_finder.py`**:
  - OCR on `only_website_NoNumber.csv` for numbers that exist only as images.
  - Uses RapidOCR (`rapidocr_onnxruntime`) with a Tesseract fallback.
  - Digit fixes: O→0, l/I/|→1, S→5, B→8.
  - A `site_matches` check marks "WRONG WEBSITE?".
- **`visual_phone_finder.py`** (the owner saves it as `finder.py`; runs on `dedup_businesses.csv`):
  - **Capture:** full-page screenshots of the landing page and the contact page. It scrolls to the bottom so lazy content loads and closes cookie popups.
  - **OCR:** header and footer tiles are read first, with an early stop once a number is found. Text boxes are grouped into lines, NFKC-normalized, and stray brackets allowed.
  - **Wrong-site check:** the business name + town/state must appear on the page, or no number is taken.
  - **Speed settings:** `BROWSER_TABS=12`, and the 90 s timeout applies **only to page loading**. 32 tabs failed, because OCR queue time counted toward the timeout and marked everything "too slow".
  - **Saving:** progress goes to `visual_phone_cache/visual_progress.csv` every 10 sites. Numbers are written into `dedup_businesses.csv` at the end or on Ctrl+C; a rerun writes any leftovers first.
- **`merge_numbers.py`**: puts phones from `only_website_NoNumber.csv` back into `only_websites_scored.csv`, giving `only_websites_final.csv`.

#### Step 9: branch helpers for the Brave-found list

- `only_websites.py`: rows with a Website → `only_websites.csv`.
- `prospect_scorer.py`:
  - Visits the sites (16 parallel, chunks of 160) and adds **Prospect Score** (0–100) and **Important Info**: ask-for name, NEW, providers, multi-location, hygiene, hours, hiring, cautions.
  - Output: `only_websites_scored.csv`.
  - Owner's result: 2,041 scored; 324 at 70+, 374 at 50–69, 447 at 30–49, 896 at 0–29.

#### Step 10: assemble the "has a phone" master list

- `count_phone_website.py`: separate counts of leads with a phone and with a website in `dedup_businesses.csv`. Writes `enriched_dedup_businesses.csv` (rows with a phone).
- `enrich_second.py`: rows with a 10-digit phone in any phone column of `2_websites_phones.csv` (looks next to the script or in `website_scrape_results/`) → `enriched_second.csv`.
- `combine_enriched.py`: union of both files with every column kept.
  - **Duplicate test:** same phone (last 10 digits), **or** same normalized name + street + city. LLC/Inc and St/Street differences are ignored, and suites are dropped.
  - **Merging:** blanks are filled from a duplicate only when the names also match. Different businesses that share a phone are collapsed into one row, because it's one call.
  - **New columns:** `Phone Number` (always filled) and `Source_File`.
  - **Outputs:** `enriched_combined.csv` and `enriched_duplicates.csv` (the merged-away rows, with Duplicate_Of and Matched_On).

#### Step 11: `buyer_signal_scorer.py` (final prioritization; input = first CSV in the folder)

- **Step 1, collect:**
  - Visits each unique site (16 parallel, chunks of 160, robots.txt respected): home + up to 4 contact/about/team/careers pages.
  - Writes one column per signal into `buyer_signal_results/1_buyer_signals.csv`, plus `Site_Status`, `Site_Phone` and `Call_Notes`.
- **Step 2, score.** It re-reads that file and normalizes each signal **across the list**:
  - yes/no signals = 0 or 1;
  - counts = log1p scaled against the list's 95th percentile;
  - year founded = 1, fading to 0 over 6 years.
- **Priority weights:**

| Signal | Weight |
|---|---|
| Newly opened | +10 |
| Moved / expanded | +9 |
| Multiple locations | +7 |
| Providers | +7 |
| Employees | +6 |
| Hygiene focus | +6 |
| Staff | +5 |
| High-cleanliness industry | +5 |
| Office manager named | +5 |
| Recently founded | +5 |
| Hiring office staff | +4 |
| Physical space | +4 |
| Hiring | +3 |
| Business type declared | +3 |
| Several ZIPs | +3 |
| Address | +2 |
| Hours | +2 |
| Weekend hours | +2 |
| Evening hours | +1.5 |
| Remote-only | −10 |
| Mobile | −8 |
| Coworking | −6 |
| Large chain | −5 |
| Home-based | −5 |
| Own cleaners | −4 |

- **Scoring:** the weighted sums are min-max rescaled to **Buyer_Score 0–100**, plus a Percentile.
- **Tiers:** **A** = top 15%, **B** = next 25%, **C** = next 30%, **D** = the rest. Tiers are **relative to the list**, not absolute quality.
- **Output:** `2_buyer_signals_scored.csv`, sorted best first, with `Top_Signals` showing what drove each score. Leads with no readable site get Tier "-" and sit at the bottom.
- Delete `buyer_signal_results/` before running a *different* input, or old progress carries over.

#### Step 12: analysis utilities (all use the first CSV in the folder)

- `town_counts.py` → `town_counts_results/town_counts.csv` (city, state, number of businesses). Names are tidied (title case, CT/MA).
- `service_area_1_industries.py`:
  - Keeps Hartford County CT + Hampden County MA leads, by town (villages and misspellings included; the state is checked, so Tolland CT ≠ Tolland MA) or by ZIP fallback.
  - Writes `service_area_1_leads.csv` and `service_area_1_industries.csv` (industry, count, %). It skips its own outputs when picking the input.
- `list_columns.py`: prints every column with its fill count and an example value.

#### Step 13: compliance before dialing (always last)

- **`filter_business_landlines.py`:**
  - Input is `businesses.csv` (column `Phone Number`).
  - Twilio Lookup v2 with retries. Transient failures become `lookup_failed`, never "invalid".
  - Only `landline` + `BUSINESS` goes to `DIALER_READY_BUSINESS_LANDLINES.csv`; unknown types go to `REVIEW_UNCONFIRMED_BUSINESS_LANDLINES.csv`. An optional internal DNC CSV is applied.
- Then the National DNC scrub and the internal opt-out list (`lead_scraper.py`'s compliance stage does all of this for its own output).

### Track B: Overture-first (recommended for new territory; built for Hampden County MA)

#### `hampden_businesses.py`

1. **Download.** DuckDB downloads Overture places inside a bbox around the county once and caches them to `hampden_cache/overture_hampden_raw.json`. It `DESCRIBE`s first, so it works whether or not the deprecated `categories` column exists.
2. **Location.** The county is decided by ZIP list or town/village list. CT addresses are rejected.
3. **Drop the unusable:** `permanently_closed` places, confidence < 0.35, and national brands (an Overture `brand` name or wikidata id).
4. **Classify.**
   - The text matched is taxonomy `primary` + `basic_category` + `hierarchy`, checked against ordered KEEP group regexes; the first match wins.
   - A DROP regex is applied to the primary and basic category only. It was tuned so physical_therapist, dry_cleaning, credit_union, juice_bar, smokehouse BBQ, "attire" and public_school are *not* wrongly dropped.
5. **Qualify.** Keep only the §4 qualified groups, then apply `FITNESS_DQ` to the name and category.
6. **Dedup.** Same normalized name + street + ZIP, or same phone.
7. **Write two files:**
   - `hampden_county_businesses.csv`: Company, Category, Industry_Group, Street, City, State, Zip, Phone, Website, Email, Confidence, Lat/Lon, Overture_ID.
   - `hampden_not_qualified.csv`: with `Not_Qualified_Reason`.

Owner's run: **8,433** in-industry businesses before qualification; 7,702 with a phone and 6,394 with a website. Qualified groups make up about 2,600 of them.

**To extend Track B to any county or state:**

1. Copy the script.
2. Swap the BBOX, ZIP list and town list.
3. Run it.
4. Then feed the output through `buyer_signal_scorer.py` → `filter_business_landlines.py` → DNC.

Optionally run `website_resolver`-style verification first, because Overture websites are sometimes stale.

---

## 6. Recommended end-to-end order for a fresh build

1. **Collect.** Overture places for the territory (Track B pattern), plus NPPES for medical, plus state registry and licensing data where it's free (CT registry, CT/MA child care, licensing boards).
2. **Geo filter.** Exact county by ZIP + town (include villages and common misspellings; check the state for duplicate town names).
3. **Industry qualify.** Apply the §4 rules, the fitness name filter, and chain removal.
4. **Physical-space check.** Assessor land-use (CT CAMA, MassGIS) to drop home-based businesses.
5. **Merge and dedup.** Phone, or name + address normalization, keeping every column.
6. **Website.** Use the email domain, then evidence-scored candidates (`website_resolver.py`); use Brave only for what's left.
7. **Phone.** HTML evidence ladder, then a Playwright render, then screenshot OCR. Only accept a number if the site proves it's the right business.
8. **Score.** `buyer_signal_scorer.py` (relative tiers; call A then B).
9. **Comply.** Twilio landline + BUSINESS, then National DNC + internal opt-outs, then the wireless/porting scrub. Only then load the dialer.
10. **Report.** Town and industry distributions, and service-area counts.

---

## 7. Technical lessons and gotchas

- **Never take a number or website you can't tie to the business.** A wrong number is worse than none. Require a phone match, an address match, or name + town before accepting anything.
- **Matching addresses:** normalize case, punctuation, LLC/Inc/Corp, and Street→St/Avenue→Ave; drop suite/unit; compare house number + street core + town/ZIP.
- **Socrata:** page with `$limit`/`$offset`, filter server-side with `$where`, and order by a stable column. NAICS in the CT registry is text, so regex `\((\d{6})\)`.
- **NPPES:** results per query are capped, so split by state/city/taxonomy. The enumeration date gives "new practice" signals.
- **Overture:** filter on `bbox.xmin/ymin` for speed and always check the schema with `DESCRIBE`. Field names change between releases (`categories` → `taxonomy`/`basic_category`). Websites can be stale, phones are good, and `brand` flags chains.
- **Regex category matching:** test against tricky names. "therapist" catches physical therapists, "cleaning" catches dry cleaning, "union" catches credit unions, "bar" catches juice bars, "tire" catches retirement, "deli" catches delivery, "book" catches bookkeeping, "pub" catches public school, and "smoke" catches smokehouse. Use anchors (`^bar$`) and token boundaries (`(^|_)tires?(_|$)`).
- **Web scraping:**
  - Use a real User-Agent with a contact email, respect robots.txt, and try https/http and www/non-www.
  - Cap at about 800 KB per page.
  - Skip social and directory domains as "websites".
  - Prefer `tel:` links and schema.org data.
- **Playwright and OCR:**
  - The CPU bottleneck is OCR, not page loads. Keep concurrent tabs around 12 and time only the page load.
  - Scroll to trigger lazy loading.
  - Read header and footer tiles first, and stop early once a number is found.
- **Resume design:** keep a progress CSV keyed by site/domain. Don't cache transient failures (timeouts, ConnectionError), so they get retried.
- **Relative vs absolute scoring:** percentile tiers always produce a "Tier A". Use the Buyer_Score and Top_Signals to judge absolute quality.
- **Funnel accounting:** when counts shrink unexpectedly, check which input file was picked and how many rows have a website at all. Leads without a website can't be scored.
- **Large lead groups that share one phone** (landlords and management companies with many LLCs) collapse to one row on purpose: it's one call.

---

## 8. File and dependency cheat-sheet

```
pip install requests pandas twilio duckdb playwright rapidocr_onnxruntime pillow numpy
python -m playwright install chromium
```

| Script | Main input | Main output |
|---|---|---|
| lead_scraper.py | online sources | leads/leads_all.csv, dialer_ready.csv … |
| service_area_filter.py | leads_all.csv | in_service_area.csv |
| property_filter_v3.py | in_service_area.csv + ct_parcels_service_area.csv | property_check_results/physical_businesses.csv |
| website_phone_scraper.py (+site_signals.py) | physical_businesses.csv | website_scrape_results/2_websites_phones.csv |
| dedup_businesses.py | physical_businesses.csv + 2_websites_phones.csv | dedup_businesses.csv |
| list_industries.py / remove_industries.py | dedup_businesses.csv | industry_types.csv / dedup_businesses.csv (in place) |
| website_finder.py | dedup_businesses.csv | website_finder_results/leads_with_found_websites.csv |
| only_websites.py → prospect_scorer.py | leads_with_found_websites.csv | only_websites_scored.csv |
| find_missing_numbers.py → ocr_phone_finder.py → merge_numbers.py | only_websites_scored.csv | only_websites_final.csv |
| website_resolver.py | dedup_businesses.csv | dedup_businesses.csv (in place) |
| visual_phone_finder.py | dedup_businesses.csv | dedup_businesses.csv (in place) |
| count_phone_website.py | dedup_businesses.csv | enriched_dedup_businesses.csv |
| enrich_second.py | 2_websites_phones.csv | enriched_second.csv |
| combine_enriched.py | the two enriched files | enriched_combined.csv |
| buyer_signal_scorer.py | first CSV in folder | buyer_signal_results/2_buyer_signals_scored.csv |
| town_counts.py / service_area_1_industries.py / list_columns.py | first CSV in folder | reports |
| hampden_businesses.py | Overture (online) | hampden_county_businesses.csv |
| filter_business_landlines.py | businesses.csv | DIALER_READY_BUSINESS_LANDLINES.csv |
