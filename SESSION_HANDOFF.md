# Session handoff: lead pipeline (written 2026-11-28)

This picks up the work from the previous Claude Code session on the laptop. **Read `CLAUDE.md` first**; it is the project's rulebook. Everything below is the state and the decisions that are not in CLAUDE.md.

**Overall:**
- **Medical list:** done and usable.
- **Medical chain:** one optional website and email chain is unfinished.
- **Other-industries list:** paused in Step 3.
- **DIY waterfall tool:** planned, waiting on the owner's answers.

---

## 1. Owner's decisions and rules (on top of CLAUDE.md)

- **Free sources and free APIs only. No paid APIs.**
  - Brave stays skipped (the account has no credit; HTTP 402).
  - No new Twilio lookups. The cached results in `leadgen/data/raw_cache/twilio_cache.csv` (2,000 numbers) are free to reuse.
  - Don't sign up for accounts.
- **Paid usage so far:**
  - Twilio: 2,000 line-type lookups ≈ $16, approved by the owner in two batches of 1,000.
  - Brave: $0.
- **No search-engine scraping.**
  - `ddgs` is disabled (`DDGS_DISABLED = True` in the 03 scripts). Its default backend also scrapes Google and Bing.
  - People-search sites, Healthgrades, Zocdoc, Yelp and similar sites are off-limits. They block bots, or their robots.txt or terms forbid it.
- **Mobiles:**
  - `dm_phone` holds only Twilio-confirmed mobiles tied to the named decision maker.
  - `unknown_mobile`, the column next to it, holds every other confirmed mobile for that practice.
  - Non-mobile decision-maker numbers were discarded; the audit trail is in `phone_line_types`.
  - `main_phone`, the practice line for receptionist calls, is always kept.
- **Tiers:**
  1. decision maker + verified mobile
  2. decision maker + scraped or registry-matched personal email
  3. decision maker + email built from the practice's email pattern
  4. decision maker with a guessed, role or no email
  5. no named decision maker
- **CT registry principals** are stored in their own column (`registry_principals`). Per CLAUDE.md §2.3 they are **not** treated as decision makers unless the owner relaxes that rule.
- **Duplicate main phones** collapse to one row, keeping the best tier. The removed rows are in `06_removed_dup_phones.csv`.
- **Hospital systems and chains** are removed, including by website domain in Step 6 (`06_removed_chain_sites.csv`).
- **Nothing is DNC-scrubbed yet.** Every row has `dnc_status = unscrubbed`.
- **Scope was expanded with the owner's OK.** The non-medical leads in `leadgen/existing/` are enriched separately in `leadgen/other_industries/`.

## 2. Medical list (`leadgen/`): done, with optional finishing work

**Final files** in `leadgen/data/`:
- `FINAL_hartford_hampden_medical_leads.csv`: 3,356 leads.
  - Tiers: 1 = 264, 2 = 33, 3 = 20, 4 = 1,348, 5 = 1,691.
  - `from_existing_list`: yes = 1,089.
- `FINAL_medical_from_existing_list.csv`: the 1,089 leads that came from the owner's earlier file.
- `enrichment_upload.csv`: Tiers 2–4, for a mobile-lookup tool.
- `dnc_scrub_upload.csv`: 2,987 phone numbers.

**Coverage:**
- website 40.3%
- named decision maker 49.6%
- main phone 83.5%
- any real email about 31% (before the registry emails below)

**Scripts:** `leadgen/01…06` plus the fallbacks `03b/03c/03d/03e`, `04b/04c/04d` and `05b`. Every script runs as `python <script>.py` from `leadgen/`, with no flags, and resumes from caches in `leadgen/data/raw_cache/`.

**Unfinished medical chain** (it stopped when the laptop session restarted; all progress is cached):
1. `03e_render_and_address_match.py`: Playwright re-render of weak website candidates. It stopped at 960 of 2,098 renders.
   - Its stage 1 (same-address Overture matches) and the renders so far are cached in `web_progress.csv`.
   - `03_with_websites.csv` has not been rewritten yet (it still has 1,417 verified sites).
   - The yield is low: about 16 extra sites so far.
2. `04c_sitemap_emails.py`: crawls the new sites, runs a JavaScript pass on sites with no email, then a sitemap pass.
3. `04d_ct_registry_contacts.py`: CT registry emails and principals.
   - It already ran once: 750 CT leads matched, 684 emails added, 83 decision-maker emails.
   - Those columns are in `04_enriched_leads.csv`, but **not yet in `05_with_phones.csv` or FINAL**.
4. `05_phones.py`, then `05b_twilio_mobile.py`. 05b is cache-only: its cap of 2,000 is used up, so it makes no paid calls.
5. `06_finalize.py`.

**Running 1–5 in order** carries the registry emails into FINAL and finishes the re-renders. Expect any-email coverage to rise to about 35% or more. Note that 04c rewrites `04_enriched_leads.csv`, so 04d must run after it.

## 3. Other industries (`leadgen/other_industries/`): paused

- **Scripts:** copies of the medical pipeline, generated with industry-specific rules:
  - fit filter, chain list and website-name words
  - decision-maker titles (office manager, firm or legal administrator, center or child-care director, club general manager, property or facilities manager, operations manager, managing partner or principal, owner)
  - credentials (Esq., JD, CPA, DVM)
  - 05b set to 0 new lookups

  Paths resolve inside this folder. Caches were copied into `other_industries/data/raw_cache/`.
- **Done:**
  - `o1_select_existing.py`: 3,566 non-medical rows from `leadgen/existing/service_area_1_leads.csv`, tagged into 26 industry groups.
  - `02_filter_geo_icp.py`: kept 1,487 (property management 506, child care 431, law 286, insurance 117, accounting and tax 70, fitness 39, pet care 29, veterinary 9). Removed 2,079 with reasons in `data/02_removed.csv`, mostly industries the playbook doesn't qualify.
- **Paused:** `03_find_websites.py` was at about 450 of 1,445 candidates, 442 of them cached.
- **To resume,** run from `leadgen/other_industries/`, in order:
  `03_find_websites.py` → `03d_free_sources_fallback.py` → `03e_render_and_address_match.py` → `04c_sitemap_emails.py` → `04d_ct_registry_contacts.py` → `05_phones.py` → `05b_twilio_mobile.py` → `06_finalize.py`
- **Outputs:** `data/FINAL_other_industries_all.csv` and one `data/FINAL_<industry>_leads.csv` per industry. Expect several hours, mostly 03e rendering.

## 4. DIY waterfall evidence collector: planned, not built

- **Build prompt:** `leadgen/WATERFALL_BUILD_PROMPT.md`. It collects and links evidence from 14 fully usable free sources into SQLite, without picking winners.
- **Agreed addition, not yet in the file:** a `page_seed_matches` join table, one row per fetch and matched seed.
- **Research behind it:** `leadgen/research_notes/Free enrichment sources for practices/` (six notes). The combined report was never written; the notes are the source.
- **Status:** a separate session ran Phase 0 and asked the owner 5 questions, which are still unanswered. The previous session suggested these answers:
  1. Yes to the NPPES bulk download.
  2. Yes to `pip install pyyaml pypdf`.
  3. Cap the first run: payer lookups only for leads with an NPI or phone, and crt.sh/Wayback only for unverified domains.
  4. and 5. OK as proposed.
- **Pending owner decision:** keep `waterfall.db` and the cache in a local folder **outside OneDrive** (for example `C:\leadgen_waterfall_data\`), with only the CSV exports in `leadgen/waterfall/`. That needs the owner's explicit exception to CLAUDE.md's folder rule.

## 5. Known dead ends and gotchas

- **ddgs:** throttled after about 130 searches. It is disabled.
- **Brave:** no prepaid credit (HTTP 402). Skipped.
- **Foursquare OS Places:** the public bucket is gone; access needs an account.
- **MassGIS:** attribute queries time out, so MA parcel checks use spatial point queries with Overture coordinates or the free Census geocoder.
- **Twilio error 20003:** can be a temporary refusal. 05b now backs off and retries.
- **Overture:** `categories` is gone; use `taxonomy` and `basic_category`. Release 2026-11-18.0.
- **CT parcels:** classify using only columns containing "use".
- **Token rule:** never print lead rows. Use counts and fill rates only (CLAUDE.md §2.1).

## 6. New-machine setup

- Python 3.13, then:
  - `pip install requests beautifulsoup4 lxml pandas tqdm dnspython duckdb rapidfuzz ddgs twilio playwright pyyaml pypdf`
  - `python -m playwright install chromium`
- `leadgen/.env` holds the keys. Never print them. Brave and Twilio stay unused under the free-only rule.
- Wait for OneDrive to finish syncing before running anything.
- Run the pipeline on **one machine at a time**.
- Turn off sleep during long runs.
