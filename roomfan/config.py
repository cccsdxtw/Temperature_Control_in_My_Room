import json
import os
from dataclasses import dataclass
from pathlib import Path

from roomfan.errors import ConfigError


@dataclass(frozen=True)
class PlugConfig:
    name: str
    mode: str
    ip: str
    token: str
    model: str
    did: str
    mac: str
    locale: str
    siid: int
    piid: int
    kind: str = "on"
    role: str = "switch"
    follow: bool = True


@dataclass(frozen=True)
class Settings:
    lhm_url: str
    poll_seconds: float
    on_celsius: float
    off_celsius: float
    on_hold_seconds: float
    off_hold_seconds: float
    min_on_seconds: float
    cpu_sensor: str
    plug: PlugConfig
    cloud_username: str
    cloud_password: str
    active_from: str = ""
    active_until: str = ""
    windows: tuple[tuple[str, str], ...] = ()
    weekdays: tuple[int, ...] = ()
    devices: tuple[PlugConfig, ...] = ()


def token_usable(token: str) -> bool:
    token = token.strip().lower()
    if len(token) != 32 or any(char not in "0123456789abcdef" for char in token):
        return False
    return token not in {"0" * 32, "f" * 32}


def load_config(path: str | Path) -> Settings:
    file = Path(path)
    if not file.is_file():
        raise ConfigError(f"找不到 {file}。請先執行 python -m roomfan setup")
    try:
        raw = json.loads(file.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{file} 不是合法的 JSON：{exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{file} 的內容必須是一個 JSON 物件")
    return settings_from_dict(raw)


def settings_from_dict(raw: dict) -> Settings:
    plug_raw = raw.get("plug") or {}
    cloud_raw = raw.get("cloud") or {}
    if not isinstance(plug_raw, dict) or not isinstance(cloud_raw, dict):
        raise ConfigError("plug 和 cloud 必須是物件")

    mode = str(plug_raw.get("mode") or "lan").lower()
    if mode not in {"lan", "cloud"}:
        raise ConfigError("plug.mode 只能是 lan 或 cloud")

    plug = _plug_config(plug_raw, "plug")
    device_raw = raw.get("devices")
    devices = ()
    if isinstance(device_raw, list):
        devices = tuple(_plug_config(item, f"devices[{index}]") for index, item in enumerate(device_raw) if isinstance(item, dict))
    settings = Settings(
        lhm_url=str(raw.get("lhm_url") or "http://127.0.0.1:8085/data.json").strip(),
        poll_seconds=_number(raw.get("poll_seconds", 15), "poll_seconds"),
        on_celsius=_number(raw.get("on_celsius", 80), "on_celsius"),
        off_celsius=_number(raw.get("off_celsius", 70), "off_celsius"),
        on_hold_seconds=_number(raw.get("on_hold_seconds", 60), "on_hold_seconds"),
        off_hold_seconds=_number(raw.get("off_hold_seconds", 180), "off_hold_seconds"),
        min_on_seconds=_number(raw.get("min_on_seconds", 180), "min_on_seconds"),
        cpu_sensor=str(raw.get("cpu_sensor") or "").strip(),
        plug=plug,
        cloud_username=str(cloud_raw.get("username") or "").strip(),
        cloud_password=str(cloud_raw.get("password") or ""),
        active_from=str(raw.get("active_from") or "").strip(),
        active_until=str(raw.get("active_until") or "").strip(),
        windows=_schedule_windows(raw),
        weekdays=_schedule_weekdays(raw),
        devices=devices,
    )
    _validate(settings)
    return settings


def settings_to_dict(settings: Settings) -> dict:
    return {
        "lhm_url": settings.lhm_url,
        "poll_seconds": settings.poll_seconds,
        "on_celsius": settings.on_celsius,
        "off_celsius": settings.off_celsius,
        "on_hold_seconds": settings.on_hold_seconds,
        "off_hold_seconds": settings.off_hold_seconds,
        "min_on_seconds": settings.min_on_seconds,
        "cpu_sensor": settings.cpu_sensor,
        "plug": {
            "name": settings.plug.name,
            "mode": settings.plug.mode,
            "ip": settings.plug.ip,
            "token": settings.plug.token,
            "model": settings.plug.model,
            "did": settings.plug.did,
            "mac": settings.plug.mac,
            "locale": settings.plug.locale,
            "siid": settings.plug.siid,
            "piid": settings.plug.piid,
            "kind": settings.plug.kind,
            "role": settings.plug.role,
            "follow": settings.plug.follow,
        },
        "devices": [_plug_dict(item) for item in settings.devices],
        "cloud": {
            "username": settings.cloud_username,
            "password": settings.cloud_password,
        },
        "active_from": settings.active_from,
        "active_until": settings.active_until,
        "windows": [list(pair) for pair in settings.windows],
        "weekdays": list(settings.weekdays),
    }


def save_config(path: str | Path, settings: Settings) -> None:
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_suffix(file.suffix + ".tmp")
    temporary.write_text(
        json.dumps(settings_to_dict(settings), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(file)
    try:
        os.chmod(file, 0o600)
    except OSError:
        pass


def followers(settings: Settings) -> tuple[PlugConfig, ...]:
    chosen = tuple(item for item in settings.devices if item.follow)
    if chosen:
        return chosen
    if settings.devices:
        return ()
    return (settings.plug,)


def build_plug(settings: Settings, plug: PlugConfig | None = None):
    from roomfan.plug import IdlePlug, PlugGroup

    targets = (plug,) if plug is not None else followers(settings)
    plugs = [_one_plug(settings, item) for item in targets]
    if not plugs:
        return IdlePlug()
    if len(plugs) == 1:
        return plugs[0]
    return PlugGroup(plugs)


def _one_plug(settings: Settings, plug: PlugConfig):
    from roomfan.plug import CloudPlug, LanPlug

    if plug.mode == "lan":
        return LanPlug(
            plug.ip,
            plug.token,
            plug.siid,
            plug.piid,
            model=plug.model,
            kind=plug.kind,
        )
    return CloudPlug(
        settings.cloud_username,
        settings.cloud_password,
        plug.locale,
        plug.did,
        plug.siid,
        plug.piid,
        kind=plug.kind,
    )


def _plug_config(plug_raw: dict, label: str) -> PlugConfig:
    if not isinstance(plug_raw, dict):
        raise ConfigError(f"{label} 必須是物件")
    mode = str(plug_raw.get("mode") or "lan").lower()
    if mode not in {"lan", "cloud"}:
        raise ConfigError(f"{label}.mode 只能是 lan 或 cloud")
    follow = plug_raw.get("follow", True)
    return PlugConfig(
        name=str(plug_raw.get("name") or "裝置"),
        mode=mode,
        ip=str(plug_raw.get("ip") or "").strip(),
        token=str(plug_raw.get("token") or "").strip().lower(),
        model=str(plug_raw.get("model") or "").strip(),
        did=str(plug_raw.get("did") or "").strip(),
        mac=str(plug_raw.get("mac") or "").strip(),
        locale=str(plug_raw.get("locale") or "sg").strip().lower(),
        siid=_integer(plug_raw.get("siid", 2), f"{label}.siid"),
        piid=_integer(plug_raw.get("piid", 1), f"{label}.piid"),
        kind=str(plug_raw.get("kind") or "on"),
        role=str(plug_raw.get("role") or "switch"),
        follow=follow is not False and follow not in {0, "0", "false", "False"},
    )


def _plug_dict(plug: PlugConfig) -> dict:
    return {
        "name": plug.name,
        "mode": plug.mode,
        "ip": plug.ip,
        "token": plug.token,
        "model": plug.model,
        "did": plug.did,
        "mac": plug.mac,
        "locale": plug.locale,
        "siid": plug.siid,
        "piid": plug.piid,
        "kind": plug.kind,
        "role": plug.role,
        "follow": plug.follow,
    }


def display_role(name: str, role: str) -> str:
    if role and role != "switch":
        return role
    if "燈" in name:
        return "light"
    if any(word in name for word in ("窗", "簾")):
        return "curtain"
    if "排風" in name or "風扇" in name:
        return "fan"
    return role or "switch"


def role_label(role: str) -> str:
    return {"light": "電燈", "curtain": "門窗", "fan": "風扇", "switch": "插座"}.get(role, "其他")


def _schedule_windows(raw: dict):
    if "windows" not in raw:
        return ()
    from roomfan.thresholds import normalize_windows

    return normalize_windows(raw.get("windows"))


def _schedule_weekdays(raw: dict):
    if "weekdays" not in raw:
        return ()
    from roomfan.thresholds import normalize_weekdays

    return normalize_weekdays(raw.get("weekdays"))


def _number(value, name: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} 必須是數字") from exc


def _integer(value, name: str) -> int:
    number = _number(value, name)
    if number != int(number):
        raise ConfigError(f"{name} 必須是整數")
    return int(number)


def _validate(settings: Settings) -> None:
    if not settings.lhm_url.startswith(("http://", "https://")):
        raise ConfigError("lhm_url 必須是 http 網址")
    if not 5 <= settings.poll_seconds <= 600:
        raise ConfigError("poll_seconds 要在 5 到 600 秒之間")
    for name, value in (
        ("on_celsius", settings.on_celsius),
        ("off_celsius", settings.off_celsius),
    ):
        if not 0 <= value <= 120:
            raise ConfigError(f"{name} 要在 0 到 120 之間")
    if settings.on_celsius <= settings.off_celsius:
        raise ConfigError("on_celsius 必須高於 off_celsius，兩個溫度分開才不會一直開關")
    for name, value in (
        ("on_hold_seconds", settings.on_hold_seconds),
        ("off_hold_seconds", settings.off_hold_seconds),
        ("min_on_seconds", settings.min_on_seconds),
    ):
        if value < 0:
            raise ConfigError(f"{name} 不能是負數")
    from roomfan.thresholds import clock_message, schedule_message

    message = clock_message(settings.active_from, settings.active_until)
    if message:
        raise ConfigError(message)
    message = schedule_message(settings.windows, settings.weekdays)
    if message:
        raise ConfigError(message)

    for plug in (settings.plug, *settings.devices):
        _validate_plug(settings, plug)


def _validate_plug(settings: Settings, plug: PlugConfig) -> None:
    if plug.mode == "lan":
        if not plug.ip:
            raise ConfigError("區域網路模式需要插座的 IP。請執行 python -m roomfan setup")
        if not token_usable(plug.token):
            raise ConfigError("區域網路模式需要插座的 token。請執行 python -m roomfan setup")
    else:
        if not plug.did:
            raise ConfigError("雲端模式需要插座的 did")
        if not settings.cloud_username or not settings.cloud_password:
            raise ConfigError("雲端模式需要小米帳號和密碼")
        if plug.locale not in {"sg", "cn", "de", "us", "ru", "i2"}:
            raise ConfigError("plug.locale 必須是 sg、cn、de、us、ru 或 i2")
