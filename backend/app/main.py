import logging
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from itsdangerous import BadSignature
from starlette.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from stripe import StripeError
from starlette.middleware.sessions import SessionMiddleware

from sqlalchemy import text

from app import auth
from app.integrations import quickbooks
from app.database import engine
from app.observability import event, request_log
from app.routes import customers, payments, policies

secret = os.environ.get("SESSION_SECRET")
if not secret:
    raise RuntimeError("Set SESSION_SECRET in the root .env before starting the API")

app = FastAPI(title="Corgi Policy Administration")
app.state.hosted = bool(os.getenv("RENDER"))
if app.state.hosted and (len(secret) < 32 or not os.getenv("DATABASE_URL")):
    raise RuntimeError("Configure DATABASE_URL and a strong SESSION_SECRET on Render")
app.add_middleware(SessionMiddleware, secret_key=secret, same_site="lax",
                   max_age=8 * 3600, https_only=app.state.hosted)
app.middleware("http")(request_log)
app.include_router(auth.router)
app.include_router(customers.router)
app.include_router(policies.router)
app.include_router(policies.coverage_router)
app.include_router(policies.ledger_router)
app.include_router(payments.router)


@app.get("/integrations/quickbooks/callback", include_in_schema=False)
def quickbooks_callback(request: Request):
    query = request.query_params
    realm = query.get("realmId", "")
    if (not os.getenv("QBO_REDIRECT_URI", "").startswith("https://") or not quickbooks.configured()
            or not query.get("code") or not realm.isdecimal() or realm != os.getenv("QBO_REALM_ID")):
        raise HTTPException(400, "Invalid sandbox authorization")
    try:
        quickbooks.state_signer().unsign(query.get("state", ""), max_age=600)
    except BadSignature:
        raise HTTPException(400, "Invalid or expired authorization") from None
    quickbooks.access_token(engine, realm, code=query["code"])
    return RedirectResponse("/", status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@app.get("/healthz", include_in_schema=False)
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok"}


# Hash-based portal routes keep the existing API paths on the same origin.
frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend.is_dir():
    app.mount("/", StaticFiles(directory=frontend, html=True), name="portal")


@app.exception_handler(StripeError)
async def provider_error(request: Request, exc: StripeError):
    event("stripe.error", level=logging.ERROR, error=exc)
    return JSONResponse(status_code=502, content={"detail": "Stripe is unavailable. Retry or check the payment status."})
