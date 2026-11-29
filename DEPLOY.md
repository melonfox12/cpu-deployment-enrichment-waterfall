# Deploying the waterfall evidence collector to a CPU droplet

This folder is a copy. The originals were not moved or changed.

## What is in this folder

| Path | What it is |
|---|---|
| `leadgen/waterfall/` | The tool: `run_parallel.py` (start here), `run_waterfall.py` (one shard), `config.yaml`, `core/`, `sources/`, `exports.py`, `tests/`, and `cache/` (responses already fetched in the pilots) |
| `leadgen/data/` | `FINAL_hartford_hampden_medical_leads.csv` (3,243 medical leads; input list 1) plus every step's CSV, and `raw_cache/` (Overture, OSM, CT registry and principals, parcels, Twilio line types, crawl results) |
| `leadgen/other_industries/` | The other-industries run: scripts, data, `FINAL_*` lead files (`FINAL_other_industries_all.csv`, 1,485 leads, is input list 2), caches |
| `leadgen/existing/` | Your earlier lead files |
| `leadgen/*.py` | The medical pipeline scripts (reference; the waterfall does not import them) |
| `leadgen/research_notes/`, `context/`, `CLAUDE.md`, `SESSION_HANDOFF.md` | Project rules and context |
| `requirements.txt`, `setup.sh` | Dependencies and one-time server setup |

**Deliberately left out:** `leadgen/.env` (API keys; the waterfall does not need them), `DialerApp2/`, pilot databases and logs.

## How it runs in parallel

- `python run_parallel.py` starts `processes` copies (config.yaml, default 4) of `run_waterfall.py`. Each takes a fixed share of the
  leads (`crc32(lead_id) % N`), and all of them share one SQLite file (WAL mode) and one response cache.
- Inside each process, `workers` threads (default 16) go through the leads. Sources with strict per-host limits
  (`slow_sources`: payer directories, GDELT/job boards, crt.sh/Wayback/RDAP) run in a **second lane at the same time**, so they
  never hold up the website crawl or the local sources.
- **Rate limits are shared, not multiplied:** every per-host delay in `config.yaml` is multiplied by the number of processes, so
  four shards together still send GDELT at most one request per 5 s, crt.sh at most five per minute, and so on.
- Playwright: `browser_tabs` (12) is split across the shards (3 tabs each for 4 shards).
- Settings are chosen in the start-up menu below, so nothing needs editing before a run.
- **One run covers both lead lists in priority order.** Leads are handed to the workers highest-priority industry first, in every
  round and in every shard, so if a run is stopped early the top industries are the ones that are done. NPPES, CMS and the payer
  directories only run for medical leads (they are recorded as `not_applicable_industry` for the others).
- Ctrl+C (or `kill`) makes every shard finish its current items, save and exit; run `python run_parallel.py` again to resume.

## What limits speed (estimated from the actual input, round 1)

CPU is not the bottleneck; the polite per-host limits are.

| Work | Requests | Limit | Time |
|---|---|---|---|
| Website crawl (4,383 lead-domain pairs, up to 15 pages each) | tens of thousands | 1 s gap per site, many sites at once | about 1 to 1.5 hours with 4 to 8 shards, plus Playwright renders |
| NPPES (medical leads only) | about 5,600 | 0.3 s | about 30 min |
| Payer directories (medical leads only; 2,832 have an NPI or phone) | about 2 requests per lead per host | 1 s per host | about 1.5 to 2 hours (own lane) |
| crt.sh + Wayback (1,024 unverified lead-domains) | 1,024 each | 12 s / 3 s | **about 3.5 hours (own lane)** |
| **GDELT news (business names, aliases, decision makers)** | **about 9,500** | **1 request per 5 s, all shards together** | **about 13 hours (own lane)** |

Figures are for both lists (4,728 leads), estimated from the input, not measured. GDELT is the long pole: with it on, the whole run takes about 13 to 14 hours.
With GDELT off it takes about 3.5 to 4 hours (crt.sh is then the slowest lane; switch `domain_tools` off too for about 2 hours). To turn GDELT off, switch GDELT news/jobs off in the menu (or set `news_jobs: false` in `config.yaml`) (you lose news signals, and the job-board check
that uses links found on practice sites). Rounds 2 and 3 add only the new seeds that round 1 produced.

## Run it on your own Windows PC instead (no droplet)

A desktop with 8+ threads and 16+ GB RAM (for example an i5-14400F with 32 GB) runs this as fast as an 8 vCPU droplet; the total
time is set by the per-host rate limits, not the CPU. Home IPs are also blocked less often than datacenter IPs.

```powershell
cd "C:\Users\Max-work\Downloads\business_files\cpu deployment"
powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1     # once: venv, packages, Chromium (about 150 MB), self-tests
powershell -ExecutionPolicy Bypass -File .\run_windows.ps1       # starts the menu, then the run
```

- The menu asks "Run at low priority so this computer stays responsive (and keep it awake)?". Answer yes: the shards run below
  normal priority and Windows is told not to sleep while the run is active (released when the run ends).
- Ctrl+C stops all shards cleanly; run it again and choose "resume".
- The database uses WAL; if the folder path contains "OneDrive" it switches to the DELETE journal automatically. Prefer a folder
  that OneDrive does not sync.
- Exports are in `leadgen\waterfall\data\exports`; no copying needed.
- Don't run it here while a droplet run is going.

## 1. Create the droplet (DigitalOcean)

1. Create an account, add a payment method, and set a **billing alert** (Billing, Alerts).
2. Create Droplet: **Ubuntu 24.04 LTS** (Python 3.12; 22.04 will not work), **Basic, Regular CPU**, **4 vCPU / 8 GB RAM** is enough
   for 4 shards (each process holds about 0.25 GB of local indexes, measured; Chromium tabs need about 0.3 GB each). Pick NYC.
3. Authentication: add an **SSH key** (recommended). Create one on your PC if needed: `ssh-keygen -t ed25519` (PowerShell), then paste
   `~/.ssh/id_ed25519.pub` into the droplet form.
4. Note the droplet's IP address.

## 2. Upload this folder (from your PC, PowerShell)

Pack it as one file so thousands of small files transfer quickly (`tar` ships with Windows 10/11):

```powershell
cd "C:\Users\Max-work\Downloads\business_files"
tar --exclude="__pycache__" -czf "$env:TEMP\cpu_deployment.tgz" -C "cpu deployment" .
scp "$env:TEMP\cpu_deployment.tgz" root@DROPLET_IP:/root/
```

## 3. Set up and run (on the droplet)

```bash
ssh root@DROPLET_IP
mkdir -p /root/wf && cd /root/wf && tar -xzf ../cpu_deployment.tgz
bash setup.sh            # installs Python packages and Chromium, then runs the self-tests (about 5 minutes)
cd leadgen/waterfall
tmux new -s wf           # keeps the run alive if your SSH connection drops
. ../../.venv/bin/activate
python run_parallel.py
```

Detach with `Ctrl+B` then `D`; reattach later with `tmux attach -t wf`. Progress is in `leadgen/waterfall/logs/` (one log per shard,
with leads done and minutes left per lane). Look at the tail only:

```bash
tail -n 3 logs/run_*shard*.log
```

### The start-up menu

`python run_parallel.py` (or `python run_waterfall.py`, which goes through the same menu) asks, in the terminal:

1. **Resume or fresh start**, if an earlier database exists (a fresh start moves the old database aside; it is never deleted, and fetched pages stay cached).
2. **Reuse the last run's settings?** (one answer starts it the same way).
3. **Parallelism:** processes (suggested from this machine's CPUs and RAM), worker threads per process (fast and slow lane), Chromium tabs, rounds.
4. **Which leads:** CT, MA or both; which lead lists (medical 3,243, other industries 1,485; both by default); an optional lead
   limit for a trial run (0 = all; a limit picks round-robin across industries, so a 50-lead trial covers all 21); and the
   **enrichment order**: industries are processed from highest to lowest priority (`industry_priority` in `config.yaml`:
   dental, urgent care, surgery, imaging, PT, specialists, primary care, the other medical types, then child care, law,
   property management, insurance, accounting, veterinary, pet care, fitness). You can type a different order.
5. **Sources:** a numbered list to switch on or off, with the time cost shown. GDELT news/jobs gets its own question with an hour estimate for your lead count.
6. A summary, then **Start?**

Defaults come from `config.yaml`, which the menu never edits. The answers are saved to `data/run_config.yaml` (this run) and
`data/last_settings.json` (offered next time). With no terminal attached (cron, `nohup`) or `WF_NONINTERACTIVE=1` there are no questions:
the last saved settings are used. `WF_CONFIG=<file>` skips the menu and uses that file as it is.

## 4. Bring the results back (from your PC)

The exports are written when all shards finish. They are also rewritten on every rerun, so you can stop early and still get partial results.

```powershell
cd "C:\Users\Max-work\Downloads\business_files\cpu deployment"
scp -r root@DROPLET_IP:/root/wf/leadgen/waterfall/data/exports results_exports
scp root@DROPLET_IP:/root/wf/leadgen/waterfall/data/waterfall.db results_waterfall.db
```

Exports: `evidence_long.csv`, `evidence_by_source.csv`, `people_links.csv`, `candidates.csv`, `page_seed_matches.csv`,
`query_plan_coverage.csv`, `coverage_by_source.csv`, `dead_ends.csv`.

## 5. Shut it down (this stops the billing)

**Destroy** the droplet in the DigitalOcean dashboard. A powered-off droplet is still billed.
Lead data (names, phones, emails) lives on the droplet; destroying it removes it.

## Notes

- Datacenter IPs are challenged or blocked by some sites more often than a home connection. The tool stops using a host after a
  challenge or repeated 403/429 and records it in `dead_ends.csv`; a host that showed a challenge stays parked on reruns. It does not
  rotate proxies or solve challenges.
- Run it on one machine at a time. Do not run it on your PC while the droplet runs.
- If the folder is ever run from OneDrive, set `WF_JOURNAL=DELETE` first (WAL side files misbehave under OneDrive sync).
- Self-tests (no network except a local test server): `python tests/test_core.py` and `python tests/test_run.py`.
