<#
.SYNOPSIS
Builds dist\<name>.exe: the app named in packaging\app.toml, in one file, with
Python and every dependency inside. Run on Windows with PowerShell 7:

    pwsh -File packaging/build_exe.ps1            # one .exe
    pwsh -File packaging/build_exe.ps1 -OneDir    # a folder, dist\<name>\, that starts faster
    pwsh -File packaging/build_exe.ps1 -NoSmoke   # without starting the app to check it

Needs only uv (https://docs.astral.sh/uv/); it fetches Python and PyInstaller itself.
PyInstaller can't cross-compile, so this doesn't work on a Mac.

This file is the same in every project; the project's own settings are in
app.toml beside it (app_config.py describes them).
#>
param([switch]$OneDir, [switch]$NoSmoke)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$PSStyle.OutputRendering = 'PlainText'  # errors without colour codes, also in logs

if (-not $IsWindows) { throw 'A Windows .exe can only be built on Windows.' }
$env:PATH += ";$env:USERPROFILE\.local\bin"
if (-not (Get-Command uv -ErrorAction Ignore)) {
    throw 'Cannot find uv. Install it from https://docs.astral.sh/uv/'
}

$Root = Split-Path $PSScriptRoot
$Dist = Join-Path $Root 'dist'
$Build = Join-Path $Root 'build'

$Config = uv run --quiet --no-project --python 3.13 python (Join-Path $PSScriptRoot 'app_config.py') $Root json |
    ConvertFrom-Json
if ('windows' -notin $Config.platforms) { throw "app.toml: $($Config.name) has no Windows version (platforms)." }
if (-not $Config.icon_ico) { throw 'app.toml: icon_ico is needed for the Windows app.' }

$Name = $Config.name
$Mode = $OneDir ? '--onedir' : '--onefile'
$Exe = $OneDir ? (Join-Path $Dist $Name "$Name.exe") : (Join-Path $Dist "$Name.exe")
if (Test-Path $Build) { Remove-Item -Recurse -Force $Build }
New-Item -ItemType Directory -Force $Build, $Dist | Out-Null

# The version shown in the file's Properties.
$Parts = @(($Config.version -split '[^0-9]+' | Where-Object { $_ } | Select-Object -First 4) + @(0, 0, 0, 0))[0..3]
$Numbers = $Parts -join ', '
$VersionFile = Join-Path $Build 'version_info.txt'
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($Numbers), prodvers=($Numbers)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', '$($Config.title)'),
      StringStruct('ProductName', '$($Config.title)'),
      StringStruct('FileVersion', '$($Config.version)'),
      StringStruct('ProductVersion', '$($Config.version)'),
      StringStruct('OriginalFilename', '$Name.exe')])]),
    VarFileInfo([VarStruct('Translation', [0x0409, 1200])])
  ]
)
"@ | Set-Content -Encoding utf8 $VersionFile

# The app's own dependencies come from the list at the top of its main script.
$Arguments = @($Config.pyinstaller_args)
uv run --quiet --no-project --python $Config.python --with-requirements $Config.main --with 'pyinstaller>=6.15,<7' `
    pyinstaller --noconfirm --clean --log-level WARN --windowed $Mode --name $Name --icon $Config.icon_ico `
    --version-file $VersionFile `
    --distpath $Dist --workpath $Build --specpath $Build `
    --runtime-hook (Join-Path $PSScriptRoot 'smoke_hook.py') `
    @Arguments `
    $Config.main

if (-not $NoSmoke) {
    # Start the app as it is, wait until its window is up, and check that it quit
    # cleanly by itself (smoke_hook.py).
    $Result = Join-Path $Build 'smoke.txt'
    Remove-Item -ErrorAction Ignore $Result
    $env:APP_SMOKE_TEST = $Result
    $env:APP_SMOKE_CHECK = $Config.smoke_check
    try { $Process = Start-Process -FilePath $Exe -PassThru }
    finally { Remove-Item Env:APP_SMOKE_TEST, Env:APP_SMOKE_CHECK -ErrorAction Ignore }
    if (-not $Process.WaitForExit(180000)) {
        Stop-Process -Id $Process.Id -Force
        throw 'Smoke test: the app did not finish within 180 s'
    }
    $Text = (Test-Path $Result) ? (Get-Content -Raw $Result) : '(the app wrote no result)'
    if (-not $Text.StartsWith('ok')) {
        [Console]::Error.WriteLine("Smoke test failed:`n$Text")
        exit 1
    }
    Write-Host 'Smoke test: the app started and quit cleanly.'
}

Write-Host ('Built: {0} ({1:N1} MB), version {2}' -f $Exe, ((Get-Item $Exe).Length / 1MB), $Config.version)
