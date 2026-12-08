# 用 CPU 溫度開關米家排風扇

米家 App 不能把 Windows 的 CPU 溫度加進自動化。這個程式跑在你的電腦上：它讀 CPU 溫度，然後開關你米家裡已經有的那顆插座。畫面上的「桌旁排風扇」會自己打開或關掉，狀態也會顯示在米家裡。

它幫的是把桌邊的熱空氣抽走。機殼風扇、清灰和散熱膏仍然是主機本身的散熱。

## 你需要的

- Windows 10 或 Windows 11
- Python 3.11 以上（安裝時勾選 Add python.exe to PATH）
- [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases)（讀 CPU 溫度）
- 電腦和「桌旁排風扇」那顆插座在同一個網路。訪客 Wi-Fi 通常會把裝置隔離開，不能用。

## 1. 讓電腦量到 CPU 溫度

1. 下載 LibreHardwareMonitor，解壓縮。
2. 對 `LibreHardwareMonitor.exe` 按右鍵，選「以系統管理員身分執行」。沒有系統管理員權限就讀不到 CPU 溫度。
3. 選單 Options → Remote Web Server → Run。連接埠維持 8085。
4. 用瀏覽器打開 <http://127.0.0.1:8085/data.json>，內容裡要看得到 `CPU Package` 或 `Core (Tctl/Tdie)`。
5. 關掉視窗時讓它縮到右下角，不要結束程式。

這個網頁只給自己的電腦用，不要把 8085 連到網際網路。

## 2. 安裝並選出「桌旁排風扇」

在這個資料夾打開命令提示字元或 PowerShell：

```bat
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m roomfan setup
```

`setup` 會問小米帳號和密碼，列出帳號裡的裝置。台灣的米家使用 sg 伺服器。輸入「桌旁排風扇」的編號。

它會先試區域網路。成功的話，密碼不會寫進設定檔。區域網路失敗、但雲端讀得到時，程式會先問你，同意後才把帳號密碼寫進 `config.json`。

若小米要求簡訊或驗證碼，這個登入方式過不了。請到米家打開該插座設定裡的「區域網路通訊」（有的版本叫 LAN 通信），確認電腦和插座在同一個 Wi-Fi，然後再執行一次 `setup`。

接著確認溫度讀得到、插座也控得了：

```bat
.\.venv\Scripts\python -m roomfan check
.\.venv\Scripts\python -m roomfan once --force on
.\.venv\Scripts\python -m roomfan once --force off
```

`--force` 只用來試插座，會立刻開或關，不管 CPU 溫度。第二次請把它關回去。

## 3. 溫度規則

預設是：

- CPU 達到 **80°C** 並持續 **60 秒** → 打開排風扇
- 降到 **70°C** 並持續 **180 秒** → 關掉
- 一旦打開，至少轉 **180 秒**，避免溫度在門檻附近晃動時一直開關

先在 LibreHardwareMonitor 看待機和打遊戲時的溫度，再改 `config.json` 裡的 `on_celsius` 和 `off_celsius`。打開的溫度必須高於關掉的溫度。程式正在跑的時候，改完要先停掉再重新執行 `run` 才會套用。

`cpu_sensor` 留空時，會依序使用 Core (Tdie)、Core (Tctl/Tdie)、CPU Package。若 `check` 說找不到感測器，把 data.json 裡那個 CPU 溫度的 `Text` 填進 `cpu_sensor`。

## 4. 讓它一直跑

先在視窗裡看它工作：

```bat
.\.venv\Scripts\python -m roomfan run
```

或直接雙擊 `run.bat`。停止時按 Ctrl+C。停止不會把風扇關掉，插座維持當下的狀態。

確認沒問題後，用工作排程在登入時啟動：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_startup.ps1
```

LibreHardwareMonitor 也要在登入時啟動，而且要有系統管理員權限，否則這個程式讀不到溫度。讀不到溫度時它不會去改插座。

紀錄在 `roomfan.log`，最近一次狀態在 `status.json`。

暫時不要讓它控制時：

```bat
.\.venv\Scripts\python -m roomfan pause
.\.venv\Scripts\python -m roomfan resume
```

你在米家手動打開風扇之後，只要 CPU 低於關閉溫度並持續一段時間，程式還是會把它關掉。想自己用這顆風扇時，先 `pause`。

## 常見狀況

- 米家的自動化清單裡不會出現 CPU 溫度。判斷在這台電腦上，米家只負責顯示和手動開關。
- 插座忽然沒反應：路由器可能發了新的 IP。把插座的 IP 在路由器裡固定，或再執行一次 `setup`。雲端模式不看 IP。
- 風扇幾乎不關：門檻低於平常的 CPU 溫度。把 `on_celsius` 調高。
- `config.json` 裡有插座 token。雲端模式還有小米密碼。不要把這個檔案寄給別人，它也不會被 git 追蹤。
