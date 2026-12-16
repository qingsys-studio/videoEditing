#Requires -Version 5.1
<#
.SYNOPSIS
  GitHub 一键安全提交推送脚本（支持 X.Y.Z 版本号识别、递增/手动输入与自动打 Tag）。
.PARAMETER Version
  可选：显式指定 X.Y.Z 版本号（未传入时交互提示，默认建议递增修订号）。
#>
param(
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location -LiteralPath $RepoRoot

. (Join-Path $PSScriptRoot "lib\VersionManager.ps1")

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  ClipForge Studio · GitHub 一键安全提交与版本发布" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

if (-not (Test-Path -LiteralPath (Join-Path $RepoRoot ".git"))) {
    Write-Host "[错误] 当前目录不是有效的 Git 仓库: $RepoRoot" -ForegroundColor Red
    exit 1
}

$OriginUrl = (git remote get-url origin 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $OriginUrl) {
    Write-Host "[错误] 未检测到名为 origin 的远程仓库，请先执行 git remote add origin <URL>" -ForegroundColor Red
    exit 1
}

$Branch = (git rev-parse --abbrev-ref HEAD 2>$null).Trim()
Write-Host "[仓库路径] $RepoRoot"
Write-Host "[当前分支] $Branch"
Write-Host "[远程地址] $OriginUrl"
Write-Host ""

# 1. 识别上一个版本号并确认本次提交版本号 (X.Y.Z)
$PrevInfo = Get-PreviousVersionInfo -RepoRoot $RepoRoot
$TargetVersion = Prompt-ReleaseVersion -RepoRoot $RepoRoot -ExplicitVersion $Version -DefaultBehavior BumpPatch
if ($TargetVersion -ne $PrevInfo.FileVersion) {
    Sync-ProjectVersion -RepoRoot $RepoRoot -Version $TargetVersion
} else {
    Write-Host "[版本保持] 保持当前版本号 $TargetVersion" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "--- 当前变更状态 (git status -s) ---" -ForegroundColor Yellow
git status -s
Write-Host "------------------------------------" -ForegroundColor Yellow
Write-Host ""

# 2. 安全防泄漏拦截
$Porcelain = git status --porcelain
$Leaks = @()
foreach ($line in $Porcelain) {
    if (-not $line) { continue }
    $rel = $line.Substring(3).Trim().Trim('"')
    if ($rel -match '(^|[\\/])(llm-config\.yaml|motion-studio\.yaml|studio-settings\.yaml)$') {
        $Leaks += "[敏感配置] $rel"
    }
    if ($rel -match '^dist[\\/].*\.exe$') {
        $Leaks += "[大体积安装包] $rel"
    }
}

if ($Leaks.Count -gt 0) {
    Write-Host "[安全拦截] 检测到以下未忽略的敏感文件或安装包将被提交：" -ForegroundColor Red
    foreach ($l in $Leaks) { Write-Host "  - $l" -ForegroundColor Red }
    Write-Host "已中止提交！请检查根目录 .gitignore 或移除暂存区文件后重试。" -ForegroundColor Red
    exit 2
}

$NowTs = Get-Date -Format "yyyy-MM-dd HH:mm"
$DefaultMsg = "release: v$TargetVersion - update ClipForgeStudio ($NowTs)"
$InputMsg = Read-Host "请输入提交说明 (直接回车使用默认: $DefaultMsg)"
$CommitMsg = if ([string]::IsNullOrWhiteSpace($InputMsg)) { $DefaultMsg } else { "v${TargetVersion}: $($InputMsg.Trim())" }

Write-Host ""
Write-Host "[1/4] 暂存全部变更 (git add -A)..." -ForegroundColor Cyan
git add -A
if ($LASTEXITCODE -ne 0) { throw "git add 失败" }

git diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
    Write-Host "[提示] 暂存区没有任何需要提交的变更。" -ForegroundColor Yellow
    exit 0
}

Write-Host "[2/4] 提交变更 (git commit)..." -ForegroundColor Cyan
git commit -m $CommitMsg
if ($LASTEXITCODE -ne 0) { throw "git commit 失败" }

Write-Host "[3/4] 推送分支至远程仓库 (git push origin $Branch)..." -ForegroundColor Cyan
git push origin $Branch
if ($LASTEXITCODE -ne 0) { throw "git push 失败，请检查网络或凭据状态" }

# 4. 可选创建并推送版本标签 vX.Y.Z
$TagName = "v$TargetVersion"
$ExistingTag = (git tag --list $TagName 2>$null)
if (-not $ExistingTag) {
    $TagConfirm = Read-Host "[4/4] 是否同时创建并推送版本标签 $TagName? (Y/n，默认 Y)"
    if ([string]::IsNullOrWhiteSpace($TagConfirm) -or $TagConfirm.Trim().ToLowerInvariant() -eq 'y') {
        git tag -a $TagName -m "ClipForge Studio $TagName"
        git push origin $TagName
        if ($LASTEXITCODE -eq 0) {
            Write-Host "[成功] 已推送版本标签 $TagName !" -ForegroundColor Green
        }
    }
} else {
    Write-Host "[4/4] 标签 $TagName 已存在，跳过重复打标。" -ForegroundColor DarkGray
}

Write-Host ""
Write-Host "[成功] 版本 v$TargetVersion 已安全提交并推送至 origin/$Branch !" -ForegroundColor Green
exit 0
