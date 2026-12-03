"""Required evidence months. Simplification (solicitor to verify): the required period is
the six full calendar months before the month of the application. Category B is trimmed to
the full calendar months since the employment start date shown on the employer letter."""
from __future__ import annotations

import calendar
from datetime import date

from fmdesk.models import Case, Payslip


def add_months(y: int, m: int, delta: int) -> tuple[int, int]:
    idx = y * 12 + (m - 1) + delta
    return idx // 12, idx % 12 + 1


def window_months(app: date) -> list[tuple[int, int]]:
    return [add_months(app.year, app.month, -(6 - i)) for i in range(6)]


def first_full_month(start: date) -> tuple[int, int]:
    return (start.year, start.month) if start.day == 1 else add_months(start.year, start.month, 1)


def required_months(case: Case) -> list[tuple[int, int]] | None:
    """None when it cannot be determined (Category B without a start date)."""
    base = window_months(case.application_date)
    if case.category == "A":
        return base
    if case.employer_letter is None:
        return None
    first = first_full_month(case.employer_letter.employment_start)
    return [m for m in base if m >= first]


def full_months_with_employer(case: Case) -> int | None:
    if case.employer_letter is None:
        return None
    y, m = first_full_month(case.employer_letter.employment_start)
    app = case.application_date
    return max(0, (app.year * 12 + app.month) - (y * 12 + m))


def payslip_month(p: Payslip) -> tuple[int, int]:
    return p.pay_period_start.year, p.pay_period_start.month


def label(ym: tuple[int, int]) -> str:
    return f"{ym[1]:02d}/{ym[0]}"


def missing_months(case: Case) -> list[tuple[int, int]] | None:
    req = required_months(case)
    if req is None:
        return None
    have = {payslip_month(p) for p in case.payslips}
    return [m for m in req if m not in have]


def month_bounds(ym: tuple[int, int]) -> tuple[date, date]:
    return date(ym[0], ym[1], 1), date(ym[0], ym[1], calendar.monthrange(*ym)[1])
