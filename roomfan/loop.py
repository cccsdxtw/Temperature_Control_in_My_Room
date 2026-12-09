"""One control cycle: read the CPU, then switch the plug if the rule says so."""

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from roomfan.cpu_temp import LhmReader
from roomfan.decide import Memory, Rule, decide
from roomfan.errors import RoomFanError


@dataclass
class CycleResult:
    temp: float | None
    sensor: str
    plug_on: bool | None
    action: str
    error: str


def rule_from_settings(settings) -> Rule:
    return Rule(
        on_celsius=settings.on_celsius,
        off_celsius=settings.off_celsius,
        on_hold_seconds=settings.on_hold_seconds,
        off_hold_seconds=settings.off_hold_seconds,
        min_on_seconds=settings.min_on_seconds,
    )


def local_minute(moment: datetime | None = None) -> int:
    return local_clock(moment)[0]


def local_clock(moment: datetime | None = None) -> tuple[int, int]:
    moment = datetime.now().astimezone() if moment is None else moment
    return moment.hour * 60 + moment.minute, moment.isoweekday()


def cycle(
    reader,
    plug,
    memory: Memory,
    rule: Rule,
    now: float,
    paused: bool,
    minute: int | None = None,
    weekday: int | None = None,
) -> CycleResult:
    errors = []
    temp = None
    sensor = ""
    try:
        reading = reader.read()
        temp = reading.celsius
        sensor = reading.label
    except Exception as exc:
        errors.append(f"溫度：{exc}")

    plug_on = None
    try:
        plug_on = plug.get_on()
    except Exception as exc:
        errors.append(f"插座狀態：{exc}")

    if paused:
        return CycleResult(temp, sensor, plug_on, "paused", "；".join(errors))

    if minute is None or weekday is None:
        clock_minute, clock_weekday = local_clock()
        if minute is None:
            minute = clock_minute
        if weekday is None:
            weekday = clock_weekday
    action = decide(temp, plug_on, now, memory, rule, minute, weekday)
    if action in {"on", "off"}:
        try:
            plug.set_on(action == "on")
        except Exception as exc:
            errors.append(f"開關：{exc}")
            action = "error"
        else:
            memory.turned_on_at = now if action == "on" else None
    return CycleResult(temp, sensor, plug_on, action, "；".join(errors))


def make_reader(settings) -> LhmReader:
    return LhmReader(settings.lhm_url, settings.cpu_sensor)


def write_status(path: Path, result: CycleResult, when: str) -> None:
    payload = {
        "time": when,
        "cpu_celsius": result.temp,
        "cpu_sensor": result.sensor,
        "plug_on": result.plug_on,
        "action": result.action,
        "error": result.error,
    }
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError as exc:
        winerror = getattr(exc, "winerror", None)
        if winerror == 5:
            return True
        if winerror == 87 or exc.errno == 3:
            return False
        return False
    return True


def acquire_lock(path: Path) -> None:
    if path.exists():
        try:
            pid = int(path.read_text(encoding="utf-8").strip())
        except ValueError:
            pid = 0
        if pid_alive(pid):
            raise RoomFanError(
                f"已經有一份在跑（pid {pid}）。不要開第二份，否則會搶著開關風扇。"
            )
    path.write_text(str(os.getpid()), encoding="utf-8")


def release_lock(path: Path) -> None:
    try:
        if path.exists() and path.read_text(encoding="utf-8").strip() == str(os.getpid()):
            path.unlink()
    except OSError:
        pass
