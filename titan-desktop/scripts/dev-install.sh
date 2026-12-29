#!/usr/bin/env bash
# Install titan-desktop (editable) + PySide6 into the conda envs that hold titan.
# --no-deps on the editable install keeps pip from replacing an editable titan with a wheel.
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
envs=("${@:-titanDev}")
for env in ${envs[@]}; do
    echo "== $env"
    conda run -n "$env" python -m pip install "PySide6-Essentials>=6.8,<6.11" pytest pytest-xdist
    conda run -n "$env" python -m pip install --no-deps -e "$repo"
    conda run -n "$env" python -c "import titan_desktop, titan; print('titan', titan.__version__, titan.__file__)"
done
