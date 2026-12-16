import json
import logging
from uuid import uuid4

from sqlalchemy.orm import Session

from app.observability import logger
from tests.test_api import application, login
from seed import seed, seed_debrief


def test_seed_is_repeatable_and_unpaid(client, database):
    for _ in range(2):
        with Session(database) as session, session.begin():
            seed(session)
            seed_debrief(session)
    login(client, "policyholder")
    policies = client.get("/policies").json()
    assert {p["policy_number"] for p in policies} == {"DEBRIEF-001", "POL-001"}
    for p in policies:
        assert p["balance_cents"] == 365000 and p["net_paid_cents"] == 0
        assert not client.get("/policies/" + p["id"] + "/payments").json()


def test_correlation_and_sanitized_logging(client, monkeypatch, caplog):
    monkeypatch.setattr(logger, "propagate", True)
    caplog.set_level(logging.INFO, logger="corgi")
    login(client)
    response = client.post("/policies?secret=PRIVATE_QUERY",
                           headers={"Idempotency-Key": str(uuid4()), "Authorization": "PRIVATE_HEADER"},
                           json=application() | {"coverage_name": "PRIVATE_BODY"})
    assert response.status_code == 201
    req_id = response.headers["x-request-id"]
    invalid = client.post("/webhooks/stripe", content="PRIVATE_WEBHOOK")
    assert invalid.status_code == 400
    assert invalid.headers["x-request-id"] != req_id
    logs = [json.loads(r.message) for r in caplog.records if r.name == "corgi"]
    related = [r for r in logs if r["request_id"] == req_id]
    assert "policy.issued" in [r["event"] for r in related]
    assert related[-1]["status"] == 201 and related[-1]["duration_ms"] >= 0
    assert related[-1]["path"] == "/policies"
    assert logs[-1]["level"] == "WARNING"
    assert "PRIVATE_" not in json.dumps(logs)


def test_hosted_error_omits_details_and_logs_frames(client, database, monkeypatch, caplog):
    from app import main

    monkeypatch.setattr(main, "engine", database)
    assert client.get("/healthz").json() == {"status": "ok"}
    monkeypatch.setattr(logger, "propagate", True)

    def broken():
        raise RuntimeError("PRIVATE_EXCEPTION")

    monkeypatch.setattr(database, "connect", broken)
    result = client.get("/healthz?access_token=PRIVATE_QUERY")
    assert result.status_code == 500
    assert "PRIVATE_" not in result.text + caplog.text
    assert "broken" in caplog.text and "RuntimeError" in caplog.text


def test_sandbox_callback_requires_signed_state_and_correct_realm(client, database, monkeypatch, caplog):
    from types import SimpleNamespace
    from urllib.parse import parse_qs, urlparse
    from app import main
    from app.integrations import quickbooks as qbo

    monkeypatch.setattr(main, "engine", database)
    monkeypatch.setattr(logger, "propagate", True)
    monkeypatch.setenv("QBO_REDIRECT_URI", "https://demo.example/integrations/quickbooks/callback")
    monkeypatch.setenv("QBO_REALM_ID", "123")
    monkeypatch.setenv("QBO_CLIENT_ID", "fixture")
    monkeypatch.setenv("QBO_CLIENT_SECRET", "PRIVATE_SECRET")
    calls = []

    def exchange(url, **kwargs):
        calls.append(kwargs["data"]["grant_type"])
        return SimpleNamespace(status_code=200, json=lambda: dict(
            access_token="PRIVATE_ACCESS", refresh_token="PRIVATE_REFRESH", expires_in=3600))

    monkeypatch.setattr(qbo.requests, "post", exchange)
    callback = "/integrations/quickbooks/callback"
    args = {"code": "PRIVATE_CODE", "state": "invalid", "realmId": "123"}
    assert client.get(callback, params=args).status_code == 400
    args["state"] = parse_qs(urlparse(qbo.authorization_url()).query)["state"][0]
    assert client.get(callback, params=args | {"realmId": "456"}).status_code == 400
    assert not calls
    result = client.get(callback, params=args, follow_redirects=False)
    assert result.status_code == 303 and result.headers["location"] == "/"
    assert qbo.QuickBooks(database).token == "PRIVATE_ACCESS"
    assert calls == ["authorization_code"]
    assert "PRIVATE_" not in "".join(r.message for r in caplog.records if r.name == "corgi")
