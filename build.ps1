# Run from a Python 3.12 environment with requirements.txt installed.
param([string]$OutputDirectory = (Join-Path $PSScriptRoot 'dist'))
$ErrorActionPreference = 'Stop'
$python = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$pyRoot = & $python -c "import sys; print(sys.base_prefix)"
if ($LASTEXITCODE) { throw 'Python 3.12 is required.' }
$oldPath = $env:Path
$work = Join-Path $OutputDirectory '.build'
Push-Location $PSScriptRoot
try {
    # Avoid bundling unrelated runtime DLLs from other programs on PATH.
    $env:Path = "$(Split-Path $python);$pyRoot;$pyRoot\Scripts;$env:SystemRoot\System32;$env:SystemRoot"
    & $python -m PyInstaller --noconfirm --clean --windowed --onefile --noupx --name "KIRI INSV Combiner v0.2.1" --specpath $work --workpath $work --distpath $OutputDirectory --icon "$PSScriptRoot\assets\app.ico" --add-data "$PSScriptRoot\assets;assets" --add-data "$PSScriptRoot\notices;notices" --add-data "$PSScriptRoot\LICENSE;." "$PSScriptRoot\app.py"
    if ($LASTEXITCODE) { throw 'Windows build failed.' }
} finally {
    $env:Path = $oldPath
    Pop-Location
}
