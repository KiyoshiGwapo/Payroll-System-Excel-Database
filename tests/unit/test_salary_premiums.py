from decimal import Decimal

from payroll.domain.models import Attendance, Employee, SalaryRule
from payroll.domain.money import D
from payroll.domain.salary_calc import premium_pay, time_deductions


def make_rule(**over):
    base = dict(
        rule_id="R1", working_days_per_month=D("26"), hours_per_day=D("8"),
        semi_monthly_allocation="HALF", absence_method="DAILY_RATE",
        late_method="PER_MINUTE", undertime_method="PER_MINUTE",
        ot_mult=D("1.25"), nd_mult=D("0.10"), rest_day_mult=D("1.30"),
        regular_holiday_mult=D("2.00"), special_holiday_mult=D("1.30"),
    )
    base.update(over)
    return SalaryRule(**base)


def monthly_emp(salary="26000"):
    return Employee("E1", "MONTHLY", "SEMI_MONTHLY", None, D(salary), "R1")


def daily_emp(rate="760"):
    return Employee("E2", "DAILY", "SEMI_MONTHLY", D(rate), None, "R1")


def test_premium_pay_monthly_each_key():
    # hourly = 26000 / 26 / 8 = 125
    att = Attendance(ot_hours=D("2"), nd_hours=D("3"), holiday_hours=D("8"), rest_day_hours=D("8"))
    out = premium_pay(monthly_emp(), make_rule(), att)
    assert out["ot_pay"] == D("312.50")        # 125 x 2 x 1.25
    assert out["nd_pay"] == D("37.50")         # 125 x 3 x 0.10
    assert out["holiday_pay"] == D("2000.00")  # 125 x 8 x 2.00
    assert out["rest_day_pay"] == D("1300.00")  # 125 x 8 x 1.30


def test_premium_pay_daily_each_key():
    # hourly = 760 / 8 = 95
    att = Attendance(ot_hours=D("2.5"), nd_hours=D("3.5"), holiday_hours=D("6"), rest_day_hours=D("4.5"))
    out = premium_pay(daily_emp(), make_rule(), att)
    assert out["ot_pay"] == D("296.88")        # 95 x 2.5 x 1.25 = 296.875 -> 296.88
    assert out["nd_pay"] == D("33.25")         # 95 x 3.5 x 0.10
    assert out["holiday_pay"] == D("1140.00")  # 95 x 6 x 2.00
    assert out["rest_day_pay"] == D("555.75")  # 95 x 4.5 x 1.30 = 427.5 x 1.3


def test_time_deductions_monthly_each_key():
    # hourly 125; daily equivalent 26000 / 26 = 1000
    att = Attendance(late_minutes=D("45"), undertime_minutes=D("30"),
                     absences=D("1.5"), unpaid_leave_days=D("1"))
    out = time_deductions(monthly_emp(), make_rule(), att)
    assert out["late_deduction"] == D("93.75")        # 125 x 45 / 60
    assert out["undertime_deduction"] == D("62.50")   # 125 x 30 / 60
    assert out["absence_deduction"] == D("2500.00")   # 1000 x (1.5 + 1)


def test_time_deductions_daily_each_key():
    # hourly = 95
    att = Attendance(late_minutes=D("37"), undertime_minutes=D("20"),
                     absences=D("2"), unpaid_leave_days=D("1"))
    out = time_deductions(daily_emp(), make_rule(), att)
    assert out["late_deduction"] == D("58.58")        # 95 x 37 / 60 = 58.5833
    assert out["undertime_deduction"] == D("31.67")   # 95 x 20 / 60 = 31.6667
    assert out["absence_deduction"] == D("0.00")      # daily staff simply earn nothing


def test_rounding_only_at_the_end_for_non_terminating_hourly():
    # hourly = 20000 / 21.75 / 8 = 114.942528735...
    rule = make_rule(working_days_per_month=D("21.75"))
    emp = monthly_emp("20000")
    out = premium_pay(emp, rule, Attendance(ot_hours=D("7")))
    # 114.942528735 x 7 x 1.25 = 1005.7471... -> 1005.75 (rounding hourly first gives 1005.73)
    assert out["ot_pay"] == D("1005.75")
    ded = time_deductions(emp, rule, Attendance(absences=D("2")))
    # 20000 / 21.75 x 2 = 1839.0804... -> 1839.08
    assert ded["absence_deduction"] == D("1839.08")


def test_zero_attendance_gives_zero_premiums():
    for emp in (daily_emp(), monthly_emp()):
        p = premium_pay(emp, make_rule(), Attendance())
        t = time_deductions(emp, make_rule(), Attendance())
        for value in (*p.values(), *t.values()):
            assert value == D("0.00")
            assert str(value) == "0.00"


def test_late_method_none_gives_zero():
    rule = make_rule(late_method="NONE")
    out = time_deductions(monthly_emp(), rule, Attendance(late_minutes=D("45")))
    assert out["late_deduction"] == D("0.00")


def test_undertime_method_none_gives_zero():
    rule = make_rule(undertime_method="NONE")
    out = time_deductions(monthly_emp(), rule, Attendance(undertime_minutes=D("30")))
    assert out["undertime_deduction"] == D("0.00")


def test_absence_method_none_gives_zero_for_monthly():
    rule = make_rule(absence_method="NONE")
    out = time_deductions(monthly_emp(), rule, Attendance(absences=D("2"), unpaid_leave_days=D("1")))
    assert out["absence_deduction"] == D("0.00")


def test_returned_dicts_have_exactly_the_specified_keys():
    att = Attendance()
    assert set(premium_pay(monthly_emp(), make_rule(), att)) == {
        "ot_pay", "nd_pay", "holiday_pay", "rest_day_pay"}
    assert set(time_deductions(monthly_emp(), make_rule(), att)) == {
        "late_deduction", "undertime_deduction", "absence_deduction"}


def test_values_are_decimals_quantized_to_two_places():
    att = Attendance(ot_hours=D("2.5"), late_minutes=D("37"))
    for value in (*premium_pay(daily_emp(), make_rule(), att).values(),
                  *time_deductions(daily_emp(), make_rule(), att).values()):
        assert isinstance(value, Decimal)
        assert value == value.quantize(D("0.01"))


# ---- Task 3.5: special holiday hours ----
def test_premium_pay_regular_and_special_holiday_distinct_multipliers():
    # hourly = 26000 / 26 / 8 = 125
    # regular: 125 x 8 x 2.00 = 2000.00 ; special: 125 x 4 x 1.30 = 650.00 ; total 2650.00
    att = Attendance(holiday_hours=D("8"), special_holiday_hours=D("4"))
    out = premium_pay(monthly_emp(), make_rule(), att)
    assert out["holiday_pay"] == D("2650.00")


def test_premium_pay_special_holiday_only():
    # hourly 125; 125 x 8 x 1.30 = 1300.00
    out = premium_pay(monthly_emp(), make_rule(), Attendance(special_holiday_hours=D("8")))
    assert out["holiday_pay"] == D("1300.00")


def test_premium_pay_zero_special_reproduces_old_value():
    # hourly 125; 125 x 8 x 2.00 = 2000.00, same as before the field existed
    out = premium_pay(monthly_emp(), make_rule(),
                      Attendance(holiday_hours=D("8"), special_holiday_hours=D("0")))
    assert out["holiday_pay"] == D("2000.00")


def test_holiday_pay_rounded_once_across_both_terms():
    # hourly = 20000 / 21.75 / 8 = 114.94252873563...
    # x (1 x 2.00 + 1 x 1.30) = x 3.30 = 379.3103448... -> 379.31
    # (rounding each term first: 229.89 + 149.43 = 379.32, which is wrong)
    rule = make_rule(working_days_per_month=D("21.75"))
    att = Attendance(holiday_hours=D("1"), special_holiday_hours=D("1"))
    out = premium_pay(monthly_emp("20000"), rule, att)
    assert out["holiday_pay"] == D("379.31")
