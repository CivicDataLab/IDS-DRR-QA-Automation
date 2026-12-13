"""Staged load ramp against one target, reports p50/p95/p99, RPS, error rate per step.

Usage: python scripts/stress_ramp.py [--steps 1,5,10,25,50] [--secs 60] [--out report.json]
Env: TEST_URL, HOME_URL_USERNAME/HOME_URL_PASSWORD (basic auth), IDS_DRR_BACKEND_GRAPHQL_URL.
Stops at the first step whose error rate > 5% or p95 > 5s (the capacity limit).
Never run during a CI regression: both results become meaningless.
"""
import argparse, itertools, json, os, statistics, threading, time
import requests

BASE = os.environ["TEST_URL"].rstrip("/")
GQL = os.environ.get("IDS_DRR_BACKEND_GRAPHQL_URL", "https://hp.drr.backend.open-contracting.in/graphql")
AUTH = (os.environ["HOME_URL_USERNAME"], os.environ["HOME_URL_PASSWORD"]) if os.environ.get("HOME_URL_USERNAME") else None
PAGES = ["/en", "/en/assam", "/en/datasets", "/en/glossary", "/en/about-us"]
GQL_BODY = {"query": "{getStates{name}}"}


def one(i):
    t0 = time.monotonic()
    try:
        if i % 3 == 2:
            r = requests.post(GQL, json=GQL_BODY, timeout=20)
            ok = r.status_code < 500 and "errors" not in r.json()
        else:
            r = requests.get(BASE + PAGES[i % len(PAGES)], auth=AUTH, timeout=20)
            ok = r.status_code < 500
    except Exception:
        ok = False
    return ok, (time.monotonic() - t0) * 1000


def step(users, secs):
    lat, errs, counter, stop = [], [0], itertools.count(), time.monotonic() + secs
    lock = threading.Lock()

    def worker():
        while time.monotonic() < stop:
            ok, ms = one(next(counter))
            with lock:
                lat.append(ms)
                errs[0] += not ok
            time.sleep(0.5)  # think time

    ts = [threading.Thread(target=worker) for _ in range(users)]
    [t.start() for t in ts]; [t.join() for t in ts]
    lat.sort(); n = len(lat)
    q = lambda p: lat[min(n - 1, int(n * p))]
    return {"users": users, "requests": n, "rps": round(n / secs, 2), "p50_ms": round(q(.5)), "p95_ms": round(q(.95)),
            "p99_ms": round(q(.99)), "max_ms": round(lat[-1]), "mean_ms": round(statistics.mean(lat)), "error_rate": round(errs[0] / n, 4)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", default="1,5,10,25,50"); ap.add_argument("--secs", type=int, default=60); ap.add_argument("--out", default="stress_report.json")
    a = ap.parse_args(); rows = []
    for u in map(int, a.steps.split(",")):
        r = step(u, a.secs); rows.append(r); print(r, flush=True)
        if r["error_rate"] > 0.05 or r["p95_ms"] > 5000:
            r["limit_reached"] = True; break
    json.dump(rows, open(a.out, "w"), indent=2)
