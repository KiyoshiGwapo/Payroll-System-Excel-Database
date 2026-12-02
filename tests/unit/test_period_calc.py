from datetime import date

from payroll.domain.period_calc import monthly_period, semi_monthly_periods


def test_cutoff1_is_1_to_15():
    a, _ = semi_monthly_periods(2026, 12)
    assert (a.start, a.end, a.cutoff_no) == (date(2026, 12, 1), date(2026, 12, 15), 1)
    assert a.period_id == "2026-12-A"
    assert a.schedule == "SEMI_MONTHLY"


def test_cutoff2_ends_feb_28_2027():
    assert semi_monthly_periods(2027, 2)[1].end == date(2027, 2, 28)


def test_cutoff2_ends_feb_29_2028():
    assert semi_monthly_periods(2028, 2)[1].end == date(2028, 2, 29)


def test_cutoff2_ends_apr_30():
    assert semi_monthly_periods(2026, 4)[1].end == date(2026, 4, 30)


def test_cutoff2_ends_dec_31():
    b = semi_monthly_periods(2026, 12)[1]
    assert (b.start, b.end, b.cutoff_no, b.period_id) == (date(2026, 12, 16), date(2026, 12, 31), 2, "2026-12-B")


def test_monthly_covers_full_month():
    m = monthly_period(2026, 12)
    assert (m.start, m.end, m.cutoff_no) == (date(2026, 12, 1), date(2026, 12, 31), None)
    assert (m.period_id, m.schedule) == ("2026-12-M", "MONTHLY")
