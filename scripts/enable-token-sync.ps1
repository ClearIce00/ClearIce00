# 首次启用时发布图表、切换本地 README 引用，再注册当前用户的定时任务。
[CmdletBinding(SupportsShouldProcess = $true)]
param()

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$python = (Get-Command py.exe).Source
$collector = Join-Path $PSScriptRoot 'token_stats.py'
$name = 'ClearIce00-TokenStats'
$action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $root `
    -Argument ('-B -X utf8 "{0}" --publish' -f $collector)
$interval = New-TimeSpan -Hours 2
$trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date) + $interval) -RepetitionInterval $interval
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) `
    -LogonType Interactive -RunLevel Limited
$task = New-ScheduledTask -Action $action -Trigger $trigger -Settings $settings -Principal $principal

if (-not $PSCmdlet.ShouldProcess($name, '发布 Token 图表并每 2 小时同步一次')) {
    return $task
}

& $python -B -X utf8 $collector --publish
if ($LASTEXITCODE -ne 0) { throw '首次发布失败' }

$readme = Join-Path $root 'README.md'
$content = [IO.File]::ReadAllText($readme)
$url = 'https://raw.githubusercontent.com/ClearIce00/ClearIce00/token-stats/assets/token-stats-'
$updated = $content.Replace('"assets/token-stats-', '"' + $url)
if ($updated -ne $content) { [IO.File]::WriteAllText($readme, $updated) }
Register-ScheduledTask -TaskName $name -InputObject $task -Force
