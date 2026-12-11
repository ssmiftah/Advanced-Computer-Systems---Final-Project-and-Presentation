# Project Status

> **Read this first.** Single source of truth for "where are we right now".
> Updated at the end of every work session and whenever a milestone, blocker, or plan changes.

**Last updated:** 2026-12-11
**Phase:** 3 — all experiments done incl. E6 (held-out validation + yield guard, F-033/F-034) and E7 (hot-set shift, bad placement, F-035/F-036); literature check incl. M5/Thermostat (F-037). Remaining: author review, GitHub upload (public copy via `scripts/export_public.sh`, D-031). Machine: Rocky Linux lab machine.
**Course deadline:** 2026-12-11 (Track B report + GitHub repo)
**Scope:** course-sized contribution (C1 + C2), extension-ready architecture (D-008). MICRO'27 is a later extension.

## Done
- [x] Topic, repositioning, literature survey ([objectives.md](objectives.md), [related_work.md](related_work.md), D-001…D-008)
- [x] Docs system, `CLAUDE.md`, architecture & extension points ([architecture.md](architecture.md))
- [x] Environment: WSL packages; ChampSim built at `~/champsim-cxl` (I-011); Python venv `~/.venvs/cxl-tiering`
- [x] 8 SPEC CPU2017 traces downloaded + SHA-256 (`scripts/traces.sha256`)
- [x] ChampSim patch 0001 (DRAM request dump + latency calibration, D-010) — verified against ChampSim DRAM stats
- [x] Simulator v0.1.0 (`sim/tiersim`), timing model D-009; **13/13 validation tests pass**
- [x] Policies: static, count, recency, breakeven(+hysteresis, horizon), bw_throttled, oracle (reactive + prefetching)
- [x] Sweep runner + specs: `configs/sweeps/{smoke,c1_main,c1_sensitivity,c1_hysteresis}.json`; smoke passes

- [x] Analysis/figures script `scripts/analyze.py` (tested on smoke); C2 sweep spec `configs/sweeps/c2_tracker.json`

## In progress
- [x] **E6c (D-029), scored 23:34 (F-038):** second held-out round, 7920 runs, 0 errors. P1 held (97.1 %), P2 reference held at the margin (0.0499) / online failed (0.30, cam4), P5′ geomean held 54/54 but worst run 1.157 and 6.9 % > 1.02 failed (sphinx3), P6 class rule v2 held (18/24 vs 11/24). Report, VERDICT updated.
- [x] VERDICT.md and report. **Report restructured 2026-12-08 23:15** to the reference-paper style (SymbFuzz/MICRO'25 structure, M5/ASPLOS'25 results presentation): Intro with challenges/Novelty/contributions; Background; Related Works and Existing Challenges; Methodology with overview figure, Algorithm 1 and a *why* for every step; separate Evaluation Setup (platform, workloads, parameters, policies, metrics, analysis methodology); Evaluation Results with Observation 1–7 boxes; Discussion; Conclusion. 10 pages incl. references (body ≈9.3, limit 10 + refs), 0 overfull boxes. Hysteresis figure, dead-zone table and sensitivity panels condensed into text/one table. Round-2 results filled in (Table I rows, Table IV column, §VI-C/D text, abstract, conclusion); remaining red TODOs: GitHub URL, AI-use wording. Previous 14-page version: scratchpad backup only.
- [x] **E6** (D-025…D-027): held-out sweep `c1_holdout` (8352 runs, 0 errors) scored against frozen predictions: P1, P2 held; P3 failed, P4 weak; P5 split (F-033). Yield guard v4 (F-034).
- [x] **E7** (D-028): `c1_hotset` (F-035), `c1_placement` (2784 runs, 0 errors, F-036).
- [x] Miss traces for all 8 workloads (F-011)
- [x] First full sweeps (c1_main, c1_hysteresis, c1_sensitivity, c2_tracker), 0 errors → F-012…F-016
- [x] Reference fixed (D-014, I-016) and C2 at 0.5 µs (I-017); all sweeps re-run (0 errors) → F-017…F-019; 15/15 tests pass

- [x] Moved to Rocky Linux 9.8 (2026-12-07); venv rebuilt; tests + smoke reproduce exactly
- [x] I-018 ablation (D-016): F-019 refuted; the HW tracker's advantage is the truncating aging step (F-020); 21/21 tests pass
- [x] Report draft v1 + citation check (commit 12b43be)
- [x] Dead-zone knob (D-017) → F-021; 26/26 tests pass
- [x] Sampled signal (D-018) → F-023
- [x] Offline bound (D-019) → F-022
- [x] C3 closed loop (D-020): 28/28 ChampSim runs + `c3_python` analysis done. Rankings mostly agree, but migration gains on lbm/fotonik3d do not hold closed-loop (I-020)
- [x] C3 diagnostic → F-024: model charged writebacks stall time; fix D-021 (`writes_stall=False`) matches ChampSim
- [x] Re-ran all sweeps with the fix (user decision), F-025; report v2 with new numbers and a C3 section (9 pages)
- [x] Experiment 1: reads-only tracker (D-022) → F-026, refuted the write-dominated regime; report fixed
- [x] E5 system space (D-024): collapse on N* = C_mig/ΔL, rule ε·Y > N*, workload classes → F-030…F-032; report section "Beyond One System"
- [x] Final experiments E2 (cost crossover), E3 (tracker at low cost), E4 (closed-loop check of the open-loop wins) → F-027, F-028, F-029, I-022; verdict `docs/VERDICT.md`; report v3
- [x] c1_offline re-run with the reactive-candidacy fix (touched mask; 28/28 tests) → §headroom updated

- [x] Report draft v1 (2026-12-07): `report/main.tex` (IEEEtran, 7 pages), `bash report/build.sh`; red [TODO] markers left for the author

## Next steps (in order)
1. Author review of VERDICT.md and the report (14 pages; decide on length/venue format).
2. Author review of the report draft; resolve [TODO] markers (GitHub URL, migration-cost citation, AI-use wording); figure polish.
3. AI-use note → README, README polish, create GitHub repo + push, submit.

## Day plan (course)
| Date | Target |
|---|---|
| Dec 6 | ✔ env, ChampSim, simulator, validation; traces generating |
| Dec 7 | ✔ (done Dec 6) C1/C2 sweeps + analysis plots; report draft |
| Dec 8 | C2 sweep; fill findings |
| Dec 9 | buffer / extra sensitivity; report draft |
| Dec 10 | figures, report |
| Dec 11 | README, AI-use note, polish, submit |
