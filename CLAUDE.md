# CLAUDE.md — working rules for this repo

Project: DRAM/CXL page-migration study (ECSE 4320/6320 Track B, due 2026-12-11). Scope is course-sized; code must stay extendable toward a later MICRO'27 paper (see `docs/architecture.md`, decision D-008).

## Start of every session
0. On a new machine, read `docs/OVERVIEW.md` first (what, why, results, how to move).
1. Read `docs/STATUS.md` (current state, blockers, next steps).
2. Skim the newest entries in `docs/journal.md` and open items in `docs/issues.md`.

## Documentation is part of every change (not optional)
Update in the same step as the work, not at the end:
| When… | Update |
|---|---|
| finishing a task / milestone, hitting or clearing a blocker, changing the plan | `docs/STATUS.md` (+ "Last updated") |
| any work session | `docs/journal.md` (dated, newest first, short) |
| a choice between alternatives (tools, scope, parameters, methods) | `docs/decisions.md` (append D-NNN; mark superseded, never delete) |
| a result or insight (with evidence file/plot/commit + confidence) | `docs/findings.md` (F-NNN) |
| a bug, risk, quirk, or open question | `docs/issues.md` (I-NNN; move to Closed with resolution) |
| tool/version/path/package change | `docs/environment.md` **and** the matching `scripts/` file |
| scope or research-question change | log decision first, then `docs/objectives.md` |
| interface/module change in `sim/`, patches | `docs/architecture.md` (keep extension points valid) |
| AI contributed something | `docs/ai_use.md` (what was verified/modified/rejected) |
| new citation | `docs/related_work.md` with [V]/[K]/[U] flag |

## Reproducibility rules
- Never hard-code drive letters or absolute paths in scripts; use paths relative to the repo root.
- ChampSim changes live only as `patches/*.patch` applied by `scripts/setup_champsim.sh` (pinned commit).
- Every plot is regenerable by a script from raw data in `results/`; record the command in the README.
- Do not claim novelty for anything listed in `docs/related_work.md` as prior work.

## Environment quirks
- Run WSL commands from PowerShell via script files (`wsl -d Ubuntu -- bash /mnt/...sh`); Git Bash mangles `$vars` (I-002).
- sudo in WSL needs the user's password — ask the user to run it.
