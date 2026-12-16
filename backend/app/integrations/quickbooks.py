"""One US sandbox. Keep OAuth grants and provider responses server-side."""
import base64
import hashlib
import hmac
import logging
import os
import time
import secrets
from urllib.parse import urlencode

from itsdangerous import TimestampSigner
from decimal import Decimal

import requests
import simplejson as json
from cryptography.fernet import Fernet
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.observability import event
from app.models import QuickBooksToken

TOKEN_URL = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
API = "https://sandbox-quickbooks.api.intuit.com/v3/company/"


class SyncError(Exception):
    """Never attach provider bodies or credentials to this exception."""


def configured():
    return all(os.getenv(name) for name in (
        "QBO_REALM_ID", "QBO_CLIENT_ID", "QBO_CLIENT_SECRET")) and bool(
            os.getenv("QBO_REFRESH_TOKEN") or os.getenv("QBO_REDIRECT_URI"))


def state_signer():
    # Only the operator with the development secret can initiate a connection.
    scope = "qbo-connect:" + os.environ["QBO_REALM_ID"] + ":" + os.environ["QBO_REDIRECT_URI"]
    return TimestampSigner(os.environ["QBO_CLIENT_SECRET"], salt=scope)


def authorization_url():
    return "https://appcenter.intuit.com/connect/oauth2?" + urlencode({
        "client_id": os.environ["QBO_CLIENT_ID"], "scope": "com.intuit.quickbooks.accounting",
        "redirect_uri": os.environ["QBO_REDIRECT_URI"], "response_type": "code",
        "state": state_signer().sign(secrets.token_urlsafe(24)).decode(),
    })


def access_token(engine, realm, rejected=None, *, code=None):
    # Commit a rotated grant even if a subsequent accounting request fails.
    secret = os.environ["SESSION_SECRET"].encode()
    key = hmac.digest(secret, ("qbo-grant:" + realm).encode(), "sha256")
    cipher = Fernet(base64.urlsafe_b64encode(key))
    initial = os.getenv("QBO_REFRESH_TOKEN", "")
    fingerprint = hashlib.sha256(initial.encode()).hexdigest()
    with Session(engine) as db, db.begin():
        db.execute(text("SELECT pg_advisory_xact_lock(720178)"))
        row = db.scalar(select(QuickBooksToken).filter_by(realm=realm))
        grant = json.loads(cipher.decrypt(row.encrypted_grant)) if row else {}
        if grant.get("bootstrap") != fingerprint:
            grant = {"refresh_token": initial, "bootstrap": fingerprint}
        if code:
            payload = {"grant_type": "authorization_code", "code": code,
                       "redirect_uri": os.environ["QBO_REDIRECT_URI"]}
            action = "connect"
        else:
            if grant.get("expires", 0) > time.time() + 60 and grant["access_token"] != rejected:
                return grant["access_token"]
            if not grant["refresh_token"]:
                raise SyncError("Authorize the sandbox first")
            payload = {"grant_type": "refresh_token", "refresh_token": grant["refresh_token"]}
            action = "refresh"
        event(f"quickbooks.{action}_started")
        response = requests.post(
            TOKEN_URL, auth=(os.environ["QBO_CLIENT_ID"], os.environ["QBO_CLIENT_SECRET"]),
            data=payload,
            headers={"Accept": "application/json"}, timeout=10, allow_redirects=False,
        )
        if response.status_code != 200:
            event(f"quickbooks.{action}_failed", level=logging.WARNING, status=response.status_code)
            raise SyncError("OAuth renewal failed")
        data = response.json()
        grant.update(access_token=data["access_token"], refresh_token=data["refresh_token"],
                     expires=int(time.time()) + int(data["expires_in"]))
        if row is None:
            row = QuickBooksToken(realm=realm)
            db.add(row)
        row.encrypted_grant = cipher.encrypt(json.dumps(grant).encode())
    event(f"quickbooks.{action}_succeeded")
    return grant["access_token"]


class QuickBooks:
    def __init__(self, engine):
        self.realm = os.environ["QBO_REALM_ID"]
        if not self.realm.isdecimal():
            raise SyncError("Invalid sandbox realm")
        self.engine = engine
        self.token = access_token(engine, self.realm)
        self.accounts = {}

    def request(self, path, *, fields=None, **params):
        for attempt in range(2):
            result = requests.request(
                "GET" if fields is None else "POST", API + self.realm + "/" + path,
                headers={"Authorization": "Bearer " + self.token, "Accept": "application/json",
                         "Content-Type": "application/json"},
                params=params, data=json.dumps(fields, use_decimal=True).encode() if fields else None,
                timeout=10, allow_redirects=False,
            )
            if result.status_code == 401 and not attempt:
                self.token = access_token(self.engine, self.realm, rejected=self.token)
                continue
            if result.status_code != 200:
                raise SyncError(f"Accounting request failed ({result.status_code})")
            return json.loads(result.content, use_decimal=True)

    def first(self, entity, where):
        if where not in self.accounts:
            query = f"select * from {entity} where {where} AND Active = true maxresults 1"
            rows = self.request("query", query=query)["QueryResponse"].get(entity)
            if not rows:
                raise SyncError("Missing sandbox account or service")
            self.accounts[where] = {"value": rows[0]["Id"]}
        return self.accounts[where]

    def post(self, entity, key, **fields):
        row = self.request(entity.lower(), requestid=key, fields=fields)[entity]
        if entity != "Customer":
            expected = fields["TotalAmt"] if "TotalAmt" in fields else fields["Line"][0]["Amount"]
            if (Decimal(row["TotalAmt"]) != expected or row.get("CurrencyRef", {}).get("value") != "USD"
                    or row.get("CustomerRef", row.get("EntityRef", {}))["value"] !=
                    fields.get("CustomerRef", fields.get("EntityRef"))["value"]):
                raise SyncError("Accounting amount or customer mismatch")
            if entity == "Payment" and fields["Line"] and row.get("UnappliedAmt"):
                raise SyncError("Unapplied QuickBooks payment")
        return row["Id"]
