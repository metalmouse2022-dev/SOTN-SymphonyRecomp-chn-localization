<#
.SYNOPSIS
    Build, sign, and optionally verify the native Android ARM64 Simplified Chinese APK for SymphonyRecomp.
    Toolchain paths are read from DOTNET_ROOT, ANDROID_HOME, and JAVA_HOME (see scripts/env.example.ps1).
#>
param(
    [string]$RepoDir = ".\SymphonyRecomp",
    [string]$OutApk = ".\dist\android-zh-CN\sotn-zh-CN-arm64.apk",
    [string]$VerifyScript = ""
)

$ErrorActionPreference = "Stop"

if (-not $env:ANDROID_HOME -or -not (Test-Path -LiteralPath $env:ANDROID_HOME)) {
    throw "ANDROID_HOME is not set or does not exist. Please configure env vars first (see scripts/env.example.ps1)."
}
if (-not $env:JAVA_HOME -or -not (Test-Path -LiteralPath $env:JAVA_HOME)) {
    throw "JAVA_HOME is not set or does not exist. Please configure env vars first (see scripts/env.example.ps1)."
}

$dotnet = "dotnet"
if ($env:DOTNET_ROOT -and (Test-Path (Join-Path $env:DOTNET_ROOT "dotnet.exe"))) {
    $dotnet = Join-Path $env:DOTNET_ROOT "dotnet.exe"
}

$repo = (Resolve-Path -LiteralPath $RepoDir).Path
$proj = Join-Path $repo "RecompOne.SoTN.Android.csproj"
if (-not (Test-Path -LiteralPath $proj)) {
    throw "Android project not found: $proj (apply patches/symphonyrecomp-zh-cn-android.patch first)."
}

Write-Host "[android] Publishing Release android-arm64 APK..."
& $dotnet publish $proj -c Release -r android-arm64 `
    -p:AndroidSdkDirectory="$env:ANDROID_HOME" `
    -p:JavaSdkDirectory="$env:JAVA_HOME" -m:4
if ($LASTEXITCODE -ne 0) { throw "dotnet publish failed ($LASTEXITCODE)" }

$pubDir = Join-Path $repo "bin\Release\net10.0-android\android-arm64\publish"
$signed = Get-ChildItem -LiteralPath $pubDir -Filter "*-Signed.apk" | Select-Object -First 1
if (-not $signed) { throw "No signed APK found in $pubDir" }

$outDir = Split-Path -Parent $OutApk
if ($outDir) { New-Item -ItemType Directory -Force -Path $outDir | Out-Null }
Copy-Item -Force -LiteralPath $signed.FullName -Destination $OutApk
Write-Host "[android] APK ready: $OutApk ($([math]::Round($signed.Length / 1MB, 2)) MB)"

if ($VerifyScript -and (Test-Path -LiteralPath $VerifyScript)) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $VerifyScript -ApkPath $OutApk
}
