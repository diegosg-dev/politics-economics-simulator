# Builds the unpackaged app into dist\Mandate. Needs requirements-dev.txt installed.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
python -m PyInstaller "$PSScriptRoot\launcher.py" `
    --name Mandate --onedir --windowed --noconfirm --clean --log-level WARN `
    --paths $root `
    --icon "$PSScriptRoot\mandate.ico" `
    --add-data "$root\src\web\index.html;src\web" `
    --add-data "$root\src\web\explorer.html;src\web" `
    --add-data "$root\src\web\static;src\web\static" `
    --distpath "$root\dist" --workpath "$root\build" --specpath "$root\build"
if ($LASTEXITCODE) { throw "PyInstaller failed with exit code $LASTEXITCODE" }
