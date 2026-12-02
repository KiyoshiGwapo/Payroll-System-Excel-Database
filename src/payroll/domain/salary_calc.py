"""Salary calculations. Rates are unrounded Decimals; callers round results with money()."""
import calendar
from decimal import Decimal

from payroll.domain.models import Attendance, Employee, SalaryRule
from payroll.domain.money import D, money
from payroll.domain.period_calc import Period


def daily_equivalent(emp: Employee, rule: SalaryRule) -> Decimal:
    """Daily rate for DAILY employees; monthly_salary / working_days_per_month for MONTHLY."""
    if emp.salary_type == "DAILY":
        return emp.daily_rate
    return emp.monthly_salary / rule.working_days_per_month


def hourly_rate(emp: Employee, rule: SalaryRule) -> Decimal:
    """Daily equivalent / hours_per_day (unrounded)."""
    return daily_equivalent(emp, rule) / rule.hours_per_day


def daily_basic(emp: Employee, att: Attendance) -> Decimal:
    """Basic pay of a DAILY employee: daily_rate x (regular + paid leave days)."""
    if emp.salary_type != "DAILY":
        raise ValueError(f"daily_basic for {emp.employee_id}: employee is not DAILY-paid")
    return money(emp.daily_rate * (att.regular_days + att.paid_leave_days))


def monthly_basic(emp: Employee, rule: SalaryRule, period: Period, att: Attendance) -> Decimal:
    """Full allocated pay of a MONTHLY employee for the period.

    Prorated only for hire/separation (calendar days). Absences and unpaid leave are
    NOT subtracted here; they come through time_deductions. `att` keeps the signature uniform.
    """
    if emp.salary_type != "MONTHLY":
        raise ValueError(f"monthly_basic for {emp.employee_id}: employee is not MONTHLY-paid")
    if period.schedule != emp.schedule:
        raise ValueError(
            f"monthly_basic for {emp.employee_id}: period schedule does not match employee schedule"
        )
    salary = emp.monthly_salary
    if period.schedule == "MONTHLY":
        allocated = salary
    elif rule.semi_monthly_allocation == "HALF":
        allocated = salary / 2
    else:  # DAYS_BASED
        month_days = calendar.monthrange(period.start.year, period.start.month)[1]
        cutoff_days = (period.end - period.start).days + 1
        allocated = salary * cutoff_days / month_days

    period_days = (period.end - period.start).days + 1
    first = max(period.start, emp.date_hired) if emp.date_hired else period.start
    last = min(period.end, emp.date_separated) if emp.date_separated else period.end
    active_days = max((last - first).days + 1, 0)
    return money(allocated * D(active_days) / D(period_days))


def premium_pay(emp: Employee, rule: SalaryRule, att: Attendance) -> dict[str, Decimal]:
    """OT, night differential, holiday and rest-day pay (hourly x hours x multiplier).

    holiday_hours are regular-holiday hours, special_holiday_hours special-holiday hours.
    nd_mult is the ADDITIONAL fraction (0.10 = +10%). Each value is rounded once, at the end.
    """
    hourly = hourly_rate(emp, rule)
    return {
        "ot_pay": money(hourly * att.ot_hours * rule.ot_mult),
        "nd_pay": money(hourly * att.nd_hours * rule.nd_mult),
        "holiday_pay": money(
            hourly * (att.holiday_hours * rule.regular_holiday_mult
                      + att.special_holiday_hours * rule.special_holiday_mult)
        ),
        "rest_day_pay": money(hourly * att.rest_day_hours * rule.rest_day_mult),
    }


def time_deductions(emp: Employee, rule: SalaryRule, att: Attendance) -> dict[str, Decimal]:
    """Late, undertime and absence deductions. DAILY employees never get an absence deduction."""
    hourly = hourly_rate(emp, rule)
    late = D(0)
    if rule.late_method == "PER_MINUTE":
        late = hourly * att.late_minutes / 60
    undertime = D(0)
    if rule.undertime_method == "PER_MINUTE":
        undertime = hourly * att.undertime_minutes / 60
    absence = D(0)
    if emp.salary_type == "MONTHLY" and rule.absence_method == "DAILY_RATE":
        absence = daily_equivalent(emp, rule) * (att.absences + att.unpaid_leave_days)
    return {
        "late_deduction": money(late),
        "undertime_deduction": money(undertime),
        "absence_deduction": money(absence),
    }
