"""Pure policy pricing. All amounts are USD cents. End dates are exclusive."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date


def _check_cents(value: int) -> None:
    if type(value) is not int or value < 0:
        raise ValueError("Expected a nonnegative integer amount in cents")


@dataclass(frozen=True)
class Premium:
    term_start: date
    term_end: date
    effective_date: date
    full_term_cents: int
    term_days: int
    covered_days: int
    amount_cents: int
    cancellation_date: date | None = None


def premium(term_start: date, term_end: date, effective_date: date,
            full_term_cents: int, *, cancellation_date: date | None = None) -> Premium:
    """Price one coverage for the term, or just its earned portion on cancellation."""
    _check_cents(full_term_cents)
    if full_term_cents == 0:
        raise ValueError("Full-term premium must be positive")
    if any(type(d) is not date for d in (term_start, term_end, effective_date)):
        raise ValueError("Expected calendar dates")
    if term_start >= term_end:
        raise ValueError("Policy end must follow its start")
    if not term_start <= effective_date < term_end:
        raise ValueError("Effective date must be within the policy term")
    if cancellation_date is not None:
        if type(cancellation_date) is not date or not term_start <= cancellation_date < term_end:
            raise ValueError("Cancellation date must be within the policy term")

    term_days = (term_end - term_start).days
    covered_days = max(0, ((cancellation_date or term_end) - effective_date).days)
    # Round once. A remainder of at least half the denominator adds one cent.
    cents, remainder = divmod(full_term_cents * covered_days, term_days)
    if 2 * remainder >= term_days:
        cents += 1
    return Premium(term_start, term_end, effective_date, full_term_cents,
                   term_days, covered_days, cents, cancellation_date)


@dataclass(frozen=True)
class Adjustment:
    previous: Premium
    revised: Premium
    adjustment_cents: int


def adjust(previous: Premium, billed_cents: int, *, new_effective_date: date | None = None,
           cancellation_date: date | None = None) -> Adjustment:
    """Use the coverage's cumulative posted premium, excluding cash movement."""
    _check_cents(billed_cents)
    if previous.cancellation_date is not None:
        raise ValueError("Cannot change a cancelled coverage")
    if billed_cents != previous.amount_cents:
        raise ValueError("Posted premium does not match the current coverage")
    if (new_effective_date is None) == (cancellation_date is None):
        raise ValueError("Supply exactly one correction or cancellation date")
    if new_effective_date == previous.effective_date:
        raise ValueError("Correction must change the effective date")

    effective = previous.effective_date if new_effective_date is None else new_effective_date
    revised = premium(previous.term_start, previous.term_end, effective,
                      previous.full_term_cents, cancellation_date=cancellation_date)
    return Adjustment(previous, revised, revised.amount_cents - billed_cents)


def settlement(net_premium_cents: int, unrefunded_payments: Mapping[str, int]) -> tuple[int, dict[str, int]]:
    """Return signed balance before refund and proposed refunds by payment ID.

    Pass confirmed payments in posting order (oldest first), each reduced by
    its confirmed refunds. Pending attempts have no effect on this calculation.
    """
    _check_cents(net_premium_cents)
    for amount in unrefunded_payments.values():
        _check_cents(amount)
    balance = net_premium_cents - sum(unrefunded_payments.values())
    remaining = max(0, -balance)
    refunds = {}
    for payment_id, available in reversed(list(unrefunded_payments.items())):
        if not remaining:
            break
        if available:
            refunds[payment_id] = min(remaining, available)
            remaining -= refunds[payment_id]
    return balance, refunds
