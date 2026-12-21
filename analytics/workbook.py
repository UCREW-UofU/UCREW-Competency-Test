"""Reads and writes the UCREW results workbook.

Raw data = the 'Attempts' and 'Responses' sheets (one row per test / per answer).
Everything else is generated each run and is made of live Excel formulas over
those two sheets, so charts and tables recalculate if you edit or add data.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, LineChart, Reference, Series
from openpyxl.chart.marker import Marker
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.formatting.rule import ColorScaleRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.utils.units import pixels_to_EMU
from openpyxl.worksheet.datavalidation import DataValidation

FLAG_NAMES = {"k": "Knew it", "l": "Looked it up", "g": "Guessed"}

S_README = "README"
S_SECTION = "Section Summary"
S_COHORT = "By Cohort"
S_PROGRESS = "Progress"
S_TRENDS = "Trends"
S_STUDENT = "Student Progress"
S_ITEM = "Item Analysis"
S_ATTEMPTS = "Attempts"
S_RESPONSES = "Responses"
GENERATED = [S_README, S_SECTION, S_COHORT, S_PROGRESS, S_TRENDS, S_STUDENT, S_ITEM, S_ATTEMPTS, S_RESPONSES]

ATTEMPT_HEADERS = ["Attempt ID", "Name", "Email", "Cohort", "Attempt #", "Started (UTC)", "Submitted (UTC)",
                   "Bank version", "Questions", "Correct", "Accuracy", "Source", "Ingested (UTC)"]
RESPONSE_HEADERS = ["Attempt ID", "Email", "Cohort", "Attempt #", "Submitted (UTC)", "Area ID", "Area",
                    "Question ID", "Version", "Current version?", "Chosen", "Correct answer", "Correct",
                    "How answered", "Seconds", "Question", "Option order"]

# Theme: the same colors as the student site (site/css/styles.css) and the official U-CREW logo.
FONT = "Arial"
TITLE_FONT = "Georgia"  # the site's heading font is a serif; Georgia is its fallback
CRIMSON = "BE0000"
INK = "394141"
MUTED = "5D6C6C"
RULE = "D3D9D9"
PAPER = "EEF0F0"
LOGO = Path(__file__).resolve().parent / "assets" / "ucrew-logo.png"
LOGO_H = 42  # px; the PNG is 700x159
f_base = Font(name=FONT, size=10)
f_bold = Font(name=FONT, size=10, bold=True)
f_head = Font(name=FONT, size=10, bold=True, color="FFFFFF")
f_title = Font(name=TITLE_FONT, size=16, bold=True, color=INK)
f_section = Font(name=TITLE_FONT, size=12, bold=True, color=INK)
f_note = Font(name=FONT, size=9, italic=True, color=MUTED)
f_input = Font(name=FONT, size=10, color="0000FF", bold=True)
fill_head = PatternFill("solid", fgColor=CRIMSON)
fill_input = PatternFill("solid", fgColor="FFFF00")
fill_total = PatternFill("solid", fgColor=PAPER)
TAB_COLORS = {"analysis": CRIMSON, "readme": INK, "data": "8A9696"}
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


LEGACY_WORKBOOK_NAME = "UCREW_Competency_Results.xlsx"
WORKBOOK_NAME = "UCREW_Skills_Challenge_Results.xlsx"


def adopt_legacy_workbook(path: Path) -> None:
    """The workbook used to be called UCREW_Competency_Results.xlsx. If that file is
    still there and the new one is not, rename it so no results are orphaned."""
    old = path.with_name(LEGACY_WORKBOOK_NAME)
    if path.name == WORKBOOK_NAME and not path.exists() and old.exists():
        old.rename(path)
        print(f"Renamed {old.name} to {path.name} (same data, new brand name).")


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
            if cell.font is None or cell.font.name not in (FONT, TITLE_FONT):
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


# ---------------------------------------------------------------- brand
_logo_warned = False


def _add_logo(ws) -> bool:
    """Put the U-CREW logo in A1. Returns False (and writes nothing) if the logo or Pillow is missing."""
    if not LOGO.exists():
        return False
    try:
        from openpyxl.drawing.image import Image
        from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
        from openpyxl.drawing.xdr import XDRPositiveSize2D
        img = Image(str(LOGO))
    except ImportError:  # no Pillow: the sheet just gets a text title
        global _logo_warned
        if not _logo_warned:
            print("Note: the logo needs Pillow. Run: pip install -r requirements.txt")
            _logo_warned = True
        return False
    w = round(LOGO_H * img.width / img.height)
    img.width, img.height = w, LOGO_H
    img.anchor = OneCellAnchor(_from=AnchorMarker(col=0, row=0, colOff=pixels_to_EMU(6), rowOff=pixels_to_EMU(2)),
                               ext=XDRPositiveSize2D(pixels_to_EMU(w), pixels_to_EMU(LOGO_H)))
    ws.add_image(img)
    ws.row_dimensions[1].height = 34
    ws.column_dimensions["A"].width = max(ws.column_dimensions["A"].width or 0, 27)  # the logo fits inside column A
    return True


def _rule(ws, ncols):
    """The site's top bar has a thick Utah-red rule under it."""
    for c in range(1, ncols + 1):
        ws.cell(row=1, column=c).border = Border(bottom=Side(style="thick", color=CRIMSON))


def _brand(ws, ncols=18):
    """Logo in A1, the sheet title beside it in B1, red rule under the row (like the site's top bar)."""
    title = ws["A1"].value
    has_logo = _add_logo(ws)
    if has_logo:
        ws["A1"] = None
        cell = ws["B1"]
        cell.alignment = Alignment(vertical="center", indent=1)
    else:
        cell = ws["A1"]
        cell.alignment = Alignment(vertical="center")
        ws.row_dimensions[1].height = 28
    cell.value = title
    cell.font = f_title
    _rule(ws, ncols)
    ws.sheet_properties.tabColor = TAB_COLORS["analysis"]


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
    _trends(sheets[S_TRENDS], sections, attempts, store.responses, attempt_no, by_id, cohorts)
    _students(sheets[S_STUDENT], sections, attempts, per_student)
    _items(sheets[S_ITEM], sections, store.responses, bank, titles)

    for name in (S_SECTION, S_COHORT, S_PROGRESS, S_TRENDS, S_STUDENT, S_ITEM):
        _brand(sheets[name], 14 if name == S_TRENDS else 18)
    sheets[S_README].sheet_properties.tabColor = TAB_COLORS["readme"]
    for name in (S_ATTEMPTS, S_RESPONSES):
        sheets[name].sheet_properties.tabColor = TAB_COLORS["data"]
    for ws in sheets.values():
        _font_all(ws)
    wb.calculation.fullCalcOnLoad = True
    wb.active = 0
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def _readme(ws):
    lines = [
        ("", f_base),
        ("", f_base),
        ("UCREW skills challenge: results workbook", f_title),
        ("", f_base),
        ("How this file is updated", f_bold),
        ("Run: python analytics/ingest.py <folder or files> and this workbook is updated in place.", f_base),
        ("Student exports (.json, .txt, or saved .eml emails) are read, new tests are added, duplicates are skipped.", f_base),
        ("", f_base),
        ("Sheets", f_bold),
        ("Section Summary: accuracy and self-reported 'how answered' by area. Use the yellow filters for cohort and test number.", f_base),
        ("By Cohort: accuracy by area for each cohort. Compare cohorts, or see how a cohort did on what you trained.", f_base),
        ("Progress: accuracy by test number (1st test, 2nd test...). This is the closest view of whether training is working.", f_base),
        ("Trends: bar charts of accuracy by area for each semester and each cohort (and the change between cohorts), plus line charts over time, by test number, by area and for every student. Yellow cells pick the area and which tests count.", f_base),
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
    ws.sheet_view.showGridLines = False
    if _add_logo(ws):
        ws.row_dimensions[1].height = 34
        _rule(ws, 1)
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
    chart.series[0].graphicalProperties = GraphicalProperties(solidFill=CRIMSON)
    chart.series[0].graphicalProperties.line.solidFill = CRIMSON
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
    _style_series(chart.series[0], CRIMSON, width_pt=3, size=7)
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


# ---------------------------------------------------------------- trends
SERIES_COLORS = ["394141", "0B5CAD", "A64B00", "17704F", "7A3E9D", "B38600", "008C95", "C2185B", "6D4C41"]
CHART_COHORTS = 7        # the chart shows the most recent cohorts; the table keeps all of them
CHART_ROWS = 19          # rows reserved for a chart (default row height 20 px)
LIST_COL = 30            # column AD holds the area dropdown list
MIN_TESTS = 5            # months with fewer tests are shown grey: too few to read much into


def _style_series(s, color, width_pt=1.75, marker=True, size=6, dash=None):
    s.smooth = False
    s.graphicalProperties = GraphicalProperties()
    s.graphicalProperties.line.solidFill = color
    s.graphicalProperties.line.width = int(width_pt * 12700)
    if dash:
        s.graphicalProperties.line.dashStyle = dash
    if marker:
        s.marker = Marker(symbol="circle", size=size)
        s.marker.graphicalProperties = GraphicalProperties(solidFill=color)
        s.marker.graphicalProperties.line.solidFill = color
    else:
        s.marker = Marker(symbol="none")


def _trend_chart(ws, title, ytitle, xtitle, anchor, ymin=0.2, legend=True, width=27, height=9.2):
    ch = LineChart()
    _chart_base(ch, title, ytitle, xtitle)
    ch.y_axis.scaling.min, ch.y_axis.scaling.max = ymin, 1
    ch.y_axis.majorUnit = 0.1
    ch.y_axis.number_format = "0%"
    ch.x_axis.auto = False
    ch.display_blanks = "gap"
    ch.width, ch.height = width, height
    if legend:
        ch.legend.position = "b"
    else:
        ch.legend = None
    ws.add_chart(ch, anchor)
    return ch


def _col_series(ws, col, hdr, last, color, **kw):
    s = Series(Reference(ws, min_col=col, min_row=hdr + 1, max_row=last), title=str(ws.cell(row=hdr, column=col).value))
    _style_series(s, color, **kw)
    return s


def _cats(ch, ref):
    """Set the x labels on every series (must run after the series are added)."""
    for s in ch.series:
        s.cat = None
    ch.set_categories(ref)


def _trend_head(ws, row, title, note):
    ws.cell(row=row, column=1, value=title).font = f_section
    ws.cell(row=row + 1, column=1, value=note).font = f_note


def _trend_table_style(ws, hdr, last, ncols, first_val_col, head_height=34, scale=True):
    _style_header(ws, hdr, ncols, head_height)
    for c in range(2, ncols + 1):
        ws.cell(row=hdr, column=c).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for r in range(hdr + 1, last + 1):
        for c in range(1, ncols + 1):
            cell = ws.cell(row=r, column=c)
            cell.border = Border(bottom=Side(style="thin", color=RULE))
            if c >= 2:
                cell.alignment = Alignment(horizontal="center")
    for r in range(hdr + 1, last + 1):
        for c in range(first_val_col, ncols + 1):
            ws.cell(row=r, column=c).number_format = PCT
    if last > hdr and scale:
        _scale(ws, f"{L(first_val_col)}{hdr + 1}:{L(ncols)}{last}")


def _grey_small(ws, hdr, last, ncols, tests_col):
    """Rows built on fewer than MIN_TESTS tests are shown grey italic."""
    ws.conditional_formatting.add(f"A{hdr + 1}:{L(ncols)}{last}", FormulaRule(
        formula=[f"${tests_col}{hdr + 1}<{MIN_TESTS}"], font=Font(italic=True, color="8A9696")))


def _trends(ws, sections, attempts, responses, attempt_no, by_id, cohorts):
    ws["A1"] = "Trends over time"
    ws.sheet_view.showGridLines = False
    A, R = S_ATTEMPTS, S_RESPONSES
    if not attempts:
        ws["A3"] = "No data yet. Ingest some student exports and the trend charts appear here."
        ws["A3"].font = f_note
        return

    used = {r["section_id"] for r in responses}
    areas = [s for s in sections if s["id"] in used]
    sub = {a["attempt_id"]: _dtnaive(a["submitted"]) for a in attempts}
    months = sorted({(d.year, d.month) for d in sub.values()})
    max_n = max(attempt_no.values())
    cohort_month = {(a["cohort"], sub[a["attempt_id"]].year, sub[a["attempt_id"]].month) for a in attempts}
    cohort_test = {(a["cohort"], attempt_no[a["attempt_id"]]) for a in attempts}
    area_month = set()
    for r in responses:
        if r["attempt_id"] in sub:
            d = sub[r["attempt_id"]]
            area_month.add((r["section_id"], d.year, d.month))
    chart_cohorts = cohorts[-CHART_COHORTS:]

    ws["A2"] = ("Every point pools all answers behind it. A cohort is the semester a student started. "
                "Gaps are real: that cohort took no test then. All times are UTC.")
    ws["A2"].font = f_note

    # ---- area selector (drives charts 1 and 2)
    ws["A3"], ws["B3"] = "Area (charts 4 and 5)", "All areas"
    ws["A3"].font = f_bold
    ws.merge_cells("B3:E3")
    for c in range(2, 6):
        ws.cell(row=3, column=c).fill = fill_input
    ws["B3"].font = f_input
    ws["B3"].alignment = Alignment(horizontal="left")
    ws["G3"] = '=IF($B$3="All areas","*",$B$3)'
    ws["F3"] = "criteria:"
    ws["F3"].font = ws["G3"].font = f_note
    ws.cell(row=2, column=LIST_COL, value="Area list").font = f_note
    for i, v in enumerate(["All areas"] + [s["title"] for s in areas], start=3):
        ws.cell(row=i, column=LIST_COL, value=v).font = f_note
    dv = DataValidation(type="list", formula1=f"=${L(LIST_COL)}$3:${L(LIST_COL)}${3 + len(areas)}", allow_blank=False)
    ws.add_data_validation(dv)
    dv.add("B3")
    AREA = "$G$3"

    # ---- tests selector (drives charts 1 to 3)
    tests_list = ["All tests"] + [f"Test {n}" for n in range(1, max_n + 1)]
    ws["A4"], ws["B4"] = "Tests included (charts 1 to 3)", "All tests"
    ws["A4"].font = f_bold
    ws.merge_cells("B4:E4")
    for c in range(2, 6):
        ws.cell(row=4, column=c).fill = fill_input
    ws["B4"].font = f_input
    ws["B4"].alignment = Alignment(horizontal="left")
    ws["G4"] = '=IF($B$4="All tests",">0",VALUE(MID($B$4,6,3)))'
    ws["F4"] = "criteria:"
    ws["F4"].font = ws["G4"].font = f_note
    ws.cell(row=2, column=LIST_COL + 1, value="Tests list").font = f_note
    for i, v in enumerate(tests_list, start=3):
        ws.cell(row=i, column=LIST_COL + 1, value=v).font = f_note
    dv2 = DataValidation(type="list", formula1=f"=${L(LIST_COL + 1)}$3:${L(LIST_COL + 1)}${2 + len(tests_list)}", allow_blank=False)
    ws.add_data_validation(dv2)
    dv2.add("B4")

    row = _term_blocks(ws, 6, areas, attempts, sub, cohorts, max_n)

    # ---- 4. accuracy by month
    _trend_head(ws, row, "4. Accuracy by month", "Tests submitted in each month. Grey italic rows have fewer than "
                f"{MIN_TESTS} tests, so read them loosely.")
    ch1_at, hdr = f"A{row + 2}", row + 2 + CHART_ROWS
    head = ["Month", "Tests", "All students"] + cohorts
    for c, h in enumerate(head, start=1):
        ws.cell(row=hdr, column=c, value=h)
    for i, (y, m) in enumerate(months):
        r = hdr + 1 + i
        ws.cell(row=r, column=1, value=dt.date(y, m, 1)).number_format = "mmm yyyy"
        win = f'">="&$A{r}', f'"<"&EDATE($A{r},1)'
        ws.cell(row=r, column=2, value=f'=COUNTIFS({A}!$G:$G,{win[0]},{A}!$G:$G,{win[1]})')
        base = f"{R}!$E:$E,{win[0]},{R}!$E:$E,{win[1]},{R}!$G:$G,{AREA}"
        ws.cell(row=r, column=3, value=_ratio(f"COUNTIFS({base},{R}!$M:$M,1)", f"COUNTIFS({base})"))
        for j, co in enumerate(cohorts):
            if (co, y, m) in cohort_month:
                b2 = f"{base},{R}!$C:$C,{L(4 + j)}${hdr}"
                ws.cell(row=r, column=4 + j, value=_ratio(f"COUNTIFS({b2},{R}!$M:$M,1)", f"COUNTIFS({b2})"))
    last = hdr + len(months)
    _trend_table_style(ws, hdr, last, len(head), 3)
    for r in range(hdr + 1, last + 1):
        ws.cell(row=r, column=1).alignment = Alignment(horizontal="left")
    _grey_small(ws, hdr, last, len(head), "B")
    ch = _trend_chart(ws, "4. Accuracy by month", "Accuracy", "Month tests were submitted", ch1_at)
    ch.x_axis.number_format = "mmm yyyy"
    ch.series.append(_col_series(ws, 3, hdr, last, CRIMSON, width_pt=3, size=7))
    for k, co in enumerate(chart_cohorts):
        ch.series.append(_col_series(ws, 4 + cohorts.index(co), hdr, last, SERIES_COLORS[k % len(SERIES_COLORS)],
                                     width_pt=1.5, size=5))
    _cats(ch, Reference(ws, min_col=1, min_row=hdr + 1, max_row=last))

    # ---- 2. accuracy by test number, one line per cohort
    row = last + 3
    _trend_head(ws, row, "5. Accuracy by test number", "Test 1 is each student's first test. Lines that climb are cohorts "
                "improving as they train; compare their starting points too.")
    ch2_at, hdr = f"A{row + 2}", row + 2 + CHART_ROWS
    head = ["Test #", "Tests", "All students"] + cohorts
    for c, h in enumerate(head, start=1):
        ws.cell(row=hdr, column=c, value=h)
    for n in range(1, max_n + 1):
        r = hdr + n
        ws.cell(row=r, column=1, value=n)
        ws.cell(row=r, column=2, value=f"=COUNTIFS({A}!$E:$E,$A{r})")
        base = f"{R}!$D:$D,$A{r},{R}!$G:$G,{AREA}"
        ws.cell(row=r, column=3, value=_ratio(f"COUNTIFS({base},{R}!$M:$M,1)", f"COUNTIFS({base})"))
        for j, co in enumerate(cohorts):
            if (co, n) in cohort_test:
                b2 = f"{base},{R}!$C:$C,{L(4 + j)}${hdr}"
                ws.cell(row=r, column=4 + j, value=_ratio(f"COUNTIFS({b2},{R}!$M:$M,1)", f"COUNTIFS({b2})"))
    last = hdr + max_n
    _trend_table_style(ws, hdr, last, len(head), 3)
    for r in range(hdr + 1, last + 1):
        ws.cell(row=r, column=1).alignment = Alignment(horizontal="left")
    _grey_small(ws, hdr, last, len(head), "B")
    ch = _trend_chart(ws, "5. Accuracy by test number", "Accuracy", "Test #", ch2_at)
    ch.series.append(_col_series(ws, 3, hdr, last, CRIMSON, width_pt=3, size=7))
    for k, co in enumerate(chart_cohorts):
        ch.series.append(_col_series(ws, 4 + cohorts.index(co), hdr, last, SERIES_COLORS[k % len(SERIES_COLORS)],
                                     width_pt=1.5, size=5))
    _cats(ch, Reference(ws, min_col=1, min_row=hdr + 1, max_row=last))

    # ---- 3. every area over time (all students)
    row = last + 3
    _trend_head(ws, row, "6. Each area by month (all students)", "Which areas are rising, and which stay weak. "
                "Dashed lines are the areas past the ninth.")
    ch3_at, hdr = f"A{row + 2}", row + 2 + CHART_ROWS
    head = ["Month", "Tests"] + [s["title"] for s in areas]
    for c, h in enumerate(head, start=1):
        ws.cell(row=hdr, column=c, value=h)
    for i, (y, m) in enumerate(months):
        r = hdr + 1 + i
        ws.cell(row=r, column=1, value=dt.date(y, m, 1)).number_format = "mmm yyyy"
        win = f'">="&$A{r}', f'"<"&EDATE($A{r},1)'
        ws.cell(row=r, column=2, value=f'=COUNTIFS({A}!$G:$G,{win[0]},{A}!$G:$G,{win[1]})')
        for j, s_ in enumerate(areas):
            if (s_["id"], y, m) in area_month:
                b = f"{R}!$E:$E,{win[0]},{R}!$E:$E,{win[1]},{R}!$G:$G,{L(3 + j)}${hdr}"
                ws.cell(row=r, column=3 + j, value=_ratio(f"COUNTIFS({b},{R}!$M:$M,1)", f"COUNTIFS({b})"))
    last = hdr + len(months)
    _trend_table_style(ws, hdr, last, len(head), 3, head_height=76)
    for r in range(hdr + 1, last + 1):
        ws.cell(row=r, column=1).alignment = Alignment(horizontal="left")
    _grey_small(ws, hdr, last, len(head), "B")
    ch = _trend_chart(ws, "6. Accuracy by area and month", "Accuracy", "Month tests were submitted", ch3_at, ymin=0)
    ch.x_axis.number_format = "mmm yyyy"
    for j in range(len(areas)):
        ch.series.append(_col_series(ws, 3 + j, hdr, last, SERIES_COLORS[j % len(SERIES_COLORS)], width_pt=1.75,
                                     size=5, dash="dash" if j >= len(SERIES_COLORS) else None))
    _cats(ch, Reference(ws, min_col=1, min_row=hdr + 1, max_row=last))

    # ---- 4. how students answered, by test number
    row = last + 3
    _trend_head(ws, row, "7. How students answered, by test number",
                "Training working shows as 'Knew it' rising while 'Looked it up' and 'Guessed' fall. Self-reported.")
    ch4_at, hdr = f"A{row + 2}", row + 2 + CHART_ROWS
    head = ["Test #", "Answers", "Knew it", "Looked it up", "Guessed"]
    for c, h in enumerate(head, start=1):
        ws.cell(row=hdr, column=c, value=h)
    for n in range(1, max_n + 1):
        r = hdr + n
        ws.cell(row=r, column=1, value=n)
        ws.cell(row=r, column=2, value=f"=COUNTIFS({R}!$D:$D,$A{r})")
        for c, name in ((3, "Knew it"), (4, "Looked it up"), (5, "Guessed")):
            ws.cell(row=r, column=c, value=_ratio(f'COUNTIFS({R}!$D:$D,$A{r},{R}!$N:$N,"{name}")', f"$B{r}"))
    last = hdr + max_n
    _trend_table_style(ws, hdr, last, len(head), 3, scale=False)
    for r in range(hdr + 1, last + 1):
        ws.cell(row=r, column=1).alignment = Alignment(horizontal="left")
    ch = _trend_chart(ws, "7. How students answered", "Share of answers", "Test #", ch4_at, ymin=0, width=20)
    for c, color in ((3, "17704F"), (4, "0B5CAD"), (5, "A64B00")):
        ch.series.append(_col_series(ws, c, hdr, last, color, width_pt=2.25, size=6))
    _cats(ch, Reference(ws, min_col=1, min_row=hdr + 1, max_row=last))

    # ---- 5. every student
    row = last + 3
    _trend_head(ws, row, "8. Every student, test by test",
                "Each grey line is one student; the red line is the average of all students. "
                "A lone dot is a student with one test so far.")
    ch5_at, hdr = f"A{row + 2}", row + 2 + CHART_ROWS
    latest: dict[str, dict] = {}
    for a in attempts:
        latest[a["email"]] = a
    students = sorted(latest.values(), key=lambda a: (str(a["name"]).lower(), a["email"]))
    names = [str(a["name"]) for a in students]
    head = ["Student", "Email", "Cohort"] + [f"Test {n}" for n in range(1, max_n + 1)]
    for c, h in enumerate(head, start=1):
        ws.cell(row=hdr, column=c, value=h)
    ntests = {e: 0 for e in latest}
    for a in attempts:
        ntests[a["email"]] += 1
    r0 = hdr + 1
    ws.cell(row=r0, column=1, value="All students (average)")
    for n in range(1, max_n + 1):
        ws.cell(row=r0, column=3 + n, value=_ratio(f"COUNTIFS({R}!$D:$D,{n},{R}!$M:$M,1)", f"COUNTIFS({R}!$D:$D,{n})"))
    for i, a in enumerate(students):
        r = r0 + 1 + i
        label = a["name"] if names.count(str(a["name"])) == 1 else f"{a['name']} ({a['email']})"
        ws.cell(row=r, column=1, value=label)
        ws.cell(row=r, column=2, value=a["email"])
        ws.cell(row=r, column=3, value=a["cohort"])
        for n in range(1, ntests[a["email"]] + 1):
            ws.cell(row=r, column=3 + n, value=f"=SUMIFS({A}!$K:$K,{A}!$C:$C,$B{r},{A}!$E:$E,{n})")
    last = r0 + len(students)
    _trend_table_style(ws, hdr, last, len(head), 4)
    for r in range(hdr + 1, last + 1):
        ws.cell(row=r, column=2).alignment = Alignment(horizontal="left")
        ws.cell(row=r, column=3).alignment = Alignment(horizontal="left")
    for c in range(1, len(head) + 1):
        ws.cell(row=r0, column=c).font = f_bold
        ws.cell(row=r0, column=c).fill = fill_total
    ch = _trend_chart(ws, "8. Every student, test by test (grey) and the average (red)", "Accuracy", "Test #", ch5_at,
                      ymin=0, legend=False)
    for i in range(len(students)):
        r = r0 + 1 + i
        s_ = Series(Reference(ws, min_col=4, max_col=3 + max_n, min_row=r, max_row=r), title=str(students[i]["name"]))
        _style_series(s_, "AEB8B8", width_pt=1, size=4)
        ch.series.append(s_)
    avg = Series(Reference(ws, min_col=4, max_col=3 + max_n, min_row=r0, max_row=r0), title="All students (average)")
    _style_series(avg, CRIMSON, width_pt=3.5, size=8)
    ch.series.append(avg)
    _cats(ch, Reference(ws, min_col=4, max_col=3 + max_n, min_row=hdr, max_row=hdr))

    for c, w in enumerate([27, 28, 14] + [13] * 15, start=1):
        ws.column_dimensions[L(c)].width = w
    ws.column_dimensions[L(LIST_COL)].width = 24
    ws.column_dimensions[L(LIST_COL + 1)].width = 14


# ---------------------------------------------------------------- semester / cohort bar charts
TERM_NAMES = ["Spring", "Summer", "Fall"]
TERM_START_MONTH = (1, 6, 8)  # same cut-offs as the site's cohort list: Spring to May, Summer Jun-Jul, Fall Aug-Dec
BAR_ROWS = 23                 # rows reserved above a bar chart's table
BAR_SERIES = 8                # bars per cluster; the tables keep every semester and cohort
GREY_TXT = "8A9696"


def _term_of(d) -> tuple[int, int]:
    return d.year, (0 if d.month <= 5 else 1 if d.month <= 7 else 2)


def _term_label(k) -> str:
    return f"{TERM_NAMES[k[1]]} {k[0]}"


def _term_bounds(k):
    start = dt.date(k[0], TERM_START_MONTH[k[1]], 1)
    end = dt.date(k[0] + 1, 1, 1) if k[1] == 2 else dt.date(k[0], TERM_START_MONTH[k[1] + 1], 1)
    return start, end


def _cohort_order(cohorts: list[str]) -> list[str]:
    """Oldest first. Labels like 'Fall 2025' sort by date; anything else keeps its order, after them."""
    def key(item):
        i, c = item
        m = re.fullmatch(r"\s*(Spring|Summer|Fall)\s+(\d{4})\s*", str(c), re.I)
        return (0, int(m.group(2)), TERM_NAMES.index(m.group(1).title()), i) if m else (1, 0, 0, i)
    return [c for _, c in sorted(enumerate(cohorts), key=key)]


def _ramp(n: int, old: str = "BFC8C8", new: str = CRIMSON) -> list[str]:
    """Oldest grey to newest crimson, so the newest bar in each cluster stands out."""
    if n <= 1:
        return [new]
    a, b = [int(old[i:i + 2], 16) for i in (0, 2, 4)], [int(new[i:i + 2], 16) for i in (0, 2, 4)]
    return ["%02X%02X%02X" % tuple(round(a[j] + (b[j] - a[j]) * i / (n - 1)) for j in range(3)) for i in range(n)]


def _bar_chart(ws, title, ytitle, anchor, signed=False, width=31, height=11):
    ch = BarChart()
    ch.type, ch.grouping = "col", "clustered"
    _chart_base(ch, title, ytitle, None)
    ch.gapWidth, ch.overlap = 60, 0
    ch.width, ch.height = width, height
    ch.legend.position = "b"
    if signed:
        ch.y_axis.number_format = '+0;-0;0'
        ch.x_axis.tickLblPos = "low"  # keep the area names at the bottom when bars go negative
    else:
        ch.y_axis.scaling.min, ch.y_axis.scaling.max = 0, 1
        ch.y_axis.majorUnit = 0.1
        ch.y_axis.number_format = "0%"
    ws.add_chart(ch, anchor)
    return ch


def _bar_series(ws, col, first, last, title, color):
    s = Series(Reference(ws, min_col=col, min_row=first, max_row=last), title=str(title))
    s.graphicalProperties = GraphicalProperties(solidFill=color)
    s.graphicalProperties.line.solidFill = color
    s.invertIfNegative = False
    return s


def _bar_table_style(ws, hdr, first, last, ncols, fmt, tests_row=None):
    _style_header(ws, hdr, ncols, 34)
    for c in range(2, ncols + 1):
        ws.cell(row=hdr, column=c).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for r in range(hdr + 1, last + 1):
        for c in range(1, ncols + 1):
            cell = ws.cell(row=r, column=c)
            cell.border = Border(bottom=Side(style="thin", color=RULE))
            if c >= 2:
                cell.alignment = Alignment(horizontal="center")
    for r in range(first, last + 1):
        for c in range(2, ncols + 1):
            ws.cell(row=r, column=c).number_format = fmt
        ws.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="center")
        if len(str(ws.cell(row=r, column=1).value)) > 30:
            ws.row_dimensions[r].height = 27
    for c in range(1, ncols + 1):  # the "All areas" row
        ws.cell(row=last, column=c).font = f_bold
        ws.cell(row=last, column=c).fill = fill_total
    if tests_row:
        for c in range(1, ncols + 1):
            ws.cell(row=tests_row, column=c).font = f_note
        ws.conditional_formatting.add(f"B{first}:{L(ncols)}{last}", FormulaRule(
            formula=[f"B${tests_row}<{MIN_TESTS}"], font=Font(italic=True, color=GREY_TXT)))


def _term_blocks(ws, row, areas, attempts, sub, cohorts, max_n) -> int:
    """Charts 1-3: accuracy per area by semester, by cohort, and the change between cohorts. Returns the next free row."""
    A, R, TESTS = S_ATTEMPTS, S_RESPONSES, "$G$4"
    labels = [s["title"] for s in areas] + ["All areas"]
    terms = sorted({_term_of(d) for d in sub.values()})
    ordered = _cohort_order(cohorts)

    def area_crit(r, label):
        return '"*"' if label == "All areas" else f"$A{r}"

    # ---- 1. by semester
    _trend_head(ws, row, "1. Accuracy by area and semester",
                "Each bar is the average accuracy of every test submitted in that semester (Spring to May, Summer Jun-Jul, "
                "Fall Aug-Dec). Grey italic columns have fewer than 5 tests.")
    at, hdr = f"A{row + 2}", row + 2 + BAR_ROWS
    heads = ["Area", "All semesters"] + [_term_label(t) for t in terms]
    for c, h in enumerate(heads, start=1):
        ws.cell(row=hdr, column=c, value=h)
    r_s, r_e, r_n = hdr + 1, hdr + 2, hdr + 3
    ws.cell(row=r_s, column=1, value="Semester starts")
    ws.cell(row=r_e, column=1, value="Next semester starts")
    ws.cell(row=r_n, column=1, value="Tests")
    ws.cell(row=r_n, column=2, value=f"=COUNTIFS({A}!$E:$E,{TESTS})")
    for j, t in enumerate(terms):
        col = 3 + j
        st, en = _term_bounds(t)
        ws.cell(row=r_s, column=col, value=st).number_format = "d mmm yyyy"
        ws.cell(row=r_e, column=col, value=en).number_format = "d mmm yyyy"
        ws.cell(row=r_n, column=col, value=f'=COUNTIFS({A}!$G:$G,">="&{L(col)}${r_s},{A}!$G:$G,"<"&{L(col)}${r_e},{A}!$E:$E,{TESTS})')
    first = hdr + 4
    for i, label in enumerate(labels):
        r = first + i
        ws.cell(row=r, column=1, value=label)
        base = f"{R}!$G:$G,{area_crit(r, label)},{R}!$D:$D,{TESTS}"
        ws.cell(row=r, column=2, value=_ratio(f"COUNTIFS({base},{R}!$M:$M,1)", f"COUNTIFS({base})"))
        for j in range(len(terms)):
            col = 3 + j
            b = f'{base},{R}!$E:$E,">="&{L(col)}${r_s},{R}!$E:$E,"<"&{L(col)}${r_e}'
            ws.cell(row=r, column=col, value=_ratio(f"COUNTIFS({b},{R}!$M:$M,1)", f"COUNTIFS({b})"))
    last = first + len(labels) - 1
    _bar_table_style(ws, hdr, first, last, len(heads), PCT, tests_row=r_n)
    for r in (r_s, r_e, r_n):
        for c in range(2, len(heads) + 1):
            ws.cell(row=r, column=c).alignment = Alignment(horizontal="center")
        ws.cell(row=r, column=1).alignment = Alignment(horizontal="left")
    ws.cell(row=r_n, column=2).number_format = "0"
    for j in range(len(terms)):
        ws.cell(row=r_n, column=3 + j).number_format = "0"
    _scale(ws, f"B{first}:{L(len(heads))}{last}")
    shown = list(range(len(terms)))[-BAR_SERIES:]
    ch = _bar_chart(ws, "1. Average accuracy by area, one bar per semester", "Accuracy", at)
    for color, j in zip(_ramp(len(shown)), shown):
        ch.series.append(_bar_series(ws, 3 + j, first, last, heads[2 + j], color))
    ch.set_categories(Reference(ws, min_col=1, min_row=first, max_row=last))

    # ---- 2. by cohort
    row = last + 3
    _trend_head(ws, row, "2. Accuracy by area and cohort",
                "Each bar is the average accuracy of one cohort (the semester students were onboarded). 'All tests' lets older cohorts' "
                "later, higher scores lift their average; pick 'Test 1' above to compare how each cohort started.")
    at, hdr2 = f"A{row + 2}", row + 2 + BAR_ROWS
    heads2 = ["Area", "All cohorts"] + ordered
    for c, h in enumerate(heads2, start=1):
        ws.cell(row=hdr2, column=c, value=h)
    r_n2 = hdr2 + 1
    ws.cell(row=r_n2, column=1, value="Tests")
    ws.cell(row=r_n2, column=2, value=f"=COUNTIFS({A}!$E:$E,{TESTS})")
    for j in range(len(ordered)):
        col = 3 + j
        ws.cell(row=r_n2, column=col, value=f"=COUNTIFS({A}!$D:$D,{L(col)}${hdr2},{A}!$E:$E,{TESTS})")
    first2 = hdr2 + 2
    for i, label in enumerate(labels):
        r = first2 + i
        ws.cell(row=r, column=1, value=label)
        base = f"{R}!$G:$G,{area_crit(r, label)},{R}!$D:$D,{TESTS}"
        ws.cell(row=r, column=2, value=_ratio(f"COUNTIFS({base},{R}!$M:$M,1)", f"COUNTIFS({base})"))
        for j in range(len(ordered)):
            col = 3 + j
            b = f"{base},{R}!$C:$C,{L(col)}${hdr2}"
            ws.cell(row=r, column=col, value=_ratio(f"COUNTIFS({b},{R}!$M:$M,1)", f"COUNTIFS({b})"))
    last2 = first2 + len(labels) - 1
    _bar_table_style(ws, hdr2, first2, last2, len(heads2), PCT, tests_row=r_n2)
    for c in range(2, len(heads2) + 1):
        ws.cell(row=r_n2, column=c).alignment = Alignment(horizontal="center")
        ws.cell(row=r_n2, column=c).number_format = "0"
    ws.cell(row=r_n2, column=1).alignment = Alignment(horizontal="left")
    _scale(ws, f"B{first2}:{L(len(heads2))}{last2}")
    shown = list(range(len(ordered)))[-BAR_SERIES:]
    ch = _bar_chart(ws, "2. Average accuracy by area, one bar per cohort", "Accuracy", at)
    for color, j in zip(_ramp(len(shown)), shown):
        ch.series.append(_bar_series(ws, 3 + j, first2, last2, heads2[2 + j], color))
    ch.set_categories(Reference(ws, min_col=1, min_row=first2, max_row=last2))
    row = last2 + 3

    # ---- 3. change between neighbouring cohorts
    if len(ordered) < 2:
        ws.cell(row=row, column=1, value="3. Change between cohorts: needs two or more cohorts with results.").font = f_section
        return row + 3
    _trend_head(ws, row, "3. Change in accuracy between cohorts (percentage points)",
                "Newer cohort minus the cohort before it, per area. Green: the newer cohort scored higher. "
                "'Newest vs oldest' compares the last cohort with the first.")
    at, hdr3 = f"A{row + 2}", row + 2 + BAR_ROWS
    heads3 = ["Area", "Newest vs oldest"] + [f"{ordered[j]} vs {ordered[j - 1]}" for j in range(1, len(ordered))]
    for c, h in enumerate(heads3, start=1):
        ws.cell(row=hdr3, column=c, value=h)
    first3 = hdr3 + 1
    for i, label in enumerate(labels):
        r, src = first3 + i, first2 + i
        ws.cell(row=r, column=1, value=label)

        def diff(cur, prev):
            a, b = f"{L(cur)}{src}", f"{L(prev)}{src}"
            return f'=IF(AND(ISNUMBER({a}),ISNUMBER({b})),({a}-{b})*100,"")'
        ws.cell(row=r, column=2, value=diff(2 + len(ordered), 3))
        for j in range(1, len(ordered)):
            ws.cell(row=r, column=2 + j, value=diff(3 + j, 2 + j))
    last3 = first3 + len(labels) - 1
    _bar_table_style(ws, hdr3, first3, last3, len(heads3), '+0.0" pts";-0.0" pts";0.0" pts"')
    ws.row_dimensions[hdr3].height = 46
    rng = f"B{first3}:{L(len(heads3))}{last3}"
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f"AND(ISNUMBER(B{first3}),B{first3}>0)"],
                                                   font=Font(color="17704F", bold=True), fill=PatternFill("solid", bgColor="E3F3EC")))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f"AND(ISNUMBER(B{first3}),B{first3}<0)"],
                                                   font=Font(color="A64B00", bold=True), fill=PatternFill("solid", bgColor="FBEADB")))
    ch = _bar_chart(ws, "3. Change in accuracy from the cohort before (percentage points)", "Points", at, signed=True)
    idx = list(range(1, len(ordered)))[-6:]
    for color, j in zip(_ramp(len(idx)), idx):
        ch.series.append(_bar_series(ws, 2 + j, first3, last3, heads3[1 + j], color))
    ch.set_categories(Reference(ws, min_col=1, min_row=first3, max_row=last3))
    return last3 + 3
