"""MissRecord streams (architecture.md: MissRecord / TraceSource).

A MissTrace holds the memory-request stream seen below the LLC, as produced by
a baseline run (ChampSim with its default DRAM, or a synthetic generator).

Fields (numpy arrays, equal length n, sorted by time):
    t_ns      float64  request issue time in the baseline run
    addr      uint64   byte address (line-aligned)
    is_write  bool
    core      uint8    core / tenant id (kept for multi-tenant extensions)
Scalars:
    base_latency_ns  average memory latency observed in the baseline run; the
                     engine uses it to stretch/shrink time when tier latency
                     differs (MLP-limited feedback, see engine.py).
    duration_ns      baseline duration covered by the trace
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

LINE_BYTES = 64

# ChampSim dump format (patches/0001-dram-request-dump.patch):
# little-endian records of two uint64: [time_ps, word], ROI only (warmup excluded)
#   word = line_addr_bytes | (cpu << 1) | is_write   (low 6 bits free since line-aligned)
# plus a JSON sidecar "<file>.json" written by scripts/make_sidecar.py
_DUMP_DTYPE = np.dtype([("time_ps", "<u8"), ("word", "<u8")])


@dataclass
class MissTrace:
    name: str
    t_ns: np.ndarray
    addr: np.ndarray
    is_write: np.ndarray
    core: np.ndarray
    base_latency_ns: float
    duration_ns: float
    meta: dict = field(default_factory=dict)

    def __post_init__(self):
        n = len(self.t_ns)
        assert len(self.addr) == n and len(self.is_write) == n and len(self.core) == n
        if n and np.any(np.diff(self.t_ns) < 0):
            order = np.argsort(self.t_ns, kind="stable")
            self.t_ns, self.addr = self.t_ns[order], self.addr[order]
            self.is_write, self.core = self.is_write[order], self.core[order]
        if n:
            self.t_ns = self.t_ns - self.t_ns[0]
            self.duration_ns = max(self.duration_ns, float(self.t_ns[-1]) + 1.0)

    def __len__(self) -> int:
        return len(self.t_ns)

    def footprint_pages(self, page_bytes: int) -> int:
        return int(np.unique(self.addr // np.uint64(page_bytes)).size)

    def summary(self, page_bytes: int = 4096) -> dict:
        return {
            "name": self.name,
            "requests": len(self),
            "write_frac": float(self.is_write.mean()) if len(self) else 0.0,
            "duration_ms": self.duration_ns / 1e6,
            "footprint_MiB": self.footprint_pages(page_bytes) * page_bytes / 2**20,
            "req_per_us": len(self) / (self.duration_ns / 1e3) if self.duration_ns else 0.0,
            "base_latency_ns": self.base_latency_ns,
        }


def load_champsim_dump(path: str | Path, name: str | None = None) -> MissTrace:
    """Load a DRAM-request dump written by the patched ChampSim."""
    path = Path(path)
    meta = json.loads(Path(str(path) + ".json").read_text())
    rec = np.fromfile(path, dtype=_DUMP_DTYPE)
    ns_per_cycle = 1e3 / meta["freq_mhz"]
    word = rec["word"]
    return MissTrace(
        name=name or meta.get("trace", path.stem),
        t_ns=rec["time_ps"].astype(np.float64) / 1e3,
        addr=word & ~np.uint64(LINE_BYTES - 1),
        is_write=(word & np.uint64(1)).astype(bool),
        core=((word >> np.uint64(1)) & np.uint64(0x1F)).astype(np.uint8),
        base_latency_ns=float(meta["base_latency_ns"]),
        duration_ns=float(meta.get("sim_cycles", 0)) * ns_per_cycle,
        meta=meta,
    )
