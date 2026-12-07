"""Reads and writes the UCREW results workbook.

Raw data = the 'Attempts' and 'Responses' sheets (one row per test / per answer).
Everything else is generated each run and is made of live Excel formulas over
those two sheets, so charts and tables recalculate if you edit or add data.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import ColorScaleRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.datavalidation import DataValidation

FLAG_NAMES = {"k": "Knew it", "l": "Looked it up", "g": "Guessed"}

S_README = "README"
S_SECTION = "Section Summary"
S_COHORT = "By Cohort"
S_PROGRESS = "Progress"
S_STUDENT = "Student Progress"
S_ITEM = "Item Analysis"
S_ATTEMPTS = "Attempts"
S_RESPONSES = "Responses"
GENERATED = [S_README, S_SECTION, S_COHORT, S_PROGRESS, S_STUDENT, S_ITEM, S_ATTEMPTS, S_RESPONSES]

ATTEMPT_HEADERS = ["Attempt ID", "Name", "Email", "Cohort", "Attempt #", "Started (UTC)", "Submitted (UTC)",
                   "Bank version", "Questions", "Correct", "Accuracy", "Source", "Ingested (UTC)"]
RESPONSE_HEADERS = ["Attempt ID", "Email", "Cohort", "Attempt #", "Submitted (UTC)", "Area ID", "Area",
                    "Question ID", "Version", "Current version?", "Chosen", "Correct answer", "Correct",
                    "How answered", "Seconds", "Question", "Option order"]

FONT = "Arial"
CRIMSON = "B30000"
f_base = Font(name=FONT, size=10)
f_bold = Font(name=FONT, size=10, bold=True)
f_head = Font(name=FONT, size=10, bold=True, color="FFFFFF")
f_title = Font(name=FONT, size=14, bold=True)
f_note = Font(name=FONT, size=9, italic=True, color="595959")
f_input = Font(name=FONT, size=10, color="0000FF", bold=True)
fill_head = PatternFill("solid", fgColor=CRIMSON)
fill_input = PatternFill("solid", fgColor="FFFF00")
fill_total = PatternFill("solid", fgColor="E7E9EE")
PCT = "0%"
DATETIME = "yyyy-mm-dd hh:mm"
DATE = "yyyy-mm-dd"

MAXROW = 20000  # bounded ranges used only for SUMPRODUCT


@dataclass
class Store:
    attempts: list[dict] = field(default_factory=list)
    responses: list[dict] = field(default_factory=list)


def _rows(ws, headers):
    """Yield dicts keyed by header text for the data rows of a sheet."""
    first = [c.value for c in ws[1]]
    idx = {h: first.index(h) for h in headers if h in first}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0] in (None, ""):
            continue
        yield {h: row[i] for h, i in idx.items()}


def load_store(path: Path) -> Store:
    store = Store()
    if not path.exists():
        return store
    wb = load_workbook(path)
    if S_ATTEMPTS in wb.sheetnames:
        for r in _rows(wb[S_ATTEMPTS], ATTEMPT_HEADERS):
            store.attempts.append({
                "attempt_id": r["Attempt ID"], "name": r.get("Name"), "email": r.get("Email"),
                "cohort": r.get("Cohort"), "started": r.get("Started (UTC)"),
                "submitted": r.get("Submitted (UTC)"), "bank_version": r.get("Bank version"),
                "source": r.get("Source"), "ingested": r.get("Ingested (UTC)"),
            })
    if S_RESPONSES in wb.sheetnames:
        for r in _rows(wb[S_RESPONSES], RESPONSE_HEADERS):
            store.responses.append({
                "attempt_id": r["Attempt ID"], "section_id": r.get("Area ID"),
                "question_id": r.get("Question ID"), "hash": r.get("Version"),
                "chosen": r.get("Chosen"), "correct_answer": r.get("Correct answer") or "",
                "correct": int(r.get("Correct") or 0), "how": r.get("How answered") or "",
                "seconds": r.get("Seconds"), "stem": r.get("Question") or "",
                "order": r.get("Option order") or "",
            })
    return store


# ---------------------------------------------------------------- helpers
def _style_header(ws, row, ncols, height=30):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font, cell.fill = f_head, fill_head
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[row].height = height


def _widths(ws, widths):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[L(i)].width = w


def _font_all(ws):
    for row in ws.iter_rows():
        for cell in row:
            if cell.font is None or cell.font.name != FONT:
                cell.font = Font(name=FONT, size=cell.font.size if cell.font and cell.font.size else 10,
                                 bold=cell.font.bold if cell.font else False,
                                 italic=cell.font.italic if cell.font else False,
                                 color=cell.font.color if cell.font else None)


def _scale(ws, ref):
    ws.conditional_formatting.add(ref, ColorScaleRule(
        start_type="num", start_value=0.4, start_color="F4B183",
        mid_type="num", mid_value=0.7, mid_color="FFF2CC",
        end_type="num", end_value=1, end_color="A9D18E"))


def _chart_base(chart, title, ytitle=None, xtitle=None):
    chart.title = title
    chart.title.overlay = False
    chart.roundedCorners = False
    if chart.legend is not None:
        chart.legend.overlay = False
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    if ytitle:
        chart.y_axis.title = ytitle
        chart.y_axis.title.overlay = False
    if xtitle:
        chart.x_axis.title = xtitle
        chart.x_axis.title.overlay = False


def _ratio(num, den):
    return f'=IFERROR(({num})/({den}),"")'


def _filter_block(ws, cohorts, max_attempt, with_attempt=True):
    """Input cells for cohort (B3) and optionally attempt # (B4); criteria helpers in D3/D4."""
    ws["A3"], ws["B3"] = "Cohort filter", "All"
    ws["D3"] = '=IF($B$3="All","*",$B$3)'
    ws["C3"] = "criteria:"
    lists = {"N": ["All"] + cohorts}
    if with_attempt:
        ws["A4"], ws["B4"] = "Test # filter", "All"
        ws["D4"] = '=IF($B$4="All",">0",$B$4)'
        ws["C4"] = "criteria:"
        lists["O"] = ["All"] + list(range(1, max_attempt + 1))
    ws["N2"], ws["O2"] = "Cohort list", "Test # list"
    for col, items in lists.items():
        for i, v in enumerate(items, start=3):
            ws[f"{col}{i}"] = v
            ws[f"{col}{i}"].font = f_note
    for ref in ("B3", "B4") if with_attempt else ("B3",):
        ws[ref].font, ws[ref].fill = f_input, fill_input
    for ref in ("A3", "A4"):
        ws[ref].font = f_bold
    for ref in ("C3", "C4", "D3", "D4", "N2", "O2"):
        ws[ref].font = f_note
    dv = DataValidation(type="list", formula1=f"=$N$3:$N${2 + len(lists['N'])}", allow_blank=False)
    ws.add_data_validation(dv)
    dv.add("B3")
    if with_attempt:
        dv2 = DataValidation(type="list", formula1=f"=$O$3:$O${2 + len(lists['O'])}", allow_blank=False)
        ws.add_data_validation(dv2)
        dv2.add("B4")


def _dtnaive(v):
    return v.replace(tzinfo=None) if isinstance(v, dt.datetime) and v.tzinfo else v


# ---------------------------------------------------------------- build
def build_workbook(path: Path, store: Store, meta: dict, bank: dict) -> None:
    sections = meta["sections"]
    titles = {s["id"]: s["title"] for s in sections}
    parts = {int(k): v for k, v in meta["parts"].items()}

    attempts = sorted(store.attempts, key=lambda a: (a["submitted"], a["attempt_id"]))
    store.attempts[:] = attempts
    per_student: dict[str, int] = {}
    attempt_no: dict[str, int] = {}
    for a in attempts:
        per_student[a["email"]] = per_student.get(a["email"], 0) + 1
        attempt_no[a["attempt_id"]] = per_student[a["email"]]
    by_id = {a["attempt_id"]: a for a in attempts}
    cohorts = []
    for a in attempts:
        if a["cohort"] not in cohorts:
            cohorts.append(a["cohort"])
    max_attempt = max([5] + list(per_student.values()))

    if path.exists():
        wb = load_workbook(path)
        for name in GENERATED:
            if name in wb.sheetnames:
                del wb[name]
    else:
        wb = Workbook()
        wb.remove(wb.active)

    order = {name: i for i, name in enumerate(GENERATED)}
    sheets = {name: wb.create_sheet(name, order[name]) for name in GENERATED}

    _readme(sheets[S_README])
    _attempts(sheets[S_ATTEMPTS], attempts, attempt_no)
    _responses(sheets[S_RESPONSES], store.responses, by_id, attempt_no, titles, bank)
    _section_summary(sheets[S_SECTION], sections, parts, cohorts, max_attempt)
    _cohort_sheet(sheets[S_COHORT], sections, cohorts)
    _progress(sheets[S_PROGRESS], sections, cohorts, max_attempt)
    _students(sheets[S_STUDENT], sections, attempts, per_student)
    _items(sheets[S_ITEM], sections, store.responses, bank, titles)

    for ws in sheets.values():
        _font_all(ws)
    wb.calculation.fullCalcOnLoad = True
    wb.active = 0
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def _readme(ws):
    lines = [
        ("UCREW competency test: results workbook", f_title),
        ("", f_base),
        ("How this file is updated", f_bold),
        ("Run: python analytics/ingest.py <folder or files> and this workbook is updated in place.", f_base),
        ("Student exports (.json, .txt, or saved .eml emails) are read, new tests are added, duplicates are skipped.", f_base),
        ("", f_base),
        ("Sheets", f_bold),
        ("Section Summary: accuracy and self-reported 'how answered' by area. Use the yellow filters for cohort and test number.", f_base),
        ("By Cohort: accuracy by area for each cohort. Compare cohorts, or see how a cohort did on what you trained.", f_base),
        ("Progress: accuracy by test number (1st test, 2nd test...). This is the closest view of whether training is working.", f_base),
        ("Student Progress: each student's first vs latest test, and their latest result by area.", f_base),
        ("Item Analysis: how every question performs (too hard, too easy, suspicious key). Use it to fix the bank.", f_base),
        ("Attempts and Responses: the raw data. One row per test, and one row per answer.", f_base),
        ("", f_base),
        ("Rules", f_bold),
        ("Generated sheets are rebuilt on every run. Don't edit them; copy what you need to your own sheet (your sheets are kept).", f_base),
        ("Blue text on yellow = an input you can change (the filters). Everything else is a formula over Attempts and Responses.", f_base),
        ("Open notes by design: 'Looked it up' is a self-report. Accuracy when 'Knew it' is the best proxy for what was retained.", f_base),
        ("A question edited after students saw it gets a new Version. Item Analysis keeps old and new versions separate.", f_base),
        ("Student data: keep this file in a UofU-approved location. Do not commit it to the repository.", f_base),
    ]
    for i, (text, font) in enumerate(lines, start=1):
        ws.cell(row=i, column=1, value=text).font = font
    ws.column_dimensions["A"].width = 130


def _attempts(ws, attempts, attempt_no):
    ws.append(ATTEMPT_HEADERS)
    _style_header(ws, 1, len(ATTEMPT_HEADERS))
    for i, a in enumerate(attempts, start=2):
        ws.append([
            a["attempt_id"], a["name"], a["email"], a["cohort"], attempt_no[a["attempt_id"]],
            _dtnaive(a["started"]), _dtnaive(a["submitted"]), a["bank_version"],
            f"=COUNTIFS({S_RESPONSES}!$A:$A,$A{i})",
            f"=COUNTIFS({S_RESPONSES}!$A:$A,$A{i},{S_RESPONSES}!$M:$M,1)",
            f'=IFERROR(J{i}/I{i},"")',
            a["source"], _dtnaive(a["ingested"]),
        ])
        ws.cell(row=i, column=6).number_format = DATETIME
        ws.cell(row=i, column=7).number_format = DATETIME
        ws.cell(row=i, column=11).number_format = PCT
        ws.cell(row=i, column=13).number_format = DATETIME
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{L(len(ATTEMPT_HEADERS))}{max(2, len(attempts) + 1)}"
    _widths(ws, [38, 22, 28, 12, 10, 17, 17, 12, 10, 9, 10, 36, 17])


def _responses(ws, responses, by_id, attempt_no, titles, bank):
    ws.append(RESPONSE_HEADERS)
    _style_header(ws, 1, len(RESPONSE_HEADERS))
    q = bank["questions"]
    for r in responses:
        a = by_id.get(r["attempt_id"])
        if not a:
            continue
        known = q.get(r["question_id"])
        current = "Yes" if known and known["h"] == r["hash"] else ("No" if known else "Removed")
        ws.append([
            r["attempt_id"], a["email"], a["cohort"], attempt_no[r["attempt_id"]], _dtnaive(a["submitted"]),
            r["section_id"], titles.get(r["section_id"], r["section_id"]), r["question_id"], r["hash"], current,
            r["chosen"], r["correct_answer"], r["correct"], r["how"], r["seconds"], r["stem"],
            r.get("order", ""),
        ])
    for row in range(2, ws.max_row + 1):
        ws.cell(row=row, column=5).number_format = DATETIME
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{L(len(RESPONSE_HEADERS))}{max(2, ws.max_row)}"
    _widths(ws, [38, 28, 12, 9, 17, 15, 34, 12, 10, 10, 9, 10, 9, 13, 9, 70, 12])


def _section_summary(ws, sections, parts, cohorts, max_attempt):
    ws["A1"] = "Section summary"
    ws["A1"].font = f_title
    _filter_block(ws, cohorts, max_attempt)
    head = ["Part", "Area", "Answers", "Correct", "Accuracy", "Knew it", "Looked it up", "Guessed",
            "Accuracy when knew it", "Accuracy when looked up", "Avg seconds"]
    for c, h in enumerate(head, start=1):
        ws.cell(row=6, column=c, value=h)
    _style_header(ws, 6, len(head), 44)
    R = S_RESPONSES
    flt = f"{R}!$C:$C,$D$3,{R}!$D:$D,$D$4"
    first = 7
    for i, s in enumerate(sections):
        r = first + i
        base = f"{R}!$G:$G,$B{r},{flt}"
        ws.cell(row=r, column=1, value=parts[s["part"]])
        ws.cell(row=r, column=2, value=s["title"])
        ws.cell(row=r, column=3, value=f"=COUNTIFS({base})")
        ws.cell(row=r, column=4, value=f"=COUNTIFS({base},{R}!$M:$M,1)")
        ws.cell(row=r, column=5, value=_ratio(f"D{r}", f"C{r}"))
        for col, name in ((6, "Knew it"), (7, "Looked it up"), (8, "Guessed")):
            ws.cell(row=r, column=col, value=_ratio(f'COUNTIFS({base},{R}!$N:$N,"{name}")', f"C{r}"))
        ws.cell(row=r, column=9, value=_ratio(f'COUNTIFS({base},{R}!$M:$M,1,{R}!$N:$N,"Knew it")',
                                             f'COUNTIFS({base},{R}!$N:$N,"Knew it")'))
        ws.cell(row=r, column=10, value=_ratio(f'COUNTIFS({base},{R}!$M:$M,1,{R}!$N:$N,"Looked it up")',
                                              f'COUNTIFS({base},{R}!$N:$N,"Looked it up")'))
        ws.cell(row=r, column=11, value=f'=IFERROR(AVERAGEIFS({R}!$O:$O,{base}),"")')
    last = first + len(sections) - 1
    t = last + 1
    allf = f"{R}!$C:$C,$D$3,{R}!$D:$D,$D$4"
    ws.cell(row=t, column=2, value="All areas")
    ws.cell(row=t, column=3, value=f"=SUM(C{first}:C{last})")
    ws.cell(row=t, column=4, value=f"=SUM(D{first}:D{last})")
    ws.cell(row=t, column=5, value=_ratio(f"D{t}", f"C{t}"))
    for col, name in ((6, "Knew it"), (7, "Looked it up"), (8, "Guessed")):
        ws.cell(row=t, column=col, value=_ratio(f'COUNTIFS({allf},{R}!$N:$N,"{name}")', f"C{t}"))
    ws.cell(row=t, column=9, value=_ratio(f'COUNTIFS({allf},{R}!$M:$M,1,{R}!$N:$N,"Knew it")',
                                         f'COUNTIFS({allf},{R}!$N:$N,"Knew it")'))
    ws.cell(row=t, column=10, value=_ratio(f'COUNTIFS({allf},{R}!$M:$M,1,{R}!$N:$N,"Looked it up")',
                                          f'COUNTIFS({allf},{R}!$N:$N,"Looked it up")'))
    ws.cell(row=t, column=11, value=f'=IFERROR(AVERAGEIFS({R}!$O:$O,{allf}),"")')
    for c in range(1, 12):
        ws.cell(row=t, column=c).fill = fill_total
        ws.cell(row=t, column=c).font = f_bold
    for r in range(first, t + 1):
        for c in (5, 6, 7, 8, 9, 10):
            ws.cell(row=r, column=c).number_format = PCT
        ws.cell(row=r, column=11).number_format = "0"
    _scale(ws, f"E{first}:E{last}")
    ws.cell(row=t + 2, column=1,
            value="Accuracy when 'Knew it' is the best proxy for retained knowledge; 'Looked it up' answers reflect open-notes skill.").font = f_note
    chart = BarChart()
    chart.type = "bar"
    chart.style = 10
    _chart_base(chart, "Accuracy by area", "Accuracy")
    chart.add_data(Reference(ws, min_col=5, min_row=6, max_row=last), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=2, min_row=first, max_row=last))
    chart.y_axis.scaling.min, chart.y_axis.scaling.max = 0, 1
    chart.y_axis.number_format = "0%"
    chart.legend = None
    chart.x_axis.scaling.orientation = "maxMin"
    chart.height, chart.width = 9, 22
    ws.add_chart(chart, f"A{t + 4}")
    _widths(ws, [28, 46, 10, 10, 11, 10, 12, 10, 14, 14, 11, 3, 3, 12, 11])
    ws.freeze_panes = "C7"


def _cohort_sheet(ws, sections, cohorts):
    ws["A1"] = "Accuracy by cohort and area"
    ws["A1"].font = f_title
    ws["A2"] = "Cohort = the semester a student started at U-CREW. Each cell pools every test taken by that cohort."
    ws["A2"].font = f_note
    head = ["Cohort", "Students", "Tests", "Answers", "Overall"] + [s["title"] for s in sections]
    for c, h in enumerate(head, start=1):
        ws.cell(row=4, column=c, value=h)
    _style_header(ws, 4, len(head), 62)
    R = S_RESPONSES
    for i, co in enumerate(cohorts):
        r = 5 + i
        ws.cell(row=r, column=1, value=co)
        ws.cell(row=r, column=2, value=f"=SUMPRODUCT(({S_ATTEMPTS}!$D$2:$D${MAXROW}=$A{r})*({S_ATTEMPTS}!$E$2:$E${MAXROW}=1))")
        ws.cell(row=r, column=3, value=f"=COUNTIFS({S_ATTEMPTS}!$D:$D,$A{r})")
        ws.cell(row=r, column=4, value=f"=COUNTIFS({R}!$C:$C,$A{r})")
        ws.cell(row=r, column=5, value=_ratio(f"COUNTIFS({R}!$C:$C,$A{r},{R}!$M:$M,1)", f"D{r}"))
        ws.cell(row=r, column=5).number_format = PCT
        for j in range(len(sections)):
            col = 6 + j
            cl = L(col)
            ws.cell(row=r, column=col, value=_ratio(
                f"COUNTIFS({R}!$C:$C,$A{r},{R}!$G:$G,{cl}$4,{R}!$M:$M,1)",
                f"COUNTIFS({R}!$C:$C,$A{r},{R}!$G:$G,{cl}$4)"))
            ws.cell(row=r, column=col).number_format = PCT
    if cohorts:
        _scale(ws, f"E5:{L(len(head))}{4 + len(cohorts)}")
    else:
        ws["A5"] = "No data yet."
    _widths(ws, [14, 10, 8, 9, 10] + [16] * len(sections))
    ws.freeze_panes = "B5"


def _progress(ws, sections, cohorts, max_attempt):
    ws["A1"] = "Progress by test number"
    ws["A1"].font = f_title
    ws["A2"] = "Test 1 is each student's first test (their baseline). Later tests show change after training and experience."
    ws["A2"].font = f_note
    _filter_block(ws, cohorts, max_attempt, with_attempt=False)
    head = ["Test #", "Students", "Answers", "Overall"] + [s["title"] for s in sections]
    for c, h in enumerate(head, start=1):
        ws.cell(row=6, column=c, value=h)
    _style_header(ws, 6, len(head), 62)
    R = S_RESPONSES
    first = 7
    for n in range(1, max_attempt + 1):
        r = first + n - 1
        ws.cell(row=r, column=1, value=n)
        ws.cell(row=r, column=2, value=f"=COUNTIFS({S_ATTEMPTS}!$E:$E,$A{r},{S_ATTEMPTS}!$D:$D,$D$3)")
        ws.cell(row=r, column=3, value=f"=COUNTIFS({R}!$D:$D,$A{r},{R}!$C:$C,$D$3)")
        ws.cell(row=r, column=4, value=_ratio(f"COUNTIFS({R}!$D:$D,$A{r},{R}!$C:$C,$D$3,{R}!$M:$M,1)", f"C{r}"))
        ws.cell(row=r, column=4).number_format = PCT
        for j in range(len(sections)):
            col = 5 + j
            cl = L(col)
            ws.cell(row=r, column=col, value=_ratio(
                f"COUNTIFS({R}!$D:$D,$A{r},{R}!$C:$C,$D$3,{R}!$G:$G,{cl}$6,{R}!$M:$M,1)",
                f"COUNTIFS({R}!$D:$D,$A{r},{R}!$C:$C,$D$3,{R}!$G:$G,{cl}$6)"))
            ws.cell(row=r, column=col).number_format = PCT
    last = first + max_attempt - 1
    _scale(ws, f"D{first}:{L(len(head))}{last}")
    chart = LineChart()
    _chart_base(chart, "Overall accuracy by test number", "Accuracy", "Test #")
    chart.add_data(Reference(ws, min_col=4, min_row=6, max_row=last), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=first, max_row=last))
    chart.y_axis.scaling.min, chart.y_axis.scaling.max = 0, 1
    chart.y_axis.number_format = "0%"
    chart.legend = None
    chart.height, chart.width = 8, 16
    ws.add_chart(chart, f"A{last + 3}")
    _widths(ws, [14, 10, 9, 10] + [16] * len(sections))
    ws.column_dimensions["N"].width = 12
    ws.column_dimensions["O"].width = 11
    ws.freeze_panes = "B7"


def _students(ws, sections, attempts, per_student):
    ws["A1"] = "Student progress"
    ws["A1"].font = f_title
    ws["A2"] = "Latest-by-area columns use each student's most recent test. Share individual results with care."
    ws["A2"].font = f_note
    head = ["Name", "Email", "Cohort", "Tests", "First test", "Latest test", "First accuracy", "Latest accuracy",
            "Change (pts)"] + [s["title"] for s in sections]
    for c, h in enumerate(head, start=1):
        ws.cell(row=4, column=c, value=h)
    _style_header(ws, 4, len(head), 62)
    latest: dict[str, dict] = {}
    for a in attempts:
        latest[a["email"]] = a
    students = sorted(latest.values(), key=lambda a: (str(a["name"]).lower(), a["email"]))
    A, R = S_ATTEMPTS, S_RESPONSES
    for i, a in enumerate(students):
        r = 5 + i
        ws.cell(row=r, column=1, value=a["name"])
        ws.cell(row=r, column=2, value=a["email"])
        ws.cell(row=r, column=3, value=a["cohort"])
        ws.cell(row=r, column=4, value=f"=COUNTIFS({A}!$C:$C,$B{r})")
        ws.cell(row=r, column=5, value=f"=SUMIFS({A}!$G:$G,{A}!$C:$C,$B{r},{A}!$E:$E,1)")
        ws.cell(row=r, column=6, value=f"=SUMIFS({A}!$G:$G,{A}!$C:$C,$B{r},{A}!$E:$E,$D{r})")
        ws.cell(row=r, column=7, value=f"=SUMIFS({A}!$K:$K,{A}!$C:$C,$B{r},{A}!$E:$E,1)")
        ws.cell(row=r, column=8, value=f"=SUMIFS({A}!$K:$K,{A}!$C:$C,$B{r},{A}!$E:$E,$D{r})")
        ws.cell(row=r, column=9, value=f'=IF($D{r}>1,(H{r}-G{r})*100,"")')
        ws.cell(row=r, column=5).number_format = DATE
        ws.cell(row=r, column=6).number_format = DATE
        ws.cell(row=r, column=7).number_format = PCT
        ws.cell(row=r, column=8).number_format = PCT
        ws.cell(row=r, column=9).number_format = "+0;-0;0"
        for j in range(len(sections)):
            col = 10 + j
            cl = L(col)
            ws.cell(row=r, column=col, value=_ratio(
                f"COUNTIFS({R}!$B:$B,$B{r},{R}!$D:$D,$D{r},{R}!$G:$G,{cl}$4,{R}!$M:$M,1)",
                f"COUNTIFS({R}!$B:$B,$B{r},{R}!$D:$D,$D{r},{R}!$G:$G,{cl}$4)"))
            ws.cell(row=r, column=col).number_format = PCT
    if students:
        end = 4 + len(students)
        _scale(ws, f"G5:H{end}")
        _scale(ws, f"J5:{L(len(head))}{end}")
    else:
        ws["A5"] = "No data yet."
    _widths(ws, [22, 28, 12, 7, 12, 12, 10, 10, 10] + [16] * len(sections))
    ws.freeze_panes = "C5"


def _items(ws, sections, responses, bank, titles):
    ws["A1"] = "Item analysis"
    ws["A1"].font = f_title
    ws["A2"] = ("One row per question version. 'Picked A-D' counts the original option letters (options are shuffled for students). "
                "Flags: fewer than 5 answers; under 30% correct (check the key or wording); over 95% correct (too easy to be informative).")
    ws["A2"].font = f_note
    head = ["Question ID", "Version", "Current?", "Area", "Question", "Correct answer", "Times served", "Accuracy",
            "Knew it", "Looked it up", "Guessed", "Avg seconds", "Picked A", "Picked B", "Picked C", "Picked D", "Flag"]
    for c, h in enumerate(head, start=1):
        ws.cell(row=4, column=c, value=h)
    _style_header(ws, 4, len(head), 44)

    rows: list[tuple] = []
    seen = set()
    order = {s["id"]: i for i, s in enumerate(sections)}
    for qid, q in bank["questions"].items():
        rows.append((order.get(q["section"], 99), qid, q["h"], "Yes", q["section"], q["stem"], q["answer"]))
        seen.add((qid, q["h"]))
    for r in responses:
        key = (r["question_id"], r["hash"])
        if key in seen:
            continue
        seen.add(key)
        known = bank["questions"].get(r["question_id"])
        rows.append((order.get(r["section_id"], 99), r["question_id"], r["hash"], "Old version" if known else "Removed",
                     r["section_id"], r["stem"], r["correct_answer"]))
    rows.sort(key=lambda x: (x[0], x[1], x[3] != "Yes"))

    R = S_RESPONSES
    for i, (_, qid, h, cur, sec, stem, ans) in enumerate(rows):
        r = 5 + i
        base = f"{R}!$H:$H,$A{r},{R}!$I:$I,$B{r}"
        vals = [qid, h, cur, titles.get(sec, sec), stem, ans,
                f"=COUNTIFS({base})",
                _ratio(f"COUNTIFS({base},{R}!$M:$M,1)", f"G{r}"),
                _ratio(f'COUNTIFS({base},{R}!$N:$N,"Knew it")', f"G{r}"),
                _ratio(f'COUNTIFS({base},{R}!$N:$N,"Looked it up")', f"G{r}"),
                _ratio(f'COUNTIFS({base},{R}!$N:$N,"Guessed")', f"G{r}"),
                f'=IFERROR(AVERAGEIFS({R}!$O:$O,{base}),"")']
        for k, letter in enumerate("ABCD"):
            vals.append(f'=COUNTIFS({base},{R}!$K:$K,"{letter}")')
        vals.append(f'=IF(G{r}=0,"Not served yet",IF(G{r}<5,"Few answers",IF(H{r}<0.3,"Check key or wording",IF(H{r}>0.95,"Very easy",""))))')
        for c, v in enumerate(vals, start=1):
            ws.cell(row=r, column=c, value=v)
        for c in (8, 9, 10, 11):
            ws.cell(row=r, column=c).number_format = PCT
        ws.cell(row=r, column=12).number_format = "0"
    end = 4 + len(rows)
    if rows:
        _scale(ws, f"H5:H{end}")
        ws.conditional_formatting.add(f"Q5:Q{end}", FormulaRule(
            formula=['AND($Q5<>"",$Q5<>"Not served yet",$Q5<>"Few answers")'], fill=PatternFill("solid", bgColor="FBEADB")))
    ws.auto_filter.ref = f"A4:{L(len(head))}{max(5, end)}"
    _widths(ws, [12, 10, 11, 30, 70, 9, 9, 10, 9, 11, 9, 9, 9, 9, 9, 9, 22])
    ws.freeze_panes = "B5"
