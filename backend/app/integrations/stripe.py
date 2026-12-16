"""Stripe-hosted Checkout. No card data passes through this server."""
import os

import stripe
from fastapi import HTTPException


def signing_secret() -> str:
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
    if not secret.startswith("whsec_"):
        raise HTTPException(503, "Stripe webhook verification is not configured.")
    return secret


def test_key() -> str:
    key = os.getenv("STRIPE_SECRET_KEY", "")
    if not key.startswith("sk_test_"):
        raise HTTPException(503, "Stripe sandbox is not configured.")
    return key


def client():
    return stripe.StripeClient(test_key(), http_client=stripe.RequestsClient(timeout=12)).v1.checkout.sessions


def create_session(operation, policy_number: str) -> dict:
    origin = (os.getenv("APP_URL") or os.getenv("RENDER_EXTERNAL_URL") or "http://127.0.0.1:8000").rstrip("/")
    if os.getenv("RENDER") and not origin.startswith("https://"):
        raise HTTPException(503, "Configure an HTTPS Checkout return address.")
    metadata = {"operation_id": str(operation.id), "policy_id": str(operation.policy_id)}
    target = f"attempt={operation.id}#/policies/{operation.policy_id}"
    return client().create({
        "mode": "payment",
        "success_url": f"{origin}/?checkout=return&{target}",
        "cancel_url": f"{origin}/?checkout=cancel&{target}",
        "metadata": metadata,
        "payment_intent_data": {"metadata": metadata},
        "line_items": [{"quantity": 1, "price_data": {
            "currency": "usd", "unit_amount": operation.amount_cents,
            "product_data": {"name": f"Insurance premium · {policy_number}"},
        }}],
    }, options={"idempotency_key": operation.idempotency_key}).to_dict()


def retrieve_session(session_id: str) -> dict:
    return client().retrieve(session_id, {"expand": ["payment_intent"]}).to_dict()


def expire_session(session_id: str) -> dict:
    return client().expire(session_id).to_dict()


def verified_event(payload: bytes, signature: str) -> dict:
    try:
        return stripe.Webhook.construct_event(payload, signature, signing_secret()).to_dict()
    except (ValueError, stripe.SignatureVerificationError) as exc:
        raise HTTPException(400, "Invalid Stripe webhook") from exc


def refund_api():
    return stripe.StripeClient(test_key(), http_client=stripe.RequestsClient(timeout=12)).v1.refunds


def request_refund(op) -> dict:
    return refund_api().create({
        "payment_intent": op.stripe_payment_intent_id, "amount": op.amount_cents,
        "metadata": {"operation_id": str(op.id), "policy_id": str(op.policy_id)},
        "expand": ["charge"],
    }, options={"idempotency_key": op.idempotency_key}).to_dict()


def retrieve_refund(refund_id: str) -> dict:
    return refund_api().retrieve(refund_id, {"expand": ["charge"]}).to_dict()
