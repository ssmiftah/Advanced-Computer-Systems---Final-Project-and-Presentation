"""Read-burst profile per workload (D-022, F-026): what share of a page's reads arrive after the first
1 ms epoch in which it is read. A reactive policy promotes a page at the earliest one epoch after that,
so this share bounds what reactive promotion can save. Writes are excluded (they do not stall).
Usage (repo root): scripts/py.sh scripts/burst_profile.py  -> results/tables/burst_profile.csv"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sim"))
from tiersim.trace import load_champsim_dump  # noqa: E402

rows = []
for f in sorted((ROOT / "results" / "misstraces").glob("*.bin")):
    t = load_champsim_dump(f)
    rd = ~np.asarray(t.is_write, dtype=bool)
    pg = t.addr[rd] // 4096
    ep = ((t.t_ns[rd] - t.t_ns[0]) // 1e6).astype(np.int64)
    u, pid = np.unique(pg, return_inverse=True)
    n_ep = int(ep.max()) + 1
    epochs_read = np.bincount(np.unique(pid * n_ep + ep) // n_ep, minlength=u.size)
    reads = np.bincount(pid, minlength=u.size)
    first = np.full(u.size, n_ep)
    np.minimum.at(first, pid, ep)
    later = int((ep > first[pid]).sum())
    rows.append(dict(trace=f.stem, pages_read=u.size, reads=int(reads.sum()),
                     median_reads_per_page=float(np.median(reads)),
                     share_reads_single_epoch_pages=float(reads[epochs_read == 1].sum() / reads.sum()),
                     share_reads_after_first_epoch=later / reads.sum()))
out = ROOT / "results" / "tables" / "burst_profile.csv"
pd.DataFrame(rows).to_csv(out, index=False)
print(pd.DataFrame(rows).round(3).to_string(index=False))
