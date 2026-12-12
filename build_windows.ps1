$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$nsisCommand = Get-Command makensis -ErrorAction SilentlyContinue
if ($nsisCommand) {
    $nsisExecutable = $nsisCommand.Source
} else {
    $nsisCandidates = @(
        (Join-Path $env:ProgramFiles "NSIS\makensis.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "NSIS\makensis.exe")
    )
    $nsisExecutable = $nsisCandidates |
        Where-Object { Test-Path -LiteralPath $_ } |
        Select-Object -First 1
}
if (-not $nsisExecutable) {
    throw "NSIS was not found. Install NSIS and make sure makensis is on PATH."
}

$version = "3.1.0"
$arguments = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--windowed",
    "--name", "SFEncryptor",
    "--icon", "assets/Sf_encryptor.ico",
    "--version-file", "version_info.txt",
    "--add-data", "assets;assets",
    "--add-data", "plugins;plugins",
    "--collect-all", "cryptography",
    "--hidden-import", "PyQt6.sip",
    "main.py"
)

python @arguments
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE."
}

$applicationDirectory = Join-Path $PSScriptRoot "dist\SFEncryptor"
$portableMarker = Join-Path $applicationDirectory "portable.flag"
$portableArchive = Join-Path $PSScriptRoot "dist\SFEncryptor-$version-Portable.zip"
New-Item -ItemType File -Path $portableMarker -Force | Out-Null
Compress-Archive -Path $applicationDirectory -DestinationPath $portableArchive -Force
Remove-Item -LiteralPath $portableMarker

& $nsisExecutable "/DAPP_VERSION=$version" "installer.nsi"
if ($LASTEXITCODE -ne 0) {
    throw "NSIS failed with exit code $LASTEXITCODE."
}

Write-Host "Created $portableArchive"
Write-Host "Created $(Join-Path $PSScriptRoot 'dist\SFEncryptor-Setup.exe')"
