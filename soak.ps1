param([string]$Exe,[int]$Seconds=605,[switch]$Software)
$ErrorActionPreference='Stop'
$mode=if ($Software) {'software'} else {'default'}
$folder=New-Item -ItemType Directory -Force "render-$mode"
$arguments="--smoke --soak $Seconds"
if ($Software) { $arguments+=" --software" }
$p=Start-Process -FilePath $Exe -WorkingDirectory $folder.FullName -ArgumentList $arguments -PassThru
$clock=[Diagnostics.Stopwatch]::StartNew()
$samples=@()
$cpu=@{}
$prev=0
while (!$p.WaitForExit(5000)) {
    if ($clock.Elapsed.TotalSeconds -gt ($Seconds+180)) {Stop-Process -Id $p.Id;throw 'render timeout'}
    $now=$clock.Elapsed.TotalSeconds
    $processes=@(Get-Process -Name AutoTrade,QtWebEngineProcess -ErrorAction SilentlyContinue)
    $delta=0
    foreach ($item in $processes) {
        $total=$item.CPU
        if ($cpu.ContainsKey($item.Id)) {$delta += [Math]::Max(0.0,[double]($total-$cpu[$item.Id]))}
        $cpu[$item.Id]=$total
    }
    $rss=($processes|Measure-Object WorkingSet64 -Sum).Sum/1MB
    $samples+=[pscustomobject]@{seconds=[int]$now;corePct=[math]::Round(100*$delta/($now-$prev),2);rssMiB=[math]::Round($rss,1);processes=$processes.Count}
    $prev=$now
    if ($samples.Count%12 -eq 0) {Write-Host $mode $samples[-1]}
}
$samples|Export-Csv "$folder/resources.csv" -NoTypeInformation
$summary=$samples|Select-Object -Skip 2
Write-Host "CPU per-core and aggregate RSS MiB:"
$summary | Measure-Object corePct,rssMiB -Average -Maximum | Format-Table
if (Test-Path "$folder/smoke-error.txt") {Get-Content "$folder/smoke-error.txt"}
if (Test-Path "$folder/desktop-smoke.json") {Get-Content "$folder/desktop-smoke.json"}
if ($p.ExitCode -ne 0) {throw "Failed $mode"}
$r=Get-Content "$folder/desktop-smoke.json" -Raw | ConvertFrom-Json
$frames=Get-Content "$folder/frames.jsonl" | ForEach-Object {$_ | ConvertFrom-Json}
$frames|Group-Object selected,maximized,minimized | Format-Table Count,Name
if (!$r.shutdown -or !$r.ui -or $r.soak.seconds -lt $Seconds -or !($frames.maximized -contains $true) -or !($frames.minimized -contains $true) -or !($frames.selected -contains "0")) {throw "Missing render evidence"}
