param(
    [ValidateSet('Enable', 'Restore')]
    [string]$Mode = 'Enable',
    [string]$GameExe = ''
)

$ErrorActionPreference = 'Stop'
$temporaryFile = $null
$rollbackPath = $null
$launcherLock = $null
$currentStage = 'preparing the patch'
Write-Host 'Created by SetAName'
Write-Host 'Menu Map Selector v0.3.4'

function Convert-HexToBytes {
    param([string]$Hex)
    if (($Hex.Length % 2) -ne 0) { throw 'Invalid patch byte data.' }
    $result = New-Object byte[] ($Hex.Length / 2)
    for ($i = 0; $i -lt $result.Length; $i++) {
        $result[$i] = [Convert]::ToByte($Hex.Substring($i * 2, 2), 16)
    }
    return ,$result
}

function Get-BytesSha256 {
    param([byte[]]$Bytes)
    $hasher = [System.Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($hasher.ComputeHash($Bytes))).Replace('-', '').ToLowerInvariant() }
    finally { $hasher.Dispose() }
}

function Get-PathSha256 {
    param([string]$Path)
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Assert-PlainPath([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw ('This path is a link or reparse point: ' + $Path)
    }
}

try {
    . (Join-Path $PSScriptRoot 'Get-Menu-PatchBuilds.ps1')
    $builds = @(Get-MenuPatchBuilds $PSScriptRoot)
    if ([string]::IsNullOrWhiteSpace($GameExe)) {
        $candidates = @((Join-Path $PSScriptRoot 'game.exe'))
        $programFilesX86 = [Environment]::GetFolderPath([Environment+SpecialFolder]::ProgramFilesX86)
        if ($programFilesX86) {
            $candidates += Join-Path $programFilesX86 'Steam\steamapps\common\Groundwork Simulator\game.exe'
        }
        foreach ($candidate in $candidates) {
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { $GameExe = $candidate; break }
        }
    }
    if ([string]::IsNullOrWhiteSpace($GameExe)) {
        Add-Type -AssemblyName System.Windows.Forms
        $picker = New-Object System.Windows.Forms.OpenFileDialog
        try {
            $picker.Title = 'Choose Groundwork Simulator game.exe'
            $picker.Filter = 'Groundwork Simulator (game.exe)|game.exe'
            $picker.CheckFileExists = $true
            if ($picker.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
                Write-Host 'Cancelled. No files changed.'
                exit 0
            }
            $GameExe = $picker.FileName
        }
        finally { $picker.Dispose() }
    }
    $GameExe = (Resolve-Path -LiteralPath $GameExe).ProviderPath
    if ([IO.Path]::GetFileName($GameExe) -ine 'game.exe') { throw 'Select the Groundwork Simulator file named game.exe.' }
    Assert-PlainPath $GameExe
    Write-Host ('Game: ' + $GameExe)
    $runningGames = @(Get-Process -Name game -ErrorAction SilentlyContinue | Where-Object {
        try { $_.Path -ieq $GameExe } catch { $false }
    })
    if ($runningGames.Count -gt 0) { throw 'Close Groundwork Simulator before applying or restoring the patch.' }

    $gameDirectory = [IO.Path]::GetDirectoryName($GameExe)
    $launcherFolder = Join-Path $gameDirectory '.groundwork-mod-launcher'
    [void][IO.Directory]::CreateDirectory($launcherFolder)
    Assert-PlainPath $launcherFolder
    $launcherLockPath = Join-Path $launcherFolder 'lock'
    if (Test-Path -LiteralPath $launcherLockPath) { Assert-PlainPath $launcherLockPath }
    try { $launcherLock = [IO.File]::Open($launcherLockPath, 'OpenOrCreate', 'ReadWrite', 'None') }
    catch { throw ('Could not lock the game folder for changes: ' + $_.Exception.Message) }
    if (Test-Path -LiteralPath (Join-Path $launcherFolder 'pending')) {
        throw 'Finish recovery in the Mod Launcher before applying or restoring Menu Map Selector.'
    }

    $currentBytes = [IO.File]::ReadAllBytes($GameExe)
    $currentHash = Get-BytesSha256 $currentBytes
    $match = Find-MenuPatchBuild $builds $currentHash
    if ($null -eq $match) {
        $versions = $builds.GameVersion -join ', '
        throw ('This executable did not match a supported Groundwork Simulator Windows build. Supported versions are ' + $versions + '. No changes made.')
    }
    $build = $match.Build
    $spec = $build.Spec
    $backupPath = $GameExe + $build.BackupSuffix
    $previousMenu = $match.PreviousMenu
    $isPreviousMenu = $match.Kind -eq 'PreviousMenu'
    Write-Host ('Build: Groundwork Simulator ' + $build.GameVersion)

    if ($Mode -eq 'Restore') {
        if ($match.Kind -eq 'Original') { Write-Host 'The original executable is already installed.'; exit 0 }
        $restorePath = $backupPath
        if (!(Test-Path -LiteralPath $backupPath)) {
            $restorePath = Join-Path $launcherFolder ('original-' + $build.GameVersion + '.exe.bak')
        }
        if (!(Test-Path -LiteralPath $restorePath -PathType Leaf)) {
            throw ('The original backup was not found at ' + $backupPath + ' or in the Mod Launcher backup folder.')
        }
        Assert-PlainPath $restorePath
        $outputBytes = [IO.File]::ReadAllBytes($restorePath)
        $expectedHash = [string]$spec.original_sha256
        if ((Get-BytesSha256 $outputBytes) -ne $expectedHash) { throw 'The backup failed verification. Restore stopped.' }
    }
    else {
        if ($match.Kind -eq 'Patched') { Write-Host 'The menu map selector is already enabled.'; exit 0 }
        $expectedInputSize = [long]$spec.file_size
        if ($isPreviousMenu) { $expectedInputSize = [long]$previousMenu.file_size }
        if ($currentBytes.LongLength -ne $expectedInputSize) { throw 'Unexpected executable size. No changes made.' }

        $baseBytes = New-Object byte[] ([int]$spec.file_size)
        [Array]::Copy($currentBytes, 0, $baseBytes, 0, $baseBytes.Length)
        $undoPatches = @()
        if ($isPreviousMenu) { $undoPatches = $previousMenu.patches }
        if ($match.Kind -eq 'PreviousCli') {
            $undoPatches = $spec.prior_patches
        }
        foreach ($prior in $undoPatches) {
            $position = [int]$prior.offset
            $modified = Convert-HexToBytes ([string]$prior.patched)
            $unmodified = Convert-HexToBytes ([string]$prior.original)
            if (($position -lt 0) -or ($modified.Length -ne $unmodified.Length) -or (($position + $modified.Length) -gt $baseBytes.Length)) {
                throw 'Invalid previous-patch bounds. No changes made.'
            }
            for ($i = 0; $i -lt $modified.Length; $i++) {
                if ($baseBytes[$position + $i] -ne $modified[$i]) { throw 'The previous patch bytes do not match. No changes made.' }
            }
            [Array]::Copy($unmodified, 0, $baseBytes, $position, $unmodified.Length)
        }
        if ((Get-BytesSha256 $baseBytes) -ne $spec.original_sha256) { throw 'The original executable could not be verified. No changes made.' }

        $payloadPath = Join-Path $build.Directory ([string]$spec.payload_file)
        $payload = [IO.File]::ReadAllBytes($payloadPath)
        if ((Get-BytesSha256 $payload) -ne $spec.payload_sha256) { throw 'The menu payload failed verification. No changes made.' }
        if (($spec.file_size + $payload.LongLength) -ne $spec.patched_file_size) { throw 'Invalid patched file length. No changes made.' }

        $payloadOffset = $baseBytes.Length
        $offsetProperty = $spec.PSObject.Properties['payload_offset']
        if ($null -ne $offsetProperty) {
            $offset = $offsetProperty.Value
            if ((($offset -isnot [int]) -and ($offset -isnot [long])) -or
                ($offset -lt 0) -or ($offset -gt $baseBytes.Length)) {
                throw 'Invalid payload offset. No changes made.'
            }
            $payloadOffset = [int]$offset
        }

        $outputBytes = New-Object byte[] ([int]$spec.patched_file_size)
        [Array]::Copy($baseBytes, 0, $outputBytes, 0, $payloadOffset)
        foreach ($patch in $spec.patches) {
            $position = [int]$patch.offset
            $before = Convert-HexToBytes ([string]$patch.original)
            $after = Convert-HexToBytes ([string]$patch.patched)
            if (($before.Length -ne $after.Length) -or ($position -lt 0) -or (($position + $after.Length) -gt $payloadOffset)) {
                throw 'Invalid patch bounds or lengths. No changes made.'
            }
            for ($i = 0; $i -lt $before.Length; $i++) {
                if ($outputBytes[$position + $i] -ne $before[$i]) { throw ('Unexpected original bytes at offset ' + $position + '. No changes made.') }
            }
            [Array]::Copy($after, 0, $outputBytes, $position, $after.Length)
        }
        [Array]::Copy($payload, 0, $outputBytes, $payloadOffset, $payload.Length)
        $suffixLength = $baseBytes.Length - $payloadOffset
        [Array]::Copy($baseBytes, $payloadOffset, $outputBytes, ($payloadOffset + $payload.Length), $suffixLength)
        $expectedHash = [string]$spec.patched_sha256
        if ((Get-BytesSha256 $outputBytes) -ne $expectedHash) { throw 'The finished patch failed verification. No changes made.' }

        if (Test-Path -LiteralPath $backupPath) {
            if ((Get-PathSha256 $backupPath) -ne $spec.original_sha256) { throw ('An unrelated backup already exists at ' + $backupPath + '. It was not overwritten.') }
        }
        else {
            $temporaryFile = Join-Path $gameDirectory ('game.original-backup.' + [Guid]::NewGuid().ToString('N') + '.tmp')
            [IO.File]::WriteAllBytes($temporaryFile, $baseBytes)
            if ((Get-PathSha256 $temporaryFile) -ne $spec.original_sha256) { throw 'The original backup failed verification. The executable was not changed.' }
            [IO.File]::Move($temporaryFile, $backupPath)
            $temporaryFile = $null
        }
    }

    $temporaryFile = Join-Path $gameDirectory ('game.menu-maps.' + [Guid]::NewGuid().ToString('N') + '.tmp')
    [IO.File]::WriteAllBytes($temporaryFile, $outputBytes)
    if ((Get-PathSha256 $temporaryFile) -ne $expectedHash) { throw 'The temporary executable failed verification. No replacement was made.' }
    if ((Get-PathSha256 $GameExe) -ne $currentHash) { throw 'The game executable changed during preparation. No replacement was made.' }
    # Windows PowerShell can bind $null to an empty String for this method's
    # third argument. Supply a real, unique path instead. This rollback copy
    # is separate from the verified original backup and cannot overwrite it.
    $rollbackPath = Join-Path $gameDirectory ('game.menu-rollback.' + [Guid]::NewGuid().ToString('N') + '.bak')
    if ([string]::IsNullOrWhiteSpace($rollbackPath) -or (Test-Path -LiteralPath $rollbackPath)) {
        throw 'A valid, unused rollback path could not be prepared. No replacement was made.'
    }
    $currentStage = 'replacing game.exe'
    [IO.File]::Replace($temporaryFile, $GameExe, $rollbackPath)
    $temporaryFile = $null
    if ((Get-PathSha256 $GameExe) -ne $expectedHash) {
        throw ('The installed executable failed verification. The preceding executable is preserved at ' + $rollbackPath)
    }
    Remove-Item -LiteralPath $rollbackPath -Force -ErrorAction SilentlyContinue
    $rollbackPath = $null
    if ($Mode -eq 'Restore') {
        Write-Host 'Restored the original game.exe.' -ForegroundColor Green
    }
    else {
        Write-Host 'Installed the experimental menu map selector.' -ForegroundColor Green
        Write-Host ('Original backup: ' + $backupPath)
        Write-Host 'Clear Steam launch options, put your original map packages in assets\maps, then use New Game.'
    }
}
catch {
    Write-Host ('Stopped while ' + $currentStage + ': ' + $_.Exception.Message) -ForegroundColor Red
    $failure = $_.Exception
    $accessDenied = $false
    while ($failure) {
        if (($failure -is [UnauthorizedAccessException]) -or ($failure.HResult -eq -2147024891)) {
            $accessDenied = $true
            break
        }
        $failure = $failure.InnerException
    }
    if ($accessDenied) {
        Write-Host 'Windows denied file access. Run the CMD file as administrator.'
    }
    if ($rollbackPath -and (Test-Path -LiteralPath $rollbackPath -PathType Leaf)) {
        Write-Host ('The preceding executable is preserved at: ' + $rollbackPath)
    }
    exit 1
}
finally {
    if ($temporaryFile -and (Test-Path -LiteralPath $temporaryFile)) {
        Remove-Item -LiteralPath $temporaryFile -Force -ErrorAction SilentlyContinue
    }
    if ($launcherLock) { $launcherLock.Dispose() }
}
