-- ============================================================================
-- Exam Seating Arrangement System - MySQL 8.0+ Database Schema
-- ============================================================================
-- Usage:
--   mysql -u root -p < database/schema.sql
--   mysql -u root -p exam_seating_db < database/seed.sql
-- ============================================================================

CREATE DATABASE IF NOT EXISTS exam_seating_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE exam_seating_db;

-- ----------------------------------------------------------------------------
-- 1. Admin Users
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    role ENUM('admin', 'coordinator') NOT NULL DEFAULT 'admin',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 2. Exam Halls
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS exam_halls (
    id INT AUTO_INCREMENT PRIMARY KEY,
    hall_code VARCHAR(20) NOT NULL UNIQUE,
    hall_name VARCHAR(100) NOT NULL,
    building VARCHAR(80) NOT NULL,
    floor INT NOT NULL DEFAULT 0,
    num_rows INT NOT NULL,
    num_cols INT NOT NULL,
    capacity INT NOT NULL,
    is_accessible TINYINT(1) NOT NULL DEFAULT 0,
    status ENUM('active', 'maintenance') NOT NULL DEFAULT 'active',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_hall_dims CHECK (num_rows >= 1 AND num_cols >= 1 AND capacity >= 1)
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 3. Hall Seat Map Overrides (Blocked / Accessible-Reserved seats)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS hall_seat_overrides (
    id INT AUTO_INCREMENT PRIMARY KEY,
    hall_id INT NOT NULL,
    row_num INT NOT NULL,
    col_num INT NOT NULL,
    seat_status ENUM('available', 'blocked', 'reserved_accessible') NOT NULL DEFAULT 'available',
    note VARCHAR(120) DEFAULT NULL,
    UNIQUE KEY uq_hall_seat (hall_id, row_num, col_num),
    CONSTRAINT fk_seat_override_hall
        FOREIGN KEY (hall_id) REFERENCES exam_halls(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 4. Students
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS students (
    id INT AUTO_INCREMENT PRIMARY KEY,
    roll_no VARCHAR(30) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    department VARCHAR(30) NOT NULL,
    semester INT NOT NULL,
    section VARCHAR(10) NOT NULL DEFAULT 'A',
    email VARCHAR(120) DEFAULT NULL,
    special_need ENUM('none', 'accessible_seat', 'extra_time', 'scribe') NOT NULL DEFAULT 'none',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_students_dept_sem (department, semester),
    INDEX idx_students_special_need (special_need),
    CONSTRAINT chk_student_sem CHECK (semester BETWEEN 1 AND 12)
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 5. Exams
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS exams (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_code VARCHAR(30) NOT NULL,
    subject_name VARCHAR(120) NOT NULL,
    department VARCHAR(30) NOT NULL,
    semester INT NOT NULL,
    exam_date DATE NOT NULL,
    session ENUM('FN', 'AN') NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    seating_mode ENUM('interleave_exams', 'standard', 'alternate_seats', 'dept_shuffle')
        NOT NULL DEFAULT 'interleave_exams',
    status ENUM('scheduled', 'allocated', 'completed') NOT NULL DEFAULT 'scheduled',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_exam_slot (exam_code, exam_date, session),
    INDEX idx_exams_slot (exam_date, session),
    INDEX idx_exams_dept_sem (department, semester)
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 6. Seat Allocations
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS seat_allocations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    student_id INT NOT NULL,
    hall_id INT NOT NULL,
    exam_date DATE NOT NULL,
    session ENUM('FN', 'AN') NOT NULL,
    row_num INT NOT NULL,
    col_num INT NOT NULL,
    seat_label VARCHAR(15) NOT NULL,
    allocated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_student_exam (exam_id, student_id),
    UNIQUE KEY uq_student_slot (student_id, exam_date, session),
    UNIQUE KEY uq_hall_seat_slot (hall_id, exam_date, session, row_num, col_num),
    INDEX idx_alloc_hall_slot (hall_id, exam_date, session),
    INDEX idx_alloc_exam (exam_id),
    CONSTRAINT fk_alloc_exam FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    CONSTRAINT fk_alloc_student FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    CONSTRAINT fk_alloc_hall FOREIGN KEY (hall_id) REFERENCES exam_halls(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 7. Allocation Audit Logs
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS allocation_runs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_date DATE NOT NULL,
    session ENUM('FN', 'AN') NOT NULL,
    mode_used VARCHAR(30) NOT NULL,
    total_students INT NOT NULL DEFAULT 0,
    allocated_count INT NOT NULL DEFAULT 0,
    unallocated_count INT NOT NULL DEFAULT 0,
    halls_used INT NOT NULL DEFAULT 0,
    conflicts_count INT NOT NULL DEFAULT 0,
    summary_note TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 8. Reporting View: Complete Allocation Details
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_allocation_details AS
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
