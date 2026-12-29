<#
.SYNOPSIS
    Package a clean standalone Portable Windows x64 Simplified Chinese build of SymphonyRecomp.
    Root directory contains only sotn.exe (lightweight launcher) + app/, disc/, translations/, user/.
    Does NOT include copyrighted PS1 disc images unless -LocalDiscBin is explicitly passed (uses NTFS HardLink).
#>
param(
    [string]$RepoDir = ".\SymphonyRecomp",
    [string]$OutDir = ".\dist\pc-zh-CN",
    [string]$ShadersDir = "",
    [string]$SettingsTemplate = ".\templates\pc_default_settings.json",
    [string]$LocalDiscBin = "",
    [string]$LocalDiscCue = "",
    [string]$DotnetExe = ""
)

$ErrorActionPreference = "Stop"

if (-not $DotnetExe) {
    if ($env:DOTNET_ROOT -and (Test-Path (Join-Path $env:DOTNET_ROOT "dotnet.exe"))) {
        $DotnetExe = Join-Path $env:DOTNET_ROOT "dotnet.exe"
    }
    else {
        $DotnetExe = "dotnet"
    }
}

$repo = (Resolve-Path -LiteralPath $RepoDir).Path
$appDir = Join-Path $OutDir "app"

Write-Host "[package] Publishing self-contained win-x64 Release to $appDir ..."
if (Test-Path -LiteralPath $OutDir) { Remove-Item -Recurse -Force -LiteralPath $OutDir }
New-Item -ItemType Directory -Force -Path $appDir | Out-Null

& $DotnetExe publish (Join-Path $repo "RecompOne.SoTN.csproj") `
    -c Release -r win-x64 --self-contained true `
    -p:PublishSingleFile=false `
    -p:DebugType=None -p:DebugSymbols=false `
    -o $appDir
if ($LASTEXITCODE -ne 0) { throw "dotnet publish failed ($LASTEXITCODE)" }

# Clean PDBs / XML docs inside app/
Get-ChildItem -LiteralPath $appDir -Include "*.pdb","*.xml" -Recurse | Remove-Item -Force -ErrorAction SilentlyContinue

# Build tiny WinExe launcher sotn.exe in root (avoids PublishSingleFile glfw3.dll crash)
$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path -LiteralPath $csc)) {
    throw "csc.exe not found at $csc (.NET Framework 4.x Developer/Runtime required to build launcher)."
}
$launcherSrc = Join-Path $OutDir "_sotn_launcher_tmp.cs"
@"
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;

[assembly: AssemblyTitle("恶魔城：月下夜想曲 简中增强版")]
[assembly: AssemblyDescription("SymphonyRecomp Simplified Chinese Portable Launcher")]
[assembly: AssemblyProduct("恶魔城：月下夜想曲 简中增强版")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

internal static class Launcher
{
    private static string Quote(string arg)
    {
        if (string.IsNullOrEmpty(arg)) return "\"\"";
        if (arg.IndexOfAny(new[] { ' ', '\t', '"' }) < 0) return arg;
        var sb = new StringBuilder();
        sb.Append('"');
        foreach (char c in arg)
        {
            if (c == '"') sb.Append("\\\"");
            else sb.Append(c);
        }
        sb.Append('"');
        return sb.ToString();
    }

    [STAThread]
    private static int Main(string[] args)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string target = Path.Combine(root, "app", "sotn.exe");
        var sb = new StringBuilder();
        for (int i = 0; i < args.Length; i++)
        {
            if (i > 0) sb.Append(' ');
            sb.Append(Quote(args[i]));
        }
        var psi = new ProcessStartInfo(target, sb.ToString())
        {
            WorkingDirectory = root,
            UseShellExecute = false
        };
        using (var p = Process.Start(psi))
        {
            if (p == null) return 1;
            if (args.Length > 0)
            {
                p.WaitForExit();
                return p.ExitCode;
            }
            return 0;
        }
    }
}
"@ | Set-Content -Path $launcherSrc -Encoding UTF8

$ico = Join-Path $repo "assets\icon\SymphonyRecomp.ico"
$launcherExe = Join-Path $OutDir "sotn.exe"
$cscArgs = @("/nologo", "/target:winexe", "/optimize+", "/out:$launcherExe")
if (Test-Path -LiteralPath $ico) { $cscArgs += "/win32icon:$ico" }
$cscArgs += $launcherSrc
& $csc @cscArgs
if ($LASTEXITCODE -ne 0) { throw "Launcher compile failed ($LASTEXITCODE)" }
Remove-Item -LiteralPath $launcherSrc -Force -ErrorAction SilentlyContinue

# Prepare user data directory (settings, memory cards, mods, packs, shaders, logs)
New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "user\shaders") | Out-Null
if ($ShadersDir -and (Test-Path -LiteralPath $ShadersDir)) {
    Copy-Item -Recurse -Force (Join-Path $ShadersDir "*") (Join-Path $OutDir "user\shaders")
}
if ($SettingsTemplate -and (Test-Path -LiteralPath $SettingsTemplate)) {
    Copy-Item -Force -LiteralPath $SettingsTemplate -Destination (Join-Path $OutDir "user\settings.json")
}

# Copy zh-CN translation pack if present
$trSrc = Join-Path $repo "translations\zh-CN"
if (Test-Path -LiteralPath $trSrc) {
    $trDst = Join-Path $OutDir "translations\zh-CN"
    New-Item -ItemType Directory -Force -Path $trDst | Out-Null
    Copy-Item -Recurse -Force (Join-Path $trSrc "*") $trDst
}
else {
    Write-Warning "Translation pack not found at $trSrc (generate it first with tools/03_build_zh_font_atlas.py)."
}

# Prepare disc folder instructions (no copyrighted ROM/ISO included)
$discDir = Join-Path $OutDir "disc"
New-Item -ItemType Directory -Force -Path $discDir | Out-Null
@"
请将《恶魔城：月下夜想曲》美版 PS1 光盘镜像（SLUS-00067，支持 .chd 或 .cue + .bin）放入此 disc 目录，程序将自动识别并加载。
（本发布包遵循开源规范，不包含原版受版权保护的游戏镜像文件。）
"@ | Set-Content -Path (Join-Path $discDir "README_放入美版光盘镜像.txt") -Encoding UTF8

if ($LocalDiscBin -and (Test-Path -LiteralPath $LocalDiscBin)) {
    $dstBin = Join-Path $discDir "Castlevania - Symphony of the Night (USA) (Track 1).bin"
    New-Item -ItemType HardLink -Path $dstBin -Target $LocalDiscBin | Out-Null
    if ($LocalDiscCue -and (Test-Path -LiteralPath $LocalDiscCue)) {
        Copy-Item -LiteralPath $LocalDiscCue -Destination $discDir -Force
    }
    Write-Host "[package] HardLinked local disc image into $discDir (0 extra bytes used)."
}

# Verify standalone execution WITHOUT DOTNET_ROOT override when translation pack exists
if (Test-Path -LiteralPath (Join-Path $OutDir "translations\zh-CN\manifest.json")) {
    Write-Host "[package] Verifying standalone app\sotn.exe --verify-lang zh-CN ..."
    $oldRoot = $env:DOTNET_ROOT
    Remove-Item Env:\DOTNET_ROOT -ErrorAction SilentlyContinue
    Push-Location $OutDir
    try {
        & (Join-Path $appDir "sotn.exe") --verify-lang zh-CN
        if ($LASTEXITCODE -ne 0) { throw "Standalone verification failed ($LASTEXITCODE)" }
        & $launcherExe --verify-lang zh-CN
        if ($LASTEXITCODE -ne 0) { throw "Root launcher verification failed ($LASTEXITCODE)" }
    }
    finally {
        Pop-Location
        if ($oldRoot) { $env:DOTNET_ROOT = $oldRoot }
    }
}

Write-Host "[package] Root directory contents:"
Get-ChildItem -LiteralPath $OutDir | Format-Table Name, Mode, Length -AutoSize
Write-Host "[package] SUCCESS: Clean Portable PC zh-CN build ready at $OutDir"
