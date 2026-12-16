from datetime import date, datetime, timedelta

import pytest

from app.services.calculations import adjust, premium, settlement

START = date(2026, 1, 1)
END = date(2027, 1, 1)
JUNE_24 = date(2026, 6, 24)
JULY_1 = date(2026, 7, 1)
JULY_8 = date(2026, 7, 8)
OCT_1 = date(2026, 10, 1)


def test_sunrise_coffee_paid_endorsement_corrected_three_weeks_later():
    base = premium(START, END, START, 365_000)
    payments = {"base": 365_000}
    assert settlement(base.amount_cents, payments) == (0, {})

    equipment = premium(START, END, JULY_1, 120_000)
    assert (equipment.term_days, equipment.covered_days, equipment.amount_cents) == (365, 184, 60_493)
    billed = base.amount_cents + equipment.amount_cents
    assert settlement(billed, payments) == (60_493, {})
    payments["equipment"] = 60_493
    assert settlement(billed, payments) == (0, {})

    # Recorded July 22. Only the corrected effective date affects the price.
    change = adjust(equipment, 60_493, new_effective_date=JUNE_24)
    assert change.previous.amount_cents == 60_493
    assert change.revised.covered_days == 191
    assert change.revised.amount_cents == 62_795
    assert change.adjustment_cents == 2_302
    billed += change.adjustment_cents
    assert settlement(billed, payments) == (2_302, {})
    payments["correction"] = 2_302
    assert settlement(billed, payments) == (0, {})


def test_repeated_corrections_reverse_exactly():
    current = premium(START, END, JULY_1, 120_000)
    billed = current.amount_cents
    for day, expected in [(JUNE_24, 2_302), (JULY_8, -4_603), (JULY_1, 2_301)]:
        change = adjust(current, billed, new_effective_date=day)
        assert change.adjustment_cents == expected
        billed += change.adjustment_cents
        current = change.revised
    assert billed == 60_493


def test_later_date_offsets_debt_before_refund():
    equipment = premium(START, END, JULY_1, 120_000)
    change = adjust(equipment, 60_493, new_effective_date=JULY_8)
    assert change.adjustment_cents == -2_301
    assert settlement(change.revised.amount_cents, {"partial": 60_000}) == (-1_808, {"partial": 1_808})


@pytest.mark.parametrize("paid, balance, refunds", [
    ({"base": 365_000, "equipment": 60_493, "correction": 2_302},
     -122_247, {"correction": 2_302, "equipment": 60_493, "base": 59_452}),
    ({"base": 365_000, "equipment": 60_493}, -119_945, {"equipment": 60_493, "base": 59_452}),
    ({"partial": 300_000}, 5_548, {}),
    ({"exact": 305_548}, 0, {}),
    ({}, 305_548, {}),
])
def test_sunrise_coffee_cancellation(paid, balance, refunds):
    base = premium(START, END, START, 365_000)
    equipment = premium(START, END, JUNE_24, 120_000)
    first = adjust(base, 365_000, cancellation_date=OCT_1)
    second = adjust(equipment, 62_795, cancellation_date=OCT_1)
    assert (first.revised.covered_days, first.revised.amount_cents) == (273, 273_000)
    assert (second.revised.covered_days, second.revised.amount_cents) == (99, 32_548)
    credit = first.adjustment_cents + second.adjustment_cents
    assert credit == -122_247
    earned = 427_795 + credit
    assert settlement(earned, paid) == (balance, refunds)
    after_refunds = {key: value - refunds.get(key, 0) for key, value in paid.items()}
    assert settlement(earned, after_refunds) == (max(0, balance), {})


def test_previously_refunded_amounts_are_unavailable():
    # The newest payment was fully refunded. Only 50 cents remain on the second.
    assert settlement(900, {"first": 1_000, "second": 50, "last": 0}) == (
        -150, {"second": 50, "first": 100}
    )


@pytest.mark.parametrize("cancel", [START, JUNE_24, JULY_1])
def test_cancel_before_or_on_coverage_start(cancel):
    equipment = premium(START, END, JULY_1, 120_000)
    change = adjust(equipment, 60_493, cancellation_date=cancel)
    assert change.revised.covered_days == 0
    assert change.adjustment_cents == -60_493
    with pytest.raises(ValueError):
        adjust(change.revised, 0, new_effective_date=JULY_8)


def test_half_cent_rounds_up_once_even_above_float_precision():
    two_days = START + timedelta(days=2)
    last_day = START + timedelta(days=1)
    for cents in [1, 5, 2**53 + 1]:
        assert premium(START, two_days, last_day, cents).amount_cents == cents // 2 + 1
    # Rounding earned and unearned halves independently would over-credit by a cent.
    policy = premium(START, two_days, START, 1)
    assert adjust(policy, 1, cancellation_date=last_day).adjustment_cents == 0


def test_zero_cent_change_preserves_effective_date():
    change = adjust(premium(START, END, START, 1), 1, new_effective_date=JUNE_24)
    assert change.adjustment_cents == 0
    assert change.revised.effective_date == JUNE_24


def test_leap_year_and_last_covered_day():
    leap = premium(date(2024, 1, 1), date(2025, 1, 1), date(2024, 12, 31), 36_600)
    assert (leap.term_days, leap.covered_days, leap.amount_cents) == (366, 1, 100)


@pytest.mark.parametrize("invalid", [0, -1, True, 1.25, "100", None])
def test_reject_invalid_premium(invalid):
    with pytest.raises(ValueError):
        premium(START, END, START, invalid)


@pytest.mark.parametrize("invalid", [-1, False, 0.5])
def test_reject_invalid_settlement_and_billed_amounts(invalid):
    with pytest.raises(ValueError):
        settlement(100, {"payment": invalid})
    with pytest.raises(ValueError):
        settlement(invalid, {})
    with pytest.raises(ValueError):
        adjust(premium(START, END, START, 100), invalid, cancellation_date=OCT_1)


@pytest.mark.parametrize("invalid", [START - timedelta(days=1), END, "2026-01-01", datetime(2026, 1, 1)])
def test_reject_invalid_dates(invalid):
    equipment = premium(START, END, JULY_1, 120_000)
    with pytest.raises(ValueError):
        adjust(equipment, 60_493, new_effective_date=invalid)
    with pytest.raises(ValueError):
        adjust(equipment, 60_493, cancellation_date=invalid)


@pytest.mark.parametrize("end", [START, START - timedelta(days=1)])
def test_reject_empty_or_reversed_term(end):
    with pytest.raises(ValueError):
        premium(START, end, START, 100)


def test_reject_unchanged_ambiguous_or_stale_adjustments():
    equipment = premium(START, END, JULY_1, 120_000)
    with pytest.raises(ValueError):
        adjust(equipment, 60_493, new_effective_date=JULY_1)
    with pytest.raises(ValueError):
        adjust(equipment, 60_493, new_effective_date=JUNE_24, cancellation_date=OCT_1)
    with pytest.raises(ValueError):
        adjust(equipment, 60_492, new_effective_date=JUNE_24)
