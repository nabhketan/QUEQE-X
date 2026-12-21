# QUEQE X – Smart Canteen Queue Management System

**"Skip the Queue, Not the Food."**

QUEQE X is a full-stack smart canteen ordering and real-time queue management web application with two synchronized portals:
1. **Student Portal** (`/student/login`, `/student/app`) – Registration/Login, Personalized Dashboard, Searchable & Filterable Food Menu, Shopping Cart & Checkout, Unique Queue Token Generation, 5-Stage Live Queue Tracker, Order History, and Profile Management.
2. **Administrative / Staff Portal** (`/admin/login`, `/admin/dashboard`) – Role-Protected Staff Login, Real-Time KPI & Chart.js Dashboard, Live Order Management, Queue Flow Controls (Open/Close, Pause/Resume, Prep Time & Counter Config), Menu CRUD with Image Upload, Inventory Management with Auto-Sync, Analytics & Reports, Student Management, and Settings.

---

## Technology Stack

- **Backend:** Python 3, Flask, Werkzeug (password hashing & session security)
- **Database:** SQLite (`database/schema.sql` with 10 normalized tables, abstracted in `database/db.py` for future MySQL/PostgreSQL migration)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript, Chart.js 4, Font Awesome 6, Google Fonts (Inter & Poppins)

---

## Project Structure

```
queqe-x/
├── app.py                  # Flask app factory & entry point
├── config.py               # App configuration & DB URI settings
├── requirements.txt        # Python dependencies
├── database/
│   ├── db.py               # DB connection & query helpers
│   ├── schema.sql          # 10-table relational schema
│   └── seed.py             # Initial sample data & food SVG assets
├── routes/
│   ├── auth.py             # Student & Admin auth, RBAC decorators, profiles
│   ├── pages.py            # HTML route handlers
│   ├── queue_helpers.py    # Queue position & wait-time estimation engine
│   ├── student_api.py      # Student REST APIs
│   └── admin_api.py        # Admin REST APIs
├── static/
│   ├── css/                # main.css, student.css, admin.css
│   ├── js/                 # api.js, student_auth.js, student_app.js, admin_auth.js, admin_app.js
│   └── uploads/food/       # Uploaded & default food images
├── templates/              # Jinja2 templates for Landing, Student & Admin UIs
└── tests/
    └── test_queqex.py      # End-to-end pytest suite
```

---

## Installation & Running

1. **Create & activate virtual environment** (from `queqe-x/`):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(If using MSYS2 Python on Windows, activate with `.\.venv\bin\python.exe`.)*

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Run the application** (automatically initializes `queqe_x.db` and seeds sample data on first run):
   ```powershell
   python app.py
   ```
   Open **http://127.0.0.1:5000** in your browser.

---

## SMTP Email Configuration (Required for OTP Verification)

Copy `.env.example` to `.env` and configure your SMTP credentials:

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=queqex@gmail.com
SMTP_PASSWORD=YOUR_GMAIL_APP_PASSWORD
SENDER_EMAIL=queqex@gmail.com
```

*(Note: `.env` is listed in `.gitignore` so credentials are never committed.)*

---

## Default Demo Credentials

- **Admin Portal (`/admin/login`):**
  - Username: `admin` | Password: `admin@123` *(Change this default password in **Account & Security** after your first login.)*
  - Staff Username: `staff` | Password: `Staff@123`
- **Student Portal (`/student/login`):**
  - Email: `aarav@college.edu` (or Student ID `STU2026001`) | Password: `Student@123`

---

## Running Tests

```powershell
pytest -q
```

---

## Deploying on Render (via GitHub)

- **Root Directory:** `queqe-x` (if deploying from a monorepo containing `queqe-x/`)
- **Build Command:**
  ```bash
  pip install -r requirements.txt
  ```
- **Start Command:**
  ```bash
  gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120
  ```
- **Required Environment Variables on Render:**
  - `QUEQEX_ENV=production`
  - `QUEQEX_SECRET_KEY=<strong-random-hex-secret>`
  - `SMTP_HOST=smtp.gmail.com`
  - `SMTP_PORT=587`
  - `SMTP_USERNAME=queqex@gmail.com`
  - `SMTP_PASSWORD=<your-16-char-gmail-app-password>`
  - `SENDER_EMAIL=queqex@gmail.com`
  - `QUEQEX_SQLITE_PATH=/var/data/queqe_x.db` *(if using a Render Persistent Disk mounted at `/var/data`)*

> **Database Persistence Note:** Render's default container filesystem is ephemeral—any SQLite file stored in the repo directory will reset on redeploys or service restarts. For production persistence, either attach a **Render Persistent Disk** (`/var/data`) and set `QUEQEX_SQLITE_PATH=/var/data/queqe_x.db`, or migrate `database/db.py` to **Render Managed PostgreSQL** (`psycopg2-binary`).

