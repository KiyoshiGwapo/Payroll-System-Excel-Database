"""Read-only reports over FINALIZED/ADJUSTED payroll plus its adjustments.

Reports never write. DRAFT and REVIEWED payroll is excluded entirely. Adjustments are
per field and do not cascade, so net impact per payroll avoids double counting:
  - if net_pay itself has adjustments: net impact = sum of the net_pay adjustments only
  - otherwise: net impact = sum of net_pay_impact over COMPONENT-field adjustments only
Adjustments to derived fields (total_earnings, gross_salary, total_deductions) are listed
but never counted. A payroll with both net_pay and component adjustments carries the
warning ADJUSTMENT_OVERLAP. Money is Decimal at 2dp; error text never shows amounts or IDs.
"""
import re
from dataclasses import dataclass, field
from decimal import Decimal

from payroll.domain.money import money
from payroll.repository.excel_repository import ExcelRepository
from payroll.services.adjustment_service import ADJUSTABLE_FIELDS, DERIVED_FIELDS, AdjustmentService
from payroll.services.payroll_service import _num

REPORTABLE = ("FINALIZED", "ADJUSTED")
OVERLAP = "ADJUSTMENT_OVERLAP"
COMPONENT_FIELDS = frozenset(f for f in ADJUSTABLE_FIELDS if f not in DERIVED_FIELDS)
STATUTORY_REPORT_FIELDS = ("sss_ee", "sss_er", "sss_ec", "philhealth_ee", "philhealth_er",
                           "pagibig_ee", "pagibig_er", "withholding_tax")
_PERIOD_RE = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])-[ABM]")
_MONTH_RE = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")
_ZERO = Decimal("0.00")


def net_adjustment_impact(adjustments: list[dict]) -> tuple[Decimal, bool]:
    """Net pay impact of one payroll's adjustments, plus an overlap flag. Shared by the
    reports and the payslip so the ruling lives in one place."""
    net = [a for a in adjustments if a["field_name"] == "net_pay"]
    comp = [a for a in adjustments if a["field_name"] in COMPONENT_FIELDS]
    if net:
        impact = sum((_num(a["net_pay_impact"]) for a in net), _ZERO)
    else:
        impact = sum((_num(a["net_pay_impact"]) for a in comp), _ZERO)
    return money(impact), bool(net and comp)


@dataclass
class SummaryRow:
    payroll_id: str
    employee_id: str
    period_id: str
    status: str
    original_net_pay: Decimal
    adjustment_total: Decimal
    effective_net_pay: Decimal
    warnings: list[str] = field(default_factory=list)


@dataclass
class Summary:
    original_total: Decimal = _ZERO
    adjustment_total: Decimal = _ZERO
    grand_total: Decimal = _ZERO
    rows: list[SummaryRow] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class HistoryRow:
    payroll_id: str
    period_id: str
    status: str
    original: dict
    adjustments: list[dict]


class ReportService:
    def __init__(self, repo: ExcelRepository) -> None:
        self.repo = repo

    # ---- shared loading ------------------------------------------------
    def _included(self) -> list[dict]:
        return [r for r in self.repo.read_all("Payroll_Records")
                if str(r["status"] or "").strip().upper() in REPORTABLE]

    def _adjustments_by_payroll(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for a in self.repo.read_all("Payroll_Adjustments"):
            out.setdefault(a["payroll_id"], []).append(a)
        return out

    @staticmethod
    def _net_impact(adjustments: list[dict]) -> tuple[Decimal, bool]:
        return net_adjustment_impact(adjustments)

    # ---- reports -------------------------------------------------------
    def payroll_summary(self, period_id: str) -> Summary:
        adjs = self._adjustments_by_payroll()
        summary = Summary()
        original = adjustment = _ZERO
        for r in self._included():
            if r["period_id"] != period_id:
                continue
            impact, overlap = self._net_impact(adjs.get(r["payroll_id"], []))
            orig = money(_num(r["net_pay"]))
            warnings = [OVERLAP] if overlap else []
            summary.rows.append(SummaryRow(
                r["payroll_id"], r["employee_id"], r["period_id"],
                str(r["status"]).strip().upper(), orig, impact, money(orig + impact),
                warnings))
            if overlap and OVERLAP not in summary.warnings:
                summary.warnings.append(OVERLAP)
            original += orig
            adjustment += impact
        summary.original_total = money(original)
        summary.adjustment_total = money(adjustment)
        summary.grand_total = money(summary.original_total + summary.adjustment_total)
        return summary

    def employee_history(self, employee_id: str) -> list[HistoryRow]:
        adjs = self._adjustments_by_payroll()
        rows = [r for r in self._included() if r["employee_id"] == employee_id]
        rows.sort(key=lambda r: (str(r["period_id"]), str(r["payroll_id"])))
        return [HistoryRow(r["payroll_id"], r["period_id"], str(r["status"]).strip().upper(),
                           dict(r), list(adjs.get(r["payroll_id"], [])))
                for r in rows]

    def statutory_report(self, period_or_month: str) -> list[dict]:
        """Accepts a period id ("2026-12-A", "-B", "-M") or a month ("2026-12", all of
        that month's periods). Anything else raises ValueError. Returns one dict per
        employee (summed over the selected periods, effective values) then a final
        employee_id "TOTAL" row. EE and ER shares are separate columns."""
        key = period_or_month
        if isinstance(key, str) and _PERIOD_RE.fullmatch(key):
            def match(pid): return pid == key
        elif isinstance(key, str) and _MONTH_RE.fullmatch(key):
            def match(pid): return pid[:7] == key
        else:
            raise ValueError("Expected a period id like YYYY-MM-A or a month like YYYY-MM.")
        adjs = self._adjustments_by_payroll()
        per_emp: dict[str, dict] = {}
        for r in self._included():
            if not match(str(r["period_id"] or "")):
                continue
            line = per_emp.setdefault(
                r["employee_id"], {"employee_id": r["employee_id"],
                                   **{f: _ZERO for f in STATUTORY_REPORT_FIELDS}})
            mine = adjs.get(r["payroll_id"], [])
            for f in STATUTORY_REPORT_FIELDS:
                line[f] += AdjustmentService._effective(r, mine, f)
        lines = [per_emp[e] for e in sorted(per_emp)]
        total = {"employee_id": "TOTAL",
                 **{f: money(sum((ln[f] for ln in lines), _ZERO)) for f in STATUTORY_REPORT_FIELDS}}
        for ln in lines:
            for f in STATUTORY_REPORT_FIELDS:
                ln[f] = money(ln[f])
        return lines + [total]
