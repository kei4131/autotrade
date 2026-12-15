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
Invoke-Checked $py @('qa/notices.py')
Copy-Item docs/*.txt,docs/NOTICES.md,docs/R01.md,CHANGELOG.md,KNOWN_LIMITATIONS.md dist/AutoTrade
$licenseFile=Join-Path (python -c "import sys;print(sys.base_prefix)") "LICENSE.txt"
if (Test-Path $licenseFile) { Copy-Item $licenseFile dist/AutoTrade/licenses/Python.txt }
Copy-Item LICENSE,APACHE-2.0.txt,README.md,docs\QUICKSTART.md dist\AutoTrade
New-Item -Type Directory -Force release | Out-Null
& .\smoke.ps1
Copy-Item desktop-smoke.* release
$portable="release\AutoTrade-C3-R01-Windows-x64-Portable.zip"
Invoke-Checked $py @('qa/portable.py',$portable)
Get-ChildItem release -File | Where-Object Name -ne SHA256SUMS | ForEach-Object {
    (Get-FileHash -Algorithm SHA256 $_.FullName).Hash.ToLower()+"  "+$_.Name
} | Set-Content -Encoding ascii release\SHA256SUMS
Get-Content release\SHA256SUMS
if ($env:GITHUB_ACTIONS -eq "true") {
    $testdir=Join-Path $env:RUNNER_TEMP "PortableValidation"
    New-Item -ItemType Directory -Force $testdir | Out-Null
    Invoke-Checked $py @('qa/portable.py',$portable,$testdir)
    $exe=Join-Path $testdir 'AutoTrade\AutoTrade.exe'
    & .\smoke.ps1 -Exe $exe
    & .\soak.ps1 -Exe $exe -Seconds 605
    & .\soak.ps1 -Exe $exe -Seconds 48 -Software
}
