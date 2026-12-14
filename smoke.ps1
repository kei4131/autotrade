param([string]$Exe=".\dist\AutoTrade\AutoTrade.exe")
$ErrorActionPreference="Stop"
Remove-Item desktop-smoke.json,desktop-smoke.png,smoke-error.txt -Force -ErrorAction SilentlyContinue
$p=Start-Process -FilePath $Exe -ArgumentList "--smoke" -PassThru
if (!$p.WaitForExit(150000)) { Stop-Process -Id $p.Id; throw "Desktop timeout" }
if ($p.ExitCode -ne 0) {
    if (Test-Path smoke-error.txt) { Get-Content smoke-error.txt }
    throw "Native smoke failed"
}
$r=Get-Content desktop-smoke.json -Raw | ConvertFrom-Json
if (!$r.worker -or !$r.lock -or !$r.backend -or !$r.ui -or !$r.shutdown -or !(Test-Path desktop-smoke.png)) { throw "Desktop checks incomplete" }
Get-Content desktop-smoke.json
