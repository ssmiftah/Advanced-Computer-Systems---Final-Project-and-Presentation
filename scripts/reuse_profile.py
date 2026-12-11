"""Per-page reuse profile of a miss trace: how many 1 ms epochs each page is active in,
and what share of accesses goes to short-lived (burst) pages. Diagnostic for F-012."""
import sys, numpy as np
sys.path.insert(0, "sim")
from tiersim.trace import load_champsim_dump
for name in sys.argv[1:]:
    tr = load_champsim_dump(f"results/misstraces/{name}.bin")
    page = tr.addr >> 12; ep = (tr.t_ns // 1e6).astype(np.int64)
    up, inv = np.unique(page, return_inverse=True)
    pe = np.unique(inv.astype(np.int64) * 100000 + ep)
    active = np.bincount(pe // 100000, minlength=up.size)
    acc = np.bincount(inv, minlength=up.size)
    tot = acc.sum()
    # max accesses in a single epoch per page (burstiness)
    key, cnt = np.unique(inv.astype(np.int64) * 100000 + ep, return_counts=True)
    peak = np.zeros(up.size); np.maximum.at(peak, key // 100000, cnt)
    print(f"== {name}: pages={up.size} accesses={tot} epochs={ep.max()+1}")
    for lo, hi in [(1, 1), (2, 4), (5, 20), (21, 10**9)]:
        m = (active >= lo) & (active <= hi)
        print(f"  active in {lo}-{hi if hi<10**9 else 'inf'} epochs: {m.mean():6.1%} of pages, {acc[m].sum()/tot:6.1%} of accesses, mean peak/epoch {peak[m].mean():6.1f}")
    # contiguity: for multi-epoch pages, epochs spanned (last-first+1) vs epochs active,
    # and probability that a page active in epoch e is active again within the next 4 epochs
    first = np.full(up.size, 10**9); last = np.zeros(up.size, np.int64)
    np.minimum.at(first, key // 100000, key % 100000); np.maximum.at(last, key // 100000, key % 100000)
    m = active >= 5
    print(f"  pages active>=5 epochs: median span {np.median(last[m]-first[m]+1):.0f} epochs for median {np.median(active[m]):.0f} active epochs")
    pg, e = key // 100000, key % 100000
    nxt = np.r_[e[1:], -1]; same = np.r_[pg[1:] == pg[:-1], False]
    gap = np.where(same, nxt - e, 10**9)
    print(f"  P(page active again within 4 epochs | active now) = {(gap <= 4).mean():.1%}; within 1 epoch = {(gap == 1).mean():.1%}")
