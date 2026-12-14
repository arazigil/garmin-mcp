$ErrorActionPreference = "Stop"

$projectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$configFile = Join-Path $env:USERPROFILE ".codex\config.toml"
$keyDir = Join-Path $env:USERPROFILE ".config\garmin"
$keyFile = Join-Path $keyDir "connect-personal-api-key"
$bundledExe = Join-Path $PSScriptRoot "garmin-personal-mcp.exe"
$installDir = Join-Path $env:LOCALAPPDATA "GarminMcp"
$installedExe = Join-Path $installDir "garmin-personal-mcp.exe"
$venvPython = Join-Path $projectDir ".venv\Scripts\python.exe"

function Read-GarminKey {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing

    $form = New-Object System.Windows.Forms.Form
    $form.Text = "Garmin MCP setup"
    $form.Size = New-Object System.Drawing.Size(500, 170)
    $form.StartPosition = "CenterScreen"
    $form.TopMost = $true

    $label = New-Object System.Windows.Forms.Label
    $label.Text = "Enter your Garmin Personal API key:"
    $label.AutoSize = $true
    $label.Location = New-Object System.Drawing.Point(15, 15)

    $input = New-Object System.Windows.Forms.TextBox
    $input.UseSystemPasswordChar = $true
    $input.Width = 450
    $input.Location = New-Object System.Drawing.Point(15, 42)

    $ok = New-Object System.Windows.Forms.Button
    $ok.Text = "Save"
    $ok.DialogResult = [System.Windows.Forms.DialogResult]::OK
    $ok.Location = New-Object System.Drawing.Point(300, 80)

    $cancel = New-Object System.Windows.Forms.Button
    $cancel.Text = "Cancel"
    $cancel.DialogResult = [System.Windows.Forms.DialogResult]::Cancel
    $cancel.Location = New-Object System.Drawing.Point(390, 80)

    $form.Controls.AddRange(@($label, $input, $ok, $cancel))
    $form.AcceptButton = $ok
    $form.CancelButton = $cancel

    if ($form.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
        throw "Key entry cancelled."
    }
    if ([string]::IsNullOrWhiteSpace($input.Text)) {
        throw "No Garmin API key was entered."
    }
    return $input.Text.Trim()
}

$serverCommand = $null
$serverArgs = @()

if (Test-Path $bundledExe) {
    New-Item -ItemType Directory -Force -Path $installDir | Out-Null
    Copy-Item -Force $bundledExe $installedExe
    $serverCommand = $installedExe
    Write-Host "Using bundled Garmin MCP executable. Python is not required."
} else {
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
        throw "No bundled EXE found. Install Python 3.12+ or use a release package containing garmin-personal-mcp.exe."
    }
    & py -3.12 --version
    if ($LASTEXITCODE -ne 0) {
        throw "Python 3.12+ is required when installing from source."
    }
    if (-not (Test-Path $venvPython)) {
        & py -3.12 -m venv (Join-Path $projectDir ".venv")
    }
    & $venvPython -m pip install -e $projectDir
    $serverCommand = $venvPython
    $serverArgs = @("-m", "garmin_mcp.server")
}

$key = Read-GarminKey
New-Item -ItemType Directory -Force -Path $keyDir | Out-Null
$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($keyFile, $key, $utf8)

if (Test-Path $configFile) {
    $config = Get-Content -Raw $configFile
    if ($config -notmatch '(?m)^\[mcp_servers\.garmin_personal_local\]') {
        $commandToml = $serverCommand.Replace('\', '/')
        $argsToml = if ($serverArgs.Count -eq 0) { "[]" } else { '["' + ($serverArgs -join '", "') + '"]' }
        $config += "`r`n`r`n[mcp_servers.garmin_personal_local]`r`ncommand = `"$commandToml`"`r`nargs = $argsToml`r`n"
        [System.IO.File]::WriteAllText($configFile, $config, $utf8)
        Write-Host "Added garmin_personal_local to $configFile"
    }
}

Write-Host "Garmin MCP installed. Restart Codex to load it."
