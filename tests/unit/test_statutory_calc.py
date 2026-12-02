"""SSS, PhilHealth, Pag-IBIG monthly contributions (Task 4.2). All figures are fake."""
from datetime import date
from decimal import Decimal

import pytest
from support.statutory_rows import pagibig_rows, philhealth_rows, sss_rows

from payroll.domain.models import Employee, SalaryRule
from payroll.domain.money import D
from payroll.domain.statutory_calc import (
    Contribution,
    contribution_base,
    pagibig_monthly,
    philhealth_monthly,
    sss_monthly,
)
from payroll.domain.tables import load_pagibig, load_philhealth, load_sss

ON = date(2025, 6, 30)
SSS = load_sss(sss_rows())
PH = load_philhealth(philhealth_rows())
PI = load_pagibig(pagibig_rows())


def s(c: Contribution) -> tuple[str, str, str]:
    return str(c.ee), str(c.er), str(c.ec)


# ---- SSS ---------------------------------------------------------------------

def test_sss_msc_rounding_and_shares():
    # 20,000 -> MSC 20,000: ee 5% = 1,000.00; er 10% = 2,000.00; ec 30 (MSC >= 15,000)
    assert s(sss_monthly(D("20000"), SSS, ON)) == ("1000.00", "2000.00", "30.00")


def test_sss_base_inside_bracket():
    # 20,300 sits between 20,250 (MSC 20,500 starts) and 20,750 -> MSC 20,500
    # ee 20,500 x 0.05 = 1,025.00; er 20,500 x 0.10 = 2,050.00; ec 30.00
    assert s(sss_monthly(D("20300"), SSS, ON)) == ("1025.00", "2050.00", "30.00")


def test_sss_below_minimum_uses_5000_msc():
    # 3,000 < first bracket: MSC 5,000: ee 250.00; er 500.00; ec 10.00
    assert s(sss_monthly(D("3000"), SSS, ON)) == ("250.00", "500.00", "10.00")


def test_sss_above_cap_uses_35000_msc():
    # 80,000 > cap: MSC 35,000: ee 1,750.00; er 3,500.00; ec 30.00
    assert s(sss_monthly(D("80000"), SSS, ON)) == ("1750.00", "3500.00", "30.00")


def test_sss_ec_flips_at_15000_msc():
    # 14,749.99 -> MSC 14,500: ee 725.00; er 1,450.00; ec 10.00
    assert s(sss_monthly(D("14749.99"), SSS, ON)) == ("725.00", "1450.00", "10.00")
    # 14,750 -> MSC 15,000: ee 750.00; er 1,500.00; ec 30.00
    assert s(sss_monthly(D("14750"), SSS, ON)) == ("750.00", "1500.00", "30.00")


def test_sss_negative_base_raises():
    with pytest.raises(ValueError) as e:
        sss_monthly(D("-1"), SSS, ON)
    assert "-1" not in str(e.value)


# ---- PhilHealth --------------------------------------------------------------

def test_philhealth_floor_and_ceiling():
    # 8,000 -> floor 10,000 x 0.05 = 500.00 -> 250.00 / 250.00
    assert s(philhealth_monthly(D("8000"), PH, ON)) == ("250.00", "250.00", "0.00")
    # 150,000 -> ceiling 100,000 x 0.05 = 5,000.00 -> 2,500.00 / 2,500.00
    c = philhealth_monthly(D("150000"), PH, ON)
    assert s(c) == ("2500.00", "2500.00", "0.00")
    assert c.ee + c.er == D("5000.00")


def test_philhealth_split_even():
    # 10,000 x 0.05 = 500.00 -> 250.00 / 250.00
    c = philhealth_monthly(D("10000"), PH, ON)
    assert s(c) == ("250.00", "250.00", "0.00")
    assert c.ee + c.er == D("500.00")


def test_philhealth_non_round_base():
    # 25,432.50 x 0.05 = 1,271.625 -> premium 1,271.63
    # ee 1,271.63 x 0.5 = 635.815 -> 635.82; er = 1,271.63 - 635.82 = 635.81
    c = philhealth_monthly(D("25432.50"), PH, ON)
    assert s(c) == ("635.82", "635.81", "0.00")
    assert c.ee + c.er == D("1271.63")


def test_philhealth_odd_centavo_er_is_remainder():
    row = {**philhealth_rows()[0], "rate": D("0.0333")}
    t = load_philhealth([row])
    # 10,001 x 0.0333 = 333.0333 -> premium 333.03
    # ee 333.03 x 0.5 = 166.515 -> 166.52 (half up); er = 333.03 - 166.52 = 166.51
    c = philhealth_monthly(D("10001"), t, ON)
    assert s(c) == ("166.52", "166.51", "0.00")
    assert c.ee + c.er == D("333.03")


def test_philhealth_negative_base_raises():
    with pytest.raises(ValueError) as e:
        philhealth_monthly(D("-5"), PH, ON)
    assert "-5" not in str(e.value)


# ---- Pag-IBIG ----------------------------------------------------------------

def test_pagibig_cap_200():
    # min(50,000, 10,000) x 0.02 = 200.00 each
    assert s(pagibig_monthly(D("50000"), PI, ON, None)) == ("200.00", "200.00", "0.00")


def test_pagibig_under_cap():
    # 7,500 x 0.02 = 150.00 each
    assert s(pagibig_monthly(D("7500"), PI, ON, None)) == ("150.00", "150.00", "0.00")


def test_pagibig_non_round_base():
    # 7,333.33 x 0.02 = 146.6666 -> 146.67 each
    assert s(pagibig_monthly(D("7333.33"), PI, ON, None)) == ("146.67", "146.67", "0.00")


def test_pagibig_custom_ee_above_minimum():
    # custom 500 > 200 -> ee 500.00; er unchanged 200.00
    assert s(pagibig_monthly(D("50000"), PI, ON, D("500"))) == ("500.00", "200.00", "0.00")


def test_pagibig_custom_ee_is_rounded():
    # custom 333.335 > 200 -> money() half up = 333.34
    assert pagibig_monthly(D("50000"), PI, ON, D("333.335")).ee == D("333.34")


def test_pagibig_custom_below_minimum_ignored():
    # custom 100 < 200 -> ee stays 200.00
    assert s(pagibig_monthly(D("50000"), PI, ON, D("100"))) == ("200.00", "200.00", "0.00")


def test_pagibig_custom_equal_to_minimum():
    assert s(pagibig_monthly(D("50000"), PI, ON, D("200"))) == ("200.00", "200.00", "0.00")


def test_pagibig_negative_base_raises():
    with pytest.raises(ValueError) as e:
        pagibig_monthly(D("-7"), PI, ON, None)
    assert "-7" not in str(e.value)


# ---- contribution_base -------------------------------------------------------

def _emp(salary_type, daily=None, monthly=None):
    return Employee(
        employee_id="E001", salary_type=salary_type,
        schedule="MONTHLY" if salary_type == "MONTHLY" else "SEMI_MONTHLY",
        daily_rate=daily, monthly_salary=monthly, salary_rule_id="R1",
    )


def _rule(days="26"):
    return SalaryRule(
        rule_id="R1", working_days_per_month=D(days), hours_per_day=D("8"),
        semi_monthly_allocation="HALF", absence_method="DAILY_RATE",
        late_method="PER_MINUTE", undertime_method="PER_MINUTE",
        ot_mult=D("1.25"), nd_mult=D("0.10"), rest_day_mult=D("1.30"),
        regular_holiday_mult=D("2.00"), special_holiday_mult=D("1.30"),
    )


def test_contribution_base_monthly():
    assert contribution_base(_emp("MONTHLY", monthly=D("30000.50")), _rule()) == D("30000.50")


def test_contribution_base_daily_unrounded():
    # 610.55 x 26 = 15,874.30
    assert contribution_base(_emp("DAILY", daily=D("610.55")), _rule("26")) == D("15874.30")
    # 333.33 x 21.75 = 7,249.9275 (not rounded)
    b = contribution_base(_emp("DAILY", daily=D("333.33")), _rule("21.75"))
    assert b == D("7249.9275") and isinstance(b, Decimal)
