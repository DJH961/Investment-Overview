<#
.SYNOPSIS
  Write a one-off printable sheet of the developer secrets (RUNBOOK "Recovery kit"),
  or destroy it again.

.DESCRIPTION
  Write:    .\deploy\recovery_sheet.ps1 -OutFile C:\Temp\recovery-sheet.txt
  Destroy:  .\deploy\recovery_sheet.ps1 -Destroy C:\Temp\recovery-sheet.txt

  Every value is typed (or pasted) with hidden input; press Enter on an empty prompt
  to leave an item out. Tier 1 passphrases are asked twice to catch typos. The B2
  key is left off on purpose (together with the passphrases it opens the backups). At the end
  you can add extra items of your own. No secret is stored in this file, and the
  sheet is refused inside OneDrive, Dropbox or this repository.

  -Destroy overwrites the file with random bytes, then deletes it. On an SSD that is
  best effort (the drive may keep old blocks); BitLocker covers the rest.
#>
[CmdletBinding(DefaultParameterSetName = 'Write')]
param(
    [Parameter(Mandatory, ParameterSetName = 'Write')][string]$OutFile,
    [Parameter(Mandatory, ParameterSetName = 'Destroy')][string]$Destroy
)
$ErrorActionPreference = 'Stop'
$Repo = Split-Path -Parent $PSScriptRoot

function Resolve-FullPath([string]$Path) {
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
}

if ($PSCmdlet.ParameterSetName -eq 'Destroy') {
    $target = Resolve-FullPath $Destroy
    if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { throw "No such file: $target" }
    $len = (Get-Item -LiteralPath $target).Length
    $junk = New-Object byte[] ([Math]::Max($len, 1))
    (New-Object Security.Cryptography.RNGCryptoServiceProvider).GetBytes($junk)
    [IO.File]::WriteAllBytes($target, $junk)
    Remove-Item -LiteralPath $target -Force
    Write-Host "Overwritten and deleted: $target"
    Write-Host "Also clear the clipboard history if you pasted values (Win+V -> Clear all)."
    return
}

# --- refuse places that sync or get committed --------------------------------
$target = Resolve-FullPath $OutFile
$blocked = @($env:OneDrive, $env:OneDriveConsumer, $env:OneDriveCommercial, $Repo) |
    Where-Object { $_ } | ForEach-Object { $_.TrimEnd('\') + '\' }
foreach ($b in $blocked) {
    if ($target.StartsWith($b, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to write inside $b (it syncs or is the repo). Pick a local folder such as C:\Temp."
    }
}
if ($target -match '\\(OneDrive|Dropbox)[^\\]*\\') {
    throw 'Refusing to write inside a OneDrive or Dropbox folder. Pick a local folder such as C:\Temp.'
}
if (Test-Path -LiteralPath $target) { throw "File already exists: $target" }
$dir = Split-Path -Parent $target
if (-not (Test-Path -LiteralPath $dir -PathType Container)) { throw "Folder does not exist: $dir" }

# --- prompts ------------------------------------------------------------------
function Read-Secret([string]$Prompt) {
    $secure = Read-Host -Prompt $Prompt -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

$items = @(
    @{ Tier = 1; Name = 'INV_DASHBOARD_DB_PASSPHRASE'; Where = '/opt/investments/app.env' },
    @{ Tier = 1; Name = 'INV_DASHBOARD_BACKUP_PASSPHRASE'; Where = '/opt/investments/app.env (empty = same as DB passphrase)' },
    @{ Tier = 2; Name = 'daniel console password'; Where = 'Hetzner web console login' },
    @{ Tier = 2; Name = 'Laptop SSH key passphrase'; Where = '~\.ssh\id_ed25519 (key file itself: password-manager attachment)' },
    @{ Tier = 2; Name = 'Phone SSH key passphrase'; Where = 'Termius keychain' },
    @{ Tier = 2; Name = 'App login password'; Where = 'https://investments.daniel-henke.de' },
    @{ Tier = 2; Name = 'Tiingo token'; Where = 'app.env INV_DASHBOARD_TIINGO_TOKEN (optional)' }
)

Write-Host 'Hidden input. Press Enter on an empty prompt to skip an item.'
$rows = New-Object System.Collections.Generic.List[object]
foreach ($it in $items) {
    while ($true) {
        $value = Read-Secret "[Tier $($it.Tier)] $($it.Name)"
        if (-not $value -or $it.Tier -ne 1) { break }
        if ((Read-Secret "  again, to check") -ceq $value) { break }
        Write-Host '  The two entries differ; try again.' -ForegroundColor Yellow
    }
    if ($value) { $rows.Add(@{ Tier = $it.Tier; Name = $it.Name; Where = $it.Where; Value = $value }) }
}
while ($true) {
    $name = Read-Host -Prompt 'Extra item name (Enter to finish)'
    if (-not $name) { break }
    $value = Read-Secret "  $name"
    if ($value) { $rows.Add(@{ Tier = 2; Name = $name; Where = '(your own item)'; Value = $value }) }
}
if ($rows.Count -eq 0) { Write-Host 'Nothing entered; no file written.'; return }

# --- the sheet ----------------------------------------------------------------
$sb = New-Object Text.StringBuilder
[void]$sb.AppendLine('INVESTMENT OVERVIEW - RECOVERY SHEET')
[void]$sb.AppendLine("Written $(Get-Date -Format 'yyyy-MM-dd'). See deploy/RUNBOOK.md 'Recovery kit'.")
[void]$sb.AppendLine('Tier 1 cannot be replaced: without it the database and all backups are unreadable.')
foreach ($tier in 1, 2) {
    [void]$sb.AppendLine('')
    [void]$sb.AppendLine("=== Tier $tier ===")
    foreach ($r in ($rows | Where-Object { $_.Tier -eq $tier })) {
        [void]$sb.AppendLine('')
        [void]$sb.AppendLine("$($r.Name)    [$($r.Where)]")
        [void]$sb.AppendLine("    $($r.Value)")
        [void]$sb.AppendLine("    length $($r.Value.Length)")
    }
}
[void]$sb.AppendLine('')
[void]$sb.AppendLine('Deliberately NOT on this sheet: the B2 application key. With it, whoever holds this')
[void]$sb.AppendLine('sheet could download the backups and decrypt them. Make a new one instead: Backblaze ->')
[void]$sb.AppendLine('Application Keys (bucket Investment-Overview only), put it in ~/b2.env and')
[void]$sb.AppendLine('/opt/investments/rclone.conf, delete the old key (RUNBOOK "Recovery kit", Tier 3).')
[IO.File]::WriteAllText($target, $sb.ToString(), (New-Object Text.UTF8Encoding($false)))
$rows.Clear()

Write-Host ''
Write-Host "Written: $target ($($sb.Length) characters)"
Write-Host 'Next: print it (a monospace font shows 0/O and l/1 clearly), copy the values where'
Write-Host 'they belong, then destroy it:'
Write-Host "  .\deploy\recovery_sheet.ps1 -Destroy $target"
