"""Synthetic MissTrace generators (controlled stress tests; architecture.md TraceSource).

All generators take a target request rate (requests per microsecond) so that
bandwidth pressure is controllable, and a seed for reproducibility.
"""
from __future__ import annotations

import numpy as np

from .trace import LINE_BYTES, MissTrace

PAGE = 4096
LINES_PER_PAGE = PAGE // LINE_BYTES


def _times(n: int, rate_per_us: float, rng: np.random.Generator) -> np.ndarray:
    # Poisson arrivals
    return np.cumsum(rng.exponential(1e3 / rate_per_us, size=n))


def _addrs(pages: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    lines = rng.integers(0, LINES_PER_PAGE, size=pages.size, dtype=np.uint64)
    return pages.astype(np.uint64) * np.uint64(PAGE) + lines * np.uint64(LINE_BYTES)


def _zipf_ranks(n: int, n_pages: int, s: float, rng: np.random.Generator) -> np.ndarray:
    w = 1.0 / np.arange(1, n_pages + 1) ** s
    return rng.choice(n_pages, size=n, p=w / w.sum())


def _make(name, t, pages, rng, write_frac, base_latency_ns, meta):
    n = pages.size
    return MissTrace(
        name=name, t_ns=t, addr=_addrs(pages, rng),
        is_write=rng.random(n) < write_frac,
        core=np.zeros(n, dtype=np.uint8),
        base_latency_ns=base_latency_ns, duration_ns=float(t[-1]) if n else 0.0, meta=meta,
    )


def zipf_stable(n=2_000_000, n_pages=50_000, s=1.0, rate_per_us=20.0, write_frac=0.25,
                base_latency_ns=110.0, seed=0) -> MissTrace:
    """Stable skewed locality: fixed hot set (page id permuted so hot pages are scattered)."""
    rng = np.random.default_rng(seed)
    perm = rng.permutation(n_pages)
    pages = perm[_zipf_ranks(n, n_pages, s, rng)]
    return _make(f"zipf_s{s}", _times(n, rate_per_us, rng), pages, rng, write_frac,
                 base_latency_ns, dict(kind="zipf", s=s, n_pages=n_pages))


def phase_shift(n=2_000_000, n_pages=50_000, s=1.0, phases=4, rate_per_us=20.0,
                write_frac=0.25, base_latency_ns=110.0, seed=0) -> MissTrace:
    """Zipf locality whose hot set is re-drawn at each phase boundary."""
    rng = np.random.default_rng(seed)
    ranks = _zipf_ranks(n, n_pages, s, rng)
    pages = np.empty(n, dtype=np.int64)
    edges = np.linspace(0, n, phases + 1).astype(int)
    for a, b in zip(edges[:-1], edges[1:]):
        pages[a:b] = rng.permutation(n_pages)[ranks[a:b]]
    return _make(f"phase{phases}_s{s}", _times(n, rate_per_us, rng), pages, rng, write_frac,
                 base_latency_ns, dict(kind="phase", s=s, phases=phases, n_pages=n_pages))


def scan(n=2_000_000, n_pages=50_000, rate_per_us=20.0, write_frac=0.1,
         base_latency_ns=110.0, seed=0) -> MissTrace:
    """Repeated sequential sweep: every page touched equally, little reuse per epoch
    (expected regime where migration hurts)."""
    rng = np.random.default_rng(seed)
    lines = np.arange(n) % (n_pages * LINES_PER_PAGE)
    pages = lines // LINES_PER_PAGE
    t = _times(n, rate_per_us, rng)
    addr = lines.astype(np.uint64) * np.uint64(LINE_BYTES)
    return MissTrace(name="scan", t_ns=t, addr=addr, is_write=rng.random(n) < write_frac,
                     core=np.zeros(n, dtype=np.uint8), base_latency_ns=base_latency_ns,
                     duration_ns=float(t[-1]), meta=dict(kind="scan", n_pages=n_pages))


def hotset_shift(n_pages=10_000, hot_frac=0.1, hot_access=0.9, shifts=0, epochs=100, rate_per_us=10.0,
                 write_frac=0.25, init_touch=True, base_latency_ns=110.0, seed=0, epoch_us=1000.0) -> MissTrace:
    """GUPS/HeMem-style hot set (D-028): `hot_access` of the requests go uniformly to a hot set of
    hot_frac * n_pages pages, the rest uniformly to all pages. The hot set is re-drawn `shifts` times at
    equal intervals. The trace lasts about `epochs` epochs of `epoch_us`. init_touch: one sequential pass
    over the table first (as GUPS initializes its table), so first-touch placement is address order,
    unrelated to which pages become hot."""
    rng = np.random.default_rng(seed)
    n = int(rate_per_us * epochs * epoch_us)
    n_hot = max(1, int(round(hot_frac * n_pages)))
    pages = rng.integers(0, n_pages, size=n)
    is_hot = rng.random(n) < hot_access
    edges = np.linspace(0, n, shifts + 2).astype(int)
    for a, b in zip(edges[:-1], edges[1:]):
        hot = rng.choice(n_pages, size=n_hot, replace=False)
        m = is_hot[a:b]
        pages[a:b][m] = hot[rng.integers(0, n_hot, size=int(m.sum()))]
    if init_touch:
        pages = np.concatenate([np.arange(n_pages), pages])
    w = rng.random(pages.size) < write_frac
    if init_touch:
        w[:n_pages] = True
    t = _times(pages.size, rate_per_us, rng)
    name = f"hotset_h{hot_frac:g}_s{shifts}_e{epochs}"
    return MissTrace(name=name, t_ns=t, addr=_addrs(pages, rng), is_write=w,
                     core=np.zeros(pages.size, dtype=np.uint8), base_latency_ns=base_latency_ns,
                     duration_ns=float(t[-1]),
                     meta=dict(kind="hotset", hot_frac=hot_frac, hot_access=hot_access, shifts=shifts,
                               epochs=epochs, n_pages=n_pages))
