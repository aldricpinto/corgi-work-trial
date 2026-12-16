"""Mirror committed ledger entries in order. No Stripe calls or financial writes."""
import logging
from decimal import Decimal
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.observability import event
from app.integrations import quickbooks as qbo
from app.models import Customer, LedgerEntry, Policy



def dollars(cents):
    return Decimal(cents).scaleb(-2)


def link(kind, reference, cents):
    return {"Amount": dollars(cents), "LinkedTxn": [{"TxnType": kind, "TxnId": reference}]}


def customer_ref(api, customer):
    if not customer.quickbooks_customer_id:
        # The demo customer ID is shared across installations. Scope it to this database.
        identity = uuid5(customer.id, str(int(customer.created_at.timestamp() * 1_000_000))).hex
        customer.quickbooks_customer_id = api.post(
            "Customer", "customer-" + identity,
            DisplayName=f"{customer.business_name} ({identity[:12]})",
            PrimaryEmailAddr={"Address": customer.email},
        )
    return {"value": customer.quickbooks_customer_id}


def post_entry(api, customer, policy, entry, outstanding):
    """Replay settled rows locally to reconstruct open items without another balance table."""
    if not entry.amount_cents:
        return "No posting (zero amount)"
    key = entry.id.hex
    amount = abs(entry.amount_cents)
    note = f"{policy.policy_number} · #{entry.posted_sequence} · {entry.description}"
    cash_in = entry.entry_type in ("payment", "refund_reversal")
    if cash_in:
        kind = "Payment"
    elif entry.entry_type == "refund":
        kind = "Expense"
    else:
        kind = "Invoice" if entry.amount_cents > 0 else "CreditMemo"

    saved = entry.quickbooks_reference
    ref = saved.split()[1] if saved else None
    if not saved and kind in ("Invoice", "CreditMemo"):
        service = api.first("Item", "Type = 'Service'")
        ref = api.post(kind, key, CustomerRef=customer, PrivateNote=note, Line=[{
            "Amount": dollars(amount), "Description": note, "DetailType": "SalesItemLineDetail",
            "SalesItemLineDetail": {"ItemRef": service},
        }])
    elif not saved and kind == "Expense":
        # Debit receivables against the cash return. The credit memo already reduced revenue.
        bank = api.first("Account", "AccountType = 'Bank'")
        ar = api.first("Account", "AccountType = 'Accounts Receivable'")
        ref = api.post("Purchase", key, PaymentType="Cash", AccountRef=bank, PrivateNote=note,
                       EntityRef={"type": "Customer", **customer}, Line=[{
                           "Amount": dollars(amount), "DetailType": "AccountBasedExpenseLineDetail",
                           "AccountBasedExpenseLineDetail": {"AccountRef": ar, "CustomerRef": customer},
                       }])

    # Entries of opposite signs offset oldest first, within this policy only.
    remaining = amount
    lines = []
    while remaining and outstanding and outstanding[0]["positive"] != (entry.amount_cents > 0):
        item = outstanding[0]
        used = min(remaining, item["cents"])
        lines.append(link(item["kind"], item["ref"], used))
        remaining -= used
        item["cents"] -= used
        if not item["cents"]:
            outstanding.pop(0)

    if not saved and cash_in:
        ref = api.post("Payment", key, CustomerRef=customer, PrivateNote=note,
                       TotalAmt=dollars(amount), Line=lines,
                       DepositToAccountRef=api.first("Account", "AccountType = 'Bank'"))
    reference = saved or f"{kind} {ref}"
    if lines and not cash_in and not saved:
        lines.append(link(kind, ref, amount - remaining))
        applied = api.post("Payment", key + "-apply", CustomerRef=customer,
                           PrivateNote=note, TotalAmt=0, Line=lines)
        reference += f" · Payment {applied}"
    if remaining:
        outstanding.append(dict(positive=entry.amount_cents > 0, kind=kind, ref=ref, cents=remaining))
    return reference


def sync(db: Session, policy_id: UUID | None = None, *, customer_id: UUID | None = None, retry=False) -> bool:
    """Use a separate transaction after the business commit. Serialize by customer."""
    context = {"policy_id": policy_id, "retry": retry}
    if not qbo.configured():
        event("quickbooks.unconfigured", level=logging.WARNING, **context)
        return False
    try:
        with Session(db.get_bind()) as mirror, mirror.begin():
            policy = mirror.get(Policy, policy_id) if policy_id else None
            if policy:
                customer_id = policy.customer_id
            customer = mirror.scalar(select(Customer).filter_by(id=customer_id).with_for_update(key_share=True))
            entries = []
            if policy:
                entries = mirror.scalars(select(LedgerEntry).filter_by(policy_id=policy_id)
                                         .order_by(LedgerEntry.posted_sequence)).all()
            pending = [e for e in entries if e.quickbooks_sync_status != "synced"]
            if not pending and customer.quickbooks_customer_id:
                event("quickbooks.current", **context)
                return True
            current = pending[0] if pending else None
            try:
                api = qbo.QuickBooks(db.get_bind())
                ref = customer_ref(api, customer)
                outstanding = []
                for entry in entries:
                    if entry.quickbooks_sync_status != "synced":
                        current = entry
                    entry.quickbooks_reference = post_entry(api, ref, policy, entry, outstanding)
                    entry.quickbooks_sync_status = "synced"
                event("quickbooks.synced", entries=len(pending), **context)
                return True
            except Exception as exc:
                # Preserve prior references and leave later rows pending for ordered retry.
                if current:
                    current.quickbooks_sync_status = "failed"
                event("quickbooks.failed", level=logging.ERROR, error=exc,
                      entry_id=current.id if current else None, **context)
                return False
    except Exception as exc:
        event("quickbooks.commit_failed", level=logging.ERROR, error=exc, **context)
        return False
