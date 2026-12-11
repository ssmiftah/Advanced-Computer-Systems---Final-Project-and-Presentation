#!/usr/bin/env python3
"""Config-driven parameter sweep (architecture.md: Experiment config).

Usage: python scripts/run_sweep.py configs/sweeps/<name>.json [--jobs N] [--limit K]

Spec format (JSON):
{
  "name": "c1_main",
  "traces": ["605.mcf_s-665B", "synthetic:phase_shift", ...],   # misstrace stems or synthetic:<generator>
  "synthetic_args": {"phase_shift": {"phases": 4}},              # optional kwargs per generator
  "system": {...SystemParams overrides...},
  "grid": {"local_ratio": [0.1, 0.25], "mig_fixed_ns": [1000, 5000]},   # cartesian product over SystemParams
  "oat": {"remote_latency_ns": [170, 400]},                       # optional one-at-a-time variations
  "policies": [{"kind": "static"}, {"kind": "breakeven", "hysteresis": 0.5}, ...],
  "trackers": [{"kind": "exact"}],                                # optional, default exact
  "tracker_grid": {"entries": [256, 1024], "counter_bits": [2, 4]}, # optional: adds HW trackers (cartesian)
  "reference": true                                               # optional: add tiersim.policies.REFERENCE_FAMILY
}
A policy entry with "exact_only": true runs only with the exact tracker (reference runs always do).
For every (trace, grid point) an 'ideal' all-local static run is added (is_ideal=1) so results can be
normalized. Output: results/<name>/results.csv + spec.json + env.json.
"""
import argparse
import itertools
import json
import os
import platform
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import tiersim  # noqa: E402
from tiersim import synthetic  # noqa: E402
from tiersim.engine import simulate  # noqa: E402
from tiersim.memory import SystemParams  # noqa: E402
from tiersim.policies import REFERENCE_FAMILY  # noqa: E402
from tiersim.trace import load_champsim_dump  # noqa: E402

_CACHE = {}
_SPEC = None


def load_trace(name: str):
    if name not in _CACHE:
        if name.startswith("synthetic:"):
            # "synthetic:<generator>" (args from synthetic_args) or "synthetic:<generator>:k=v,k=v" (D-028)
            gen, _, inline = name.split(":", 1)[1].partition(":")
            kw = dict((_SPEC.get("synthetic_args") or {}).get(gen, {}))
            for kv in filter(None, inline.split(",")):
                k, v = kv.split("=")
                kw[k] = int(v) if v.lstrip("-").isdigit() else float(v)
            _CACHE[name] = getattr(synthetic, gen)(**kw)
        else:
            _CACHE[name] = load_champsim_dump(ROOT / "results" / "misstraces" / f"{name}.bin", name=name)
    return _CACHE[name]


def _init(spec):
    global _SPEC
    _SPEC = spec


def run_job(job):
    trace_name, sys_over, pol, trk, is_ideal = job
    tr = load_trace(trace_name)
    p = SystemParams(**sys_over)
    try:
        r = simulate(tr, p, pol, trk)
        r["is_ideal"] = int(is_ideal)
        r["error"] = ""
    except Exception as ex:  # keep the sweep going; record the failure
        r = {"trace": trace_name, "is_ideal": int(is_ideal), "error": repr(ex),
             **{f"sys.{k}": v for k, v in p.to_dict().items()}, "pol.policy": pol.get("kind")}
    return r


def expand(spec):
    base = dict(spec.get("system", {}))
    grid = spec.get("grid", {})
    keys = list(grid)
    points = [dict(zip(keys, vals)) for vals in itertools.product(*[grid[k] for k in keys])] or [{}]
    # one-at-a-time sensitivity: vary each parameter alone around the base (applied to every grid point)
    oat = spec.get("oat", {})
    if oat:
        points = [dict(pt) for pt in points] + [
            {**pt, k: v} for pt in points for k, vals in oat.items() for v in vals]
    trackers = list(spec.get("trackers") or [{"kind": "exact"}])
    tg = spec.get("tracker_grid")   # cartesian product of HWTracker parameters
    if tg:
        tk = list(tg)
        trackers += [{"kind": "hw", **dict(zip(tk, vals))} for vals in itertools.product(*[tg[k] for k in tk])]
    pols = list(spec["policies"])
    if spec.get("reference"):
        pols += [{**f, "exact_only": True} for f in REFERENCE_FAMILY]
    jobs = []
    for tr in spec["traces"]:
        for pt in points:
            sys_over = {**base, **pt}
            jobs.append((tr, {**sys_over, "local_ratio": 1.0}, {"kind": "static"}, {"kind": "exact"}, True))
            for pol in pols:
                pol = dict(pol)
                exact_only = pol.pop("exact_only", False)
                for trk in ([{"kind": "exact"}] if exact_only else trackers):
                    jobs.append((tr, sys_over, pol, trk, False))
    # dedupe ideal runs (identical configs)
    seen, out = set(), []
    for j in jobs:
        key = json.dumps(j, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(j)
    return out


def env_info():
    def git(*a):
        try:
            return subprocess.check_output(["git", "-C", str(ROOT), *a], text=True, stderr=subprocess.DEVNULL).strip()
        except Exception:
            return "unknown"
    return {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "tiersim": tiersim.__version__,
            "git_commit": git("rev-parse", "--short", "HEAD"), "git_dirty": bool(git("status", "--porcelain")),
            "python": platform.python_version(), "numpy": np.__version__, "host": platform.node()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--limit", type=int, default=0, help="run only the first K jobs (smoke test)")
    a = ap.parse_args()
    spec = json.loads(Path(a.spec).read_text())
    jobs = expand(spec)
    if a.limit:
        jobs = jobs[:a.limit]
    out_dir = ROOT / "results" / spec["name"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "spec.json").write_text(json.dumps(spec, indent=1))
    (out_dir / "env.json").write_text(json.dumps(env_info(), indent=1))
    print(f"{spec['name']}: {len(jobs)} runs, {a.jobs} workers")
    t0 = time.time()
    # group by trace so each worker reuses its loaded trace
    jobs.sort(key=lambda j: j[0])
    rows = []
    with Pool(a.jobs, initializer=_init, initargs=(spec,)) as pool:
        for i, r in enumerate(pool.imap_unordered(run_job, jobs, chunksize=4), 1):
            rows.append(r)
            if i % 50 == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)}  {time.time() - t0:.0f}s", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "results.csv", index=False)
    n_err = int((df.get("error", pd.Series(dtype="string")).astype("string").fillna("") != "").sum())
    print(f"wrote {out_dir / 'results.csv'} ({len(df)} rows, {n_err} errors) in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
