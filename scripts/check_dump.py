#!/usr/bin/env python3
"""Validate the DRAM request dumps (ChampSim patch 0001) against ChampSim's own statistics.

Usage: python scripts/check_dump.py [results/misstraces]      -> results/tables/dump_validation.csv

Per trace (every <name>.bin that has a <name>.stats.json):
  reads / writes   records with is_write = 0 / 1, compared with ChampSim's ROI counters
                   RQ_ROW_BUFFER_{HIT,MISS} / WQ_ROW_BUFFER_{HIT,MISS}.
                   The dump records a request when the memory controller ACCEPTS it; ChampSim counts it when the
                   DRAM channel SERVICES it. Between the two, a read can be answered from the write queue or merged
                   with an identical queued read, a write can be merged with an identical queued write, and requests
                   can still be queued when the ROI ends. So dumped >= counted must hold for both types, and the
                   difference is the merged/forwarded/in-flight requests (expected small).
  monotone         timestamps non-decreasing (the dump is written in simulation order).
  span_ratio       (last - first timestamp) / ROI duration (cycles / core frequency); expected close to 1.
  format           cpu field 0 (single core; with bit 0 = is_write this fills the 6 low bits of the line address),
                   record count = sidecar "records".
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def check(binf: Path) -> dict:
    st = json.loads(binf.with_suffix(".stats.json").read_text())[0]["roi"]
    dram = st["DRAM"][0] if isinstance(st["DRAM"], list) else st["DRAM"]
    rq = dram["RQ ROW_BUFFER_HIT"] + dram["RQ ROW_BUFFER_MISS"]
    wq = dram["WQ ROW_BUFFER_HIT"] + dram["WQ ROW_BUFFER_MISS"]
    side = json.loads(Path(str(binf) + ".json").read_text())
    rec = np.fromfile(binf, dtype="<u8").reshape(-1, 2)
    t, w = rec[:, 0], rec[:, 1]
    is_w = (w & 1).astype(bool)
    cpu = (w >> 1) & 0x1F
    roi_ps = st["cores"][0]["cycles"] / (side["freq_mhz"] * 1e6) * 1e12
    reads, writes = int((~is_w).sum()), int(is_w.sum())
    return dict(
        trace=binf.stem, records=len(rec), sidecar_records=side["records"],
        reads_dumped=reads, reads_counted=rq, reads_diff=reads - rq, reads_diff_ppm=1e6 * (reads - rq) / max(rq, 1),
        writes_dumped=writes, writes_counted=wq, writes_diff=writes - wq, writes_diff_ppm=1e6 * (writes - wq) / max(wq, 1),
        monotone=bool(np.all(np.diff(t.astype(np.int64)) >= 0)),
        span_ratio=float((int(t[-1]) - int(t[0])) / roi_ps),
        cpu_zero=bool(np.all(cpu == 0)),
    )


def main(argv):
    d = Path(argv[0]) if argv else ROOT / "results" / "misstraces"
    rows = [check(b) for b in sorted(d.glob("*.bin")) if b.with_suffix(".stats.json").exists()]
    df = pd.DataFrame(rows)
    df["ok"] = ((df["records"] == df["sidecar_records"]) & (df["reads_diff"] >= 0) & (df["writes_diff"] >= 0)
                & df["monotone"] & df["cpu_zero"])
    out = ROOT / "results" / "tables" / "dump_validation.csv"
    df.to_csv(out, index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(df[["trace", "records", "reads_diff", "reads_diff_ppm", "writes_diff", "writes_diff_ppm",
                  "monotone", "span_ratio", "cpu_zero", "ok"]].round(3).to_string(index=False))
    print(f"\n{int(df['ok'].sum())}/{len(df)} traces pass  -> {out.relative_to(ROOT)}")
    return 0 if df["ok"].all() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
