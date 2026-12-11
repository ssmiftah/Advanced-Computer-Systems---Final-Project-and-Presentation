# Verdict on the research questions

**Date:** 2026-12-08 · **Evidence:** sim v0.2.0, all sweeps re-run (F-025), E2–E4 (D-023), E5 system space (D-024, F-030–F-032), E6 held-out validation and yield guard (D-025–D-027, F-033/F-034), E6c second held-out round (D-029, F-038), E7 hot-set shift and initial placement (D-028, F-035/F-036), C3 closed-loop runs (F-024). **Scope:** single-core, 8 SPEC CPU2017 training traces + 16 held-out traces in two rounds of 200 M instructions each, synthetic hot-set traces, two-tier DRAM + CXL, 1 ms epochs, idealized OS signals (see report, Limitations).

**Metric:** runtime relative to first-touch static placement, as a geomean over SPEC. Below 1 means migration helps. "Reference" is the envelope over future-knowledge policies (D-014). The "prefetching reference" may also promote a page before its first access.

---

## The general insight (system-independent; E5, D-024)

The study used one default system (ΔL = 140 ns, C_fix = 2 µs, 20 GB/s, 1 ms epochs), but its outcomes do not depend on those values individually. E5 swept CXL latency, migration cost, link bandwidth and capacity (12,969 runs).

**1. The system reduces to one number, plus capacity.**

  N* = C_mig / ΔL, where C_mig = C_fix + page / BW_link

N* is the number of remote reads a page must still receive after it is moved, to repay the move.
- Three CXL latencies (ΔL 60/140/290 ns) give the same *fraction of the tiering penalty recovered* at the same N*. The spread is 0.03 for the reactive reference and about 0.1 for online policies, against a 0.2–0.97 range over N* (F-030).
- Link bandwidth matters only through the copy time inside C_mig: 10–40 GB/s changes results by ≤ 0.04.

**2. The workload reduces to two numbers.**
- **Yield Y**: remote reads saved per promotion. It depends on the workload and the policy.
- **Latency exposure ε**: the share of the remote latency that actually stalls the core.

**Migration pays iff ε·Y > N*.** This predicts the outcome of 94 % of 2,090 online-policy runs over 54 systems (F-031), and of **96.6 % and 97.1 % of runs on two rounds of 8 held-out traces**, pre-registered predictions (F-033, F-038).
- N* itself is not new: M5 (ASPLOS'25) states the same break-even (318 accesses at 54 µs, F-037). What is new here is that outcomes collapse onto it across systems, the ε·Y decomposition of the benefit side, and the out-of-sample test.
- ε is a workload constant: about 1 for gcc, fotonik3d and roms; 0.84–0.92 for omnetpp, mcf and xalancbmk; 0.10 for lbm.
- In closed loop ε is smaller wherever reads overlap: about 0 for xalancbmk (F-029).

**3. Four workload classes, each with its own place in system space** (best online policy, open-loop):

| Class | Workloads | Y | Wins when | Best gain |
|---|---|---|---|---|
| Periodic reuse, capacity-starved | gcc, mcf | **< 0** (promotions evict pages that return) | never at 10–25 % local; gcc at 50 % for N* 3–37 | 0 / 13 % |
| Burst-then-dead | fotonik3d, bwaves, roms | 0–3 | N* ≤ 2.4 (C_mig ≤ 0.34 µs at ΔL 140) | ≤ 2 % |
| Dense streaming | lbm | ≈ 60, ε = 0.1 | N* ≤ 12 (C_mig ≤ 1.6 µs at ΔL 140); much less in closed loop | 31 % open, 9 % closed |
| Skewed reuse | omnetpp, xalancbmk | grows with N* | in a *band* (omnetpp N* ≤ 20, xalancbmk 8.6–37) if latency is exposed | 3–13 % |

On the training traces the class could be read from the trace alone (F-032): the share of reads after a page's first epoch (≤ 0.07 means burst-then-dead) and epoch-scale temporal locality (about 0.015 means periodic). **This did not generalize:** on the held-out traces the trace-only class rule was right on 14/24 cases (always-N: 8/24), and φ_react ranked the reference gains with negative Spearman (F-033). The rule ε·Y > N* generalizes; predicting Y from the trace without simulating does not, yet.

**4. How the answer moves with the system.** To place a system, compute N*, then read the table:

| System | N* (ΔL 140 ns, unless stated) | What pays |
|---|---|---|
| Software migration, C_fix 2–10 µs | 16–73 | gcc at a 50 % local tier, xalancbmk (if exposed); everything else loses |
| Same on a slower CXL device (ΔL 290 ns) | 8–35 | the same; lbm and omnetpp at the low end |
| Cheap or hardware-assisted migration, C_fix 0–0.25 µs | 1.5–3.2 | lbm (large gain open-loop, about 9 % closed-loop), bwaves and roms (≤ 2 %); skewed-reuse workloads get *worse* |
| Faster CXL (ΔL 60 ns) | 2.3× the ΔL-140 value | everything shifts right: fewer workloads pay |
| Any system, workload whose remote reads overlap (ε → 0) | → ∞ | nothing pays |

- The ΔL-60 row is computed from E5, where ΔL varies with the CXL latency setting. Local DRAM latency itself was not swept.
- The C_fix ranges are scenarios, not measured OS costs. The migration-cost citation is still open (I-007).

**5. Cheaper migration is not uniformly better.** The break-even threshold is the cost. With skewed reuse, a low N* lowers the threshold, so the policy moves pages that are hot only briefly and evicts pages that would have been reused:
- xalancbmk loses for N* < 5 and wins at N* 8.6–37;
- omnetpp's yield rises from 1 to 118 reads per move as N* grows.

So *selectivity* (a dead zone, hysteresis, or a coarse tracker) should be its own knob, not a side effect of the cost.

**One-line version:** a page migration pays when *exposed latency × reads saved per move* exceeds the move's cost. The system sets the cost side (N*). The workload's reuse after detection and its memory-level parallelism set the benefit side. For reactive policies on SPEC CPU2017 the benefit side is small (Y ≈ 0–30 for most workloads), so migration pays only on systems with N* below that, and only for the workload classes that have reuse left after detection.

---

## Does it hold beyond the training set, and why does the literature report large wins? (E6, E7)

**Held-out validation (F-033).** Eight new traces (5 new benchmarks, 3 other SimPoints), predictions frozen before simulation (D-025):

| Prediction | Threshold | Held-out result | |
|---|---|---|---|
| P1 ε·Y > N* decides win/lose | ≥ 90 % (Y > N* alone ≥ 85 %) | 96.6 % (90.5 %) | held |
| P2 collapse on N* across ΔL | spread ≤ 0.05 ref / ≤ 0.15 online | 0.036 / 0.063 | held |
| P3 trace-only φ_react ranks gains | Spearman ≥ 0.5 | −0.15 … −0.43 | failed |
| P4 trace-only class rule | beat always-N (no threshold set) | 14/24 vs 8/24; wrong on 10 cells (0 in training) | weak |
| P5 yield guard does no harm | geomean ≤ 1 at all points, no run > 1.02 | 54/54 points; worst 1.095 | split |

The held-out workloads win far more often (16/24 cases vs 8/24 in training), so the rule held on a different outcome mix.

**Second held-out round (F-038).** Eight more traces chosen by a fixed rule (5 SPEC CPU2006, 3 other CPU2017 SimPoints), predictions frozen in D-029 before simulation:

| Prediction | Threshold | Round-2 result | |
|---|---|---|---|
| P1 ε·Y > N* decides win/lose | ≥ 90 % (Y > N* alone ≥ 85 %) | 97.1 % (90.7 %) | held |
| P2 collapse on N* across ΔL | spread ≤ 0.05 ref / ≤ 0.15 online | 0.0499 / 0.30 | split (online fails on cam4's tiny penalty; 0.147 without it) |
| P5′ guard v4 | geomean ≤ 1 at all points; worst ≤ 1.07; ≤ 3 % runs > 1.02 | 54/54; 1.157; 6.9 % | split |
| P6 class rule v2 | ≥ 18/24 and > always-N | 18/24 vs 11/24 | held |

The guard's worst runs are sphinx3 at local 25 %, where break-even alone is 1.50–1.62 × static; the guard cuts that to 1.11–1.16 × but does not bound it. Across both rounds, the rule is the robust result; do-no-harm holds on average, not per run.

**A do-no-harm gate (F-034).** The *yield guard* applies ε·Y > N* online. It measures realized yield per cohort of moves (reads only, with exposure from a stall observable) and lets the base policy act only while benefit exceeds cost.
- Training: worst run 2.39 → 1.016; geomean 1.041 → 0.992; never above static at any of 54 system points.
- Held-out: geomean ≤ static at 54/54 points (0.984 overall); worst 1.095 (v4 with back-off, post-hoc: 1.063). Every run over 2 % is cam4 at local 10 %, a 63-epoch trace on which losses mature after the guard has opened.
- It keeps most of the wins but not all (held-out 0.984 vs reactive reference 0.922).

**Where the large published wins come from (F-035, F-036).**
- *Stable hot set that fits the local tier, long horizon* (GUPS-like, synthetic): break-even 0.61–0.75 × static; reactive reference 0.59. With 8 hot-set shifts the horizon decides: about 100 epochs 0.99, about 1000 epochs 0.74. A hot set twice the local tier: ≤ 12 % at best, and count-based policies lose up to 65 %. ε·Y > N* agrees on 156/156 runs.
- *Bad initial placement*: random or coldest-first placement makes static 9–26 % slower than first-touch. Against that baseline, online policies gain up to 12 %; against first-touch static they still lose (1.03–1.22). M5's +81–106 % is measured from an all-CXL start (F-037).
- So our SPEC results and the literature's are consistent: large wins need a long-lived hot set that fits, a long run, and/or a bad starting placement. SPEC SimPoints of 200 M instructions with first-touch placement have none of these. That is a threat to validity of *our* numbers as much as of theirs: short traces limit amortization (F-035 horizon effect).

---

## C1 — When does migration pay?

**Answer (general form above): it pays iff ε·Y > N*. For these workloads that means:** reactive 4 KB migration does not pay on average at any migration cost we tested. Even free migration only reaches break-even. It pays only for specific workloads with periodic reuse, and only when a policy migrates rarely and selectively.**

| Evidence | Result |
|---|---|
| Defaults (local 25 %, 2 µs) | best online (break-even h = 0.5) **1.108**; reference 0.957; prefetching reference 0.843 (F-025) |
| OS-level costs 0.5–50 µs, 2 MB pages, CXL 170–400 ns, epochs 0.1–10 ms | every reactive policy ≥ 1.04 on average; at 50 µs / 2 MB nothing migrates (F-025) |
| **Cost removed entirely (E2)** | best reactive with exact counts **0.988–1.008** at fixed cost 0; reactive reference 0.90–0.92; prefetching reference 0.65–0.77 (F-027) |

**Why it does not pay. These causes are measured; they are not assumptions.**

1. **Prediction, not cost, is the limit.**
   - E2 shows the reference itself moves only 2–3 points between 0 and 0.5 µs.
   - Online policies stay near 1.0 even with free moves.
   - The gap to the reference therefore comes from moving the wrong pages: count-based policies move pages whose heat has already passed. This is ping-pong and promote-after-use.
2. **Burst-then-dead pages.** Most of the available gain sits on pages read in a single burst: fotonik3d 97 % of reads, roms 89 %, bwaves 88 %, mcf 68 % (F-026).
   - A reactive policy sees such a page only after its burst is over.
   - Only the prefetching reference captures this gain, so **no reactive policy at any cost can close the gap**.
3. **Migration volume.** lbm makes about 58 K promotions at 2 µs blocking cost each, so the cost of moves dominates.

**Where it pays:**
- gcc at 50 % capacity with h = 0.5: 0.926 open-loop, **confirmed in closed loop at 0.922** (E4, F-029).
- omnetpp with h = 0.5: 0.97 at 2 µs (open-loop).
- lbm, only if migration is nearly free: 0.906 in closed loop at cost 0, against 0.770 open-loop.
- The synthetic phase workload.

What these have in common is reuse over many epochs after the page is identified, and remote reads that the core cannot overlap.

**Where it looked like it pays but does not:** xalancbmk with h = 0.5 at 2 µs is 0.932 open-loop and **1.032 in closed loop**. The decisions are identical (837 vs 832 promotions), but its remote reads overlap (4.3 in flight), so the saved latency never reaches the core while the blocking cost does.

**What helps:** anything that makes migration rarer and more selective:
- hysteresis: ping-pong 157 → 23;
- a dead zone;
- a coarse tracker;
- sparse sampling: k = 256 gives 0.992, the only on-average win at 0.5 µs.

**Answer to the lecture rule:** *N·ΔL > C* is the right gate, but N is unknown. With a reactive estimate of N the gate fires too late on burst pages and too often on noisy ones.

## C2 — How much tracker hardware is enough?

**Answer: a 16K-entry, set-associative table is enough, with 4-bit saturating counters halved every 4 epochs and a small dead zone. It costs about 82 KiB of SRAM (16K × 41 bits). Larger tables and wider counters add nothing. The tracker never helps by being more accurate. It helps by being less eager.**

| Setting | Exact counts | Best HW tracker | Note |
|---|---|---|---|
| 0.5 µs, local 25 % | 1.052 | 16K/6b/A1 1.023; 256 entries/A4 1.014 | HW beats exact (F-025) |
| 2 µs, local 25 % | 1.135 | dead zone δ = 0.5: 1.100 | |
| **cost 0, local 25 % (E3)** | 1.010 (0.992 with δ) | **16K/4b/A4 + δ = 0.5: 0.978**, about 22 % of the reference gain | only setup that beats static on average, open-loop (F-028); closed-loop estimate ≈ 0.998 (F-029) |
| cost 0, local 10 % (E3) | 0.989 | 16K/3b/A4: 0.980 | |

- **Why a cheap tracker beats exact counts** (ablation, F-020/F-025):
  - Integer truncation in the halving step acts as a dead zone that discards pages with low, noisy rates. It accounts for the whole A = 1 difference.
  - The same effect comes from an explicit dead zone, a saturating cap of 3, or sparse sampling. Dense sampling (k = 4–16) makes things worse because it adds noise without adding rarity.
- **Table size:**
  - At or below 4K entries the tracker is noisy: 1.00–1.06.
  - 16K and 64K entries give identical results (0.978 vs 0.978).
  - The largest traces have 47–78 K pages, and their local tier holds 12–20 K pages at 25 % capacity.
  - So "enough" is about one entry per local-tier page, not one per page of the footprint.
- **Counter width:** the analytic saturation bound (F-008) holds. Below it the policy goes blind: 2–3 bit counters with a dead zone never migrate. Above it, more bits add nothing (8-bit: 0.984 vs 4-bit 0.978).
- **Caveat:** the cost-0 average win rests on lbm (0.777). Without lbm the SPEC geomean is about 1.01.
  - In closed loop, lbm's gain at cost 0 shrinks from 23 % to 9 % (E4).
  - Scaling lbm accordingly puts the best tracker at about 0.998, i.e. break-even. This is an estimate, not a simulation.
  - So the C2 answer is about the *cheapest tracker that does no harm and keeps the per-workload wins*, not about a tracker that makes migration pay on average.

## C3 — Does open-loop trace replay change the answer?

**Answer: yes, with the naive open-loop model, and the change flipped the answer. Once writebacks are modeled as posted (they consume bandwidth but do not stall the core), open-loop replay preserves policy rankings and win/lose verdicts. It is still optimistic wherever remote misses overlap (store-heavy streaming, latency-tolerant pointer code), so per-workload open-loop wins need a closed-loop check.**

- **Before the fix:** open-loop showed migration winning on fotonik3d and lbm (0.79–0.85× static), while closed-loop ChampSim showed it losing (1.02–1.09×).
  - Cause: the model charged stall time to writebacks (F-024).
  - This error had produced the v1 conclusion "migration pays at OS costs", which was wrong.
- **After the fix (D-021):**
  - mean |log error| 0.104 → 0.037;
  - same side of 1 in 67 % → 92 % of cases;
  - best policy identical in 8/8 (workload, cost) groups.
- **Remaining gap:** lbm (0.92 open-loop vs 1.05 closed-loop). Its store misses (RFOs) overlap about 11 deep, and the open-loop model does not capture this overlap.
- **E4 closed-loop check of the three remaining open-loop wins (F-029):**

  | Workload | Open-loop | Closed-loop | Remote reads in flight | Outcome |
  |---|---|---|---|---|
  | gcc 50 %, 2 µs | 0.926 | **0.922** | 0.05 | holds |
  | lbm 25 %, cost 0 | 0.770 | **0.906** | ~11 (store misses) | holds, smaller |
  | xalancbmk 25 %, 2 µs | 0.932 | **1.032** | 4.3 | flips |

  The open-loop model is accurate when remote reads are serialized and optimistic when they overlap (I-022).

**Methodological lesson:** a trace-driven tiering study must classify requests by whether they stall the core. Counting all DRAM requests as stalls inflates migration benefit enough to reverse the conclusion.

---

## One-paragraph verdict

For single-core SPEC CPU2017 on a DRAM + CXL system, reactive page migration at 4 KB granularity is at best break-even on average, even with free migration. The obstacle is prediction:
- most of the remaining headroom is on pages used in one burst, which only a policy that acts before first use can capture;
- the rest is lost to promoting pages whose heat has passed.

Migration pays for specific workloads (gcc at 50 % capacity: 0.92 in closed loop) whose pages are reused over many epochs and whose remote reads the core cannot overlap, and only with rare, selective policies. A modest hardware tracker (16K entries × 4 bits, aging every 4 epochs, about 82 KiB) is enough. More hardware does not help, and its coarseness is a feature.

The rule behind this, ε·Y > N*, held on two rounds of eight held-out traces (96.6 %, 97.1 %), and a gate that applies it online (the yield guard) kept every tested system at or below static on average in all three trace sets, though not every single run. The large wins in the literature come from regimes our traces do not exercise: a stable hot set that fits, long runs, and bad initial placement (E7).

**Recommendation for a system designer:**
- Do not turn on reactive 4 KB promotion by default for workloads like these.
- If you do turn it on, gate it on realized yield (the yield guard) on top of break-even + hysteresis + a dead zone, so that it is near-neutral where it cannot help.
- Judge any migration result against first-touch (or otherwise good) initial placement; gains over an all-CXL start mostly measure placement.
- Invest in prediction (pre-first-access placement) rather than in cheaper migration or bigger trackers.

Twice, a closed-loop check changed what the open-loop simulator said: once through the writeback model, and once through overlapping remote reads (xalancbmk). Without those checks the study would have reported that migration pays.
