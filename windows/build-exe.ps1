$ErrorActionPreference = "Stop"

$projectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$entryPoint = Join-Path $projectDir "garmin_mcp\server.py"
$outputExe = Join-Path $PSScriptRoot "garmin-personal-mcp.exe"

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python 3.12+ is required on the build machine."
}

& py -3.12 -m pip install -e $projectDir pyinstaller
& py -3.12 -m PyInstaller --noconfirm --clean --onefile --name garmin-personal-mcp --paths $projectDir --collect-submodules garmin_personal_api --hidden-import mcp.server.fastmcp --hidden-import mcp.server.stdio $entryPoint
Copy-Item -Force (Join-Path $projectDir "dist\garmin-personal-mcp.exe") $outputExe
Write-Host "Built $outputExe"
Write-Host "Distribute this EXE together with install-garmin-mcp.cmd and install-garmin-mcp.ps1."
