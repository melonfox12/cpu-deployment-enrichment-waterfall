"""Shared Playwright browser: one Chromium, <= N tabs, timeout applies to page load only, scrolls to bottom.

Runs its own asyncio loop in a background thread so ThreadPool workers can call render(url) synchronously.
Respects robots.txt (caller checks) and gives up on challenge pages (caller sees outcome 'challenge')."""
import asyncio
import re
import threading

from .http import CHALLENGE_200, UA


class Renderer:
    def __init__(self, tabs=12, load_timeout_ms=20000):
        self.tabs, self.timeout = tabs, load_timeout_ms
        self.loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._err = None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self._ready.wait(60)

    def _run(self):
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._start())
        except Exception as e:  # playwright missing / browser not installed
            self._err = e
            self._ready.set()
            return
        self._ready.set()
        self.loop.run_forever()

    async def _start(self):
        from playwright.async_api import async_playwright
        self._pw = await async_playwright().start()
        self.browser = await self._pw.chromium.launch(headless=True)
        self.ctx = await self.browser.new_context(user_agent=UA)
        self.sem = asyncio.Semaphore(self.tabs)

    @property
    def available(self):
        return self._err is None

    async def _render(self, url):
        async with self.sem:
            page = await self.ctx.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=self.timeout)  # timeout = load only
                try:
                    await page.wait_for_load_state("networkidle", timeout=5000)
                except Exception:
                    pass
                for _ in range(6):  # scroll to the bottom so lazy content loads
                    await page.mouse.wheel(0, 4000)
                    await page.wait_for_timeout(250)
                html = await page.content()
            finally:
                await page.close()
            if CHALLENGE_200.search(html[:6000]) and len(html) < 30000:
                return "challenge", ""
            return ("ok", html) if re.search(r"\w", re.sub(r"<[^>]+>", "", html)) else ("empty", "")

    def render(self, url):
        """-> (outcome, html). outcome: ok / empty / challenge / transient_error / unavailable."""
        if not self.available:
            return "unavailable", ""
        try:
            return asyncio.run_coroutine_threadsafe(self._render(url), self.loop).result(timeout=90)
        except Exception:
            return "transient_error", ""

    def close(self):
        if self.available:
            async def _c():
                await self.browser.close()
                await self._pw.stop()
            try:
                asyncio.run_coroutine_threadsafe(_c(), self.loop).result(timeout=30)
            except Exception:
                pass
        self.loop.call_soon_threadsafe(self.loop.stop)
