# Builds the Windows installer on a fresh GitLab runner (.gitlab-ci.yml, job
# "windows"). Result: dist\QSL-Karten-Generator-<version>-windows-x64-setup.exe
#
# Only ASCII in this file on purpose: Windows PowerShell 5.1 reads scripts
# without a BOM as cp1252 and would garble umlauts.
#
# Python and Inno Setup come from GitHub releases with pinned checksums. The
# Python installer is the original one from python.org (repackaged by GitHub for
# its own runners); 3.14.7 or newer is required for Tcl/Tk 9.

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest is very slow otherwise
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Set-Location (Join-Path $PSScriptRoot "..\..")

$PythonUrl = "https://github.com/actions/python-versions/releases/download/3.14.11-48195171397/python-3.14.11-win32-x64.zip"
$PythonSha256 = "7a0c1fdb6450f8924c5dbfda7991f8e551b9fbd68923765e00896a2692d1814a"
$PythonExe = "python-3.14.11-amd64.exe"
$InnoUrl = "https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe"
$InnoSha256 = "a549929319f9120716677c685535ca4671e4b937b5fdc87e2585f32d8eb30e8c"

$Tools = Join-Path ([IO.Path]::GetTempPath()) "qslcards-build"
New-Item -ItemType Directory -Force -Path $Tools | Out-Null

function Get-Checked([string]$Url, [string]$Sha256, [string]$Target) {
    Write-Host "Download $Url"
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $Target
    $actual = (Get-FileHash -Algorithm SHA256 -Path $Target).Hash
    if ($actual -ne $Sha256) { throw "Checksum mismatch for ${Url}: $actual" }
}

# Native programs do not raise PowerShell errors; check the exit code each time.
function Invoke-Native([string]$Exe, [string[]]$Arguments) {
    Write-Host "> $Exe $Arguments"
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe failed with exit code $LASTEXITCODE" }
}

# Installers are GUI programs: PowerShell would not wait for them with "&".
function Install-Silently([string]$Exe, [string[]]$Arguments) {
    Write-Host "> $Exe $Arguments"
    $process = Start-Process -FilePath $Exe -ArgumentList $Arguments -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "$Exe failed with exit code $($process.ExitCode)" }
}

Get-Checked $PythonUrl $PythonSha256 (Join-Path $Tools "python.zip")
Expand-Archive -Force -Path (Join-Path $Tools "python.zip") -DestinationPath $Tools
$PythonDir = Join-Path $Tools "python"
Install-Silently (Join-Path $Tools $PythonExe) @(
    "/quiet", "InstallAllUsers=0", "TargetDir=$PythonDir", "Include_launcher=0",
    "Include_test=0", "Include_tcltk=1", "Include_pip=1", "Shortcuts=0",
    "AssociateFiles=0", "PrependPath=0")
$Python = Join-Path $PythonDir "python.exe"

Get-Checked $InnoUrl $InnoSha256 (Join-Path $Tools "innosetup.exe")
$InnoDir = Join-Path $Tools "inno"
Install-Silently (Join-Path $Tools "innosetup.exe") @(
    "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/DIR=$InnoDir")

Invoke-Native $Python @("-m", "pip", "install", "--quiet", "--require-hashes",
    "-r", "packaging/requirements-lock.txt")
Invoke-Native $Python @("-m", "pip", "install", "--quiet", "--no-deps", "-e", ".")
# build_app.py stops by itself if this Python does not bring Tk 9.
Invoke-Native $Python @("scripts/build_app.py", "--clean")

$match = Select-String -Path "qslcards\__init__.py" -Pattern '^__version__ = "([^"]+)"'
$Version = $match.Matches[0].Groups[1].Value
Invoke-Native (Join-Path $InnoDir "ISCC.exe") @("/Qp", "/DAppVersion=$Version",
    "/DSourceDir=$PWD\dist\QSL-Karten-Generator", "/DOutputDir=$PWD\dist",
    "packaging\windows\installer.iss")
Get-ChildItem dist\*-setup.exe
