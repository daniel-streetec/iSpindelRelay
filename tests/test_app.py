import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.forwarder import mask_url
from app.main import create_app, extract_fields

PAYLOAD = {
    "name": "iSpindel000", "ID": 1234567, "token": "", "angle": 45.1, "temperature": 20.5,
    "temp_units": "C", "battery": 3.9, "gravity": 1.042, "interval": 900, "RSSI": -71,
}
GF_URL = "http://community.grainfather.com/iot/abcd-efgh-ijkl/ispindel"


def make_client(tmp_path, url="", handler=None, min_interval=0, enabled=True):
    transport = httpx.MockTransport(handler) if handler else None
    settings = Settings(db_path=str(tmp_path / "test.db"), grainfather_url=url,
                        forward_enabled=enabled, forward_min_interval=min_interval)
    return TestClient(create_app(settings, transport))


def ok_handler(request):
    return httpx.Response(200, text="OK")


def test_extract_fields_is_case_insensitive_and_tolerant():
    fields = extract_fields({"Name": "x", "rssi": "-80", "gravity": "n/a"})
    assert fields == {"device_name": "x", "rssi": -80}
    assert extract_fields([1, 2]) == {}


def test_ingest_without_forwarding(tmp_path):
    with make_client(tmp_path) as client:
        resp = client.post("/ispindel", json=PAYLOAD)
        assert resp.status_code == 200

        rows = client.get("/api/readings").json()
        assert len(rows) == 1
        row = rows[0]
        assert row["rssi"] == -71
        assert row["device_name"] == "iSpindel000"
        assert row["fwd_status"] == "disabled"
        assert json.loads(row["raw"]) == PAYLOAD

        assert client.get("/api/devices").json()[0]["count"] == 1
        assert client.get("/api/config").json()["forwarding"] is False


def test_forwards_raw_body(tmp_path):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.content
        return httpx.Response(200, text="OK")

    body = json.dumps(PAYLOAD).encode()
    with make_client(tmp_path, GF_URL, handler) as client:
        client.post("/", content=body, headers={"Content-Type": "application/json"})
        row = client.get("/api/readings").json()[0]

    assert seen == {"url": GF_URL, "body": body}
    assert row["fwd_status"] == "ok"
    assert row["fwd_http"] == 200
    assert row["fwd_response"] == "OK"


@pytest.mark.parametrize("response, expected_http", [
    (httpx.Response(429, text="Too many requests"), 429),
    (httpx.ConnectError("boom"), None),
])
def test_forward_errors_are_logged(tmp_path, response, expected_http):
    def handler(request):
        if isinstance(response, Exception):
            raise response
        return response

    with make_client(tmp_path, GF_URL, handler) as client:
        client.post("/ispindel", json=PAYLOAD)
        row = client.get("/api/readings").json()[0]

    assert row["fwd_status"] == "error"
    assert row["fwd_http"] == expected_http
    assert row["fwd_response"]


def test_non_json_payload_is_still_logged(tmp_path):
    with make_client(tmp_path) as client:
        assert client.post("/x", content=b"not json").status_code == 200
        row = client.get("/api/readings").json()[0]
    assert row["raw"] == "not json"
    assert row["rssi"] is None


def test_csv_export(tmp_path):
    with make_client(tmp_path) as client:
        client.post("/ispindel", json=PAYLOAD)
        resp = client.get("/api/readings.csv")
    assert resp.status_code == 200
    header, line = resp.text.strip().splitlines()[:2]
    assert header.startswith("id;received_at")
    assert ";-71;" in line


def test_throttle_skips_readings_within_min_interval(tmp_path):
    with make_client(tmp_path, GF_URL, ok_handler, min_interval=600) as client:
        for _ in range(3):
            client.post("/ispindel", json=PAYLOAD)
        rows = client.get("/api/readings").json()
    assert [r["fwd_status"] for r in rows] == ["ok", "skipped", "skipped"]
    assert rows[1]["fwd_response"].startswith("Drosselung")


def test_master_switch_and_settings_persist(tmp_path):
    with make_client(tmp_path, GF_URL, ok_handler) as client:
        resp = client.put("/api/settings", json={"forward_enabled": False, "forward_min_interval": 30})
        assert resp.json()["forward_enabled"] is False
        client.post("/ispindel", json=PAYLOAD)
        row = client.get("/api/readings").json()[0]
        assert row["fwd_status"] == "skipped"
        assert row["fwd_response"] == "Master-Switch aus"
        assert client.put("/api/settings", json={"forward_min_interval": -1}).status_code == 422

    # Stored settings win over the env defaults after a restart.
    with make_client(tmp_path, GF_URL, ok_handler, min_interval=900, enabled=True) as client:
        config = client.get("/api/config").json()
    assert config["forward_enabled"] is False
    assert config["forward_min_interval"] == 30


def test_mask_url():
    assert mask_url(GF_URL) == "http://community.grainfather.com/iot/abcd…ijkl/ispindel"
