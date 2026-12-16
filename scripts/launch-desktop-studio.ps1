#Requires -Version 5.1
<#
.SYNOPSIS
  一键构建并启动 ClipForge Studio 原生 Windows 桌面端（.NET 10 + WebView2 + Vue 3 + Python 引擎）。
.PARAMETER Workspace
  可选：启动时自动预载的生产工作空间路径。
.PARAMETER SkipFrontendBuild
  可选：跳过 desktop-ui npm run build（仅重新编译/启动外壳）。
.PARAMETER NoLaunch
  可选：仅执行构建，不启动窗口。
#>
param(
    [string]$Workspace = "",
    [switch]$SkipFrontendBuild,
    [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$UiDir = Join-Path $RepoRoot "desktop-ui"
$ShellCsproj = Join-Path $RepoRoot "desktop-shell\ClipForgeStudio.csproj"

if (-not $SkipFrontendBuild) {
    Write-Host "[1/3] 构建 Vue 3 导演台前端 (desktop-ui/dist)..." -ForegroundColor Cyan
    Push-Location $UiDir
    try {
        if (-not (Test-Path (Join-Path $UiDir "node_modules"))) {
            npm install
            if ($LASTEXITCODE -ne 0) { throw "desktop-ui npm install 失败" }
        }
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "desktop-ui npm run build 失败" }
    } finally {
        Pop-Location
    }
}

Write-Host "[2/3] 编译 .NET 10 WebView2 原生外壳 (Release)..." -ForegroundColor Cyan
dotnet build $ShellCsproj -c Release --nologo
if ($LASTEXITCODE -ne 0) { throw "ClipForgeStudio.csproj 编译失败" }

$ExePath = Join-Path $RepoRoot "desktop-shell\bin\Release\net10.0-windows\ClipForgeStudio.exe"
if (-not (Test-Path -LiteralPath $ExePath)) {
    throw "未找到编译产物: $ExePath"
}

Write-Host "[3/3] 构建完成: $ExePath" -ForegroundColor Green

if (-not $NoLaunch) {
    Write-Host "正在启动 ClipForgeStudio.exe ..." -ForegroundColor Cyan
    if ($Workspace) {
        Start-Process -FilePath $ExePath -ArgumentList "--workspace", "`"$Workspace`""
    } else {
        Start-Process -FilePath $ExePath
    }
}
