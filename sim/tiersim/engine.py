"""Simulation engine (architecture.md: Engine).

Epoch loop:
  1. Accesses of epoch e are served with the placement decided at the end of e-1.
  2. Queueing windows inside the epoch get demand bytes + the previous epoch's
     migration copy bytes (spread uniformly); memory.window_timing solves
     durations and loaded latencies (MLP-limited feedback).
  3. Blocking migration overhead (mig_fixed_ns per migrated page) is added.
  4. Tracker observes the epoch; policy decides promotions/demotions.
Outputs one flat dict of metrics + the full config, so every result row is
traceable to its configuration (config_hash).
"""
from __future__ import annotations

import hashlib
import json
import math
import time

import numpy as np

from .memory import SystemParams, window_timing
from .policies import EpochContext, make_policy
from .trace import LINE_BYTES, MissTrace
from .trackers import make_tracker


def config_hash(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()[:12]


def _weighted_percentiles(values: np.ndarray, weights: np.ndarray, qs=(50, 95, 99)):
    if weights.sum() == 0:
        return [float("nan")] * len(qs)
    o = np.argsort(values)
    v, w = values[o], np.cumsum(weights[o])
    return [float(v[np.searchsorted(w, q / 100 * w[-1])]) for q in qs]


def _remote_stall(n_all, extra, stall, D_sum, remote_stalls, Lb, p):
    """(time the epoch's remote placement added vs. all-local, remote stalling requests * dL) - the observable
    a stall-cycle counter would give; their ratio is the latency exposure eps (F-031). D-026."""
    st = {}
    if stall:
        st = dict(stall_local=stall["stall_local"] + stall["stall_remote"], stall_remote=np.zeros_like(n_all))
    D0 = window_timing(n_all, np.zeros_like(n_all), extra, extra, Lb, p, LINE_BYTES, **st)[0]
    return D_sum - float(D0.sum()), float(remote_stalls) * p.delta_l_ns


def simulate(trace: MissTrace, sysp: SystemParams, policy_spec: dict, tracker_spec: dict | None = None,
             check_invariants: bool = False) -> dict:
    wall0 = time.time()
    p = sysp
    policy = make_policy(policy_spec)
    tracker = make_tracker(tracker_spec)

    # --- page ids, first-touch placement -------------------------------------
    pg = trace.addr // np.uint64(p.page_bytes)
    uniq, first_idx, pid = np.unique(pg, return_index=True, return_inverse=True)
    pid = pid.astype(np.int64)
    P = uniq.size
    capacity = int(min(P, max(0, round(p.local_ratio * P))))
    in_local = np.zeros(P, dtype=bool)
    if p.placement == "first_touch":
        order = np.argsort(first_idx, kind="stable")
    elif p.placement == "random":   # NOMAD-like: placement unrelated to hotness
        order = np.random.default_rng(p.placement_seed).permutation(P)
    elif p.placement == "coldest":  # adversarial bound: the least-accessed pages start local
        order = np.argsort(np.bincount(pid, minlength=P), kind="stable")
    else:
        raise ValueError(f"unknown placement {p.placement!r}")
    in_local[order[:capacity]] = True
    tracker.reset(P)

    # --- epoch / window indexing --------------------------------------------
    t = trace.t_ns
    is_w = np.asarray(trace.is_write, dtype=bool)
    E, W = p.epoch_ns, p.window_ns
    n_ep = max(1, int(math.ceil(trace.duration_ns / E)))
    ep_of = np.minimum((t // E).astype(np.int64), n_ep - 1)
    bounds = np.searchsorted(ep_of, np.arange(n_ep + 1))
    nw = int(math.ceil(E / W))
    Lb = trace.base_latency_ns

    def future_counts(h: int, e_now: int) -> np.ndarray:
        # future-knowledge policies: count the requests that stall the core (reads only unless writes stall; D-021)
        a, b = bounds[min(e_now + 1, n_ep)], bounds[min(e_now + 1 + h, n_ep)]
        if p.writes_stall:
            return np.bincount(pid[a:b], minlength=P)
        return np.bincount(pid[a:b][~is_w[a:b]], minlength=P)

    def epoch_counts(stall_only: bool = True) -> np.ndarray:
        # offline bound (D-019): count only requests that stall the core (all, if writes stall; D-021);
        # stall_only=False counts every request (which pages were touched, for the reactive constraint)
        w = None if (p.writes_stall or not stall_only) else (~is_w).astype(np.float64)
        c = np.bincount(pid * n_ep + ep_of, weights=w, minlength=P * n_ep)
        return c.reshape(P, n_ep).astype(np.float32)

    # --- accumulators ---------------------------------------------------------
    runtime = 0.0
    n_local_acc = n_remote_acc = n_remote_rd = 0
    migrations = promotions = demotions = pingpong = 0
    mig_bytes = 0.0
    lat_vals, lat_wts = [], []
    rho_r_sum = rho_r_wsum = 0.0
    last_promo = np.full(P, -10**9, dtype=np.int64)
    pending_mig = 0          # migrations decided last epoch (copied during this epoch)
    pending_prom = 0         # of which promotions (blocking fixed cost)
    delta_loaded = p.delta_l_ns
    spare_r = p.remote_bw_gbps * E   # optimistic start

    for e in range(n_ep):
        a, b = bounds[e], bounds[e + 1]
        pe = pid[a:b]
        te = t[a:b] - e * E
        last_epoch = e == n_ep - 1
        nw_e = max(1, int(math.ceil((trace.duration_ns - e * E) / W))) if last_epoch else nw
        nw_e = min(nw_e, nw)
        we = np.minimum((te // W).astype(np.int64), nw_e - 1)
        loc = in_local[pe]
        n_all = np.bincount(we, minlength=nw_e).astype(float)
        n_l = np.bincount(we, weights=loc.astype(float), minlength=nw_e)
        n_r = n_all - n_l
        # migration copy traffic: read src + write dst -> page_bytes on each tier
        mb_per_w = pending_mig * p.page_bytes / nw_e
        extra = np.full(nw_e, mb_per_w)
        if p.writes_stall:
            stall = {}
        else:   # D-021: writebacks consume bandwidth only
            rd = ~is_w[a:b]
            s_l = np.bincount(we, weights=(loc & rd).astype(float), minlength=nw_e)
            stall = dict(stall_local=s_l, stall_remote=np.bincount(we, weights=rd.astype(float), minlength=nw_e) - s_l)
        D, L_l, L_r, rho_l, rho_r = window_timing(n_l, n_r, extra, extra, Lb, p, LINE_BYTES, **stall)
        blocking = pending_prom + (pending_mig - pending_prom if p.demote_blocking else 0)
        runtime += D.sum() + blocking * p.mig_fixed_ns
        mig_bytes += 2 * pending_mig * p.page_bytes  # bytes moved on (local + remote) tiers
        n_local_acc += int(loc.sum())
        n_remote_acc += int(pe.size - loc.sum())
        n_remote_rd += int((~loc & ~is_w[a:b]).sum())
        lat_vals += [L_l, L_r]
        lat_wts += [n_l, n_r]
        rho_r_sum += float((rho_r * D).sum())
        rho_r_wsum += float(D.sum())
        nl_tot, nr_tot = n_l.sum(), n_r.sum()
        if nl_tot > 0 and nr_tot > 0:
            delta_loaded = float((L_r * n_r).sum() / nr_tot - (L_l * n_l).sum() / nl_tot)
        used_r = float((n_r * LINE_BYTES).sum() + pending_mig * p.page_bytes)
        spare_r = max(0.0, p.rho_max * p.remote_bw_gbps * D.sum() - used_r)

        # --- observe + decide ---------------------------------------------------
        if tracker.reads_only:   # D-022: tracker ignores writebacks
            rd = ~is_w[a:b]
            tracker.observe_epoch(pe[rd], t[a:b][rd], e)
        else:
            tracker.observe_epoch(pe, t[a:b], e)
        if last_epoch:
            break
        ctx = EpochContext(
            epoch=e, in_local=in_local, capacity=capacity, tracker=tracker,
            delta_l_unloaded=p.delta_l_ns, delta_l_loaded=delta_loaded,
            mig_cost_ns=p.mig_cost_ns, page_bytes=p.page_bytes, remote_spare_bytes=spare_r,
            future_counts=(lambda h, _e=e: future_counts(h, _e)),
            epoch_counts=epoch_counts,
            demote_cost_ns=p.mig_cost_ns if p.demote_blocking else p.copy_ns,
            # stalling requests per page this epoch (reads; all requests if writes stall, D-021)
            remote_stall=(lambda _n=n_all, _x=extra, _st=stall, _D=float(D.sum()),
                          _rr=float(stall["stall_remote"].sum() if stall else n_r.sum()):
                          _remote_stall(_n, _x, _st, _D, _rr, Lb, p)),
            epoch_reads=(lambda _a=a, _b=b: np.bincount(pid[_a:_b] if p.writes_stall else pid[_a:_b][~is_w[_a:_b]],
                                                        minlength=P)),
        )
        prom, dem = policy.decide(ctx)
        prom = prom[np.sort(np.unique(prom, return_index=True)[1])]   # dedupe, keep priority order
        dem = np.unique(dem)
        assert not in_local[prom].any() and in_local[dem].all(), "policy moved a page to its own tier"
        # enforce capacity
        room = capacity - (int(in_local.sum()) - dem.size)
        if prom.size > room:
            prom = prom[:max(room, 0)]
        in_local[dem] = False
        in_local[prom] = True
        pingpong += int(((e - last_promo[dem]) <= p.pingpong_window).sum())
        last_promo[prom] = e
        promotions += prom.size
        demotions += dem.size
        pending_mig = prom.size + dem.size
        pending_prom = prom.size
        migrations += pending_mig
        if check_invariants:
            assert in_local.sum() <= capacity

    lv, lw = np.concatenate(lat_vals), np.concatenate(lat_wts)
    p50, p95, p99 = _weighted_percentiles(lv, lw)
    n_acc = n_local_acc + n_remote_acc
    cfg = {"trace": trace.name, "system": p.to_dict(), "policy": policy.describe(),
           "tracker": tracker.full_describe()}
    return {
        "trace": trace.name, **{f"sys.{k}": v for k, v in p.to_dict().items()},
        **{f"pol.{k}": v for k, v in policy.describe().items()},
        **{f"trk.{k}": v for k, v in tracker.full_describe().items()},
        "config_hash": config_hash(cfg),
        "pages": P, "capacity_pages": capacity, "requests": n_acc, "remote_reads": n_remote_rd,
        "runtime_ns": runtime, "base_duration_ns": trace.duration_ns,
        "local_frac": n_local_acc / max(n_acc, 1),
        "migrations": migrations, "promotions": promotions, "demotions": demotions,
        "pingpong": pingpong, "migration_bytes": mig_bytes,
        "migration_traffic_frac": mig_bytes / max(mig_bytes + n_acc * LINE_BYTES, 1),
        "lat_mean_ns": float((lv * lw).sum() / max(lw.sum(), 1)),
        "lat_p50_ns": p50, "lat_p95_ns": p95, "lat_p99_ns": p99,
        "remote_util_mean": rho_r_sum / max(rho_r_wsum, 1),
        "epochs": n_ep, "wall_s": time.time() - wall0,
        **{f"plan.{k}": v for k, v in getattr(policy, "info", {}).items()},
    }
