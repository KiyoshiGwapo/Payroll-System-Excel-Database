"""Payslip PDF (docs/DESIGN.md section 5). Read-only: never writes the workbook.

DRAFT and REVIEWED payslips carry a diagonal "NOT FINAL" watermark. ADJUSTED payslips list
the adjustments in their own section and show original net, total adjustment impact and
adjusted net. Employer shares are not shown. Government IDs are masked to the last 4
characters; PDF metadata is generic. The PDF is written uncompressed and deterministic
(pageCompression=0, invariant=1) so tests can search its text. Error text never carries
amounts or IDs.
"""
import logging
import re
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from payroll.domain.money import money
from payroll.repository.excel_repository import ExcelRepository
from payroll.services.adjustment_service import AdjustmentService
from payroll.services.payroll_service import PayrollService, _num, period_from_id
from payroll.services.report_service import net_adjustment_impact

log = logging.getLogger(__name__)
WATERMARK = "NOT FINAL"
FINAL_STATUSES = ("FINALIZED", "ADJUSTED")  # anything else is watermarked (fail closed)
CURRENCY = "PHP"
_ID_FIELDS = (("TIN", "tin"), ("SSS", "sss_no"), ("PhilHealth", "philhealth_no"),
              ("Pag-IBIG", "pagibig_no"))
_EARNINGS = (("Basic Salary", "basic_salary"), ("Overtime", "ot_pay"),
             ("Night Differential", "nd_pay"), ("Holiday Pay", "holiday_pay"),
             ("Rest Day Pay", "rest_day_pay"), ("Other Earnings", "other_earnings"))
_DEDUCTIONS = (("SSS (EE)", "sss_ee"), ("PhilHealth (EE)", "philhealth_ee"),
               ("Pag-IBIG (EE)", "pagibig_ee"), ("Withholding Tax", "withholding_tax"),
               ("Late", "late_deduction"), ("Undertime", "undertime_deduction"),
               ("Absences", "absence_deduction"), ("Other Deductions", "other_deductions"))
_SAFE_ID = re.compile(r"[^A-Za-z0-9_-]")


def fmt(value) -> str:
    return f"{money(_num(value)):,.2f}"


def mask_id(value) -> str:
    """Last 4 characters only, e.g. ***-**-1234. Short values are fully masked."""
    s = re.sub(r"[^A-Za-z0-9]", "", str(value or ""))
    if not s:
        return ""
    if len(s) <= 4:
        return "***"
    return "***-**-" + s[-4:]


def fit(text, font: str, size: float, max_width: float) -> str:
    """Truncate with an ellipsis so the text never runs past max_width."""
    t = str(text or "")
    if stringWidth(t, font, size) <= max_width:
        return t
    while t and stringWidth(t + "...", font, size) > max_width:
        t = t[:-1]
    return t + "..."


def _label(field_name: str) -> str:
    return str(field_name).replace("_", " ").title()


class PayslipService:
    def __init__(self, repo: ExcelRepository) -> None:
        self.repo = repo
        self._payroll = PayrollService(repo)
        self._adjust = AdjustmentService(repo)

    def _setting(self, key: str, default: str) -> str:
        for r in self.repo.read_all("Settings"):
            if r["key"] == key and str(r["value"] or "").strip():
                return str(r["value"]).strip()
        log.warning("Setting company_name is missing or blank; payslip uses a generic name.")
        return default

    def render_payslip(self, payroll_id: str, out_dir: Path) -> Path:
        row = self._payroll._payroll_row(payroll_id)  # KeyError, no id echoed
        employee = next((e for e in self.repo.read_all("Employees")
                         if e["employee_id"] == row["employee_id"]), None)
        if employee is None:
            raise KeyError("Employee not found.")
        status = str(row["status"] or "").strip().upper()
        adjustments = self._adjust.list_adjustments(payroll_id) if status == "ADJUSTED" else []
        company = self._setting("company_name", "Company")
        try:
            period = period_from_id(row["period_id"])
            period_text = f"{period.start.isoformat()} to {period.end.isoformat()}"
        except ValueError:
            period_text = str(row["period_id"])

        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"payslip_{_SAFE_ID.sub('_', str(payroll_id))}.pdf"
        c = Canvas(str(out), pagesize=A4, pageCompression=0, invariant=1)
        c.setTitle("Payslip")
        c.setAuthor("Payroll System")
        c.setSubject("Payslip")
        c.setCreator("Payroll System")
        w, h = A4
        mark = status not in FINAL_STATUSES

        def new_page() -> float:
            if mark:
                c.saveState()
                c.setFillGray(0.85)
                c.setFont("Helvetica-Bold", 90)
                c.translate(w / 2, h / 2)
                c.rotate(45)
                c.drawCentredString(0, 0, WATERMARK)
                c.restoreState()
            return h - 50

        left, right = 40, w - 40
        mid = w / 2
        badge = status or "UNKNOWN"
        name = " ".join(str(employee[k]).strip() for k in ("first_name", "middle_name", "last_name")
                        if employee.get(k) and str(employee[k]).strip())

        def header(compact: bool) -> float:
            y = new_page()
            c.setFillGray(0)
            c.setFont("Helvetica-Bold", 14)
            c.drawString(left, y, fit(company, "Helvetica-Bold", 14, mid - left - 10))
            c.drawRightString(right, y, "PAYSLIP")
            y -= 18
            c.setFont("Helvetica", 10)
            c.drawString(left, y, f"Period: {period_text}")
            c.drawRightString(right, y, f"[{badge}]")
            y -= 14
            c.drawString(left, y, fit(f"Employee: {employee['employee_id']}  {name}",
                                      "Helvetica", 10, right - left))
            y -= 14
            if compact:
                return y
            pos = " / ".join(str(employee[k]).strip() for k in ("position", "department")
                             if employee.get(k) and str(employee[k]).strip())
            sal = f"Salary Type: {str(row['salary_type'] or '').title()}"
            c.drawString(left, y, fit(pos, "Helvetica", 10,
                                      right - left - stringWidth(sal, "Helvetica", 10) - 10))
            c.drawRightString(right, y, sal)
            y -= 14
            ids = "   ".join(f"{lbl}: {mask_id(employee.get(col))}" for lbl, col in _ID_FIELDS
                             if employee.get(col))
            if ids:
                c.drawString(left, y, fit(ids, "Helvetica", 10, right - left))
                y -= 14
            return y

        y = header(False)
        c.line(left, y, right, y)
        y -= 16

        c.setFont("Helvetica-Bold", 10)
        c.drawString(left, y, "EARNINGS")
        c.drawString(mid + 10, y, "DEDUCTIONS")
        y -= 14
        c.setFont("Helvetica", 10)
        top = y
        for i, (lbl, col) in enumerate(_EARNINGS):
            c.drawString(left, top - 13 * i, lbl)
            c.drawRightString(mid - 10, top - 13 * i, fmt(row[col]))
        for i, (lbl, col) in enumerate(_DEDUCTIONS):
            c.drawString(mid + 10, top - 13 * i, lbl)
            c.drawRightString(right, top - 13 * i, fmt(row[col]))
        y = top - 13 * max(len(_EARNINGS), len(_DEDUCTIONS)) - 4
        c.line(left, y + 8, right, y + 8)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(left, y - 6, "GROSS SALARY")
        c.drawRightString(mid - 10, y - 6, fmt(row["gross_salary"]))
        c.drawString(mid + 10, y - 6, "TOTAL DEDUCTIONS")
        c.drawRightString(right, y - 6, fmt(row["total_deductions"]))
        y -= 24
        c.line(left, y + 8, right, y + 8)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(left, y - 8, "NET TAKE-HOME PAY")
        c.drawRightString(right, y - 8, f"{CURRENCY} {fmt(row['net_pay'])}")
        y -= 30

        if adjustments:
            impact, _overlap = net_adjustment_impact(adjustments)
            original = money(_num(row["net_pay"]))
            c.setFont("Helvetica-Bold", 10)
            c.drawString(left, y, "ADJUSTMENTS")
            y -= 14
            c.setFont("Helvetica-Bold", 9)
            for x, t in ((left, "Field"), (left + 120, "Amount"), (left + 190, "Date"),
                         (left + 270, "Reason")):
                c.drawString(x, y, t)
            y -= 12
            c.setFont("Helvetica", 9)
            for a in adjustments:
                if y < 120:
                    c.showPage()
                    y = header(True) - 8
                    c.setFont("Helvetica", 9)
                c.drawString(left, y, fit(_label(a["field_name"]), "Helvetica", 9, 112))
                c.drawRightString(left + 180, y, fmt(a["adjustment_amount"]))
                c.drawString(left + 190, y, str(a["adjusted_at"] or "")[:10])
                c.drawString(left + 270, y, fit(a["reason"], "Helvetica", 9, right - left - 270))
                y -= 12
            y -= 8
            c.setFont("Helvetica-Bold", 10)
            for lbl, val in (("Original net pay", original),
                             ("Total adjustment impact", impact),
                             ("Adjusted net pay", money(original + impact))):
                c.drawString(left, y, lbl)
                c.drawRightString(right, y, f"{CURRENCY} {fmt(val)}")
                y -= 14
            y -= 6

        if y < 90:
            c.showPage()
            y = header(True) - 8
        c.setFont("Helvetica", 9)
        for lbl, who, when in (("Prepared by", "created_by", "created_at"),
                               ("Reviewed by", "reviewed_by", "reviewed_at"),
                               ("Finalized by", "finalized_by", "finalized_at")):
            c.drawString(left, y, fit(f"{lbl}: {row[who] or ''}   {str(row[when] or '')[:10]}",
                                      "Helvetica", 9, right - left))
            y -= 12
        c.showPage()
        c.save()
        return out

