param(
    [switch]$Remove
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$TaskName = "RoomCpuFan"

if ($Remove) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "已移除登入時啟動的工作 $TaskName"
    exit 0
}

$PythonW = Join-Path $Root ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $PythonW)) {
    throw "找不到 $PythonW 。請先在專案資料夾執行 py -3 -m venv .venv ，再安裝 requirements.txt。"
}

$Action = New-ScheduledTaskAction -Execute $PythonW -Argument "-m roomfan run" -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Trigger.Delay = "PT45S"
$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Description "CPU 過熱時打開米家桌旁排風扇" -Force | Out-Null
Write-Host "已設定登入約 45 秒後啟動。溫度監控會由這個程式在背景開啟。"
