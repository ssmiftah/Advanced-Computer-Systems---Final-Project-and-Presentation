#!/usr/bin/env python3
"""Write the JSON sidecar for a ChampSim DRAM-request dump.

Usage: make_sidecar.py <dump.bin> <champsim_stats.json> <trace_name> <freq_mhz> <extra_latency_ps> <champsim_commit>
The sidecar records everything needed to interpret the dump (see sim/tiersim/trace.py).
"""
import hashlib
import json
import sys
from pathlib import Path

dump, stats_path, trace, freq_mhz, extra_ps, commit = sys.argv[1:7]
freq_mhz = float(freq_mhz)
stats = json.loads(Path(stats_path).read_text())
run = stats[0] if isinstance(stats, list) else stats
roi = run["roi"]
core = roi["cores"][0]
llc_lat_cycles = float(roi["LLC"]["miss latency"])
repo = Path(__file__).resolve().parents[1]
patches = sorted((repo / "patches").glob("*.patch"))
patch_hash = hashlib.sha256(b"".join(p.read_bytes() for p in patches)).hexdigest()[:16]

side = {
    "format": "time_ps:u64, word:u64 (line_addr | cpu<<1 | is_write)",
    "trace": trace,
    "freq_mhz": freq_mhz,
    "instructions": core["instructions"],
    "sim_cycles": core["cycles"],
    "ipc": core["instructions"] / core["cycles"],
    "llc_miss_latency_cycles": llc_lat_cycles,
    "base_latency_ns": llc_lat_cycles * 1e3 / freq_mhz,
    "extra_latency_ps": int(extra_ps),
    "records": Path(dump).stat().st_size // 16,
    "champsim_commit": commit,
    "patches_sha256_16": patch_hash,
}
Path(dump + ".json").write_text(json.dumps(side, indent=1))
print(json.dumps(side))
