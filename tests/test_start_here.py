from pathlib import Path

from scripts.start_here import (
    deps_current,
    requirements_digest,
    venv_python,
    write_deps_stamp,
    _mode,
)


def test_double_click_runs_until_stopped():
    assert _mode([]) == "run"


def test_shortcut_flags():
    assert _mode(["--startup"]) == "startup"
    assert _mode(["--remove-startup"]) == "remove-startup"
    assert _mode(["--pause"]) == "pause"
    assert _mode(["--resume"]) == "resume"
    assert _mode(["--setup"]) == "setup"
    assert _mode(["--settings"]) == "settings"


def test_windows_venv_python_is_the_one_a_bat_file_can_start():
    path = venv_python(Path("C:/room"), platform_name="win32")
    assert path == Path("C:/room/.venv/Scripts/python.exe")


def test_deps_stamp_changes_when_requirements_change(tmp_path):
    requirements = tmp_path / "requirements.txt"
    venv = tmp_path / ".venv"
    venv.mkdir()
    requirements.write_text("micloud\n", encoding="utf-8")
    assert deps_current(venv, requirements) is False
    write_deps_stamp(venv, requirements)
    assert deps_current(venv, requirements) is True
    requirements.write_text("micloud\npython-miio\n", encoding="utf-8")
    assert deps_current(venv, requirements) is False
    assert requirements_digest(requirements)
