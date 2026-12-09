"""List the plugs on a Xiaomi account."""

import re
from dataclasses import dataclass

from roomfan.config import token_usable
from roomfan.errors import SetupError

LOCALES = ("sg", "cn", "de", "us", "ru", "i2")


@dataclass(frozen=True)
class CloudDevice:
    did: str
    name: str
    model: str
    ip: str
    token: str
    mac: str
    locale: str
    online: bool | None
    parent_id: str


def locale_order(preferred: str) -> list[str]:
    preferred = (preferred or "sg").strip().lower()
    order = [item for item in LOCALES if item != preferred]
    if preferred in LOCALES:
        return [preferred] + order
    return list(LOCALES)


def parse_device(entry: dict, locale: str) -> CloudDevice | None:
    if not isinstance(entry, dict):
        return None
    did = str(entry.get("did") or "").strip()
    if not did:
        return None
    online = entry.get("isOnline")
    if isinstance(online, str):
        online = online.strip().lower() == "true"
    elif not isinstance(online, bool):
        online = None
    return CloudDevice(
        did=did,
        name=str(entry.get("name") or "(未命名)"),
        model=str(entry.get("model") or ""),
        ip=str(entry.get("localip") or "").strip(),
        token=str(entry.get("token") or "").strip().lower(),
        mac=str(entry.get("mac") or "").strip(),
        locale=locale,
        online=online,
        parent_id=str(entry.get("parent_id") or "").strip(),
    )


def list_devices(cloud, locales) -> list[CloudDevice]:
    found: dict[str, CloudDevice] = {}
    failures = []
    for locale in locales:
        try:
            entries = cloud.get_devices(country=locale) or []
        except Exception as exc:
            failures.append(f"{locale}：{exc}")
            continue
        if not isinstance(entries, list):
            failures.append(f"{locale}：回應不是裝置列表")
            continue
        for entry in entries:
            device = parse_device(entry, locale)
            if device is None:
                continue
            current = found.get(device.did)
            if current is None or (
                not token_usable(current.token) and token_usable(device.token)
            ):
                found[device.did] = device
    if not found:
        detail = "；".join(failures)
        extra = f"（{detail}）" if detail else ""
        raise SetupError(
            "這個小米帳號沒有讀到任何裝置。台灣的米家通常在 sg 伺服器，中國大陸在 cn。"
            + extra
        )
    return list(found.values())


def rank(device: CloudDevice) -> tuple:
    name = device.name
    model = device.model.lower()
    lowered = name.lower()
    if "排風" in name or "風扇" in name or "fan" in lowered:
        group = 0
    elif any(word in name for word in ("插座", "開關")) or any(
        word in model for word in ("plug", "outlet", "switch")
    ):
        group = 1
    else:
        group = 2
    offline = 1 if device.online is False else 0
    return (group, offline, name)


def choose_devices(devices: list[CloudDevice], name: str | None, input_fn) -> list[CloudDevice]:
    ordered = sorted(devices, key=lambda item: (rank(item), item.name))
    if not ordered:
        raise SetupError("這個帳號在這個區域沒有裝置。")
    if name:
        names = [item.strip() for item in re.split(r"[,，]", name) if item.strip()]
        return [choose_device(ordered, item, input_fn) for item in names]
    print("帳號裡的裝置：")
    for index, device in enumerate(ordered, start=1):
        print(f"  {index}. {device.name}（{device.model or '未知型號'}）")
    raw = input_fn("輸入編號，空白或逗號分開。電燈、門窗、插座可以一起選：")
    return [ordered[index - 1] for index in parse_indexes(raw, len(ordered))]


def parse_indexes(raw: str, count: int) -> list[int]:
    parts = [part for part in re.split(r"[\s,，、]+", str(raw).strip()) if part]
    if not parts:
        raise SetupError("請輸入編號")
    indexes = []
    for part in parts:
        if not part.isdigit() or not 1 <= int(part) <= count:
            raise SetupError(f"沒有編號 {part}")
        number = int(part)
        if number not in indexes:
            indexes.append(number)
    return indexes


def choose_device(devices: list[CloudDevice], name: str | None, input_fn) -> CloudDevice:
    ordered = sorted(devices, key=rank)
    if name:
        matches = [device for device in ordered if device.name == name]
        if len(matches) == 1:
            return matches[0]
        if not matches:
            raise SetupError(f"帳號裡沒有名稱剛好是「{name}」的裝置")
        raise SetupError(f"有 {len(matches)} 個裝置都叫「{name}」，請不要用 --name，改用編號選")

    print("帳號裡的裝置（排風扇和插座排在前面）：")
    for index, device in enumerate(ordered, start=1):
        if device.online is True:
            state = "線上"
        elif device.online is False:
            state = "離線"
        else:
            state = "狀態未知"
        where = device.ip or "無區域網路 IP"
        print(
            f"{index:3}  {device.name}  {device.model}  {where}  {state}  {device.locale}"
        )
    while True:
        raw = input_fn("輸入要控制的編號（桌旁排風扇）：").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(ordered):
            return ordered[int(raw) - 1]
        print("請輸入列表上的編號")
