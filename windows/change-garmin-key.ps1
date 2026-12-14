$ErrorActionPreference = "Stop"

$keyDir = Join-Path $env:USERPROFILE ".config\garmin"
$keyFile = Join-Path $keyDir "connect-personal-api-key"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$form = New-Object System.Windows.Forms.Form
$form.Text = "Change Garmin MCP key"
$form.Size = New-Object System.Drawing.Size(500, 170)
$form.StartPosition = "CenterScreen"
$form.TopMost = $true

$label = New-Object System.Windows.Forms.Label
$label.Text = "Enter your new Garmin Personal API key:"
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
    exit 1
}
if ([string]::IsNullOrWhiteSpace($input.Text)) {
    throw "No Garmin API key was entered."
}

New-Item -ItemType Directory -Force -Path $keyDir | Out-Null
$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($keyFile, $input.Text.Trim(), $utf8)
Write-Host "Garmin API key saved to $keyFile"
