"""Run the waterfall as several processes on one machine. Run: python run_parallel.py   (no flags)

It first asks for the run settings in the terminal (menu.py): processes, threads, Chromium tabs, rounds, states, a trial-run
lead limit, which sources are on (including GDELT news), and resume vs fresh start. With no terminal attached it uses the
last saved settings; WF_CONFIG=<file> skips the menu. `processes` sets how many shards (suggested: CPUs, at most 8). Each shard is a normal
run_waterfall.py process with WF_SHARD=i/N: it takes the leads whose crc32(lead_id) % N == i, shares the SQLite file
(WAL) and the response cache with the others, and multiplies every per-host delay by N so the combined request rate
to any host stays inside the configured limit. When all shards finish, this launcher writes the exports once.
Rerun it after a stop: every shard resumes from waterfall.db. Ctrl+C reaches all shards (same process group);
each finishes its current items, saves and exits."""
import os
import subprocess
import sys
import time
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent


def keep_awake(on):
    """Windows: stop the PC sleeping while the run is active (a sleeping PC pauses every request). No-op elsewhere."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 if on else 0x80000000)
        except Exception:
            pass


def popen_kwargs(low):
    """Lower the shards' CPU priority so a desktop stays usable (BELOW_NORMAL on Windows, nice 10 on Linux/macOS)."""
    if not low:
        return {}
    if sys.platform == "win32":
        return {"creationflags": 0x00004000}
    return {"preexec_fn": lambda: os.nice(10)}


def main():
    sys.path.insert(0, str(HERE))
    if os.environ.get("WF_CONFIG"):  # explicit settings file: no questions
        cfg_path = Path(os.environ["WF_CONFIG"])
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    else:
        import menu
        base = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
        cfg_path, cfg = menu.configure(base, HERE)
    n = int(cfg.get("processes") or min(os.cpu_count() or 1, 8))
    t0 = time.time()
    child_env = dict(os.environ, WF_CONFIG=str(cfg_path), WF_CHILD="1")
    kw = popen_kwargs(cfg.get("low_priority"))
    keep_awake(True)
    if n <= 1:
        try:
            sys.exit(subprocess.call([sys.executable, str(HERE / "run_waterfall.py")], cwd=str(HERE), env=child_env, **kw))
        finally:
            keep_awake(False)
    procs = []
    for i in range(n):
        env = dict(child_env, WF_SHARD=f"{i}/{n}", WF_NO_EXPORT="1")
        procs.append(subprocess.Popen([sys.executable, str(HERE / "run_waterfall.py")], cwd=str(HERE), env=env, **kw))
    print(f"started {n} shards; logs in {HERE / 'logs'}", flush=True)
    codes = []
    try:
        codes = [p.wait() for p in procs]
    except KeyboardInterrupt:  # shards got the same Ctrl+C; wait for them to save
        codes = [p.wait() for p in procs]
    keep_awake(False)
    bad = [i for i, c in enumerate(codes) if c]
    if bad:
        print(f"WARNING: shards {bad} exited with errors; their leads resume on the next run", flush=True)
    from core.db import DB
    from exports import export_all
    summary = export_all(DB(HERE / "data" / cfg.get("db_file", "waterfall.db")), HERE / "data" / cfg.get("export_dir", "exports"))
    print(f"all shards done in {time.time() - t0:.0f}s\n{summary}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
