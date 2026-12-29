"""Automated Report Generators: CSV, Excel (.xlsx), PDF Seating Plans & Attendance Sheets."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from typing import Any

from fpdf import FPDF
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def _safe_text(value: Any) -> str:
    """Ensure strings are latin-1 safe for built-in PDF Helvetica font."""
    text = "" if value is None else str(value)
    return text.encode("latin-1", "replace").decode("latin-1")


def generate_allocations_csv(rows: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Exam Date",
            "Session",
            "Time",
            "Hall Code",
            "Hall Name",
            "Building",
            "Floor",
            "Seat Label",
            "Row",
            "Column",
            "Roll No",
            "Student Name",
            "Department",
            "Semester",
            "Section",
            "Special Need",
            "Exam Code",
            "Subject Name",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r.get("exam_date", ""),
                r.get("session", ""),
                f"{r.get('start_time', '')} - {r.get('end_time', '')}",
                r.get("hall_code", ""),
                r.get("hall_name", ""),
                r.get("building", ""),
                r.get("floor", ""),
                r.get("seat_label", ""),
                r.get("row_num", ""),
                r.get("col_num", ""),
                r.get("roll_no", ""),
                r.get("student_name", ""),
                r.get("department", ""),
                r.get("semester", ""),
                r.get("section", ""),
                r.get("special_need", ""),
                r.get("exam_code", ""),
                r.get("subject_name", ""),
            ]
        )
    return buf.getvalue().encode("utf-8-sig")


def generate_allocations_excel(rows: list[dict[str, Any]], title: str = "Exam Seating Report") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Student Allocations"

    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    accent_fill = PatternFill(start_color="EEF2FF", end_color="EEF2FF", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    title_font = Font(bold=True, color="1E293B", size=14)
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    headers = [
        "Exam Date",
        "Session",
        "Hall Code",
        "Hall Name",
        "Seat",
        "Roll No",
        "Student Name",
        "Department",
        "Sem",
        "Sec",
        "Exam Code",
        "Subject",
        "Special Need",
    ]

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    cell = ws.cell(row=1, column=1, value=title)
    cell.font = title_font
    cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28

    for col_idx, h in enumerate(headers, start=1):
        c = ws.cell(row=2, column=col_idx, value=h)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = border
    ws.row_dimensions[2].height = 22

    for row_idx, r in enumerate(rows, start=3):
        values = [
            r.get("exam_date", ""),
            r.get("session", ""),
            r.get("hall_code", ""),
            r.get("hall_name", ""),
            r.get("seat_label", ""),
            r.get("roll_no", ""),
            r.get("student_name", ""),
            r.get("department", ""),
            r.get("semester", ""),
            r.get("section", ""),
            r.get("exam_code", ""),
            r.get("subject_name", ""),
            r.get("special_need", ""),
        ]
        fill = accent_fill if row_idx % 2 == 0 else None
        for col_idx, val in enumerate(values, start=1):
            c = ws.cell(row=row_idx, column=col_idx, value=val)
            c.border = border
            if fill:
                c.fill = fill
            if col_idx in (1, 2, 3, 5, 6, 8, 9, 10, 11):
                c.alignment = Alignment(horizontal="center", vertical="center")

    col_widths = [13, 9, 11, 22, 9, 13, 24, 12, 6, 6, 12, 26, 16]
    for i, width in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width

    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:{get_column_letter(len(headers))}{max(2, len(rows) + 2)}"

    # Second sheet: Hall-wise Summary
    summary_ws = wb.create_sheet(title="Hall Summary")
    summary_headers = ["Exam Date", "Session", "Hall Code", "Hall Name", "Allocated", "Exams Covered"]
    for col_idx, h in enumerate(summary_headers, start=1):
        c = summary_ws.cell(row=1, column=col_idx, value=h)
        c.fill = header_fill
        c.font = header_font
        c.border = border
        c.alignment = Alignment(horizontal="center", vertical="center")

    grouped: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for r in rows:
        key = (
            str(r.get("exam_date", "")),
            str(r.get("session", "")),
            str(r.get("hall_code", "")),
            str(r.get("hall_name", "")),
        )
        entry = grouped.setdefault(key, {"count": 0, "exams": set()})
        entry["count"] += 1
        entry["exams"].add(str(r.get("exam_code", "")))

    for row_idx, (key, entry) in enumerate(sorted(grouped.items()), start=2):
        vals = [key[0], key[1], key[2], key[3], entry["count"], ", ".join(sorted(entry["exams"]))]
        for col_idx, val in enumerate(vals, start=1):
            c = summary_ws.cell(row=row_idx, column=col_idx, value=val)
            c.border = border
            if col_idx in (1, 2, 3, 5):
                c.alignment = Alignment(horizontal="center")

    for i, w in enumerate([13, 9, 12, 24, 12, 34], start=1):
        summary_ws.column_dimensions[get_column_letter(i)].width = w

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


class _ReportPDF(FPDF):
    def __init__(self, header_title: str, subtitle: str = "", orientation: str = "L"):
        super().__init__(orientation=orientation, unit="mm", format="A4")
        self.header_title = header_title
        self.subtitle = subtitle
        self.set_auto_page_break(auto=True, margin=14)

    def header(self) -> None:
        self.set_fill_color(30, 41, 59)
        self.rect(0, 0, self.w, 18, "F")
        self.set_xy(12, 4)
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 6, _safe_text(self.header_title), new_x="LMARGIN", new_y="NEXT")
        if self.subtitle:
            self.set_x(12)
            self.set_font("Helvetica", "", 8.5)
            self.set_text_color(203, 213, 225)
            self.cell(0, 5, _safe_text(self.subtitle))
        self.set_text_color(15, 23, 42)
        self.set_y(23)

    def footer(self) -> None:
        self.set_y(-11)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            6,
            f"Exam Seating Arrangement System  |  Page {self.page_no()}/{{nb}}",
            align="C",
        )


def generate_seating_plan_pdf(
    rows: list[dict[str, Any]],
    blocked_map: dict[int, set[tuple[int, int]]] | None = None,
) -> bytes:
    """Generate a hall-wise visual seating-plan PDF (one page per hall & slot)."""
    blocked_map = blocked_map or {}
    grouped: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        grouped[(str(r["exam_date"]), str(r["session"]), int(r["hall_id"]))].append(r)

    pdf = _ReportPDF(
        header_title="Hall-wise Exam Seating Plan",
        subtitle="Automated Seating Allocation Report",
        orientation="L",
    )
    pdf.alias_nb_pages()

    palette = [
        (224, 231, 255),
        (220, 252, 231),
        (254, 243, 199),
        (252, 231, 243),
        (207, 250, 254),
        (237, 233, 254),
    ]

    if not grouped:
        pdf.add_page()
        pdf.set_font("Helvetica", "", 12)
        pdf.cell(0, 15, "No seat allocations found for the selected criteria.", align="C")
        return bytes(pdf.output())

    for (exam_date, session, hall_id), hall_rows in sorted(
        grouped.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[1][0]["hall_code"])
    ):
        sample = hall_rows[0]
        num_rows = int(sample["num_rows"])
        num_cols = int(sample["num_cols"])
        exams_in_hall = sorted({r["exam_code"] for r in hall_rows})
        color_map = {code: palette[i % len(palette)] for i, code in enumerate(exams_in_hall)}

        pdf.add_page()
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(
            0,
            7,
            _safe_text(
                f"Hall {sample['hall_code']} - {sample['hall_name']} ({sample['building']}, Floor {sample['floor']})"
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(
            0,
            5.5,
            _safe_text(
                f"Date: {exam_date}   |   Session: {session} ({sample['start_time']}-{sample['end_time']})   |   "
                f"Occupied: {len(hall_rows)}   |   Exams: {', '.join(exams_in_hall)}"
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.set_text_color(15, 23, 42)
        pdf.ln(3)

        # Blackboard indicator
        usable_w = pdf.w - 24
        pdf.set_fill_color(51, 65, 85)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8)
        board_w = usable_w * 0.6
        pdf.set_x(12 + (usable_w - board_w) / 2)
        pdf.cell(board_w, 6, "FRONT  /  INVIGILATOR DESK  /  BLACKBOARD", align="C", fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(15, 23, 42)
        pdf.ln(3)

        grid_map = {(int(r["row_num"]), int(r["col_num"])): r for r in hall_rows}
        blocked_seats = blocked_map.get(hall_id, set())

        label_col_w = 10
        cell_w = (usable_w - label_col_w) / max(num_cols, 1)
        avail_h = pdf.h - pdf.get_y() - 28
        cell_h = min(20, max(11, avail_h / max(num_rows + 0.6, 1)))

        # Column headers
        pdf.set_x(12 + label_col_w)
        pdf.set_font("Helvetica", "B", 8)
        for c in range(1, num_cols + 1):
            pdf.cell(cell_w, 6, f"Col {c}", border=0, align="C")
        pdf.ln(6)

        for r in range(1, num_rows + 1):
            row_letter = chr(64 + r) if r <= 26 else f"R{r}"
            y = pdf.get_y()
            pdf.set_x(12)
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.cell(label_col_w, cell_h, row_letter, align="C")

            for c in range(1, num_cols + 1):
                x = 12 + label_col_w + (c - 1) * cell_w
                seat = grid_map.get((r, c))
                if seat:
                    rgb = color_map.get(seat["exam_code"], (241, 245, 249))
                    pdf.set_fill_color(*rgb)
                    pdf.set_draw_color(148, 163, 184)
                    pdf.rect(x + 0.6, y + 0.5, cell_w - 1.2, cell_h - 1, "DF")

                    pdf.set_xy(x + 1, y + 1.5)
                    pdf.set_font("Helvetica", "B", 7.5 if cell_w >= 28 else 6.5)
                    pdf.cell(cell_w - 2, 3.6, _safe_text(seat["roll_no"]), align="C")

                    pdf.set_xy(x + 1, y + 5.0)
                    pdf.set_font("Helvetica", "", 6.3 if cell_w >= 28 else 5.5)
                    pdf.cell(cell_w - 2, 3.2, _safe_text(f"{seat['exam_code']} | {seat['department']}"), align="C")

                    if cell_h >= 13.5:
                        pdf.set_xy(x + 1, y + 8.3)
                        short_name = seat["student_name"][:16]
                        pdf.set_text_color(71, 85, 105)
                        pdf.cell(cell_w - 2, 3.0, _safe_text(short_name), align="C")
                        pdf.set_text_color(15, 23, 42)
                elif (r, c) in blocked_seats:
                    pdf.set_fill_color(254, 226, 226)
                    pdf.set_draw_color(239, 68, 68)
                    pdf.rect(x + 0.6, y + 0.5, cell_w - 1.2, cell_h - 1, "DF")
                    pdf.set_xy(x + 1, y + (cell_h / 2) - 2)
                    pdf.set_font("Helvetica", "B", 6.5)
                    pdf.set_text_color(185, 28, 28)
                    pdf.cell(cell_w - 2, 4, "BLOCKED", align="C")
                    pdf.set_text_color(15, 23, 42)
                else:
                    pdf.set_fill_color(248, 250, 252)
                    pdf.set_draw_color(203, 213, 225)
                    pdf.rect(x + 0.6, y + 0.5, cell_w - 1.2, cell_h - 1, "DF")
                    pdf.set_xy(x + 1, y + (cell_h / 2) - 2)
                    pdf.set_font("Helvetica", "", 6.2)
                    pdf.set_text_color(148, 163, 184)
                    pdf.cell(cell_w - 2, 4, "EMPTY", align="C")
                    pdf.set_text_color(15, 23, 42)

            pdf.set_y(y + cell_h)

        # Legend
        pdf.ln(3)
        lx = 12
        for code in exams_in_hall:
            rgb = color_map[code]
            pdf.set_fill_color(*rgb)
            pdf.set_draw_color(148, 163, 184)
            pdf.rect(lx, pdf.get_y() + 0.8, 5, 3.6, "DF")
            pdf.set_xy(lx + 6, pdf.get_y())
            pdf.set_font("Helvetica", "B", 7.5)
            count = sum(1 for item in hall_rows if item["exam_code"] == code)
            text = f"{code} ({count})"
            pdf.cell(30, 5, _safe_text(text))
            lx += 36

    return bytes(pdf.output())


def generate_attendance_pdf(rows: list[dict[str, Any]]) -> bytes:
    """Generate printable hall-wise attendance & signature sheets in portrait PDF."""
    grouped: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        grouped[(str(r["exam_date"]), str(r["session"]), int(r["hall_id"]))].append(r)

    pdf = _ReportPDF(
        header_title="Examination Hall Attendance Sheet",
        subtitle="Candidate Sign-in & Answer Booklet Verification",
        orientation="P",
    )
    pdf.alias_nb_pages()

    if not grouped:
        pdf.add_page()
        pdf.set_font("Helvetica", "", 12)
        pdf.cell(0, 15, "No seat allocations found for the selected criteria.", align="C")
        return bytes(pdf.output())

    widths = [10, 14, 24, 48, 16, 18, 28, 28]
    headers = ["#", "Seat", "Roll No", "Student Name", "Dept", "Exam", "Booklet No.", "Signature"]

    for (exam_date, session, _hall_id), hall_rows in sorted(
        grouped.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[1][0]["hall_code"])
    ):
        hall_rows_sorted = sorted(hall_rows, key=lambda r: (int(r["row_num"]), int(r["col_num"])))
        sample = hall_rows_sorted[0]

        pdf.add_page()
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(
            0,
            6.5,
            _safe_text(f"Hall {sample['hall_code']} - {sample['hall_name']}  |  {exam_date} ({session})"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.set_font("Helvetica", "", 8.8)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(
            0,
            5,
            _safe_text(
                f"Building: {sample['building']} (Floor {sample['floor']})   |   "
                f"Time: {sample['start_time']} - {sample['end_time']}   |   "
                f"Total Assigned: {len(hall_rows_sorted)}"
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.set_text_color(15, 23, 42)
        pdf.ln(3)

        def draw_table_header() -> None:
            pdf.set_fill_color(226, 232, 240)
            pdf.set_font("Helvetica", "B", 8)
            for w, h in zip(widths, headers):
                pdf.cell(w, 7, h, border=1, align="C", fill=True)
            pdf.ln(7)

        draw_table_header()
        pdf.set_font("Helvetica", "", 8)
        for idx, r in enumerate(hall_rows_sorted, start=1):
            if pdf.get_y() > 265:
                pdf.add_page()
                draw_table_header()
                pdf.set_font("Helvetica", "", 8)
            pdf.cell(widths[0], 8.2, str(idx), border=1, align="C")
            pdf.cell(widths[1], 8.2, _safe_text(r["seat_label"]), border=1, align="C")
            pdf.cell(widths[2], 8.2, _safe_text(r["roll_no"]), border=1, align="C")
            pdf.cell(widths[3], 8.2, _safe_text(r["student_name"][:26]), border=1, align="L")
            pdf.cell(widths[4], 8.2, _safe_text(r["department"]), border=1, align="C")
            pdf.cell(widths[5], 8.2, _safe_text(r["exam_code"]), border=1, align="C")
            pdf.cell(widths[6], 8.2, "", border=1)
            pdf.cell(widths[7], 8.2, "", border=1)
            pdf.ln(8.2)

        pdf.ln(6)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(93, 6, "Total Present: ___________   Total Absent: ___________")
        pdf.cell(93, 6, "Invigilator Name & Signature: _______________________", align="R")

    return bytes(pdf.output())


def generate_allocations_pdf(rows: list[dict[str, Any]], title: str = "Student Allocation Report") -> bytes:
    """Generate a compact tabular student-allocation master report PDF."""
    pdf = _ReportPDF(
        header_title=title,
        subtitle=f"Total Records: {len(rows)}",
        orientation="L",
    )
    pdf.alias_nb_pages()
    pdf.add_page()

    widths = [24, 14, 18, 16, 26, 52, 18, 14, 22, 69]
    headers = ["Date", "Sess.", "Hall", "Seat", "Roll No", "Student Name", "Dept", "Sem", "Exam", "Subject"]

    def draw_header() -> None:
        pdf.set_fill_color(226, 232, 240)
        pdf.set_font("Helvetica", "B", 8)
        for w, h in zip(widths, headers):
            pdf.cell(w, 7, h, border=1, align="C", fill=True)
        pdf.ln(7)

    draw_header()
    pdf.set_font("Helvetica", "", 7.8)
    for r in rows:
        if pdf.get_y() > 186:
            pdf.add_page()
            draw_header()
            pdf.set_font("Helvetica", "", 7.8)
        vals = [
            r.get("exam_date", ""),
            r.get("session", ""),
            r.get("hall_code", ""),
            r.get("seat_label", ""),
            r.get("roll_no", ""),
            str(r.get("student_name", ""))[:30],
            r.get("department", ""),
            f"{r.get('semester', '')}{r.get('section', '')}",
            r.get("exam_code", ""),
            str(r.get("subject_name", ""))[:40],
        ]
        for idx, (w, v) in enumerate(zip(widths, vals)):
            align = "L" if idx in (5, 9) else "C"
            pdf.cell(w, 6.5, _safe_text(v), border=1, align=align)
        pdf.ln(6.5)

    return bytes(pdf.output())
