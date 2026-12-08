import json

from roomfan.spec import lookup_switch, newest_device_urn, switch_properties


def test_newest_urn_wins():
    page = (
        "urn:miot-spec-v2:device:outlet:0000A002:cuco-v3:1 "
        "urn:miot-spec-v2:device:outlet:0000A002:cuco-v3:2"
    )
    assert newest_device_urn(page).endswith(":2")


def test_switch_properties_skip_read_only_copies():
    spec = {
        "services": [
            {
                "iid": 2,
                "type": "urn:miot-spec-v2:service:switch:0000780C:demo:1",
                "properties": [
                    {
                        "iid": 1,
                        "type": "urn:miot-spec-v2:property:on:00000006:demo:1",
                        "access": ["read", "write"],
                    },
                    {
                        "iid": 2,
                        "type": "urn:miot-spec-v2:property:on:00000006:demo:1",
                        "access": ["read"],
                    },
                ],
            },
            {
                "iid": 4,
                "type": "urn:miot-spec-v2:service:switch:0000780C:demo:1",
                "properties": [
                    {
                        "iid": 1,
                        "type": "urn:miot-spec-v2:property:on:00000006:demo:1",
                        "access": ["read", "write"],
                    }
                ],
            },
        ]
    }
    assert switch_properties(spec) == [(2, 1), (4, 1)]


def test_lookup_switch_follows_the_page_then_the_instance():
    urn = "urn:miot-spec-v2:device:outlet:0000A002:demo-plug:2"
    spec = {
        "services": [
            {
                "iid": 2,
                "type": "urn:miot-spec-v2:service:switch:0000780C:demo:1",
                "properties": [
                    {
                        "iid": 1,
                        "type": "urn:miot-spec-v2:property:on:00000006:demo:1",
                        "access": ["read", "write"],
                    }
                ],
            }
        ]
    }
    pages = {
        "https://home.miot-spec.com/spec/demo.plug": urn.encode(),
        "https://miot-spec.org/miot-spec-v2/instance?type="
        + __import__("urllib.request").request.quote(urn, safe=""): json.dumps(spec).encode(),
    }

    def fetch(url, timeout):
        return pages[url]

    assert lookup_switch("demo.plug", fetch=fetch) == [(2, 1)]
    assert lookup_switch("", fetch=fetch) == []
