"""Start LibreHardwareMonitor from its GitHub release.

Windows has no built-in CPU package temperature. LibreHardwareMonitor is the
program that reads it, and it already publishes a build on GitHub. This module
downloads that build beside the config and starts it in the background, with
the local web server on, so the user only runs roomfan.
"""

import io
import json
import os
import sys
import time
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

from roomfan.cpu_temp import LhmReader
from roomfan.errors import TempError

RELEASE_API = "https://api.github.com/repos/LibreHardwareMonitor/LibreHardwareMonitor/releases/latest"
PREFERRED_ASSET = "LibreHardwareMonitor.zip"
_USER_AGENT = "roomfan"


def ensure_monitor(
    url: str,
    root: Path,
    *,
    fetch=None,
    start=None,
    stop=None,
    running=None,
    platform_name: str | None = None,
    sleep=time.sleep,
    attempts: int = 40,
) -> Path | None:
    """Make ``url`` serve a CPU temperature. Return the exe we manage, if any.

    When the address is already answering, nothing is downloaded or started.
    A non-local address is left alone: that copy is on another machine.
    """
    if _answering(url):
        return None
    if not _is_local(url):
        raise TempError(f"讀不到 {url}。這個位址不是這台電腦，程式不會代開監控。")

    platform_name = platform_name if platform_name is not None else sys.platform
    if not str(platform_name).startswith("win"):
        raise TempError("CPU 溫度要在 Windows 上讀。請在你的電腦執行 roomfan。")

    fetch = fetch or _fetch
    start = start or _start_windows
    stop = stop or _stop_windows
    running = running or _running_windows

    exe = _install(Path(root) / "third_party" / "LibreHardwareMonitor", fetch)
    if running():
        stop()
        sleep(0.5)
    _enable_server(exe.with_name("LibreHardwareMonitor.config"), _port(url))
    print("正在背景開啟溫度監控。")
    start(exe)
    for _ in range(attempts):
        if _answering(url):
            return exe
        sleep(0.5)
    raise TempError("溫度監控沒有在時間內準備好。請再執行一次。")


def command_needs_admin(command: str, force: str | None = None) -> bool:
    """Temperature reads need the driver. Switching the plug by hand does not."""
    if command in {"check", "run"}:
        return True
    return command == "once" and not force


def ensure_this_process_is_admin(
    argv: list[str],
    *,
    is_admin=None,
    relaunch=None,
    platform_name: str | None = None,
) -> bool:
    """Continue in this process only when it can start the temperature driver.

    A normal Windows program is not allowed to press the administrator prompt
    on the user's behalf. This asks Windows once, for roomfan itself, and the
    elevated roomfan then starts LibreHardwareMonitor with no second prompt.
    Return False when a new elevated process was started and this one should exit.
    """
    platform_name = sys.platform if platform_name is None else platform_name
    if not str(platform_name).startswith("win"):
        return True
    is_admin = _is_admin if is_admin is None else is_admin
    if is_admin():
        return True
    relaunch = _relaunch_windows if relaunch is None else relaunch
    relaunch(argv)
    return False


def _relaunch_windows(argv: list[str]) -> None:
    import ctypes
    import subprocess

    frozen = bool(getattr(sys, "frozen", False))
    params = subprocess.list2cmdline(argv if frozen else ["-m", "roomfan", *argv])
    show = 0 if frozen or "--tray" in argv else 1
    print("程式現在要自己開啟溫度監控。Windows 會問一次是否允許，按「是」之後就不用再操作。")
    result = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, os.getcwd(), show)
    if result <= 32:
        raise TempError("沒有允許的話，程式沒辦法讀 CPU 溫度。請再執行一次，並在詢問視窗按「是」。")


def choose_asset(release: dict) -> str:
    assets = release.get("assets") or []
    zips = [
        asset
        for asset in assets
        if str(asset.get("name", "")).lower().endswith(".zip")
        and "pdb" not in str(asset.get("name", "")).lower()
    ]
    if not zips:
        raise TempError("GitHub 上的 LibreHardwareMonitor 沒有可下載的壓縮檔")
    zips.sort(key=lambda asset: (0 if asset.get("name") == PREFERRED_ASSET else 1, asset.get("name", "")))
    url = zips[0].get("browser_download_url")
    if not url:
        raise TempError("GitHub 上的 LibreHardwareMonitor 沒有下載位址")
    return url


def update_lhm_config(path: Path, values: dict[str, str]) -> None:
    """Set appSettings keys, keeping every other key already in the file."""
    if path.is_file():
        tree = ET.parse(path)
        root = tree.getroot()
    else:
        root = ET.Element("configuration")
        tree = ET.ElementTree(root)
    settings = root.find("appSettings")
    if settings is None:
        settings = ET.SubElement(root, "appSettings")
    present = {}
    for child in list(settings):
        if child.tag != "add":
            continue
        key = child.get("key")
        if key in values:
            child.set("value", values[key])
        if key:
            present[key] = child
    for key, value in values.items():
        if key not in present:
            ET.SubElement(settings, "add", {"key": key, "value": value})
    path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(path, encoding="utf-8", xml_declaration=True)


def _install(directory: Path, fetch) -> Path:
    exe = _find_exe(directory)
    if exe is not None:
        return exe
    print("正在從 GitHub 下載 LibreHardwareMonitor，只會下載一次。")
    release = json.loads(fetch(RELEASE_API).decode("utf-8"))
    payload = fetch(choose_asset(release))
    return _extract(payload, directory)


def _extract(payload: bytes, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            archive.extractall(directory)
    except zipfile.BadZipFile as exc:
        raise TempError("下載的 LibreHardwareMonitor 不是壓縮檔") from exc
    exe = _find_exe(directory)
    if exe is None:
        raise TempError("壓縮檔裡沒有 LibreHardwareMonitor.exe")
    return exe


def _find_exe(directory: Path) -> Path | None:
    if not directory.exists():
        return None
    matches = sorted(directory.rglob("LibreHardwareMonitor.exe"))
    return matches[0] if matches else None


def _enable_server(config_path: Path, port: int) -> None:
    update_lhm_config(
        config_path,
        {
            "runWebServerMenuItem": "true",
            "listenerPort": str(port),
            "listenerIp": "127.0.0.1",
            "startMinMenuItem": "true",
            "minTrayMenuItem": "true",
            "minCloseMenuItem": "true",
            "cpuMenuItem": "true",
        },
    )


def _answering(url: str) -> bool:
    try:
        LhmReader(url, timeout=2).read()
    except TempError:
        return False
    except OSError:
        return False
    return True


def _is_local(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "::1"}


def _port(url: str) -> int:
    parsed = urlparse(url)
    if parsed.port:
        return parsed.port
    return 443 if parsed.scheme == "https" else 80


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except OSError as exc:
        raise TempError(f"下載 LibreHardwareMonitor 失敗：{exc}") from exc


def _running_windows() -> bool:
    import subprocess

    result = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq LibreHardwareMonitor.exe", "/NH"],
        capture_output=True,
        text=True,
        check=False,
    )
    return "LibreHardwareMonitor.exe" in (result.stdout or "")


def _stop_windows() -> None:
    import subprocess

    subprocess.run(
        ["taskkill", "/IM", "LibreHardwareMonitor.exe", "/F"],
        capture_output=True,
        check=False,
    )


def _start_windows(exe: Path) -> None:
    import subprocess

    if _is_admin():
        subprocess.Popen([str(exe)], cwd=str(exe.parent), close_fds=True)
        return
    import ctypes

    result = ctypes.windll.shell32.ShellExecuteW(None, "runas", str(exe), None, str(exe.parent), 7)
    if result <= 32:
        raise TempError("沒有取得系統管理員權限，所以讀不到 CPU 溫度。請再執行一次，並在 Windows 的詢問按「是」。")


def _is_admin() -> bool:
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False
