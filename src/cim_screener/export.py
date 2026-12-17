"""Create portable, in-memory Excel and one-page PDF downloads."""

from collections.abc import Iterable
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from .extract import FINANCIALS, MONEY, PERCENT, label
from .memo import Screen, render

NAVY = "153344"
TEAL = "006B60"


def _append(
    sheet: Worksheet, values: list, formats: dict[int, str] | None = None
) -> None:
    """Force source strings to text, including anything resembling a formula."""
    row = sheet.max_row + 1 if sheet["A1"].value is not None else 1
    for column, value in enumerate(values, 1):
        cell = sheet.cell(row, column)
        if isinstance(value, str):
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
            cell.data_type = "s"
        else:
            cell.value = value
        if row == 1:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor=NAVY)
        elif row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="ECF6F4")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        key = (formats or {}).get(column)
        if key in MONEY:
            cell.number_format = '"A$"#,##0;[Red]("A$"#,##0)'
        elif key in PERCENT:
            cell.number_format = "0.0%"
        elif key == "asking_multiple":
            cell.number_format = '0.00"x"'


def workbook(results: Iterable[Screen]) -> bytes:
    """Write a single deal or a batch with the same auditable detail."""
    book = Workbook()
    book.remove(book.active)
    financials = (*FINANCIALS, "ebitda_margin")
    headers = {
        "Extracted metrics": [
            "Business",
            "Metric",
            "Value",
            "Page",
            "Snippet",
            "Confidence",
        ],
        "Criteria checks": [
            "Business",
            "Criterion",
            "Status",
            "Reason",
            "Page",
            "Recommendation",
        ],
        "Red flags": ["Business", "Risk", "Evidence", "Page"],
        "Financial summary": ["Business", "Period", *map(label, financials)],
    }
    for title, columns in headers.items():
        sheet = book.create_sheet(title)
        _append(sheet, columns)
        sheet.freeze_panes = "B2"
        sheet.sheet_view.showGridLines = False
        sheet.row_dimensions[1].height = 26
        sheet.sheet_format.defaultRowHeight = 38
        for cell in sheet[1]:
            sheet.column_dimensions[cell.column_letter].width = {
                "Business": 32,
                "Metric": 27,
                "Page": 9,
                "Value": 36,
                "Snippet": 72,
                "Reason": 55,
                "Evidence": 55,
                "Risk": 35,
                "Criterion": 26,
            }.get(cell.value, 21)
    metrics, checks, flags, summary = book.worksheets
    for result in results:
        deal = result.deal
        for key, fact in deal.facts.items():
            _append(
                metrics,
                [
                    deal.name,
                    label(key),
                    fact.value,
                    fact.page,
                    fact.snippet,
                    fact.confidence,
                ],
                {3: key},
            )
        for check in result.checks:
            _append(
                checks,
                [
                    deal.name,
                    check.criterion,
                    check.status,
                    check.reason,
                    check.page,
                    result.recommendation,
                ],
            )
        for flag in result.flags:
            _append(flags, [deal.name, flag.risk, flag.evidence, flag.page])
        for year, row in deal.history.items():
            _append(
                summary,
                [
                    deal.name,
                    year,
                    *[row[k].value if k in row else None for k in financials],
                ],
                dict(enumerate(financials, 3)),
            )
    for sheet in book:
        sheet.auto_filter.ref = sheet.dimensions
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()


def pdf(result: Screen, notes: str = "") -> bytes:
    """Lay out the memo on A4, measuring content before drawing."""
    stream = BytesIO()
    canvas = Canvas(stream, pagesize=A4)
    width, height = A4
    canvas.setTitle(result.deal.name + " | Investment memo")
    canvas.setFillColor("#" + NAVY)
    canvas.rect(0, height - 90, width, 90, fill=1, stroke=0)
    canvas.setFillColor("#FFFFFF")
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawString(36, height - 29, "INVESTMENT MEMO    /    DRAFT FOR HUMAN REVIEW")
    canvas.drawRightString(width - 36, height - 29, result.recommendation.upper())
    title = result.deal.name
    size = min(
        20, (width - 72) / max(1, canvas.stringWidth(title, "Helvetica-Bold", 1))
    )
    canvas.setFont("Helvetica-Bold", size)
    canvas.drawString(36, height - 63, title)

    def layout(draw: bool) -> float:
        y = 0.0
        for line in render(result, notes).splitlines()[2:]:
            text = line.replace("**", "").strip()
            if not text or text.startswith("| ---"):
                continue
            if text.startswith("|") and text.endswith("|"):
                cells = text.strip("|").split("|")
                header = cells[0].strip() == "AUD"
                if draw:
                    canvas.setFillColor("#E6F3F1" if header else "#F2F6F8")
                    canvas.rect(0, -y - 14, width - 72, 14, fill=1, stroke=0)
                    canvas.setFillColor("#" + NAVY)
                    canvas.setFont("Helvetica-Bold" if header else "Helvetica", 9)
                    canvas.drawString(5, -y - 10, cells[0].strip())
                    for i, cell in enumerate(cells[1:], 1):
                        right = 100 + (width - 178) * i / (len(cells) - 1)
                        canvas.drawRightString(right, -y - 10, cell.strip())
                y += 15
                continue
            heading = text.startswith("## ")
            font, point = ("Helvetica-Bold", 11) if heading else ("Helvetica", 10)
            if heading:
                y += 7
            for part in simpleSplit(text.removeprefix("## "), font, point, width - 72):
                y += point + 3
                if draw:
                    canvas.setFillColor("#" + (TEAL if heading else NAVY))
                    canvas.setFont(font, point)
                    canvas.drawString(0, -y, part)
            if heading:
                y += 4
        return y

    scale = min(1, (height - 138) / max(1, layout(False)))
    canvas.translate(36, height - 96)
    canvas.scale(scale, scale)
    layout(True)
    canvas.save()
    return stream.getvalue()
