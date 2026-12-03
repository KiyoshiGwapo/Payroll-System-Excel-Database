# SDD ledger — plan: docs/superpowers/plans/2026-12-02-hr-payroll-system.md
Pre-flight: Phase 0-1 tasks share only config paths and money.D; no conflicts.
Ruling: no git worktree; repo was new, working on branch phase-0-1 — worktree adds nothing for first commit — none
Ruling: D2-D9 use MEMORY.md proposed defaults (user did not answer) — executing-plans forbids stalling; user can change — config values only, cheap to change
Task 0.1: complete (tests: pytest -> 3 passed)
Task 0.2: complete (docs only; grep checks show D9 and sss_enabled present)
Task 1.1: complete (tests: pytest -> 27 passed total)
Task 1.2: complete (tests: pytest -> 27 passed total)
Task 1.3: complete (tests: pytest -> 27 passed total)
## Phase 2 (SDD, implementer=sonnet, reviewer=haiku per user request)
Ruling: reviewer model is haiku, below the skill's mid-tier floor — user explicitly asked haiku for testing/review — may miss subtle issues; final whole-branch review should use a stronger model
Pre-flight: 2.1 produces SHEETS/create_workbook; 2.2 consumes SHEETS (sheet names + headers) — ok.
Pre-flight: 2.2 produces ExcelRepository; 2.3 modifies its update() — 2.3 guard keys on Payroll_Records.payroll_id; no delete API in 2.2 (Phase 6.4 adds delete_draft later with guard) — ok.
Ruling: statutory table sheets (plan/docs list only 'common columns'): SSS_Table=effective_from,effective_to,range_from,range_to,msc,ee_share,er_share,ec,verified_by,verified_at; PhilHealth_Table=effective_from,effective_to,rate,ee_split,floor,ceiling,verified_by,verified_at; PagIBIG_Table=effective_from,effective_to,ee_rate,er_rate,fund_salary_cap,verified_by,verified_at; Tax_Table=effective_from,effective_to,period_type,range_from,range_to,fixed_tax,percent_over,verified_by,verified_at — docs left them open, Phase 4 needs them — cheap to change before Phase 4
Ruling: openpyxl returns money cells as float/int; repository returns raw cell values and later models convert with Decimal(str(v)) — keeps repository dumb — rounding bugs if someone uses float math (Task 3.1 must convert)
Ruling: backup() filename HR_PAYROLL_DATABASE_YYYYMMDD_HHMMSS.xlsx plus _N suffix if it already exists — two backups in one second must not overwrite — none
Ruling: scripts/init_database.py adds src/ to sys.path itself so `python -m scripts.init_database` works without PYTHONPATH — plan silent — none
Task 2.1: Ruling: reviewer warning that init_database writes config.DATABASE_PATH (data/) — that is the script's purpose when HR/admin runs it; the 'no data/ workbook' constraint is for agents and tests, which use tmp_path — none
Task 2.1: minor (deferred): create_workbook check-then-write is non-atomic (schema.py:86-102)
Task 2.1: minor (deferred): scripts/init_database.py untested; sys.path.insert may be unneeded
Task 2.1: review round 0: Important = header tests compare SHEETS to itself, only Employees pinned literally -> fix round 1
Task 2.1: fix round 1/5 (1 addressed, 0 open; commits 4ca274c..7c3c899)
Task 2.1: complete (commits e0b0acc..7c3c899, review clean after 1 fix round)
Task 2.1: minor (deferred): docs/DATABASE_SETUP.md 2.6 does not name the statutory table columns decided in ledger; update the doc at end of Phase 2
Task 2.2: review round 0: spec OK; Important = read_all blank-row skip untested -> fix round 1
Task 2.2: minor (deferred): os.replace patched process-wide in test; _1 backup suffix not asserted; PermissionError from os.replace surfaces as OSError not WorkbookLocked; fixed temp name; update() key compare is strict equality (str vs numeric)
Task 2.2: fix round 1/5 (1 addressed, 0 open; commits 6c59016..0675130)
Task 2.2: complete (commits 7c3c899..0675130, review clean after 1 fix round)
Task 2.3: review round 0: Important = stored status compared exact-case, hand-edited 'finalized'/'FINALIZED ' bypasses guard -> fix round 1
Task 2.3: minor (deferred): duplicate append-only check in helper; append-only update raises ImmutableRecord before KeyError (by design); delete test only checks delete*/remove* names; test fixtures use int money
Task 2.3: fix round 1/5 (1 addressed, 0 open; commits 78fad96..8ec3ed3)
Task 2.3: complete (commits 0675130..8ec3ed3, review clean after 1 fix round)
Phase 2 complete. Whole-branch final review deferred until the full plan is built.
Pre-flight Phase 3: 3.1 produces models consumed by 3.2/3.3/3.4 (Employee, SalaryRule, Attendance, Period); 3.2-3.4 all extend salary_calc.py; 3.4 shares daily_equivalent/hourly_rate defined with 3.2/3.3. Plan conflict: 3.3 test_unpaid_leave_deducts vs 3.4 absence_deduction would double count.
Ruling: unpaid leave/absence deduct only via time_deductions (3.4); 3.3 test becomes test_unpaid_leave_not_subtracted_from_basic — avoids double counting, matches DESIGN payslip — payslip shows absence as a deduction
Ruling: all Phase 3 formulas, method enums, nd_mult as additional fraction, holiday_hours at regular_holiday_mult, blank *_enabled = True, added salary_rule_from_row — see phase3-rulings.md — special-holiday pay will be wrong until attendance splits regular vs special (open question for user)
Task 3.1: review round 0: spec ❌ (parser error handling) + Important x5: blank method cells silently NONE; blank IDs become "None"; NaN/Infinity accepted; non-ValueError/unlabeled numeric errors; test gaps -> fix round 1
Task 3.1: minor (deferred): negative daily_rate/monthly_salary/pagibig_custom_ee not validated; Attendance does not type-check Decimal; float employee_id cell -> "1001.0"; Employee flags default True on direct construction
Task 3.1: fix round 1/5 (4 addressed, 1 open — divisor/choice errors do not name rule_id/employee_id; commits fbd4994..d63fb9f). New minors folded into round 2: raw cell values echoed in error text (salary amounts, violates SECURITY no-salary-in-logs), Attendance non-Decimal input raises AttributeError
Task 3.1: fix round 2/5 (3 addressed, 0 open; commits d63fb9f..8cf8add)
Task 3.1: complete (commits 0c9eef6..8cf8add, review clean after 2 fix rounds)
Task 3.1: minor (deferred): date parse error chains stdlib ValueError whose repr leaks raw date (use `from None`); models now reject int/float for Decimal fields (callers must pass Decimal); test_bad_rule_number_not_echoed asserts only absence of the value
Task 3.2: complete (commits 8cf8add..78256c0, review clean)
Task 3.2: minor (deferred): DAILY employee test uses default working days (doesn't prove independence from rule); daily_equivalent divide has no zero guard (SalaryRule already rejects <=0)
Task 3.3: complete (commits 78256c0..2a21d57, review clean)
Task 3.3: minor (deferred): no boundary tests for proration (hired on period end/1st, separated on period start/last day, hired+separated inside one period, hired before with no separation); no 30-day-month or leap-Feb DAYS_BASED test; zero results compared with D("0.00") equality. Final review should triage — proration boundaries are payroll-critical.
Task 3.4: complete (commits 2a21d57..456dd68, review clean)
Task 3.4: minor (deferred): quantization assertion compares numerically (use exponent check); absence rounding test not discriminating (add absences=3 case); late/undertime duplicate per-minute branch; no test for DAILY employee with absence_method NONE
Phase 3 complete.
Ruling: user delegated two open questions to me — (1) add Attendance.special_holiday_hours and pay holiday_pay = hourly x (regular hrs x regular mult + special hrs x special mult); (2) write proration boundary tests now — both done as new Task 3.5 (inserted in plan before Phase 4) — special holidays would be overpaid and proration is payroll-critical; cost: one schema column change in Attendance_Records
Task 3.5: complete (commits d014cf9..1843dcd, review clean; boundary tests all passed immediately against existing code)
Task 3.5: minor (deferred): April 2026 DAYS_BASED test has equal cutoffs; premium tests depend on make_rule() default multipliers
Phase 3 complete (3.1-3.5).
## Phase 4
Pre-flight Phase 4: 4.1 tables + shared fixtures feed 4.2/4.3/4.4/4.6; 4.2 Contribution feeds 4.4 then 4.6; 4.5 allocate feeds 4.6; 4.3 withholding_tax feeds 4.6; Phase 3 salary_calc feeds 4.6. Plan gaps ruled: Tables dataclass, bracket lookup semantics, contribution base for daily employees, not-employed-in-period, allocation_rule kw param, no non-taxable earnings.
Ruling: all Phase 4 decisions are in phase4-rulings.md — plan silent — wrong statutory rates are the main risk; every table value is UNVERIFIED reference data from memory and finalize stays blocked until HR verifies them
Ruling: Pag-IBIG low-income 1% tier is not modeled (sheet has no range columns) and there is no non-taxable earnings concept — flagged to user as limitations
Task 4.1: review round 0: spec OK; Important = duplicate/conflicting in-force rows resolved silently by file order (params [0]; max() ties) -> fix round 1
Task 4.1: minor (deferred): empty-table .verified and whitespace verified_by untested; SSS/Tax two-group date selection untested; frozen test uses bare Exception; verified_at not parsed (garbage counts as verified); period_type not validated on load (typo never matches); tables.py imports private helpers from models.py
Task 4.1: fix round 1/5 (1 addressed, 0 open; commits f6068f8..fedac49)
Task 4.1: complete (commits 3783ab1..fedac49, review clean after 1 fix round)
Task 4.1: minor (deferred): duplicate check in _pick runs after NoTableForDate guard (fail-closed anyway)
Task 4.2: complete (commits fedac49..813b4c6, review clean)
Task 4.2: minor (deferred): no zero-base or exact floor/ceiling/cap equality tests; sss_monthly skips _check_base; contribution_base treats any non-MONTHLY salary_type as daily; custom_ee not type-checked
Task 4.3: controller error: my brief had two wrong expected values (100,000 monthly and 800,000 monthly); implementer corrected them (19,166.25 and 247,499.88) — reviewer to recheck
Task 4.3: review round 0: Important = SEMI_MONTHLY boundary cases 10417 and 16667 untested; minor: half-up test does not discriminate from half-even (use 33333.025 -> 2500.01), no one-cent-below/above cases. NOT yet fixed: user asked to stop; see docs/HANDOFF.md
Task 4.3: fix round 1/5 (commit db68ffc, tests only, 331 pass) — scoped re-review pending
Task 4.3: complete (commits 83e3d2e..db68ffc, review clean after 1 fix round)
Task 4.3: minor (deferred): weak start-point cases (10417, 20832.99, 20833.01, 10416.99 all yield 0.00; consider 10418 semi -> 0.15); comment wording at test_tax_calc.py:36
Task 4.4: complete (commits db68ffc..ead2f74, review clean; the reviewer's only Important was docs HANDOFF/TASK not refreshed — controller does that at end of Phase 4)
Task 4.4: minor (deferred): zero tests for pagibig/philhealth compare with == (use str exponent check); disabled components skip _check_base (undocumented by test)
Task 4.5: review round 0: Important x2 — (1) allocate rejects int 0 but ruling said already_deducted.get(key,0); (2) >2dp monthly_due lets cutoffs sum above due. minor: tautological recalculation test, mixed zero constants
Ruling: keep Decimal-only strictness; ruling text changed to default Decimal("0.00") for Task 4.6 — project convention rejects int money — cost: 4.6 caller must pass Decimal
Ruling: allocate fails closed on >2dp inputs — statutory outputs are already money — cost: callers must quantize first
Task 4.5: fix round 1/5 dispatched (resumed implementer, base 822746a)
Task 4.5: fix round 1/5 done (commit 8097b49, 403 pass); implementer correctly noted recalc-to-0 case invalid under ruling formula, used already=full due; scoped re-review pending
Task 4.5: complete (commits ead2f74..8097b49, review clean after 1 fix round)
Task 4.5: minor (deferred): test_result_rounded_to_two_places no longer tests rounding (rename/remove); "recalc gives same answer" no longer asserted directly; 2dp sum test only varies cents around 1000.00
Task 4.6: implemented 50b2705 (411 pass; no separate red run); review pending
Task 4.6: complete (commits 8097b49..50b2705, review clean)
Task 4.6: minor (deferred): unknown already_deducted key silently = 0 (could double deduct; validate keys); other_earnings/other_deductions silently rounded and negatives not rejected (allocate fails closed — inconsistent); boundary days for NOT_EMPLOYED untested (hired==period.end, separated==period.start); not-employed DAILY employee still gets basic/time deductions (per ruling, untested); wrong comment in test_cutoff2_partial_already_deducted
Phase 4 complete (4.1-4.6).
## Phase 5
Task 5.1: implemented 2a9d6bb (417 pass)
Ruling: manual attendance rows get status REVIEWED (HR typed it in); no Audit_Logs entry for attendance edits (RULES only requires status changes) — cost: add audit later if user wants
Ruling: days check = regular+paid_leave+unpaid_leave+absences must not exceed calendar days of the period (ValueError) — brief silent — cost: tighten if HR wants half-days etc.
Task 5.1: review round 0: Important x3 — (1) PeriodLocked message shows employee_id; (2) edit overwrote source/left status/import_id inconsistent; (3) edits not blocked for DRAFT/REVIEWED payroll (stale attendance)
Ruling: edits keep source/import_id, set status REVIEWED; PeriodLocked message has no ID — provenance + privacy rule — cost none
Ruling: (3) deferred to Phase 6 (WorkflowService must invalidate/flag payroll when its attendance changes) — brief does not require it — cost: stale numbers possible until Phase 6; MUST be handled there
Task 5.1: fix round 1/5 dispatched (also: shared next_attendance_id helper for Task 5.2, lock test on existing row)
Task 5.1: fix round 2/5 (f06b2d7, 9b72f74; assertion/regex/message only; controller verified diff + 420 pass, no separate re-review — assertion-only change)
Task 5.1: complete (commits 2d4eb58..9b72f74)
Task 5.1: minor (deferred): edit path sets REVIEWED even if row is USED_IN_PAYROLL; Phase 6 must flag stale DRAFT/REVIEWED payroll when attendance changes; TOCTOU lock check acceptable for single-user
Task 5.2: implemented c1a443f (433 pass, red first); concerns: confirm re-check gap between validate/confirm, two saves (attendance then log); review pending
Task 5.2: review round 0: Important x2 — I-1 attendance+log written in two saves (partial import, retry collides); I-2 confirm trusts stale report (duplicates, finalized-in-between, double confirm). minors: hash/read race, handle not closed, unknown employee_id echoed, empty import, private-name imports, days-cap untested
Ruling: one atomic multi-sheet save; confirm rechecks fresh state and is single-use; unknown IDs masked to last 4; empty import raises; DRAFT/REVIEWED payroll not blocked at import (Phase 6) — cost: none beyond Phase 6 duty
Task 5.2: fix round 1/5 dispatched (resumed implementer, base c1a443f)
Task 5.2: fix round 2/5 (8a1a52d; test + closing refactor; controller verified diff + 441 pass)
Task 5.2: complete (commits 9b72f74..8a1a52d)
Task 5.2: minor (deferred): known-employee errors echo full employee_id (acceptable, internal code); race between _period_state and append_multi guarded only by file lock; DRAFT/REVIEWED payroll not blocked at import (Phase 6)
Phase 5 complete (5.1-5.2).
## Phase 6
Ruling: stale-attendance duty (Task 5.1) is met in 6.2: finalize recomputes from current attendance/tables and blocks if stored DRAFT/REVIEWED figures differ — robust without cross-service hooks — cost: one extra compute at finalize
Ruling: compute_payroll validates already_deducted keys (sss, philhealth, pagibig EE/ER components) in 6.1 — closes Task 4.6 deferred finding
Task 6.1: implemented 709f441 (452 pass, red first). Concerns: no warnings column in Payroll_Records (warnings only in create_draft audit text; recalc doesn't persist); recalc/set_other_items not audited; pay_schedule mismatch rejected; no concurrency lock
Task 6.1: review round 0: Important x2 — I-1 same-month already_deducted logic untested (mutations survive: zeros, self-inclusion, ignoring month); I-2 Settings statutory_allocation_rule ignored (hard-wired SPLIT_EVEN)
Ruling: read Settings statutory_allocation_rule (absent -> SPLIT_EVEN, invalid -> ValueError); audit EDIT row for recalc/set_other_items (field names only); no warnings column; no is_active check — schema fixed / not in brief — cost: none
Task 6.1: fix round 1/5 dispatched (resumed implementer, base 709f441)
Task 6.1: fix round 1/5 done 09b16b6 (466 pass); controller ran mutations (a zeros, b self-include, c month ignored): all killed; scoped re-review pending
Task 6.1: re-review round 1: Important x2 — I-1 payroll update + EDIT audit row are two saves (not atomic); I-2 cap-binds test asserts half-deducted state w/o noting both cutoffs must be recalculated. minors: SPLIT_EVEN setting case non-discriminating, blank setting untested
Ruling: new repo method does update + append in ONE save (reused by 6.2 finalize); semantic kept (recalc one cutoff can under-deduct until sibling recalculated) and documented + tested after both recalculated
Task 6.1: fix round 2/5 dispatched (base 09b16b6)
Task 6.1: fix round 2/5 (ae6d7f6; controller verified update_and_append validates before one save + 472 pass)
Task 6.1: complete (commits 8df4493..ae6d7f6)
Task 6.1: minor (deferred): SPLIT_EVEN setting read only spy-tested (same numbers as default); new repo atomicity tests not mutation-checked; create_draft doesn't check is_active; abandoned DRAFT/REVIEWED rows count toward already_deducted until 6.4 deletes drafts
Task 6.2: implemented 40f4b36 (492 pass, red first). Concerns: SoD defaults ON when setting missing (D6); preparer = created_by; return_to_draft clears reviewed_* with "" because ws.cell(value=None) is ignored by openpyxl (repo.update cannot clear a cell with None — pre-existing quirk)
Task 6.2: review round 0 (opus): no Critical; Important x3 — I1 Tax_Table verified check ignores period_type (semi-monthly finalizes on unverified rows); I2 garbage verified_at counts as verified (also tables._is_verified); I3 no compare-and-set on status inside update_and_append (stale status write). minors: M9 repo.update cannot clear a cell with None (latent trap for 6.3/6.4); SoD compare exact string / blank created_by; blank user accepted; test gaps; missing employee message
Ruling: fix I1-I3, M9, M2, M3, M1, M6 in round 1; verified garbage/future date = unverified in both workflow and domain tables
Ruling (deferred): M4 Settings rows' verified_by/at not checked at finalize (docs say any required config); M7 audit_id from len() racy under concurrent writers; M8 private-name imports; role enforcement (HR_APPROVER, SECURITY.md:17) belongs to UI/Phase 8 — MUST be handled there
Task 6.2: fix round 1/5 dispatched (resumed implementer, base 40f4b36)
Task 6.2: fix round 1/5 done 3925948 (519 pass); controller mutations (CAS off, tax period filter off, verified_by ignored) all killed; scoped re-review pending
Task 6.2: complete (commits ae6d7f6..3925948, review clean after 1 fix round)
Task 6.2: minor (deferred): workflow 'Employee not found for this payroll.' path untested; mangled long-whitespace line in workflow_service.py _in_force_rows condition (wrap in parentheses); return_to_draft now clears with None not ""; M4/M7/M8 deferred as ruled
Task 6.3: implemented 9799d43 (542 pass, red first). Concern: adjustments are per field; adjusting a component does not cascade into gross/total_earnings/net_pay columns (per brief) — reviewer to judge; Phase 7/8 must handle
Task 6.3: review round 0: spec PASS, no Critical; Important x1 (concurrent adjusters: expected status ADJUSTED still matches after another adjustment lands; previous_value/ids can race) — PARKED
Ruling: parked as documented single-writer limitation (same root as 6.2 M7 audit-id len+1); Phase 8 UI must serialise writers (file lock / single instance) — cost: concurrent adjusters could chain wrongly; effective_value still sums correctly
Ruling: adjustments stay per-field; reports must use effective_value(net_pay) alone OR component rows alone, never sum net_pay_impact over all rows; UI should treat derived columns (total_earnings, gross_salary, total_deductions, net_pay) with a warning — Phase 7/8 duty
Task 6.3: fix round 1/5 dispatched (magnitude cap/InvalidOperation->ValueError, real stale-status test, assert->raise, DERIVED_FIELDS)
Task 6.3: fix round 1/5 (07981e1; controller verified CAS-off mutation fails the new stale test; 544 pass)
Task 6.3: complete (commits 3925948..07981e1)
Task 6.4: implemented 311305a (562 pass). review round 0: spec PASS, no Critical, adversarial delete-hole check found no path to delete FINALIZED/ADJUSTED/adjustment/audit rows; Important x2 — I-1 payroll_id reused after deleting highest draft (ambiguous audit trail); I-2 already_deducted-after-delete test not discriminating
Ruling: IDs derived from max suffix over Payroll_Records and DELETE_DRAFT audit entity_ids — never reuse
Task 6.4: fix round 1/5 dispatched (base 311305a)
Task 6.4: fix round 1/5 (75e10e5; controller mutation: _already_deducted zeros fails the new test; 565 pass)
Task 6.4: complete (commits 07981e1..75e10e5)
Task 6.4: minor (deferred): audit_id len+1 racy under concurrent writers; repo KeyError message includes the full key (existing update pattern); openpyxl delete_rows behavior on the real workbook template unverified
Phase 6 complete (6.1-6.4).
## Phase 7
Ruling: report net impact per payroll — if net_pay itself has adjustments, impact = sum of net_pay adjustments only; else sum of net_pay_impact over COMPONENT-field adjustments only; adjustments to total_earnings/gross_salary/total_deductions are listed but never counted in net impact; a payroll with both net_pay and component adjustments gets warning ADJUSTMENT_OVERLAP — avoids double counting (RULES 2.2) — cost: HR may need to adjust the component, not the subtotal, for it to count
Task 7.1: implemented 5cb0c23 (583 pass, red = collection error). concerns: private AdjustmentService._effective/_num used; TOTAL sentinel row
Task 7.1: complete (commits 5e0bef3..5cb0c23, review clean: no Critical/Important)
Task 7.1: minor (deferred): 'TOTAL' sentinel employee_id row in statutory_report (Phase 8 UI must slice or treat specially; consider a StatutoryReport(lines,totals) dataclass); private AdjustmentService._effective and payroll_service._num used cross-module (make public / move to money.py); month query mixing -M with -A/-B rows silent; no test for lowercase/padded stored status; _net_impact trusts stored net_pay_impact
Task 7.2: implemented 5342910 (592 pass). PayslipService(repo).render_payslip; net_adjustment_impact public helper in report_service; currency shown as PHP (Helvetica); company from Settings.company_name
Task 7.2: review round 0: spec PASS, no Critical; Important x2 — I-1 watermark fails open (status in DRAFT/REVIEWED); I-2 mask/metadata/watermark tests weak (last-4 check near-vacuous, only Title checked). minors: mask_id keeps hyphens, long text overflow, no repeated header on page 2, no multi-page test, no deduction-sign test
Ruling: watermark unless status in FINALIZED/ADJUSTED (fail closed); mask keeps last 4 alphanumerics; exact masked-string and whole-metadata scans in tests
Task 7.2: fix round 1/5 dispatched (resumed implementer, base 5342910)
Task 7.2: fix round 1/5 (162fea2; controller mutation: weakening the final-status set fails 5 tests; 600 pass)
Task 7.2: complete (commits 5cb0c23..162fea2)
Task 7.2: minor (deferred): multi-page watermark path tested only single page (only ADJUSTED spans pages); PHP currency text (no peso glyph, no TTF dep); continuation header shows employee id not masked gov IDs (fine)
Phase 7 complete (7.1-7.2).
