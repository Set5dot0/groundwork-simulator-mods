param([string]$GameExe = '')

$ErrorActionPreference = 'Stop'
$report = New-Object 'System.Collections.Generic.List[string]'
$outputPath = Join-Path $PSScriptRoot 'Groundwork_Menu_Report.txt'

function Add-Line {
    param([string]$Value = '')
    $report.Add($Value)
    Write-Host $Value
}

function Read-GameMemory {
    param([IntPtr]$Handle, [UInt64]$Address, [int]$Count)
    if (($Count -lt 1) -or ($Count -gt 327680)) { throw 'Invalid diagnostic read length.' }
    if (($Address -lt 65536) -or ($Address -gt 140737488355327)) { throw 'Invalid diagnostic address.' }
    $buffer = New-Object byte[] $Count
    $received = [IntPtr]::Zero
    $ok = [GroundworkMenuReadOnly]::ReadProcessMemory($Handle, [IntPtr]([long]$Address), $buffer, [IntPtr]$Count, [ref]$received)
    if ((-not $ok) -or ($received.ToInt64() -ne $Count)) {
        $errorCode = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
        throw ('Could not read the live menu data (Windows error ' + $errorCode + ').')
    }
    return ,$buffer
}

function Read-GameString {
    param([IntPtr]$Handle, [byte[]]$Row, [int]$Offset)
    $capacity = [BitConverter]::ToUInt64($Row, $Offset)
    $pointer = [BitConverter]::ToUInt64($Row, $Offset + 8)
    $length = [BitConverter]::ToUInt64($Row, $Offset + 16)
    if ($length -eq 0) { return '<empty>' }
    if (($length -gt 2048) -or ($length -gt $capacity)) { return '<unexpected string layout>' }
    $bytes = Read-GameMemory $Handle $pointer ([int]$length)
    return [Text.Encoding]::UTF8.GetString($bytes).Replace("`r", ' ').Replace("`n", ' ')
}

function Inspect-Maps {
    param([string]$ExecutablePath)
    $mapDirectory = Join-Path ([IO.Path]::GetDirectoryName($ExecutablePath)) 'assets\maps'
    Add-Line ''
    Add-Line ('Map folder: ' + $mapDirectory)
    if (-not (Test-Path -LiteralPath $mapDirectory -PathType Container)) {
        Add-Line 'Map folder is missing.'
        return
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $maps = @(Get-ChildItem -LiteralPath $mapDirectory -Filter '*.groundwork-simulator-map' -File | Sort-Object Name)
    Add-Line ('Map packages directly in folder: ' + $maps.Count)
    $slugs = @{}
    foreach ($map in $maps) {
        Add-Line ('  File: ' + $map.Name + ' | bytes=' + $map.Length)
        $archive = $null
        try {
            $archive = [IO.Compression.ZipFile]::OpenRead($map.FullName)
            $entry = $archive.GetEntry('manifest.json')
            if ($null -eq $entry) { throw 'The package has no manifest.json at its root.' }
            if ($entry.Length -gt 262144) { throw 'The manifest is larger than expected; it was not read.' }
            $reader = New-Object IO.StreamReader ($entry.Open())
            try { $manifest = $reader.ReadToEnd() | ConvertFrom-Json }
            finally { $reader.Dispose() }
            Add-Line ('    Name: ' + [string]$manifest.name)
            Add-Line ('    Slug: ' + [string]$manifest.slug)
            Add-Line ('    Format: ' + [string]$manifest.format + ' | version=' + [string]$manifest.formatVersion + ' | bevy=' + [string]$manifest.compatibility.bevy)
            if ([string]::IsNullOrWhiteSpace([string]$manifest.name)) { Add-Line '    NOTE: Map name is empty.' }
            if ($manifest.format -ne 'groundwork-simulator-map') { Add-Line '    NOTE: Unexpected map format.' }
            if ($manifest.compatibility.bevy -ne $true) { Add-Line '    NOTE: Bevy compatibility is not enabled.' }
            $slug = [string]$manifest.slug
            if ($slug) {
                if ($slugs.ContainsKey($slug)) { Add-Line ('    NOTE: Duplicate slug, also used by ' + $slugs[$slug]) }
                else { $slugs[$slug] = $map.Name }
            }
        }
        catch { Add-Line ('    Manifest read failed: ' + $_.Exception.Message) }
        finally { if ($null -ne $archive) { $archive.Dispose() } }
    }
    $nested = @(Get-ChildItem -LiteralPath $mapDirectory -Directory | ForEach-Object {
        Get-ChildItem -LiteralPath $_.FullName -Filter '*.groundwork-simulator-map' -File -Recurse
    })
    if ($nested.Count -gt 0) {
        Add-Line ('Map packages inside subfolders: ' + $nested.Count)
        foreach ($map in $nested) { Add-Line ('  Nested: ' + $map.FullName.Substring($mapDirectory.Length + 1)) }
    }
}

try {
    Add-Line 'Groundwork Simulator menu diagnostics v5'
    Add-Line ('Time: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'))
    Add-Line ('64-bit PowerShell: ' + [Environment]::Is64BitProcess)
    Add-Line 'Read-only: this script does not install a patch, modify the game or change maps/saves.'
    Add-Line ''
    . (Join-Path $PSScriptRoot 'Get-Menu-PatchBuilds.ps1')
    $builds = @(Get-MenuPatchBuilds $PSScriptRoot)
    $games = @(Get-Process -Name game -ErrorAction SilentlyContinue)
    $paths = New-Object 'System.Collections.Generic.List[string]'
    if ($GameExe) { $paths.Add((Resolve-Path -LiteralPath $GameExe).ProviderPath) }
    foreach ($game in $games) {
        try {
            $path = $game.MainModule.FileName
            $isGroundworkPath = $path -match '(?i)(^|[\\/])Groundwork Simulator[\\/]game\.exe$'
            if ($path -and $isGroundworkPath -and (-not $paths.Contains($path))) { $paths.Add($path) }
        }
        catch { Add-Line ('Cannot inspect game process ' + $game.Id + ': ' + $_.Exception.Message) }
    }
    $localGame = Join-Path $PSScriptRoot 'game.exe'
    if ((Test-Path -LiteralPath $localGame -PathType Leaf) -and (-not $paths.Contains($localGame))) {
        $paths.Add($localGame)
    }
    $programFilesX86 = [Environment]::GetFolderPath([Environment+SpecialFolder]::ProgramFilesX86)
    if ($programFilesX86) {
        $usual = Join-Path $programFilesX86 'Steam\steamapps\common\Groundwork Simulator\game.exe'
        if ((Test-Path -LiteralPath $usual -PathType Leaf) -and (-not $paths.Contains($usual))) {
            $paths.Add($usual)
        }
    }
    if ($paths.Count -eq 0) {
        Add-Type -AssemblyName System.Windows.Forms
        $picker = New-Object Windows.Forms.OpenFileDialog
        try {
            $picker.Title = 'Select Groundwork Simulator game.exe for the read-only report'
            $picker.Filter = 'Groundwork Simulator (game.exe)|game.exe'
            if ($picker.ShowDialog() -eq [Windows.Forms.DialogResult]::OK) { $paths.Add($picker.FileName) }
        }
        finally { $picker.Dispose() }
    }

    if ([Environment]::Is64BitProcess) {
        Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class GroundworkMenuReadOnly {
    [DllImport("kernel32.dll", SetLastError=true)]
    public static extern IntPtr OpenProcess(uint access, bool inherit, int processId);
    [DllImport("kernel32.dll", SetLastError=true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool ReadProcessMemory(IntPtr process, IntPtr address, [Out] byte[] buffer, IntPtr size, out IntPtr bytesRead);
    [DllImport("kernel32.dll", SetLastError=true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool CloseHandle(IntPtr handle);
}
'@
    }

    $liveCount = 0
    foreach ($path in $paths) {
        Add-Line ('Executable: ' + $path)
        $file = Get-Item -LiteralPath $path
        $hash = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
        $match = Find-MenuPatchBuild $builds $hash
        $label = 'Unknown executable version or modifications'
        $canReadCatalog = $false
        $stateLength = 0
        $updateRva = $null
        $updateLength = 0
        $worldPathRva = $null
        $stateRva = $null
        if ($null -ne $match) {
            $build = $match.Build
            $spec = $build.Spec
            $label = 'Groundwork Simulator ' + $build.GameVersion
            switch ($match.Kind) {
                'Original' { $label += ' original executable' }
                'PreviousCli' { $label += ' CLI-only custom-map patch' }
                'PreviousMenu' {
                    $label += ' menu patch ' + $match.PreviousMenu.version
                    $canReadCatalog = $true
                    $stateLength = 64
                    if ($match.PreviousMenu.version -in @('0.2-menu-picker', '0.2.2-menu-catalog-initialization')) {
                        $stateLength = 8
                    }
                }
                'Patched' {
                    $label += ' menu patch ' + $spec.version
                    $canReadCatalog = $true
                    $stateLength = 64
                    if ($spec.test_addresses.world_path_entry) {
                        $worldPathRva = [UInt64]$spec.test_addresses.world_path_entry - [UInt64]0x140000000
                    }
                }
            }
            if ($canReadCatalog) {
                $updateRva = [UInt64]$spec.test_addresses.capture_entry - [UInt64]0x140000000
                $updateLength = [int]($spec.test_addresses.capture_continuation - $spec.test_addresses.capture_entry)
                $stateRva = [UInt64]$spec.test_addresses.state - [UInt64]0x140000000
            }
        }
        Add-Line ('Installed version: ' + $label)
        Add-Line ('Bytes: ' + $file.Length)
        Add-Line ('SHA-256: ' + $hash)
        Inspect-Maps $path
        Add-Line ''
        foreach ($game in $games) {
            try {
                if ($game.MainModule.FileName -ine $path) { continue }
                $liveCount++
                Add-Line ('Live game process: ' + $game.Id)
                if (-not [Environment]::Is64BitProcess) { Add-Line 'Live reading needs 64-bit PowerShell. Run Collect_Diagnostics.cmd.'; continue }
                if (-not $canReadCatalog) { Add-Line 'Live catalog reading skipped: this executable is not a recognized menu patch.'; continue }
                $handle = [GroundworkMenuReadOnly]::OpenProcess(1040, $false, $game.Id)
                if ($handle -eq [IntPtr]::Zero) {
                    Add-Line ('Live menu read could not open the game (Windows error ' + [Runtime.InteropServices.Marshal]::GetLastWin32Error() + ').')
                    continue
                }
                try {
                    $imageBase = [UInt64]$game.MainModule.BaseAddress.ToInt64()
                    $hook = Read-GameMemory $handle ($imageBase + $updateRva) $updateLength
                    Add-Line ('Live update hook bytes: ' + [BitConverter]::ToString($hook).Replace('-', ''))
                    if ($null -ne $worldPathRva) {
                        $worldHook = Read-GameMemory $handle ($imageBase + $worldPathRva) 5
                        Add-Line ('World-loader selected-path hook: ' + [BitConverter]::ToString($worldHook).Replace('-', ''))
                    }
                    $state = Read-GameMemory $handle ($imageBase + $stateRva) $stateLength
                    if ($stateLength -eq 64) {
                        Add-Line ('Discovery captures before UI: ' + [BitConverter]::ToUInt64($state, 32))
                        Add-Line ('Map-page builds: ' + [BitConverter]::ToUInt64($state, 40))
                        Add-Line ('First build catalog: 0x' + [BitConverter]::ToUInt64($state, 56).ToString('X'))
                        Add-Line ('Last build catalog: 0x' + [BitConverter]::ToUInt64($state, 48).ToString('X'))
                    }
                    $catalogAddress = [BitConverter]::ToUInt64($state, 0)
                    Add-Line ('Captured catalog address: 0x' + $catalogAddress.ToString('X'))
                    if ($catalogAddress -eq 0) {
                        Add-Line 'RESULT: The patch has not captured a map catalog. Its row builder has no map names to show.'
                        continue
                    }
                    $header = Read-GameMemory $handle $catalogAddress 24
                    $capacity = [BitConverter]::ToUInt64($header, 0)
                    $mapData = [BitConverter]::ToUInt64($header, 8)
                    $count = [BitConverter]::ToUInt64($header, 16)
                    Add-Line ('Live catalog: capacity=' + $capacity + ' | maps=' + $count)
                    if (($count -gt 4096) -or ($count -gt $capacity)) {
                        Add-Line 'RESULT: The captured header is not a valid map catalog. No deeper memory was read.'
                        continue
                    }
                    if ($count -eq 0) {
                        Add-Line 'RESULT: The captured map catalog is empty.'
                        continue
                    }
                    $shown = [Math]::Min([int]$count, 64)
                    $rows = Read-GameMemory $handle $mapData ($shown * 80)
                    for ($index = 0; $index -lt $shown; $index++) {
                        $name = Read-GameString $handle $rows ($index * 80 + 32)
                        $slug = Read-GameString $handle $rows ($index * 80 + 56)
                        Add-Line ('  Live map [' + $index + ']: ' + $name + ' | slug=' + $slug)
                    }
                    if ($count -gt $shown) { Add-Line ('  Additional map rows omitted: ' + ($count - $shown)) }
                    Add-Line 'RESULT: The live catalog contains map rows; use the names above to check discovery versus display.'
                }
                finally { [void][GroundworkMenuReadOnly]::CloseHandle($handle) }
            }
            catch { Add-Line ('Live menu read failed: ' + $_.Exception.Message) }
        }
        Add-Line ''
    }
    if ($liveCount -eq 0) { Add-Line 'No matching running game was readable. Leave the game at the blank map menu and run this again for the live catalog check.' }
    if ($paths.Count -eq 0) { Add-Line 'No executable was selected.' }
}
catch { Add-Line ('Diagnostic error: ' + $_.Exception.Message) }
finally {
    try { $report | Set-Content -LiteralPath $outputPath -Encoding UTF8 }
    catch {
        $outputPath = Join-Path ([IO.Path]::GetTempPath()) 'Groundwork_Menu_Report.txt'
        $report | Set-Content -LiteralPath $outputPath -Encoding UTF8
    }
    Write-Host ''
    Write-Host ('Report saved: ' + $outputPath) -ForegroundColor Green
    Write-Host 'Send Groundwork_Menu_Report.txt along with a screenshot of the blank menu.'
}
