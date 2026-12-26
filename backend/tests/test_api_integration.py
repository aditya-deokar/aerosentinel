from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_and_seeded_sessions(seeded_client: TestClient):
    h = seeded_client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["sessions_count"] == 2

    sessions = {s["id"]: s for s in seeded_client.get("/api/sessions").json()["sessions"]}
    assert sessions["demo-24h"]["frame_count"] == 30
    assert sessions["aerial-sample-1"]["frame_count"] == 12


def test_alerts_ack_and_evidence_drawer_endpoints(seeded_client: TestClient):
    alerts = seeded_client.get("/api/sessions/demo-24h/alerts").json()["alerts"]
    # F16 (main_gate) + F17-F18 (garage) deduplicate into 1 Visit #2 alert -> 9 total
    assert len(alerts) == 9
    repeat = next(a for a in alerts if a["rule_id"] == "repeat_unknown_vehicle")
    assert repeat["evidence_frame_ids"] == ["F16", "F17", "F18"]
    ab = next(a for a in alerts if a["rule_id"] == "abandoned_object")
    assert ab["title"] == "Unattended Black Backpack at garage"

    ack = seeded_client.post(f"/api/alerts/{ab['alert_id']}/ack", json={"acknowledged": True})
    assert ack.status_code == 200
    assert ack.json()["alert"]["acknowledged"] is True

    detail = seeded_client.get("/api/sessions/demo-24h/frames/F25")
    assert detail.status_code == 200
    assert detail.json()["frame"]["zone"] == "main_gate"


def test_inject_and_error_codes(seeded_client: TestClient):
    analytics = seeded_client.get("/api/sessions/demo-24h/analytics").json()
    hours = [h["hour"] for h in analytics["events_by_hour"]]
    assert hours[0] == "06:00" and hours[-1] == "00:00"

    inj = seeded_client.post("/api/sessions/demo-24h/inject", json={"kind": "midnight_intruder"})
    assert inj.status_code == 200
    inj_alerts = inj.json()["alerts"]
    assert len(inj_alerts) == len({a["alert_id"] for a in inj_alerts})
    ah = next(a for a in inj_alerts if a["rule_id"] == "after_hours_person")
    assert len(ah["evidence_frame_ids"]) == 3

    assert seeded_client.get("/api/sessions/unknown-session/frames").status_code == 404
    assert seeded_client.get("/api/sessions/demo-24h/frames/NOPE").status_code == 404
    assert seeded_client.get("/api/sessions/demo-24h/frames?start_time=not-a-date").status_code == 400
    assert seeded_client.get("/api/sessions/demo-24h/frames?object_type=car").json()["results"] == []
    assert seeded_client.post("/api/sessions/demo-24h/ask", json={"question": "   "}).status_code == 400
    assert seeded_client.post("/api/sessions/demo-24h/inject", json={"kind": "invalid"}).status_code == 422


def test_cors_never_enables_credentials_with_wildcard(tmp_path):
    from app.config import Settings
    from app.db import Database
    from app.main import create_app

    db_file = tmp_path / "cors.db"
    database = Database(f"sqlite:///{db_file.as_posix()}")
    cfg = Settings(llm_mode="fallback", gemini_api_key="", cors_origins="", database_url=database.database_url)
    app = create_app(database=database, cfg=cfg, auto_seed=False)
    try:
        with TestClient(app) as client:
            resp = client.get("/api/health", headers={"Origin": "https://evil.example"})
            assert resp.headers.get("access-control-allow-credentials") != "true"
    finally:
        database.close()


def test_websocket_live_handshake(seeded_client: TestClient):
    with seeded_client.websocket_connect("/ws/live") as ws:
        msg = ws.receive_json()
        assert msg["event"] == "connected"
        assert "demo-24h" in msg["data"]["sessions"]
