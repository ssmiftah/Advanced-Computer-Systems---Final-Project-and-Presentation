# Objectives

Changes to scope or research questions must be logged in [decisions.md](decisions.md) before this file is edited.

## Problem
CXL-attached memory adds cheap capacity at ~2× local-DRAM latency and lower bandwidth. Systems migrate hot pages to local DRAM, but migration costs link bandwidth and time. The lecture rule (Thread 1-3-2) — *migrate iff N·(L_remote − L_local) > C_migration* — assumes N is known, C is fixed, and pages don't ping-pong. None holds in practice.

## Research questions (course, due 2026-12-11)
- **C1 — When does migration pay?** Controlled comparison of policies against an oracle across local-capacity ratio, CXL latency, migration cost/bandwidth, page size (4 KB/2 MB), with **hysteresis isolated** as a parameter. Identify and explain regimes where migration hurts.
- **C2 — How much tracker hardware is enough?** Model a hardware hotness tracker (set-associative table, saturating counters, periodic halving) in the simulator; sweep counter width, table size, and aging period; report policy quality (fraction of the reference gain, D-014) vs. tracker storage, across multiple policies; test the analytic counter-width bound (F-008).
- **C3 (stretch) — Does open-loop trace replay change policy ranking?** Python replay vs. closed-loop ChampSim tier model.

### Policies (framed as prior-work baselines, not novel)
| Policy | Modeled after |
|---|---|
| Static / first-touch | Pond-like |
| Access-count threshold | AutoNUMA / TPP |
| Recency (CLOCK) | classic |
| Break-even threshold + hysteresis | ARMS / UH-MEM (idealized) |
| Break-even + bandwidth throttling | Linux promote rate limit / Colloid |
| Future-knowledge reference: per-point envelope over horizons 4/16/64 ± bandwidth budget (D-014) | best-known bound (not optimal) |

### Non-goals
Kernel implementation; real PEBS/hint-fault overhead (signals are idealized — stated as limitation); cycle-accurate CXL protocol.

### Metrics
Runtime/IPC, local-access fraction, # migrations, migration bytes, p50/p95/p99 memory latency, link utilization, fraction of reference gain closed; tracker storage (bits).

### Rubric mapping (200 pts)
Lit review 20 → related_work.md · Problem/design 40 → this file · Rigor 45 → validated simulator (15 tests, ChampSim calibration, conservation checks) · Analysis 45 → sweeps, failure regimes, tracker storage vs quality curves · Repro 20 → scripts + environment.md + ai_use.md · Report 30.

## Paper extension (MICRO'27) — future, not course scope
Course contribution stays course-sized (D-008); the code must be *extendable* toward the paper via the interfaces in [architecture.md](architecture.md).
- **M1 (performance):** tiny device-side tracker + break-even gating + hysteresis + device-side congestion sensing ≈ oracle at a fraction of M5/NeoMem hardware.
- **M2 (security):** device-managed CXL tiering in pooled memory as a cross-tenant side channel (tracker evictions, migration delay, promotion decisions); defense = partitioned/randomized tracker with formally verified non-interference; cost measured with C1/C2 infrastructure. Closest prior: PAGE404 (GPU HW page migration, arXiv 2026), NVLeak (USENIX Sec'23).
- **Current lean:** hybrid — M2 as headline, M1 as efficiency story. Decision deferred until after Dec 11 (needs deeper novelty check for M2).
- Paper-grade needs: closed-loop multi-core evaluation, mechanism novelty vs M5/NeoMem, ASIC area/power (OpenROAD+ASAP7 or Synopsys).
