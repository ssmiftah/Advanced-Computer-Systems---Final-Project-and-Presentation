"""Migration policies (architecture.md: Policy).

A policy is called once per epoch with an EpochContext and returns
(promote_pids, demote_pids). The engine enforces capacity and counts costs.
All policies here are *baselines modeled on prior work* (docs/objectives.md);
none is claimed as novel.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

EMPTY = np.empty(0, dtype=np.int64)


@dataclass
class EpochContext:
    epoch: int
    in_local: np.ndarray            # bool [P]
    capacity: int                   # local capacity in pages
    tracker: object                 # Tracker (hotness, counts, last_seen, last_t)
    delta_l_unloaded: float         # L_remote0 - L_local0 (ns)
    delta_l_loaded: float           # avg loaded remote - local latency last epoch (ns)
    mig_cost_ns: float              # C_migration (unloaded)
    page_bytes: int
    remote_spare_bytes: float       # unused CXL bandwidth last epoch (bytes)
    future_counts: Callable[[int], np.ndarray] = field(repr=False, default=None)  # oracle only
    epoch_counts: Callable[[], np.ndarray] = field(repr=False, default=None)  # offline plan: [P, E]
    demote_cost_ns: float = 0.0     # cost of one demotion (copy time if async, C_mig if blocking)
    epoch_reads: Callable[[], np.ndarray] = field(repr=False, default=None)  # reads per page, epoch just observed
    remote_stall: Callable[[], tuple] = field(repr=False, default=None)     # (stall added by remote, remote reads*dL)


def plan_moves(cand: np.ndarray, cand_score: np.ndarray, vict: np.ndarray, vict_score: np.ndarray,
               free: int, max_moves: float, promote_min: float, swap_margin: float):
    """Greedy promotion into free slots, then swaps while gain exceeds margin.

    cand/vict: remote candidates / local victims with scores (higher = hotter).
    promote_min: minimum candidate score to promote at all.
    swap_margin: required cand_score - vict_score for a swap (2 migrations).
    max_moves: budget in page migrations this epoch.
    """
    keep = cand_score > promote_min
    cand, cand_score = cand[keep], cand_score[keep]
    if cand.size == 0 or max_moves <= 0:
        return EMPTY, EMPTY
    o = np.argsort(-cand_score, kind="stable")
    cand, cand_score = cand[o], cand_score[o]
    k_free = int(min(free, cand.size, max_moves))
    promote = [cand[:k_free]]
    rest, rest_score = cand[k_free:], cand_score[k_free:]
    left = max_moves - k_free
    budget_swaps = rest.size if np.isinf(left) else int(left // 2)
    demote = EMPTY
    if rest.size and vict.size and budget_swaps > 0:
        ov = np.argsort(vict_score, kind="stable")
        vict, vict_score = vict[ov], vict_score[ov]
        m = min(rest.size, vict.size, budget_swaps)
        ok = (rest_score[:m] - vict_score[:m]) > swap_margin   # non-increasing gain
        j = m if ok.all() else int(np.argmin(ok))
        promote.append(rest[:j])
        demote = vict[:j]
    return np.concatenate(promote), demote


class Policy:
    name = "base"
    needs_future = False

    def decide(self, ctx: EpochContext):
        raise NotImplementedError

    def describe(self) -> dict:
        return {"policy": self.name}

    @staticmethod
    def _split(ctx):
        accessed = ctx.tracker.last_seen == ctx.epoch
        cand = np.flatnonzero(accessed & ~ctx.in_local)
        vict = np.flatnonzero(ctx.in_local)
        free = ctx.capacity - vict.size
        return cand, vict, free


class Static(Policy):
    """No migration after first-touch placement (Pond-like static placement)."""
    name = "static"

    def decide(self, ctx):
        return EMPTY, EMPTY


class AccessCount(Policy):
    """Promote remote pages with >= threshold accesses this epoch; swap with colder
    local pages (AutoNUMA/TPP-like frequency signal)."""
    name = "count"

    def __init__(self, threshold: float = 2, max_moves: float = np.inf):
        self.threshold, self.max_moves = threshold, max_moves

    def decide(self, ctx):
        cand, vict, free = self._split(ctx)
        tr = ctx.tracker
        # victims: this-epoch counts, ties broken by recency
        vscore = tr.counts[vict] + 1e-3 * (tr.last_seen[vict] + 1) / (ctx.epoch + 2)
        return plan_moves(cand, tr.counts[cand], vict, vscore, free, self.max_moves,
                          promote_min=self.threshold - 1e-9, swap_margin=0.0)

    def describe(self):
        return {"policy": self.name, "threshold": self.threshold, "max_moves": self.max_moves}


class Recency(Policy):
    """CLOCK/LRU at epoch granularity: any page referenced this epoch is promoted,
    evicting the least-recently-referenced local pages."""
    name = "recency"

    def __init__(self, max_moves: float = np.inf):
        self.max_moves = max_moves

    def decide(self, ctx):
        cand, vict, free = self._split(ctx)
        tr = ctx.tracker
        return plan_moves(cand, tr.last_t[cand], vict, tr.last_t[vict], free, self.max_moves,
                          promote_min=-np.inf, swap_margin=0.0)

    def describe(self):
        return {"policy": self.name, "max_moves": self.max_moves}


class BreakEven(Policy):
    """Lecture rule: migrate iff N-hat * dL > C_mig, with hysteresis h.

    N-hat = tracker hotness (accesses/epoch) * horizon (epochs the page is expected
    to stay hot). Promote into a free slot iff B(c) > (1+h)*C; swap iff
    B(c) - B(v) > (1+h)*2C (the swap costs two migrations). h = 0 is the pure rule.
    loaded=True uses last epoch's loaded latency gap instead of the unloaded one.

    Low-rate dead zone (F-020 follow-up): the rate estimate r is transformed before use, for
    candidates and victims alike. rate_offset d: r -> max(r - d, 0) (soft; mimics the integer
    truncation of a halving counter). rate_floor r0: r -> 0 if r < r0 (hard). Defaults leave r as is.
    """
    name = "breakeven"

    def __init__(self, hysteresis: float = 0.0, horizon: float = 4.0, loaded: bool = False,
                 max_moves: float = np.inf, rate_offset: float = 0.0, rate_floor: float = 0.0):
        self.h, self.horizon, self.loaded, self.max_moves = hysteresis, horizon, loaded, max_moves
        self.rate_offset, self.rate_floor = rate_offset, rate_floor

    def _rate(self, ctx, pids):
        r = ctx.tracker.hotness[pids]
        if self.rate_offset:
            r = np.maximum(r - self.rate_offset, 0.0)
        if self.rate_floor:
            r = np.where(r < self.rate_floor, 0.0, r)
        return r

    def _benefit(self, ctx, pids):
        dl = max(ctx.delta_l_loaded if self.loaded else ctx.delta_l_unloaded, 0.0)
        return self._rate(ctx, pids) * self.horizon * dl

    def _budget(self, ctx):
        return self.max_moves

    def decide(self, ctx):
        cand, vict, free = self._split(ctx)
        C = ctx.mig_cost_ns
        return plan_moves(cand, self._benefit(ctx, cand), vict, self._benefit(ctx, vict), free,
                          self._budget(ctx), promote_min=(1 + self.h) * C,
                          swap_margin=(1 + self.h) * 2 * C)

    def describe(self):
        d = {"policy": self.name, "hysteresis": self.h, "horizon": self.horizon,
             "loaded": self.loaded, "max_moves": self.max_moves}
        if self.rate_offset:   # only when set, so existing config hashes are unchanged
            d["rate_offset"] = self.rate_offset
        if self.rate_floor:
            d["rate_floor"] = self.rate_floor
        return d


class BWThrottled(BreakEven):
    """Break-even + migration budget limited to a fraction of last epoch's spare CXL
    bandwidth (Linux promote-rate-limit / Colloid-like contention awareness)."""
    name = "bw_throttled"

    def __init__(self, spare_fraction: float = 0.5, **kw):
        kw.setdefault("loaded", True)
        super().__init__(**kw)
        self.spare_fraction = spare_fraction

    def _budget(self, ctx):
        return min(self.max_moves, self.spare_fraction * ctx.remote_spare_bytes / ctx.page_bytes)

    def describe(self):
        d = super().describe()
        d.update(policy=self.name, spare_fraction=self.spare_fraction)
        return d


class Oracle(BreakEven):
    """Break-even rule with perfect knowledge of the next `horizon` epochs' accesses.

    A single Oracle is *not* an upper bound (F-014): it is greedy per epoch, sees only
    `horizon` epochs ahead, and by default ignores the bandwidth its copies consume.
    The reference used for "gap closed" is therefore the envelope (per-point minimum)
    over REFERENCE_FAMILY plus static, computed in scripts/analyze.py (D-014).

    reactive=True  (default): candidates are only remote pages referenced this epoch —
                   the same candidate set as every reactive policy, so the gap to
                   break-even isolates *prediction* quality (I-012).
    reactive=False: may promote pages before their first access (a prefetching bound).
    spare_fraction: if set, the migration budget is limited to this fraction of last
                   epoch's spare CXL bandwidth (bandwidth-aware variant; use with loaded=True).
    """
    name = "oracle"
    needs_future = True

    def __init__(self, horizon: int = 4, loaded: bool = False, max_moves: float = np.inf,
                 reactive: bool = True, spare_fraction: float | None = None):
        super().__init__(hysteresis=0.0, horizon=horizon, loaded=loaded, max_moves=max_moves)
        self.reactive, self.spare_fraction = reactive, spare_fraction

    def describe(self):
        d = super().describe()
        d.update(reactive=self.reactive, spare_fraction=self.spare_fraction)
        return d

    def _budget(self, ctx):
        if self.spare_fraction is None:
            return self.max_moves
        return min(self.max_moves, self.spare_fraction * ctx.remote_spare_bytes / ctx.page_bytes)

    def decide(self, ctx):
        fut = ctx.future_counts(int(self.horizon)).astype(float)
        dl = max(ctx.delta_l_loaded if self.loaded else ctx.delta_l_unloaded, 0.0)
        eligible = (ctx.tracker.last_seen == ctx.epoch) if self.reactive else (fut > 0)
        cand = np.flatnonzero(~ctx.in_local & eligible & (fut > 0))
        vict = np.flatnonzero(ctx.in_local)
        free = ctx.capacity - vict.size
        C = ctx.mig_cost_ns
        return plan_moves(cand, fut[cand] * dl, vict, fut[vict] * dl, free, self._budget(ctx),
                          promote_min=C, swap_margin=2 * C)


class OfflinePlan(Policy):
    """Offline placement plan with full knowledge of the trace (sim/tiersim/offline.py).

    At the first epoch it solves the linear-model placement problem for the whole trace
    (Lagrangian relaxation + capacity repair) and then follows the plan. It is a future-knowledge
    reference member, not an online policy. reactive=True restricts promotions to pages accessed
    in the previous epoch. The linear-model lower bound and duality gap are kept in self.info.
    """
    name = "offline"
    needs_future = True

    def __init__(self, reactive: bool = False, iters: int = 300):
        self.reactive, self.iters = reactive, iters
        self.plan, self.info = None, {}

    def decide(self, ctx):
        from .offline import solve
        if self.plan is None:
            assert ctx.epoch == 0, "OfflinePlan must see the first epoch"
            r = solve(ctx.epoch_counts(), ctx.in_local.copy(), ctx.capacity, ctx.delta_l_unloaded,
                      ctx.mig_cost_ns, ctx.demote_cost_ns, reactive=self.reactive, iters=self.iters,
                      touched=(ctx.epoch_counts(stall_only=False) > 0) if self.reactive else None)
            self.plan = r.pop("x")
            self.info = r
        want = self.plan[:, ctx.epoch + 1]
        prom = np.flatnonzero(want & ~ctx.in_local)
        dem = np.flatnonzero(~want & ctx.in_local)
        return prom, dem

    def describe(self):
        return {"policy": self.name, "reactive": self.reactive, "iters": self.iters}


class YieldGuard(Policy):
    """Do-no-harm gate around any reactive policy (D-026): migrate only while moves have been paying.

    Turns the rule eps*Y > N* (F-031) into an online controller with eps = 1. Every epoch the base policy
    proposes (promote, demote). Each proposal is kept as a cohort for `window` epochs, during which the
    reads the cohort's promoted pages receive are counted as saved and those of its demoted pages as
    lost (exact per-page read counts, e.g. from sampled loads; writebacks repay nothing, D-021); both are
    observable whether or not the move was executed, so the same estimate is
    available when the gate is closed (shadow moves). When a cohort matures its net saving * dL and its
    migration cost are added to decayed sums (factor `decay` per epoch). Moves are executed only while
    benefit > cost; before any cohort has matured the gate is `start_on`.

    The estimate is optimistic for repeated shadow proposals (a page proposed every epoch counts every
    time) and ignores latency overlap (eps < 1, F-031); both make the gate open too easily, not too rarely.

    dedupe=True (D-027, post-hoc fix after the held-out run): a promoted page stops earning once a later
    proposal demotes it, a demoted page stops costing once a later proposal re-promotes it (ping-pong was
    credited as saved reads, cam4), and a page already in a live cohort is not added to a new one (each
    shadow move counted once). Off by default so D-026 results and config hashes are unchanged.

    backoff=True (D-027): the shadow estimate is optimistic because unexecuted moves never trigger the base
    policy's own reactions (demoting what it just promoted). Executed cohorts are therefore also kept in a
    separate realized ledger; when an open period ends and its realized benefit did not cover its cost, the
    gate stays closed for window * 2^k epochs (k = consecutive failed probes; a profitable period resets
    k), as in ski-rental / exponential backoff: at most O(log E) failed probes. A period is judged only
    after its last executed cohort has matured (gate held closed until then).
    """
    name = "yield_guard"

    def __init__(self, base: dict | None = None, window: int = 4, decay: float = 0.9, start_on: bool = False,
                 loaded: bool = False, exposure: bool = False, dedupe: bool = False, backoff: bool = False):
        self.base_spec = dict(base or {"kind": "breakeven", "hysteresis": 0.5, "rate_offset": 0.5})
        self.base = make_policy(self.base_spec)
        self.window, self.decay, self.start_on, self.loaded = int(window), float(decay), bool(start_on), bool(loaded)
        self.exposure, self.dedupe, self.backoff = bool(exposure), bool(dedupe), bool(backoff)
        self._rben = self._rcost = 0.0          # realized ledger: executed cohorts in the current open period
        self._was_open, self._hold_until, self._k, self._judge_at = False, -1, 0, None
        self._last_prom = self._last_dem = self._live_p = self._live_d = None   # per page (dedupe)
        self._stall = self._stall_ref = 0.0
        self._cohorts = []          # [epoch decided, promote pids, demote pids, net reads so far]
        self._ben = self._cost = 0.0
        self._matured = False
        self.info = {"open_epochs": 0, "epochs": 0}

    def decide(self, ctx):
        cnt = ctx.epoch_reads()   # reads only: writebacks do not stall (D-021), so they repay nothing
        dl = max(ctx.delta_l_loaded if self.loaded else ctx.delta_l_unloaded, 0.0)
        self._ben *= self.decay
        self._cost *= self.decay
        if self.exposure:   # eps-hat: decayed (stall added by remote placement) / (remote stalling requests * dL)
            st, ref = ctx.remote_stall()
            self._stall = self.decay * self._stall + st
            self._stall_ref = self.decay * self._stall_ref + ref
            eps = min(max(self._stall / self._stall_ref, 0.0), 1.5) if self._stall_ref > 0 else 1.0
            dl *= eps
        if self.dedupe and self._last_prom is None:
            n = ctx.in_local.size
            self._last_prom = np.full(n, -1, dtype=np.int64)
            self._last_dem = np.full(n, -1, dtype=np.int64)
            self._live_p = np.zeros(n, dtype=np.int32)
            self._live_d = np.zeros(n, dtype=np.int32)
        keep = []
        for c in self._cohorts:            # moves decided at epoch c[0] take effect from c[0] + 1
            if self.dedupe:   # count only while the move still stands (not reversed by a later proposal)
                pp, dd = c[1], c[2]
                c[3] += float(cnt[pp[self._last_dem[pp] <= c[0]]].sum() - cnt[dd[self._last_prom[dd] <= c[0]]].sum())
            else:
                c[3] += float(cnt[c[1]].sum() - cnt[c[2]].sum())
            if ctx.epoch - c[0] >= self.window:
                if len(c) > 4 and c[4]:   # executed cohort -> realized ledger (backoff)
                    self._rben += c[3] * dl
                    self._rcost += c[1].size * ctx.mig_cost_ns + c[2].size * ctx.demote_cost_ns
                if self.dedupe:
                    self._live_p[c[1]] -= 1
                    self._live_d[c[2]] -= 1
                self._ben += c[3] * dl
                self._cost += c[1].size * ctx.mig_cost_ns + c[2].size * ctx.demote_cost_ns
                self._matured = True
            else:
                keep.append(c)
        self._cohorts = keep
        prom, dem = self.base.decide(ctx)
        gate = (self._ben > self._cost) if self._matured else self.start_on
        if self.backoff:
            if self._was_open and not gate:          # an open period just ended: judge it once its moves matured
                self._judge_at = ctx.epoch + self.window
                self._hold_until = max(self._hold_until, self._judge_at)
            if self._judge_at is not None and ctx.epoch >= self._judge_at:
                if self._rben < self._rcost:         # realized benefit of the executed moves did not cover them
                    self._k += 1
                    self._hold_until = ctx.epoch + self.window * 2 ** self._k
                else:
                    self._k = 0
                self._rben = self._rcost = 0.0
                self._judge_at = None
            if gate and ctx.epoch < self._hold_until:
                gate = False
            self._was_open = gate
        cp, cd = np.asarray(prom, dtype=np.int64), np.asarray(dem, dtype=np.int64)
        if self.dedupe:
            self._last_prom[cp] = ctx.epoch
            self._last_dem[cd] = ctx.epoch
            if not gate:   # shadow moves: a page already in a live cohort is not counted again
                cp, cd = cp[self._live_p[cp] == 0], cd[self._live_d[cd] == 0]
            self._live_p[cp] += 1   # executed moves are always recorded, so every real move is charged
            self._live_d[cd] += 1
        if cp.size or cd.size:
            self._cohorts.append([ctx.epoch, cp, cd, 0.0] + ([gate] if self.backoff else []))
        self.info["epochs"] += 1
        self.info["open_epochs"] += int(gate)
        return (prom, dem) if gate else (EMPTY, EMPTY)

    def describe(self):
        b = self.base.describe()
        d = {"policy": self.name, "window": self.window, "decay": self.decay, "start_on": self.start_on}
        if self.loaded:
            d["loaded"] = True
        if self.exposure:
            d["exposure"] = True
        if self.dedupe:
            d["dedupe"] = True
        if self.backoff:
            d["backoff"] = True
        d.update({f"base_{k}": v for k, v in b.items()})
        return d


def _family():
    fam = []
    for reactive, horizons in ((True, (4, 16, 64)), (False, (4, 16))):
        for H in horizons:
            fam.append({"kind": "oracle", "reactive": reactive, "horizon": H})
            fam.append({"kind": "oracle", "reactive": reactive, "horizon": H, "loaded": True, "spare_fraction": 0.5})
    return fam


# Future-knowledge reference family (D-014). Sweeps with "reference": true run all of these
# with the exact tracker; analyze.py takes the per-point minimum (with static) as the reference.
REFERENCE_FAMILY = _family()


REGISTRY = {c.name: c for c in (Static, AccessCount, Recency, BreakEven, BWThrottled, Oracle, OfflinePlan, YieldGuard)}


def make_policy(spec: dict) -> Policy:
    spec = dict(spec)
    return REGISTRY[spec.pop("kind")](**spec)
