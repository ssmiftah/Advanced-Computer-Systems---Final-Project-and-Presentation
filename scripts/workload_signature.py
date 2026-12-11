"""System-independent workload signature (D-024, E5).

The break-even rule reduces a system to one number, N* = C_mig / dL: the reads a page must still receive
after it is promoted to repay the move. A workload is then described by how many reads its pages receive
*after* a reactive policy can first see them, which needs no simulation:

  R_after(p) = reads of page p after the first 1 ms epoch in which p is read (a reactive policy can
               promote p at the end of that epoch at the earliest)
  R_all(p)   = all reads of p (a policy that may move p before its first access)

  phi_react(N*) = sum_p max(0, R_after(p) - N*) / total reads     net saving, in units of dL per read,
  phi_pref(N*)  = sum_p max(0, R_all(p)   - N*) / total reads     of perfect promotion with unlimited
                                                                   local capacity (an upper bound)

phi(N*) * dL * reads is the most a policy of that class can save; it falls to zero at N* = max R. Writes are
excluded (they do not stall, D-021). Capacity and demotions are ignored here; the sweeps add them.

cont_share: share of reads on a page that was also read in the previous epoch (temporal locality at epoch
scale; low for periodic reuse such as gcc).

read_overlap_trace: other reads issued within +-250 ns of each read, from the recorded timestamps. Kept for
reference only: it does NOT predict closed-loop overlap (gcc 3.2 here, 0.05 remote reads in flight in
ChampSim), so latency exposure is measured in closed loop instead (analyze.py c3_exposure, F-030).

Usage (repo root): scripts/py.sh scripts/workload_signature.py
  -> results/tables/workload_signature.csv (one row per workload and N*), workload_overlap.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sim"))
from tiersim.trace import load_champsim_dump  # noqa: E402

NSTAR = [0, 1, 2, 4, 8, 16, 32, 64, 128, 256]
L_OVERLAP = 250.0

sig, ovl = [], []
for f in sorted((ROOT / "results" / "misstraces").glob("*.bin")):
    if not Path(str(f) + ".json").exists():   # still being generated (no sidecar yet)
        print(f"skip {f.stem}: no sidecar")
        continue
    t = load_champsim_dump(f)
    rd = ~np.asarray(t.is_write, dtype=bool)
    tr = t.t_ns[rd]
    pg = t.addr[rd] // 4096
    ep = ((tr - t.t_ns[0]) // 1e6).astype(np.int64)
    u, pid = np.unique(pg, return_inverse=True)
    first = np.full(u.size, ep.max() + 1)
    np.minimum.at(first, pid, ep)
    r_all = np.bincount(pid, minlength=u.size).astype(float)
    r_after = np.bincount(pid[ep > first[pid]], minlength=u.size).astype(float)
    n = r_all.sum()
    # temporal locality: share of reads on a page that was also read in the previous epoch (what a policy that
    # promotes after one active epoch and keeps the page while it stays active can have local)
    n_ep = int(ep.max()) + 1
    active = np.zeros(u.size * n_ep, dtype=bool)
    active[pid * n_ep + ep] = True
    prev = (ep > 0) & active[pid * n_ep + np.maximum(ep - 1, 0)]
    cont_share = float(prev.sum() / n)
    for k in NSTAR:
        sig.append(dict(trace=f.stem, n_star=k,
                        phi_react=float(np.maximum(r_after - k, 0).sum() / n),
                        phi_pref=float(np.maximum(r_all - k, 0).sum() / n),
                        pages_worth_react=int((r_after > k).sum()), pages_worth_pref=int((r_all > k).sum())))
    ts = np.sort(tr)
    others = np.searchsorted(ts, ts + L_OVERLAP, "right") - np.searchsorted(ts, ts - L_OVERLAP, "left") - 1
    ovl.append(dict(trace=f.stem, reads=int(n), pages_read=int(u.size), cont_share=cont_share,
                    read_overlap_trace=float(others.mean()),
                    reads_per_us=float(n / ((tr.max() - tr.min()) / 1e3))))

out = ROOT / "results" / "tables"
pd.DataFrame(sig).to_csv(out / "workload_signature.csv", index=False)
pd.DataFrame(ovl).to_csv(out / "workload_overlap.csv", index=False)
s = pd.DataFrame(sig)
print(s.pivot(index="trace", columns="n_star", values="phi_react").round(3).to_string())
print(s.pivot(index="trace", columns="n_star", values="phi_pref").round(3).to_string())
print(pd.DataFrame(ovl).round(3).to_string(index=False))
