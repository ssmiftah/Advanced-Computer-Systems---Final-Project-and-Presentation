# Decision Log

Append-only. Each entry: context → decision → alternatives → rationale → consequences. Superseded decisions are marked, not deleted.

---
### D-001 (2026-12-06) Topic: page migration in heterogeneous memory (handout Topic 3)
- **Alternatives:** (A) cost of side-channel-resistant cache replacement (Topic 5); (C) branch-predictor isolation cost (Topic 4); Topics 1, 2, 6.
- **Rationale:** strongest coverage of course lectures (caches 2-1, DRAM/Little's law 2-2, CXL/interconnect 3-1, NUMA/migration/tiering 3-2; Thread 2 tiering); matches instructor's memory-centric focus; ties to user's CHoRD data-placement work.

### D-002 (2026-12-06) Simulator: ChampSim, not gem5
- **Alternatives:** gem5 (SE/FS); pure synthetic Python simulator.
- **Rationale:** gem5 build 1–2+ h, 0.1–0.5 MIPS O3, no built-in migration → too slow for 5-day sweep-heavy study. ChampSim builds in minutes, ~10× faster, standard in cache/prefetch/branch community, public traces.
- **Consequences:** no wrong-path, no OS effects, simplified VM — stated as limitations.

### D-003 (2026-12-06) Repositioned contribution after literature survey
- **Context:** break-even gating already published (ARMS arXiv'25, SOAR/ALTO OSDI'25, UH-MEM CLUSTER'17); contention-aware placement (Colloid SOSP'24); tracker budget partly studied (MemPod HPCA'17, M5 ASPLOS'25).
- **Decision:** C1 (controlled multi-policy vs oracle sweep, isolated hysteresis) + C2 (tracker budget → policy quality) as core; C3 (open vs closed loop) stretch. Policies framed as baselines from prior work.
- **Consequence:** no novelty claim on the policies themselves.

### D-004 (2026-12-06) Project location: `D:\PhD\CourseWork\Adv. Computer Systems\cxl-tiering`
- User choice. D: has ~133 GB free (87 % used) — monitor trace/output size (issues I-006).

### D-005 (2026-12-06) Build for MICRO'27 extension — **PARTLY SUPERSEDED by D-008**
- **Decision:** primary platform = closed-loop two-tier model **inside ChampSim (C++)**, multi-core capable; Python offline replay kept for fast sweeps (and for C3 comparison). Tracker placed device-side (M5/NeoMem as baselines).
- **Alternative:** Python-only open-loop simulator (faster to build, not paper-grade).
- **Cost:** ~1 extra day; offset by demoting LLM-inference workload to a synthetic stress test.

### D-006 (2026-12-06) Dependencies & reproducibility
- ChampSim is **not committed**; `scripts/setup_champsim.sh` clones the pinned commit, applies `patches/*.patch`, builds via vcpkg. All our ChampSim modifications live as patches in this repo.
- Traces **not committed**; `scripts/fetch_traces.sh` downloads the fixed list.
- ChampSim deps via **vcpkg** (documented route); apt `libcli11-dev` is header-only and breaks ChampSim's `-lCLI11` link (I-003).

### D-007 (2026-12-06) Workload set (initial)
SPEC CPU2017 DPC-3 traces: 605.mcf_s-665B, 620.omnetpp_s-874B, 623.xalancbmk_s-700B (irregular/skewed), 602.gcc_s-734B (phases), 619.lbm_s-4268B, 603.bwaves_s-3699B, 649.fotonik3d_s-1176B (streaming — expected migration-hurts regime), 654.roms_s-842B (mixed). Plus synthetic: Zipf-stable, phase-shift, scan, LLM-inference multi-session. GAP graph traces deferred (not on DPC-3 server).
Downloaded 3.7 GB total; SHA-256 in `scripts/traces.sha256`.

### D-008 (2026-12-06) Course-sized contribution, extension-ready architecture (supersedes the platform part of D-005)
- **Context:** user clarified the course project does not need paper-level contribution, but must be extendable toward MICRO'27.
- **Decision:** **Python trace-driven simulator is the primary platform** (fast to build, fast sweeps). ChampSim is used to *produce* LLC-miss traces (small patch). Closed-loop ChampSim tier model is deferred to the paper phase (C3 stays stretch). The simulator is built around stable interfaces — trace record, memory model, tracker, policy, experiment config — documented in [architecture.md](architecture.md), so a closed-loop backend, multi-tenant/security studies, or new policies plug in without rewrites.
- **Kept from D-005:** tenant/core id in the trace record from day one.
- **Benefit:** recovers ~1 day for analysis and report quality.

### D-009 (2026-12-06) Timing model of the Python simulator
- **Decision:** two time scales — policy epochs (default 1 ms) and queueing windows (default 10 µs). Per window and tier: ρ = bytes/(BW·D), loaded latency L = L0·(1+β·ρ/(1−ρ)), ρ capped at 0.95, window stretched if demand exceeds bandwidth. **MLP-limited feedback:** D = W + N·(L_avg − L_base)/MLP, MLP = clip(N·L_base/W, 1, 64) (Little's law on the baseline). Migration = fixed OS overhead + page copy charged to both tiers' bandwidth, spread over the next epoch; placement changes take effect at the next epoch.
- **Alternatives:** per-request discrete-event queue (slower in Python, little gain at this fidelity); pure open-loop replay (I-005 bias); closed-loop ChampSim (deferred, D-008).
- **Rationale:** vectorizable (seconds per million requests), captures bursts/tails at 10 µs granularity, and keeps the lecture's Little's-law / bandwidth-latency reasoning explicit. β, window, and epoch are swept as sensitivity parameters.
- **Validation:** sim/tests/test_validation.py (13 tests: unloaded limits, bandwidth bound, all-local reproduces baseline, all-remote latency, capacity, byte conservation, oracle ≥ static, HW tracker == exact when unconstrained).

### D-010 (2026-12-06) ChampSim baseline calibration: +70 ns read request-path latency
- **Context:** default ChampSim DDR4-3200 gives avg LLC miss latency 172 cycles ≈ 43 ns at 4 GHz; real local DRAM load-to-use ≈ 110 ns (Melody). Traces recorded at 43 ns would force large extrapolation in the MLP feedback model.
- **Decision:** patch adds `CXL_EXTRA_LATENCY_PS` (delay before a read is schedulable; bank timing and bandwidth unchanged); 70 000 ps gives 443 cycles = 110.8 ns on mcf (60 000 → 101 ns; 0 → 43 ns). The all-local configuration of the simulator then corresponds to the recorded baseline.
- **Alternative rejected:** inflating tCAS/tRCD/tRP (would also hold banks busy longer, cutting bandwidth).


### D-031 (2026-12-11) Public GitHub copy generated from the working repository
- **Context:** the author asked that the GitHub repository (https://github.com/ssmiftah/Advanced-Computer-Systems---Final-Project-and-Presentation) leave out the report, which is submitted separately, and the AI-use note's open items, while the working copy keeps both so work can continue.
- **Decision:** `scripts/export_public.sh` builds the public copy from the committed HEAD into `../cxl-tiering-public` (its own git repository): it drops `report/` and the "Open items for the author" section of `docs/ai_use.md`; everything else is identical. The working repository stays the single source; the public copy is regenerated, never edited.
- **Alternative rejected:** a long-lived public branch (would need the removals re-applied on every merge and would carry the removed files in its history).

### D-030 (2026-12-09) Submission repository limited to the evaluated study; AI-use statement restructured
- **Context:** the author asked that the repository contain only what the course submission evaluates, and that the AI-use note describe what the assistant did and how it was directed rather than a dated log.
- **Decision:** components outside the evaluated scope were moved out of the repository (archived beside it, not deleted); their decision (D-012), findings (F-009, F-010) and issues (I-008, I-015) were removed from the logs at the author's request, an exception to the append-only rule. `docs/ai_use.md` is now a structured statement (division of work, how the author directed the assistant, verification, errors caught, open items); the paper's AI paragraph follows it.
- **Consequence:** the git history still contains the removed files until the history is rewritten or a fresh history is pushed (to decide before the GitHub upload).

### D-029 (2026-12-08) E6c: second held-out set; predictions frozen before simulation
- **Context:** after the first held-out round (F-033/F-034) two results are post-hoc: the guard's back-off variant v4 (D-027) and the observation that cont_share separates winners. The author asked for a second held-out round to test them.
- **Traces (selected by rule, before any data):** five memory-intensive SPEC CPU2006 benchmarks with no CPU2017 counterpart in our sets, each at its first SimPoint listed on the DPC-3 server — 433.milc-127B, 450.soplex-247B, 459.GemsFDTD-1169B, 462.libquantum-1343B, 482.sphinx3-1100B — and the first unused listed SimPoint of three used CPU2017 benchmarks — 619.lbm_s-2676B (training class: dense streaming), 627.cam4_s-573B (guard worst case in round 1), 607.cactuBSSN_s-3477B (round-1 class-rule miss). List `scripts/traces_holdout2.txt`; same miss-trace settings; E5 grid; sweep `c1_holdout2` (static, count t=2 ≤256, four break-even variants, guard v4 around break-even h=0.5 δ=0.5 and around count, reference).
- **Predictions (scored automatically by `analyze.py c1_holdout2` → `results/tables/c1_holdout2_scorecard.csv`):**
  - **P1:** ε·Y > N* agrees with win/lose on ≥ 90 % of online runs; Y > N* alone ≥ 85 % (unchanged from D-025).
  - **P2:** max spread of penalty recovered across ΔL at equal N* ≤ 0.05 (reactive reference), ≤ 0.15 (online break-even variants) (unchanged).
  - **P5′ (guard v4 = `guard W8 ε bo [break-even h=0.5 δ=0.5]`):** SPEC geomean ≤ 1.00 at every (local, ΔL, C_fix) point; worst single run ≤ 1.07; share of its runs > 1.02 ≤ 3 %. These thresholds equal v4's round-1 held-out result (0 points, 1.063, 2.1 %), so this is a replication test; the D-025 "no run > 1.02" target is not re-asserted because round 1 showed it fails on very short traces.
  - **P6 (class rule v2, `analyze.class_v2`):** refit on all 16 known traces (24/24 training cells, 22/24 round-1 cells). Rule, in order: reads/µs < 1 → N/N/N; reads/µs ≥ 30 → Y/Y/Y; φ0 < 0.15 → N/N/N; cont_share ≥ 0.35 → Y/Y/Y; (cont ≥ 0.13 and φ0 ≥ 0.4) or (cont ≥ 0.05 and φ0 ≥ 0.6) → N/Y/Y; φ0 ≥ 0.6 → N/N/Y; else N/N/N (W at local 10/25/50 %, same outcome definition as D-025). Pass: ≥ 18 of 24 cells correct **and** strictly more than always-N.
  - P3 (φ_react ranking) is not re-tested (it failed in round 1 and is not used); the D-025 class rule (P4) is reported for comparison only.
- **Alternatives:** re-use round-1 traces with leave-one-out (not independent); more traces (machine time, I-019).
- **Consequences:** WL names with suffix †; `scripts/run_holdout2.sh` (detached: download, miss traces, signatures, sweep, analysis). Whatever the outcome, results go to F-038 as scored; changes made after seeing them are post-hoc.

### D-028 (2026-12-08) E7: hot-set-shift microbenchmark and bad initial placement (regimes where the literature sees wins)
- **Context:** the related-work survey (related_work.md §5) shows that papers reporting large wins (NeoMem, TPP, Memtis, HybridTier) use 10–100+ GB footprints, minute-long runs and often degraded first-touch placement, and evaluate on GUPS-style hot-set microbenchmarks (HeMem, ARMS, Colloid, NOMAD); papers finding that migration loses (SOAR/ALTO, NOMAD, MTM, Nimble) match our SPEC results. Our study lacked both test types, so it could not show that the same framework (N*, ε·Y > N*) explains both camps.
- **Decision:** (E7a) generator `synthetic.hotset_shift`: 90 % of requests uniformly to a hot set of 10/25/50 % of a 10 K-page footprint (fits / equals / exceeds local 25 %), hot set re-drawn 0/1/8 times, ~100 vs ~1000 epochs (amortization horizon), GUPS-like init pass in address order (first touch unrelated to hotness); `c1_hotset`, C_fix 0/0.5/2/10 µs, ΔL 140 ns. (E7b) `SystemParams.placement` = first_touch (default, omitted from hashes) / random (NOMAD-like) / coldest (adversarial bound: least-accessed pages start local); `c1_placement` on all 16 SPEC traces (training + held-out), local 25/50 %, C_fix 0.5/2 µs; outcome both vs static with the same placement and vs first-touch static. Policies: static, count (t=2, ≤256), break-even h=0.5 δ=0.5, guard v4 (D-027), D-014 reference.
- **Expectation (stated before results):** migration pays where ε·Y > N*: fitting hot sets, long horizons and bad placement raise Y; exceeding hot sets with frequent shifts do not. The guard should follow the reference's sign.
- **Alternatives:** contention/antagonist model (needs a load-dependent ΔL; left for future work); capacity extremes 6 %/67 % (cheap, not chosen for time).

### D-027 (2026-12-08) Yield guard fix: stop crediting reversed moves and repeated shadow proposals (post-hoc)
- **Context:** preliminary held-out run (`c1_holdout_prelim`, 7 of 8 traces): the D-026 guard kept the geomean ≤ static at all 54 points but lost 1.095 on cam4 at local 10 % (P5 worst-case clause failed). Cause: 81 % of the base policy's demotions there are ping-pong; a cohort kept crediting reads of pages a later proposal had already demoted, so the guard saw yield that did not exist and opened.
- **Decision:** option `dedupe` on `yield_guard`: a promoted page earns only until a later proposal demotes it (a demoted page costs only until it is re-promoted); while the gate is closed a page already in a live cohort is not added again (one shadow move per page); every executed move is still recorded and charged. Off by default (D-026 configs/hashes unchanged). Same window/decay/ε settings as D-026.
- **Validation protocol:** acceptance is judged on the **training** traces only (`c1_guard_v2`). The held-out result (`c1_holdout_v2_prelim` / `c1_holdout_v2`) is reported as **post-hoc**, because the fix was motivated by held-out data; it is not counted as an out-of-sample test of P5.
- **Alternatives:** track a full shadow placement (exact counterfactual, but costs a second capacity simulation per epoch); a ping-pong penalty term (adds a tuned constant).

### D-026 (2026-12-08) Yield guard: a do-no-harm gate built from the rule ε·Y > N* (E6b)
- **Context:** no online policy beats static on average (F-025, F-027); F-031 says a move pays iff ε·Y > N*. Y and ε are observable online, so the rule can gate migration instead of only explaining it.
- **Decision:** policy `yield_guard` (sim/tiersim/policies.py) wraps any reactive base policy. Every epoch the base proposes moves; each proposal is a cohort whose promoted pages' reads (saved) minus its demoted pages' reads (lost) are counted for `window` epochs, whether or not the moves were executed (shadow moves). Matured cohorts add net reads·ε̂·ΔL to a decayed benefit and their migration cost to a decayed cost (decay per epoch); moves execute only while benefit > cost (closed until the first cohort matures). Reads come from exact per-page read counts (`ctx.epoch_reads`, e.g. sampled loads); ε̂ = decayed (stall the remote placement added vs. all-local) / (remote stalling requests·ΔL) (`ctx.remote_stall`, what a stall-cycle counter attributed to CXL would give). Base: break-even h = 0.5 δ = 0.5. **Frozen before any held-out data (D-025):** primary `window 8, decay 0.9, exposure on` ("guard"); variants `window 16, decay 0.95, exposure on` and the primary gate around count (t = 2, ≤ 256/ep).
- **Tuning (training traces only, local 25/50 % × C_fix 0/0.5/2 µs, 48 cells):** window 4 with tracker counts opened on fotonik3d (writebacks credited as reads) → read counts; window 4 lost all wins (benefit truncated) → 8/16; window 16 without ε opened on lbm at 2 µs (Y ≈ 60 > N*, but ε ≈ 0.1) and lost 1.36 → ε̂. Result for the primary: worst cell 1.004 (unguarded break-even h = 0.5 δ = 0.5: 1.379), geomean 0.966/0.996/1.000 (25 %) and 0.973/0.999/1.000 (50 %) at 0/0.5/2 µs vs unguarded 0.987/1.016/1.084 and 0.976/0.997/1.063.
- **Alternatives:** a static N* threshold per workload class (needs offline profiling); putting ε̂ into the base break-even rule (changes which pages move, not whether; left for later); loaded ΔL (no effect in dev runs).
- **Consequences:** EpochContext gains `epoch_reads` and `remote_stall` callables (engine computes them lazily; existing policies and config hashes unchanged). Evaluated on training and held-out traces in the E6 sweeps.

### D-025 (2026-12-08) E6a: held-out validation of the E5 generalization (predictions frozen before simulation)
- **Context:** F-030…F-032 were derived from the same 8 traces they explain; the author asked whether the insight is general.
- **Decision:** 8 held-out DPC-3 traces (`scripts/traces_holdout.txt`): five benchmarks not used so far (607.cactuBSSN_s-2421B, 621.wrf_s-575B, 627.cam4_s-490B, 628.pop2_s-17B, 657.xz_s-3167B) and other SimPoints of three used ones (602.gcc_s-2226B, 605.mcf_s-1554B, 620.omnetpp_s-141B). Same miss-trace settings (20 M warm-up, 200 M instructions) and the E5 grid (`c1_holdout`). Predictions, fixed now:
  - **P1 (rule):** ε·Y > N* agrees with win/lose on ≥ 90 % of held-out online runs (training 93.7 %); Y > N* alone ≥ 85 %.
  - **P2 (collapse):** max spread of penalty recovered across ΔL at equal N* ≤ 0.05 for the reactive reference and ≤ 0.15 for online break-even variants (training 0.035 / 0.12).
  - **P3 (trace-only potential):** φ_react(N*) ranks the held-out workloads' reactive-reference recovered fraction with Spearman ρ ≥ 0.5 (training 0.68–0.77).
  - **P4 (trace-only class → online outcome):** features φ0 = φ_react(0), cont = cont_share, rpu = reads/µs (`workload_signature.py`). Class: φ0 < 0.15 burst-then-dead; else rpu ≥ 30 dense streaming; else φ0 ≥ 0.6 and cont ≥ 0.05 skewed reuse; else φ0 ≥ 0.6 periodic reuse; else mixed. Outcome W(local) = the better of break-even h = 0.5 and h = 0.5 δ = 0.5 is < 0.98 × static at some (ΔL, C_fix). Predicted W at local 10/25/50 %: burst-then-dead N/N/N; dense streaming Y/Y/Y; skewed N/Y/Y; periodic N/N/Y; mixed N/N/N. Reproduces 24/24 training cells (by construction); baseline "always N" 16/24 (corrected from 15 when the check was scripted, before held-out results). Scored on the 24 held-out cells against the same baseline.
  - **P5 (guard, D-026):** the primary guard is never worse than static by more than 2 % on any held-out run and has SPEC geomean ≤ 1.00 at every (local, ΔL, C_fix).
- **Alternatives:** leave-one-out on the 8 training traces (the classes were built from all 8); more traces (download + ChampSim time, I-019).
- **Consequences:** `fetch_traces.sh` and `gen_misstraces.sh` take `TRACE_LIST`; checksums for the held-out traces are recorded on first download (`scripts/traces_holdout.sha256`; the server publishes none). Held-out miss traces go to `results/misstraces/` alongside the training ones; `workload_signature.py` covers both.

### D-024 (2026-12-08) E5: generalize the results across system specifications by dimensional analysis
- **Context:** the author noted that the results read as specific to one system (ΔL = 140 ns, 2 µs, 20 GB/s); one-at-a-time sensitivity (c1_sensitivity) shows directions, not a law.
- **Decision:** reduce the system to the break-even number N* = C_mig / ΔL (C_mig = C_fix + page / BW) plus local capacity, and test whether outcomes depend on the system only through them. E5 sweeps `c1_system_space` (CXL latency 170/250/400 ns × C_fix 0–5 µs × local 10/25/50 %, 9702 runs) and `c1_bw_space` (10/20/40 GB/s × C_fix 0/0.5/2 µs × local 10/25 %, 3267 runs). Outcome metric for the collapse: fraction of the tiering penalty recovered, (T_static − T)/(T_static − T_all-local), which is dimensionless (runtime vs static is not: at fixed N* the saving scales with ΔL). Decompose each run into yield Y (remote reads saved per promotion) and latency exposure ε (static − all-local time per remote read per ΔL). Workload signature from the traces alone (`scripts/workload_signature.py`).
- **Alternatives:** a full factorial over all system parameters (too many runs on a shared machine, I-019); fitting a regression model (less interpretable than the break-even identity).
- **Consequences:** analysis handlers `c1_system_space`, `c1_bw_space` (+ yield tables/figure); new script `workload_signature.py`; findings F-030…F-032.

### D-023 (2026-12-08) Final experiments E2–E4 to close the verdict
- **Context:** after F-025/F-026, reactive migration loses on average at every OS-level cost tested (≥ 0.5 µs). Open questions for the verdict: (a) is the loss from the cost of a move or from bad prediction? (b) does the tracker budget answer change where migration comes closest to paying? (c) do the few open-loop wins (gcc/xalancbmk at h = 0.5, lbm at cost 0) hold in closed loop?
- **Decision:** E2 `c1_crossover` (c1_main policies × local 10/25/50 % × fixed cost 0/0.1/0.25/0.5 µs, exact tracker, 2288 runs); E3 `c2_tracker_lowcost` (c2_tracker grid up to 64K entries + break-even δ = 0.5, local 10/25 % × cost 0/0.1 µs); E4 five ChampSim closed-loop runs (`scripts/run_closed_loop_e4.sh`): gcc 50 % h = 0.5, xalancbmk 25 % h = 0.5 (both 2 µs, with their static baselines), lbm 25 % h = 0.5 at fixed cost 0.
- **Alternatives:** a cost sweep at 25 % only (would not show the capacity dependence); more closed-loop runs (≈ 1 h each on a shared machine, I-019).
- **Consequences:** two new sweep specs and analysis handlers (`c1_crossover`, `c2_tracker_lowcost`), added to `run_all_sweeps.sh`; E4 outputs in `results/c3_e4/`.

### D-022 (2026-12-08) Reads-only tracker option to test "writebacks make pages look hot"
- **Context:** report v2 claimed (regime 3, takeaway 3) that trackers counting writebacks promote write-dominated pages (fotonik3d, lbm). Untested.
- **Decision:** tracker spec key `reads_only` (any tracker): the engine feeds the tracker only read requests; in `full_describe()` (config hash) only when set; label suffix " reads". Sweep `configs/sweeps/c2_readsonly.json` (940 runs): exact, HW 64K/8b/A1, HW 16K/6b/A1, each all vs reads-only; break-even (h 0/0.5, δ 0.5), BW-throttled, count ≤256; 0.5 and 2 µs. Plus `scripts/burst_profile.py` (share of reads after a page's first read-epoch). Reads-only trackers are not part of the reference envelope (which uses the plain exact tracker).
- **Alternatives:** test only in closed loop (slower; the open-loop result was already decisive).

### D-021 (2026-12-08) Writebacks consume bandwidth but do not stall the core (`writes_stall`)
- **Context:** C3 (F-024): the open-loop timing model charged every DRAM request, including LLC writebacks, the loaded-latency penalty; ChampSim (and real cores) post writebacks without stalling. On streaming workloads, migration mostly turns remote writebacks into local ones, so the model credited gains that do not exist.
- **Decision:** `SystemParams.writes_stall` (default True = old behaviour, omitted from `to_dict` so existing config hashes and results are unchanged). False: `window_timing` takes stall counts (reads only) for the latency/MLP term, and all requests for bandwidth/utilization. Test `test_writes_do_not_stall_when_disabled`. Whether it becomes the default for the C1/C2 sweeps is pending the user's decision.
- **Alternatives:** per-request MLP from the trace (no dependency info in the miss trace); dropping writes from the trace (would lose their bandwidth and their effect on hotness counts, which hardware trackers do see).
- **Update (same day, user chose "re-run all"):** default is now `writes_stall=False` (sim v0.2.0). For consistency, the future-knowledge policies (`future_counts`) and the offline bound (`epoch_counts`, `analyze.linear_cost` via new result column `remote_reads`) count only stalling requests; trackers and online policies still see every request (hardware sees writebacks). v0.1 results kept in `results/writes_stall_v0.1/` (re-analyzed after I-021).
- **Lost:** RFO (store-miss) reads still stall fully; ChampSim overlaps them (lbm), so lbm stays optimistic.

### D-020 (2026-12-07) C3 closed-loop check: ChampSim tier model (patch 0002), 4 traces × 7 configs
- **Context:** user chose to attempt C3 (open-loop replay bias, I-005) with 4 days left.
- **Decision:** `patches/0002-cxl-tier-model.patch` adds an opt-in two-tier model to ChampSim's memory controller (env `CXL_TIER_*`): first-touch into the same page capacity as the Python run, +140 ns for remote reads after a 20 GB/s FIFO link (copies take their share for the next epoch), 1 ms epochs, exact EWMA tracker, static / break-even (h, δ) / count policies mirroring `plan_moves`. Blocking promotion cost is added afterwards (as the Python engine does). `DEADLOCK_CYCLE` 500 → 20000 because an all-remote miss idles the whole system longer than 500 ticks (abort threshold only; baseline cycles unchanged, checked). Traces gcc, lbm, omnetpp, fotonik3d (failure, bandwidth, dead-zone and gain cases; the fastest runs) × {static, all-remote, break-even, h = 0.5, count ≤256 @ 2 µs; break-even, δ = 0.5 @ 0.5 µs}. Python side = `configs/sweeps/c3_python.json`.
- **Alternatives:** full closed-loop backend for all sweeps (too slow: 15–70 min per run); link queue as M/M/1 like the Python model (rejected: a FIFO link is the physical model, and C3 should test the Python abstraction, not copy it).
- **Lost:** the closed-loop queue model differs from the Python one, so differences mix feedback and queue-model effects; reported as such.

### D-019 (2026-12-07) Offline reference by Lagrangian relaxation in the linear-latency model
- **Context:** the reference is a heuristic envelope (D-014); the report lists "optimal offline bound" as missing.
- **Decision:** `sim/tiersim/offline.py` solves min Σ n·ΔL·(remote) + C_mig·promotions + C_copy·demotions s.t. per-epoch capacity, by Lagrangian relaxation (per-page 2-state DP vectorized over pages, projected subgradient with Polyak steps) → a lower bound in that model; a feasible plan by capacity repair (greedy, and ranking by Lagrangian marginal value, which cut the gcc gap from 27 % to 6 %). Reactive (promote only pages accessed last epoch) and prefetching variants. The plan is replayed in the simulator as policy `offline`; the reactive plan joins the D-014 reference envelope automatically (exact-tracker policy), the prefetching one does not. The linear cost of any run is recomputed from its result row (`analyze.linear_cost`) and compared with the bound.
- **Alternatives:** LP/ILP solver (no solver installed; 10 M variables do not fit the shared machine's free RAM); min-cost flow on intervals (O(E²) arcs per page).
- **Lost:** the bound holds in the linear model only (no queueing, MLP overlap or copy-bandwidth effect), so it does not bound simulated runtime.

### D-018 (2026-12-07) Sampled hotness signal as a tracker option
- **Decision:** `ExactTracker(sample_period=k, seed)`: count every k-th DRAM request (periodic over the stream, random phase, carried across epochs), scale by k; PTE-accessed-bit state (`last_seen`) stays exact. k = 4…4096, 3 phases each, vs exact and a 64K-entry HW tracker (`configs/sweeps/c2_sampling.json`). Sampling DRAM requests (not loads) is the natural unit of this trace and is close to PEBS on LLC-miss events.
- **Lost:** no sampling overhead (interrupt cost) is charged; real sampling would do worse.

### D-017 (2026-12-07) Low-rate dead zone as a break-even parameter (F-020 follow-up)
- **Decision:** `BreakEven(rate_offset=δ, rate_floor=r0)` transforms the rate estimate before use, for candidates and victims alike: soft r → max(r − δ, 0) (what integer halving does) and hard r → 0 below r0. Inherited by BW-throttled. Only non-default values enter `describe()`, so earlier config hashes are unchanged. Sweep `configs/sweeps/c2_deadzone.json` (δ ∈ {0.25, 0.5, 1, 2}, r0 ∈ {0.5, 1, 2, 4}, h ∈ {0, 0.5}, exact and 64K HW tracker, 0.5/2 µs).
- **Alternatives:** dead zone on candidates only (deferred; F-021 shows victim zeroing is what hurts at large r0).

### D-016 (2026-12-07) I-018 tested by a tracker ablation ladder, not only a capped exact tracker
- **Context:** I-018 proposed an exact tracker with a capped per-epoch count. But the HW tracker differs from exact EWMA in four ways: aging form (A), saturation, finite table, and integer truncation of the halving. A cap test alone could not attribute the gap.
- **Decision:** add `CounterTracker` (HW counter semantics, one counter per page; optional unbounded counter and float halving) and `ExactTracker(count_cap=…)`. Sweep `c2_ablation`: exact, exact+cap (2^b−1, b = 2…8), counter (b = 3/4/6/8/∞, A = 1/4, ∞ also with float halving), HW (16 K/64 K/128 K entries, b = 6/8, A = 1/4); break-even h = 0/0.5; 0.5 µs and 2 µs.
- **Validation:** unit tests prove the ladder's rungs are what they claim: HW without evictions == CounterTracker bit for bit; unbounded A = 1 counter with float halving == exact EWMA; truncating version within 0.5 of it.
- **Consequences:** F-019 refuted, F-020 recorded. One extra sweep (2 020 runs, ~3 min with 8 workers).

### D-015 (2026-12-06) Target machine for the move: Rocky Linux; pin Python packages
- **Context:** the user is moving the project to a Rocky Linux system. Rocky uses dnf, and its default python3 (3.9/3.6) is too old for the numpy/pandas versions used.
- **Decision:** add `scripts/setup_system_rocky.sh` (dnf + CRB/PowerTools + python3.12, with gcc-toolset-13 on Rocky 8); `setup_python.sh` selects an interpreter ≥ 3.11 and installs `requirements.lock` (exact reference versions), falling back to `requirements.txt`. The move package carries code with git history, plus the traces and miss traces, so the new machine needs ChampSim only to regenerate data.
- **Alternatives:** containerize (Apptainer/Docker): more reproducible, but more setup and not needed for a 5-day horizon; conda env: viable fallback when there is no root.
- **Consequences:** Ubuntu/WSL instructions remain valid (§2); environment.md §2b documents Rocky.

### D-014 (2026-12-06) Reference = envelope over a future-knowledge family (fixes I-016); C2 at two migration costs (fixes I-017)
- **Context:** the single greedy 4-epoch oracle lost to static on lbm and to heuristics on fotonik3d (F-014), so "% of oracle gap" was meaningless; at the default 2 µs cost nothing pays, so C2 could not rank trackers (F-015).
- **Decision:** (1) `Oracle` gains `spare_fraction` (copy budget limited to spare CXL bandwidth, with loaded ΔL). (2) `REFERENCE_FAMILY` = reactive H ∈ {4,16,64} × {unlimited, bandwidth-aware} + prefetching H ∈ {4,16} × same; sweeps add it with `"reference": true` (exact tracker only). (3) analyze.py: "oracle (reactive)" = per-point best of static + reactive variants; "oracle (prefetch)" = best of all variants; the **reference for gap_closed** = per-point best of static, reactive variants and every exact-tracker online policy, so it is never beaten by anything it is compared with. Which variant wins is tabulated (`<sweep>_fk_winners.csv`). (4) `c2_tracker` runs at `mig_fixed_ns` ∈ {2000, 500}.
- **Alternatives:** an optimal offline solver (ILP / min-cost flow over epochs) — exact but too large for 10⁴–10⁵ pages × 200 epochs in the time left; report vs-static only (loses the "how much is left" question).
- **Rationale:** an envelope is an honest empirical bound ("best known"), cheap, and needs no claim of optimality. Including online policies keeps gap_closed ≤ 1.
- **Consequences:** report wording must say "best-known reference", not "optimal". An ILP bound is a paper-phase extension.

### D-013 (2026-12-06) Tracker hardware cost evaluated in simulation only
- **Context:** keep the course scope to what the simulator can evaluate end to end.
- **Decision:** C2 is evaluated **in simulation only**: the Python `HWTracker` (set-associative, saturating counters, halving) sweeps entries × counter bits × aging, and hardware cost is reported as **storage bits**.
- **Lost:** logic-area and timing numbers for the tracker.

### D-011 (2026-12-06) Promotion blocking, demotion asynchronous
- **Context:** sanity sweep showed runtime dominated by fixed per-migration overhead when every migration blocks.
- **Decision:** model Linux behavior — promotions happen in the NUMA-hint-fault path (blocking `mig_fixed_ns`), demotions in kswapd (bandwidth only). `demote_blocking=True` restores the conservative variant for sensitivity.
