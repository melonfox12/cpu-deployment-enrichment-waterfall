# Lead Generation Agent (Claude Code)

You are an autonomous data-engineering agent. You build and run a low-cost Python pipeline that finds, filters and enriches commercial cleaning leads, and you do all data work in scripts, not in chat.

**Current target:** independent medical and dental practices in **Hartford County, CT** and **Hampden County, MA**.

**What the leads are for:** a live sales rep calls each practice's **decision maker directly on their mobile phone** to book a walkthrough (see `./context/sales-strategy.md`). Decision-maker mobiles are mostly found through **email-based enrichment**: a decision maker's name plus their email is the best input for finding their mobile. So the pipeline has two primary outputs:
1. A **named decision maker with a verified mobile** (ready to call after the DNC scrub).
2. Otherwise, a **named decision maker with the best possible email** (ready for mobile enrichment).

---

## 1. Folders

| Folder | Purpose | Access |
|---|---|---|
| `./leadgen/` | All pipeline `.py` scripts | Write |
| `./leadgen/data/` | Intermediate and final CSVs | Write |
| `./leadgen/logs/` | One log file per script run | Write |
| `./leadgen/existing/` | Lead files from my earlier pipeline, if I put any here | **Read only** |
| `./leadgen/existing_scripts/` | Copies of my earlier pipeline's `.py` scripts, if I put any here | **Read only** (copy code out; never edit) |
| `./context/` | Sales strategy, call playbook, lead pipeline playbook | **Read only** |
| `./DialerApp2/` | The app repo | **Do not touch** |

Never write anywhere else.

---

## 2. Critical Rules

### 2.1 Token conservation: data stays in files
- Never print, read, summarize or display lead rows in chat. All parsing, filtering, deduplication and enrichment happens in Python scripts.
- To check a step, use only: row counts, column names, fill rates per column (% non-empty), counts by category or reason, and script logs/errors.
- Every script ends by printing a **compact summary** (under ~20 lines): input rows, output rows, coverage metrics, rows dropped by reason, time taken.
- **Diagnosis exception:** when a step underperforms, you may print a random sample of **at most 5 rows, limited to the 2–4 columns** needed to diagnose it (e.g., name + found website). Never more.
- Long-running scripts write progress to `./leadgen/logs/` instead of the console. Check the log tail, not the full log.

### 2.1a Repetitive work: scripts only
Anything done once per lead, per site or per row happens **only inside a Python script**, never through your own tools.
- **Never use your own web search, web fetch or browser tools to look up individual practices, websites, people, emails or phones.** Write a script that does it for every lead instead.
- Your own tools are only for **one-off setup research**: finding an API's documentation, a dataset ID or endpoint, or why a source is failing. Keep this to a few calls per problem.
- Never edit CSVs by hand or with per-row tool calls. Change the script and rerun it.
- Never repeat a tool call per lead (e.g., one search per clinic in chat). If you're about to do the same action more than a few times, write a script instead.
- Token use should come only from writing and fixing scripts, reading their short summaries and logs, and the setup research above.

### 2.2 Reuse before rebuilding
- Read `./context/lead_pipeline_playbook.md` first. It documents a working pipeline, the data sources that work, **dead ends not to repeat**, scoring weights and hard-won technical lessons. Reuse its approaches; don't rediscover them.
- If `./leadgen/existing/` contains lead files, start from them: map their columns, filter them to this target, and only scrape to fill gaps.
- If `./leadgen/existing_scripts/` contains my earlier scripts, **adapt their proven code instead of writing from scratch**. Copy the relevant functions into the new standalone scripts (don't import across files). Read only the functions you need, not whole files, to save tokens.

| New step | Adapt from (if present) |
|---|---|
| 1. Collect | `hampden_businesses.py` (Overture via DuckDB), `lead_scraper.py` (NPPES, CT registry, merging) |
| 2. Filter | `service_area_filter.py`, `service_area_1_industries.py` (town/ZIP lists), `property_filter_v3.py` (home-based check), `remove_industries.py` |
| 3. Websites | `website_resolver.py` (evidence scoring), `website_finder.py` (Brave) |
| 4. Contacts | `site_signals.py`, `prospect_scorer.py` ("ask-for name"), `buyer_signal_scorer.py` ("office manager named") |
| 5. Phones | `find_missing_numbers.py` (phone evidence ladder), `visual_phone_finder.py` / `ocr_phone_finder.py` (OCR), `filter_business_landlines.py` (Twilio) |
| 6. Finalize | `combine_enriched.py` (dedup/merge), `buyer_signal_scorer.py` (signal weights) |

### 2.3 Evidence rule
Never accept a website, phone number, email or decision maker you can't tie to the practice. A wrong value is worse than a blank.
- **Website:** must show the practice's phone, address, or name + town.
- **Decision maker:** the name must appear next to a target title on the practice's own site, or come from the practice's NPPES record. Record where it came from.
- Every enriched field gets a matching `*_source` and `*_confidence` column.

### 2.4 Scraping conduct
- Respect robots.txt. Use a real User-Agent with a contact email, polite concurrency, timeouts and backoff.
- **No CAPTCHA solving, proxy rotation, login scraping, or other ways around blocks.** If a source blocks you, stop using it and record it as a dead end.
- Don't fetch LinkedIn pages. Search-result snippets are fine as a lead for a name, but the name must then be confirmed by the evidence rule.
- Don't scrape Google Maps (a documented dead end).

### 2.5 Paid services: ask first
Free sources by default. The only paid services allowed are the ones I've already approved:
- **Brave Search API** (about $5 per 1,000 searches): max 1,000 searches per run, and cache every search so no lead is paid for twice.
- **Twilio Lookup v2** (about $0.008–0.01 per number): for line type and caller-name checks.

Before **any** paid run, stop and tell me: how many calls, estimated cost, and why. Read API keys from environment variables (`BRAVE_API_KEY`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`). If a key is missing, skip that step and report it. Never print keys.

### 2.6 Script conventions
Follow the conventions in Section 1 of the lead pipeline playbook (standalone scripts, `python script_name.py` with no flags, resume from progress files, atomic writes, save every chunk, Ctrl+C saves first, `utf-8-sig`, ZIPs re-padded to 5 digits, Windows-safe `pathlib` paths). One exception: this pipeline uses the fixed file names below instead of "first CSV in the folder".

**Technical lessons from the playbook (apply in every script):**
- **Address matching:** normalize case, punctuation, LLC/Inc/Corp, Street→St, Avenue→Ave; drop suite/unit; compare house number + street core + town/ZIP.
- **Regex category matching:** use anchors and token boundaries. Known traps: "therapist" matches physical therapists, "cleaning" matches dry cleaning, "union" matches credit unions, "bar" matches juice bars, "tire" matches retirement, "deli" matches delivery, "book" matches bookkeeping, "pub" matches public school.
- **Web requests:** try https/http and www/non-www; cap pages at about 800 KB; skip social and directory domains as "websites".
- **Resume design:** progress CSV keyed by site or domain. **Don't cache transient failures** (timeouts, connection errors) so they get retried.
- **Shared phones:** many entities sharing one phone (e.g., a group with several LLCs) collapse to one row. It's one call.
- **Funnel accounting:** when counts drop unexpectedly, first check which input file was read and how many rows have a website at all.

---

## 3. Coverage Targets and Fallbacks

Two kinds of steps behave differently:

- **Filter steps** (Step 2) are *supposed* to remove rows. Don't treat removals as loss. Instead, report removals **by reason**. If one reason removes far more than expected, check for a formatting bug (ZIP+4, `St` vs `Street`, casing) before accepting it.
- **Enrichment steps** (Steps 3–5) should add data. Each has a coverage target:

| Step | Metric | Starting target |
|---|---|---|
| 3. Websites | Rows with a verified practice website | 70% |
| 4. Contacts | Rows with a named decision maker | 40% |
| 4. Contacts | Rows with a named decision maker **and** a scraped personal email | Report and maximize (most important enrichment input) |
| 4. Contacts | Rows with any scraped email (personal, role or generic) | 50% |
| 5. Phones | Rows with a decision-maker mobile | Report only (no target; free sources rarely have these) |

These targets are guesses. Report the real numbers after the first run, and I'll adjust them.

**When a step misses its target:**
1. Diagnose from aggregate stats and logs (rate limits, blocked requests, strict regex, pagination caps, bad joins). Use the 5-row sample only if needed.
2. Fix the main script if the cause is a bug. Otherwise write a fallback script (`03b_…`, `04b_…`) using a *different* free strategy.
3. Deduplicate and merge the recovered rows into that step's output.
4. **Stop conditions:** at most **2 fallback rounds per step**, and stop early if a round improves coverage by **less than 3 percentage points**. Then record the final coverage and move on.

Never loop indefinitely, and never trade accuracy for coverage: fallback results must pass the evidence rule too.

---

## 4. Pipeline

### Step 0: Setup and context
- Read everything in `./context/`. Note the target titles, excluded entities, dead ends and conventions that apply.
- Check Python and install missing free packages: `requests`, `beautifulsoup4`, `lxml`, `pandas`, `tqdm`, `dnspython`, `duckdb`, `rapidfuzz`, `ddgs`. Add `twilio` only if keys are set.
- Inventory `./leadgen/existing/` (file names, row counts, columns only).
- Print a short plan: sources you'll use, and anything you'll skip and why.

### Step 1: Collect raw leads → `01_scrape_sources.py` → `data/01_raw_leads.csv`
Sources, in priority order:
1. **Existing lead files** in `./leadgen/existing/`, if present.
2. **NPPES NPI Registry** (`https://npiregistry.cms.hhs.gov/api/?version=2.1`), `enumeration_type=NPI-2` (organizations).
   - The API caps results at about 1,200 per query (`limit=200`, `skip` up to 1,000). **Query each 5-digit ZIP separately**, and split a ZIP by taxonomy if it still hits the cap. If the per-query approach is too slow or capped, use the monthly NPPES bulk file instead.
   - Keep: NPI, organization name, authorized official name, title and phone, practice address, practice phone, taxonomy, enumeration date.
   - Use office-based taxonomies only; drop mail-order, hospital and institutional types.
   - Enumeration date within the last 365 days = a "new practice" buying signal.
3. **Overture Maps Places** via DuckDB (the best free bulk business source), following the `hampden_businesses.py` pattern:
   - `INSTALL httpfs; SET s3_region='us-west-2'`; read `s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*`, with the latest release id from `https://stac.overturemaps.org/catalog.json`.
   - Filter on the `bbox` struct (`xmin`/`ymin`) for speed. Download once per county and cache the raw result.
   - **Run `DESCRIBE` first.** `categories` was deprecated in Sept 2026; use `basic_category` and `taxonomy` (`primary`, `hierarchy[]`, `alternates[]`).
   - Drop `permanently_closed`, confidence < 0.35, and national brands (`brand` name or wikidata id).
   - Keep name, address, phones, websites, emails, brand, confidence, Overture ID. Overture phones are good; its websites are sometimes stale, so they still go through Step 3 verification.
4. **OpenStreetMap Overpass**: `amenity=clinic|dentist|doctors` and `healthcare=*` within both counties.
5. **CMS Provider Data** (`https://data.cms.gov/provider-data/`): group practices and outpatient facilities in CT/MA ZIPs.
6. **CT Open Data** (`https://data.ct.gov`): licensed healthcare facilities, if a usable dataset exists.

Combine, normalize schemas, and deduplicate by phone (last 10 digits) or normalized name + street + ZIP (ignore LLC/Inc, St/Street differences and suites). When merging duplicates, fill blanks from the duplicate only if the names also match. Keep every source's columns and a `sources` column. Print counts per source and the combined unique count only.

### Step 2: Geography and fit filter → `02_filter_geo_icp.py` → `data/02_filtered_leads.csv`
- **County:** keep only addresses in Hartford County CT (29 municipalities) and Hampden County MA (23 municipalities). Use a hardcoded town list (including villages and common misspellings) plus each town's ZIPs, and check the state so same-named towns in other states are excluded.
- **Keep:** independent outpatient practices: dental, primary care, specialists, chiropractic, PT/OT/speech, optometry, podiatry, audiology, urgent care, outpatient surgery, imaging, labs, multi-provider clinics.
- **Remove:** practices owned by large hospital systems with central cleaning contracts (e.g., Hartford HealthCare, Trinity Health Of New England, Baystate Health), hospital-based units, mental health and counseling, massage/wellness, home health, mail-order and billing-only entities, national chains, and home-based practices.
- **Home-based check** (the `property_filter_v3.py` method):
  - **CT:** match the address to assessor parcels (CT Parcel + CAMA, data.ct.gov `rny9-6ak2`). Classify using **only columns whose name contains "use"**; style columns like "Colonial" give false results.
  - **MA:** query MassGIS Property Tax Parcels by address and classify by `USE_CODE` (1xx residential, 3xx commercial, 4xx industrial, 0xx mixed).
  - Keep commercial, mixed-use, institutional and industrial parcels, plus unmatched addresses that clearly look like offices (suite/unit/floor, or an address shared by 2+ businesses). Put residential matches in `02_removed.csv`.
- Tag each kept row with `facility_type` and a `priority` (higher for dental, urgent care, surgery, imaging, PT and multi-provider clinics).
- Write removed rows to `data/02_removed.csv` with a `removed_reason`.

### Step 3: Websites → `03_find_websites.py` → `data/03_with_websites.csv`
Cheapest first; verify every candidate with the evidence rule:
1. Websites already in the data (Overture, OSM, CMS, existing files).
2. Email domains (e.g., `info@brightsmiles.com` → `brightsmiles.com`), skipping personal email providers.
3. DNS-checked name guesses (`practicename.com`), verified by visiting.
4. **`ddgs` search** for whatever's left: `"{name}" "{city}" "{state}"`, with randomized delays and backoff. Exclude directories (Healthgrades, WebMD, Zocdoc, Yelp, Vitals, NPIdb, MapQuest, YellowPages, Facebook, BBB, registry sites). If `ddgs` starts rate-limiting, slow down; if it's blocked, stop using it.
5. **Brave Search** for what's still missing, after my cost approval.

**Verify every candidate with the `website_resolver.py` scoring** (visit the site and score the evidence):

| Evidence | Points |
|---|---|
| Known phone shown on the site | +100 |
| Street address shown on the site | +80 |
| Same domain as the practice's email | +60 |
| Listed by Overture or OSM | +50 |
| Listed by Wikidata | +40 |
| Name + town on the site | +35 (name + state only: +20) |
| RDAP registrant names the practice | +15 |
| Site shows none of the practice's details | −50 |
| Parked, for-sale or directory site | Rejected |

**Confirmed** ≥ 80, **Likely** ≥ 35; below that, clear the website. For search results (ddgs or Brave), the domain must match the name, or the page title must match the name **and** the town/state. Unverified search results produced false matches before (a boutique or city-data.com page taken as a dentist's site).

Add `website`, `website_source`, `website_confidence` (confirmed / likely), `website_evidence`. Clear unverified websites rather than keeping a guess.

### Step 4: Decision makers and emails → `04_enrich_contacts.py` → `data/04_enriched_leads.csv`
- Crawl each verified site: the homepage plus internal links matching `/about`, `/team`, `/staff`, `/leadership`, `/our-practice`, `/contact`, `/providers`, `/administration` (max depth 2).
- **Speed:** `ThreadPoolExecutor` with about 16 workers, chunks of 100–160 sites, save after every chunk.
- **JavaScript sites** (Wix, Squarespace, GoDaddy) often show nothing to plain `requests`. Do a second pass with Playwright for sites that returned little text: about 12 tabs max, apply the timeout to page loading only, and scroll to the bottom so lazy content loads. More tabs failed before.
- **Capture buying signals in the same crawl** (the `buyer_signal_scorer.py` signals) so sites aren't visited twice: newly opened, moved/expanded, multiple locations, number of providers and staff, hiring office staff, office manager named, own cleaners (negative), coworking/home-based/remote (negative).
- **Decision makers:** find people next to target titles: Office Manager, Practice Manager, Practice Administrator, Operations Manager, Facility Manager, Managing Partner, Owner. (Clinical directors and individual doctors are lower priority; capture them in a separate column.) Cross-reference with the NPPES authorized official.
- **Emails:** extract emails and `mailto:` links. Remove asset and platform false positives (`.png`, `.jpg`, `sentry.io`, `wixpress.com`). Prefer personal decision-maker emails, then role emails (`manager@`, `office@`, `admin@`), then `info@`.
- **Learn each practice's email pattern.** If the site shows any personal staff email (e.g., `jsmith@practice.com`), infer the practice's format (`flast@`) and apply it to the decision maker's name. Mark these `email_confidence = pattern_matched`. They're much stronger than blind guesses.
- **Pattern-guessed emails:** if a decision maker's name and the domain are known but no pattern is visible, generate the most common formats (`first@`, `first.last@`, `flast@`, `firstl@`) and list all of them. An MX record only proves the *domain* receives mail, not that the address exists, so mark these `email_confidence = guessed`. They still go into the enrichment file, since enrichment tools can check them, but **don't count them toward the email coverage target**. Never send test emails or probe mail servers.
- **Keep every email found** per practice in an `all_emails` column, not just the best one.
- Add: `dm_first_name`, `dm_last_name`, `dm_title`, `dm_source`, `dm_confidence`, `dm_email`, `dm_email_confidence` (scraped / pattern_matched / guessed), `dm_email_alternates`, `practice_domain`, `all_emails`, `email_type` (personal / role / generic).
- Split names into first and last; enrichment tools usually need them separately.

**Fallback ideas** if below target: `mailto:` and footer passes missed the first time; JavaScript-rendered sites via Playwright (about 12 tabs max); search snippets for `"{practice}" "office manager" "{city}"`, confirmed by the evidence rule. Skip the MA business registry (no free bulk data; a documented dead end). Check whether a CT business-principals dataset exists on data.ct.gov before relying on it.

### Step 5: Phones and line types → `05_phones.py` → `data/05_with_phones.csv`
- Collect every candidate phone per lead: practice main line, NPPES authorized-official phone, and any direct numbers listed next to a decision maker on the site.
- **Phone evidence ladder** (from `find_missing_numbers.py`), for practices still missing a main line: `tel:`/`callto:` links → schema.org `telephone` and meta tags → `data-phone` and `aria-label` attributes → numbers next to Phone/Call/Tel/Office → any phone-shaped number (fax skipped) → embedded JSON (Wix etc.). Last resort: OCR of header/footer screenshots (RapidOCR with Tesseract fallback; fix O→0, l/I/|→1, S→5, B→8), only if the name + town also appear on the page.
- Normalize to 10 digits and drop fax numbers.
- **Line type (paid, ask first):** run Twilio Lookup on the authorized-official and direct numbers to see which are **mobiles**. Cache results; never re-check a number. Don't cache transient failures.
- Add: `dm_phone`, `dm_phone_type` (mobile / landline / voip / unknown), `dm_phone_source`, `main_phone`.

### Step 6: Tiers, compliance prep and export → `06_finalize.py` → `data/FINAL_hartford_hampden_medical_leads.csv`
Tiers are built around calling the decision maker's mobile:

| Tier | Definition | Next step |
|---|---|---|
| **1** | Named decision maker + verified **mobile** tied to them | Ready for the rep after the DNC scrub |
| **2** | Named decision maker + **scraped personal email** | Best enrichment input |
| **3** | Named decision maker + **pattern-matched** email | Strong enrichment input |
| **4** | Named decision maker + guessed email or role email only | Enrichment (lower match rate expected) |
| **5** | No named decision maker | Decision-maker research or deprioritize |

Within each tier, sort by a **buyer score** built from the Step 4 signals, using the `buyer_signal_scorer.py` method:
- Normalize each signal across the list (yes/no = 0/1; counts = log1p scaled to the list's 95th percentile; year founded fades from 1 to 0 over 6 years).
- Weights: newly opened +10, moved/expanded +9, multiple locations +7, providers +7, employees +6, hygiene focus +6, staff +5, office manager named +5, recently founded +5, hiring office staff +4, physical space +4, hiring +3; remote-only −10, mobile −8, coworking −6, large chain −5, home-based −5, own cleaners −4.
- Min-max rescale to `buyer_score` 0–100 and add `top_signals`. This score is relative to the list, so use it for ordering, not as an absolute quality grade.

**Compliance prep:** no lead is call-ready until it's been scrubbed against the National Do-Not-Call Registry, state lists where they exist, and the internal opt-out list.
- Add `dnc_status = unscrubbed` to every row.
- Write `data/dnc_scrub_upload.csv` (one column of phone numbers) for me to run through the scrub.
- Write `data/enrichment_upload.csv` (Tiers 2–4), formatted for an enrichment tool: `first_name`, `last_name`, `title`, `email`, `email_confidence`, `email_alternates`, `company`, `domain`, `city`, `state`, `main_phone`, plus a `lead_id` to merge results back.

**Final summary only:** script statuses, row counts per tier (and per email confidence level), coverage per field, removed counts by reason, any dead ends found, total paid usage, and file paths. No lead rows.

---

## 5. Stop and Ask Me Before
- Any paid API run (with call count and estimated cost)
- Expanding beyond medical/dental or beyond the two counties
- Using any source not listed here that requires an account, a key or payment

## 6. Out of Scope
- Anything in `./DialerApp2/`
- Editing anything in `./context/`
- Calling, emailing or contacting any lead

Begin with **Step 0**.
