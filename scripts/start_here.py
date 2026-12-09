"""Double-click entry for the room fan controller.

The batch files only find Python. Everything a person sees is printed here.
"""

import hashlib
import os
import subprocess
import sys
from pathlib import Path


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    mode = _mode(args)
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    _prepare_console()
    py = ensure_project_python(root)
    if not _same_executable(sys.executable, py):
        _replace_with(py, Path(__file__).resolve(), args)
    code = dispatch(root, mode)
    if code == 0 and mode in {"startup", "remove-startup", "pause", "resume", "setup", "settings"}:
        _wait("可以關閉這個視窗。")
    return code


def _mode(args: list[str]) -> str:
    if "--startup" in args:
        return "startup"
    if "--remove-startup" in args:
        return "remove-startup"
    if "--pause" in args:
        return "pause"
    if "--resume" in args:
        return "resume"
    if "--setup" in args:
        return "setup"
    if "--settings" in args:
        return "settings"
    return "run"


def venv_python(root: Path, platform_name: str | None = None) -> Path:
    platform_name = sys.platform if platform_name is None else platform_name
    windows = str(platform_name).startswith("win")
    folder = "Scripts" if windows else "bin"
    name = "python.exe" if windows else "python"
    return root / ".venv" / folder / name


def requirements_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def deps_current(venv_dir: Path, requirements: Path) -> bool:
    stamp = venv_dir / ".requirements.sha256"
    if not stamp.is_file() or not requirements.is_file():
        return False
    return stamp.read_text(encoding="utf-8").strip() == requirements_digest(requirements)


def write_deps_stamp(venv_dir: Path, requirements: Path) -> None:
    digest = requirements_digest(requirements)
    (venv_dir / ".requirements.sha256").write_text(digest + "\n", encoding="utf-8")


def ensure_project_python(root: Path) -> Path:
    py = venv_python(root)
    if not py.is_file():
        print("第一次使用，正在準備，請稍候。")
        subprocess.check_call([sys.executable, "-m", "venv", str(root / ".venv")])
    requirements = root / "requirements.txt"
    if not deps_current(root / ".venv", requirements) or not _imports_ok(py):
        print("正在安裝需要的套件，請稍候。")
        subprocess.check_call([str(py), "-m", "pip", "install", "-r", str(requirements)])
        write_deps_stamp(root / ".venv", requirements)
    return py


def dispatch(root: Path, mode: str) -> int:
    if mode == "startup":
        return _scheduled_task(root, remove=False)
    if mode == "remove-startup":
        return _scheduled_task(root, remove=True)
    if mode == "pause":
        code = subprocess.call([sys.executable, "-m", "roomfan", "pause"])
        if code == 0:
            print("已暫停。想恢復時，點兩下「恢復」。")
        return code
    if mode == "resume":
        code = subprocess.call([sys.executable, "-m", "roomfan", "resume"])
        if code == 0:
            print("已恢復。")
        return code
    if mode == "settings":
        return subprocess.call([sys.executable, "-m", "roomfan", "settings"])
    if mode == "setup" or not (root / "config.json").is_file():
        print("先選擇排風扇。接下來會問小米帳號和密碼。")
        code = subprocess.call([sys.executable, "-m", "roomfan", "setup"])
        if code != 0 or mode == "setup":
            if code == 0:
                print("設定好了。接下來點兩下「開始」。")
            return code
    spawn_tray(Path(sys.executable))
    print("已掛在右下角圖示欄。這個視窗可以關。")
    return 0


def tray_process_args(python_exe: Path) -> list[str]:
    pythonw = python_exe.with_name("pythonw.exe")
    launcher = pythonw if pythonw.is_file() else python_exe
    return [str(launcher), "-m", "roomfan", "run", "--tray"]


def spawn_tray(python_exe: Path) -> None:
    kwargs = {"close_fds": True}
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = 0x00000008 | 0x00000200
    subprocess.Popen(tray_process_args(python_exe), **kwargs)


def _scheduled_task(root: Path, remove: bool) -> int:
    script = root / "scripts" / "install_startup.ps1"
    command = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
    ]
    if remove:
        command.append("-Remove")
    code = subprocess.call(command)
    if code == 0 and remove:
        print("已取消開機自動啟動。")
    elif code == 0:
        print("已設定好。之後登入 Windows，排風扇會自己看溫度。")
    return code


def _imports_ok(py: Path) -> bool:
    result = subprocess.run(
        [str(py), "-c", "import miio, micloud"],
        capture_output=True,
    )
    return result.returncode == 0


def _same_executable(current: str, wanted: Path) -> bool:
    try:
        left = Path(current).resolve()
        right = wanted.resolve()
    except OSError:
        return False
    if sys.platform.startswith("win"):
        return str(left).lower() == str(right).lower()
    return left == right


def _replace_with(py: Path, script: Path, args: list[str]) -> None:
    argv = [str(py), str(script), *args]
    try:
        os.execv(str(py), argv)
    except OSError:
        raise SystemExit(subprocess.call(argv))


def _prepare_console() -> None:
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
        ctypes.windll.kernel32.SetConsoleTitleW("桌旁排風扇")
    except (AttributeError, OSError):
        pass
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass


def _wait(message: str) -> None:
    if message:
        print(message)
    try:
        input("按 Enter 關閉。")
    except EOFError:
        pass


if __name__ == "__main__":
    raise SystemExit(main())
