from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services import accounting
from app.auth import require_broker
from app.database import get_session
from app.models import Customer
from app.schemas import CustomerCreate, CustomerView

router = APIRouter(prefix="/customers", dependencies=[Depends(require_broker)])


@router.post("", status_code=201)
def create_customer(data: CustomerCreate, db: Session = Depends(get_session)) -> CustomerView:
    with db.begin():
        customer = Customer(**data.model_dump())
        db.add(customer)
        db.flush()
        result = CustomerView.model_validate(customer)
    accounting.sync(db, customer_id=result.id)
    return result


class BrokerCustomer(CustomerView):
    quickbooks_customer_id: str | None


@router.get("", response_model=list[BrokerCustomer])
def list_customers(db: Session = Depends(get_session)):
    return db.scalars(select(Customer).order_by(Customer.business_name)).all()


@router.post("/{customer_id}/sync")
def retry_customer(customer_id: UUID, db: Session = Depends(get_session)):
    with db.begin():
        if not db.get(Customer, customer_id):
            raise HTTPException(404, "Customer not found")
    if not accounting.sync(db, customer_id=customer_id, retry=True):
        raise HTTPException(503, "Customer sync failed. Check the QuickBooks connection and retry.")
    return {"status": "synced"}
