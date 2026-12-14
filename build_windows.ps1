$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$env:PYTHONUTF8="1"
function Invoke-Checked([string]$File, [string[]]$Arguments) {
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Step failed: $File" }
}
Invoke-Checked python @('-c','import sys,struct; assert sys.version_info[:2]==(3,11) and struct.calcsize("P")==8')
Invoke-Checked python @('-m','venv','.venv')
$py=".\.venv\Scripts\python.exe"
Invoke-Checked $py @('-m','pip','install','--require-hashes','--only-binary=:all:','-r','requirements.txt')
Invoke-Checked $py @('-m','pip','install','-r','requirements-build.txt')
Invoke-Checked $py @('-m','pip','check')
Invoke-Checked $py @('qa/run.py')
Invoke-Checked $py @('-m','PyInstaller','--noconfirm','--clean','AutoTrade.spec')
Copy-Item LICENSE,APACHE-2.0.txt,README.md,docs\QUICKSTART.md dist\AutoTrade
New-Item -Type Directory -Force release | Out-Null
& .\smoke.ps1
Copy-Item desktop-smoke.* release
$portable="release\AutoTrade-C3-Windows-x64-Portable.zip"
Invoke-Checked tar.exe @('-a','-cf',$portable,'-C','dist','AutoTrade')
$iscc="${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path $iscc) {
    Invoke-Checked $iscc @('AutoTrade.iss')
} else { Write-Warning "Inno Setup 6 absent; portable only" }
Get-ChildItem release -File | Where-Object Name -ne SHA256SUMS | ForEach-Object {
    (Get-FileHash -Algorithm SHA256 $_.FullName).Hash.ToLower()+"  "+$_.Name
} | Set-Content -Encoding ascii release\SHA256SUMS
