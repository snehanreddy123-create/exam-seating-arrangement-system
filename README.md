# Exam Seating Arrangement System

A full-stack web application built with **Python (Flask)**, **MySQL**, **HTML**, **CSS**, and **JavaScript** that automates exam hall seat allocation based on seat availability and exam requirements, and generates printable hall-wise seating plans and student allocation reports.

- **Live Demo:** https://exam-seating-arrangement-system-eqrn.onrender.com (demo login: `admin` / `admin123`)
- **Public Student Seat Lookup:** https://exam-seating-arrangement-system-eqrn.onrender.com/lookup (try `CS23004`, `EC23012`, or `ME23007`)

> Note: The live demo runs on Render's free tier, so the first request after inactivity may take ~30–60 seconds to wake up.

---

## Key Features

- **Automated Seating Allocation Engine (`app/allocator.py`)**
  - Respects real seat availability (`active` vs. `maintenance` halls, individually **blocked** seats, and already-occupied seats for the same date & session).
  - Enforces configurable exam requirements:
    - **Interleave Exams** — avoids placing adjacent students writing the same exam/subject in combined sessions.
    - **Alternate Seats** — enforces checkerboard empty-seat buffers for high-stakes exams.
    - **Department / Section Shuffle** — prevents students from the same department/section sitting side-by-side.
    - **Standard Sequential** — row-by-row fill ordered by roll number / USN.
  - Prioritizes **accessible / ground-floor halls and reserved seats** for students flagged with `accessible_seat` or `scribe` requirements.
  - Uses Python's **Timsort** (`list.sort` / `sorted`) for deterministic sorting by roll number/USN and SQL `ORDER BY` for sorted queries and reports.
  - Reports overflow explicitly (never silently drops unallocated students) and records an **allocation audit log**.

- **Interactive Hall-wise Seating Plans**
  - Classroom grid with blackboard/invigilator desk header, row labels (`A`, `B`, `C`...), column numbers, color-coded subjects, and special-need markers.
  - **Manual Move / Swap**: click any student seat to inspect details, move to an empty seat, or swap two students within the same hall atomically.
  - **A4 Landscape Print View** (`@media print` CSS).

- **Management Console (Admin CRUD)**
  - **Exam Halls:** dimensions, capacity, accessibility flag, maintenance status, and click-to-toggle **Seat Availability Matrix Editor** (`Available` / `Blocked` / `Reserved Accessible`).
  - **Students:** search, filter by department/semester/special need, CRUD, and **bulk CSV import** (with downloadable template).
  - **Exams:** schedule single or co-scheduled exams per date & session (`FN` / `AN`) with preferred seating rules.

- **Automated Reports & Exports (`app/reports.py`)**
  - **Hall-wise Seating Plan PDF** (one landscape page per hall with color-coded seat grid & legend).
  - **Hall-wise Attendance Sheet PDF** (portrait sign-in sheet with answer booklet & signature columns).
  - **Student Allocation Master Report** in **Excel (`.xlsx`)** (with auto-filter & Hall Summary tab), **CSV**, and **PDF**.

- **Public Student Seat Lookup (`/lookup`)**
  - Students enter their Roll No. / USN (e.g., `CS23004`, `EC23012`, `ME23007`) without logging in to view their assigned hall, floor, seat label, exam timing, and a mini hall preview highlighting their exact seat.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| Backend | Python 3.12, Flask 3.1.2 |
| Database | MySQL 8.0+ (`PyMySQL`) — schema in [`database/schema.sql`](database/schema.sql); zero-setup SQLite fallback for local demos |
| Frontend | HTML5, CSS3 (responsive + print stylesheet), Vanilla JavaScript (`fetch` API) |
| Reports | `fpdf2` (PDF seating plans & attendance sheets), `openpyxl` (Excel `.xlsx`), stdlib `csv` |
| Auth | Session-based auth with `Werkzeug` password hashing |

---

## Architecture

```mermaid
flowchart LR
    U[Admin / Student Browser] -->|HTML / CSS / JS| F[Flask App]
    F --> A[Allocation Engine<br/>app/allocator.py]
    F --> R[Report Generators<br/>app/reports.py]
    F --> D[DB Layer<br/>app/db.py]
    A --> D
    R --> D
    D -->|Primary| M[(MySQL 8.0+)]
    D -->|Local Fallback| S[(SQLite)]
```

---

## Quick Start

### 1. Clone & Install Dependencies

```bash
git clone <your-repo-url>
cd "exam seating"
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Database

#### Option A: MySQL (Recommended / Production)
1. Ensure MySQL 8.0+ is running.
2. Import the schema and optional seed data:
   ```bash
   mysql -u root -p < database/schema.sql
   mysql -u root -p exam_seating_db < database/seed.sql
   ```
3. Copy `.env.example` to `.env` and update your MySQL credentials:
   ```env
   DB_BACKEND=mysql
   MYSQL_HOST=127.0.0.1
   MYSQL_PORT=3306
   MYSQL_USER=root
   MYSQL_PASSWORD=your_mysql_password
   MYSQL_DATABASE=exam_seating_db
   AUTO_SEED=true
   ```

#### Option B: Zero-Setup Local Demo (SQLite Fallback)
If MySQL isn't installed on your machine, leave `DB_BACKEND=auto` (default) or set `DB_BACKEND=sqlite` in `.env` — the app initializes and seeds a local SQLite database (`instance/exam_seating.db`) mirroring the exact MySQL schema.

### 3. Run the Application

```bash
python run.py
```

Open **http://127.0.0.1:5000**

- **Demo Admin Login:** `admin` / `admin123`
- **Public Student Lookup:** http://127.0.0.1:5000/lookup

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

Tests verify the allocation algorithm (interleaving, alternate seats, accessibility prioritization, blocked seats, overflow reporting), REST API CRUD, bulk CSV import, manual seat swaps, public lookup, and all CSV/XLSX/PDF report exports.

---

## Key REST API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health & active database backend |
| `GET` | `/api/dashboard` | KPIs, exam slots, hall utilization, recent runs |
| `GET/POST/PUT/DELETE` | `/api/halls`, `/api/halls/<id>` | Exam halls CRUD |
| `GET/PUT` | `/api/halls/<id>/seats` | Toggle blocked / accessible-reserved seats |
| `GET/POST/PUT/DELETE` | `/api/students`, `/api/students/<id>` | Students CRUD & filtering |
| `POST` | `/api/students/import` | Bulk CSV student import |
| `GET/POST/PUT/DELETE` | `/api/exams`, `/api/exams/<id>` | Exam schedule CRUD |
| `POST` | `/api/allocations/run` | Run automated seating allocation for a slot |
| `POST` | `/api/allocations/move` | Move or swap a student seat |
| `DELETE` | `/api/allocations/clear` | Clear allocations for a date/session slot |
| `GET` | `/api/seating-plan` | Hall-wise seating matrix JSON |
| `GET` | `/api/lookup?roll_no=...` | Public student seat lookup |
| `GET` | `/api/reports/export` | Export `seating_plan`, `attendance`, or `allocations` (`csv`/`xlsx`/`pdf`) |

---

## Project Structure

```text
exam-seating/
├── app/
│   ├── __init__.py          # Flask app factory
│   ├── config.py            # Environment configuration
│   ├── db.py                # Unified MySQL / SQLite DB layer
│   ├── schema_sqlite.sql    # SQLite mirror schema for zero-setup demo
│   ├── allocator.py         # Smart seating allocation engine
│   ├── reports.py           # CSV, Excel (.xlsx), and PDF report generators
│   ├── seed_data.py         # Idempotent sample dataset seeder (84 students, 4 halls, 6 exams)
│   ├── routes/              # Auth, HTML views, and REST API blueprints
│   ├── templates/           # Jinja2 / HTML5 templates
│   └── static/              # CSS3 (responsive + print) & modular Vanilla JS
├── database/
│   ├── schema.sql           # Production MySQL 8.0+ DDL (tables, constraints, view)
│   └── seed.sql             # Sample MySQL seed data
├── sample_data/
│   └── students_sample.csv  # Sample CSV for testing bulk student import
├── tests/
│   └── test_app.py          # Unit & integration tests
├── .env.example
├── .gitignore
├── requirements.txt
├── run.py
└── README.md
```

---

## License

Built for academic and portfolio demonstration.
