"""Idempotent sample data seeder so the application opens with a rich, realistic demo."""

from __future__ import annotations

from werkzeug.security import generate_password_hash

from app import db
from app.allocator import run_slot_allocation


FIRST_NAMES = [
    "Aarav", "Ananya", "Rohan", "Diya", "Karthik", "Meera", "Siddharth", "Priya",
    "Vikram", "Neha", "Arjun", "Kavya", "Aditya", "Sneha", "Nikhil", "Pooja",
    "Rahul", "Divya", "Varun", "Ishita", "Pranav", "Shruti", "Harsh", "Riya",
    "Dev", "Tanvi", "Kunal", "Swati", "Akash", "Nandini",
]

LAST_NAMES = [
    "Sharma", "Reddy", "Nair", "Patel", "Iyer", "Verma", "Menon", "Rao",
    "Gupta", "Joshi", "Kulkarni", "Bhat", "Desai", "Singh", "Mishra",
]


def seed_if_empty() -> bool:
    """Seed admin account, halls, seat overrides, students, exams, and initial allocations."""
    existing_user = db.query_one("SELECT id FROM users WHERE username = %s", ["admin"])
    if not existing_user:
        db.execute(
            """
            INSERT INTO users (username, password_hash, full_name, role)
            VALUES (%s, %s, %s, %s)
            """,
            ["admin", generate_password_hash("admin123"), "Exam Controller", "admin"],
        )

    hall_count = db.query_one("SELECT COUNT(*) AS cnt FROM exam_halls")
    if hall_count and int(hall_count["cnt"]) > 0:
        return False

    halls = [
        ("H-101", "Main Seminar Hall A", "Academic Block A", 0, 5, 6, 30, 1, "active"),
        ("H-102", "Lecture Hall B", "Academic Block A", 0, 5, 6, 30, 1, "active"),
        ("H-201", "Systems Auditorium", "Academic Block B", 1, 6, 6, 36, 0, "active"),
        ("H-301", "Innovation Room C", "Engineering Wing", 2, 4, 5, 20, 0, "maintenance"),
    ]
    for h in halls:
        db.execute(
            """
            INSERT INTO exam_halls
                (hall_code, hall_name, building, floor, num_rows, num_cols, capacity, is_accessible, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            h,
        )

    h101 = db.query_one("SELECT id FROM exam_halls WHERE hall_code = %s", ["H-101"])
    h102 = db.query_one("SELECT id FROM exam_halls WHERE hall_code = %s", ["H-102"])
    if h101:
        # Realistic unavailable & accessible-reserved seats
        overrides = [
            (h101["id"], 1, 1, "reserved_accessible", "Wheelchair space"),
            (h101["id"], 1, 2, "reserved_accessible", "Front-row priority"),
            (h101["id"], 5, 6, "blocked", "Broken desk"),
        ]
        for ov in overrides:
            db.execute(
                """
                INSERT INTO hall_seat_overrides (hall_id, row_num, col_num, seat_status, note)
                VALUES (%s, %s, %s, %s, %s)
                """,
                ov,
            )
    if h102:
        overrides = [
            (h102["id"], 1, 1, "reserved_accessible", "Accessible seat"),
            (h102["id"], 3, 4, "blocked", "Under repair"),
        ]
        for ov in overrides:
            db.execute(
                """
                INSERT INTO hall_seat_overrides (hall_id, row_num, col_num, seat_status, note)
                VALUES (%s, %s, %s, %s, %s)
                """,
                ov,
            )

    # Seed 84 realistic students across CSE (28), ECE (28), ME (28) in Semester 5
    student_rows = []
    depts = [("CSE", "CS"), ("ECE", "EC"), ("ME", "ME")]
    idx = 0
    for dept, prefix in depts:
        for num in range(1, 29):
            first = FIRST_NAMES[idx % len(FIRST_NAMES)]
            last = LAST_NAMES[(idx * 3 + num) % len(LAST_NAMES)]
            roll_no = f"{prefix}23{num:03d}"
            section = "A" if num <= 14 else "B"
            email = f"{roll_no.lower()}@university.edu"
            special_need = "none"
            if (dept == "CSE" and num == 4) or (dept == "ECE" and num == 12):
                special_need = "accessible_seat"
            elif dept == "ME" and num == 7:
                special_need = "scribe"
            elif dept == "CSE" and num == 19:
                special_need = "extra_time"
            student_rows.append(
                (roll_no, f"{first} {last}", dept, 5, section, email, special_need)
            )
            idx += 1

    db.execute_many(
        """
        INSERT INTO students
            (roll_no, full_name, department, semester, section, email, special_need)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        student_rows,
    )

    exams = [
        ("CS501", "Database Management Systems", "CSE", 5, "2026-12-30", "FN", "09:30", "12:30", "interleave_exams", "scheduled"),
        ("EC501", "Digital Signal Processing", "ECE", 5, "2026-12-30", "FN", "09:30", "12:30", "interleave_exams", "scheduled"),
        ("ME501", "Applied Thermodynamics", "ME", 5, "2026-12-30", "FN", "09:30", "12:30", "interleave_exams", "scheduled"),
        ("CS502", "Operating Systems", "CSE", 5, "2027-01-02", "AN", "14:00", "17:00", "dept_shuffle", "scheduled"),
        ("EC502", "Microcontrollers & Embedded Systems", "ECE", 5, "2027-01-02", "AN", "14:00", "17:00", "dept_shuffle", "scheduled"),
        ("ME502", "Fluid Mechanics", "ME", 5, "2027-01-04", "FN", "09:30", "12:30", "alternate_seats", "scheduled"),
    ]
    db.execute_many(
        """
        INSERT INTO exams
            (exam_code, subject_name, department, semester, exam_date, session,
             start_time, end_time, seating_mode, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        exams,
    )

    # Pre-run allocation for the 2026-12-30 FN combined session so seating plans are live immediately
    run_slot_allocation(
        exam_date="2026-12-30",
        session="FN",
        mode="interleave_exams",
        prioritize_accessible=True,
        replace_existing=True,
    )
    return True
