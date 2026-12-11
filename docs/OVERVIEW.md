# Project Overview: start here on a new machine

*Snapshot as of 2026-12-06. For live state read [STATUS.md](STATUS.md); for the detail behind any claim, follow the D-/F-/I- numbers into [decisions.md](decisions.md), [findings.md](findings.md) and [issues.md](issues.md).*

## What this project is
ECSE 4320/6320 (RPI, Prof. Tong Zhang) Track B research project. It is a solo project, due **2026-12-11**, and the deliverables are a report and a GitHub repo. It has to be extendable into a MICRO'27 paper later, but the course version only needs a course-sized contribution (D-008).

**Topic:** hot-page migration between local DRAM and CXL-attached memory. The lecture rule is to *migrate a page iff N·(L_remote − L_local) > C_migration*. That rule assumes the access count N is known, the cost C is fixed, and pages don't ping-pong. We measure what happens when none of these holds.

**Research questions** (full text in [objectives.md](objectives.md)):
- **C1: When does migration pay?** We compare static, access-count, recency, break-even (with hysteresis) and bandwidth-throttled policies against a future-knowledge reference. The sweep covers local capacity, CXL latency and bandwidth, migration cost, page size and epoch length.
- **C2: How much tracker hardware is enough?** A hardware hotness tracker (set-associative, saturating counters, periodic halving) is modelled in the simulator. We sweep entries × counter bits × aging period and report policy quality against storage in KiB. C2 is **simulation-only**.

## How it works (pipeline)
```
SPEC CPU2017 traces ──► ChampSim (pinned 5f0be14 + patches/0001) ──► DRAM miss traces
  (traces/, 3.5 GB)       +70 ns calibration, dumps every DRAM request    (results/misstraces/, 425 MB)
                                                                              │
configs/sweeps/*.json ──► scripts/run_sweep.py ──► sim/tiersim (Python two-tier simulator)
                                                    epoch policies, queueing model, migration cost
                                                                              │
                          scripts/analyze.py ◄── results/<sweep>/results.csv ─┘
                          → results/figures/*.png|pdf, results/tables/*.csv
```
- **Simulator** (`sim/tiersim`):
  - Open-loop replay with MLP-limited timing feedback (D-009).
  - 1 ms policy epochs and 10 µs queueing windows.
  - Loaded latency follows L0·(1 + β·ρ/(1−ρ)).
  - Promotions block; demotions are asynchronous (D-011).
  - 21 validation tests.
- **Reference** (D-014): the per-point best of
  - static placement;
  - a family of future-knowledge policies, looking 4, 16 or 64 epochs ahead, each with and without a bandwidth budget;
  - every online policy.

  It never loses to static. The reported metric is "gap closed", the fraction of the reference's gain over static that a policy captures (geomean-based).

## Results (final; full answer in [VERDICT.md](VERDICT.md))
Superseded numbers from before the timing-model fix (D-021) are kept in `findings.md`, marked as superseded.

| Question | Answer | Evidence |
|---|---|---|
| General (any system) | **Outcome depends on the system only through N* = C_mig/ΔL and capacity; a run pays iff ε·Y > N*** (Y = remote reads saved per move, ε = latency exposure; 94 % of runs). Four workload classes: periodic reuse (Y < 0), burst-then-dead (Y ≈ 0–3), dense streaming (high Y, low ε), skewed reuse (Y rises with N*: cheaper migration hurts). | F-030, F-031, F-032 |
| Generalization (E6, E7) | **ε·Y > N* held on 8 held-out traces with predictions frozen in advance (96.6 %); the N* collapse held; trace-only predictors of who wins did not.** A yield guard that applies the rule online keeps every tested system at or below static on average (worst trace 1.016 training, 1.095 held-out). Large published wins reappear with a stable hot set that fits + long runs (up to 39 %) or a poor initial placement (up to 12 % over same-placement static, still slower than first-touch static). N* itself is prior work (M5). | F-033–F-037 |
| C1 — when does migration pay? | **Reactive 4 KB migration does not pay on average at any cost we tested, and is at best break-even when free.** At defaults, best online is 1.108× static against a reference of 0.957×. At cost 0 the best online is 0.99–1.01×. Prediction is the limit: most of the headroom is on burst-then-dead pages that only pre-first-access placement can capture. Per-workload wins exist (gcc at 50 %: 0.92×, closed loop). | F-025, F-026, F-027, F-029 |
| C2 — how much tracker? | **16K entries × 4-bit, aging every 4 epochs, plus a dead zone (≈ 82 KiB) is enough; more hardware adds nothing.** It beats exact counting because its coarseness filters low-rate pages (truncation acts as a dead zone). The counter-width bound predicts the saturation cliff exactly. At cost 0 it is 0.978× open-loop, ≈ break-even after the closed-loop correction. | F-015, F-018, F-020, F-025, F-028 |
| C3 — does open-loop change the answer? | **Yes.** Charging writebacks as stalls reversed the C1 answer, and was fixed (D-021). Open-loop replay remains optimistic where remote reads overlap (xalancbmk 0.93 → 1.03 closed loop). | F-024, F-029, I-022 |

## What's left (see STATUS.md "Next steps")
1. ~~I-018~~ done 2026-12-07 (F-020).
2. ~~Report draft~~ done (v3; the report is submitted separately, not in this repository); author review pending.
3. AI-use note (`docs/ai_use.md` → README), README polish, then push to GitHub and submit.

## Moving to another machine
**In git:** code, patches, configs, docs, sweep results, figures and tables. **Not in git** (gitignored):
| Item | Size | Get it back by |
|---|---|---|
| `traces/*.xz` | 3.5 GB | copy the folder, or run `bash scripts/fetch_traces.sh` (downloads and checks SHA-256) |
| `results/misstraces/` | 425 MB | copy the folder (fastest), or rebuild ChampSim and run `scripts/gen_misstraces.sh 20000000 200000000 8` (~75 min on 8 cores) |
| ChampSim build | — | `bash scripts/setup_champsim.sh` (builds at `~/champsim-cxl`) |
| Python venv | — | `bash scripts/setup_python.sh` (creates `~/.venvs/cxl-tiering`) |

**Package:** `bash scripts/make_move_package.sh [out_dir] [claude_memory_dir]` builds a code archive (with git history), a data archive (traces and miss traces), an optional copy of the Claude memory notes, `SHA256SUMS` and `UNPACK.md`. By default it writes to `../cxl-tiering-package/`.

**Steps:**
1. **The repo has no remote yet.** Either copy the whole `cxl-tiering/` folder, or create a GitHub repo and push (`git remote add origin …; git push -u origin main`). The course needs a GitHub repo anyway.
2. On the new machine (**Rocky Linux**): run `bash scripts/setup_system_rocky.sh` (dnf packages and Python 3.12; needs sudo; see [environment.md §2b](environment.md)), then `bash scripts/setup_python.sh` and `bash scripts/setup_champsim.sh`. The data archive replaces `fetch_traces.sh` and `gen_misstraces.sh`. On Ubuntu/WSL use the apt line in §2 instead.
3. Check the setup: `~/.venvs/cxl-tiering/bin/python -m pytest sim/tests -q` should report 29 passed. Then `bash scripts/smoke_check.sh` should finish in seconds. Optionally run `bash scripts/run_all_sweeps.sh` (~65 min on 8 cores), which should reproduce the CSVs in `results/`.
4. Update [environment.md §1](environment.md) with the new machine, and add a journal entry.

**Gotchas:**
- Keep `.gitattributes` (LF line endings). On Windows, shell scripts break under WSL otherwise.
- If the repo path contains spaces, ChampSim must be built outside the repo. The setup script already does this (I-011).
- On Windows, call WSL from PowerShell through a script file, not from Git Bash (I-002). On Rocky this does not apply: run the `.sh` scripts directly.
- Rocky's default `python3` is too old (3.9). The venv must be built with python3.12 (or 3.11), which `setup_python.sh` picks automatically.
- Claude's memory notes live under `C:\Users\<user>\.claude\` and **do not move with the repo**. Everything a new session needs is in `CLAUDE.md` and `docs/`. Tell it to read this file and `docs/STATUS.md` first.

## Repo map
| Path | Contents |
|---|---|
| `CLAUDE.md` | working rules (docs are updated with every change) |
| `docs/` | this overview, STATUS, objectives, decisions (D-001…D-014), findings (F-001…F-019), issues, environment, architecture, journal, related work, AI use |
| `sim/tiersim/` | simulator: `trace`, `synthetic`, `memory`, `trackers`, `policies`, `engine`; tests in `sim/tests/` |
| `scripts/` | setup, trace generation, sweep runner, analysis, diagnostics (`inspect_c1.py`, `reuse_profile.py`) |
| `configs/sweeps/` | `c1_main`, `c1_hysteresis`, `c1_sensitivity`, `c2_tracker`, `smoke` |
| `patches/` | ChampSim DRAM-request dump and latency calibration |
| `results/` | raw CSVs per sweep, `figures/`, `tables/` (miss traces gitignored) |
