param(
    [Parameter(Mandatory = $true)]
    [string]$Name
)

$messages = @{
    InstallingPython = "這台電腦還沒有 Python。正在安裝，請稍候。裝完會自己繼續。"
    NeedPython       = "這台電腦還沒有 Python 3.11 以上。`n`n接下來會打開安裝頁。安裝時請勾選「Add python.exe to PATH」。`n裝完之後，再點一次「開始」。"
}

if ($Name -eq "NeedPython") {
    Add-Type -AssemblyName System.Windows.Forms
    [void][System.Windows.Forms.MessageBox]::Show($messages[$Name], "桌旁排風扇")
    Start-Process "https://www.python.org/downloads/windows/"
    exit 0
}

Write-Host $messages[$Name]
