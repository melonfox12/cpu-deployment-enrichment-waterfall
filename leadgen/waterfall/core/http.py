"""Polite HTTP: robots.txt per exact path, per-host rate limits, challenge detection, cache, no transient caching.

Outcomes: ok / empty / blocked / robots_disallowed / challenge / transient_error / error.
A host that shows a challenge or keeps returning 403/429 is parked for the rest of the run (dead_ends).
"""
import re
import threading
import time
from datetime import datetime
from urllib import robotparser
from urllib.parse import urlparse

import requests

UA = "Mozilla/5.0 (compatible; lead-research-script/1.0; contact: intelldraw@gmail.com)"
HEADERS = {"User-Agent": UA, "Accept": "text/html,application/json;q=0.9,*/*;q=0.5"}
CHALLENGE = re.compile(r"just a moment|cf-chl|turnstile|datadome|perimeterx|px-captcha|g-recaptcha|hcaptcha|"
                       r"attention required|verify you are (a )?human", re.I)
# A 200 page is only a challenge when it carries a strong marker: contact forms that merely load reCAPTCHA/Turnstile
# (very common on practice sites) must not park a whole host.
CHALLENGE_200 = re.compile(r"<title>[^<]*(just a moment|attention required|access denied|verify you are (a )?human|"
                           r"are you a robot|security check)|cf-browser-verification|captcha-delivery\.com|px-captcha", re.I)
MAX_BYTES = 800_000


def now():
    return datetime.now().isoformat(timespec="seconds")


class Http:
    def __init__(self, db, cache, per_host_delay=1.0, host_delays=None, strikes=3, scale=1, max_concurrent=4):
        """scale = number of shard processes sharing the machine: every per-host gap is multiplied by it, so the
        combined request rate to one host never exceeds the configured limit. max_concurrent caps overlapping
        requests to one host (the gap only spaces request STARTS, so slow APIs are not serialised)."""
        self.db, self.cache = db, cache
        self.scale = max(1, int(scale))
        self.delay = per_host_delay
        self.host_delays = host_delays or {}
        self.strikes = strikes
        self.max_concurrent = max_concurrent
        self._robots, self._next, self._strikes = {}, {}, {}
        self._lock = threading.Lock()
        self._robots_locks, self._sems = {}, {}
        # hosts that showed a challenge in an earlier run stay parked, so a challenge page is never fetched twice
        self._parked = {r[0] for r in db.q("SELECT host FROM dead_ends WHERE reason='challenge'")}

    def _sem(self, host):
        with self._lock:
            return self._sems.setdefault(host, threading.BoundedSemaphore(self.max_concurrent))

    def _slot(self, host):
        """Reserve the next allowed start time for this host and return how long to wait for it."""
        with self._lock:
            t = time.time()
            start = max(t, self._next.get(host, 0))
            self._next[host] = start + self.crawl_delay(host)
            return start - t

    def parked(self, host):
        return host in self._parked

    def _park(self, host, reason):
        self._parked.add(host)
        self.db.dead_end(host, reason, now())

    def _strike(self, host, reason):
        with self._lock:
            self._strikes[host] = self._strikes.get(host, 0) + 1
            hit = self._strikes[host] >= self.strikes
        if hit:
            self._park(host, reason)

    def robots_ok(self, url):
        u = urlparse(url)
        base = f"{u.scheme}://{u.netloc}"
        with self._lock:
            rp = self._robots.get(base)
        if rp is None:
            with self._lock:
                lk = self._robots_locks.setdefault(base, threading.Lock())
            with lk:  # one robots.txt fetch per host even when several threads arrive together
                with self._lock:
                    rp = self._robots.get(base)
                if rp is None:
                    rp = robotparser.RobotFileParser()
                    try:
                        r = requests.get(base + "/robots.txt", headers=HEADERS, timeout=8)
                        if r.status_code == 200:
                            rp.parse(r.text.splitlines())
                        elif r.status_code in (401, 403):
                            rp.disallow_all = True
                        else:
                            rp.parse([])
                    except requests.RequestException:
                        rp.parse([])
                    with self._lock:
                        self._robots[base] = rp
        try:
            return rp.can_fetch(UA, url)
        except Exception:
            return True

    def crawl_delay(self, host):
        return self.host_delays.get(host, self.delay) * self.scale

    def get(self, source, url, lead_id="", params=None, source_id=0, check_robots=True, as_json=False,
            use_cache=True, bad=None):
        """-> (fetch_id, outcome, text). Cached 'ok'/'empty' results are reused without a network call."""
        req = url + ("?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items())) if params else "")
        key = self.cache.key(source, req)
        host = urlparse(url).netloc
        if use_cache:
            hit = self.cache.get(key)
            if hit is not None:
                return self._log(source_id, lead_id, req, "GET", 200, "ok" if hit else "empty", key, 0), \
                    ("ok" if hit else "empty"), hit
        if self.parked(host):
            return self._log(source_id, lead_id, req, "GET", 0, "blocked", "", 0), "blocked", ""
        if check_robots and not self.robots_ok(url):
            self.db.dead_end(host, "robots_disallowed:" + urlparse(url).path[:40], now())
            return self._log(source_id, lead_id, req, "GET", 0, "robots_disallowed", "", 0), "robots_disallowed", ""
        with self._sem(host):
            wait = self._slot(host)
            if wait > 0:
                time.sleep(wait)
            if self.parked(host):  # parked while this thread was queued
                return self._log(source_id, lead_id, req, "GET", 0, "blocked", "", 0), "blocked", ""
            t0 = time.time()
            try:
                r = requests.get(url, params=params, headers=HEADERS, timeout=(6, 15), stream=True)
                raw = b""
                for c in r.iter_content(65536):
                    raw += c
                    if len(raw) >= MAX_BYTES:
                        break
                r.close()
                status, text = r.status_code, raw.decode(r.encoding or "utf-8", "ignore")
            except requests.RequestException:
                return self._log(source_id, lead_id, req, "GET", 0, "transient_error", "", 0), "transient_error", ""
        ms = int((time.time() - t0) * 1000)
        if status in (403, 429) or CHALLENGE.search(text[:6000] if status != 200 else text[:3000]) and status != 200:
            self._strike(host, f"http_{status}")
            out = "challenge" if CHALLENGE.search(text[:6000]) else "blocked"
            if out == "challenge":
                self._park(host, "challenge")
            return self._log(source_id, lead_id, req, "GET", status, out, "", ms), out, ""
        if status == 200 and len(text) < 30000 and CHALLENGE_200.search(text[:6000]):
            self._park(host, "challenge")
            return self._log(source_id, lead_id, req, "GET", status, "challenge", "", ms), "challenge", ""
        if status == 200 and bad and bad(text):  # e.g. a rate-limit notice served as 200: retry later, never cache
            return self._log(source_id, lead_id, req, "GET", status, "transient_error", "", ms), "transient_error", ""
        if status >= 500:
            return self._log(source_id, lead_id, req, "GET", status, "transient_error", "", ms), "transient_error", ""
        if status in (404, 410, 204) or not text.strip():
            self.cache.put(key, "")
            return self._log(source_id, lead_id, req, "GET", status, "empty", key, ms), "empty", ""
        if status != 200:
            return self._log(source_id, lead_id, req, "GET", status, "error", "", ms), "error", ""
        self.cache.put(key, text)
        return self._log(source_id, lead_id, req, "GET", status, "ok", key, ms), "ok", text

    def _log(self, source_id, lead_id, req, method, status, outcome, key, ms):
        return self.db.exec(
            "INSERT INTO fetches(source_id,lead_id,request,method,http_status,outcome,cache_key,fetched_at,ms) "
            "VALUES(?,?,?,?,?,?,?,?,?)", (source_id, lead_id, req, method, status, outcome, key, now(), ms)).lastrowid
