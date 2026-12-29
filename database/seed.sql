-- ============================================================================
-- Exam Seating Arrangement System - Sample MySQL Seed Data
-- ============================================================================
-- Run AFTER database/schema.sql:
--   mysql -u root -p exam_seating_db < database/seed.sql
--
-- Default Admin Login: admin / admin123
-- (Password hash is also ensured automatically by app/seed_data.py on startup.)
-- ============================================================================

USE exam_seating_db;

INSERT IGNORE INTO exam_halls
    (hall_code, hall_name, building, floor, num_rows, num_cols, capacity, is_accessible, status)
VALUES
    ('H-101', 'Main Seminar Hall A', 'Academic Block A', 0, 5, 6, 30, 1, 'active'),
    ('H-102', 'Lecture Hall B', 'Academic Block A', 0, 5, 6, 30, 1, 'active'),
    ('H-201', 'Systems Auditorium', 'Academic Block B', 1, 6, 6, 36, 0, 'active'),
    ('H-301', 'Innovation Room C', 'Engineering Wing', 2, 4, 5, 20, 0, 'maintenance');

INSERT IGNORE INTO hall_seat_overrides (hall_id, row_num, col_num, seat_status, note)
SELECT id, 1, 1, 'reserved_accessible', 'Wheelchair space' FROM exam_halls WHERE hall_code = 'H-101';
INSERT IGNORE INTO hall_seat_overrides (hall_id, row_num, col_num, seat_status, note)
SELECT id, 1, 2, 'reserved_accessible', 'Front-row priority' FROM exam_halls WHERE hall_code = 'H-101';
INSERT IGNORE INTO hall_seat_overrides (hall_id, row_num, col_num, seat_status, note)
SELECT id, 5, 6, 'blocked', 'Broken desk' FROM exam_halls WHERE hall_code = 'H-101';
INSERT IGNORE INTO hall_seat_overrides (hall_id, row_num, col_num, seat_status, note)
SELECT id, 1, 1, 'reserved_accessible', 'Accessible seat' FROM exam_halls WHERE hall_code = 'H-102';
INSERT IGNORE INTO hall_seat_overrides (hall_id, row_num, col_num, seat_status, note)
SELECT id, 3, 4, 'blocked', 'Under repair' FROM exam_halls WHERE hall_code = 'H-102';

INSERT IGNORE INTO exams
    (exam_code, subject_name, department, semester, exam_date, session, start_time, end_time, seating_mode, status)
VALUES
    ('CS501', 'Database Management Systems', 'CSE', 5, '2026-12-30', 'FN', '09:30:00', '12:30:00', 'interleave_exams', 'scheduled'),
    ('EC501', 'Digital Signal Processing', 'ECE', 5, '2026-12-30', 'FN', '09:30:00', '12:30:00', 'interleave_exams', 'scheduled'),
    ('ME501', 'Applied Thermodynamics', 'ME', 5, '2026-12-30', 'FN', '09:30:00', '12:30:00', 'interleave_exams', 'scheduled'),
    ('CS502', 'Operating Systems', 'CSE', 5, '2027-01-02', 'AN', '14:00:00', '17:00:00', 'dept_shuffle', 'scheduled'),
    ('EC502', 'Microcontrollers & Embedded Systems', 'ECE', 5, '2027-01-02', 'AN', '14:00:00', '17:00:00', 'dept_shuffle', 'scheduled'),
    ('ME502', 'Fluid Mechanics', 'ME', 5, '2027-01-04', 'FN', '09:30:00', '12:30:00', 'alternate_seats', 'scheduled');

INSERT IGNORE INTO students
    (roll_no, full_name, department, semester, section, email, special_need)
VALUES
    ('CS23001', 'Aarav Sharma', 'CSE', 5, 'A', 'cs23001@university.edu', 'none'),
    ('CS23002', 'Ananya Patel', 'CSE', 5, 'A', 'cs23002@university.edu', 'none'),
    ('CS23003', 'Rohan Nair', 'CSE', 5, 'A', 'cs23003@university.edu', 'none'),
    ('CS23004', 'Diya Reddy', 'CSE', 5, 'A', 'cs23004@university.edu', 'accessible_seat'),
    ('CS23005', 'Karthik Iyer', 'CSE', 5, 'A', 'cs23005@university.edu', 'none'),
    ('CS23006', 'Meera Verma', 'CSE', 5, 'A', 'cs23006@university.edu', 'none'),
    ('EC23001', 'Vikram Rao', 'ECE', 5, 'A', 'ec23001@university.edu', 'none'),
    ('EC23002', 'Neha Gupta', 'ECE', 5, 'A', 'ec23002@university.edu', 'none'),
    ('EC23003', 'Arjun Joshi', 'ECE', 5, 'A', 'ec23003@university.edu', 'none'),
    ('EC23004', 'Kavya Kulkarni', 'ECE', 5, 'A', 'ec23004@university.edu', 'none'),
    ('EC23012', 'Priya Menon', 'ECE', 5, 'B', 'ec23012@university.edu', 'accessible_seat'),
    ('ME23001', 'Aditya Bhat', 'ME', 5, 'A', 'me23001@university.edu', 'none'),
    ('ME23002', 'Sneha Desai', 'ME', 5, 'A', 'me23002@university.edu', 'none'),
    ('ME23003', 'Nikhil Singh', 'ME', 5, 'A', 'me23003@university.edu', 'none'),
    ('ME23007', 'Pooja Mishra', 'ME', 5, 'A', 'me23007@university.edu', 'scribe');

-- Note: Running the Python app with AUTO_SEED=true populates 84 full sample students
-- and pre-allocates the 2026-12-30 FN combined session automatically.
