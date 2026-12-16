from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from app.schemas import DemoSession, Role

# Demo identity is fixed server-side. Never accept a customer ID at login.
SUNRISE_ID = UUID("00000000-0000-4000-8000-000000000001")
router = APIRouter()


def current_role(request: Request) -> Role:
    role = request.session.get("role")
    if role not in ("broker", "policyholder"):
        raise HTTPException(401, "Choose a demo role")
    return role


def require_broker(role: Annotated[Role, Depends(current_role)]) -> None:
    if role != "broker":
        raise HTTPException(403, "Broker access required")


@router.post("/session")
def login(identity: DemoSession, request: Request) -> DemoSession:
    request.session.clear()
    request.session["role"] = identity.role
    return identity


@router.get("/session")
def session_info(role: Annotated[Role, Depends(current_role)]) -> DemoSession:
    return DemoSession(role=role)


@router.delete("/session", status_code=204)
def logout(request: Request):
    request.session.clear()
