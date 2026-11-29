"""Gzip response cache keyed by sha1 of (source, request). Never stores transient errors."""
import gzip
import hashlib
import os
import threading
import time
from pathlib import Path


class Cache:
    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def key(self, source, request):
        return hashlib.sha1(f"{source}|{request}".encode("utf-8")).hexdigest()

    def _path(self, key):
        return self.root / key[:2] / f"{key}.gz"

    def get(self, key):
        p = self._path(key)
        if not p.exists():
            return None
        try:
            return gzip.decompress(p.read_bytes()).decode("utf-8", "ignore")
        except (OSError, EOFError):
            return None

    def put(self, key, text):
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_bytes(gzip.compress(text.encode("utf-8", "ignore")))
        for attempt in range(6):  # Windows can refuse a replace while another thread is replacing the same key
            try:
                os.replace(tmp, p)  # atomic on Linux
                return
            except PermissionError:
                time.sleep(0.02 * (attempt + 1))
        try:
            tmp.unlink()  # same key = same content; the other writer's copy stands
        except OSError:
            pass
