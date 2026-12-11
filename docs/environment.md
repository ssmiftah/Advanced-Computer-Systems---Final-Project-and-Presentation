# Environment & Migration Guide

Goal: rebuild the full project on a new machine with the steps below. Any change to tools, versions, paths, or packages must be reflected here **and** in `scripts/` in the same change.

## 1. Reference machine (as of 2026-12-06)
| Item | Value |
|---|---|
| Host | Windows 11 Home, 8 cores, 31 GB RAM |
| Linux | WSL2 Ubuntu 24.04.4 LTS (15 GB visible RAM, see I-010) |
| Compiler | g++ 13.3.0 (WSL) |
| Python | 3.12.3 (WSL) — venv at `$CXL_VENV` (default `~/.venvs/cxl-tiering`, outside the repo; I-011); numpy 2.5.5, numba 0.68.1 (see `requirements.txt`) |
| ChampSim | github.com/ChampSim/ChampSim @ `5f0be14` (2026-11-13), deps via its vcpkg submodule; built **outside the repo** at `$CHAMPSIM_DIR` (default `~/champsim-cxl`, WSL ext4) because make cannot handle spaces in the repo path (I-011) |
| Project root | Windows `D:\PhD\CourseWork\Adv. Computer Systems\cxl-tiering` = WSL `/mnt/d/PhD/CourseWork/Adv. Computer Systems/cxl-tiering` |

### 1b. Current machine (since 2026-12-07)
| Item | Value |
|---|---|
| Host | Rocky Linux 9.8, 32 cores, 60 GB RAM (shared lab machine; sudo needs a password) |
| Compiler | gcc/g++ 15.2.1; cmake 3.31.8 (ninja not installed) |
| Python | system python3 3.9; venv `~/.venvs/cxl-tiering` built with python3.12.15 via `setup_python.sh` (pinned `requirements.lock` installed: numpy 2.5.5, pandas 3.1.2, numba 0.68.1) |
| ChampSim | not built here (miss traces copied from the move package; build only if traces must be regenerated) |
| Project root | `/home/miftas/PhD/Adv_VLSI_Final_Project/cxl-tiering` (no spaces) |
| Check | 15/15 tests pass; `smoke_check.sh` output identical to the committed smoke results (except wall time, host) |

Path rule: scripts use paths **relative to the repo root** and never hard-code the drive.

## 2. One-time system packages (WSL, needs sudo)
```bash
sudo apt-get update
sudo apt-get install -y build-essential cmake zip unzip pkg-config python3-pip python3-venv \
    libfmt-dev nlohmann-json3-dev libcli11-dev libbz2-dev liblzma-dev zlib1g-dev catch2 xz-utils curl git
```

### 2b. Rocky Linux 8/9 (RHEL family): target of the 2026-12 move
```bash
bash scripts/setup_system_rocky.sh   # dnf: gcc/g++, cmake, ninja, git, zip/unzip, bzip2/xz/zlib -devel, python3.12; enables CRB/PowerTools
```
- Default `python3` is 3.9 (Rocky 9) or 3.6 (Rocky 8); the project needs **≥ 3.11**. `setup_python.sh` picks python3.12/3.13/3.11 automatically (or set `PYTHON=`).
- **2026-12-07:** ChampSim built on the Rocky machine at `~/champsim-cxl` with `MAKE_JOBS=2 bash scripts/setup_champsim.sh` (vcpkg deps downloaded; patches 0001 + 0002 applied). Patch 0002's tier model is opt-in (`CXL_TIER_POLICY` unset = off) and its `DEADLOCK_CYCLE` change only affects the abort check, so `gen_misstraces.sh` output is unchanged (checked: identical cycle count on a 5 M-instruction gcc slice).
- ChampSim needs C++17: Rocky 9's gcc 11 is fine. On Rocky 8, enable `gcc-toolset-13` (`source scl_source enable gcc-toolset-13`) before `setup_champsim.sh`.
- No root (shared cluster)? Ask for the packages above, or use modules / a user-level Python 3.12 (conda, uv) plus `PYTHON=`.
- Python packages are pinned in `requirements.lock` (the reference versions); `setup_python.sh` falls back to `requirements.txt` minimums if a wheel is missing (wheels need glibc ≥ 2.28, which Rocky 8/9 have).
- Windows-only items (PowerShell wrappers, I-002) do not apply on Linux. Call the `.sh` scripts directly.

## 3. Rebuild from scratch
```bash
cd <repo root>                     # inside WSL
bash scripts/setup_champsim.sh     # clone pinned ChampSim to $CHAMPSIM_DIR (~/champsim-cxl), apply patches/, vcpkg deps, build
                                   # (MAKE_JOBS=2 on the shared Rocky machine: make -j$(nproc) can exhaust its free RAM)
bash scripts/fetch_traces.sh       # download trace list in scripts/traces.txt (3.7 GB), verify SHA-256
bash scripts/setup_python.sh       # venv at ~/.venvs/cxl-tiering (Python >= 3.11, pinned via requirements.lock)
~/.venvs/cxl-tiering/bin/python -m pytest sim/tests -q             # 21 validation tests must pass
bash scripts/gen_misstraces.sh 20000000 200000000 8              # DRAM miss traces -> results/misstraces/ (~75 min, 8 cores)
bash scripts/smoke_check.sh                                      # pipeline check, seconds
bash scripts/run_all_sweeps.sh                                   # all sweeps + analysis (~12 min before the 2026-12-07 additions; c1_offline adds ~30 min)
bash scripts/run_closed_loop.sh 4                                # C3 closed-loop ChampSim runs (~4 h on 4 cores, ~170 MB each)
```

Shortcut: copying `traces/` (3.5 GB) and `results/misstraces/` (425 MB) from the old machine skips the download and the miss-trace generation. See [OVERVIEW.md](OVERVIEW.md) "Moving to another machine".

### Report tools
- LaTeX: TinyTeX (`~/.TinyTeX`, pdflatex/latexmk/bibtex, IEEEtran, subcaption; `subfig` is not installed) on the Rocky machine; `bash report/build.sh`. Loading subcaption pulls in `caption`, which overrides IEEEtran's caption style; `main.tex` restores it with `\captionsetup` (figure: period separator; table: small caps on a new line).
- Citation check: `check-refs --bib report/refs.bib --tex report/main.tex` (user's tool at `~/tools/local/bin/check-refs`, stdlib-only Python; hand-verified entries in `report/.check-refs-accept`).

## 4. Moving to another machine / OS
- Copy or `git clone` the repo; then run §2–§3. Nothing outside the repo is required. The repo had no git remote as of 2026-12-06.
- Native Linux: identical to WSL steps. macOS: ChampSim builds with clang + vcpkg.
- If the ChampSim pinned commit changes, update `CHAMPSIM_COMMIT` in `scripts/setup_champsim.sh`, regenerate patches, re-run validation, and log a decision in `decisions.md`.

- Move package: `bash scripts/make_move_package.sh` (see OVERVIEW.md).

## 5. Known quirks
See [issues.md](issues.md) "Workarounds" (I-002 WSL invocation from Git Bash, I-003 CLI11, I-010 WSL memory cap).
