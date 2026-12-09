import json

import pytest

from roomfan.errors import PlugError
from roomfan.plug import (
    CloudPlug,
    LanPlug,
    candidate_pairs,
    first_working,
    parse_miot,
    value_as_bool,
)


def test_parse_lan_and_cloud_shapes():
    assert parse_miot([{"code": 0, "value": True}]) is True
    assert (
        parse_miot({"code": 0, "result": [{"code": 0, "value": 0}]}) == 0
    )
    assert value_as_bool(parse_miot([{"code": 0, "value": "off"}])) is False
    with pytest.raises(PlugError, match="拒絕"):
        parse_miot({"code": -704042011, "message": "device offline"})


class FakeDevice:
    def __init__(self):
        self.on = False

    def send(self, command, params, retry_count=1):
        if command == "get_properties":
            return [{"code": 0, "value": self.on, "siid": params[0]["siid"]}]
        self.on = params[0]["value"]
        return [{"code": 0}]


def test_lan_plug_reads_and_writes_through_the_given_property():
    device = FakeDevice()
    plug = LanPlug("127.0.0.1", "ab" * 16, 2, 1, device=device)
    assert plug.get_on() is False
    plug.set_on(True)
    assert plug.get_on() is True


def test_first_working_skips_a_rejected_property():
    def make(siid, piid):
        device = FakeDevice()
        if (siid, piid) == (2, 1):
            device.send = lambda *args, **kwargs: [{"code": -1, "message": "no"}]
        return LanPlug("127.0.0.1", "ab" * 16, siid, piid, device=device)

    pair, state, plug = first_working([(2, 1), (3, 1)], make)
    assert pair == (3, 1)
    assert state is False
    assert plug.siid == 3


class FakeCloud:
    def __init__(self):
        self.service_token = "token"
        self.calls = []
        self.logins = 0

    def _get_api_url(self, country):
        return "https://sg.api.io.mi.com/app"

    def login(self):
        self.logins += 1
        self.service_token = "token"
        return True

    def request(self, url, params):
        self.calls.append((url, json.loads(params["data"])))
        if len(self.calls) == 1:
            return None
        return json.dumps({"code": 0, "result": [{"code": 0, "value": False}]})


def test_cloud_plug_retries_once_after_an_empty_response():
    cloud = FakeCloud()
    plug = CloudPlug("user", "secret", "sg", "123", 2, 1, cloud=cloud)
    plug.set_on(False)
    assert cloud.logins == 1
    url, body = cloud.calls[-1]
    assert url.endswith("/miotspec/prop/set")
    assert body["params"][0]["value"] is False
    assert body["params"][0]["did"] == "123"


def test_curtain_position_is_open_at_100_and_closed_at_0():
    device = FakeDevice()
    plug = LanPlug("127.0.0.1", "ab" * 16, 2, 1, device=device, kind="position")
    plug.set_on(True)
    assert device.on == 100
    assert plug.get_on() is True
    plug.set_on(False)
    assert device.on == 0
    assert plug.get_on() is False
