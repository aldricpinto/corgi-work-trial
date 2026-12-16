"""Read-only by default. --write RUN_ID creates fictional sandbox transactions."""
import argparse
import json
import os
import re
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def require(condition, message):
    if not condition:
        raise ValueError(message)


def request(url, headers, body=None, decline=False):
    req = Request(url, data=body, headers={"Accept": "application/json", **headers})
    try:
        with build_opener(NoRedirect).open(req, timeout=20) as response:
            result = json.load(response, parse_float=Decimal)
    except HTTPError as exc:
        error = json.loads(exc.read() or b"{}")
        code = error.get("error", {}).get("code")
        if decline and exc.code == 402 and code == "card_declined":
            return
        if decline and exc.code == 400:
            detail = error.get("error", {})
            message = re.sub(r"[\w-]{20,}|\S+@\S+", "[redacted]", detail.get("message", ""))
            raise ValueError(f"Decline setup rejected: {message[:350]}") from None
        fault = error.get("Fault", {}).get("Error", [{}])[0].get("code")
        raise ValueError(f"HTTP {exc.code}, provider code {code or fault or 'unknown'}") from None
    require(not decline, "expected a declined payment")
    return result


def stripe(run):
    key = os.getenv("STRIPE_SECRET_KEY", "")
    require(key.startswith("sk_test_"), "need STRIPE_SECRET_KEY starting with sk_test_")

    def call(path, step=None, data=None):
        headers = {"Authorization": f"Bearer {key}"}
        if step:
            headers["Idempotency-Key"] = f"corgi-{run}-{step}"
        result = request("https://api.stripe.com/v1/" + path, headers,
                         urlencode(data).encode() if data else None, step == "decline")
        if step not in ("decline", "refund"):
            require(result.get("livemode") is False, "expected Stripe sandbox object")
        return result

    call("balance")
    print("Stripe sandbox authenticated")
    if not run:
        return
    payment = {"currency": "usd", "amount": 500, "confirm": "true",
               "return_url": "http://localhost:8000", "payment_method": "pm_card_visa"}
    call("payment_intents", "decline", dict(payment, payment_method="pm_card_visa_chargeDeclined"))
    print("Expected card decline confirmed")
    paid = call("payment_intents", "paid", payment)
    require(paid["status"] == "succeeded" and paid["amount_received"] == 500, "payment incomplete")
    print("Paid 500 cents", paid["id"])
    refund = call("refunds", "refund", {"payment_intent": paid["id"], "amount": 200})
    require(refund["payment_intent"] == paid["id"] and refund["status"] == "succeeded"
            and refund["amount"] == 200, "refund incomplete")
    charge = call("charges/" + paid["latest_charge"])
    require(charge["id"] == refund["charge"] and charge["amount_refunded"] == 200,
            "refund does not reconcile with the sandbox charge")
    print("Refunded 200 cents", refund["id"])


def quickbooks(run):
    realm = os.getenv("QBO_REALM_ID", "")
    token = os.getenv("QBO_ACCESS_TOKEN")
    require(realm.isdecimal() and token, "need QBO_REALM_ID and QBO_ACCESS_TOKEN")
    base = f"https://sandbox-quickbooks.api.intuit.com/v3/company/{realm}/"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def get(path):
        return request(base + path, headers)

    def first_id(entity, where):
        query = f"select * from {entity} where {where} maxresults 1"
        rows = get("query?" + urlencode({"query": query}))["QueryResponse"].get(entity)
        require(rows, f"missing sandbox {entity} with {where}")
        return rows[0]["Id"]

    def post(entity, step, **fields):
        path = f"{entity.lower()}?requestid=corgi-{run}-{step}"
        row = request(base + path, headers, json.dumps(fields).encode())[entity]
        print(step, row["Id"])
        return row["Id"]

    company = get(f"companyinfo/{realm}")["CompanyInfo"]
    require(company["Country"] == "US", "expected a US sandbox")
    print("QuickBooks US sandbox authenticated")
    item = first_id("Item", "Type = 'Service' AND Active = true")
    if not run:
        return
    bank = first_id("Account", "AccountType = 'Bank' AND Active = true")
    receivable = first_id("Account", "AccountType = 'Accounts Receivable' AND Active = true")
    customer = post("Customer", "customer", DisplayName=f"Sunrise Coffee Trial {run}")
    ref = {"value": customer}
    line = {"Amount": 5, "DetailType": "SalesItemLineDetail",
            "SalesItemLineDetail": {"ItemRef": {"value": item}, "Qty": 1, "UnitPrice": 5}}
    invoice = post("Invoice", "invoice", CustomerRef=ref, Line=[line])
    post("Payment", "payment", CustomerRef=ref, TotalAmt=5,
         Line=[{"Amount": 5, "LinkedTxn": [{"TxnId": invoice, "TxnType": "Invoice"}]}])
    require(get(f"invoice/{invoice}")["Invoice"]["Balance"] == 0, "invoice still open")
    credit = post("CreditMemo", "credit", CustomerRef=ref,
                  Line=[{"Amount": 2, "DetailType": "SalesItemLineDetail",
                         "SalesItemLineDetail": {"ItemRef": {"value": item}, "Qty": 1, "UnitPrice": 2}}])
    require(get(f"creditmemo/{credit}")["CreditMemo"]["TotalAmt"] == 2, "unexpected credit")
    # Clear the credit through accounts receivable, without reducing income twice.
    expense = post("Purchase", "expense", PaymentType="Cash", AccountRef={"value": bank},
                   EntityRef={"type": "Customer", "value": customer},
                   Line=[{"Amount": 2, "DetailType": "AccountBasedExpenseLineDetail",
                          "AccountBasedExpenseLineDetail": {
                              "AccountRef": {"value": receivable}, "CustomerRef": ref}}])
    post("Payment", "apply", CustomerRef=ref, TotalAmt=0, Line=[
        {"Amount": 2, "LinkedTxn": [{"TxnId": expense, "TxnType": "Expense"}]},
        {"Amount": 2, "LinkedTxn": [{"TxnId": credit, "TxnType": "CreditMemo"}]},
    ])
    require(get(f"creditmemo/{credit}")["CreditMemo"]["RemainingCredit"] == 0, "credit still open")
    require(get(f"customer/{customer}")["Customer"]["Balance"] == 0, "customer balance nonzero")
    print("Paid invoice, applied credit and zero customer balance verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=["stripe", "quickbooks", "both"], default="both", nargs="?")
    parser.add_argument("--write", metavar="RUN_ID")
    args = parser.parse_args()
    if args.write is not None and not re.fullmatch("[a-zA-Z0-9-]{1,20}", args.write):
        parser.error("Use a short alphanumeric run ID")
    env = Path(__file__).resolve().parents[2] / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            name, _, value = line.partition("=")
            if name in {"STRIPE_SECRET_KEY", "QBO_REALM_ID", "QBO_ACCESS_TOKEN"} and value.strip():
                os.environ.setdefault(name, value.strip().strip("\"'"))
    failed = False
    for check in (stripe, quickbooks):
        if args.provider in ("both", check.__name__):
            try:
                check(args.write)
            except (URLError, OSError, KeyError, ValueError) as exc:
                print(check.__name__, str(exc) if type(exc) is ValueError else type(exc).__name__)
                failed = True
    raise SystemExit(int(failed))
