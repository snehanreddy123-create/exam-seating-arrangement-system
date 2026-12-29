"""Unit and integration test suite for the Exam Seating Arrangement System."""

from __future__ import annotations

import io
import os
import tempfile
import unittest

from app import create_app
from app.allocator import compute_allocation, format_seat_label


class AllocatorUnitTests(unittest.TestCase):
    def test_format_seat_label(self):
        self.assertEqual(format_seat_label(1, 1), "A-01")
        self.assertEqual(format_seat_label(3, 12), "C-12")
        self.assertEqual(format_seat_label(27, 2), "AA-02")

    def test_interleave_and_accessibility_and_blocked(self):
        halls = [
            {
                "id": 1,
                "hall_code": "H-101",
                "hall_name": "Main Hall",
                "floor": 0,
                "num_rows": 3,
                "num_cols": 4,
                "capacity": 12,
                "is_accessible": 1,
                "status": "active",
            }
        ]
        overrides = {
            1: {
                (1, 1): "reserved_accessible",
                (3, 4): "blocked",
            }
        }
        students = [
            {"student_id": 1, "roll_no": "CS01", "student_name": "A", "department": "CSE", "section": "A", "exam_id": 1, "exam_code": "CS101", "special_need": "none"},
            {"student_id": 2, "roll_no": "CS02", "student_name": "B", "department": "CSE", "section": "A", "exam_id": 1, "exam_code": "CS101", "special_need": "none"},
            {"student_id": 3, "roll_no": "CS03", "student_name": "C", "department": "CSE", "section": "A", "exam_id": 1, "exam_code": "CS101", "special_need": "accessible_seat"},
            {"student_id": 4, "roll_no": "EC01", "student_name": "D", "department": "ECE", "section": "A", "exam_id": 2, "exam_code": "EC101", "special_need": "none"},
            {"student_id": 5, "roll_no": "EC02", "student_name": "E", "department": "ECE", "section": "A", "exam_id": 2, "exam_code": "EC101", "special_need": "none"},
            {"student_id": 6, "roll_no": "EC03", "student_name": "F", "department": "ECE", "section": "A", "exam_id": 2, "exam_code": "EC101", "special_need": "none"},
        ]

        res = compute_allocation(students, halls, overrides, {}, mode="interleave_exams")
        self.assertEqual(res["allocated_count"], 6)
        self.assertEqual(res["unallocated_count"], 0)
        self.assertEqual(res["conflicts_count"], 0)

        # Accessible student should receive reserved seat (1, 1)
        by_roll = {a["roll_no"]: a for a in res["assignments"]}
        self.assertEqual((by_roll["CS03"]["row_num"], by_roll["CS03"]["col_num"]), (1, 1))

        # No one should be placed on blocked seat (3, 4)
        positions = {(a["row_num"], a["col_num"]) for a in res["assignments"]}
        self.assertNotIn((3, 4), positions)

        # No two adjacent assigned seats share the same exam
        pos_exam = {(a["row_num"], a["col_num"]): a["exam_id"] for a in res["assignments"]}
        for (r, c), eid in pos_exam.items():
            for nr, nc in ((r, c + 1), (r + 1, c)):
                if (nr, nc) in pos_exam:
                    self.assertNotEqual(eid, pos_exam[(nr, nc)])

    def test_alternate_seats_and_overflow(self):
        halls = [
            {
                "id": 1,
                "hall_code": "H-1",
                "hall_name": "Small Hall",
                "floor": 0,
                "num_rows": 2,
                "num_cols": 3,
                "capacity": 6,
                "is_accessible": 0,
                "status": "active",
            }
        ]
        # Checkerboard in 2x3 yields 3 usable seats: (1,1), (1,3), (2,2)
        students = [
            {"student_id": i, "roll_no": f"CS{i:02d}", "student_name": f"S{i}", "department": "CSE", "section": "A", "exam_id": 1, "exam_code": "CS1", "special_need": "none"}
            for i in range(1, 6)
        ]
        res = compute_allocation(students, halls, {}, {}, mode="alternate_seats")
        self.assertEqual(res["allocated_count"], 3)
        self.assertEqual(res["unallocated_count"], 2)


class AppIntegrationTests(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.app = create_app(
            {
                "TESTING": True,
                "DB_BACKEND": "sqlite",
                "SQLITE_PATH": self.db_path,
                "AUTO_SEED": True,
                "SECRET_KEY": "test-secret",
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def _login(self):
        return self.client.post(
            "/login",
            json={"username": "admin", "password": "admin123"},
        )

    def test_health_and_auth_guard(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["status"], "ok")

        # Protected API requires login
        r = self.client.get("/api/dashboard")
        self.assertEqual(r.status_code, 401)

        # Public lookup works without login
        r = self.client.get("/api/lookup?roll_no=CS23004")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["student"]["roll_no"], "CS23004")
        self.assertGreaterEqual(len(data["allocations"]), 1)

    def test_dashboard_and_seeded_plan(self):
        self.assertEqual(self._login().status_code, 200)
        dash = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dash["kpis"]["total_students"], 84)
        self.assertEqual(dash["kpis"]["total_allocations"], 84)

        plan = self.client.get("/api/seating-plan?exam_date=2026-12-30&session=FN").get_json()
        self.assertEqual(len(plan["halls"]), 3)
        total_seated = sum(h["occupied_count"] for h in plan["halls"])
        self.assertEqual(total_seated, 84)

    def test_crud_and_seat_swap(self):
        self.assertEqual(self._login().status_code, 200)

        # Create & delete hall
        r = self.client.post(
            "/api/halls",
            json={
                "hall_code": "H-999",
                "hall_name": "Test Room",
                "building": "Test Block",
                "floor": 1,
                "num_rows": 3,
                "num_cols": 4,
                "is_accessible": True,
            },
        )
        self.assertEqual(r.status_code, 201)
        hall_id = r.get_json()["id"]
        self.assertEqual(self.client.delete(f"/api/halls/{hall_id}").status_code, 200)

        # Bulk CSV import
        csv_data = (
            "roll_no,full_name,department,semester,section,email,special_need\n"
            "IT99001,Test One,IT,5,A,t1@u.edu,none\n"
            "IT99002,Test Two,IT,5,A,t2@u.edu,scribe\n"
        )
        r = self.client.post(
            "/api/students/import",
            data={"file": (io.BytesIO(csv_data.encode("utf-8")), "test.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["inserted"], 2)

        # Seat swap inside Hall H-101
        allocs = self.client.get("/api/allocations?exam_date=2026-12-30&session=FN").get_json()
        h101_allocs = [a for a in allocs if a["hall_code"] == "H-101"]
        a1, a2 = h101_allocs[0], h101_allocs[1]
        r = self.client.post(
            "/api/allocations/move",
            json={
                "allocation_id": a1["allocation_id"],
                "target_row": a2["row_num"],
                "target_col": a2["col_num"],
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["action"], "swapped")

    def test_report_exports(self):
        self.assertEqual(self._login().status_code, 200)
        checks = [
            ("/api/reports/export?type=allocations&format=csv&exam_date=2026-12-30&session=FN", "text/csv"),
            ("/api/reports/export?type=allocations&format=xlsx&exam_date=2026-12-30&session=FN", "spreadsheetml"),
            ("/api/reports/export?type=allocations&format=pdf&exam_date=2026-12-30&session=FN", "application/pdf"),
            ("/api/reports/export?type=seating_plan&format=pdf&exam_date=2026-12-30&session=FN", "application/pdf"),
            ("/api/reports/export?type=attendance&format=pdf&exam_date=2026-12-30&session=FN", "application/pdf"),
        ]
        for url, expected_mime in checks:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, f"Failed export: {url}")
            self.assertIn(expected_mime, r.content_type)
            self.assertGreater(len(r.data), 200)

    def test_run_alternate_seat_allocation_slot(self):
        self.assertEqual(self._login().status_code, 200)
        r = self.client.post(
            "/api/allocations/run",
            json={
                "exam_date": "2027-01-04",
                "session": "FN",
                "mode": "alternate_seats",
                "prioritize_accessible": True,
                "replace_existing": True,
            },
        )
        self.assertEqual(r.status_code, 200)
        res = r.get_json()
        self.assertEqual(res["total_students"], 28)
        self.assertEqual(res["allocated_count"], 28)
        self.assertEqual(res["unallocated_count"], 0)


if __name__ == "__main__":
    unittest.main()
