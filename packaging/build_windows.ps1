param(
    [string]$Version = "1.0.0",
    [string]$Arch = "x64"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m PyInstaller --noconfirm --clean packaging/app.spec

$DistDir = Join-Path $Root "dist/文稿脱敏与还原工具"
Copy-Item (Join-Path $Root "docs/使用说明.md") (Join-Path $DistDir "使用说明.md") -Force
Copy-Item (Join-Path $Root "README.md") (Join-Path $DistDir "README.md") -Force

$OutDir = Join-Path $Root "release_artifacts"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$ZipName = "文稿脱敏与还原工具-v$Version-win-$Arch-绿色版.zip"
$ZipPath = Join-Path $OutDir $ZipName
if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
Compress-Archive -Path $DistDir -DestinationPath $ZipPath

$Hash = Get-FileHash -Algorithm SHA256 $ZipPath
$Sums = Join-Path $OutDir "SHA256SUMS.txt"
"{0}  {1}" -f $Hash.Hash.ToLower(), $ZipName | Add-Content -Encoding utf8 $Sums
Write-Host "Packed $ZipPath"
