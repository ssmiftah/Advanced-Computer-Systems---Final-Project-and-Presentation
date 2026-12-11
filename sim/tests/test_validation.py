"""Validation tests for the simulator (docs/objectives.md: rigor; architecture.md: validation hooks).

Run: python -m pytest sim/tests -q   (from repo root, with sim/ on PYTHONPATH)
"""
import numpy as np
import pytest

from tiersim import synthetic
from tiersim.engine import simulate
from tiersim.memory import SystemParams, loaded_latency, window_timing
from tiersim.trackers import CounterTracker, ExactTracker, HWTracker

LOW_RATE = 0.5   # requests/us -> negligible queueing


def small(**kw):
    base = dict(n=200_000, n_pages=5_000, rate_per_us=LOW_RATE, seed=1)
    base.update(kw)
    return base


# ---------------- memory model -------------------------------------------------
def test_loaded_latency_monotone_and_unloaded_limit():
    rho = np.linspace(0, 0.99, 50)
    L = loaded_latency(100.0, rho, beta=0.5, rho_max=0.95)
    assert L[0] == pytest.approx(100.0)
    assert np.all(np.diff(L) >= 0)


def test_window_unchanged_when_latency_equals_base():
    p = SystemParams(local_latency_ns=110, remote_latency_ns=110)
    n = np.array([10.0, 0.0, 50.0])
    D, L_l, *_ = window_timing(n, np.zeros(3), np.zeros(3), np.zeros(3), 110.0, p)
    # light load: loaded latency ~ L0 -> durations ~ W
    assert np.allclose(D, p.window_ns, rtol=1e-2)


def test_window_bandwidth_bound():
    p = SystemParams()
    # demand 10x what the remote link can carry in one window
    n_r = np.array([10 * p.remote_bw_gbps * p.window_ns / 64])
    D, *_ = window_timing(np.zeros(1), n_r, np.zeros(1), np.zeros(1), 110.0, p)
    assert D[0] >= n_r[0] * 64 / (p.remote_bw_gbps * p.rho_max) * (1 - 1e-9)


# ---------------- end-to-end limits -------------------------------------------
def test_all_local_reproduces_baseline():
    """local_ratio=1, base latency == local latency, light load -> runtime == baseline duration."""
    tr = synthetic.zipf_stable(**small(), base_latency_ns=110.0)
    p = SystemParams(local_ratio=1.0, local_latency_ns=110.0)
    r = simulate(tr, p, {"kind": "static"})
    assert r["local_frac"] == 1.0
    assert r["runtime_ns"] == pytest.approx(tr.duration_ns, rel=0.01)
    assert r["lat_mean_ns"] == pytest.approx(110.0, rel=0.01)


def test_all_remote_latency_and_slowdown():
    tr = synthetic.zipf_stable(**small(), base_latency_ns=110.0)
    p = SystemParams(local_ratio=0.0)
    r = simulate(tr, p, {"kind": "static"})
    assert r["local_frac"] == 0.0
    assert r["lat_mean_ns"] == pytest.approx(p.remote_latency_ns, rel=0.02)
    assert r["runtime_ns"] > tr.duration_ns


@pytest.mark.parametrize("kind", ["count", "recency", "breakeven", "bw_throttled", "oracle"])
def test_capacity_and_conservation(kind):
    tr = synthetic.phase_shift(**small(rate_per_us=5.0), phases=4)
    p = SystemParams(local_ratio=0.2)
    r = simulate(tr, p, {"kind": kind}, check_invariants=True)
    assert r["migrations"] == r["promotions"] + r["demotions"]
    assert r["migration_bytes"] == pytest.approx(2 * p.page_bytes * r["migrations"])
    assert 0.0 <= r["local_frac"] <= 1.0


def test_static_never_migrates():
    tr = synthetic.phase_shift(**small(), phases=4)
    r = simulate(tr, SystemParams(local_ratio=0.2), {"kind": "static"})
    assert r["migrations"] == 0


def test_oracle_beats_static_on_phase_change():
    tr = synthetic.phase_shift(**small(rate_per_us=5.0), phases=4)
    p = SystemParams(local_ratio=0.2)
    rs = simulate(tr, p, {"kind": "static"})
    ro = simulate(tr, p, {"kind": "oracle"})
    assert ro["runtime_ns"] < rs["runtime_ns"]
    assert ro["local_frac"] > rs["local_frac"]


def test_bw_aware_oracle_respects_budget():
    """spare_fraction=0 forbids all migration; the reference family runs and includes both variants (D-014)."""
    from tiersim.policies import REFERENCE_FAMILY
    tr = synthetic.phase_shift(**small(rate_per_us=5.0), phases=4)
    p = SystemParams(local_ratio=0.2)
    r0 = simulate(tr, p, {"kind": "oracle", "loaded": True, "spare_fraction": 0.0})
    assert r0["migrations"] == 0
    rh = simulate(tr, p, {"kind": "oracle", "loaded": True, "spare_fraction": 0.5})
    assert rh["migrations"] > 0
    assert {f.get("spare_fraction") for f in REFERENCE_FAMILY} == {None, 0.5}


def test_longer_horizon_oracle_runs():
    tr = synthetic.phase_shift(**small(rate_per_us=5.0), phases=4)
    p = SystemParams(local_ratio=0.2)
    r = simulate(tr, p, {"kind": "oracle", "horizon": 64})
    rs = simulate(tr, p, {"kind": "static"})
    assert r["runtime_ns"] < rs["runtime_ns"]


def test_huge_hw_tracker_matches_exact_ranking():
    """A HW tracker with ample entries and wide counters must rank the hottest pages like exact counting."""
    rng = np.random.default_rng(0)
    pids = np.sort(rng.zipf(1.3, 50_000) % 2_000).astype(np.int64)
    rng.shuffle(pids)
    t = np.arange(pids.size, dtype=float)
    ex, hw = ExactTracker(alpha=1.0), HWTracker(entries=4096, ways=8, counter_bits=20, aging_epochs=1)
    ex.reset(2_000); hw.reset(2_000)
    ex.observe_epoch(pids, t, 0); hw.observe_epoch(pids, t, 0)
    assert np.array_equal(hw.counts, ex.counts)


# ---------------- I-018 ablation trackers ----------------------------------------
def _epochs(n_pages=300, n_epochs=12, seed=3):
    rng = np.random.default_rng(seed)
    for e in range(n_epochs):
        # bursty: a few pages get large bursts, the rest a Zipf background
        p = rng.zipf(1.4, 4_000) % n_pages
        burst = np.repeat(rng.integers(0, n_pages, 5), 200)
        pids = np.concatenate([p, burst]).astype(np.int64)
        rng.shuffle(pids)
        yield e, pids, np.arange(pids.size, dtype=float) + e * 1e6


@pytest.mark.parametrize("bits,aging", [(4, 1), (6, 4), (20, 2)])
def test_counter_tracker_equals_hw_without_evictions(bits, aging):
    """HWTracker with a conflict-free table (fully associative, entries >= pages) must equal the
    per-page CounterTracker bit for bit, so the ablation isolates table effects exactly."""
    n = 300
    hw, ct = HWTracker(entries=512, ways=512, counter_bits=bits, aging_epochs=aging), CounterTracker(bits, aging)
    hw.reset(n); ct.reset(n)
    for e, pids, t in _epochs(n):
        hw.observe_epoch(pids, t, e); ct.observe_epoch(pids, t, e)
        assert np.array_equal(hw.hotness, ct.hotness)
    assert ct.counts.max() <= (1 << bits) - 1


def test_unbounded_counter_a1_equals_exact_ewma_up_to_truncation():
    n = 300
    ex, ct = ExactTracker(alpha=0.5), CounterTracker(None, 1)
    ex.reset(n); ct.reset(n)
    for e, pids, t in _epochs(n):
        ex.observe_epoch(pids, t, e); ct.observe_epoch(pids, t, e)
        assert np.max(np.abs(ex.hotness - ct.hotness)) < 0.5


def test_untruncated_counter_a1_equals_exact_ewma():
    """Without the floor in the halving step, the A=1 counter IS the alpha=0.5 EWMA."""
    n = 300
    ex, ct = ExactTracker(alpha=0.5), CounterTracker(None, 1, truncate=False)
    ex.reset(n); ct.reset(n)
    for e, pids, t in _epochs(n):
        ex.observe_epoch(pids, t, e); ct.observe_epoch(pids, t, e)
        assert np.allclose(ex.hotness, ct.hotness, rtol=0, atol=1e-9)


def test_exact_count_cap_clips_per_epoch_counts():
    n = 300
    ex = ExactTracker(alpha=0.5, count_cap=15)
    ex.reset(n)
    for e, pids, t in _epochs(n):
        ex.observe_epoch(pids, t, e)
        assert ex.counts.max() <= 15 and ex.hotness.max() <= 15


def test_breakeven_dead_zone_transforms_rate():
    """F-020 follow-up: rate_offset is a soft threshold, rate_floor a hard one; defaults are identity
    and leave describe() (hence config hashes) unchanged."""
    from types import SimpleNamespace
    from tiersim.policies import BreakEven
    ctx = SimpleNamespace(tracker=SimpleNamespace(hotness=np.array([0.0, 0.4, 1.0, 3.0])))
    pids = np.arange(4)
    assert np.array_equal(BreakEven()._rate(ctx, pids), [0.0, 0.4, 1.0, 3.0])
    assert np.allclose(BreakEven(rate_offset=0.5)._rate(ctx, pids), [0.0, 0.0, 0.5, 2.5])
    assert np.array_equal(BreakEven(rate_floor=1.0)._rate(ctx, pids), [0.0, 0.0, 1.0, 3.0])
    assert "rate_offset" not in BreakEven().describe() and "rate_floor" not in BreakEven().describe()


def test_sampled_exact_tracker_is_unbiased_and_periodic():
    """sample_period k counts every k-th request across epoch boundaries, scaled by k."""
    rng = np.random.default_rng(3)
    n, k = 50, 10
    tr = ExactTracker(sample_period=k, seed=1)
    tr.reset(n)
    total, sizes = np.zeros(n), [997, 1003, 1500, 13]
    allp = []
    for e, m in enumerate(sizes):
        p = rng.integers(0, n, m)
        allp.append(p)
        tr.observe_epoch(p, np.arange(m, dtype=float), e)
        total += tr.counts
    phase0 = int(np.random.default_rng(1).integers(k))
    ref = k * np.bincount(np.concatenate(allp)[phase0::k], minlength=n)
    assert np.array_equal(total, ref)
    assert total.sum() == pytest.approx(sum(sizes), abs=k)
    assert ExactTracker().describe() == {"tracker": "exact", "alpha": 0.5}
    assert ExactTracker(sample_period=4, seed=2).describe()["seed"] == 2   # seeds must hash apart


def _brute_force_opt(counts, init, cap, dl, Cp, Cd, reactive):
    """Exact optimum of the linear placement model by DP over all local subsets (tiny P only)."""
    import itertools
    P, E = counts.shape
    sets = [frozenset(c) for r in range(cap + 1) for c in itertools.combinations(range(P), r)]
    a = counts * dl
    s0 = frozenset(np.flatnonzero(init))
    best = {s0: float(sum(a[p, 0] for p in range(P) if p not in s0))}
    for e in range(1, E):
        nxt = {}
        for s, c in best.items():
            for t in sets:
                prom, dem = t - s, s - t
                if reactive and any(counts[p, e - 1] == 0 for p in prom):
                    continue
                v = c + Cp * len(prom) + Cd * len(dem) + sum(a[p, e] for p in range(P) if p not in t)
                if v < nxt.get(t, np.inf):
                    nxt[t] = v
        best = nxt
    return min(best.values())


@pytest.mark.parametrize("reactive", [False, True])
def test_offline_bound_brackets_exact_optimum(reactive):
    from tiersim.offline import plan_cost, solve
    rng = np.random.default_rng(7)
    for trial in range(5):
        P, E, cap = 6, 7, 2
        counts = rng.poisson(rng.uniform(0, 6, (P, 1)), (P, E)) * (rng.random((P, E)) < 0.6)
        init = np.zeros(P, dtype=bool)
        init[:cap] = True
        dl, Cp, Cd = 70.0, 700.0, 200.0
        opt = _brute_force_opt(counts, init, cap, dl, Cp, Cd, reactive)
        r = solve(counts, init, cap, dl, Cp, Cd, reactive=reactive, iters=400)
        x = r["x"]
        assert (x.sum(axis=0) <= cap).all() and (x[:, 0] == init).all()
        if reactive:
            assert not (x[:, 1:] & ~x[:, :-1] & (counts[:, :-1] == 0)).any()
        assert plan_cost(x, counts * dl, Cp, Cd) == pytest.approx(r["ub"])
        assert r["lb"] <= opt + 1e-6 and opt <= r["ub"] + 1e-6


def test_offline_plan_runs_in_engine():
    from tiersim.engine import simulate
    tr = synthetic.phase_shift(**small(phases=4))
    p = SystemParams(epoch_ns=1e6, local_ratio=0.25, mig_fixed_ns=500)
    st = simulate(tr, p, {"kind": "static"})
    off = simulate(tr, p, {"kind": "offline"}, check_invariants=True)
    assert off["runtime_ns"] < st["runtime_ns"]
    assert off["plan.lb"] <= off["plan.ub"]


def test_writes_do_not_stall_when_disabled():
    """D-021: with writes_stall=False (default since v0.2.0), remote writebacks add no stall time
    (bandwidth still counts); writes_stall=True keeps the v0.1.0 behaviour and config hash."""
    p = SystemParams()
    n_r = np.array([2000.0])     # light load, well under the link bandwidth
    D_all, *_ = window_timing(np.zeros(1), n_r, np.zeros(1), np.zeros(1), 110.0, p)
    D_wr, *_ = window_timing(np.zeros(1), n_r, np.zeros(1), np.zeros(1), 110.0, p,
                             stall_local=np.zeros(1), stall_remote=np.zeros(1))
    assert D_all[0] > p.window_ns * 1.01
    assert np.isclose(D_wr[0], p.window_ns)
    assert "writes_stall" not in SystemParams(writes_stall=True).to_dict()
    assert SystemParams().to_dict()["writes_stall"] is False


def test_offline_touched_mask_relaxes_reactive_bound():
    """D-021: pages touched only by writebacks (zero cost-bearing counts) may still be promoted
    reactively, so a wider `touched` mask can only lower (never raise) the reactive bound."""
    from tiersim.offline import solve
    rng = np.random.default_rng(3)
    counts = rng.poisson(1.0, size=(12, 8)).astype(float)
    counts[rng.random(counts.shape) < 0.4] = 0
    init = np.zeros(12, dtype=bool); init[:3] = True
    touched = (counts > 0) | (rng.random(counts.shape) < 0.5)
    a = solve(counts, init, 3, 140.0, 500.0, 200.0, reactive=True, iters=200)
    b = solve(counts, init, 3, 140.0, 500.0, 200.0, reactive=True, iters=200, touched=touched)
    assert b["lb"] <= a["ub"] + 1e-6
    assert b["ub"] <= a["ub"] + 1e-6 or b["lb"] <= a["lb"] + 1e-6


def test_reads_only_tracker_ignores_writebacks():
    """D-022: a reads-only tracker counts only reads; the option is part of the config hash only when set."""
    from tiersim.engine import simulate
    from tiersim.trackers import make_tracker
    tr = synthetic.phase_shift(**small(phases=4))
    w = np.zeros(len(tr), dtype=bool)
    w[::2] = True
    tr.is_write = w
    p = SystemParams(epoch_ns=1e6, local_ratio=0.25, mig_fixed_ns=500)
    a = simulate(tr, p, {"kind": "breakeven"}, {"kind": "exact"})
    b = simulate(tr, p, {"kind": "breakeven"}, {"kind": "exact", "reads_only": True})
    assert b["config_hash"] != a["config_hash"]
    assert "trk.reads_only" not in a and b["trk.reads_only"] is True
    t = make_tracker({"kind": "exact", "reads_only": True})
    assert t.reads_only and t.full_describe()["reads_only"] is True
    assert "reads_only" not in make_tracker({"kind": "exact"}).full_describe()


def test_yield_guard_gates_on_realized_yield():
    """D-026: the guard opens where moves pay (stable hot set, cheap moves), stays closed around a policy that
    loses (count t=1) or when moves cannot pay (prohibitive cost), and never moves before a cohort matures."""
    from tiersim.engine import simulate
    tr = synthetic.zipf_stable(**small(rate_per_us=20, n=400_000))
    be = {"kind": "breakeven", "hysteresis": 0.5, "rate_offset": 0.5}
    g = {"kind": "yield_guard", "base": be, "window": 16, "decay": 0.95, "exposure": True}
    cheap = SystemParams(epoch_ns=1e5, local_ratio=0.25, mig_fixed_ns=0)
    st = simulate(tr, cheap, {"kind": "static"})["runtime_ns"]
    r = simulate(tr, cheap, g)
    assert r["plan.open_epochs"] > 0 and r["promotions"] > 0 and r["runtime_ns"] < 0.99 * st
    cnt = {"kind": "count", "threshold": 1}
    assert simulate(tr, cheap, cnt)["runtime_ns"] > 1.5 * st                       # the base loses badly ...
    assert simulate(tr, cheap, {**g, "base": cnt})["runtime_ns"] <= 1.01 * st     # ... the guard does not
    never = simulate(tr, cheap, {**g, "window": 10**6})                           # no cohort ever matures
    assert never["migrations"] == 0 and never["runtime_ns"] == st
    dear = SystemParams(epoch_ns=1e5, local_ratio=0.25, mig_fixed_ns=1e6)
    assert simulate(tr, dear, {**g, "base": cnt})["migrations"] == 0
    assert r["config_hash"] != simulate(tr, cheap, {**g, "exposure": False})["config_hash"]
    # D-027 dedupe: still opens where moves pay, still closed around a losing base; own config hash
    rd = simulate(tr, cheap, {**g, "dedupe": True})
    assert rd["promotions"] > 0 and rd["runtime_ns"] < 0.99 * st and rd["config_hash"] != r["config_hash"]
    assert simulate(tr, cheap, {**g, "base": cnt, "dedupe": True})["runtime_ns"] <= 1.01 * st


def test_initial_placement_options():
    """D-028: placement option; default keeps old config hashes; coldest starts with the least-accessed pages local."""
    from tiersim.engine import simulate
    tr = synthetic.zipf_stable(**small())
    assert "placement" not in SystemParams().to_dict()
    assert SystemParams(placement="random").to_dict()["placement"] == "random"
    rt = {pl: simulate(tr, SystemParams(local_ratio=0.25, placement=pl), {"kind": "static"}) for pl in
          ("first_touch", "random", "coldest")}
    assert rt["coldest"]["local_frac"] < rt["random"]["local_frac"] < rt["first_touch"]["local_frac"]
    assert len({r["config_hash"] for r in rt.values()}) == 3


def test_hotset_shift_generator():
    """D-028: hot set gets ~hot_access of requests (after the init pass); shifts re-draw it."""
    t0 = synthetic.hotset_shift(n_pages=2000, hot_frac=0.1, shifts=0, epochs=10, rate_per_us=5)
    pg = (t0.addr // 4096).astype(np.int64)[2000:]
    c = np.bincount(pg, minlength=2000)
    top = np.sort(c)[::-1][:200].sum() / c.sum()
    assert 0.88 < top < 0.95
    assert np.array_equal((t0.addr // 4096)[:2000], np.arange(2000))   # init pass in address order
    t1 = synthetic.hotset_shift(n_pages=2000, hot_frac=0.1, shifts=1, epochs=10, rate_per_us=5)
    p1 = (t1.addr // 4096).astype(np.int64)[2000:]
    h = len(p1) // 2
    a, b = np.argsort(np.bincount(p1[:h], minlength=2000))[-200:], np.argsort(np.bincount(p1[h:], minlength=2000))[-200:]
    assert len(np.intersect1d(a, b)) < 60
