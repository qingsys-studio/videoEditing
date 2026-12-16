#Requires -Version 5.1
<#
.SYNOPSIS
  ClipForge Studio 统一语义化版本号 (X.Y.Z) 识别、校验与同步模块。
#>

function Test-SemVerXYZ {
    param([string]$Version)
    return ($Version -match '^\d+\.\d+\.\d+$')
}

function Get-PreviousVersionInfo {
    param([string]$RepoRoot)

    $versionFile = Join-Path $RepoRoot 'source\VERSION'
    $fileVer = '0.1.0'
    if (Test-Path -LiteralPath $versionFile) {
        $raw = (Get-Content -LiteralPath $versionFile -Raw -Encoding UTF8).Trim()
        if ($raw -match '^(\d+\.\d+\.\d+)') {
            $fileVer = $Matches[1]
        }
    }

    $lastTagVer = ''
    try {
        $tags = @(git -C $RepoRoot tag --list 'v*' --sort=-v:refname 2>$null)
        foreach ($t in $tags) {
            if ($t -match '^v(\d+\.\d+\.\d+)$') {
                $lastTagVer = $Matches[1]
                break
            }
        }
    } catch {
        $lastTagVer = ''
    }

    $parts = $fileVer.Split('.')
    $nextPatch = "$($parts[0]).$($parts[1]).$([int]$parts[2] + 1)"

    return @{
        FileVersion    = $fileVer
        LastGitTagVer  = $lastTagVer
        NextPatch      = $nextPatch
        VersionFile    = $versionFile
    }
}

function Prompt-ReleaseVersion {
    param(
        [string]$RepoRoot,
        [string]$ExplicitVersion = '',
        [ValidateSet('KeepCurrent', 'BumpPatch')]
        [string]$DefaultBehavior = 'KeepCurrent',
        [switch]$NonInteractive
    )

    $info = Get-PreviousVersionInfo -RepoRoot $RepoRoot
    $defaultVer = if ($DefaultBehavior -eq 'BumpPatch') { $info.NextPatch } else { $info.FileVersion }

    Write-Host "[版本识别] 当前 VERSION 文件 : $($info.FileVersion)" -ForegroundColor Cyan
    if ($info.LastGitTagVer) {
        Write-Host "[版本识别] 上一个 Git Tag    : v$($info.LastGitTagVer)" -ForegroundColor Cyan
    } else {
        Write-Host "[版本识别] 上一个 Git Tag    : (暂无 vX.Y.Z 标签)" -ForegroundColor DarkGray
    }
    Write-Host "[版本建议] 下一个修订版本号  : $($info.NextPatch)" -ForegroundColor Cyan
    Write-Host ""

    if (-not [string]::IsNullOrWhiteSpace($ExplicitVersion)) {
        $clean = $ExplicitVersion.Trim().TrimStart('v', 'V')
        if (-not (Test-SemVerXYZ -Version $clean)) {
            throw "无效的版本号格式 '$ExplicitVersion'，必须严格符合 X.Y.Z（例如 0.2.0）。"
        }
        return $clean
    }

    if ($NonInteractive) {
        return $defaultVer
    }

    while ($true) {
        $prompt = "请输入版本号 X.Y.Z (直接回车使用 $defaultVer，输入 keep 保持 $($info.FileVersion))"
        $inputVal = Read-Host $prompt
        if ([string]::IsNullOrWhiteSpace($inputVal)) {
            return $defaultVer
        }
        $trimmed = $inputVal.Trim()
        if ($trimmed.ToLowerInvariant() -eq 'keep') {
            return $info.FileVersion
        }
        $candidate = $trimmed.TrimStart('v', 'V')
        if (Test-SemVerXYZ -Version $candidate) {
            return $candidate
        }
        Write-Host "[格式错误] '$inputVal' 不符合 X.Y.Z 格式（例如 0.2.0、1.0.1），请重新输入。" -ForegroundColor Red
    }
}

function Sync-ProjectVersion {
    param(
        [string]$RepoRoot,
        [string]$Version
    )

    if (-not (Test-SemVerXYZ -Version $Version)) {
        throw "Sync-ProjectVersion 收到非法版本号: $Version"
    }

    $utf8NoBom = [System.Text.UTF8Encoding]::new($false)

    # 1. source/VERSION (唯一权威文件)
    $versionFile = Join-Path $RepoRoot 'source\VERSION'
    [System.IO.File]::WriteAllText($versionFile, "$Version`n", $utf8NoBom)

    # 2. desktop-ui/package.json
    $pkgJson = Join-Path $RepoRoot 'desktop-ui\package.json'
    if (Test-Path -LiteralPath $pkgJson) {
        $txt = [System.IO.File]::ReadAllText($pkgJson, $utf8NoBom)
        $updated = [regex]::Replace($txt, '("version"\s*:\s*")[^"]+(")', "`${1}$Version`${2}", 1)
        [System.IO.File]::WriteAllText($pkgJson, $updated, $utf8NoBom)
    }

    # 3. desktop-shell/ClipForgeStudio.csproj
    $shellCsproj = Join-Path $RepoRoot 'desktop-shell\ClipForgeStudio.csproj'
    if (Test-Path -LiteralPath $shellCsproj) {
        $txt = [System.IO.File]::ReadAllText($shellCsproj, $utf8NoBom)
        $updated = [regex]::Replace($txt, '(<Version>)[^<]+(</Version>)', "`${1}$Version`${2}", 1)
        [System.IO.File]::WriteAllText($shellCsproj, $updated, $utf8NoBom)
    }

    # 4. source/payload/video-workflow/engine/server.py
    $serverPy = Join-Path $RepoRoot 'source\payload\video-workflow\engine\server.py'
    if (Test-Path -LiteralPath $serverPy) {
        $txt = [System.IO.File]::ReadAllText($serverPy, $utf8NoBom)
        $updated = [regex]::Replace($txt, '(ENGINE_VERSION\s*=\s*")[^"]+(")', "`${1}$Version`${2}", 1)
        [System.IO.File]::WriteAllText($serverPy, $updated, $utf8NoBom)
    }

    Write-Host "[版本同步] 已同步版本号 $Version 至 VERSION / package.json / ClipForgeStudio.csproj / server.py" -ForegroundColor Green
}
