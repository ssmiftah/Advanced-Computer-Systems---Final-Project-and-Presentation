"""Offline placement planner and lower bound (linear-latency model).

Problem (the cost model the break-even rule itself assumes): page p is local (x[p,e] = 1) or remote
in epoch e; epoch 0 uses the given first-touch placement. Minimize

    sum_{p,e} n[p,e] * dL * (1 - x[p,e])  +  Cp * #promotions  +  Cd * #demotions
    s.t. sum_p x[p,e] <= cap for every epoch e.

reactive=True additionally allows a promotion into epoch e only if the page was accessed in epoch
e-1 (the candidate set of every reactive policy).

Method: Lagrangian relaxation of the capacity constraints with a price lam[e] per local slot and
epoch. For fixed prices the problem separates into one two-state shortest path per page, solved
for all pages at once (vectorized over pages, loop over epochs). The dual value is a lower bound
on the optimum of the problem above (weak duality); prices are improved by projected subgradient
steps (Polyak step size). A feasible plan is recovered from the relaxed solution by a greedy
capacity repair; its cost is an upper bound, so (UB - LB) / LB bounds the plan's suboptimality.

The bound holds for the linear model only. It ignores queueing, MLP overlap and copy bandwidth,
so it is not a bound on simulated runtime; the plan is replayed in the simulator separately
(policies.OfflinePlan) and is used there as one more member of the reference envelope.
"""
from __future__ import annotations

import numpy as np


def _dp(a, lam, init, Cp, Cd, allow_prom):
    """Per-page 2-state shortest path. a: [P,E] remote-access cost; lam: [E] slot price.
    Returns (cost per page, x [P,E] bool)."""
    P, E = a.shape
    inf = np.inf
    c0 = np.where(init, inf, 0.0)
    c1 = np.where(init, 0.0, inf)
    from1 = np.zeros((P, E), dtype=bool)   # state 0 at e reached from state 1 (demotion)
    from0 = np.zeros((P, E), dtype=bool)   # state 1 at e reached from state 0 (promotion)
    for e in range(1, E):
        d = c1 + Cd
        f1 = d < c0
        n0 = np.where(f1, d, c0) + a[:, e]
        cp = Cp if allow_prom is None else np.where(allow_prom[:, e], Cp, inf)
        q = c0 + cp
        f0 = q < c1
        n1 = np.where(f0, q, c1) + lam[e]
        from1[:, e], from0[:, e] = f1, f0
        c0, c1 = n0, n1
    x = np.zeros((P, E), dtype=bool)
    s = c1 < c0
    cost = np.where(s, c1, c0)
    for e in range(E - 1, 0, -1):
        x[:, e] = s
        s = np.where(s, ~from0[:, e], from1[:, e])
    x[:, 0] = init
    return cost, x


def plan_cost(x, a, Cp, Cd):
    """Linear-model cost of a placement plan x [P,E] (epoch 0 included)."""
    prom = (x[:, 1:] & ~x[:, :-1]).sum()
    dem = (~x[:, 1:] & x[:, :-1]).sum()
    return float((a * ~x).sum() + Cp * prom + Cd * dem)


def _marginal(a, lam, init, Cp, Cd, allow_prom):
    """Value of being local, per page and epoch, under prices lam: (best cost of any path that is
    remote at e) - (best cost of any path that is local at e), with lam[e] itself excluded so the
    value is comparable against the capacity. Forward/backward passes of the per-page DP."""
    P, E = a.shape
    inf = np.inf
    cp = (lambda e: Cp) if allow_prom is None else (lambda e: np.where(allow_prom[:, e], Cp, inf))
    F0 = np.empty((P, E), dtype=np.float32)
    F1 = np.empty((P, E), dtype=np.float32)
    F0[:, 0] = np.where(init, inf, a[:, 0])
    F1[:, 0] = np.where(init, 0.0, inf)
    for e in range(1, E):
        F0[:, e] = np.minimum(F0[:, e - 1], F1[:, e - 1] + Cd) + a[:, e]
        F1[:, e] = np.minimum(F1[:, e - 1], F0[:, e - 1] + cp(e)) + lam[e]
    v = np.empty((P, E), dtype=np.float32)
    b0 = np.zeros(P)
    b1 = np.zeros(P)
    v[:, E - 1] = (F0[:, E - 1] + b0) - (F1[:, E - 1] + b1) + lam[E - 1]
    for e in range(E - 2, -1, -1):
        n0 = np.minimum(b0 + a[:, e + 1], b1 + lam[e + 1] + cp(e + 1))
        n1 = np.minimum(b1 + lam[e + 1], b0 + a[:, e + 1] + Cd)
        b0, b1 = n0, n1
        v[:, e] = (F0[:, e] + b0) - (F1[:, e] + b1) + lam[e]
    return np.nan_to_num(v, nan=-np.inf, posinf=np.inf, neginf=-np.inf)


def _repair_marginal(v, init, cap, allow_prom, Cp):
    """Feasible plan from marginal values: at each epoch keep the (at most cap) pages with the
    highest positive value; a page already local gets a bonus of Cp (staying avoids a promotion)."""
    P, E = v.shape
    y = np.zeros((P, E), dtype=bool)
    y[:, 0] = init
    for e in range(1, E):
        sc = v[:, e].astype(float) + np.where(y[:, e - 1], Cp, 0.0)
        ok = (v[:, e] > 0)
        if allow_prom is not None:
            ok &= y[:, e - 1] | allow_prom[:, e]
        idx = np.flatnonzero(ok)
        if idx.size > cap:
            idx = idx[np.argpartition(-sc[idx], cap - 1)[:cap]]
        y[idx, e] = True
    return y


def _repair(x, a, cap, allow_prom, horizon=16):
    """Greedy capacity repair, forward in time: keep the relaxed plan's local set where it fits;
    if over capacity, keep pages already local first, then pages with the most future remote cost."""
    P, E = x.shape
    y = np.zeros_like(x)
    y[:, 0] = x[:, 0]
    # future value: remote cost over the next `horizon` epochs (suffix sums, clipped window)
    cs = np.concatenate([np.zeros((P, 1)), np.cumsum(a, axis=1)], axis=1)
    for e in range(1, E):
        want = x[:, e].copy()
        if allow_prom is not None:
            want &= y[:, e - 1] | allow_prom[:, e]
        idx = np.flatnonzero(want)
        if idx.size > cap:
            stay = y[idx, e - 1]
            fut = cs[idx, min(E, e + horizon)] - cs[idx, e]
            o = np.lexsort((-fut, ~stay))
            idx = idx[o[:cap]]
        y[idx, e] = True
    return y


def solve(counts, init_local, cap, dl, Cp, Cd, reactive=False, iters=300, tol=1e-4, touched=None):
    """counts [P,E] accesses per page and epoch; init_local [P] bool (epoch-0 placement).
    touched [P,E] bool (default counts > 0): page accessed at all, for the reactive constraint (writebacks
    count as accesses for candidacy even when they carry no latency cost, D-021).
    Returns dict(x=best feasible plan [P,E], lb, ub, gap, iters)."""
    counts = np.asarray(counts)
    P, E = counts.shape
    a = counts.astype(float) * dl
    allow = None
    if reactive:
        allow = np.zeros((P, E), dtype=bool)
        t = (counts > 0) if touched is None else np.asarray(touched, dtype=bool)
        allow[:, 1:] = t[:, :-1]
    const0 = float((a[:, 0] * ~init_local).sum())
    lam = np.zeros(E)
    lb, ub, best_x, best_lam = -np.inf, np.inf, None, lam.copy()
    theta, stall = 1.0, 0
    for it in range(iters):
        cost, x = _dp(a, lam, init_local, Cp, Cd, allow)
        L = float(cost.sum()) + const0 - cap * lam[1:].sum()
        if L > lb + 1e-9 * abs(L):
            lb, stall, best_lam = L, 0, lam.copy()
        else:
            stall += 1
            if stall >= 10:
                theta, stall = theta / 2, 0
        g = x.sum(axis=0).astype(float) - cap
        g[0] = 0.0
        if it % 5 == 0 or (g <= 0).all():
            cands = [_repair(x, a, cap, allow)]
            if it % 25 == 0:
                cands.append(_repair_marginal(_marginal(a, lam, init_local, Cp, Cd, allow),
                                              init_local, cap, allow, Cp))
            for y in cands:
                u = plan_cost(y, a, Cp, Cd)
                if u < ub:
                    ub, best_x = u, y
        if (g <= 0).all() and abs(ub - lb) <= tol * max(abs(lb), 1):
            break
        gg = np.where((lam <= 0) & (g < 0), 0.0, g)       # projected subgradient direction
        nrm = float((gg ** 2).sum())
        if nrm == 0 or theta < 1e-6:
            break
        lam = np.maximum(0.0, lam + theta * (ub - L) / nrm * gg)
    y = _repair_marginal(_marginal(a, best_lam, init_local, Cp, Cd, allow), init_local, cap, allow, Cp)
    u = plan_cost(y, a, Cp, Cd)
    if u < ub:
        ub, best_x = u, y
    return dict(x=best_x, lb=lb, ub=ub, gap=(ub - lb) / max(abs(lb), 1.0), iters=it + 1)
