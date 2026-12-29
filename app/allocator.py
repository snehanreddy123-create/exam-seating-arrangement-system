"""Smart Exam Seating Allocation Engine.

Supports:
- Real seat availability checks (hall status, blocked seats, already-occupied slots)
- Accessibility / special-need prioritization (ground-floor / accessible halls & reserved seats)
- Multiple allocation strategies:
    * interleave_exams: Avoid placing adjacent students taking the same exam/subject
    * alternate_seats:  Leave a one-seat buffer between candidates (checkerboard)
    * dept_shuffle:     Avoid placing adjacent students from the same department/section
    * standard:         Sequential row-by-row fill
- Graceful overflow reporting (never silently drops unallocated students)
- Atomic DB persistence with full allocation audit log
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from app import db


SPECIAL_PRIORITY_NEEDS = {"accessible_seat", "scribe"}


def format_seat_label(row_num: int, col_num: int) -> str:
    """Convert 1-indexed (row_num, col_num) into labels like A-01, B-04, AA-02."""
    label = ""
    n = row_num
    while n > 0:
        n, rem = divmod(n - 1, 26)
        label = chr(65 + rem) + label
    return f"{label}-{col_num:02d}"


def build_hall_seats(
    hall: dict[str, Any],
    overrides: dict[tuple[int, int], str],
    occupied: set[tuple[int, int]],
    mode: str,
) -> list[dict[str, Any]]:
    """Return ordered list of usable seat slots for a hall under the given seating mode."""
    num_rows = int(hall["num_rows"])
    num_cols = int(hall["num_cols"])
    max_cap = int(hall["capacity"])

    usable: list[dict[str, Any]] = []
    for r in range(1, num_rows + 1):
        for c in range(1, num_cols + 1):
            if len(usable) >= max_cap:
                break
            status = overrides.get((r, c), "available")
            if status == "blocked" or (r, c) in occupied:
                continue
            # Alternate-seat mode uses checkerboard spacing so no two students sit side-by-side
            # or directly behind each other.
            if mode == "alternate_seats" and ((r + c) % 2 == 1):
                continue
            usable.append(
                {
                    "hall_id": int(hall["id"]),
                    "hall_code": hall["hall_code"],
                    "hall_name": hall["hall_name"],
                    "floor": int(hall["floor"]),
                    "is_accessible": bool(hall["is_accessible"]),
                    "row_num": r,
                    "col_num": c,
                    "seat_label": format_seat_label(r, c),
                    "reserved_accessible": status == "reserved_accessible",
                }
            )
    return usable


def _has_adjacent_conflict(
    grid: dict[tuple[int, int], dict[str, Any]],
    row_num: int,
    col_num: int,
    candidate: dict[str, Any],
    mode: str,
) -> bool:
    """Check left/right and front/back neighbors for seating-rule conflicts."""
    if mode == "standard" or mode == "alternate_seats":
        return False
    neighbors = (
        (row_num, col_num - 1),
        (row_num, col_num + 1),
        (row_num - 1, col_num),
        (row_num + 1, col_num),
    )
    for nr, nc in neighbors:
        other = grid.get((nr, nc))
        if not other:
            continue
        if mode == "interleave_exams" and other["exam_id"] == candidate["exam_id"]:
            return True
        if mode == "dept_shuffle" and (
            other["department"] == candidate["department"]
            and other["section"] == candidate["section"]
        ):
            return True
    return False


def _horizontal_conflict(
    grid: dict[tuple[int, int], dict[str, Any]],
    row_num: int,
    col_num: int,
    candidate: dict[str, Any],
    mode: str,
) -> bool:
    """Check left/right neighbors only (relaxed fallback when full 4-way is impossible)."""
    if mode == "standard" or mode == "alternate_seats":
        return False
    for nr, nc in ((row_num, col_num - 1), (row_num, col_num + 1)):
        other = grid.get((nr, nc))
        if not other:
            continue
        if mode == "interleave_exams" and other["exam_id"] == candidate["exam_id"]:
            return True
        if mode == "dept_shuffle" and (
            other["department"] == candidate["department"]
            and other["section"] == candidate["section"]
        ):
            return True
    return False


def _group_key(candidate: dict[str, Any], mode: str) -> Any:
    if mode == "dept_shuffle":
        return (candidate["department"], candidate["section"])
    return candidate["exam_id"]


def _build_queues(students: list[dict[str, Any]], mode: str) -> dict[Any, deque[dict[str, Any]]]:
    groups: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for student in students:
        groups[_group_key(student, mode)].append(student)
    # Sort each group by roll number for deterministic seating
    queues: dict[Any, deque[dict[str, Any]]] = {}
    for key, members in groups.items():
        members.sort(key=lambda s: s["roll_no"])
        queues[key] = deque(members)
    return queues


def _pick_candidate(
    queues: dict[Any, deque[dict[str, Any]]],
    grid: dict[tuple[int, int], dict[str, Any]],
    row_num: int,
    col_num: int,
    mode: str,
    last_group: Any,
) -> tuple[dict[str, Any] | None, bool, Any]:
    """Select the best next candidate respecting seating rules.

    Returns (candidate, had_conflict, group_key).
    """
    active_keys = [k for k, q in queues.items() if q]
    if not active_keys:
        return None, False, last_group

    # Largest remaining queue first encourages even depletion of large cohorts
    active_keys.sort(key=lambda k: (-len(queues[k]), str(k)))

    if mode == "standard" or mode == "alternate_seats":
        k = active_keys[0]
        return queues[k].popleft(), False, k

    # Pass 1: zero 4-way conflicts, prefer a group different from last_group
    for k in active_keys:
        cand = queues[k][0]
        if k != last_group and not _has_adjacent_conflict(grid, row_num, col_num, cand, mode):
            return queues[k].popleft(), False, k

    # Pass 2: zero 4-way conflicts (allowing last_group)
    for k in active_keys:
        cand = queues[k][0]
        if not _has_adjacent_conflict(grid, row_num, col_num, cand, mode):
            return queues[k].popleft(), False, k

    # Pass 3: avoid left/right conflict even if front/back matches
    for k in active_keys:
        cand = queues[k][0]
        if not _horizontal_conflict(grid, row_num, col_num, cand, mode):
            return queues[k].popleft(), True, k

    # Pass 4: fallback (e.g., single large subject in a hall) — still allocate seat
    k = active_keys[0]
    return queues[k].popleft(), True, k


def compute_allocation(
    students: list[dict[str, Any]],
    halls: list[dict[str, Any]],
    seat_overrides: dict[int, dict[tuple[int, int], str]],
    occupied_by_hall: dict[int, set[tuple[int, int]]],
    mode: str = "interleave_exams",
    prioritize_accessible: bool = True,
) -> dict[str, Any]:
    """Pure allocation solver (no DB side-effects; easily unit-testable)."""
    valid_modes = {"interleave_exams", "standard", "alternate_seats", "dept_shuffle"}
    if mode not in valid_modes:
        mode = "interleave_exams"

    # Sort halls: accessible + lower floor first, then larger capacity, then hall_code
    sorted_halls = sorted(
        [h for h in halls if h.get("status", "active") == "active"],
        key=lambda h: (
            0 if h.get("is_accessible") else 1,
            int(h.get("floor", 0)),
            -int(h.get("capacity", 0)),
            h.get("hall_code", ""),
        ),
    )

    hall_seats: dict[int, list[dict[str, Any]]] = {}
    hall_grids: dict[int, dict[tuple[int, int], dict[str, Any]]] = {}
    for hall in sorted_halls:
        hid = int(hall["id"])
        seats = build_hall_seats(
            hall,
            seat_overrides.get(hid, {}),
            occupied_by_hall.get(hid, set()),
            mode,
        )
        hall_seats[hid] = seats
        hall_grids[hid] = {}

    # Track which seat indices are already assigned per hall
    assigned_positions: dict[int, set[tuple[int, int]]] = defaultdict(set)
    assignments: list[dict[str, Any]] = []
    conflicts_count = 0

    priority_students = [
        s for s in students if prioritize_accessible and s.get("special_need") in SPECIAL_PRIORITY_NEEDS
    ]
    regular_students = [
        s for s in students if not (prioritize_accessible and s.get("special_need") in SPECIAL_PRIORITY_NEEDS)
    ]

    # Step 1: Allocate accessible/scribe students first to reserved or accessible-hall front seats
    accessible_seat_pool: list[dict[str, Any]] = []
    for hall in sorted_halls:
        hid = int(hall["id"])
        for seat in hall_seats[hid]:
            if seat["reserved_accessible"] or seat["is_accessible"]:
                accessible_seat_pool.append(seat)
    accessible_seat_pool.sort(
        key=lambda s: (
            0 if s["reserved_accessible"] else 1,
            0 if s["is_accessible"] else 1,
            s["floor"],
            s["row_num"],
            s["col_num"],
            s["hall_code"],
        )
    )
    # Fallback pool if accessible seats are insufficient
    fallback_pool: list[dict[str, Any]] = []
    seen_acc = {(s["hall_id"], s["row_num"], s["col_num"]) for s in accessible_seat_pool}
    for hall in sorted_halls:
        hid = int(hall["id"])
        for seat in hall_seats[hid]:
            key = (seat["hall_id"], seat["row_num"], seat["col_num"])
            if key not in seen_acc:
                fallback_pool.append(seat)
    priority_pool = accessible_seat_pool + fallback_pool

    priority_students.sort(key=lambda s: (s["exam_id"], s["roll_no"]))
    unallocated_priority: list[dict[str, Any]] = []
    pool_idx = 0
    for student in priority_students:
        if pool_idx >= len(priority_pool):
            unallocated_priority.append(student)
            continue
        seat = priority_pool[pool_idx]
        pool_idx += 1
        hid = seat["hall_id"]
        pos = (seat["row_num"], seat["col_num"])
        assigned_positions[hid].add(pos)
        hall_grids[hid][pos] = student
        assignments.append({**student, **seat})

    # Step 2: Allocate remaining students across halls honoring seating mode
    queues = _build_queues(regular_students, mode)
    last_group: Any = None
    for hall in sorted_halls:
        hid = int(hall["id"])
        for seat in hall_seats[hid]:
            pos = (seat["row_num"], seat["col_num"])
            if pos in assigned_positions[hid]:
                continue
            cand, had_conflict, last_group = _pick_candidate(
                queues, hall_grids[hid], seat["row_num"], seat["col_num"], mode, last_group
            )
            if cand is None:
                break
            if had_conflict:
                conflicts_count += 1
            assigned_positions[hid].add(pos)
            hall_grids[hid][pos] = cand
            assignments.append({**cand, **seat})

    unallocated: list[dict[str, Any]] = list(unallocated_priority)
    for q in queues.values():
        unallocated.extend(list(q))

    halls_used_ids = sorted({a["hall_id"] for a in assignments})
    total_available_seats = sum(len(v) for v in hall_seats.values())
    utilization_pct = (
        round((len(assignments) / total_available_seats) * 100, 1)
        if total_available_seats > 0
        else 0.0
    )

    notes: list[str] = []
    if unallocated:
        notes.append(
            f"{len(unallocated)} student(s) could not be allocated due to insufficient available seats."
        )
    if mode == "interleave_exams" and len({s["exam_id"] for s in students}) == 1 and conflicts_count > 0:
        notes.append(
            "Only one exam is in this slot; add co-scheduled exams or switch to 'alternate_seats' / 'dept_shuffle' for zero same-subject adjacency."
        )
    elif conflicts_count > 0:
        notes.append(
            f"{conflicts_count} seat(s) required relaxed adjacency because one cohort exceeded half the hall seats."
        )
    else:
        notes.append("All seating constraints satisfied with zero adjacency conflicts.")

    return {
        "assignments": assignments,
        "unallocated": unallocated,
        "total_students": len(students),
        "allocated_count": len(assignments),
        "unallocated_count": len(unallocated),
        "available_seats": total_available_seats,
        "halls_used": len(halls_used_ids),
        "halls_used_ids": halls_used_ids,
        "utilization_pct": utilization_pct,
        "conflicts_count": conflicts_count,
        "mode_used": mode,
        "summary_note": " ".join(notes),
    }


def run_slot_allocation(
    exam_date: str,
    session: str,
    exam_ids: list[int] | None = None,
    hall_ids: list[int] | None = None,
    mode: str = "interleave_exams",
    prioritize_accessible: bool = True,
    replace_existing: bool = True,
) -> dict[str, Any]:
    """Fetch eligible students & halls from DB, compute seating plan, and persist atomically."""
    if exam_ids:
        placeholders = ",".join(["%s"] * len(exam_ids))
        exams = db.query_all(
            f"SELECT * FROM exams WHERE exam_date = %s AND session = %s AND id IN ({placeholders}) ORDER BY exam_code",
            [exam_date, session, *exam_ids],
        )
    else:
        exams = db.query_all(
            "SELECT * FROM exams WHERE exam_date = %s AND session = %s ORDER BY exam_code",
            [exam_date, session],
        )

    if not exams:
        raise ValueError(f"No exams found for {exam_date} ({session}).")

    target_exam_ids = [int(e["id"]) for e in exams]

    if replace_existing:
        placeholders = ",".join(["%s"] * len(target_exam_ids))
        db.execute(
            f"DELETE FROM seat_allocations WHERE exam_date = %s AND session = %s AND exam_id IN ({placeholders})",
            [exam_date, session, *target_exam_ids],
            commit=False,
        )

    # Gather eligible students for each selected exam; prevent duplicate assignment across exams
    students: list[dict[str, Any]] = []
    seen_student_ids: set[int] = set()
    for exam in exams:
        dept = exam["department"]
        sem = int(exam["semester"])
        rows = db.query_all(
            "SELECT * FROM students WHERE department = %s AND semester = %s ORDER BY roll_no",
            [dept, sem],
        )
        for st in rows:
            sid = int(st["id"])
            if sid in seen_student_ids:
                continue
            seen_student_ids.add(sid)
            students.append(
                {
                    "student_id": sid,
                    "roll_no": st["roll_no"],
                    "student_name": st["full_name"],
                    "department": st["department"],
                    "semester": int(st["semester"]),
                    "section": st["section"],
                    "special_need": st["special_need"],
                    "exam_id": int(exam["id"]),
                    "exam_code": exam["exam_code"],
                    "subject_name": exam["subject_name"],
                }
            )

    if not students:
        db.rollback()
        raise ValueError("No eligible students matched the selected exam(s) department and semester.")

    if hall_ids:
        placeholders = ",".join(["%s"] * len(hall_ids))
        halls = db.query_all(
            f"SELECT * FROM exam_halls WHERE id IN ({placeholders}) ORDER BY is_accessible DESC, floor ASC, capacity DESC",
            hall_ids,
        )
    else:
        halls = db.query_all(
            "SELECT * FROM exam_halls WHERE status = 'active' ORDER BY is_accessible DESC, floor ASC, capacity DESC"
        )

    if not halls:
        db.rollback()
        raise ValueError("No active exam halls available for allocation.")

    hall_id_list = [int(h["id"]) for h in halls]
    h_placeholders = ",".join(["%s"] * len(hall_id_list))

    override_rows = db.query_all(
        f"SELECT hall_id, row_num, col_num, seat_status FROM hall_seat_overrides WHERE hall_id IN ({h_placeholders})",
        hall_id_list,
    )
    overrides: dict[int, dict[tuple[int, int], str]] = defaultdict(dict)
    for ov in override_rows:
        overrides[int(ov["hall_id"])][(int(ov["row_num"]), int(ov["col_num"]))] = ov["seat_status"]

    occupied_rows = db.query_all(
        f"SELECT hall_id, row_num, col_num FROM seat_allocations WHERE exam_date = %s AND session = %s AND hall_id IN ({h_placeholders})",
        [exam_date, session, *hall_id_list],
    )
    occupied: dict[int, set[tuple[int, int]]] = defaultdict(set)
    for oc in occupied_rows:
        occupied[int(oc["hall_id"])].add((int(oc["row_num"]), int(oc["col_num"])))

    result = compute_allocation(
        students=students,
        halls=halls,
        seat_overrides=overrides,
        occupied_by_hall=occupied,
        mode=mode,
        prioritize_accessible=prioritize_accessible,
    )

    try:
        if result["assignments"]:
            insert_params = [
                (
                    a["exam_id"],
                    a["student_id"],
                    a["hall_id"],
                    exam_date,
                    session,
                    a["row_num"],
                    a["col_num"],
                    a["seat_label"],
                )
                for a in result["assignments"]
            ]
            db.execute_many(
                """
                INSERT INTO seat_allocations
                    (exam_id, student_id, hall_id, exam_date, session, row_num, col_num, seat_label)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                insert_params,
                commit=False,
            )

        # Update exam statuses and seating mode
        allocated_exam_ids = {a["exam_id"] for a in result["assignments"]}
        for eid in target_exam_ids:
            new_status = "allocated" if eid in allocated_exam_ids else "scheduled"
            db.execute(
                "UPDATE exams SET status = %s, seating_mode = %s WHERE id = %s",
                [new_status, mode, eid],
                commit=False,
            )

        # Record audit log
        db.execute(
            """
            INSERT INTO allocation_runs
                (exam_date, session, mode_used, total_students, allocated_count,
                 unallocated_count, halls_used, conflicts_count, summary_note)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                exam_date,
                session,
                mode,
                result["total_students"],
                result["allocated_count"],
                result["unallocated_count"],
                result["halls_used"],
                result["conflicts_count"],
                result["summary_note"],
            ],
            commit=False,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "exam_date": exam_date,
        "session": session,
        "exams_count": len(exams),
        "total_students": result["total_students"],
        "allocated_count": result["allocated_count"],
        "unallocated_count": result["unallocated_count"],
        "available_seats": result["available_seats"],
        "halls_used": result["halls_used"],
        "utilization_pct": result["utilization_pct"],
        "conflicts_count": result["conflicts_count"],
        "mode_used": result["mode_used"],
        "summary_note": result["summary_note"],
        "unallocated": [
            {
                "roll_no": u["roll_no"],
                "student_name": u["student_name"],
                "department": u["department"],
                "exam_code": u["exam_code"],
                "special_need": u["special_need"],
            }
            for u in result["unallocated"]
        ],
    }
