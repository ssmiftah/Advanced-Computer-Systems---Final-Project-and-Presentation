# Architecture & Extension Points

Design goal (D-008): small enough to finish by 2026-12-11, structured so the MICRO'27 extensions are additions, not rewrites. Interface changes must be logged in `decisions.md` and reflected here.

## Pipeline
```
 [Trace sources]                 [Simulator core]                        [Outputs]
 ChampSim LLC-miss dump ─┐
 Synthetic generators ───┼─► MissRecord stream ─► Engine ──► MemoryModel (tiers, queues)
 (future) other sims ────┘                          │  ▲          ▲
                                                    ▼  │          │ migrations
                                                 Tracker ──► Policy ─┘
                                                    │
                                                    └─► Stats ─► results/<exp>/<run>.csv (+config hash)
```

## Stable interfaces (v1)
| Interface | Contract | Why it enables extension |
|---|---|---|
| **MissRecord** | on disk: `[time_ps:u64, word:u64]`, word = `line_addr \| core<<1 \| is_write`, + JSON sidecar (freq, base latency, IPC, commit, patch hash); in memory: `MissTrace(t_ns, addr, is_write, core, base_latency_ns, duration_ns)` — `core` doubles as tenant id | multi-tenant + side-channel studies (M2) need per-tenant attribution |
| **TraceSource** | iterator of MissRecord; metadata (name, instr count, footprint) | add new workloads (GAP, LLM, real-machine traces) without touching the engine |
| **MemoryModel** | `access(rec, tier) → latency`; `migrate(page, src, dst, t) → done_time`; per-tier latency + bandwidth queue; shared link for migrations | swap in a richer DRAM/CXL model, or a closed-loop ChampSim backend (C3/paper) |
| **Tracker** | `observe(page, t)`; `hot_candidates()`; `age()`; config: exact or HW-limited (counter bits, table entries, aging period, replacement) | swap sketch/Space-Saving variants (M5/NeoMem baselines) |
| **Policy** | `on_epoch(t, tracker, mem_state) → [Migration]` (promote/demote list), with budget | new policies = one file; security-aware policies (partitioned/randomized) for M2 |
| **Experiment config** | JSON: workload, tier params, policy, tracker, page size, epoch; config hash in every output row | sweeps are data; reproducible; any result traceable to its config |

## Code map (v0.1.0)
| Module | Role |
|---|---|
| `patches/0001-dram-request-dump.patch` | ChampSim: dump DRAM requests (ROI only) + `CXL_EXTRA_LATENCY_PS` calibration knob |
| `patches/0002-cxl-tier-model.patch` | ChampSim: opt-in closed-loop two-tier model (`CXL_TIER_*` env: policy, capacity, h, offset, threshold, max moves, remote ns, fixed ns, link GB/s, epoch ns; stats JSON at exit, incl. requests by tier × access type and remote-read overlap; optional per-page dump `CXL_TIER_PAGES`); `DEADLOCK_CYCLE` 20000 (C3, D-020, F-024) |
| `scripts/run_closed_loop.sh` | C3 runs → `results/c3_closed/<trace>__<config>.{out,stats.json,tier.json}` |
| `scripts/gen_misstraces.sh`, `make_sidecar.py` | run ChampSim per trace → `results/misstraces/*.bin` + sidecar |
| `sim/tiersim/trace.py` | MissTrace, ChampSim dump loader |
| `sim/tiersim/synthetic.py` | zipf_stable, phase_shift, scan, `hotset_shift` (GUPS-like hot set with shifts and an address-order init pass, D-028) generators; `run_sweep.py` accepts inline args `synthetic:<gen>:k=v,...` |
| `sim/tiersim/trackers.py` (reads_only) | any tracker spec may set `reads_only: true`: the engine feeds it reads only; `Tracker.full_describe()` adds the key to the config (D-022) |
| `sim/tiersim/memory.py` | SystemParams, loaded-latency + window timing (D-009); `placement` first_touch (default, omitted from the hash) / random / coldest + `placement_seed` (D-028); `writes_stall` (default False since v0.2.0) / `stall_local`, `stall_remote`: writebacks use bandwidth only; FK `future_counts` and offline `epoch_counts` count reads only; result column `remote_reads` (D-021) |
| `sim/tiersim/trackers.py` | ExactTracker (optional per-epoch `count_cap`; optional host sampling `sample_period`, `seed` — D-018), HWTracker (set-associative hardware tracker model, numba), CounterTracker (HW counter semantics with one counter per page; optional unbounded / float halving — I-018 ablation, D-016) |
| `sim/tiersim/policies.py` | static, count, recency, breakeven(+h, low-rate dead zone `rate_offset`/`rate_floor` — D-017), bw_throttled, `yield_guard` (do-no-harm gate around any base policy: cohorts of proposed moves credited with realized reads × ε̂·ΔL vs cost after a W-epoch window; shadow moves while closed; options `exposure`, `dedupe`, `backoff` — D-026/D-027), oracle (horizon, reactive, bandwidth-aware `spare_fraction`), `offline` (replays an offline plan — D-019); `REFERENCE_FAMILY`; `plan_moves`. `EpochContext` also carries `epoch_counts()` (dense [pages, epochs] counts, offline only), `demote_cost_ns`, `epoch_reads()` (per-page reads of the epoch just observed) and `remote_stall()` (stall added by the remote tier and remote reads × ΔL, for ε̂) |
| `sim/tiersim/offline.py` | linear-latency placement problem: Lagrangian lower bound + feasible plan (`solve`, `plan_cost`) — D-019 |
| `sim/tiersim/engine.py` | epoch loop, migration accounting, metrics, config hash; `plan.*` columns (lb, ub, gap, iters) for offline plans |
| `sim/tests/` | validation tests |

## Figure conventions (`scripts/analyze.py`, author preference 2026-12-08)
- Vector PDF with embedded TrueType fonts (`pdf.fonttype 42`; IEEE PDF eXpress rejects Type 3).
- Multi-panel figures are one fixed-size PDF per panel (`{name}_a.pdf`, `_b`, …; `SMALL` rc context, constrained layout, no tight bbox, so panels scale identically) combined in LaTeX with `\subfloat` (subcaption); no in-plot titles, the subcaption names the panel.
- Legends above the plot, ≤ 4 columns: `top_legend(ax)` when panels have different series, otherwise one shared strip `{name}_legend.pdf` (`legend_strip`, cropped, included at natural size above the subfigures). No text labels inside the data area.
- Look (author preference 2026-12-09, modeled on M5/ASPLOS'25 print figures, replaces the earlier dataviz-skill web style): Liberation Serif (TrueType, Times-metric; Nimbus Roman is CFF and caused font-type mismatches in the PDF), STIX math for symbols (axis labels such as $N^{*}=C_{\mathrm{mig}}/\Delta L$), closed black frame, inward ticks, light gray horizontal grid only, print palette `SERIES` with one marker per series (`MARKERS`, `_mk(color)`) so lines survive grayscale, ColorBrewer RdBu diverging map with white midpoint. Panels drawn at their printed size (e.g. 1.75 in for quarter-width panels) so text stays ≈7 pt.

## Validation hooks (built in, not bolted on)
- Byte conservation (demand + migration bytes), single-request latency = configured latency, Little's-law check on queue depth.
- Reference: per-point envelope over `REFERENCE_FAMILY` + static + exact-tracker policies (D-014; a single oracle is not a bound, F-014); static policy as the floor.

## Planned extensions (not in course scope)
| Extension | Plugs into |
|---|---|
| Closed-loop ChampSim tier model (C++) — **started** (patch 0002, C3 check on 4 traces; D-020); full backend for all sweeps still future | MemoryModel (backend) + ChampSim patch |
| Multi-tenant pooled CXL, side-channel attack/defense (M2) | MissRecord.core_id, Tracker partitioning, Policy |
| Device-side congestion sensing (M1) | MemoryModel exposes queue state to Policy |
