import json
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.forwarder import mask_url
from app.gravity import (abv, compile_formula, fit_polynomial, format_polynomial, hampel, plato_to_sg,
                         rolling_median, sg_to_plato, temp_correct)
from app.main import create_app, extract_fields

PAYLOAD = {
    "name": "iSpindel000", "ID": 1234567, "token": "", "angle": 45.1, "temperature": 20.0,
    "temp_units": "C", "battery": 3.9, "gravity": 1.042, "interval": 900, "RSSI": -71,
}
GF_URL = "http://community.grainfather.com/iot/abcd-efgh-ijkl/ispindel"


def make_client(tmp_path, url="", handler=None, min_interval=0, enabled=True, formula="", unit="SG"):
    transport = httpx.MockTransport(handler) if handler else None
    settings = Settings(db_path=str(tmp_path / "test.db"), grainfather_url=url,
                        forward_enabled=enabled, forward_min_interval=min_interval,
                        gravity_formula=formula, grainfather_unit=unit)
    return TestClient(create_app(settings, transport))


def ok_handler(request):
    return httpx.Response(200, text="OK")


def test_dashboard_is_revalidated_by_the_browser(tmp_path):
    response = make_client(tmp_path).get("/")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"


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


def capture_handler(seen):
    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, text="OK")
    return handler


def test_forwards_sg_with_name_suffix(tmp_path):
    seen = {}
    with make_client(tmp_path, GF_URL, capture_handler(seen)) as client:
        client.post("/", content=json.dumps(PAYLOAD), headers={"Content-Type": "application/json"})
        row = client.get("/api/readings").json()[0]

    assert seen["url"] == GF_URL
    assert seen["body"] == {**PAYLOAD, "name": "iSpindel000,SG"}
    assert json.loads(row["fwd_payload"]) == seen["body"]
    assert row["gravity"] == row["gravity_corr"] == 1.042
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


FORMULA = "0.959105+0.00160272*tilt+0.0000017256799*tilt^2"


def expected_sg(tilt):
    return 0.959105 + 0.00160272 * tilt + 0.0000017256799 * tilt ** 2


def test_compile_formula():
    assert compile_formula(FORMULA)(45.1) == pytest.approx(expected_sg(45.1))
    assert compile_formula("1 + 0.001*tilt - 0.0001*(temp-20)")(10, 30) == pytest.approx(1.009)
    assert compile_formula("1\u22120.001*tilt")(10) == pytest.approx(0.99)   # typographic minus
    assert sg_to_plato(1.040) == pytest.approx(9.99, abs=0.02)
    for bad in ["", "tilt +", "__import__('os')", "tilt.real", "x*2", "abs(tilt)", "1/(tilt-45)", "9**9**9"]:
        with pytest.raises(ValueError):
            compile_formula(bad)
    with pytest.raises(ValueError):
        compile_formula("tilt*temp")(10, None)


def test_own_formula_and_plato(tmp_path):
    seen = {}
    with make_client(tmp_path, GF_URL, capture_handler(seen), formula=FORMULA, unit="P") as client:
        client.post("/ispindel", json={**PAYLOAD, "name": "iSpindel000,SG"})
        row = client.get("/api/readings").json()[0]
    sg = expected_sg(PAYLOAD["angle"])
    assert row["gravity"] == 1.042
    assert row["gravity_corr"] == pytest.approx(sg)
    assert seen["body"]["gravity"] == round(sg_to_plato(sg), 2)
    assert seen["body"]["name"] == "iSpindel000"


def test_gravity_settings_validate_and_persist(tmp_path):
    seen = {}
    with make_client(tmp_path, GF_URL, capture_handler(seen)) as client:
        bad = client.put("/api/settings", json={"gravity_formula": "tilt*", "forward_min_interval": 5})
        assert bad.status_code == 422 and "Formel" in bad.json()["detail"]
        assert client.get("/api/config").json()["forward_min_interval"] == 0   # nothing applied
        assert client.put("/api/settings", json={"grainfather_unit": "X"}).status_code == 422

        # formula mode needs a formula
        assert client.put("/api/settings", json={"gravity_mode": "formula"}).status_code == 422

        # a stored formula alone does not change the source ...
        resp = client.put("/api/settings", json={"gravity_formula": FORMULA})
        assert resp.json()["gravity_formula"] == FORMULA and resp.json()["gravity_mode"] == "device"
        client.post("/ispindel", json=PAYLOAD)
        assert seen["body"]["gravity"] == PAYLOAD["gravity"]

        # ... switching the mode does
        client.put("/api/settings", json={"gravity_mode": "formula"})
        client.post("/ispindel", json=PAYLOAD)
        assert seen["body"]["gravity"] == round(expected_sg(PAYLOAD["angle"]), 4)

        preview = client.post("/api/gravity/preview", json={"formula": FORMULA, "angle": 45.1}).json()
        assert preview["sg"] == pytest.approx(expected_sg(45.1))
        assert client.post("/api/gravity/preview", json={"formula": "foo", "angle": 1}).status_code == 422

    with make_client(tmp_path, GF_URL, ok_handler) as client:
        config = client.get("/api/config").json()
    assert config["gravity_formula"] == FORMULA and config["gravity_mode"] == "formula"

    # switching back to the iSpindel value keeps the formula
    with make_client(tmp_path, GF_URL, capture_handler(seen)) as client:
        assert client.put("/api/settings", json={"gravity_mode": "device"}).json()["gravity_formula"] == FORMULA
        client.post("/ispindel", json=PAYLOAD)
    assert seen["body"]["gravity"] == PAYLOAD["gravity"]


def test_formula_without_angle_falls_back_to_device_gravity(tmp_path):
    with make_client(tmp_path, formula=FORMULA) as client:
        client.post("/ispindel", json={k: v for k, v in PAYLOAD.items() if k != "angle"})
        row = client.get("/api/readings").json()[0]
    assert row["gravity_corr"] == 1.042


def test_migrates_old_database(tmp_path):
    path = tmp_path / "test.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE readings (id INTEGER PRIMARY KEY AUTOINCREMENT, received_at REAL NOT NULL, "
                 "remote_addr TEXT, path TEXT, raw TEXT NOT NULL, device_name TEXT, device_id TEXT, angle REAL, "
                 "temperature REAL, temp_units TEXT, battery REAL, gravity REAL, interval INTEGER, rssi INTEGER, "
                 "fwd_status TEXT NOT NULL, fwd_http INTEGER, fwd_ms INTEGER, fwd_response TEXT, fwd_at REAL)")
    conn.commit()
    conn.close()
    with make_client(tmp_path) as client:
        client.post("/ispindel", json=PAYLOAD)
        assert client.get("/api/readings").json()[0]["gravity_corr"] == 1.042


def post_at(client, ts, **extra):
    """Post a reading and backdate it, so time-window selections can be tested."""
    rid = client.post("/ispindel", json={**PAYLOAD, **extra}).json()["id"]
    conn = sqlite3.connect(client.app_db_path)
    conn.execute("UPDATE readings SET received_at = ? WHERE id = ?", (ts, rid))
    conn.commit()
    conn.close()
    return rid


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path) as c:
        c.app_db_path = tmp_path / "test.db"
        yield c


def ids(client, **params):
    return [r["id"] for r in client.get("/api/readings", params={"hours": 0, **params}).json()]


def test_assign_archive_and_restore(client):
    a, b, c = (post_at(client, ts) for ts in (1000, 2000, 3000))

    assert client.post("/api/selection/count", json={"since": 1500}).json()["count"] == 2
    resp = client.post("/api/selection/assign",
                       json={"until": 2500, "new_batch_name": "IPA #1", "archive": True}).json()
    batch = resp["batches"][0]
    assert resp["moved"] == 2
    assert batch["name"] == "IPA #1" and batch["archived"] and batch["count"] == 2
    assert batch["first"] == 1000 and batch["last"] == 2000

    assert ids(client) == [c]                       # archived brew is hidden by default
    assert ids(client, view="all") == [a, b, c]
    assert ids(client, view=batch["id"]) == [a, b]

    client.patch(f"/api/batches/{batch['id']}", json={"archived": False})
    assert ids(client) == [a, b, c]

    # removing the brew keeps its readings, unassigned
    assert client.delete(f"/api/batches/{batch['id']}").json()["affected"] == 2
    assert ids(client) == [a, b, c]
    assert client.get("/api/batches").json()["batches"] == []


def test_current_batch_gets_new_readings(client):
    batch_id = client.post("/api/batches", json={"name": "Weizen", "current": True}).json()["batch_id"]
    rid = post_at(client, 5000)
    assert ids(client, view=batch_id) == [rid]

    # archiving the running brew stops the assignment
    state = client.patch(f"/api/batches/{batch_id}", json={"archived": True}).json()
    assert state["current_batch_id"] is None
    other = post_at(client, 6000)
    assert ids(client) == [other]


def test_delete_selection_and_batch_with_readings(client):
    a, b = post_at(client, 1000), post_at(client, 2000, name="other")
    assert client.post("/api/selection/delete", json={"device": "other"}).json()["deleted"] == 1
    assert ids(client) == [a]

    batch_id = client.post("/api/selection/assign", json={"new_batch_name": "x"}).json()["batch_id"]
    assert client.delete(f"/api/batches/{batch_id}", params={"with_readings": True}).json()["affected"] == 1
    assert ids(client, view="all") == []


def test_selection_errors(client):
    assert client.post("/api/selection/assign", json={"archive": True}).status_code == 422
    assert client.post("/api/selection/assign", json={"batch_id": 99}).status_code == 404
    assert client.get("/api/readings", params={"view": "nope"}).status_code == 422
    assert client.patch("/api/batches/99", json={"archived": True}).status_code == 404


def test_fit_polynomial_recovers_known_curve():
    coefficients = [0.959105, 0.00160272, 0.0000017256799]
    points = [(t, sum(c * t ** i for i, c in enumerate(coefficients))) for t in (25, 35, 45, 55, 65)]
    assert fit_polynomial(points, 2) == pytest.approx(coefficients, rel=1e-6)
    formula = format_polynomial(fit_polynomial(points, 2))
    assert compile_formula(formula)(40) == pytest.approx(expected_sg(40), abs=1e-6)
    assert format_polynomial([1.0, -0.5]) == "1-0.5*tilt"
    assert format_polynomial([0.959105, 0.00160272, 3.1704436e-06]) == "0.959105+0.00160272*tilt+0.0000031704436*tilt^2"
    with pytest.raises(ValueError):
        fit_polynomial(points[:2], 2)
    with pytest.raises(ValueError):
        fit_polynomial([(30, 1.0), (30, 1.01), (30, 1.02)], 2)
    assert plato_to_sg(sg_to_plato(1.048)) == pytest.approx(1.048, abs=1e-4)


def test_calibration_api(client):
    points = [{"tilt": 25.0, "value": 1.0, "unit": "SG", "note": "Wasser"},
              {"tilt": 45.0, "value": 10.0, "unit": "P"},
              {"tilt": 60.0, "value": 1.060}]
    assert client.get("/api/gravity/calibration").json() == {"points": []}
    saved = client.put("/api/gravity/calibration", json={"points": points}).json()["points"]
    assert saved[2] == {"tilt": 60.0, "value": 1.06, "unit": "SG", "note": ""}
    assert client.get("/api/gravity/calibration").json()["points"] == saved

    fit = client.post("/api/gravity/fit", json={"points": points, "degree": 2}).json()
    assert fit["rmse"] < 1e-6                         # 3 points, degree 2: exact
    assert fit["residuals"][1]["sg"] == pytest.approx(plato_to_sg(10.0))
    assert compile_formula(fit["formula"])(25) == pytest.approx(1.0, abs=1e-5)

    linear = client.post("/api/gravity/fit", json={"points": points, "degree": 1}).json()
    assert linear["rmse"] > 0
    assert client.post("/api/gravity/fit", json={"points": points[:1], "degree": 1}).status_code == 422


def test_calibration_point_temperature_corrects_display_only(client):
    # Water read as 1.000 at 28 °C: the formula is fitted to the reading, the 20 °C value is added for display
    points = [{"tilt": 25.0, "value": 1.0, "temp": 28.0}, {"tilt": 45.0, "value": 1.040}, {"tilt": 60.0, "value": 1.080}]
    saved = client.put("/api/gravity/calibration", json={"points": points}).json()["points"]
    assert saved[0]["temp"] == 28.0 and "temp" not in saved[1]

    fit = client.post("/api/gravity/fit", json={"points": points, "degree": 2}).json()
    first = fit["residuals"][0]
    assert compile_formula(fit["formula"])(25.0) == pytest.approx(1.0, abs=1e-5)
    assert first["sg20"] == pytest.approx(temp_correct(1.0, 28.0)) and first["sg20"] > 1.0
    assert first["fit20"] == pytest.approx(temp_correct(first["fit"], 28.0))
    assert fit["residuals"][1]["sg20"] == fit["residuals"][1]["sg"]            # no temperature: unchanged
    assert client.put("/api/gravity/calibration", json={"points": [{**points[0], "temp": 150}]}).status_code == 422


def test_recalculate_selection_uses_current_formula(tmp_path):
    with make_client(tmp_path, formula=FORMULA) as client:
        client.app_db_path = tmp_path / "test.db"
        a, b = post_at(client, 1000, angle=40.0), post_at(client, 2000, angle=50.0)
        c = post_at(client, 3000)
        client.post("/ispindel", json={"name": "iSpindel000", "gravity": 1.01})     # no angle: stays as it is
        client.post("/api/readings/flags", json={"items": [{"id": c, "flag": "corrected", "gravity": 1.020}]})

        # a different formula takes effect only for new readings until the old ones are recalculated
        new_formula = "1+0.001*tilt"
        client.put("/api/settings", json={"gravity_formula": new_formula})
        by_id = lambda: {r["id"]: r for r in client.get("/api/readings", params={"hours": 0}).json()}   # noqa: E731
        assert by_id()[a]["gravity_corr"] == pytest.approx(expected_sg(40.0))

        assert client.post("/api/selection/recalculate", json={"until": 2500, "expected_count": 1}).status_code == 409
        resp = client.post("/api/selection/recalculate", json={"until": 2500, "expected_count": 2}).json()
        assert resp["recalculated"] == 2 and resp["skipped"] == 0
        assert by_id()[a]["gravity_corr"] == pytest.approx(1.04) and by_id()[b]["gravity_corr"] == pytest.approx(1.05)
        assert by_id()[c]["gravity_corr"] == pytest.approx(expected_sg(PAYLOAD["angle"]))   # outside the selection

        resp = client.post("/api/selection/recalculate", json={}).json()
        assert resp["recalculated"] == 3 and resp["skipped"] == 1
        rows = by_id()
        assert rows[c]["gravity_corr"] == pytest.approx(1 + 0.001 * PAYLOAD["angle"])
        assert rows[c]["gravity_corrected"] == 1.020 and rows[c]["flag"] == "corrected"     # manual correction stays


def test_temperature_compensation_is_applied_once_and_switchable(tmp_path):
    seen = {}
    warm = {**PAYLOAD, "temperature": 27.0}
    with make_client(tmp_path, GF_URL, capture_handler(seen), formula=FORMULA) as client:
        assert client.get("/api/config").json()["temp_compensation"] is True
        client.post("/ispindel", json=warm)
        row = client.get("/api/readings").json()[0]
        # stored, shown and sent: formula value @20 °C; the iSpindel's own value stays raw
        assert row["gravity_corr"] == pytest.approx(temp_correct(expected_sg(45.1), 27.0))
        assert row["gravity_corr"] > expected_sg(45.1) and row["gravity"] == 1.042
        assert seen["body"]["gravity"] == round(row["gravity_corr"], 4)

        preview = client.post("/api/gravity/preview", json={"formula": FORMULA, "angle": 45.1, "temperature": 27.0}).json()
        assert preview["sg"] == pytest.approx(row["gravity_corr"]) and preview["raw_sg"] == pytest.approx(expected_sg(45.1))

        # device mode is compensated the same way
        client.put("/api/settings", json={"gravity_mode": "device"})
        client.post("/ispindel", json=warm)
        assert client.get("/api/readings").json()[1]["gravity_corr"] == pytest.approx(temp_correct(1.042, 27.0))

        # switched off: new readings stay raw, existing ones follow after a recalculation
        assert client.put("/api/settings", json={"temp_compensation": False}).json()["temp_compensation"] is False
        client.post("/ispindel", json=warm)
        assert client.get("/api/readings").json()[2]["gravity_corr"] == 1.042
        client.post("/api/selection/recalculate", json={})
        assert [r["gravity_corr"] for r in client.get("/api/readings").json()] == [1.042] * 3

    with make_client(tmp_path) as client:                                    # persisted
        assert client.get("/api/config").json()["temp_compensation"] is False


def test_old_readings_are_compensated_once(tmp_path):
    path = tmp_path / "test.db"
    with make_client(tmp_path) as client:
        client.post("/ispindel", json={**PAYLOAD, "temperature": 27.0})
    conn = sqlite3.connect(path)
    conn.execute("DELETE FROM settings WHERE key = 'temp_comp_migrated'")        # as before the compensation existed
    conn.execute("UPDATE readings SET gravity_corr = 1.042")
    conn.commit()
    conn.close()
    expected = temp_correct(1.042, 27.0)
    for _ in range(2):                                                         # the second start must not correct again
        with make_client(tmp_path) as client:
            assert client.get("/api/readings").json()[0]["gravity_corr"] == pytest.approx(expected)


def test_send_now_ignores_throttle_and_uses_current_formula(tmp_path):
    seen = {}
    with make_client(tmp_path, GF_URL, capture_handler(seen), min_interval=3600) as client:
        client.post("/ispindel", json=PAYLOAD)                        # forwarded, starts throttle
        client.post("/ispindel", json={**PAYLOAD, "angle": 50.0})     # skipped
        assert [r["fwd_status"] for r in client.get("/api/readings").json()] == ["ok", "skipped"]

        client.put("/api/settings", json={"gravity_formula": FORMULA, "gravity_mode": "formula"})
        row = client.post("/api/forward/now", json={}).json()
        assert row["fwd_status"] == "ok" and row["angle"] == 50.0
        assert seen["body"]["gravity"] == round(expected_sg(50.0), 4)
        assert row["gravity_corr"] == pytest.approx(expected_sg(50.0))
        assert client.post("/api/forward/now", json={"device": "unknown"}).status_code == 404


def test_send_now_without_url(client):
    client.post("/ispindel", json=PAYLOAD)
    assert client.post("/api/forward/now", json={}).status_code == 409


def test_unnamed_device_filter(client):
    named = client.post("/ispindel", json=PAYLOAD).json()["id"]
    unnamed = client.post("/ispindel", content=b"not json").json()["id"]
    assert [d["name"] for d in client.get("/api/devices").json()] == [None, "iSpindel000"]

    assert ids(client, device="__none__") == [unnamed]
    assert ids(client, device="iSpindel000") == [named]
    assert ids(client) == [named, unnamed]                  # no filter = all devices
    assert client.post("/api/selection/count", json={"device": "__none__"}).json()["count"] == 1

    with make_client(client.app_db_path.parent, GF_URL, ok_handler) as gf:
        assert gf.post("/api/forward/now", json={"device": "__none__"}).status_code == 422   # not iSpindel JSON
        assert gf.post("/api/forward/now", json={"device": "iSpindel000"}).json()["id"] == named

    assert client.post("/api/selection/delete", json={"device": "__none__"}).json()["deleted"] == 1
    assert ids(client) == [named]


def test_devices_report_latest_known_values(client):
    post_at(client, 1000, RSSI=-60)
    post_at(client, 2000, name="other")
    client.post("/ispindel", json={"name": "iSpindel000", "angle": 30})       # partial payload, newest
    devices = {d["name"]: d for d in client.get("/api/devices").json()}
    latest = devices["iSpindel000"]["latest"]
    assert devices["iSpindel000"]["count"] == 2
    assert latest["angle"]["value"] == 30 and latest["angle"]["at"] == devices["iSpindel000"]["last_seen"]
    assert latest["rssi"] == {"value": -60, "at": 1000}                       # last known, not blanked
    assert latest["interval"]["value"] == 900
    assert latest["temperature"]["unit"] == "C"
    assert devices["other"]["latest"]["rssi"]["at"] == 2000


def test_config_reports_last_forward(tmp_path):
    with make_client(tmp_path, GF_URL, ok_handler, min_interval=3600) as client:
        assert client.get("/api/config").json()["last_forward"] is None
        first = client.post("/ispindel", json=PAYLOAD).json()["id"]
        client.post("/ispindel", json=PAYLOAD)                                # skipped by the throttle
        last = client.get("/api/config").json()["last_forward"]
    assert last["id"] == first and last["fwd_status"] == "ok" and last["fwd_http"] == 200


def test_delete_selection_checks_expected_count(client):
    a, b = post_at(client, 1000), post_at(client, 2000)
    resp = client.post("/api/selection/delete", json={"until": 2500, "expected_count": 1})
    assert resp.status_code == 409 and "2" in resp.json()["detail"]
    assert ids(client) == [a, b]                                              # nothing deleted
    assert client.post("/api/selection/delete", json={"until": 2500, "expected_count": 2}).json()["deleted"] == 2


@pytest.mark.parametrize("point, ok", [
    ({"tilt": 25, "value": 0, "unit": "P"}, True),        # water in °Plato
    ({"tilt": 25, "value": 40, "unit": "P"}, True),
    ({"tilt": 25, "value": 0.95}, True),
    ({"tilt": 25, "value": 1.2}, True),
    ({"tilt": 25, "value": 1050}, False),                  # SG typed without the decimal point
    ({"tilt": 25, "value": 0.5}, False),
    ({"tilt": 25, "value": -1, "unit": "P"}, False),
    ({"tilt": 25, "value": 41, "unit": "P"}, False),
])
def test_calibration_value_ranges(client, point, ok):
    resp = client.put("/api/gravity/calibration", json={"points": [point]})
    assert resp.status_code == (200 if ok else 422)
    if not ok:
        assert "Referenzwert" in resp.json()["detail"][0]["msg"]


def test_unknown_api_post_is_rejected_and_limit_validated(client):
    assert client.post("/api/foo", json=PAYLOAD).status_code == 404
    assert client.get("/api/readings").json() == []
    assert client.post("/api-ispindel", json=PAYLOAD).status_code == 200      # only the api/ prefix is reserved
    for limit in (0, -1, 100001):
        assert client.get("/api/readings", params={"limit": limit}).status_code == 422
    assert len(client.get("/api/readings", params={"limit": 1}).json()) == 1


def test_broker_resyncs_slow_clients():
    from app.main import Broker
    broker = Broker()
    queue = broker.subscribe()
    for i in range(101):
        broker.publish("reading", {"id": i})
    assert queue.qsize() == 1 and queue.get_nowait().startswith("event: resync")


def test_nameless_posts_are_not_assigned_or_forwarded(tmp_path):
    with make_client(tmp_path, GF_URL, ok_handler, min_interval=3600) as client:
        batch_id = client.post("/api/batches", json={"name": "IPA", "current": True}).json()["batch_id"]
        client.post("/ispindel", content=b"not json")
        client.post("/ispindel", json={"angle": 30, "RSSI": -70})           # JSON without a name
        named = client.post("/ispindel", json=PAYLOAD).json()["id"]
        rows = client.get("/api/readings", params={"view": "all"}).json()
        batch = client.get("/api/batches").json()["batches"][0]

    assert [r["batch_id"] for r in rows] == [None, None, batch_id]
    assert [r["fwd_status"] for r in rows] == ["skipped", "skipped", "ok"]   # throttle untouched by the junk
    assert rows[0]["fwd_response"].startswith("Kein iSpindel-Datensatz")
    assert rows[2]["id"] == named
    assert batch["count"] == 1


def test_temp_correct():
    assert temp_correct(1.050, 20.0) == pytest.approx(1.050)                     # reference temperature
    assert temp_correct(1.050, None) == 1.050                                    # no temperature: unchanged
    assert temp_correct(1.050, 30.0) == pytest.approx(1.0526, abs=1e-4)         # warm wort reads low
    assert temp_correct(1.050, 10.0) == pytest.approx(1.0485, abs=1e-4)
    assert temp_correct(1.050, 86.0, "F") == pytest.approx(temp_correct(1.050, 30.0))
    assert temp_correct(1.050, 30.0, None) == temp_correct(1.050, 30.0, "C")     # missing units = °C


def test_rolling_median_and_abv():
    assert rolling_median([1, 2, 3, 4]) == []
    assert rolling_median([1, 9, 2, 3, 4, 5]) == [3, 4]                          # the spike 9 is ignored
    assert abv(1.050, 1.010) == pytest.approx(5.33, abs=0.02)
    assert abv(1.050, 1.055) == 0                                                # clamped


def test_batches_report_gravity_and_abv(client):
    batch_id = client.post("/api/batches", json={"name": "IPA", "current": True}).json()["batch_id"]
    for ts in range(4):
        post_at(client, 1000 + ts, gravity=1.050, temperature=20.0)
    batch = client.get("/api/batches").json()["batches"][0]
    assert batch["og"] == pytest.approx(1.050) and batch["og_preliminary"]         # still inside the first 2 h
    assert batch["sg"] is None and batch["abv"] is None                           # fewer than 5 readings
    gravities = [1.050, 1.090, 1.048, 1.030, 1.020, 1.012, 1.010, 1.010, 1.010]  # 1.090: spike
    for i, g in enumerate(gravities):
        post_at(client, 9000 + i * 900, gravity=g, temperature=20.0)
    post_at(client, 20000, angle=30, temperature=None)                           # no gravity: ignored
    batch = client.get("/api/batches").json()["batches"][0]
    assert batch["id"] == batch_id and batch["og_mode"] == "auto" and not batch["og_preliminary"]
    assert batch["og"] == pytest.approx(1.050) and batch["sg"] == pytest.approx(1.010)
    assert batch["abv"] == pytest.approx(abv(1.050, 1.010))


def test_auto_original_gravity_ignores_a_later_rise(client):
    client.post("/api/batches", json={"name": "IPA", "current": True})
    for i, g in enumerate([1.049, 1.050, 1.050, 1.051, 1.050, 1.050, 1.050, 1.051, 1.050]):   # first 2 h
        post_at(client, 1000 + i * 900, gravity=g, temperature=20.0)
    for i in range(10):                                                          # krausen lifts the iSpindel
        post_at(client, 10000 + i * 900, gravity=1.053, temperature=20.0)
    batch = client.get("/api/batches").json()["batches"][0]
    assert batch["og"] == pytest.approx(1.050) and batch["og_auto"] == pytest.approx(1.050)
    assert batch["sg"] == pytest.approx(1.053) and batch["abv"] == 0


def test_manual_original_gravity(client):
    batch_id = client.post("/api/batches", json={"name": "IPA", "current": True}).json()["batch_id"]
    url = f"/api/batches/{batch_id}"
    for i in range(10):
        post_at(client, 1000 + i * 900, gravity=1.050 - i * 0.002, temperature=20.0)
    assert client.patch(url, json={"og_mode": "manual"}).status_code == 422     # no value yet
    assert client.patch(url, json={"og_mode": "manual", "og": 1.3}).status_code == 422
    resp = client.patch(url, json={"og_mode": "manual", "og": 41, "og_unit": "P"})
    assert resp.status_code == 422 and "Stammwürze 41 °P liegt außerhalb" in resp.text
    batch = client.patch(url, json={"og_mode": "manual", "og": 13.0, "og_unit": "P"}).json()["batches"][0]
    assert batch["og_mode"] == "manual" and batch["og"] == pytest.approx(plato_to_sg(13.0))
    assert batch["og_manual"] == pytest.approx(plato_to_sg(13.0))
    assert batch["abv"] == pytest.approx(abv(plato_to_sg(13.0), batch["sg"]))
    batch = client.patch(url, json={"og_mode": "auto"}).json()["batches"][0]   # the manual value is kept
    assert batch["og"] == pytest.approx(batch["og_auto"]) and batch["og_manual"] == pytest.approx(plato_to_sg(13.0))
    assert client.patch(url, json={"og_mode": "manual"}).json()["batches"][0]["og"] == pytest.approx(plato_to_sg(13.0))


def test_delete_single_reading_updates_original_gravity(client):
    client.post("/api/batches", json={"name": "IPA", "current": True})
    bad = post_at(client, 1000, gravity=1.080, temperature=20.0)                 # faulty first reading
    post_at(client, 1900, gravity=1.050, temperature=20.0)
    for i in range(8):
        post_at(client, 9500 + i * 900, gravity=1.040, temperature=20.0)
    assert client.get("/api/batches").json()["batches"][0]["og"] == pytest.approx(1.065)   # median of 1.080, 1.050
    resp = client.delete(f"/api/readings/{bad}").json()
    assert resp["deleted"] == 1
    batch = resp["batches"][0]
    # The first-2-h window now starts at the next reading: 1.050 (1.040 from 9500 on is outside it).
    assert batch["og"] == pytest.approx(1.050) and batch["count"] == 9
    assert bad not in ids(client)
    assert client.delete(f"/api/readings/{bad}").status_code == 404


def test_batches_table_migration(tmp_path):
    conn = sqlite3.connect(tmp_path / "test.db")
    conn.execute("CREATE TABLE batches (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                 "created_at REAL NOT NULL, archived INTEGER NOT NULL DEFAULT 0)")
    conn.execute("INSERT INTO batches (name, created_at) VALUES ('alt', 1)")
    conn.commit()
    conn.close()
    with make_client(tmp_path) as client:
        batch = client.get("/api/batches").json()["batches"][0]
        assert batch["og_mode"] == "auto" and batch["og"] is None
        client.patch(f"/api/batches/{batch['id']}", json={"og_mode": "manual", "og": 1.048})
        assert client.get("/api/batches").json()["batches"][0]["og"] == pytest.approx(1.048)


def test_batch_gravity_is_temperature_corrected(client):
    client.post("/api/batches", json={"name": "IPA", "current": True})
    for i in range(5):
        post_at(client, 1000 + i, gravity=1.050, temperature=86.0, temp_units="F")
    batch = client.get("/api/batches").json()["batches"][0]
    assert batch["og"] == pytest.approx(temp_correct(1.050, 30.0))


def test_display_unit_is_independent_of_grainfather_unit(tmp_path):
    with make_client(tmp_path, unit="P") as client:
        config = client.get("/api/config").json()
        assert config["display_unit"] == "SG" and config["grainfather_unit"] == "P"
        assert client.put("/api/settings", json={"display_unit": "X"}).status_code == 422
        resp = client.put("/api/settings", json={"display_unit": "P"}).json()
        assert resp["display_unit"] == "P" and resp["grainfather_unit"] == "P"
        client.put("/api/settings", json={"grainfather_unit": "SG"})
    with make_client(tmp_path, unit="P") as client:                              # persisted
        config = client.get("/api/config").json()
        assert config["display_unit"] == "P" and config["grainfather_unit"] == "SG"


def test_throttle_after_restart_counts_manual_send(tmp_path):
    with make_client(tmp_path, GF_URL, ok_handler, min_interval=3600) as client:
        client.app_db_path = tmp_path / "test.db"
        rid = post_at(client, 1000)   # an old reading, sent manually now
        assert client.post("/api/forward/now", json={}).json()["id"] == rid
    with make_client(tmp_path, GF_URL, ok_handler, min_interval=3600) as client:
        client.post("/ispindel", json=PAYLOAD)
        assert client.get("/api/readings", params={"hours": 0}).json()[-1]["fwd_status"] == "skipped"


def test_blank_brew_names_are_rejected(client):
    post_at(client, 1000)
    assert client.post("/api/batches", json={"name": "   "}).status_code == 422
    batch_id = client.post("/api/batches", json={"name": "IPA"}).json()["batch_id"]
    assert client.patch(f"/api/batches/{batch_id}", json={"name": " "}).status_code == 422
    client.post("/api/selection/assign", json={"batch_id": batch_id})
    # A blank new name must not fall through to "remove the assignment".
    assert client.post("/api/selection/assign", json={"new_batch_name": "  "}).status_code == 422
    assert client.get("/api/readings", params={"hours": 0}).json()[0]["batch_id"] == batch_id


def noisy(n, base=1.050, seed=1):
    import random
    rnd = random.Random(seed)
    return [base - i * 0.0002 + rnd.gauss(0, 0.0003) for i in range(n)]


def test_hampel_finds_a_spike_but_not_noise():
    values = noisy(60)
    assert hampel(values) == []
    values[20] += 0.010
    found = hampel(values)
    assert [i for i, _ in found] == [20]
    assert found[0][1] == pytest.approx(1.050 - 20 * 0.0002, abs=0.001)
    assert hampel([1.050] * 10) == []                                         # flat: MAD 0, minimum threshold


def brew_with_spike(client, spike_at=3):
    """A current brew with 30 noisy readings (15 min apart) and one spike; returns (ids, batch_id)."""
    batch_id = client.post("/api/batches", json={"name": "IPA", "current": True}).json()["batch_id"]
    values = noisy(30)
    values[spike_at] += 0.012
    return [post_at(client, 1000 + i * 900, gravity=g, temperature=20.0) for i, g in enumerate(values)], batch_id


def test_outlier_endpoint_and_flags(client):
    rids, batch_id = brew_with_spike(client)
    og_with_spike = client.get("/api/batches").json()["batches"][0]["og"]
    found = client.post("/api/outliers", json={"view": str(batch_id)}).json()
    assert found["checked"] == 30 and [c["id"] for c in found["candidates"]] == [rids[3]]
    cand = found["candidates"][0]
    assert cand["deviation"] == pytest.approx(0.012, abs=0.002)
    assert cand["expected"] == pytest.approx(cand["value"] - cand["deviation"])

    # ignored: left out of OG and detection, the original value stays stored
    resp = client.post("/api/readings/flags", json={"items": [{"id": rids[3], "flag": "ignored"}]}).json()
    assert resp["changed"] == 1
    og = resp["batches"][0]["og"]
    assert og < og_with_spike
    assert client.post("/api/outliers", json={"view": str(batch_id)}).json() == {"checked": 29, "candidates": []}
    row = next(r for r in client.get("/api/readings", params={"hours": 0}).json() if r["id"] == rids[3])
    assert row["flag"] == "ignored" and row["gravity_corr"] == pytest.approx(1.050 - 3 * 0.0002 + 0.012, abs=0.002)

    # corrected: the corrected value counts
    item = {"id": rids[3], "flag": "corrected", "gravity": 1.0485}
    assert client.post("/api/readings/flags", json={"items": [{**item, "gravity": 1.5}]}).status_code == 422
    assert client.post("/api/readings/flags", json={"items": [{"id": rids[3], "flag": "corrected"}]}).status_code == 422
    batch = client.post("/api/readings/flags", json={"items": [item]}).json()["batches"][0]
    assert batch["og"] != og_with_spike
    row = next(r for r in client.get("/api/readings", params={"hours": 0}).json() if r["id"] == rids[3])
    assert row["flag"] == "corrected" and row["gravity_corrected"] == pytest.approx(1.0485)
    csv_text = client.get("/api/readings.csv").text
    assert "flag;gravity_corrected" in csv_text.splitlines()[0] and "corrected;1.0485" in csv_text

    # unflag: back to the original value
    batch = client.post("/api/readings/flags", json={"items": [{"id": rids[3], "flag": None}]}).json()["batches"][0]
    assert batch["og"] == pytest.approx(og_with_spike)
    assert client.post("/api/readings/flags", json={"items": [{"id": 99999, "flag": None}]}).status_code == 404


def test_delete_readings_by_id(client):
    rids, _ = brew_with_spike(client)
    assert client.post("/api/readings/delete", json={"ids": [rids[3], rids[4], 99999]}).json()["deleted"] == 2
    assert client.get("/api/batches").json()["batches"][0]["count"] == 28
