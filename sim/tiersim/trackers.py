"""Hotness trackers (architecture.md: Tracker).

All trackers expose, after observe_epoch(), arrays indexed by compact page id:
    hotness    float  estimated accesses per epoch (the policy's N-hat rate)
    counts     float  estimated accesses in the epoch just observed
    last_seen  int    last epoch the page was referenced (-1 = never); models
                      PTE accessed bits, which are free in real systems
    last_t     float  last access time (ns) — recency ordering within an epoch

ExactTracker: unbounded exact counts + EWMA (idealized OS/sampling-free signal); optional
              per-epoch count cap (I-018).
CounterTracker: HW counter semantics (saturation, halving) with one counter per page (I-018).
HWTracker:    set-associative table of saturating counters with periodic halving, the hardware
              tracker model of C2 (storage = entries x (counter bits + tag bits)).
"""
from __future__ import annotations

import numpy as np

try:  # numba makes the sequential HW tracker fast; fall back to pure Python.
    from numba import njit
except ImportError:  # pragma: no cover
    def njit(*a, **k):
        def deco(f):
            return f
        return deco if not (a and callable(a[0])) else a[0]


class Tracker:
    reads_only = False   # D-022: the engine feeds only read requests (writebacks not counted)

    def full_describe(self) -> dict:
        d = self.describe()
        if self.reads_only:
            d["reads_only"] = True
        return d

    def reset(self, n_pages: int) -> None:
        self.n = n_pages
        self.hotness = np.zeros(n_pages)
        self.counts = np.zeros(n_pages)
        self.last_seen = np.full(n_pages, -1, dtype=np.int64)
        self.last_t = np.full(n_pages, -np.inf)

    def _recency(self, pids: np.ndarray, t: np.ndarray, epoch: int) -> None:
        if pids.size == 0:
            return
        # last occurrence of each page in this (time-sorted) epoch
        u, first_rev = np.unique(pids[::-1], return_index=True)
        last_idx = pids.size - 1 - first_rev
        self.last_seen[u] = epoch
        self.last_t[u] = t[last_idx]

    def observe_epoch(self, pids: np.ndarray, t: np.ndarray, epoch: int) -> None:
        raise NotImplementedError

    def describe(self) -> dict:
        return {"tracker": type(self).__name__}


class ExactTracker(Tracker):
    """count_cap (optional, I-018): clip each page's per-epoch count before the EWMA, i.e. exact
    counting with only the burst cap of a saturating counter (cap = 2^b - 1).

    sample_period k (optional): host-side sampling (PEBS-like). Only every k-th memory request is
    counted (periodic over the request stream, random initial phase, phase carried across epochs),
    and counts are scaled by k so the estimate stays unbiased. last_seen/last_t stay exact: they
    model PTE accessed bits, which the OS gets without sampling."""

    def __init__(self, alpha: float = 0.5, count_cap: float | None = None, sample_period: int = 1,
                 seed: int = 0):
        self.alpha, self.cap, self.k, self.seed = alpha, count_cap, int(sample_period), seed

    def reset(self, n_pages):
        super().reset(n_pages)
        self._phase = int(np.random.default_rng(self.seed).integers(self.k)) if self.k > 1 else 0

    def observe_epoch(self, pids, t, epoch):
        if self.k > 1:
            sampled = pids[self._phase::self.k]
            self._phase = (self._phase - pids.size) % self.k
            self.counts = self.k * np.bincount(sampled, minlength=self.n).astype(float)
        else:
            self.counts = np.bincount(pids, minlength=self.n).astype(float)
        if self.cap is not None:
            np.minimum(self.counts, self.cap, out=self.counts)
        self.hotness = self.alpha * self.counts + (1 - self.alpha) * self.hotness
        self._recency(pids, t, epoch)

    def describe(self):
        d = {"tracker": "exact", "alpha": self.alpha}
        if self.cap is not None:
            d["count_cap"] = self.cap
        if self.k > 1:
            d["sample_period"] = self.k
            d["seed"] = self.seed
        return d


class CounterTracker(Tracker):
    """HWTracker counter semantics with an unlimited, conflict-free table (one counter per page;
    I-018 ablation). counter_bits=None -> unbounded counter. Halving every aging_epochs epochs and
    the hotness estimate est/(2A) are identical to HWTracker, so HWTracker with no evictions must
    match this exactly (tested); at A = 1 and unbounded it equals ExactTracker(alpha=0.5) up to the
    integer truncation of the halving (|diff| < 0.5, tested)."""

    def __init__(self, counter_bits: int | None = None, aging_epochs: int = 1, truncate: bool = True):
        # truncate=False halves in floating point (c/2 instead of floor(c/2)): isolates the integer
        # truncation of the aging step (I-018); only meaningful with counter_bits=None.
        assert truncate or counter_bits is None
        self.bits, self.aging, self.truncate = counter_bits, aging_epochs, truncate
        self.cmax = None if counter_bits is None else (1 << counter_bits) - 1

    def reset(self, n_pages):
        super().reset(n_pages)
        self.cnts = np.zeros(n_pages, dtype=np.int64 if self.truncate else float)

    def observe_epoch(self, pids, t, epoch):
        self.cnts += np.bincount(pids, minlength=self.n)
        if self.cmax is not None:  # increments saturate one by one == clip of the epoch total
            np.minimum(self.cnts, self.cmax, out=self.cnts)
        est = self.cnts.astype(float)
        self.hotness = est / (2.0 * self.aging)
        self.counts = est
        self._recency(pids, t, epoch)
        if (epoch + 1) % self.aging == 0:
            if self.truncate:
                self.cnts >>= 1
            else:
                self.cnts *= 0.5

    def describe(self):
        d = {"tracker": "counter", "counter_bits": self.bits, "aging_epochs": self.aging}
        if not self.truncate:
            d["truncate"] = False
        return d


@njit(cache=True)
def _hw_observe(pids, tags, cnts, valid, n_sets, ways, cmax):
    for i in range(pids.size):
        p = pids[i]
        s = (p * 0x9E3779B1) % n_sets  # multiplicative hash
        base = s * ways
        hit = -1
        for w in range(ways):
            if valid[base + w] and tags[base + w] == p:
                hit = w
                break
        if hit >= 0:
            if cnts[base + hit] < cmax:
                cnts[base + hit] += 1
            continue
        victim = -1
        for w in range(ways):
            if not valid[base + w]:
                victim = w
                break
        if victim < 0:  # replace the least-count way (lowest index on ties)
            victim = 0
            for w in range(1, ways):
                if cnts[base + w] < cnts[base + victim]:
                    victim = w
        valid[base + victim] = True
        tags[base + victim] = p
        cnts[base + victim] = 1


class HWTracker(Tracker):
    """entries = sets * ways; counter_bits-wide saturating counters; all counters
    halved every `aging_epochs` epochs (shift right by one)."""

    def __init__(self, entries: int = 1024, ways: int = 8, counter_bits: int = 4, aging_epochs: int = 1):
        assert entries % ways == 0
        self.entries, self.ways, self.bits, self.aging = entries, ways, counter_bits, aging_epochs
        self.sets = entries // ways
        self.cmax = (1 << counter_bits) - 1

    def reset(self, n_pages):
        super().reset(n_pages)
        self.tags = np.zeros(self.entries, dtype=np.int64)
        self.cnts = np.zeros(self.entries, dtype=np.int64)
        self.valid = np.zeros(self.entries, dtype=np.bool_)

    def observe_epoch(self, pids, t, epoch):
        _hw_observe(pids.astype(np.int64), self.tags, self.cnts, self.valid, self.sets, self.ways, self.cmax)
        est = np.zeros(self.n)
        v = self.valid
        est[self.tags[v]] = self.cnts[v]
        # steady state with halving every A epochs: counter ~ 2*A*rate (before saturation)
        self.hotness = est / (2.0 * self.aging)
        self.counts = est
        self._recency(pids, t, epoch)
        if (epoch + 1) % self.aging == 0:
            self.cnts >>= 1

    def describe(self):
        return {"tracker": "hw", "entries": self.entries, "ways": self.ways,
                "counter_bits": self.bits, "aging_epochs": self.aging,
                "storage_bits": self.entries * (self.bits + 1 + 36)}  # cnt + valid + ~36b page tag


def make_tracker(spec: dict | None) -> Tracker:
    spec = dict(spec or {"kind": "exact"})
    kind = spec.pop("kind", "exact")
    reads_only = bool(spec.pop("reads_only", False))
    if kind == "exact":
        tr = ExactTracker(**spec)
    elif kind == "hw":
        tr = HWTracker(**spec)
    elif kind == "counter":
        tr = CounterTracker(**spec)
    else:
        raise ValueError(f"unknown tracker {kind}")
    tr.reads_only = reads_only
    return tr
