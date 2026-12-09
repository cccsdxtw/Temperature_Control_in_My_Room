"""Temperature thresholds a person can change without editing JSON."""

import json
from dataclasses import dataclass
from pathlib import Path

from roomfan.config import ConfigError, save_config, settings_from_dict
from roomfan.decide import Rule

DEFAULT_ON = 80.0
DEFAULT_OFF = 70.0
DEFAULT_ON_HOLD = 60.0
DEFAULT_OFF_HOLD = 180.0
DEFAULT_MIN_ON = 180.0


@dataclass(frozen=True)
class Thresholds:
    on_celsius: float
    off_celsius: float
    on_hold_seconds: float
    off_hold_seconds: float
    min_on_seconds: float
    active_from: str = ""
    active_until: str = ""


def default_thresholds() -> Thresholds:
    return Thresholds(
        DEFAULT_ON,
        DEFAULT_OFF,
        DEFAULT_ON_HOLD,
        DEFAULT_OFF_HOLD,
        DEFAULT_MIN_ON,
    )


def validation_message(values: Thresholds) -> str:
    if not 0 <= values.on_celsius <= 120 or not 0 <= values.off_celsius <= 120:
        return "溫度要在 0 到 120 之間。"
    if values.on_celsius <= values.off_celsius:
        return "打開的溫度要高於關掉的溫度，中間留一點空隙，風扇才不會一直開關。"
    for value in (values.on_hold_seconds, values.off_hold_seconds, values.min_on_seconds):
        if value < 0:
            return "秒數不能是負的。"
    return clock_message(values.active_from, values.active_until)


def read_thresholds(path: str | Path) -> Thresholds:
    file = Path(path)
    if not file.is_file():
        return default_thresholds()
    raw = _read_object(file)
    return Thresholds(
        on_celsius=_optional_number(raw, "on_celsius", DEFAULT_ON),
        off_celsius=_optional_number(raw, "off_celsius", DEFAULT_OFF),
        on_hold_seconds=_optional_number(raw, "on_hold_seconds", DEFAULT_ON_HOLD),
        off_hold_seconds=_optional_number(raw, "off_hold_seconds", DEFAULT_OFF_HOLD),
        min_on_seconds=_optional_number(raw, "min_on_seconds", DEFAULT_MIN_ON),
        active_from=_optional_clock(raw, "active_from"),
        active_until=_optional_clock(raw, "active_until"),
    )


def write_thresholds(path: str | Path, values: Thresholds) -> None:
    message = validation_message(values)
    if message:
        raise ConfigError(message)
    file = Path(path)
    raw = _read_object(file) if file.is_file() else {}
    raw["on_celsius"] = _plain(values.on_celsius)
    raw["off_celsius"] = _plain(values.off_celsius)
    raw["on_hold_seconds"] = _plain(values.on_hold_seconds)
    raw["off_hold_seconds"] = _plain(values.off_hold_seconds)
    raw["min_on_seconds"] = _plain(values.min_on_seconds)
    raw["active_from"] = values.active_from
    raw["active_until"] = values.active_until
    try:
        settings = settings_from_dict(raw)
    except ConfigError:
        _write_raw(file, raw)
        return
    save_config(file, settings)


def plug_name(path: str | Path) -> str:
    file = Path(path)
    if not file.is_file():
        return "排風扇"
    plug = _read_object(file).get("plug") or {}
    if not isinstance(plug, dict):
        return "排風扇"
    name = str(plug.get("name") or "").strip()
    return name or "排風扇"


def rule_from_thresholds(values: Thresholds) -> Rule:
    return Rule(
        on_celsius=values.on_celsius,
        off_celsius=values.off_celsius,
        on_hold_seconds=values.on_hold_seconds,
        off_hold_seconds=values.off_hold_seconds,
        min_on_seconds=values.min_on_seconds,
        active_from=parse_clock(values.active_from),
        active_until=parse_clock(values.active_until),
    )


def load_rule(path: str | Path) -> Rule:
    values = read_thresholds(path)
    message = validation_message(values)
    if message:
        raise ConfigError(message)
    return rule_from_thresholds(values)


def describe(values: Thresholds) -> str:
    text = (
        f"CPU 到 {_num(values.on_celsius)}°C，並連續 {_duration(values.on_hold_seconds)}，就打開。\n"
        f"降到 {_num(values.off_celsius)}°C，並連續 {_duration(values.off_hold_seconds)}，就關掉。\n"
        f"一旦打開，至少轉 {_duration(values.min_on_seconds)}。"
    )
    hours = hours_sentence(values.active_from, values.active_until)
    if hours:
        text += "\n" + hours
    return text


def hours_sentence(start: str, end: str) -> str:
    if not start or not end:
        return ""
    return f"只在 {start} 到 {end} 會打開，時間一到就關掉。"


def clock_message(start: str, end: str) -> str:
    start = start.strip()
    end = end.strip()
    if not start and not end:
        return ""
    if not start or not end:
        return "開始和結束時間要一起填。"
    try:
        start_minute = parse_clock(start)
        end_minute = parse_clock(end)
    except ValueError:
        return "時間要寫成 10:00 這種格式。"
    if start_minute == end_minute:
        return "結束時間要和開始時間不同。"
    return ""


def parse_clock(value: str) -> int | None:
    text = value.strip()
    if not text:
        return None
    parts = text.split(":")
    if len(parts) not in {2, 3}:
        raise ValueError(value)
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError as exc:
        raise ValueError(value) from exc
    if hour == 24 and minute == 0:
        hour = 0
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ValueError(value)
    return hour * 60 + minute


def format_clock(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def duration_choices() -> list[tuple[float, str]]:
    return [
        (0, "馬上"),
        (30, "30 秒"),
        (60, "1 分鐘"),
        (120, "2 分鐘"),
        (180, "3 分鐘"),
        (300, "5 分鐘"),
        (600, "10 分鐘"),
    ]


def duration_label(seconds: float) -> str:
    for value, label in duration_choices():
        if value == seconds:
            return label
    return _duration(seconds)


def _duration(seconds: float) -> str:
    if seconds == 0:
        return "馬上"
    if seconds % 60 == 0 and seconds >= 60:
        return f"{int(seconds // 60)} 分鐘"
    return f"{_num(seconds)} 秒"


def _num(value: float) -> str:
    return f"{value:g}"


def _plain(value: float) -> float | int:
    if value == int(value):
        return int(value)
    return value


def _optional_clock(raw: dict, key: str) -> str:
    if key not in raw or raw[key] in (None, ""):
        return ""
    text = str(raw[key]).strip()
    try:
        minute = parse_clock(text)
    except ValueError as exc:
        raise ConfigError("時間要寫成 10:00 這種格式。") from exc
    if minute is None:
        return ""
    return format_clock(minute)


def _optional_number(raw: dict, key: str, default: float) -> float:
    if key not in raw:
        return default
    try:
        return float(raw[key])
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{key} 必須是數字") from exc


def _read_object(file: Path) -> dict:
    try:
        raw = json.loads(file.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{file.name} 不是合法的 JSON：{exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{file.name} 的內容必須是一個 JSON 物件")
    return raw


def _write_raw(file: Path, raw: dict) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_suffix(file.suffix + ".tmp")
    temporary.write_text(
        json.dumps(raw, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(file)
