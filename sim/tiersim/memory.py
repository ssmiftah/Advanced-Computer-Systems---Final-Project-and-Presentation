"""Two-tier memory timing model (architecture.md: MemoryModel).

Model (stated assumptions, see docs/decisions.md D-009):
* Each tier has unloaded latency L0 and bandwidth BW (bytes/ns == GB/s).
* Time is split into queueing windows of W ns. In each window, tier utilization
  rho = bytes / (BW * D) and loaded latency L = L0 * (1 + beta * rho / (1 - rho)),
  rho capped at rho_max. If demand exceeds rho_max*BW, the window is stretched
  so that it fits (bandwidth-bound).
* Feedback (MLP-limited): window duration D = W + N * (L_avg - L_base) / MLP,
  with MLP = clip(N * L_base / W, 1, mlp_max) from Little's law on the baseline.
  Slower memory therefore stretches time instead of being replayed open-loop.
* Migration of one page = fixed blocking overhead (page-table update, TLB
  shootdown) + page_bytes copied: read from source tier, written to
  destination tier (bytes charged to both tiers' bandwidth).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np


@dataclass
class SystemParams:
    # tiers (defaults from Melody ASPLOS'25 / Sun MICRO'23; see docs/related_work.md)
    local_latency_ns: float = 110.0
    local_bw_gbps: float = 100.0      # per-socket share available to this workload
    remote_latency_ns: float = 250.0
    remote_bw_gbps: float = 20.0      # CXL x8 device
    # queueing
    beta: float = 0.5
    rho_max: float = 0.95
    window_ns: float = 10_000.0       # 10 us queueing window
    mlp_max: float = 64.0
    # placement / migration
    page_bytes: int = 4096
    local_ratio: float = 0.25         # local capacity as a fraction of footprint
    epoch_ns: float = 1_000_000.0     # 1 ms policy epoch
    mig_fixed_ns: float = 2_000.0     # per-page OS overhead (PTE update, TLB shootdown)
    demote_blocking: bool = False     # Linux: promotion runs in the fault path (blocking),
                                      # demotion in kswapd/background (bandwidth only)
    pingpong_window: int = 4          # epochs: demote within this of promotion = ping-pong
    writes_stall: bool = False        # True (sim v0.1.0 behaviour): writebacks also add stall time (D-021, F-024)
    placement: str = "first_touch"    # initial placement (D-028): first_touch | random | coldest (adversarial)
    placement_seed: int = 0           # for placement="random"

    def to_dict(self) -> dict:
        d = asdict(self)
        if d["writes_stall"]:   # True omitted: v0.1.0 configs keep their hashes; v0.2.0 hashes differ
            del d["writes_stall"]
        if d["placement"] == "first_touch":   # defaults omitted: configs before D-028 keep their hashes
            del d["placement"]
            del d["placement_seed"]
        return d

    @property
    def copy_ns(self) -> float:
        """Unloaded copy time of one page over the CXL link."""
        return self.page_bytes / self.remote_bw_gbps

    @property
    def mig_cost_ns(self) -> float:
        """C_migration in the lecture's break-even rule (unloaded)."""
        return self.mig_fixed_ns + self.copy_ns

    @property
    def delta_l_ns(self) -> float:
        return self.remote_latency_ns - self.local_latency_ns


def loaded_latency(l0: float, rho: np.ndarray, beta: float, rho_max: float) -> np.ndarray:
    r = np.minimum(rho, rho_max)
    return l0 * (1.0 + beta * r / (1.0 - r))


def window_timing(n_local: np.ndarray, n_remote: np.ndarray, extra_local_bytes: np.ndarray,
                  extra_remote_bytes: np.ndarray, base_latency_ns: float, p: SystemParams,
                  line_bytes: int = 64, iters: int = 6, stall_local: np.ndarray | None = None,
                  stall_remote: np.ndarray | None = None):
    """Solve per-window duration and loaded latencies (fixed point).

    Returns (D, L_local, L_remote, rho_local, rho_remote), arrays over windows.
    stall_local/stall_remote: requests that stall the core (default: all); all requests use bandwidth.
    """
    W = p.window_ns
    N = n_local + n_remote
    b_l = n_local * line_bytes + extra_local_bytes
    b_r = n_remote * line_bytes + extra_remote_bytes
    s_l = n_local if stall_local is None else stall_local
    s_r = n_remote if stall_remote is None else stall_remote
    S = s_l + s_r
    mlp = np.clip(S * base_latency_ns / W, 1.0, p.mlp_max)
    # bandwidth bound: a window cannot be shorter than its bytes allow
    d_min = np.maximum.reduce([np.full_like(N, 0.1 * W, dtype=float),
                               b_l / (p.local_bw_gbps * p.rho_max),
                               b_r / (p.remote_bw_gbps * p.rho_max)])
    D = np.maximum(np.full_like(N, W, dtype=float), d_min)
    for _ in range(iters):
        rho_l = b_l / (p.local_bw_gbps * D)
        rho_r = b_r / (p.remote_bw_gbps * D)
        L_l = loaded_latency(p.local_latency_ns, rho_l, p.beta, p.rho_max)
        L_r = loaded_latency(p.remote_latency_ns, rho_r, p.beta, p.rho_max)
        with np.errstate(invalid="ignore", divide="ignore"):
            L_avg = np.where(S > 0, (s_l * L_l + s_r * L_r) / np.maximum(S, 1), base_latency_ns)
        D_new = np.maximum(W + S * (L_avg - base_latency_ns) / mlp, d_min)
        if np.allclose(D_new, D, rtol=1e-6):
            D = D_new
            break
        D = 0.5 * (D + D_new)   # damped iteration
    rho_l = b_l / (p.local_bw_gbps * D)
    rho_r = b_r / (p.remote_bw_gbps * D)
    L_l = loaded_latency(p.local_latency_ns, rho_l, p.beta, p.rho_max)
    L_r = loaded_latency(p.remote_latency_ns, rho_r, p.beta, p.rho_max)
    return D, L_l, L_r, rho_l, rho_r
