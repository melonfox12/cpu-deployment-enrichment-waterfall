# Claude Code prompt: build the DIY waterfall evidence collector

Copy everything below the line into a new Claude Code session started in
`C:\Users\Max-work\OneDrive - Merchfly\Documents\business_files`.

---

Build a free, self-hosted "waterfall" evidence collector for my commercial-cleaning lead list. It works like Clay's waterfall, but it **collects and links evidence only**. For every prospect it takes every attribute I already have and searches 14 free sources for each one. Every time an attribute shows up somewhere, it records what else was linked to it there, and saves everything into a local relational database with CSV exports.

**This build does not choose final answers.** Later, in separate sessions, I'll ask Claude to read the database and boil it down to the single most certain mobile, decision maker, title and email per lead. Build for that: keep every candidate, its source, its context, and how strongly it is tied to the prospect.

## 0. Read first (context, not code to change)

- `CLAUDE.md`: project rules. They all apply, especially the folder access rules, the token rules (§2.1/2.1a: never print lead rows; summaries only), the evidence rule (§2.3), scraping conduct (§2.4) and the script conventions (§2.6).
- `context/lead_pipeline_playbook.md`, `context/sales-strategy.md`, `context/sales-rep-call-playbook.md`: what the leads are for (a live rep calls the decision maker's mobile after a receptionist call), the sources that work, and the dead ends.
- `leadgen/research_notes/Free enrichment sources for practices/*.md`: six research notes cataloguing free sources, with verdicts, robots.txt findings, limits and off-limits sites. **Treat their verdicts as binding.** Where a note says "unverified", check robots.txt and the terms yourself before building that source.
- `leadgen/*.py` (01–06 and the a–e variants): working code to adapt. It covers NPPES paging, the Overture DuckDB query, CT Socrata pulls, MassGIS spatial parcel queries, website evidence scoring, the Playwright render pool, email and people extraction, the phone evidence ladder, the CT registry and principals matching, and robots/fetch helpers. Read only the functions you need. Copy them; don't import the pipeline scripts.
- `leadgen/data/FINAL_hartford_hampden_medical_leads.csv`: the input. Check columns and fill rates only. It is read-only for this tool.
- `leadgen/data/raw_cache/`: caches you may reuse read-only:
  - `overture_raw.json` and `overture_all_bbox.json`
  - `osm_raw.json`
  - `ct_registry_all.csv` and `ct_principals.csv` (no residence fields)
  - `ct_parcels_hartford.csv`
  - `crawl_results.jsonl`
  - `web_progress.csv`
  - `twilio_cache.csv` (line types for 2,000 numbers, already paid for)

## 1. Hard rules (non-negotiable)

1. **Free only, and only the sources in §2.4.** No paid APIs and no paid calls of any kind. Brave, Twilio, Clay, Google Places, Yelp, Bing, SerpAPI and similar are off. The one exception is reading the existing `twilio_cache.csv`.
   - Don't build anything the research rated "usable with limits." That covers:
     - free tiers that need an account or key: Hunter, Apollo, Prospeo, Snov, Tomba, ZeroBounce, Reoon, Numverify, Gravatar, Foursquare on Hugging Face, ICANN CZDS
     - `ddgs`/DuckDuckGo, SAM.gov and the MA license-data download
     - Delta Dental, DocSpot, BBB, chambers, BNI and the specialty-society locators
   - Never sign up for anything.
2. **Polite, honest scraping.**
   - Respect robots.txt for the exact path, per host, using the project's User-Agent from the existing scripts (`lead-research-script/1.0 (contact: ...)`).
   - Use per-host rate limits and crawl delays.
   - No proxies, no rotating IPs or User-Agents, no stealth or fingerprint plugins, no logins, no CAPTCHA solving.
   - If a host shows a challenge (Cloudflare "Just a moment", Turnstile, DataDome, PerimeterX, a CAPTCHA) or keeps returning 403 or 429: stop using that host for the run, record it in `dead_ends`, and move on.
3. **Off-limits sources** (from the research notes; don't build them):
   - People-search sites (TruePeopleSearch, FastPeopleSearch, Whitepages, Spokeo, ThatsThem and the like).
   - Healthgrades, Zocdoc, Vitals, Yelp (site and API), YellowPages, Superpages, Manta, MapQuest, Nextdoor, Alignable, the ADA Find-a-Dentist search, Opencare, the Mass Dental Society search pages, and Yahoo, Bing or Google search and maps pages.
   - Google Maps scraping, LinkedIn pages (search snippets are leads only), Facebook, Instagram, X, Indeed, Craigslist and email-format.com.
   - SMTP RCPT probing and Microsoft 365 or Google "account exists" checks.
   - Any search-engine scraping, including the `ddgs` library. Its default backend scrapes Google and Bing.
4. **Privacy.**
   - Never download or store residence addresses, dates of birth or other personal fields (for example from CT principals); select columns explicitly.
   - Keep everything local under `leadgen/waterfall/`.
   - Never print keys, and never print lead rows to the console.
5. **Folders.** Write only inside `leadgen/waterfall/`, plus read-only use of the files above. Don't touch `DialerApp2/` or `context/`, and don't edit the pipeline scripts or the FINAL CSV.
6. **Conventions.** Follow CLAUDE.md §2.6: `python run_waterfall.py` with no flags, plus `config.yaml`; resumable; atomic writes; save progress after every chunk; Ctrl+C saves first; `utf-8-sig` CSVs; ZIPs padded to 5 digits; `pathlib` paths; one log file per run in `leadgen/waterfall/logs/`; a compact summary at the end.
   - *Exception I'm approving:* this tool may be a small package (`leadgen/waterfall/`) whose own modules import each other, because there are 14 source plugins. It must still not import the 01–06 pipeline scripts; copy what you need.

## 2. What to build

```
leadgen/waterfall/
  run_waterfall.py          # entry point: seed -> waterfall rounds -> export
  config.yaml               # sources on/off, rate limits, depth, batch size, lead filter
  core/  db.py  http.py  browser.py  normalize.py  extract.py  link.py  robots.py  cache.py
  sources/  <one module per source, each a class with: name, kind, needs_key, inputs, query(lead, seeds) -> findings>
  data/  waterfall.db  (SQLite)   exports/*.csv
  cache/  (raw responses, gzip, keyed by URL or query)
  logs/
```

### 2.1 Database (SQLite, relational)

- **`prospects`**: `lead_id` (PK, from the FINAL csv), name, street, city, state, zip, county, facility_type, tier, plus a snapshot of the input row as JSON.
- **`seeds`**: `seed_id`, `lead_id`, `attr` (one of `business_name`, `alias`, `street`, `zip`, `phone`, `email`, `email_domain`, `domain`, `website`, `person_name`, `person_title`, `npi`, `ct_registry_id`, `parcel_id`, `lat`, `lon`), `value`, `norm_value`, `origin` (input / which source plus finding_id), `round` (0 = input), `trust` (input / linked-strong / linked-weak).
- **`sources`**: `source_id`, name, kind (api / bulk / html / js), base_url, needs_key, enabled, robots_checked_at, notes.
- **`fetches`**: `fetch_id`, `source_id`, `lead_id`, request (URL or query), method, http_status, outcome (ok / empty / blocked / robots_disallowed / challenge / transient_error / error), cache_key, fetched_at, ms.
  - Don't cache transient errors; retry them on the next run.
- **`findings`**: `finding_id`, `lead_id`, `source_id`, `fetch_id`, `url`, `attr` (website, domain, phone, email, person_name, person_title, address, business_name, hours, provider_count, signal, and so on), `value`, `norm_value`, `context` (≤ 240 chars around it), `dom_path` or record field, and `matched_seeds`: which of the prospect's seeds appeared on the same page or record (for example `phone,street`).
  - Also store `match_strength` (see 2.3), `phone_hint` (mobile / cell / text / office / fax / direct / none, taken from the label text next to a number), `line_type` (from `twilio_cache.csv`, else `unverified`), and `extracted_at`.
- **`links`**: `link_id`, `finding_a`, `finding_b`, `relation` (`same_element` / `same_card` / `same_record` / `same_page`), `distance` (DOM or character distance).
  - This is what ties "Jane Smith", "Office Manager", "860-555-0101 (cell)" and "jane@practice.com" together when they sit in the same staff card or record.
- **`dead_ends`**: host or source, reason, first_seen, count.
- **Views:**
  - `v_candidates`: per lead, attr and norm_value, the count of distinct sources, the maximum match_strength, the list of sources, and the linked person names, titles and phones.
  - `v_coverage`: per source and attr, the number of leads with at least one finding.
  - These are aggregation aids only. **Do not pick winners.**

### 2.2 Waterfall rounds (per lead, cheapest and most reliable sources first)

- **Round 0:** load seeds from every useful column of the FINAL csv:
  - name, aliases from `merged_lead_ids` and `registry_name`, street, zip
  - `main_phone`, `dm_phone`, `unknown_mobile`, `phone_candidates`
  - emails from `all_emails`, `dm_email`, `practice_email`
  - `website`, `practice_domain`
  - DM name and title, `auth_official_name` and title, `clinical_contacts`, `registry_principals` (names only)
  - npi, `registry_business_id`, lat and lon
  - **Minimum input is the business name plus city and state; everything else adds search surface.**
- **Rounds 1..N** (default N = 3): for **every lead**, run **every source that can take each seed attribute as input**, once per distinct seed value, in the order in 2.4 (the matrix in 2.2a says which source takes which attribute).
  - **Maximize, don't short-circuit.** Unlike a classic paid waterfall, don't stop at the first hit for an attribute. Every applicable source runs for every seed value, so the database captures every place each attribute appears and what is linked to it there.
  - Run the same source once per seed value. For example: all phones, every alias, every person name, every domain.
  - Sensible per-lead caps go in `config.yaml`: up to 8 phones, 6 emails, 4 domains, 12 person names and 4 business names or aliases per lead per round. Log any seeds over a cap as skipped with reason `cap`.
  - New findings with `match_strength ≥ 80` become **linked-strong** seeds for the next round. Examples: a newly found domain gets crawled, a new person name gets searched in NPPES and the CT principals, a new phone gets cross-checked in the payer directories and Overture.
  - Findings with strength 35–79 become **linked-weak** seeds. They're used only by sources that verify on their own (for example, a website candidate is only followed after the page itself shows the name plus town).
  - Stop when a round adds nothing, or at the depth limit.
- **Batching:** batches of about 100 leads, with progress saved after each source per batch. Parallelism:
  - `ThreadPoolExecutor` (16) for plain requests
  - one shared Playwright browser with at most 12 tabs, timing only the page load and scrolling to the bottom
  - per-host semaphores

### 2.2a Per-attribute query plan (source × input attribute matrix)

Each source module declares the seed attributes it accepts. The orchestrator builds a query plan per lead: (seed value × every source that accepts that attribute). It runs every plan item, or records why one was skipped.

| # | Source | Queried with these seed attributes (one query per distinct value) | Returns |
|---|---|---|---|
| 1 | Practice website | `website`, `domain`, `email_domain` (each distinct domain is crawled) | people, titles, emails, phones, addresses, links |
| 2 | NPPES API + free monthly bulk V.2 file | `business_name`/`alias` + city/state; `npi`; `person_name` (NPI-1 first + last + state); `phone` and `street`+`zip` (bulk-file index, since the API can't search by them) | org, official name/title/phone, individuals, addresses |
| 3 | CMS Doctors & Clinicians | `business_name`/`alias`; `person_name`; `phone`; `street`+`zip`; `npi` | group, clinicians, phone, member count |
| 4 | Overture Places (local DuckDB extract) | `phone`; `business_name`/`alias` + town; `street`+`zip`; `domain`; `email` | websites, phones, emails, names |
| 5 | OpenStreetMap (cached extract + Nominatim for address checks) | `phone`; `business_name` + town; `street`+`zip`; `domain` | websites, phones, emails |
| 6 | CT Business Registry master (CT leads) | `business_name`/`alias` + town; `street`; `email` / `email_domain` (equality); `ct_registry_id` | registered email, registry ID, address |
| 7 | CT Registry Principals (CT leads) | `ct_registry_id` (business_id); `person_name` (other entities that person is a principal of, same town only) | principal names and designations |
| 8 | CT State Licenses and Outpatient Clinic licenses | `business_name`/`alias`; `person_name` (licensee); `street` + town | licensee and business names, addresses |
| 9 | CT CAMA and MassGIS parcels | `street`+`zip` (CT, local index); `lat`/`lon` (MA, spatial) | property owner, use code |
| 10 | Payer FHIR directories (Cigna, UHC/Optum, Humana, Centene, Molina) | `business_name` (Organization name); `npi` (identifier); `person_name` (Practitioner name); `street`/city/zip (Location address); `phone` (telecom search where the server supports it; otherwise match on the results) | org, location and practitioner phones, emails, urls, names |
| 11 | Domain tools (RDAP, crt.sh, DNS/MX, Wayback CDX, Common Crawl index) | `domain`, `email_domain`, `website` | registrant org, mail provider, sub-domains, history, page list |
| 12 | GDELT DOC + Google News RSS; Greenhouse/Lever boards | `business_name` + town; `person_name` + business; `domain` (job boards) | person names and titles, openings, moves, hiring contacts |
| 13 | Email pattern inference | `person_name` × every verified `domain` | candidate emails with basis |
| 14 | Twilio cache (read-only) | `phone` | line type |

**Audit table `query_plan`**: lead_id, seed_id, source_id, status (`done` / `skipped`), skip_reason (`not_applicable_state` / `cap` / `robots_disallowed` / `host_blocked` / `no_input` / `transient_retry`), fetch_id, round.
- Export it as `query_plan_coverage.csv`, with counts per source × attribute: planned, done, skipped by reason.
- **Acceptance:** every (lead × seed × applicable source) combination is either `done` or `skipped` with a reason. None is missing.

### 2.3 Linking and match strength (adapt `website_resolver` scoring from the existing scripts)

For each page or record, find which of the prospect's seeds appear on it:

| Seed on the page | Points |
|---|---|
| Phone (10 digits) | +100 |
| Street address (house number + street core) | +80 |
| Email or email domain | +60 |
| Same domain as a known website | +60 |
| NPI | +100 |
| Registry ID | +100 |
| Business name + town | +35 |
| Business name + state | +20 |
| None of the prospect's details | −50 |

- Every finding on that page inherits the page score as `match_strength`. A finding inside the same DOM block as a matched seed gets +20.
- Parked, for-sale and directory pages are rejected.
- Store everything, including weak findings (flagged), so later analysis can see the conflicts.

**DOM-level linking (the core of the build).** For each page:
1. Find the smallest container (a card, `li`, `tr`, `section`, or a block with a heading) that holds a person name together with a title, phone or email.
2. Write `links` rows with `same_element` or `same_card`.
3. Also capture:
   - `mailto:` and `tel:` links, and Cloudflare-encoded emails
   - schema.org JSON-LD: Person, Organization, MedicalBusiness, Dentist, `employee`, `founder`, `contactPoint`, and `JobPosting.applicationContact`
   - "Privacy Officer" and "Contact Person" on HIPAA notice and privacy pages (and in their PDFs, using `pypdf`)
   - "text us" and "cell" labels
   - staff and team cards
   - footers

Reuse the people and title regexes, STOP-word name validation and email junk filters from `04_enrich_contacts.py`, and the phone ladder from `05_phones.py`.

### 2.4 Sources: build exactly these as plugins, in this priority order (only sources the research rated fully usable)

1. **The practice's own website**, via requests with a Playwright fallback for JS sites.
   - Pages: home, plus pages from the menu and from `sitemap.xml`/robots Sitemap lines that match contact, about, team, staff, providers, doctors, leadership, administration, careers, new-patient, forms, privacy, HIPAA or notice. Depth 2, at most about 15 pages a site.
   - Collect PDFs of the privacy notice and new-patient forms (text only).
   - Reuse `crawl_results.jsonl` and verify before refetching.
2. **NPPES API v2.1:**
   - organizations by name + city/state
   - by NPI
   - NPI-1 individuals at the same practice address (clinician names, and owner-dentist candidates)
   - authorized-official name, title and phone
   - Optional: the monthly bulk V.2 file, including the endpoint and other-name files.
3. **CMS Doctors & Clinicians** (`mj5m-pzi6`): facility name, org PAC ID, member count, individual clinicians and phone. Check the columns against the data dictionary.
4. **Overture Places via DuckDB, all categories** (release from the STAC catalog; check the schema with `DESCRIBE` first): match by phone, name + town and address; collect websites, phones, emails and socials (store the socials as URLs only, never fetch them).
5. **OpenStreetMap:** use the cached Overpass data, and a Nominatim lookup only for address checks (1 request/second, cached).
6. **CT Business Registry master** (`n7gp-d28j`): `business_email_address`, name and address. CT leads only.
7. **CT Business Registry Principals** (`ka36-64k6`): names and designation only, joined on `business_id`. Store them as `person_name` findings with `source=ct_principals`. They are **not** decision makers by themselves (CLAUDE.md §2.3); they're evidence for later.
8. **CT State Licenses and Credentials** (`ngch-56tr`, `fxib-2xng`) and **CT Outpatient Clinic Licenses** (`6wh6-dmxt`): licensee name, business name or DBA, and address.
9. **CT parcels (CAMA `rny9-6ak2`) and MassGIS parcels** (spatial point query only; attribute queries time out): owner name and use code. Label the owner "property owner", since it is often a landlord.
10. **No-auth payer FHIR provider directories** (endpoints from the government research note; re-check each live and back off on 401/403):
    - Cigna `fhir.cigna.com/ProviderDirectory/v1`
    - UnitedHealthcare/Optum `flex.optum.com/fhirpublic/R4`
    - Humana `fhir.humana.com/api`
    - Centene
    - Molina
    - Fields: Organization, Location and PractitionerRole `telecom` (phone, email, url), practitioner names and addresses.
11. **Domain tools:**
    - RDAP via rdap.org (10 requests per 10 s)
    - crt.sh (≤ 5/min)
    - DNS MX/A via dnspython, to label the mail provider (Google, Microsoft 365, GoDaddy) and for catch-all awareness. Never probe mail servers.
    - Wayback CDX (≤ 20/min), to see whether a candidate domain belonged to the practice
    - Common Crawl URL index, to list known pages of a candidate domain
12. **News and jobs:**
    - GDELT DOC 2.0 API and Google News RSS (practice name + town): owner and manager names, openings, moves
    - Greenhouse and Lever public job-board APIs
    - schema.org `JobPosting` on practice sites (hiring contact names)
13. **Email pattern evidence:** infer the practice's format from any personal email found for any named person. Generate candidates for each person, ranked `first@`, `flast@`, `first.last@`, `firstl@`, with first@ first for 1–10-person practices per the email research note. Store them as `email` findings with `source=pattern_inference`, `match_strength` 0 and a `basis` field. No verification beyond MX.
14. **Twilio cache (read-only):** attach `line_type` to any phone found in `twilio_cache.csv`. No new lookups.

Build only these 14. Don't add other sources without asking me.

## 3. Outputs

`leadgen/waterfall/data/exports/` (rewritten at the end of each run, atomically):
- **`evidence_long.csv`:** one row per finding. Columns: lead_id, business, source, source_kind, url, matched_seeds, attr, value, norm_value, match_strength, phone_hint, line_type, context, linked_findings (as `attr=value` pairs), fetched_at.
- **`evidence_by_source.csv`:** one row per lead × source. One column per attribute (websites, phones, mobiles (hint or line type), emails, person_name|title pairs, addresses), each holding a de-duplicated `value [strength]` list.
- **`people_links.csv`:** one row per person found. Columns: lead_id, person_name, titles seen, phones linked, emails linked, sources, relations and best strength.
- **`candidates.csv`:** from `v_candidates`. Per lead, attr and value: source count, max strength, the sources, and linked people. No winner column.
- **`coverage_by_source.csv`** and **`dead_ends.csv`**.

## 4. Build order and checks

1. **Phase 0.** Read the context above. Print a short plan: sources to build, and anything you'll skip and why.
2. **Phase 1, core.** Build db schema, normalizers, cached HTTP with robots.txt and rate limits, the Playwright pool and challenge detection. Unit-test the normalizers and linking on 3 synthetic HTML fixtures (staff card, footer, JSON-LD). Use made-up data, never real leads.
3. **Phase 2, seed loader.** Run it on the FINAL csv and print seed counts per attr.
4. **Phase 3, sources.** For each plugin, test on a pilot of 20 leads (10 CT, 10 MA) and print only: requests made, outcomes by type, findings by attr, and leads with ≥ 1 finding of strength ≥ 80. Fix or disable it before moving on.
5. **Phase 4, orchestrator.** Run 50 pilot leads end to end and print a compact summary: per attribute, the leads with ≥ 1 candidate, ≥ 2 agreeing sources, and strength ≥ 80. Wait for my OK.
6. **Phase 5, full run** in the background on all leads, with progress in the log and a resumable state. Print a final summary of at most about 20 lines: runtime, requests by source and outcome, dead ends, and per-attribute coverage (any / strong / multi-source), for mobiles (hint or `line_type`), DM-like person names with a target title, emails (scraped vs pattern) and websites.

**Acceptance:**
- For every lead, every seed value was sent to every source that accepts its attribute. `query_plan` has no gaps, and every skip has a reason.
- Rerunning resumes without refetching cached results.
- No robots.txt violations or challenge pages are fetched twice.
- No paid calls.
- Every finding traces back to a fetch and a URL or record.
- All exports open in Excel.

Stop and ask me before:
- adding any source not in §2.4
- any action outside `leadgen/waterfall/`
- departing from a rule above
