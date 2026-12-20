#Requires -Version 5.1
<#
.SYNOPSIS
  ClipForge Studio 单文件安装器一键打包流水线（供根目录 build-dist.bat 调用）。
  自动执行：
  1. 读取 source/VERSION 版本号；
  2. 构建 desktop-ui + 发布 desktop-shell + 汇聚纯净版 video-workflow 引擎至 build-staging/app/；
  3. 优先检测 Inno Setup (ISCC.exe)；若未安装则自动采用 .NET 10 WPF 单文件自解压安装器 (desktop-installer/)；
  4. 输出单个安装器 dist\ClipForgeStudio-Setup-v<VERSION>.exe 并清理 build-staging/。
#>
param(
    [string]$Version = "",
    [switch]$NonInteractive,
    [switch]$KeepStaging
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
. (Join-Path $PSScriptRoot "lib\VersionManager.ps1")

$PrevInfo = Get-PreviousVersionInfo -RepoRoot $RepoRoot
$IsAutoMode = $NonInteractive -or ($env:CI -eq "true") -or ($env:VEW_NO_PAUSE -eq "1")
$Version = Prompt-ReleaseVersion -RepoRoot $RepoRoot -ExplicitVersion $Version -DefaultBehavior KeepCurrent -NonInteractive:$IsAutoMode
if ($Version -ne $PrevInfo.FileVersion) {
    Sync-ProjectVersion -RepoRoot $RepoRoot -Version $Version
}

$StagingRoot = Join-Path $RepoRoot "build-staging"
$AppDir = Join-Path $StagingRoot "app"
$DistDir = Join-Path $RepoRoot "dist"
$UiDir = Join-Path $RepoRoot "desktop-ui"
$ShellCsproj = Join-Path $RepoRoot "desktop-shell\ClipForgeStudio.csproj"
$InstallerDir = Join-Path $RepoRoot "desktop-installer"
$InstallerCsproj = Join-Path $InstallerDir "ClipForgeStudioSetup.csproj"
$EngineSrc = Join-Path $RepoRoot "source\payload\video-workflow"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  ClipForge Studio 单文件安装器构建流水线 (v$Version)" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

if (Test-Path -LiteralPath $StagingRoot) {
    Remove-Item -LiteralPath $StagingRoot -Recurse -Force
}
New-Item -ItemType Directory -Path $AppDir -Force | Out-Null
New-Item -ItemType Directory -Path $DistDir -Force | Out-Null

# 1. 构建 Vue 3 前端并复制到 build-staging/app/ui/
Write-Host "[1/4] 构建 Vue 3 前端 (desktop-ui)..." -ForegroundColor Yellow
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
$UiDest = Join-Path $AppDir "ui"
Copy-Item -Path (Join-Path $UiDir "dist") -Destination $UiDest -Recurse -Force

# 1.5 构建纯静态舞台引擎 (stage-runtime) 并复制到 build-staging/app/stage-runtime/（彻底零 Node.js 运行期依赖）
$StageDir = Join-Path $RepoRoot "stage-runtime"
if (Test-Path -LiteralPath (Join-Path $StageDir "package.json")) {
    Write-Host "[1.5/4] 构建纯静态 2D/3D 舞台引擎 (stage-runtime)..." -ForegroundColor Yellow
    Push-Location $StageDir
    try {
        if (-not (Test-Path (Join-Path $StageDir "node_modules"))) {
            npm install --no-audit --no-fund
            if ($LASTEXITCODE -ne 0) { throw "stage-runtime npm install 失败" }
        }
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "stage-runtime npm run build 失败" }
    } finally {
        Pop-Location
    }
    $StageDest = Join-Path $AppDir "stage-runtime"
    Copy-Item -Path (Join-Path $StageDir "dist") -Destination $StageDest -Recurse -Force
}

# 2. 发布 .NET 10 原生外壳至 build-staging/app/
Write-Host "[2/4] 发布 .NET 10 原生桌面外壳 (ClipForgeStudio)..." -ForegroundColor Yellow
dotnet publish $ShellCsproj -c Release -r win-x64 --self-contained false -o $AppDir --nologo
if ($LASTEXITCODE -ne 0) { throw "desktop-shell dotnet publish 失败" }

# 3. 汇聚纯净版 Python 引擎至 build-staging/app/engine/（严格剔除敏感配置与缓存）
Write-Host "[3/4] 汇聚纯净版 Python 视频导演引擎至 staging/app/engine/..." -ForegroundColor Yellow
$EngineDest = Join-Path $AppDir "engine"
New-Item -ItemType Directory -Path $EngineDest -Force | Out-Null
$ExcludeNames = @(
    "llm-config.yaml",
    "motion-studio.yaml",
    "studio-settings.yaml",
    ".DS_Store",
    "Thumbs.db"
)
$AllEngineFiles = Get-ChildItem -LiteralPath $EngineSrc -Recurse -File
foreach ($f in $AllEngineFiles) {
    $rel = $f.FullName.Substring($EngineSrc.Length).TrimStart('\', '/')
    if ($rel -match '(^|\\|/)(__pycache__|\.qa|\.tmp)(\\|/|$)') { continue }
    if ($f.Extension -in @('.pyc', '.pyo', '.log', '.tmp')) { continue }
    if ($ExcludeNames -contains $f.Name.ToLowerInvariant()) { continue }
    $dst = Join-Path $EngineDest $rel
    $dstParent = Split-Path -Parent $dst
    if (-not (Test-Path -LiteralPath $dstParent)) {
        New-Item -ItemType Directory -Path $dstParent -Force | Out-Null
    }
    Copy-Item -LiteralPath $f.FullName -Destination $dst -Force
}
Copy-Item -LiteralPath (Join-Path $RepoRoot "source\VERSION") -Destination (Join-Path $EngineDest "VERSION") -Force

# 3.5 自动探测并随安装包内置便携版 ffmpeg.exe / ffprobe.exe 至 build-staging/app/bin/（普通用户开箱即用）
$BinDest = Join-Path $AppDir "bin"
New-Item -ItemType Directory -Path $BinDest -Force | Out-Null
$BundledBinCount = 0
foreach ($toolName in @("ffmpeg.exe", "ffprobe.exe")) {
    $cmdInfo = Get-Command $toolName -ErrorAction SilentlyContinue
    if ($cmdInfo -and $cmdInfo.Source -and (Test-Path -LiteralPath $cmdInfo.Source)) {
        Copy-Item -LiteralPath $cmdInfo.Source -Destination (Join-Path $BinDest $toolName) -Force
        $BundledBinCount++
    }
}
Write-Host "    内置基础媒体工具 ($BundledBinCount/2) -> staging/app/bin/" -ForegroundColor DarkCyan

# 4. 生成单文件安装器 dist\ClipForgeStudio-Setup-v<VERSION>.exe
$FinalExe = Join-Path $DistDir "ClipForgeStudio-Setup-v$Version.exe"
if (Test-Path -LiteralPath $FinalExe) { Remove-Item -LiteralPath $FinalExe -Force }

$IsccCmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
$IsccPath = $null
if ($IsccCmd) {
    $IsccPath = $IsccCmd.Source
} else {
    foreach ($c in @("C:\Program Files (x86)\Inno Setup 6\ISCC.exe", "C:\Program Files\Inno Setup 6\ISCC.exe")) {
        if (Test-Path -LiteralPath $c) { $IsccPath = $c; break }
    }
}

if ($IsccPath) {
    Write-Host "[4/4] 检测到 Inno Setup ($IsccPath)，编译标准单文件安装器..." -ForegroundColor Yellow
    $IssPath = Join-Path $StagingRoot "clipforge.iss.tmp"
    $IssContent = @"
[Setup]
AppName=ClipForge Studio
AppVersion=$Version
DefaultDirName={code:GetDefaultDir}
DefaultGroupName=ClipForge Studio
OutputDir=$DistDir
OutputBaseFilename=ClipForgeStudio-Setup-v$Version
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest

[Files]
Source: "$AppDir\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\ClipForge Studio"; Filename: "{app}\ClipForgeStudio.exe"
Name: "{autodesktop}\ClipForge Studio"; Filename: "{app}\ClipForgeStudio.exe"

[Run]
Filename: "{app}\ClipForgeStudio.exe"; Description: "启动 ClipForge Studio"; Flags: nowait postinstall skipifsilent

[Code]
function GetDefaultDir(Param: String): String;
begin
  if DirExists('D:\') then
    Result := 'D:\soft\ClipForgeStudio'
  else
    Result := ExpandConstant('{localappdata}\ClipForgeStudio');
end;
"@
    [System.IO.File]::WriteAllText($IssPath, $IssContent, [System.Text.UTF8Encoding]::new($false))
    & $IsccPath $IssPath
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup 编译失败" }
    $PackMode = "Inno Setup (ISCC)"
} else {
    Write-Host "[4/4] 未检测到 Inno Setup，使用 .NET 10 WPF 单文件自解压安装器打包..." -ForegroundColor Yellow
    $PayloadZip = Join-Path $InstallerDir "payload.zip"
    if (Test-Path -LiteralPath $PayloadZip) { Remove-Item -LiteralPath $PayloadZip -Force }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::CreateFromDirectory($AppDir, $PayloadZip, [System.IO.Compression.CompressionLevel]::Optimal, $false)

    $PubOut = Join-Path $StagingRoot "installer-pub"
    try {
        dotnet publish $InstallerCsproj -c Release -r win-x64 --self-contained false -p:Version=$Version -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -o $PubOut --nologo
        if ($LASTEXITCODE -ne 0) { throw "desktop-installer dotnet publish 失败" }
        $BuiltExe = Join-Path $PubOut "ClipForgeStudio-Setup.exe"
        if (-not (Test-Path -LiteralPath $BuiltExe)) { throw "未生成安装器 exe: $BuiltExe" }
        Copy-Item -LiteralPath $BuiltExe -Destination $FinalExe -Force
    } finally {
        if (Test-Path -LiteralPath $PayloadZip) { Remove-Item -LiteralPath $PayloadZip -Force }
    }
    $PackMode = ".NET 10 WPF Single-File Self-Extracting Installer"
}

if (-not $KeepStaging -and (Test-Path -LiteralPath $StagingRoot)) {
    Remove-Item -LiteralPath $StagingRoot -Recurse -Force
}

if (-not (Test-Path -LiteralPath $FinalExe)) {
    throw "未找到最终单文件安装器产物: $FinalExe"
}

$FileInfo = Get-Item -LiteralPath $FinalExe
$SizeMB = [Math]::Round($FileInfo.Length / 1MB, 2)
Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "  打包成功！" -ForegroundColor Green
Write-Host "  打包方案 : $PackMode" -ForegroundColor Green
Write-Host "  输出文件 : $($FileInfo.FullName)" -ForegroundColor Green
Write-Host "  文件大小 : $SizeMB MB ($($FileInfo.Length) bytes)" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
