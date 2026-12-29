-- ============================================================================
-- Exam Seating Arrangement System - SQLite Compatible Schema (Local Demo)
-- Mirrors database/schema.sql with identical tables, constraints, and view.
-- ============================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'admin' CHECK (role IN ('admin', 'coordinator')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS exam_halls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hall_code TEXT NOT NULL UNIQUE,
    hall_name TEXT NOT NULL,
    building TEXT NOT NULL,
    floor INTEGER NOT NULL DEFAULT 0,
    num_rows INTEGER NOT NULL CHECK (num_rows >= 1),
    num_cols INTEGER NOT NULL CHECK (num_cols >= 1),
    capacity INTEGER NOT NULL CHECK (capacity >= 1),
    is_accessible INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'maintenance')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS hall_seat_overrides (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hall_id INTEGER NOT NULL,
    row_num INTEGER NOT NULL,
    col_num INTEGER NOT NULL,
    seat_status TEXT NOT NULL DEFAULT 'available'
        CHECK (seat_status IN ('available', 'blocked', 'reserved_accessible')),
    note TEXT DEFAULT NULL,
    UNIQUE (hall_id, row_num, col_num),
    FOREIGN KEY (hall_id) REFERENCES exam_halls(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    roll_no TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    department TEXT NOT NULL,
    semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 12),
    section TEXT NOT NULL DEFAULT 'A',
    email TEXT DEFAULT NULL,
    special_need TEXT NOT NULL DEFAULT 'none'
        CHECK (special_need IN ('none', 'accessible_seat', 'extra_time', 'scribe')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_students_dept_sem ON students (department, semester);
CREATE INDEX IF NOT EXISTS idx_students_special_need ON students (special_need);

CREATE TABLE IF NOT EXISTS exams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_code TEXT NOT NULL,
    subject_name TEXT NOT NULL,
    department TEXT NOT NULL,
    semester INTEGER NOT NULL,
    exam_date TEXT NOT NULL,
    session TEXT NOT NULL CHECK (session IN ('FN', 'AN')),
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    seating_mode TEXT NOT NULL DEFAULT 'interleave_exams'
        CHECK (seating_mode IN ('interleave_exams', 'standard', 'alternate_seats', 'dept_shuffle')),
    status TEXT NOT NULL DEFAULT 'scheduled'
        CHECK (status IN ('scheduled', 'allocated', 'completed')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (exam_code, exam_date, session)
);

CREATE INDEX IF NOT EXISTS idx_exams_slot ON exams (exam_date, session);
CREATE INDEX IF NOT EXISTS idx_exams_dept_sem ON exams (department, semester);

CREATE TABLE IF NOT EXISTS seat_allocations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL,
    student_id INTEGER NOT NULL,
    hall_id INTEGER NOT NULL,
    exam_date TEXT NOT NULL,
    session TEXT NOT NULL CHECK (session IN ('FN', 'AN')),
    row_num INTEGER NOT NULL,
    col_num INTEGER NOT NULL,
    seat_label TEXT NOT NULL,
    allocated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (exam_id, student_id),
    UNIQUE (student_id, exam_date, session),
    UNIQUE (hall_id, exam_date, session, row_num, col_num),
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    FOREIGN KEY (hall_id) REFERENCES exam_halls(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_alloc_hall_slot ON seat_allocations (hall_id, exam_date, session);
CREATE INDEX IF NOT EXISTS idx_alloc_exam ON seat_allocations (exam_id);

CREATE TABLE IF NOT EXISTS allocation_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_date TEXT NOT NULL,
    session TEXT NOT NULL CHECK (session IN ('FN', 'AN')),
    mode_used TEXT NOT NULL,
    total_students INTEGER NOT NULL DEFAULT 0,
    allocated_count INTEGER NOT NULL DEFAULT 0,
    unallocated_count INTEGER NOT NULL DEFAULT 0,
    halls_used INTEGER NOT NULL DEFAULT 0,
    conflicts_count INTEGER NOT NULL DEFAULT 0,
    summary_note TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

DROP VIEW IF EXISTS v_allocation_details;
CREATE VIEW v_allocation_details AS
SELECT
    a.id AS allocation_id,
    a.exam_date,
    a.session,
    a.row_num,
    a.col_num,
    a.seat_label,
    a.allocated_at,
    e.id AS exam_id,
    e.exam_code,
    e.subject_name,
    e.start_time,
    e.end_time,
    e.seating_mode,
    s.id AS student_id,
    s.roll_no,
    s.full_name AS student_name,
    s.department,
    s.semester,
    s.section,
    s.special_need,
    h.id AS hall_id,
    h.hall_code,
    h.hall_name,
    h.building,
    h.floor,
    h.num_rows,
    h.num_cols,
    h.is_accessible
FROM seat_allocations a
JOIN exams e ON e.id = a.exam_id
JOIN students s ON s.id = a.student_id
JOIN exam_halls h ON h.id = a.hall_id;
