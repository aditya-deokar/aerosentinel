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
    assert len(alerts) == 10
    ab = next(a for a in alerts if a["rule_id"] == "abandoned_object")
    assert ab["title"] == "Unattended Black Backpack at garage"

    ack = seeded_client.post(f"/api/alerts/{ab['alert_id']}/ack", json={"acknowledged": True})
    assert ack.status_code == 200
    assert ack.json()["alert"]["acknowledged"] is True

    detail = seeded_client.get("/api/sessions/demo-24h/frames/F25")
    assert detail.status_code == 200
    assert detail.json()["frame"]["zone"] == "main_gate"


def test_inject_and_error_codes(seeded_client: TestClient):
    inj = seeded_client.post("/api/sessions/demo-24h/inject", json={"kind": "warehouse_breach"})
    assert inj.status_code == 200
    assert any(a["severity"] == "CRITICAL" for a in inj.json()["alerts"])

    assert seeded_client.get("/api/sessions/unknown-session/frames").status_code == 404
    assert seeded_client.get("/api/sessions/demo-24h/frames/NOPE").status_code == 404
    assert seeded_client.post("/api/sessions/demo-24h/ask", json={"question": "   "}).status_code == 400
    assert seeded_client.post("/api/sessions/demo-24h/inject", json={"kind": "invalid"}).status_code == 422


def test_websocket_live_handshake(seeded_client: TestClient):
    with seeded_client.websocket_connect("/ws/live") as ws:
        msg = ws.receive_json()
        assert msg["event"] == "connected"
        assert "demo-24h" in msg["data"]["sessions"]
