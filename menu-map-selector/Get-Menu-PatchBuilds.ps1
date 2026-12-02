function Get-MenuPatchBuilds {
    param([string]$Root)
    $builds = @(
        @{
            GameVersion = '0.1.3.1'
            Directory = $Root
            BackupSuffix = '.before-custom-maps.bak'
        },
        @{
            GameVersion = '0.1.3.3'
            Directory = Join-Path (Join-Path $Root 'builds') '0.1.3.3'
            BackupSuffix = '.before-custom-maps-0.1.3.3.bak'
        },
        @{
            GameVersion = '0.1.3.5'
            Directory = Join-Path (Join-Path $Root 'builds') '0.1.3.5'
            BackupSuffix = '.before-custom-maps-0.1.3.5.bak'
        },
        @{
            GameVersion = '0.1.4.7'
            Directory = Join-Path (Join-Path $Root 'builds') '0.1.4.7'
            BackupSuffix = '.before-custom-maps-0.1.4.7.bak'
        },
        @{
            GameVersion = '0.1.4.8'
            Directory = Join-Path (Join-Path $Root 'builds') '0.1.4.8'
            BackupSuffix = '.before-custom-maps-0.1.4.8.bak'
        }
    )
    foreach ($build in $builds) {
        $manifest = Join-Path $build.Directory 'menu-patch-data.json'
        [pscustomobject]@{
            GameVersion = $build.GameVersion
            Directory = $build.Directory
            BackupSuffix = $build.BackupSuffix
            Spec = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
        }
    }
}

function Find-MenuPatchBuild {
    param([object[]]$Builds, [string]$Sha256)
    foreach ($build in $Builds) {
        $spec = $build.Spec
        if ($Sha256 -eq $spec.original_sha256) {
            return [pscustomobject]@{ Build = $build; Kind = 'Original'; PreviousMenu = $null }
        }
        if ($Sha256 -eq $spec.patched_sha256) {
            return [pscustomobject]@{ Build = $build; Kind = 'Patched'; PreviousMenu = $null }
        }
        if ($Sha256 -eq $spec.prior_patch_sha256) {
            return [pscustomobject]@{ Build = $build; Kind = 'PreviousCli'; PreviousMenu = $null }
        }
        $previous = $spec.previous_menu_versions | Where-Object { $_.sha256 -eq $Sha256 } | Select-Object -First 1
        if ($null -ne $previous) {
            return [pscustomobject]@{ Build = $build; Kind = 'PreviousMenu'; PreviousMenu = $previous }
        }
    }
}
