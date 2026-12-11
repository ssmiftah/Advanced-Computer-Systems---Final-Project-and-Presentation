#!/usr/bin/env python3
"""Sanity sweep: all policies on synthetic workloads. Prints a table (no files written).
Usage: python scripts/sanity_synthetic.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim"))
import pandas as pd

from tiersim import synthetic
from tiersim.engine import simulate
from tiersim.memory import SystemParams

POLICIES = [{"kind": "static"}, {"kind": "count", "threshold": 2}, {"kind": "recency"},
            {"kind": "breakeven"}, {"kind": "breakeven", "hysteresis": 0.5},
            {"kind": "bw_throttled"}, {"kind": "recency", "max_moves": 200},
            {"kind": "oracle"}, {"kind": "oracle", "reactive": False}]
traces = [synthetic.zipf_stable(rate_per_us=20), synthetic.phase_shift(rate_per_us=20, phases=4),
          synthetic.scan(rate_per_us=20)]
p = SystemParams(local_ratio=0.25)
rows = []
for tr in traces:
    ideal = simulate(tr, SystemParams(local_ratio=1.0), {"kind": "static"})["runtime_ns"]
    for pol in POLICIES:
        r = simulate(tr, p, pol)
        label = pol["kind"] + "".join(f"_{k}{v}" for k, v in pol.items() if k != "kind")
        rows.append(dict(trace=tr.name, policy=label,
                         slowdown=r["runtime_ns"] / ideal, local=r["local_frac"], migr=r["migrations"],
                         pingpong=r["pingpong"], p99=r["lat_p99_ns"], wall=r["wall_s"]))
pd.set_option("display.width", 160)
print(pd.DataFrame(rows).round(3).to_string(index=False))
