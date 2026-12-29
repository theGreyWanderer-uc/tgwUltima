# Install titan-desktop (editable) + PySide6 into the conda envs that hold titan.
# --no-deps on the editable install keeps pip from replacing an editable titan with a wheel.
param([string[]]$Envs = @("titanDev"))

$repo = Split-Path -Parent $PSScriptRoot
foreach ($envName in $Envs) {
    Write-Host "== $envName" -ForegroundColor Cyan
    conda run -n $envName python -m pip install "PySide6-Essentials>=6.8,<6.11" pytest pytest-xdist
    conda run -n $envName python -m pip install --no-deps -e $repo
    conda run -n $envName python -c "import titan_desktop, titan; print('titan', titan.__version__, titan.__file__)"
}
