$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root
$LogFile = Join-Path $Root "Setup.log"
$ResultFile = Join-Path $Root "Setup.Result.json"
Start-Transcript -Path $LogFile -Force | Out-Null
$Results = [ordered]@{}
$env:GOTOOLCHAIN = "auto"
$env:CGO_ENABLED = "1"
if ([Environment]::Is64BitOperatingSystem) { $env:GOARCH = "amd64" }

function Step([string]$Name) { Write-Host "`n==== $Name ====" -ForegroundColor Cyan }

function RefreshPath {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User") + ";" +
                (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links")
}

function Has([string]$Command) {
    $Found = Get-Command $Command -ErrorAction SilentlyContinue
    return [bool]($Found -and $Found.Source -notlike "*WindowsApps*")
}

function IsAscii([string]$Text) { return $Text -match '^[\x00-\x7F]*$' }

function FindGcc {
    $Candidates = @()
    foreach ($Base in $Root, (Split-Path -Parent $Root)) {
        $Candidates += Get-ChildItem -Path (Join-Path $Base "claude") -Recurse -Depth 3 -Filter gcc.exe -ErrorAction SilentlyContinue |
                       Where-Object { $_.Directory.Name -eq "bin" }
    }
    $Candidates += Get-Item "C:\mingw64\bin\gcc.exe" -ErrorAction SilentlyContinue
    $Packages = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    if (Test-Path $Packages) {
        $Candidates += Get-ChildItem -Path $Packages -Recurse -Filter gcc.exe -ErrorAction SilentlyContinue |
                       Where-Object { $_.FullName -like "*mingw64\bin\gcc.exe" }
    }
    $Gcc = $Candidates | Where-Object { $_ } | Select-Object -First 1
    if (-not $Gcc) { return $false }
    $Bin = $Gcc.DirectoryName
    if (-not (IsAscii $Bin)) {
        $Target = Join-Path $env:LOCALAPPDATA "YukeMingw64"
        if (-not (Test-Path (Join-Path $Target "bin\gcc.exe"))) {
            Write-Host "copying gcc from a non-ASCII path to $Target (one time)"
            robocopy (Split-Path $Bin -Parent) $Target /E /NFL /NDL /NJH /NJS /NC /NS /NP | Out-Null
        }
        $Bin = Join-Path $Target "bin"
    }
    $env:Path = $Bin + ";" + $env:Path
    Write-Host "gcc: $Bin"
    return $true
}

function RunStep([string]$Name, [string]$Command, [string]$Directory = $Root) {
    Step $Name
    Push-Location $Directory
    cmd /c "$Command 2>&1" | Out-Host
    $Code = $LASTEXITCODE
    Pop-Location
    $Results[$Name] = $Code
    Write-Host "exit code: $Code"
}

Step "Remove obsolete files"
$Obsolete = @(
    "go\backend_tls.go", "go\backend_std.go",
    "yuke\_native.py", "yuke\_config.py", "yuke\_body.py",
    "tests\test_unit.py", "tests\test_integration.py",
    "tools\gen_methods.py", "tools\gen_profiles.py",
    "build.py", "Setup.bat", "Setup.ps1", "Setup.log", "Setup.Result.json", "LICENSE-TLS-CLIENT",
    "TryCookies.py", "examples\TryCookies.py", "ci\DocsSite.yml", "ci\mkdocs.yml", "mkdocs.yml"
)
foreach ($Folder in "examples", "docs", "ci") {
    $Target = Join-Path $Root $Folder
    if ((Test-Path $Target) -and -not (Get-ChildItem $Target -Recurse -File)) { Remove-Item $Target -Recurse -Force; Write-Host "removed $Folder" }
}
foreach ($Item in $Obsolete) {
    $Target = Join-Path $Root $Item
    if (Test-Path $Target) { Remove-Item $Target -Force; Write-Host "removed $Item" }
}

Step "Tools"
RefreshPath
$Results["tool python"] = [int](-not (Has "python"))
$Results["tool go"] = [int](-not (Has "go"))
$Results["tool gcc"] = [int](-not (FindGcc))
if ($Results["tool python"] -eq 0) { cmd /c "python --version 2>&1" | Out-Host }
if ($Results["tool go"] -eq 0) {
    cmd /c "go version 2>&1" | Out-Host
    $GoVersion = (cmd /c "go env GOVERSION").Trim()
    $Parts = ($GoVersion -replace '^go', '').Split('.')
    if ([int]$Parts[0] -eq 1 -and [int]$Parts[1] -lt 21) {
        Write-Host "Go $GoVersion is too old: install Go 1.24+ (windows-amd64) from https://go.dev/dl" -ForegroundColor Red
        $Results["tool go"] = 1
    }
}
if ($Results["tool gcc"] -eq 0) { cmd /c "gcc --version 2>&1" | Select-Object -First 1 | Out-Host }
foreach ($Tool in "python", "go", "gcc") {
    if ($Results["tool $Tool"] -ne 0) { Write-Host "$Tool is missing" -ForegroundColor Red }
}

if ($Results["tool python"] -eq 0 -and $Results["tool go"] -eq 0 -and $Results["tool gcc"] -eq 0) {
    RunStep "build native library" "python tools\build.py lib"
    if ($Results["build native library"] -eq 0) {
        RunStep "generate profiles" "python tools\GenProfiles.py"
        RunStep "go tests" "go test ./..." (Join-Path $Root "go")
        RunStep "pip install" "python -m pip install --disable-pip-version-check -q -e .[test]"
        RunStep "python tests" "python -m pytest -q -p no:cacheprovider -rs"
    }
}

$Results | ConvertTo-Json | Set-Content -Path $ResultFile -Encoding UTF8
Step "Summary"
$Results.GetEnumerator() | ForEach-Object { Write-Host ("{0,-24} {1}" -f $_.Key, $(if ($_.Value -eq 0) { "ok" } else { "FAILED" })) }
Stop-Transcript | Out-Null
Write-Host "`nLog: $LogFile"
Read-Host "Press Enter to close"
