"""Pick the Mi Home plug and write config.json."""

import json
from dataclasses import dataclass
from pathlib import Path

from roomfan.cloud_devices import choose_devices, list_devices, locale_order
from roomfan.config import save_config, settings_from_dict, token_usable
from roomfan.errors import ConfigError, SetupError
from roomfan.plug import CloudPlug, LanPlug, candidate_pairs, first_working
from roomfan.spec import lookup_controls


@dataclass(frozen=True)
class Connection:
    mode: str
    siid: int
    piid: int
    state: bool
    lan_error: str


def login(username: str, password: str):
    from micloud import MiCloud
    from micloud.micloudexception import MiCloudAccessDenied

    cloud = MiCloud(username, password)
    try:
        ok = cloud.login()
    except MiCloudAccessDenied as exc:
        raise SetupError(
            "小米拒絕登入。請核對帳號密碼。若小米要求簡訊或驗證碼，這個程式無法代過那一步。"
        ) from exc
    if not ok:
        raise SetupError(
            "小米帳號登入失敗。請核對帳號密碼。若小米要求簡訊或驗證碼，這個程式無法代過那一步。"
        )
    return cloud


def connect_device(device, pairs, username, password, cloud) -> Connection:
    lan_error = ""
    can_lan = bool(device.ip) and token_usable(device.token) and not device.parent_id
    if can_lan:
        try:
            def make_lan(siid, piid):
                return LanPlug(device.ip, device.token, siid, piid, model=device.model)

            pair, state, _plug = first_working(pairs, make_lan)
            return Connection("lan", pair[0], pair[1], bool(state), "")
        except Exception as exc:
            lan_error = str(exc)
    else:
        lan_error = "這顆裝置沒有可用的區域網路位址或 token"

    try:
        def make_cloud(siid, piid):
            return CloudPlug(
                username,
                password,
                device.locale,
                device.did,
                siid,
                piid,
                cloud=cloud,
            )

        pair, state, _plug = first_working(pairs, make_cloud)
    except Exception as exc:
        raise SetupError(
            "讀不到這個裝置的開關。\n"
            f"區域網路：{lan_error}\n"
            f"雲端：{exc}\n"
            "請確認它在米家裡是線上的。若要用區域網路，打開該裝置設定裡的「區域網路通訊」，"
            "電腦和插座要在同一個 Wi-Fi（不能一個在訪客網路），然後再執行 setup。"
        ) from exc
    return Connection("cloud", pair[0], pair[1], bool(state), lan_error)


def run_setup(
    config_path,
    username,
    password,
    locale="sg",
    name=None,
    input_fn=input,
    confirm_fn=None,
    cloud=None,
    lookup=None,
    connect=None,
) -> Connection:
    if cloud is None:
        print("正在登入小米帳號…")
        cloud = login(username, password)
    print("正在讀取帳號裡的裝置。台灣的米家通常在 sg，中國大陸在 cn。")
    devices = list_devices(cloud, locale_order(locale))
    selected = choose_devices(devices, name, input_fn)
    print("使用 " + "、".join(f"「{item.name}」" for item in selected) + "。")

    connect_one = connect or connect_device
    saved = []
    for device in selected:
        points = _normalize_points((lookup or lookup_controls)(device.model))
        spec_pairs = [(siid, piid) for siid, piid, _kind, _role in points]
        pairs = candidate_pairs(spec_pairs)
        connection = connect_one(device, pairs, username, password, cloud)
        kind, role = _kind_for(points, connection.siid, connection.piid)
        state_text = "開" if connection.state else "關"
        print(f"已讀到「{device.name}」，目前是{state_text}。")
        saved.append((device, connection, kind, role))

    needs_cloud = any(item.mode == "cloud" for _device, item, _kind, _role in saved)
    if needs_cloud:
        print("其中有裝置區域網路沒有連上。雲端模式會把小米帳號和密碼寫進這台電腦的 config.json。")
        agreed = (confirm_fn or _confirm)("要改用雲端模式並儲存密碼嗎？輸入 y 表示同意：")
        if not agreed:
            raise SetupError(
                "已取消，沒有寫入設定。請到米家打開裝置的「區域網路通訊」後再執行 setup。"
            )
        saved_user, saved_password = username, password
    else:
        saved_user, saved_password = "", ""
        print("密碼不會寫進設定檔。")

    device_rows = [
        _device_row(device, connection, kind, role) for device, connection, kind, role in saved
    ]
    primary = _primary_row(device_rows)
    existing = _read_existing(config_path)
    try:
        settings = settings_from_dict(
            {
                "lhm_url": existing.get("lhm_url", "http://127.0.0.1:8085/data.json"),
                "poll_seconds": _kept(existing, "poll_seconds", 15),
                "on_celsius": _kept(existing, "on_celsius", 80),
                "off_celsius": _kept(existing, "off_celsius", 70),
                "on_hold_seconds": _kept(existing, "on_hold_seconds", 60),
                "off_hold_seconds": _kept(existing, "off_hold_seconds", 180),
                "min_on_seconds": _kept(existing, "min_on_seconds", 180),
                "cpu_sensor": existing.get("cpu_sensor", ""),
                "active_from": existing.get("active_from", ""),
                "active_until": existing.get("active_until", ""),
                "windows": existing.get("windows", []),
                "weekdays": existing.get("weekdays", []),
                "plug": primary,
                "devices": device_rows,
                "cloud": {"username": saved_user, "password": saved_password},
            }
        )
        save_config(config_path, settings)
    except ConfigError as exc:
        raise SetupError(str(exc)) from exc
    print(f"設定已寫入 {config_path}")
    print("下一步：")
    print("  python -m roomfan check")
    print("  python -m roomfan once --force on")
    print("  python -m roomfan once --force off")
    print("  python -m roomfan run")
    return saved[0][1]


def _normalize_points(points) -> list[tuple]:
    rows = []
    for item in points or []:
        if len(item) >= 4:
            rows.append((int(item[0]), int(item[1]), str(item[2]), str(item[3])))
        else:
            rows.append((int(item[0]), int(item[1]), "on", "switch"))
    return rows


def _kind_for(points, siid, piid) -> tuple[str, str]:
    for point_siid, point_piid, kind, role in points:
        if point_siid == int(siid) and point_piid == int(piid):
            return kind, role
    return "on", "switch"


def _device_row(device, connection, kind, role) -> dict:
    return {
        "name": device.name,
        "mode": connection.mode,
        "ip": device.ip,
        "token": device.token,
        "model": device.model,
        "did": device.did,
        "mac": device.mac,
        "locale": device.locale,
        "siid": connection.siid,
        "piid": connection.piid,
        "kind": kind or "on",
        "role": role or "switch",
        "follow": True,
    }


def _primary_row(rows: list[dict]) -> dict:
    for row in rows:
        if row.get("role") == "fan" or "排風" in str(row.get("name")) or "風扇" in str(row.get("name")):
            return row
    return rows[0]


def _confirm(prompt: str) -> bool:
    return input(prompt).strip().lower() in {"y", "yes", "是"}


def _kept(existing: dict, key: str, default):
    if key not in existing:
        return default
    try:
        return float(existing[key])
    except (TypeError, ValueError):
        return default


def _read_existing(config_path) -> dict:
    file = Path(config_path)
    if not file.is_file():
        return {}
    try:
        raw = json.loads(file.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}
