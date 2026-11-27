"""How much RAM, CPU and disk SlowUnfollow really uses, measured on this PC.

    python tests/measure_footprint.py                 app in the tray + engine between actions
    python tests/measure_footprint.py --chrome        also the cleanup's Chrome on instagram.com
                                                      (signed out, a throwaway profile: no account is touched)
    python tests/measure_footprint.py --seconds 120

Real processes, launched like the app launches them, on a demo account the size of a big real one
(3,700 followers, 1,225 following, a 4,000-action cleanup queue) in a temporary data folder.
Prints a Markdown table (docs/PERFORMANCE.md is made from it). tests/test_resources.py runs it
with budgets when SLOWUNFOLLOW_RESOURCE_LIVE=1.
"""

from __future__ import annotations

import argparse
import os
import random
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import psutil  # noqa: E402


def tree(p):
    try:
        return [p] + p.children(recursive=True)
    except psutil.Error:
        return [p]


def sample(get_procs, seconds, step=1.0):
    """Sum over a process tree: average CPU % of one core, average and peak working set (MB),
    peak private bytes (MB), bytes written to disk."""
    cpu0, io0, procs0 = {}, {}, get_procs()
    for p in procs0:
        try:
            cpu0[p.pid] = sum(p.cpu_times()[:2])
            io0[p.pid] = p.io_counters().write_bytes
        except psutil.Error:
            pass
    t0 = time.perf_counter()
    rss, peak_rss, peak_priv, n = 0.0, 0.0, 0.0, 0
    while time.perf_counter() - t0 < seconds:
        time.sleep(step)
        r = priv = 0
        for p in get_procs():
            try:
                m = p.memory_info()
                r += m.rss
                priv += getattr(m, "private", m.rss)
            except psutil.Error:
                pass
        rss += r
        n += 1
        peak_rss, peak_priv = max(peak_rss, r), max(peak_priv, priv)
    wall = time.perf_counter() - t0
    cpu = wbytes = 0.0
    for p in get_procs():
        try:
            cpu += sum(p.cpu_times()[:2]) - cpu0.get(p.pid, 0)
            wbytes += p.io_counters().write_bytes - io0.get(p.pid, 0)
        except psutil.Error:
            pass
    mb = 1024 * 1024
    return {"cpu_pct": 100 * cpu / wall, "rss_mb": rss / max(n, 1) / mb, "peak_rss_mb": peak_rss / mb,
            "peak_private_mb": peak_priv / mb, "disk_write_kb_s": wbytes / wall / 1024, "seconds": wall,
            "processes": len(get_procs())}


def demo_home():
    """A temporary data folder with a big demo account; the app won't start the engine on its own."""
    home = tempfile.mkdtemp(prefix="slowunfollow-footprint-")
    os.environ["SLOWUNFOLLOW_HOME"] = home
    from slowunfollow import config, engine, rules, store
    from slowunfollow.app import preview
    snap = preview.demo_snapshot(random.Random(5), n_followers=3700, n_following=1225, n_mutual=376)
    store.save_snapshot(snap)
    acc = snap.owner
    cfg = config.load(acc)
    cfg["notify"]["windows"] = False
    cfg["accepted_risk"] = False                   # so the app doesn't start a cleanup by itself
    config.save(acc, cfg)
    engine.write_queue(acc, rules.build_plan(snap, {"preset": "keep-mutuals"}).actions, snap.mutuals, snap.taken_at)
    return home, acc


def launch(args, home, extra_env=None):
    env = dict(os.environ, SLOWUNFOLLOW_HOME=home, PYTHONPATH=ROOT)
    env.update(extra_env or {})
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    exe = exe if os.path.exists(exe) else sys.executable
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return psutil.Popen([exe, "-m", "slowunfollow", *args], cwd=ROOT, env=env, creationflags=flags,
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def measure_app(home, acc, seconds, settle=75):
    """The app hidden in the tray (as after "Start with Windows" or closing the window), after it
    has settled: a minute after starting hidden it gives its start-up memory back to Windows."""
    p = launch(["--account", acc, "app", "--hidden"], home)
    try:
        time.sleep(settle)
        if p.poll() is not None:
            raise RuntimeError("the app exited (is another SlowUnfollow window open?)")
        return sample(lambda: tree(p), seconds)
    finally:
        for q in tree(p):
            try:
                q.kill()
            except psutil.Error:
                pass
        try:
            p.wait(15)
        except psutil.Error:
            pass


def measure_engine_idle(home, acc, seconds, settle=8):
    """The engine between actions with no browser open (paused, so it never contacts Instagram)."""
    from slowunfollow import store
    open(store.file_in(acc, "PAUSE"), "w").close()
    p = launch(["--account", acc, "run"], home)
    try:
        time.sleep(settle)
        if p.poll() is not None:
            raise RuntimeError("the engine exited (is another engine running on this PC?)")
        return sample(lambda: tree(p), seconds)
    finally:
        open(store.file_in(acc, "STOP"), "w").close()
        try:
            p.wait(70)
        except psutil.TimeoutExpired:
            p.kill()


def measure_chrome(acc, seconds):
    """The cleanup's hidden Chrome with instagram.com loaded, signed out, in a throwaway profile.
    Peak while loading, then idle. Read-only: no account is used, nothing is clicked."""
    from slowunfollow import config
    from slowunfollow.browser import Instagram
    ig = Instagram(acc, config.load(acc), hidden=True)
    ig.start()                                     # warm-up visit: real use has a profile that was used before
    ig.d.get("https://www.instagram.com/")
    time.sleep(8)
    ig.quit()
    t0 = time.perf_counter()
    ig.start()
    root = psutil.Process(ig.d.service.process.pid)
    try:
        load = {}
        import threading
        done = threading.Event()

        def go():
            ig.d.get("https://www.instagram.com/")
            done.set()
        th = threading.Thread(target=go)
        th.start()
        load = sample(lambda: tree(root), 6)
        th.join(60)
        start_s = time.perf_counter() - t0
        time.sleep(3)
        idle = sample(lambda: tree(root), seconds)
        idle["peak_rss_mb"] = max(idle["peak_rss_mb"], load["peak_rss_mb"])
        idle["load_cpu_pct"] = load["cpu_pct"]
        idle["start_and_load_s"] = start_s
        ig.park()                                  # what the engine does between actions
        time.sleep(3)
        parked = sample(lambda: tree(root), seconds)
        return idle, parked
    finally:
        ig.quit()
        time.sleep(2)
        size = 0
        for dirpath, _, files in os.walk(ig.profile_dir):
            for f in files:
                try:
                    size += os.path.getsize(os.path.join(dirpath, f))
                except OSError:
                    pass
        print(f"Chrome profile folder after two visits: {size / 2**20:.0f} MB")


def table(rows):
    out = ["| Part | RAM (average) | RAM (peak) | CPU (of one core) | Disk writes | Processes |",
           "|---|---|---|---|---|---|"]
    for name, r in rows:
        out.append(f"| {name} | {r['rss_mb']:.0f} MB | {r['peak_rss_mb']:.0f} MB | {r['cpu_pct']:.2f} % | "
                   f"{r['disk_write_kb_s']:.1f} KB/s | {r['processes']} |")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--chrome", action="store_true", help="also measure Chrome on instagram.com (signed out)")
    a = ap.parse_args(argv)
    home, acc = demo_home()
    vm = psutil.virtual_memory()
    print(f"PC: {vm.total / 2**30:.1f} GB RAM, {psutil.cpu_count()} logical CPUs; {a.seconds} s per measurement\n")
    try:
        rows = [("App, hidden in the tray", measure_app(home, acc, a.seconds)),
                ("Engine, between actions", measure_engine_idle(home, acc, a.seconds))]
        if a.chrome:
            c, parked = measure_chrome(acc, a.seconds)
            rows.append(("Chrome, instagram.com open", c))
            rows.append(("Chrome, parked between actions", parked))
            print(f"Chrome: started and loaded instagram.com in {c['start_and_load_s']:.1f} s, "
                  f"{c['load_cpu_pct']:.0f} % of one core while loading\n")
    finally:
        time.sleep(2)                                  # let Chrome release its profile files
        import shutil
        shutil.rmtree(home, ignore_errors=True)
    print(table(rows))
    return rows


if __name__ == "__main__":
    main()
