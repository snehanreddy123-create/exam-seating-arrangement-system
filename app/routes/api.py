"""REST API endpoints for the Exam Seating Arrangement System."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from typing import Any

from flask import Blueprint, Response, jsonify, request

from app import db
from app.allocator import format_seat_label, run_slot_allocation
from app.reports import (
    generate_allocations_csv,
    generate_allocations_excel,
    generate_allocations_pdf,
    generate_attendance_pdf,
    generate_seating_plan_pdf,
)
from app.routes.auth import login_required_api

api_bp = Blueprint("api", __name__)


def _bad_request(msg: str, status: int = 400):
    return jsonify({"error": msg}), status


def _is_integrity_error(exc: Exception) -> bool:
    name = exc.__class__.__name__.lower()
    return "integrity" in name or "unique" in str(exc).lower() or "duplicate" in str(exc).lower()


# ----------------------------------------------------------------------------
# Health & Dashboard
# ----------------------------------------------------------------------------
@api_bp.route("/health")
def health():
    return jsonify({"status": "ok", "db_backend": db.get_backend()})


@api_bp.route("/dashboard")
@login_required_api
def dashboard_stats():
    total_students = int(db.query_one("SELECT COUNT(*) AS c FROM students")["c"])
    special_need_students = int(
        db.query_one("SELECT COUNT(*) AS c FROM students WHERE special_need <> 'none'")["c"]
    )
    total_halls = int(db.query_one("SELECT COUNT(*) AS c FROM exam_halls")["c"])
    active_halls = int(
        db.query_one("SELECT COUNT(*) AS c FROM exam_halls WHERE status = 'active'")["c"]
    )
    total_capacity = int(
        db.query_one(
            "SELECT COALESCE(SUM(capacity), 0) AS c FROM exam_halls WHERE status = 'active'"
        )["c"]
    )
    blocked_seats = int(
        db.query_one(
            """
            SELECT COUNT(*) AS c
            FROM hall_seat_overrides o
            JOIN exam_halls h ON h.id = o.hall_id
            WHERE o.seat_status = 'blocked' AND h.status = 'active'
            """
        )["c"]
    )
    total_exams = int(db.query_one("SELECT COUNT(*) AS c FROM exams")["c"])
    allocated_exams = int(
        db.query_one("SELECT COUNT(*) AS c FROM exams WHERE status = 'allocated'")["c"]
    )
    total_allocations = int(db.query_one("SELECT COUNT(*) AS c FROM seat_allocations")["c"])

    dept_breakdown = db.query_all(
        """
        SELECT department, COUNT(*) AS count
        FROM students
        GROUP BY department
        ORDER BY count DESC, department ASC
        """
    )

    upcoming_slots = db.query_all(
        """
        SELECT
            e.exam_date,
            e.session,
            COUNT(*) AS exam_count,
            MIN(e.start_time) AS start_time,
            MAX(e.end_time) AS end_time,
            SUM(CASE WHEN e.status = 'allocated' THEN 1 ELSE 0 END) AS allocated_exam_count,
            (
                SELECT COUNT(*)
                FROM seat_allocations a
                WHERE a.exam_date = e.exam_date AND a.session = e.session
            ) AS allocated_students
        FROM exams e
        GROUP BY e.exam_date, e.session
        ORDER BY e.exam_date ASC, e.session ASC
        """
    )

    hall_utilization = db.query_all(
        """
        SELECT
            h.id,
            h.hall_code,
            h.hall_name,
            h.building,
            h.capacity,
            h.status,
            h.is_accessible,
            COALESCE(
                (SELECT COUNT(*) FROM hall_seat_overrides o
                 WHERE o.hall_id = h.id AND o.seat_status = 'blocked'), 0
            ) AS blocked_count,
            COALESCE(
                (SELECT COUNT(*) FROM seat_allocations a
                 WHERE a.hall_id = h.id
                   AND (a.exam_date, a.session) = (
                       SELECT exam_date, session FROM seat_allocations
                       ORDER BY exam_date ASC, session ASC LIMIT 1
                   )), 0
            ) AS sample_occupied
        FROM exam_halls h
        ORDER BY h.hall_code ASC
        """
    )

    recent_runs = db.query_all(
        """
        SELECT id, exam_date, session, mode_used, total_students, allocated_count,
               unallocated_count, halls_used, conflicts_count, summary_note, created_at
        FROM allocation_runs
        ORDER BY id DESC
        LIMIT 6
        """
    )

    return jsonify(
        {
            "db_backend": db.get_backend(),
            "kpis": {
                "total_students": total_students,
                "special_need_students": special_need_students,
                "total_halls": total_halls,
                "active_halls": active_halls,
                "effective_capacity": max(0, total_capacity - blocked_seats),
                "total_capacity": total_capacity,
                "blocked_seats": blocked_seats,
                "total_exams": total_exams,
                "allocated_exams": allocated_exams,
                "total_allocations": total_allocations,
            },
            "dept_breakdown": dept_breakdown,
            "upcoming_slots": upcoming_slots,
            "hall_utilization": hall_utilization,
            "recent_runs": recent_runs,
        }
    )


# ----------------------------------------------------------------------------
# Exam Halls CRUD + Seat Matrix Overrides
# ----------------------------------------------------------------------------
@api_bp.route("/halls", methods=["GET"])
@login_required_api
def list_halls():
    halls = db.query_all(
        """
        SELECT
            h.*,
            COALESCE((SELECT COUNT(*) FROM hall_seat_overrides o
                      WHERE o.hall_id = h.id AND o.seat_status = 'blocked'), 0) AS blocked_count,
            COALESCE((SELECT COUNT(*) FROM hall_seat_overrides o
                      WHERE o.hall_id = h.id AND o.seat_status = 'reserved_accessible'), 0) AS reserved_count
        FROM exam_halls h
        ORDER BY h.hall_code ASC
        """
    )
    for h in halls:
        h["effective_capacity"] = max(0, min(int(h["capacity"]), int(h["num_rows"]) * int(h["num_cols"])) - int(h["blocked_count"]))
        h["is_accessible"] = bool(h["is_accessible"])
    return jsonify(halls)


@api_bp.route("/halls", methods=["POST"])
@login_required_api
def create_hall():
    data = request.get_json(silent=True) or {}
    hall_code = (data.get("hall_code") or "").strip().upper()
    hall_name = (data.get("hall_name") or "").strip()
    building = (data.get("building") or "").strip()
    if not hall_code or not hall_name or not building:
        return _bad_request("hall_code, hall_name, and building are required.")

    try:
        floor = int(data.get("floor", 0))
        num_rows = int(data.get("num_rows", 0))
        num_cols = int(data.get("num_cols", 0))
        capacity = int(data.get("capacity") or (num_rows * num_cols))
    except (TypeError, ValueError):
        return _bad_request("floor, num_rows, num_cols, and capacity must be integers.")

    if num_rows < 1 or num_cols < 1 or num_rows > 26 or num_cols > 20:
        return _bad_request("Rows must be 1–26 and Columns must be 1–20.")
    capacity = max(1, min(capacity, num_rows * num_cols))
    is_accessible = 1 if data.get("is_accessible") else 0
    status = data.get("status", "active")
    if status not in ("active", "maintenance"):
        return _bad_request("status must be 'active' or 'maintenance'.")

    try:
        hall_id = db.execute(
            """
            INSERT INTO exam_halls
                (hall_code, hall_name, building, floor, num_rows, num_cols, capacity, is_accessible, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [hall_code, hall_name, building, floor, num_rows, num_cols, capacity, is_accessible, status],
        )
    except Exception as exc:
        if _is_integrity_error(exc):
            return _bad_request(f"Hall code '{hall_code}' already exists.", 409)
        raise

    hall = db.query_one("SELECT * FROM exam_halls WHERE id = %s", [hall_id])
    return jsonify(hall), 201


@api_bp.route("/halls/<int:hall_id>", methods=["PUT"])
@login_required_api
def update_hall(hall_id: int):
    existing = db.query_one("SELECT * FROM exam_halls WHERE id = %s", [hall_id])
    if not existing:
        return _bad_request("Hall not found.", 404)

    data = request.get_json(silent=True) or {}
    hall_code = (data.get("hall_code") or existing["hall_code"]).strip().upper()
    hall_name = (data.get("hall_name") or existing["hall_name"]).strip()
    building = (data.get("building") or existing["building"]).strip()
    try:
        floor = int(data.get("floor", existing["floor"]))
        num_rows = int(data.get("num_rows", existing["num_rows"]))
        num_cols = int(data.get("num_cols", existing["num_cols"]))
        capacity = int(data.get("capacity", num_rows * num_cols))
    except (TypeError, ValueError):
        return _bad_request("Numeric fields must be valid integers.")

    if num_rows < 1 or num_cols < 1 or num_rows > 26 or num_cols > 20:
        return _bad_request("Rows must be 1–26 and Columns must be 1–20.")
    capacity = max(1, min(capacity, num_rows * num_cols))
    is_accessible = 1 if data.get("is_accessible", existing["is_accessible"]) else 0
    status = data.get("status", existing["status"])
    if status not in ("active", "maintenance"):
        return _bad_request("Invalid status.")

    try:
        db.execute(
            """
            UPDATE exam_halls
            SET hall_code = %s, hall_name = %s, building = %s, floor = %s,
                num_rows = %s, num_cols = %s, capacity = %s, is_accessible = %s, status = %s
            WHERE id = %s
            """,
            [hall_code, hall_name, building, floor, num_rows, num_cols, capacity, is_accessible, status, hall_id],
        )
    except Exception as exc:
        if _is_integrity_error(exc):
            return _bad_request(f"Hall code '{hall_code}' already exists.", 409)
        raise

    updated = db.query_one("SELECT * FROM exam_halls WHERE id = %s", [hall_id])
    return jsonify(updated)


@api_bp.route("/halls/<int:hall_id>", methods=["DELETE"])
@login_required_api
def delete_hall(hall_id: int):
    deleted = db.execute("DELETE FROM exam_halls WHERE id = %s", [hall_id])
    if not deleted:
        return _bad_request("Hall not found.", 404)
    return jsonify({"ok": True})


@api_bp.route("/halls/<int:hall_id>/seats", methods=["GET"])
@login_required_api
def get_hall_seats(hall_id: int):
    hall = db.query_one("SELECT * FROM exam_halls WHERE id = %s", [hall_id])
    if not hall:
        return _bad_request("Hall not found.", 404)
    overrides = db.query_all(
        "SELECT row_num, col_num, seat_status, note FROM hall_seat_overrides WHERE hall_id = %s",
        [hall_id],
    )
    hall["is_accessible"] = bool(hall["is_accessible"])
    return jsonify({"hall": hall, "overrides": overrides})


@api_bp.route("/halls/<int:hall_id>/seats", methods=["PUT"])
@login_required_api
def update_hall_seat(hall_id: int):
    hall = db.query_one("SELECT * FROM exam_halls WHERE id = %s", [hall_id])
    if not hall:
        return _bad_request("Hall not found.", 404)
    data = request.get_json(silent=True) or {}
    try:
        row_num = int(data.get("row_num", 0))
        col_num = int(data.get("col_num", 0))
    except (TypeError, ValueError):
        return _bad_request("row_num and col_num must be integers.")
    seat_status = data.get("seat_status", "available")
    note = (data.get("note") or "").strip() or None

    if not (1 <= row_num <= int(hall["num_rows"]) and 1 <= col_num <= int(hall["num_cols"])):
        return _bad_request("Seat coordinates out of hall bounds.")
    if seat_status not in ("available", "blocked", "reserved_accessible"):
        return _bad_request("seat_status must be available, blocked, or reserved_accessible.")

    if seat_status == "available":
        db.execute(
            "DELETE FROM hall_seat_overrides WHERE hall_id = %s AND row_num = %s AND col_num = %s",
            [hall_id, row_num, col_num],
        )
    else:
        existing = db.query_one(
            "SELECT id FROM hall_seat_overrides WHERE hall_id = %s AND row_num = %s AND col_num = %s",
            [hall_id, row_num, col_num],
        )
        if existing:
            db.execute(
                "UPDATE hall_seat_overrides SET seat_status = %s, note = %s WHERE id = %s",
                [seat_status, note, existing["id"]],
            )
        else:
            db.execute(
                """
                INSERT INTO hall_seat_overrides (hall_id, row_num, col_num, seat_status, note)
                VALUES (%s, %s, %s, %s, %s)
                """,
                [hall_id, row_num, col_num, seat_status, note],
            )
    return jsonify({"ok": True, "row_num": row_num, "col_num": col_num, "seat_status": seat_status})


# ----------------------------------------------------------------------------
# Students CRUD + Bulk CSV Import
# ----------------------------------------------------------------------------
@api_bp.route("/students", methods=["GET"])
@login_required_api
def list_students():
    dept = (request.args.get("department") or "").strip()
    semester = (request.args.get("semester") or "").strip()
    special_need = (request.args.get("special_need") or "").strip()
    q = (request.args.get("q") or "").strip()

    clauses: list[str] = []
    params: list[Any] = []
    if dept:
        clauses.append("department = %s")
        params.append(dept)
    if semester:
        clauses.append("semester = %s")
        params.append(int(semester))
    if special_need:
        clauses.append("special_need = %s")
        params.append(special_need)
    if q:
        clauses.append("(UPPER(roll_no) LIKE UPPER(%s) OR UPPER(full_name) LIKE UPPER(%s))")
        like = f"%{q}%"
        params.extend([like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = db.query_all(
        f"SELECT * FROM students {where} ORDER BY department ASC, semester ASC, roll_no ASC",
        params,
    )
    departments = [
        r["department"]
        for r in db.query_all("SELECT DISTINCT department FROM students ORDER BY department ASC")
    ]
    return jsonify({"students": rows, "departments": departments})


@api_bp.route("/students", methods=["POST"])
@login_required_api
def create_student():
    data = request.get_json(silent=True) or {}
    roll_no = (data.get("roll_no") or "").strip().upper()
    full_name = (data.get("full_name") or "").strip()
    department = (data.get("department") or "").strip().upper()
    section = (data.get("section") or "A").strip().upper()
    email = (data.get("email") or "").strip() or None
    special_need = data.get("special_need", "none")

    if not roll_no or not full_name or not department:
        return _bad_request("roll_no, full_name, and department are required.")
    try:
        semester = int(data.get("semester", 1))
    except (TypeError, ValueError):
        return _bad_request("semester must be an integer.")
    if not (1 <= semester <= 12):
        return _bad_request("semester must be between 1 and 12.")
    if special_need not in ("none", "accessible_seat", "extra_time", "scribe"):
        return _bad_request("Invalid special_need value.")

    try:
        student_id = db.execute(
            """
            INSERT INTO students
                (roll_no, full_name, department, semester, section, email, special_need)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            [roll_no, full_name, department, semester, section, email, special_need],
        )
    except Exception as exc:
        if _is_integrity_error(exc):
            return _bad_request(f"Roll number '{roll_no}' already exists.", 409)
        raise

    student = db.query_one("SELECT * FROM students WHERE id = %s", [student_id])
    return jsonify(student), 201


@api_bp.route("/students/<int:student_id>", methods=["PUT"])
@login_required_api
def update_student(student_id: int):
    existing = db.query_one("SELECT * FROM students WHERE id = %s", [student_id])
    if not existing:
        return _bad_request("Student not found.", 404)

    data = request.get_json(silent=True) or {}
    roll_no = (data.get("roll_no") or existing["roll_no"]).strip().upper()
    full_name = (data.get("full_name") or existing["full_name"]).strip()
    department = (data.get("department") or existing["department"]).strip().upper()
    section = (data.get("section") or existing["section"]).strip().upper()
    email = (data.get("email") if "email" in data else existing["email"]) or None
    special_need = data.get("special_need", existing["special_need"])
    try:
        semester = int(data.get("semester", existing["semester"]))
    except (TypeError, ValueError):
        return _bad_request("semester must be an integer.")
    if special_need not in ("none", "accessible_seat", "extra_time", "scribe"):
        return _bad_request("Invalid special_need value.")

    try:
        db.execute(
            """
            UPDATE students
            SET roll_no = %s, full_name = %s, department = %s, semester = %s,
                section = %s, email = %s, special_need = %s
            WHERE id = %s
            """,
            [roll_no, full_name, department, semester, section, email, special_need, student_id],
        )
    except Exception as exc:
        if _is_integrity_error(exc):
            return _bad_request(f"Roll number '{roll_no}' already exists.", 409)
        raise

    return jsonify(db.query_one("SELECT * FROM students WHERE id = %s", [student_id]))


@api_bp.route("/students/<int:student_id>", methods=["DELETE"])
@login_required_api
def delete_student(student_id: int):
    deleted = db.execute("DELETE FROM students WHERE id = %s", [student_id])
    if not deleted:
        return _bad_request("Student not found.", 404)
    return jsonify({"ok": True})


@api_bp.route("/students/import", methods=["POST"])
@login_required_api
def import_students_csv():
    file = request.files.get("file")
    if not file:
        return _bad_request("CSV file is required (form field 'file').")
    try:
        raw = file.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        return _bad_request("CSV file must be UTF-8 encoded.")

    reader = csv.DictReader(io.StringIO(raw))
    required_cols = {"roll_no", "full_name", "department", "semester"}
    if not reader.fieldnames or not required_cols.issubset({f.strip().lower() for f in reader.fieldnames}):
        return _bad_request("CSV must contain columns: roll_no, full_name, department, semester.")

    inserted = 0
    skipped = 0
    errors: list[str] = []
    for idx, row in enumerate(reader, start=2):
        norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        roll_no = norm.get("roll_no", "").upper()
        full_name = norm.get("full_name", "")
        dept = norm.get("department", "").upper()
        if not roll_no or not full_name or not dept:
            errors.append(f"Row {idx}: missing required value.")
            skipped += 1
            continue
        try:
            sem = int(norm.get("semester", "1"))
        except ValueError:
            errors.append(f"Row {idx}: invalid semester.")
            skipped += 1
            continue
        section = (norm.get("section") or "A").upper()
        email = norm.get("email") or None
        special = norm.get("special_need") or "none"
        if special not in ("none", "accessible_seat", "extra_time", "scribe"):
            special = "none"

        exists = db.query_one("SELECT id FROM students WHERE roll_no = %s", [roll_no])
        if exists:
            skipped += 1
            continue
        db.execute(
            """
            INSERT INTO students (roll_no, full_name, department, semester, section, email, special_need)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            [roll_no, full_name, dept, sem, section, email, special],
        )
        inserted += 1

    return jsonify({"inserted": inserted, "skipped": skipped, "errors": errors[:15]})


@api_bp.route("/students/template")
def download_student_template():
    csv_text = (
        "roll_no,full_name,department,semester,section,email,special_need\n"
        "IT23001,Arnav Mehta,IT,5,A,arnav.mehta@university.edu,none\n"
        "IT23002,Riya Kulkarni,IT,5,A,riya.kulkarni@university.edu,accessible_seat\n"
        "CE23001,Kabir Rao,CE,5,A,kabir.rao@university.edu,extra_time\n"
    )
    return Response(
        csv_text,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=students_template.csv"},
    )


# ----------------------------------------------------------------------------
# Exams CRUD
# ----------------------------------------------------------------------------
@api_bp.route("/exams", methods=["GET"])
@login_required_api
def list_exams():
    rows = db.query_all(
        """
        SELECT
            e.*,
            (SELECT COUNT(*) FROM students s
             WHERE s.department = e.department AND s.semester = e.semester) AS eligible_students,
            (SELECT COUNT(*) FROM seat_allocations a
             WHERE a.exam_id = e.id) AS allocated_students
        FROM exams e
        ORDER BY e.exam_date ASC, e.session ASC, e.exam_code ASC
        """
    )
    return jsonify(rows)


@api_bp.route("/exams", methods=["POST"])
@login_required_api
def create_exam():
    data = request.get_json(silent=True) or {}
    exam_code = (data.get("exam_code") or "").strip().upper()
    subject_name = (data.get("subject_name") or "").strip()
    department = (data.get("department") or "").strip().upper()
    exam_date = (data.get("exam_date") or "").strip()
    session_val = (data.get("session") or "FN").strip().upper()
    start_time = (data.get("start_time") or ("09:30" if session_val == "FN" else "14:00")).strip()
    end_time = (data.get("end_time") or ("12:30" if session_val == "FN" else "17:00")).strip()
    seating_mode = data.get("seating_mode", "interleave_exams")

    if not exam_code or not subject_name or not department or not exam_date:
        return _bad_request("exam_code, subject_name, department, and exam_date are required.")
    if session_val not in ("FN", "AN"):
        return _bad_request("session must be 'FN' or 'AN'.")
    if seating_mode not in ("interleave_exams", "standard", "alternate_seats", "dept_shuffle"):
        return _bad_request("Invalid seating_mode.")
    try:
        semester = int(data.get("semester", 1))
    except (TypeError, ValueError):
        return _bad_request("semester must be an integer.")

    try:
        exam_id = db.execute(
            """
            INSERT INTO exams
                (exam_code, subject_name, department, semester, exam_date, session,
                 start_time, end_time, seating_mode, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'scheduled')
            """,
            [exam_code, subject_name, department, semester, exam_date, session_val, start_time, end_time, seating_mode],
        )
    except Exception as exc:
        if _is_integrity_error(exc):
            return _bad_request(f"Exam '{exam_code}' already scheduled for {exam_date} ({session_val}).", 409)
        raise

    return jsonify(db.query_one("SELECT * FROM exams WHERE id = %s", [exam_id])), 201


@api_bp.route("/exams/<int:exam_id>", methods=["PUT"])
@login_required_api
def update_exam(exam_id: int):
    existing = db.query_one("SELECT * FROM exams WHERE id = %s", [exam_id])
    if not existing:
        return _bad_request("Exam not found.", 404)
    data = request.get_json(silent=True) or {}
    exam_code = (data.get("exam_code") or existing["exam_code"]).strip().upper()
    subject_name = (data.get("subject_name") or existing["subject_name"]).strip()
    department = (data.get("department") or existing["department"]).strip().upper()
    semester = int(data.get("semester", existing["semester"]))
    exam_date = (data.get("exam_date") or existing["exam_date"]).strip()
    session_val = (data.get("session") or existing["session"]).strip().upper()
    start_time = (data.get("start_time") or existing["start_time"]).strip()
    end_time = (data.get("end_time") or existing["end_time"]).strip()
    seating_mode = data.get("seating_mode", existing["seating_mode"])
    status = data.get("status", existing["status"])

    db.execute(
        """
        UPDATE exams
        SET exam_code = %s, subject_name = %s, department = %s, semester = %s,
            exam_date = %s, session = %s, start_time = %s, end_time = %s,
            seating_mode = %s, status = %s
        WHERE id = %s
        """,
        [exam_code, subject_name, department, semester, exam_date, session_val, start_time, end_time, seating_mode, status, exam_id],
    )
    return jsonify(db.query_one("SELECT * FROM exams WHERE id = %s", [exam_id]))


@api_bp.route("/exams/<int:exam_id>", methods=["DELETE"])
@login_required_api
def delete_exam(exam_id: int):
    deleted = db.execute("DELETE FROM exams WHERE id = %s", [exam_id])
    if not deleted:
        return _bad_request("Exam not found.", 404)
    return jsonify({"ok": True})


@api_bp.route("/slots", methods=["GET"])
@login_required_api
def list_slots():
    slots = db.query_all(
        """
        SELECT
            exam_date,
            session,
            COUNT(*) AS exam_count,
            MIN(start_time) AS start_time,
            MAX(end_time) AS end_time,
            SUM(CASE WHEN status = 'allocated' THEN 1 ELSE 0 END) AS allocated_exam_count
        FROM exams
        GROUP BY exam_date, session
        ORDER BY exam_date ASC, session ASC
        """
    )
    for slot in slots:
        slot_exams = db.query_all(
            """
            SELECT e.id, e.exam_code, e.subject_name, e.department, e.semester, e.status, e.seating_mode,
                   (SELECT COUNT(*) FROM students s
                    WHERE s.department = e.department AND s.semester = e.semester) AS eligible_students,
                   (SELECT COUNT(*) FROM seat_allocations a
                    WHERE a.exam_id = e.id) AS allocated_students
            FROM exams e
            WHERE e.exam_date = %s AND e.session = %s
            ORDER BY e.exam_code ASC
            """,
            [slot["exam_date"], slot["session"]],
        )
        slot["exams"] = slot_exams
        slot["total_eligible"] = sum(int(e["eligible_students"]) for e in slot_exams)
        slot["total_allocated"] = sum(int(e["allocated_students"]) for e in slot_exams)
    return jsonify(slots)


# ----------------------------------------------------------------------------
# Auto-Allocation, Clearing & Manual Seat Swap
# ----------------------------------------------------------------------------
@api_bp.route("/allocations/run", methods=["POST"])
@login_required_api
def run_allocation():
    data = request.get_json(silent=True) or {}
    exam_date = (data.get("exam_date") or "").strip()
    session_val = (data.get("session") or "").strip().upper()
    if not exam_date or session_val not in ("FN", "AN"):
        return _bad_request("exam_date and session ('FN' or 'AN') are required.")

    exam_ids = [int(x) for x in data.get("exam_ids", []) if str(x).isdigit()] or None
    hall_ids = [int(x) for x in data.get("hall_ids", []) if str(x).isdigit()] or None
    mode = data.get("mode", "interleave_exams")
    prioritize_accessible = bool(data.get("prioritize_accessible", True))
    replace_existing = bool(data.get("replace_existing", True))

    try:
        result = run_slot_allocation(
            exam_date=exam_date,
            session=session_val,
            exam_ids=exam_ids,
            hall_ids=hall_ids,
            mode=mode,
            prioritize_accessible=prioritize_accessible,
            replace_existing=replace_existing,
        )
    except ValueError as exc:
        return _bad_request(str(exc), 400)

    return jsonify(result)


@api_bp.route("/allocations/clear", methods=["DELETE"])
@login_required_api
def clear_allocations():
    exam_date = (request.args.get("exam_date") or "").strip()
    session_val = (request.args.get("session") or "").strip().upper()
    if not exam_date or session_val not in ("FN", "AN"):
        return _bad_request("exam_date and session query params are required.")

    deleted = db.execute(
        "DELETE FROM seat_allocations WHERE exam_date = %s AND session = %s",
        [exam_date, session_val],
        commit=False,
    )
    db.execute(
        "UPDATE exams SET status = 'scheduled' WHERE exam_date = %s AND session = %s",
        [exam_date, session_val],
        commit=False,
    )
    db.commit()
    return jsonify({"ok": True, "deleted": deleted})


@api_bp.route("/allocations/runs", methods=["GET"])
@login_required_api
def list_allocation_runs():
    rows = db.query_all("SELECT * FROM allocation_runs ORDER BY id DESC LIMIT 20")
    return jsonify(rows)


def _fetch_filtered_allocations(args) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    exam_date = (args.get("exam_date") or "").strip()
    session_val = (args.get("session") or "").strip().upper()
    hall_id = (args.get("hall_id") or "").strip()
    exam_id = (args.get("exam_id") or "").strip()
    department = (args.get("department") or "").strip().upper()
    q = (args.get("q") or "").strip()

    if exam_date:
        clauses.append("exam_date = %s")
        params.append(exam_date)
    if session_val:
        clauses.append("session = %s")
        params.append(session_val)
    if hall_id and hall_id.isdigit():
        clauses.append("hall_id = %s")
        params.append(int(hall_id))
    if exam_id and exam_id.isdigit():
        clauses.append("exam_id = %s")
        params.append(int(exam_id))
    if department:
        clauses.append("department = %s")
        params.append(department)
    if q:
        clauses.append("(UPPER(roll_no) LIKE UPPER(%s) OR UPPER(student_name) LIKE UPPER(%s))")
        like = f"%{q}%"
        params.extend([like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return db.query_all(
        f"""
        SELECT * FROM v_allocation_details
        {where}
        ORDER BY exam_date ASC, session ASC, hall_code ASC, row_num ASC, col_num ASC
        """,
        params,
    )


@api_bp.route("/allocations", methods=["GET"])
@login_required_api
def list_allocations():
    return jsonify(_fetch_filtered_allocations(request.args))


@api_bp.route("/seating-plan", methods=["GET"])
@login_required_api
def get_seating_plan():
    exam_date = (request.args.get("exam_date") or "").strip()
    session_val = (request.args.get("session") or "").strip().upper()
    hall_id = (request.args.get("hall_id") or "").strip()

    if not exam_date or session_val not in ("FN", "AN"):
        return _bad_request("exam_date and session are required.")

    halls = db.query_all(
        "SELECT * FROM exam_halls WHERE id = %s" if hall_id.isdigit() else "SELECT * FROM exam_halls ORDER BY hall_code ASC",
        [int(hall_id)] if hall_id.isdigit() else [],
    )
    allocations = _fetch_filtered_allocations(request.args)
    alloc_by_hall: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in allocations:
        alloc_by_hall[int(row["hall_id"])].append(row)

    result_halls = []
    for hall in halls:
        hid = int(hall["id"])
        hall_allocs = alloc_by_hall.get(hid, [])
        if not hall_id.isdigit() and not hall_allocs:
            continue
        overrides = db.query_all(
            "SELECT row_num, col_num, seat_status, note FROM hall_seat_overrides WHERE hall_id = %s",
            [hid],
        )
        blocked_count = sum(1 for o in overrides if o["seat_status"] == "blocked")
        effective_cap = max(0, int(hall["capacity"]) - blocked_count)
        result_halls.append(
            {
                "hall": {**hall, "is_accessible": bool(hall["is_accessible"]), "blocked_count": blocked_count, "effective_capacity": effective_cap},
                "overrides": overrides,
                "allocations": hall_allocs,
                "occupied_count": len(hall_allocs),
                "utilization_pct": round((len(hall_allocs) / effective_cap) * 100, 1) if effective_cap > 0 else 0.0,
            }
        )

    return jsonify({"exam_date": exam_date, "session": session_val, "halls": result_halls})


@api_bp.route("/allocations/move", methods=["POST"])
@login_required_api
def move_or_swap_seat():
    """Move a student allocation to an empty seat, or swap two students inside the same hall/slot."""
    data = request.get_json(silent=True) or {}
    alloc_id = data.get("allocation_id")
    target_row = data.get("target_row")
    target_col = data.get("target_col")
    if not all(isinstance(v, int) or (isinstance(v, str) and v.isdigit()) for v in (alloc_id, target_row, target_col)):
        return _bad_request("allocation_id, target_row, and target_col are required integers.")

    alloc_id, target_row, target_col = int(alloc_id), int(target_row), int(target_col)
    src = db.query_one("SELECT * FROM seat_allocations WHERE id = %s", [alloc_id])
    if not src:
        return _bad_request("Allocation not found.", 404)

    hall = db.query_one("SELECT * FROM exam_halls WHERE id = %s", [src["hall_id"]])
    if not (1 <= target_row <= int(hall["num_rows"]) and 1 <= target_col <= int(hall["num_cols"])):
        return _bad_request("Target seat is outside hall dimensions.")

    override = db.query_one(
        "SELECT seat_status FROM hall_seat_overrides WHERE hall_id = %s AND row_num = %s AND col_num = %s",
        [src["hall_id"], target_row, target_col],
    )
    if override and override["seat_status"] == "blocked":
        return _bad_request("Cannot move a student into a blocked seat.")

    if int(src["row_num"]) == target_row and int(src["col_num"]) == target_col:
        return jsonify({"ok": True, "action": "unchanged"})

    dst = db.query_one(
        """
        SELECT * FROM seat_allocations
        WHERE hall_id = %s AND exam_date = %s AND session = %s AND row_num = %s AND col_num = %s
        """,
        [src["hall_id"], src["exam_date"], src["session"], target_row, target_col],
    )

    try:
        if dst:
            # Swap via temporary out-of-bounds row_num to satisfy UNIQUE (hall, date, session, row, col)
            db.execute(
                "UPDATE seat_allocations SET row_num = -1, col_num = -1, seat_label = 'TMP' WHERE id = %s",
                [src["id"]],
                commit=False,
            )
            db.execute(
                "UPDATE seat_allocations SET row_num = %s, col_num = %s, seat_label = %s WHERE id = %s",
                [src["row_num"], src["col_num"], src["seat_label"], dst["id"]],
                commit=False,
            )
            db.execute(
                "UPDATE seat_allocations SET row_num = %s, col_num = %s, seat_label = %s WHERE id = %s",
                [target_row, target_col, format_seat_label(target_row, target_col), src["id"]],
                commit=False,
            )
            action = "swapped"
        else:
            db.execute(
                "UPDATE seat_allocations SET row_num = %s, col_num = %s, seat_label = %s WHERE id = %s",
                [target_row, target_col, format_seat_label(target_row, target_col), src["id"]],
                commit=False,
            )
            action = "moved"
        db.commit()
    except Exception:
        db.rollback()
        raise

    return jsonify({"ok": True, "action": action})


# ----------------------------------------------------------------------------
# Public Student Seat Lookup
# ----------------------------------------------------------------------------
@api_bp.route("/lookup", methods=["GET"])
def public_seat_lookup():
    roll_no = (request.args.get("roll_no") or "").strip().upper()
    if not roll_no:
        return _bad_request("roll_no query parameter is required.")

    student = db.query_one(
        "SELECT id, roll_no, full_name, department, semester, section, special_need FROM students WHERE UPPER(roll_no) = %s",
        [roll_no],
    )
    if not student:
        return jsonify({"error": f"No student found with roll number '{roll_no}'."}), 404

    allocations = db.query_all(
        """
        SELECT * FROM v_allocation_details
        WHERE UPPER(roll_no) = %s
        ORDER BY exam_date ASC, session ASC
        """,
        [roll_no],
    )
    return jsonify({"student": student, "allocations": allocations})


# ----------------------------------------------------------------------------
# Report Exports (CSV, Excel, PDF)
# ----------------------------------------------------------------------------
def _blocked_map() -> dict[int, set[tuple[int, int]]]:
    rows = db.query_all(
        "SELECT hall_id, row_num, col_num FROM hall_seat_overrides WHERE seat_status = 'blocked'"
    )
    mapping: dict[int, set[tuple[int, int]]] = defaultdict(set)
    for r in rows:
        mapping[int(r["hall_id"])].add((int(r["row_num"]), int(r["col_num"])))
    return mapping


@api_bp.route("/reports/export", methods=["GET"])
@login_required_api
def export_report():
    report_type = (request.args.get("type") or "allocations").lower()
    fmt = (request.args.get("format") or "csv").lower()
    rows = _fetch_filtered_allocations(request.args)

    date_tag = (request.args.get("exam_date") or "all").replace("-", "")
    sess_tag = (request.args.get("session") or "all").upper()

    if report_type == "seating_plan":
        pdf_bytes = generate_seating_plan_pdf(rows, _blocked_map())
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=seating_plan_{date_tag}_{sess_tag}.pdf"},
        )

    if report_type == "attendance":
        pdf_bytes = generate_attendance_pdf(rows)
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=attendance_sheet_{date_tag}_{sess_tag}.pdf"},
        )

    # Master student allocations report
    if fmt == "xlsx":
        xlsx_bytes = generate_allocations_excel(rows, title=f"Exam Allocations ({date_tag} {sess_tag})")
        return Response(
            xlsx_bytes,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=allocations_{date_tag}_{sess_tag}.xlsx"},
        )
    if fmt == "pdf":
        pdf_bytes = generate_allocations_pdf(rows, title=f"Student Allocation Report ({date_tag} {sess_tag})")
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=allocations_{date_tag}_{sess_tag}.pdf"},
        )

    csv_bytes = generate_allocations_csv(rows)
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=allocations_{date_tag}_{sess_tag}.csv"},
    )
