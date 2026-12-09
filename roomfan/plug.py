"""Turn a Mi Home plug on or off.

LAN mode talks to the plug on the local network with its device token.
Cloud mode uses the Xiaomi account when the plug has no LAN address, which
is how gateway child devices and plugs with LAN control disabled behave.
"""

import json

from roomfan.errors import PlugError


def encode_on(kind: str, on: bool):
    if kind == "position":
        return 100 if on else 0
    if kind == "motor":
        return 1 if on else 2
    return bool(on)


def decode_on(kind: str, value) -> bool:
    if kind == "position":
        try:
            return float(value) > 0
        except (TypeError, ValueError) as exc:
            raise PlugError(f"無法把門窗位置解讀成開關：{value!r}") from exc
    if kind == "motor":
        return value in {1, "1", True}
    return value_as_bool(value)


def value_as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "on", "true", "yes"}
    raise PlugError(f"無法把插座狀態解讀成開關：{value!r}")


def parse_miot(response) -> object:
    """Return the property value from a MIoT get/set response.

    A set response often has no value. The return is then None, after the
    response code has been checked.
    """
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except json.JSONDecodeError as exc:
            raise PlugError("插座回應不是 JSON") from exc

    if isinstance(response, dict):
        code = response.get("code", 0)
        result = response.get("result")
        if code not in (0, None) and not isinstance(result, list):
            message = response.get("message") or f"code {code}"
            raise PlugError(f"插座拒絕指令（{message}）")
        if isinstance(result, list):
            response = result

    if isinstance(response, list):
        if not response:
            raise PlugError("插座回應是空的")
        response = response[0]

    if not isinstance(response, dict):
        raise PlugError(f"無法辨認插座回應：{response!r}")

    code = response.get("code", 0)
    if code not in (0, None):
        message = response.get("message") or f"code {code}"
        raise PlugError(f"插座拒絕指令（{message}）")
    return response.get("value")


def candidate_pairs(spec_pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    pairs: list[tuple[int, int]] = []
    for pair in list(spec_pairs) + [(2, 1)]:
        if pair not in pairs:
            pairs.append(pair)
    return pairs


def first_working(pairs, make_plug):
    """Return ``(pair, state, plug)`` for the first plug that answers."""
    errors = []
    if not pairs:
        raise PlugError("沒有可試的開關編號")
    for siid, piid in pairs:
        plug = make_plug(siid, piid)
        try:
            state = plug.get_on()
        except Exception as exc:
            errors.append(f"siid {siid} piid {piid}：{exc}")
            continue
        return (siid, piid), state, plug
    raise PlugError("；".join(errors))


class IdlePlug:
    """No device is set to follow the temperature."""

    def get_on(self) -> bool:
        return False

    def set_on(self, on: bool) -> None:
        return None


class PlugGroup:
    """Several devices that follow the same on/off decision."""

    def __init__(self, plugs):
        self.plugs = list(plugs)

    def get_on(self) -> bool:
        return self.plugs[0].get_on()

    def set_on(self, on: bool) -> None:
        errors = []
        for plug in self.plugs:
            try:
                plug.set_on(on)
            except Exception as exc:
                errors.append(str(exc))
        if errors:
            raise PlugError("；".join(errors))


class LanPlug:
    def __init__(self, ip, token, siid, piid, model="", device=None, timeout=5, kind="on"):
        self.siid = int(siid)
        self.piid = int(piid)
        self.kind = kind or "on"
        self._token = token or ""
        if device is None:
            from miio import Device

            device = Device(
                ip,
                token,
                lazy_discover=True,
                timeout=timeout,
                model=model or None,
            )
        self._device = device

    def get_on(self) -> bool:
        response = self._send(
            "get_properties",
            [{"did": "power", "siid": self.siid, "piid": self.piid}],
        )
        return decode_on(self.kind, parse_miot(response))

    def set_on(self, on: bool) -> None:
        response = self._send(
            "set_properties",
            [{"did": "power", "siid": self.siid, "piid": self.piid, "value": encode_on(self.kind, on)}],
        )
        parse_miot(response)

    def _send(self, command, params):
        try:
            return self._device.send(command, params, retry_count=1)
        except Exception as exc:
            message = str(exc)
            if self._token:
                message = message.replace(self._token, "（token）")
            raise PlugError(f"連不到插座：{message}") from exc


class CloudPlug:
    def __init__(self, username, password, locale, did, siid, piid, cloud=None, kind="on"):
        self.locale = locale
        self.did = str(did)
        self.siid = int(siid)
        self.piid = int(piid)
        self.kind = kind or "on"
        if cloud is None:
            from micloud import MiCloud
            from micloud.micloudexception import MiCloudAccessDenied

            cloud = MiCloud(username, password)
            try:
                ok = cloud.login()
            except MiCloudAccessDenied as exc:
                raise PlugError(
                    "小米拒絕登入。若帳號開了簡訊或驗證碼，這個程式無法代過那一步。"
                ) from exc
            if not ok:
                raise PlugError("小米帳號登入失敗")
        self._cloud = cloud

    def get_on(self) -> bool:
        payload = self._call(
            "/miotspec/prop/get",
            [{"did": self.did, "siid": self.siid, "piid": self.piid}],
        )
        return decode_on(self.kind, parse_miot(payload))

    def set_on(self, on: bool) -> None:
        payload = self._call(
            "/miotspec/prop/set",
            [
                {
                    "did": self.did,
                    "siid": self.siid,
                    "piid": self.piid,
                    "value": encode_on(self.kind, on),
                }
            ],
        )
        parse_miot(payload)

    def _call(self, path, params):
        raw = self._request(path, params)
        if not raw:
            self._cloud.service_token = None
            if not self._cloud.login():
                raise PlugError("小米雲端登入失效")
            raw = self._request(path, params)
        if not raw:
            raise PlugError("小米雲端沒有回應")
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise PlugError("小米雲端回應無法解析") from exc

    def _request(self, path, params):
        url = self._cloud._get_api_url(self.locale) + path
        body = {"datasource": 1, "params": params}
        return self._cloud.request(
            url,
            {"data": json.dumps(body, separators=(",", ":"))},
        )
