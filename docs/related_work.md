# Related Work (draft)

Status key: **[V]** venue/year verified via publisher/dblp/author page during the survey (2026-12-06);
**[K]** well-known, venue taken from citations — confirm DOI before final report;
**[U]** arXiv-only or venue unverified.

## 1. OS/software-managed tiered memory
| Work | Venue | Hotness signal / rule | Relevance to us |
|---|---|---|---|
| Linux NUMA balancing, tiering mode (`numa_balancing=2`) | kernel 2022+ [V] | hint-fault latency ≤ threshold; **promotion rate limit** (`numa_balancing_promote_rate_limit_MBps`) auto-tunes threshold | bandwidth-throttled baseline |
| Thermostat (Agarwal & Wenisch) | ASPLOS'17 [K] | sampled 2 MB pages; target slowdown budget | huge-page placement; cost = slowdown, not migration |
| Nimble (Yan et al.) | ASPLOS'19 [V] | LRU lists; optimizes migration *mechanism* (parallel/concurrent copy, exchange) | shows C_migration is implementation-dependent |
| AutoTiering (Kim et al.) | ATC'21 [K] | hint faults + access-history bit vector; opportunistic exchange | count/history baseline |
| HeMem (Raybuck et al.) | SOSP'21 [K] | PEBS counts, threshold, periodic cooling (halving) | **halving/aging** counters — what our hardware tracker model implements |
| TPP (Maruf et al., Meta) | ASPLOS'23 [K] | promote on hint fault if page on active LRU (2-touch filter); watermark-based proactive demotion | access-count/recency baseline; implicit capacity hysteresis |
| Pond (Li et al., Azure) | ASPLOS'23 [K] | static placement via ML prediction; no runtime migration | static baseline; CXL latency numbers |
| TMTS (Duraisamy et al., Google) | ASPLOS'23 [V] | access-bit scans; SLO-driven demotion age | production context |
| Memtis (Lee et al.) | SOSP'23 [V] | PEBS histogram; threshold sized to fast tier; warm band; huge-page splitting | implicit hysteresis; 4 KB vs 2 MB; evaluated on Optane **and** emulated CXL (cross-NUMA, 177 ns) |
| Caption (in Sun et al., "Demystifying CXL Memory…") | MICRO'23 [V] | bandwidth-aware allocation interleaving (not migration) | contention-aware placement |
| MTM (Ren et al.) | EuroSys'24 [V] | adaptive profiling, multi-tier | real 4-tier Optane; first-touch beats tiered-AutoNUMA on some apps (gain ≤ profiling+migration cost) |
| FlexMem (Xu et al.) | ATC'24 [V] | PEBS + hint faults; adaptive "warm range" | closest to adaptive hysteresis |
| NOMAD (Xiang et al.) | OSDI'24 [V] | non-exclusive tiering, shadow copies, transactional migration | thrashing under pressure; PEBS baseline = Memtis; no-migration often beats TPP |
| Colloid (Vuppalapati & Agarwal) | SOSP'24 [V] | balances *loaded* latency across tiers via Little's law | canonical contention-aware design |
| HybridTier (Song et al.) | ASPLOS'25 [V] | frequency + momentum via counting Bloom filter | tolerance to tracking error |
| SOAR/ALTO, "Tiered Memory Management Beyond Hotness" (Liu et al.) | OSDI'25 [V] | amortized offcore latency (MLP-aware); throttles non-beneficial migration | **hotness ≠ benefit**; limitation of fixed ΔL |
| ARMS (Yadalam et al.) | arXiv 2508.04417 [U] | promote iff predicted benefit > migration cost; bandwidth-aware batching | **closest to break-even policy — cite, do not claim** |
| Adaptive Migration Decision for Multi-Tenant Memory (Cho et al.) | arXiv 2505.09164 [U] | ping-pong detection pauses migration; real CXL | hysteresis/ping-pong |
| Jenga (Kadekodi et al.) | arXiv 2510.22869 [U] | smoothed hotness against abrupt swings | thrashing |

## 2. Hardware-managed tracking and migration
| Work | Venue | Mechanism / cost | Relevance |
|---|---|---|---|
| PoM (Sim et al.) | MICRO'14 [V] | competing counters per segment, 2 KB swaps, remap cache | HW migration |
| CAMEO (Chou et al.) | MICRO'14 [V] | 64 B line swap on access, no counters | ≈ Intel Flat Memory Mode |
| HMA (Meswani et al.) | HPCA'15 [V] | full per-page counters, OS sorts per epoch | linear-in-memory tracker cost |
| MemPod (Prodromou et al.) | HPCA'17 [V] | Majority Element Algorithm (Misra-Gries), 64 ctrs/pod, 736 B; **sweeps counter width 2–8 b and #counters** | **prior tracker-budget study** (single policy, AMMAT) |
| Banshee (Yu et al.) | MICRO'17 [V] | frequency-based, bandwidth-aware replacement in DRAM cache | replace only when counters justify it |
| Chameleon (Kotra et al.) | MICRO'18 [V] | reconfigurable PoM/cache modes | — |
| CLOCK-DWF (Lee et al.) | IEEE TC 2014 [V] | OS DRAM/PCM, write-frequency | migrate-on-every-write criticized |
| Intel Flat Memory Mode / Memstrata (Zhong et al.) | OSDI'24 [V] | HW 64 B swapping near/far | industry HW tiering |
| NeoMem (Zhou et al.) | MICRO'24 [V] | Count-Min sketch in CXL device (NeoProf); ~93.8K ALMs on Agilex-7; open Verilog | device-side tracker; error bound only |
| M5 (Sun et al.) | ASPLOS'25 [V] | CXL-controller hot-page/word trackers; CM-sketch+CAM vs Space-Saving area/power/precision | **closest tracker-budget study** (precision vs entries; single policy) |
| HeteroMem/HeteroBox | arXiv 2502.19233 [U] | FPGA device-side profiling + migration engine | — |
| NEMO (Li et al.) | OSDI'26 [V] | programmable memory telemetry on CXL FPGA | — |
| Graphene (Park et al.) / CoMeT | MICRO'20 [V] / arXiv [U] | Misra-Gries / Count-Min trackers for RowHammer | area-vs-accuracy methodology for streaming counters |

## 3. Cost models, theory, methodology
- Black & Sleator, *Competitive Algorithms for Replication and Migration Problems*, CMU TR 1989 [V] — competitive (ski-rental-style) page migration; theoretical root of the break-even rule.
- Ramos, Gorbatov, Bianchini, *Page Placement in Hybrid Memory Systems*, ICS'11 [V]; Yoon et al., *Row Buffer Locality Aware Caching Policies for Hybrid Memories*, ICCD'12 [V]; Li et al., *Utility-Based Hybrid Memory Management* (UH-MEM), CLUSTER'17 [V] — cost/benefit/utility-driven placement (MLP-aware in UH-MEM).
- Sun et al., *Demystifying CXL Memory with Genuine CXL-Ready Systems and Devices*, MICRO'23 [V]; *Melody: Systematic CXL Memory Characterization…*, ASPLOS'25 [V] — device latency/bandwidth parameters; tail latency under load.
- Gober et al., *The Championship Simulator*, arXiv 2210.14324 [U, arXiv]; Esmaili-Dokht et al., *Mess*, MICRO'24 [V]; Ramulator 2.0 (IEEE CAL'23, [K]); DRAMsim3 (IEEE CAL'20, [V]).
- Goldschmidt & Hennessy, Stanford CSL-TR-92-546 (1992) [V, tech report]; gem5 elastic traces — open-loop trace replay error.

## 4. LLM inference memory tiering (context only)
FlexGen (ICML'23) [V]; vLLM/PagedAttention (SOSP'23) [V]; InfiniGen (OSDI'24) [V]; Beluga (arXiv 2511.20172, SIGMOD'26 per arXiv) [U]; CXL-SpecKV, PNM-KV [U]. All application-managed KV placement, not transparent page tiering.

## Gap statement (for the report)
Prior systems each evaluate one design on their own kernel, hardware, and workloads; cost/benefit gating (ARMS, ALTO, UH-MEM), contention awareness (Colloid, Linux rate-limit), and implicit hysteresis (TPP, Memtis, FlexMem) exist but are **not compared side-by-side against an oracle across capacity ratio, CXL latency, migration cost, and page size**, and hysteresis is never isolated as a parameter (**C1**). Hardware tracker studies (MemPod, M5, NeoMem) relate tracker budget to *tracking* accuracy under a single policy; **none maps tracker budget (counter width, table size, aging period) to *migration-policy quality* across multiple policies relative to an oracle** (**C2**).

## Parameter sources
| Parameter | Value | Source |
|---|---|---|
| Local DRAM idle latency | ~110 ns (81–114) | Melody [V] |
| CXL idle latency | 214–271 ns ASIC, 394 ns FPGA; sweep 170–400 | Melody [V]; Pond +70–90 ns pooled |
| CXL bandwidth | 18–24 GB/s (x8), ~52 GB/s (x16) | Melody [V] |
| Local DDR5 socket BW | ~218–246 GB/s | Melody [V] |
| 4 KB migration cost | ~5–50 µs incl. OS (copy <1 µs); sweep | **M5 measured ~54 µs per 4 KB page** (SPR + Agilex-7 CXL, Linux 6.x) [V, PDF]; Nimble ~40 MB/s effective Linux 4 KB migration (≈ 100 µs/page, our arithmetic) [V, PDF]. Our 0–50 µs sweep is at or below measured values, i.e. generous to migration |
| 2 MB migration cost | ~100–300 µs (own estimate); sweep | derived |

## 5. How related work evaluates (survey 2026-12-08, 16 of 18 papers read from full PDFs; M5, Thermostat not accessible)
| Paper | Platform | Workloads | Key sensitivity tests | Headline |
|---|---|---|---|---|
| SOAR/ALTO OSDI'25 | remote-NUMA emulation + real CXL (114/271 ns) | GAPBS, ML, caching, SPEC (56-workload predictor validation) | slow tier 10–90 % of RSS; 0–9 MLC antagonists | TPP/Nomad/Colloid up to 12–14 % behind no-migration; ALTO up to 12.4× |
| NOMAD OSDI'24 | SPR+FPGA CXL, Optane, Genoa+Micron CXL | Zipf micro (WSS fits/exceeds), Redis/YCSB, PageRank, Liblinear | WSS vs fast tier; initial placement | up to 6× over TPP |
| Colloid SOSP'24 | dual-socket NUMA | GUPS, GAPBS PR, Silo, CacheLib | contention 0–3×, time-varying hot set, object size | existing systems 1.21–2.46× below best case |
| TPP ASPLOS'23 | NUMA emulation (FPGA CXL functional only) | 4 Meta services | capacity 2:1, 1:4; latency; ablation | within 1 % of all-local |
| Memtis SOSP'23 | Optane + emulated CXL | 8 apps incl. SPEC 603.bwaves, 654.roms | ratios 1:2–1:16; ablation | up to 33.6 % over best prior |
| HeMem SOSP'21 | real Optane | GUPS, Silo, KV, GAP | hot-set shift; overhead vs manual "Opt" | up to 50 % runtime reduction |
| FlexMem ATC'24 | Optane | Graph500, Silo, Btree, NPB | parameter α | +23–32 % avg |
| HybridTier ASPLOS'25 | NUMA emulation | CacheLib, GAP, SPEC bwaves/roms, Silo, XGBoost | ratios 1:4–1:16 | up to 91 % (19 % geomean) |
| MTM EuroSys'24 | real 4-tier Optane | GUPS, VoltDB, Cassandra, BFS, Spark | overhead breakdown | up to 42 % |
| NeoMem MICRO'24 | SPR + Agilex-7 FPGA CXL, RTL profiler | 8 incl. GUPS, bwaves, roms | ratios 1:2–1:8; quota 64 MB/s–8 GB/s; sketch W/D | 32–67 % geomean over first-touch |
| Nimble ASPLOS'19 | NUMA + memhog | micro, SpecACCEL, graph500 | threads, batch size | migration throughput 15×; Linux 4 KB migration can lose to all-remote |
| MemPod HPCA'17 | trace-driven Ramulator | SPEC2006 mixes | counter number/width; interval | AMMAT −9 % |
| ARMS arXiv'25 [U] | NUMA emulation + Optane | 9 incl. GUPS dynamic hot set | ablation of cost-benefit gate | 1.22–1.85× |
| Memstrata OSDI'24 / Pond ASPLOS'23 / Melody ASPLOS'25 | real CXL / emulation | 115 / 158 / 265 workloads | multi-tenant; latency 140–410 ns | characterization / static placement |

**Standard practices we have:** capacity sweep (10/25/50 %), latency sweep (170–400 ns), no-migration baseline, tracker sizing, migration diagnostics. **Unique to us:** per-page migration-cost sweep and N* = C_mig/ΔL, LP lower bound, tracker budget vs policy quality across policies, held-out validation. **Missing:** GUPS-style hot-set-shift micro, capacity extremes (~6 %, 67 %), explicit all-DRAM/all-CXL rows, load-dependent contention (antagonists), rate quota (MB/s), non-SPEC applications. **Consistent with us:** SOAR/ALTO, NOMAD, MTM, Nimble (migration often loses to no-migration; MLP matters). **Qualifying:** NeoMem, TPP, Memtis, HybridTier report wins — with 10–100+ GB footprints, minute-long runs, degraded first-touch placement; our 200 M-instruction SimPoints (26–270 epochs) limit amortization (threat to validity).

### M5 and Thermostat (read from author-supplied PDFs, `Related Papers/`, 2026-12-08) [V]
- **M5 (Sun et al., ASPLOS'25).** Platform: dual-socket SPR + Intel Agilex-7 FPGA CXL ×16 (8 GB DDR4). Workloads (12): Liblinear, GAPBS BC/BFS/CC/PR/SSSP/TC, SPECrate mcf_r, cactuBSSN_r, fotonik3d_r, roms_r (8 instances each, 5–7 GB), Redis YCSB-A. Baselines: Linux ANB, DAMON, no page migration. **Initial placement: all pages in CXL DRAM** (3 GB DDR budget), so "no migration" = all-remote. Results: M5 +14 % over DAMON, +106 % over no migration (DAMON +81 %); +96 % on roms_r (skewed: p99 page 17× p50); none on PageRank; DAMON −16 % on Redis (scan overhead). **States the break-even rule explicitly: ~54 µs per 4 KB migration ⇒ a page needs > 318 accesses (54 µs / (270 − 100 ns)) to amortize its move** — i.e. N* = 318 in our notation. Tracker DSE (trace-driven, Pin + Ramulator): Space-Saving vs CM-Sketch top-K, N = 50…128 K entries, access-count ratio vs precise counting (PAC), area/power (CM-Sketch 32 K: ratio 0.97; Space-Saving 50: 0.49 on FPGA). Window-based hotness picks "pages intensively accessed in an interval but not later" (avg ratio 0.72 vs whole-run top-K) — the same prediction problem as our F-027.
- **Thermostat (Agarwal & Wenisch, ASPLOS'17).** 2 MB-page-aware cold-page classification by sampling/poisoning 4 KB sub-pages; slow memory emulated in software (≈ 1 µs via translation faults) under KVM; cloud workloads (Aerospike, Cassandra, MySQL-TPCC, Redis, in-memory analytics, web search); baseline all-DRAM huge pages; up to 50 % of the footprint moved to slow memory within a 3 % slowdown target (memory cost −30 %); sensitivity to the slowdown target. Goal is cost under a slowdown bound, not speedup over static placement.
- **Implications for our claims:** (1) the per-page break-even threshold N* is not novel (M5, also ARMS) — our contribution is the dimensionless collapse across systems, the yield × exposure decomposition (ε·Y > N*) and its held-out validation; (2) large gains over "no migration" in M5 are relative to all-CXL initial placement, the regime of our E7b (D-028); (3) M5's tracker study measures precision, ours measures end-to-end policy runtime vs tracker budget (C2).
