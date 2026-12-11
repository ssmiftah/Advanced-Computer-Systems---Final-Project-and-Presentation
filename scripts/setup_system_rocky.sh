#!/usr/bin/env bash
# One-time system packages on Rocky Linux 8/9 (RHEL family). Needs root or sudo.
# Usage: bash scripts/setup_system_rocky.sh          (Ubuntu/WSL: see docs/environment.md §2)
# No root (e.g. a shared cluster)? Ask the admin for these packages, or use environment modules /
# a user-level Python (python3.12 from conda/uv) and set PYTHON= for setup_python.sh.
set -euo pipefail
. /etc/os-release
MAJ="${VERSION_ID%%.*}"
echo "$PRETTY_NAME (major $MAJ)"
SUDO=""; [ "$(id -u)" -eq 0 ] || SUDO="sudo"

$SUDO dnf -y install dnf-plugins-core
# CRB (Rocky 9) / PowerTools (Rocky 8) hosts some -devel and build packages.
if [ "$MAJ" -ge 9 ]; then $SUDO dnf config-manager --set-enabled crb; else $SUDO dnf config-manager --set-enabled powertools; fi

# Build tools + what ChampSim's vcpkg needs (git curl zip unzip tar pkg-config cmake) + compression libs.
$SUDO dnf -y install gcc gcc-c++ make cmake ninja-build git curl zip unzip tar xz bzip2 patch which diffutils \
    pkgconf-pkg-config perl bzip2-devel xz-devel zlib-devel coreutils findutils

# Python >= 3.11 (default python3 is 3.9 on Rocky 9, 3.6 on Rocky 8).
$SUDO dnf -y install python3.12 python3.12-devel python3.12-pip || \
$SUDO dnf -y install python3.11 python3.11-devel python3.11-pip

# Compiler: ChampSim needs C++17. Rocky 9's gcc 11 is fine; Rocky 8's gcc 8 is marginal -> gcc-toolset-13.
GCC_MAJ="$(gcc -dumpversion | cut -d. -f1)"
if [ "$GCC_MAJ" -lt 11 ]; then
  $SUDO dnf -y install gcc-toolset-13
  echo "NOTE: run 'source scl_source enable gcc-toolset-13' (or 'scl enable gcc-toolset-13 bash') before setup_champsim.sh"
fi
echo "system packages OK: gcc $(gcc -dumpversion), cmake $(cmake --version | head -1 | awk '{print $3}'), $(python3.12 --version 2>/dev/null || python3.11 --version)"
