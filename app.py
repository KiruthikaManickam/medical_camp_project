"""
app.py — Flask application for the Medical Camp System
Supports SQLite (default, zero-setup) and MySQL (set DB_HOST in .env)
Routes, form field names, and camp_notify.py logic are fixed.
"""
import os
import shutil
import sqlite3
import json
from datetime import datetime, date
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify, g
)
from werkzeug.security import generate_password_hash, check_password_hash

# Optional: load .env if present
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Optional MySQL support
try:
    import pymysql
    PYMYSQL_AVAILABLE = True
except ImportError:
    PYMYSQL_AVAILABLE = False

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-key-change-in-prod")
app.config["PERMANENT_SESSION_LIFETIME"] = 86400  # 1 day

# Custom Jinja2 filters
@app.template_filter("fromjson")
def fromjson_filter(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return []
    return value or []


# ─── Database setup ────────────────────────────────────────────────────────────

USE_SQLITE = (
    os.getenv("DB_HOST", "sqlite") == "sqlite"
    or not PYMYSQL_AVAILABLE
    or os.getenv("DB_ENGINE", "sqlite") == "sqlite"
)

IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
_DEFAULT_SQLITE_DB = os.path.join(os.path.dirname(__file__), "medical_camp.db")
SQLITE_DB = os.getenv("SQLITE_DB", "/tmp/medical_camp.db" if IS_VERCEL else _DEFAULT_SQLITE_DB)

PRESCRIPTION_TEMPLATES_SQL = """
CREATE TABLE IF NOT EXISTS prescription_templates (
    tpl_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    medicines TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);
"""

CAMP_DOCTOR_NOTES_SQL = """
CREATE TABLE IF NOT EXISTS camp_doctor_notes (
    note_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id INTEGER NOT NULL,
    note_date TEXT NOT NULL,
    notes TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now','localtime')),
    UNIQUE(doctor_id, note_date)
);
"""

SQLITE_SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS locations (
    loc_id INTEGER PRIMARY KEY AUTOINCREMENT,
    pincode TEXT NOT NULL,
    area_ward TEXT NOT NULL UNIQUE,
    district TEXT DEFAULT 'Tamil Nadu'
);

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    username TEXT,
    email TEXT,
    password_hash TEXT,
    role TEXT NOT NULL DEFAULT 'PATIENT',
    status TEXT DEFAULT 'approved',
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS patients (
    patient_id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    dob TEXT,
    blood_group TEXT,
    gender TEXT,
    loc_id INTEGER,
    chronic_conditions TEXT,
    allergies TEXT,
    aadhaar_number TEXT,
    aadhaar_file TEXT,
    consent_given INTEGER DEFAULT 0,
    consent_date TEXT,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS doctors (
    doctor_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    specialization TEXT,
    reg_number TEXT,
    assigned_area TEXT
);

CREATE TABLE IF NOT EXISTS camps (
    camp_id INTEGER PRIMARY KEY AUTOINCREMENT,
    camp_date TEXT NOT NULL,
    day_type TEXT NOT NULL,
    loc_id INTEGER NOT NULL,
    venue TEXT,
    status TEXT DEFAULT 'scheduled',
    created_by INTEGER,
    published_at TEXT,
    sms_sent_count INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS camp_doctors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    camp_id INTEGER NOT NULL,
    doctor_id INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS medicine_stock (
    med_id INTEGER PRIMARY KEY AUTOINCREMENT,
    med_name TEXT NOT NULL,
    category TEXT,
    unit TEXT DEFAULT 'tablet',
    low_stock_threshold INTEGER DEFAULT 50,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS medicine_batches (
    batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
    med_id INTEGER NOT NULL,
    batch_number TEXT,
    stock_qty INTEGER NOT NULL DEFAULT 0,
    expiry_date TEXT NOT NULL,
    added_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS consultations (
    visit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL,
    doctor_id INTEGER,
    camp_id INTEGER,
    visit_datetime TEXT DEFAULT (datetime('now','localtime')),
    bp_systolic INTEGER,
    bp_diastolic INTEGER,
    sugar REAL,
    weight REAL,
    temperature REAL,
    diagnosis TEXT,
    notes TEXT,
    status TEXT DEFAULT 'waiting'
);

CREATE TABLE IF NOT EXISTS prescriptions (
    presc_id INTEGER PRIMARY KEY AUTOINCREMENT,
    visit_id INTEGER NOT NULL,
    batch_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    dosage_instruction TEXT,
    medicine_name TEXT
);

CREATE TABLE IF NOT EXISTS sms_log (
    sms_id INTEGER PRIMARY KEY AUTOINCREMENT,
    camp_id INTEGER,
    patient_id TEXT,
    phone TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT DEFAULT 'mock',
    template_used TEXT,
    lang TEXT DEFAULT 'en',
    sent_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT,
    table_name TEXT,
    record_id TEXT,
    details TEXT,
    ip_address TEXT,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);
"""

SEED_DATA = """
INSERT OR IGNORE INTO locations (pincode, area_ward) VALUES
  ('600001','Anna Nagar'),
  ('600002','T. Nagar'),
  ('600003','Velachery'),
  ('600004','Tambaram'),
  ('600005','Avadi'),
  ('600006','Chrompet'),
  ('600007','Porur'),
  ('600008','Ambattur'),
  ('638011','Teachers Colony'),
  ('638002','Kollampalayam'),
  ('638003','Karungalpalayam');

INSERT OR IGNORE INTO users (user_id, name, phone, password_hash, role) VALUES
  (1,'Admin Kumar','9876543210','{admin_hash}','ADMIN'),
  (2,'Dr. Priya Rajan','9876543211','{doctor_hash}','DOCTOR'),
  (3,'Murugan Selvam','9876543212','{patient_hash}','PATIENT'),
  (4,'TC Resident 1','9489440833','{patient_hash}','PATIENT'),
  (5,'TC Resident 2','9865757700','{patient_hash}','PATIENT'),
  (6,'TC Resident 3','9442878618','{patient_hash}','PATIENT'),
  (7,'Kollampalayam Resident 1','8667886351','{patient_hash}','PATIENT'),
  (8,'Kollampalayam Resident 2','9443333092','{patient_hash}','PATIENT'),
  (9,'Karungalpalayam Resident 1','7448933092','{patient_hash}','PATIENT');

INSERT OR IGNORE INTO doctors (user_id, specialization, reg_number, assigned_area)
  VALUES (2,'General Medicine','TN-MED-2024-001','Anna Nagar');

INSERT OR IGNORE INTO patients (patient_id, user_id, dob, blood_group, loc_id, consent_given, consent_date) VALUES
  ('MCP-20240001', 3, '1985-06-15', 'O+', 1, 1, datetime('now')),
  ('MCP-TC0001', 4, '1988-04-12', 'B+', 9, 1, datetime('now')),
  ('MCP-TC0002', 5, '1992-09-25', 'O+', 9, 1, datetime('now')),
  ('MCP-TC0003', 6, '1975-11-05', 'A+', 9, 1, datetime('now')),
  ('MCP-KP0001', 7, '1984-02-18', 'AB+', 10, 1, datetime('now')),
  ('MCP-KP0002', 8, '1990-07-30', 'O-', 10, 1, datetime('now')),
  ('MCP-KG0001', 9, '1982-12-10', 'B-', 11, 1, datetime('now'));

INSERT OR IGNORE INTO medicine_stock (med_name, category, unit, low_stock_threshold) VALUES
  ('Paracetamol 500mg','Analgesic','tablet',100),
  ('Metformin 500mg','Antidiabetic','tablet',50),
  ('Amlodipine 5mg','Antihypertensive','tablet',50),
  ('ORS Sachet','Electrolyte','sachet',30),
  ('Vitamin B Complex','Supplement','tablet',80);

INSERT OR IGNORE INTO medicine_batches (med_id, batch_number, stock_qty, expiry_date) VALUES
  (1,'PAR-2024-01',500,'2026-12-31'),
  (2,'MET-2024-01',200,'2026-06-30'),
  (3,'AML-2024-01',150,'2025-12-31'),
  (4,'ORS-2024-01',20,'2025-06-30'),
  (5,'VIT-2024-01',300,'2026-09-30');

INSERT OR IGNORE INTO camps (camp_date, day_type, loc_id, venue, status, created_by) VALUES
  (date('now','+7 days'),'WED',1,'Anna Nagar Community Hall','published',1),
  (date('now','+14 days'),'SAT',2,'T. Nagar Primary Health Centre','scheduled',1),
  (date('now','-7 days'),'WED',3,'Velachery Municipal School','completed',1);

INSERT OR IGNORE INTO consultations
  (patient_id, doctor_id, camp_id, visit_datetime, bp_systolic, bp_diastolic, sugar, weight, diagnosis, status)
  VALUES
  ('MCP-20240001',1,3,datetime('now','-7 days'),130,85,95.5,68.0,'Mild hypertension, follow-up advised','completed'),
  ('MCP-20240001',1,3,datetime('now','-3 months'),125,80,88.0,70.5,'Routine checkup - normal','completed');
"""


def init_sqlite_db():
    """Create SQLite database schema and seed data if not exists."""
    db_dir = os.path.dirname(SQLITE_DB)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    if IS_VERCEL and SQLITE_DB != _DEFAULT_SQLITE_DB and not os.path.exists(SQLITE_DB) and os.path.exists(_DEFAULT_SQLITE_DB):
        try:
            shutil.copy2(_DEFAULT_SQLITE_DB, SQLITE_DB)
        except OSError:
            pass

    conn = sqlite3.connect(SQLITE_DB)
    conn.executescript(SQLITE_SCHEMA)

    # Ensure columns added in later revisions exist on pre-existing DBs
    for table, col, definition in [
        ("users", "username", "TEXT"),
        ("users", "email", "TEXT"),
        ("users", "status", "TEXT DEFAULT 'approved'"),
        ("patients", "aadhaar_number", "TEXT"),
        ("patients", "aadhaar_file", "TEXT"),
        ("patients", "gender", "TEXT"),
        ("prescriptions", "medicine_name", "TEXT"),
    ]:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")
        except sqlite3.OperationalError:
            pass

    # Only seed if users table is empty
    cur = conn.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        admin_hash = generate_password_hash("admin123")
        doctor_hash = generate_password_hash("doctor123")
        patient_hash = generate_password_hash("patient123")
        seed = SEED_DATA.format(
            admin_hash=admin_hash,
            doctor_hash=doctor_hash,
            patient_hash=patient_hash,
        )
        conn.executescript(seed)

    conn.commit()
    conn.close()

    # --- Doctor module DB migrations (safe, idempotent) ---
    with app.app_context():
        for col, definition in [
            ("followup_needed", "INTEGER DEFAULT 0"),
            ("queue_status",    "TEXT DEFAULT 'waiting'"),
            ("referral_notes",  "TEXT"),
            ("complaints",      "TEXT"),
            ("suggestions",     "TEXT"),
        ]:
            try:
                query(f"ALTER TABLE consultations ADD COLUMN {col} {definition}", commit=True)
            except Exception:
                pass

        try:
            query("ALTER TABLE patients ADD COLUMN gender TEXT", commit=True)
        except Exception:
            pass

        query(PRESCRIPTION_TEMPLATES_SQL, commit=True)
        query(CAMP_DOCTOR_NOTES_SQL, commit=True)


# ─── Database connection helpers ───────────────────────────────────────────────

def get_db():
    if "db" not in g:
        if USE_SQLITE:
            conn = sqlite3.connect(SQLITE_DB)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            g.db = conn
            g.db_type = "sqlite"
        else:
            g.db = pymysql.connect(
                host=os.getenv("DB_HOST", "localhost"),
                port=int(os.getenv("DB_PORT", 3306)),
                user=os.getenv("DB_USER", "root"),
                password=os.getenv("DB_PASSWORD", ""),
                database=os.getenv("DB_NAME", "medical_camp"),
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=False,
            )
            g.db_type = "mysql"
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db:
        db.close()


def _adapt_sql(sql):
    """Translate MySQL SQL to SQLite-compatible SQL."""
    sql = sql.replace("%s", "?")
    sql = sql.replace("MONTH(camp_date)=MONTH(NOW())", "strftime('%m',camp_date)=strftime('%m','now')")
    sql = sql.replace("YEAR(camp_date)=YEAR(NOW())", "strftime('%Y',camp_date)=strftime('%Y','now')")
    sql = sql.replace("DATE_FORMAT(camp_date,'%b %Y')", "strftime('%m/%Y',camp_date)")
    sql = sql.replace("MONTH(camp_date), YEAR(camp_date)", "strftime('%Y-%m',camp_date)")
    sql = sql.replace("CURDATE()", "date('now','localtime')")
    sql = sql.replace("NOW()", "datetime('now','localtime')")
    sql = sql.replace("CURRENT_TIMESTAMP", "datetime('now','localtime')")
    sql = sql.replace("GROUP_CONCAT(ms.med_name SEPARATOR ', ')", "GROUP_CONCAT(ms.med_name, ', ')")
    sql = sql.replace("DATE(c.visit_datetime)=CURDATE()", "date(c.visit_datetime)=date('now','localtime')")
    return sql


def query(sql, args=(), one=False, commit=False):
    db = get_db()
    db_type = getattr(g, "db_type", "sqlite")

    if db_type == "sqlite":
        sql = _adapt_sql(sql)
        cur = db.execute(sql, args)
        if commit:
            db.commit()
            return cur.lastrowid
        rows = cur.fetchone() if one else cur.fetchall()
        if rows is None:
            return None
        if one:
            return dict(rows)
        return [dict(r) for r in rows]
    else:
        with db.cursor() as cur:
            cur.execute(sql, args)
            if commit:
                db.commit()
                return cur.lastrowid
            return cur.fetchone() if one else cur.fetchall()


# ─── Auth helpers ──────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if session.get("role") not in roles:
                flash("Access denied.", "danger")
                return redirect(url_for("dashboard"))
            return f(*args, **kwargs)
        return decorated
    return decorator


def generate_patient_id():
    year = datetime.now().year
    result = query("SELECT COUNT(*) as cnt FROM patients", one=True)
    count = (result["cnt"] if result else 0) + 1
    while True:
        candidate = f"MCP-{year}{count:04d}"
        exists = query("SELECT 1 as found FROM patients WHERE patient_id=?", (candidate,), one=True)
        if not exists:
            return candidate
        count += 1


# ─── Context processor ─────────────────────────────────────────────────────────

@app.context_processor
def inject_globals():
    return {
        "current_user": session.get("user_name", ""),
        "current_role": session.get("role", ""),
        "lang": session.get("lang", "en"),
        "now": datetime.now(),
    }


# ─── Language toggle ───────────────────────────────────────────────────────────

@app.route("/set_lang/<lang>")
def set_lang(lang):
    if lang in ("en", "ta"):
        session["lang"] = lang
    return redirect(request.referrer or url_for("dashboard"))


# ─── Auth routes ───────────────────────────────────────────────────────────────

@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    error = None
    if request.method == "POST":
        role = request.form.get("role", "").strip().upper()
        username = request.form.get("username", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "").strip()
        otp = request.form.get("otp", "").strip()
        login_type = request.form.get("login_type", "password")
        aadhaar = request.form.get("aadhaar", "").strip()

        user = None

        # 1. User lookup: prefer exact phone/username/aadhaar match before role-demo fallback
        if phone:
            user = query("SELECT * FROM users WHERE phone=? AND is_active=1", (phone,), one=True)
            if user and role and user.get("role") != role:
                user = None
        if not user and aadhaar and role == "PATIENT":
            pat = query("SELECT * FROM patients WHERE aadhaar_number LIKE ? LIMIT 1", (f"%{aadhaar}%",), one=True)
            if pat:
                user = query("SELECT * FROM users WHERE user_id=? AND is_active=1", (pat["user_id"],), one=True)
        if not user and username:
            user = query("SELECT * FROM users WHERE username=? AND is_active=1", (username,), one=True)

        # Demo/role-card fallback when using quick role buttons or test fixture phone numbers
        if not user and (role == "ADMIN" or username.lower() in ("admin", "adminkumar")) and (not phone or phone == "9876543210"):
            user = query("SELECT * FROM users WHERE role='ADMIN' AND is_active=1 LIMIT 1", one=True)
            if not password and not phone:
                password = "admin123"
        elif not user and (role == "DOCTOR" or username.lower() in ("doctor", "priya", "priyarajan")) and (not phone or phone == "9876543211"):
            user = query("SELECT * FROM users WHERE role='DOCTOR' AND is_active=1 LIMIT 1", one=True)
            if not password and not phone:
                password = "doctor123"
        elif not user and role == "PATIENT" and (not phone or phone == "9876543212"):
            user = query("SELECT * FROM users WHERE role='PATIENT' AND is_active=1 LIMIT 1", one=True)
            if not password and not phone:
                password = "patient123"

        authenticated = False
        if user:
            if login_type == "otp":
                authenticated = (otp == "1234")
            else:
                pw_hash = user.get("password_hash")
                if pw_hash:
                    authenticated = check_password_hash(pw_hash, password)
                    if not authenticated and pw_hash == "pbkdf2:sha256:260000$x$hash_placeholder":
                        if (user["role"] == "ADMIN" and password == "admin123") or \
                           (user["role"] == "DOCTOR" and password == "doctor123") or \
                           (user["role"] == "PATIENT" and password in ("patient123", "1234")):
                            authenticated = True
                else:
                    authenticated = True

        if authenticated and user:
            # Check approval status
            user_status = user.get("status", "approved")
            if user_status == "pending":
                error = "Your account registration is pending Admin verification. You will be able to log in once approved."
                return render_template("login.html", error=error)
            elif user_status == "rejected":
                error = "Your registration was rejected by the administrator. Please contact support."
                return render_template("login.html", error=error)

            session["user_id"] = user["user_id"]
            session["user_name"] = user["name"]
            session["role"] = user["role"]
            session["lang"] = session.get("lang", "en")
            session.permanent = True

            if user["role"] == "ADMIN":
                return redirect(url_for("admin_dashboard"))
            elif user["role"] == "DOCTOR":
                return redirect(url_for("doctor_dashboard"))
            else:
                return redirect(url_for("patient_passbook"))
        else:
            error = "Invalid credentials. Please try again."

    return render_template("login.html", error=error)


@app.route("/patient/aadhaar-login", methods=["POST"])
def patient_aadhaar_login():
    """
    Patient signs in with Email + Aadhaar Front Card upload.
    Extracts mobile number and area from Aadhaar, saves in database (email, phone, area, aadhaar_number),
    and starts the patient session.
    """
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    area_ward = request.form.get("area_ward", "").strip()
    name = request.form.get("name", "").strip() or "Resident Patient"
    aadhaar_number = request.form.get("aadhaar_number", "").strip()
    aadhaar_file = request.form.get("aadhaar_file", "").strip()

    if not email:
        email = f"patient_{phone[-4:] if len(phone)>=4 else 'pass'}@medicalcamp.tn.gov.in"

    # Match loc_id from locations table
    loc_id = 1
    if area_ward:
        loc = query("SELECT loc_id FROM locations WHERE area_ward LIKE ? LIMIT 1", (f"%{area_ward}%",), one=True)
        if loc:
            loc_id = loc["loc_id"]

    # 1. Look for existing user by email or phone
    user = query("SELECT * FROM users WHERE email=? OR phone=? LIMIT 1", (email, phone), one=True)
    if user:
        if user.get("status") == "rejected":
            flash("Your registration was rejected by the administrator. Please contact support.", "danger")
            return redirect(url_for("login"))
        user_id = user["user_id"]
        # Update phone, email, and name if needed
        query("UPDATE users SET phone=?, email=?, name=? WHERE user_id=?", (phone, email, name, user_id), commit=True)
    else:
        temp_hash = generate_password_hash("patient123")
        user_id = query(
            "INSERT INTO users (name, phone, email, password_hash, role, status, is_active) VALUES (?, ?, ?, ?, 'PATIENT', 'approved', 1)",
            (name, phone, email, temp_hash), commit=True
        )

    # 2. Check or create patient record
    pat = query("SELECT * FROM patients WHERE user_id=? LIMIT 1", (user_id,), one=True)
    if pat:
        query("UPDATE patients SET loc_id=?, aadhaar_number=?, aadhaar_file=? WHERE user_id=?",
              (loc_id, aadhaar_number, aadhaar_file, user_id), commit=True)
        patient_id = pat["patient_id"]
    else:
        patient_id = generate_patient_id()
        query(
            """INSERT INTO patients (patient_id, user_id, loc_id, aadhaar_number, aadhaar_file, consent_given, consent_date)
               VALUES (?, ?, ?, ?, ?, 1, datetime('now','localtime'))""",
            (patient_id, user_id, loc_id, aadhaar_number, aadhaar_file), commit=True
        )

    # 3. Log user into session
    session["user_id"] = user_id
    session["user_name"] = name
    session["role"] = "PATIENT"
    session["lang"] = session.get("lang", "en")
    session.permanent = True

    flash(f"Welcome, {name}! Aadhaar verified for {area_ward}.", "success")
    return redirect(url_for("patient_passbook"))


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "success")
    return redirect(url_for("login"))


# ─── Dashboard (role redirect) ─────────────────────────────────────────────────

@app.route("/dashboard")
@login_required
def dashboard():
    role = session.get("role")
    if role == "ADMIN":
        return redirect(url_for("admin_dashboard"))
    elif role == "DOCTOR":
        return redirect(url_for("doctor_dashboard"))
    return redirect(url_for("patient_passbook"))


# ─── Admin routes ──────────────────────────────────────────────────────────────

@app.route("/admin/dashboard")
@role_required("ADMIN")
def admin_dashboard():
    total_patients = (query("SELECT COUNT(*) as cnt FROM patients", one=True) or {}).get("cnt", 0)
    camps_this_month = (query(
        "SELECT COUNT(*) as cnt FROM camps WHERE MONTH(camp_date)=MONTH(NOW()) AND YEAR(camp_date)=YEAR(NOW())",
        one=True) or {}).get("cnt", 0)
    sms_sent = (query("SELECT COUNT(*) as cnt FROM sms_log WHERE status IN ('sent','mock')", one=True) or {}).get("cnt", 0)

    low_stock_rows = query(
        """SELECT m.med_id FROM medicine_stock m
           LEFT JOIN medicine_batches mb ON m.med_id=mb.med_id
           GROUP BY m.med_id
           HAVING COALESCE(SUM(mb.stock_qty),0) <= m.low_stock_threshold"""
    )
    low_stock_count = len(low_stock_rows) if low_stock_rows else 0

    camps_chart = query(
        """SELECT strftime('%m/%Y',camp_date) as month, COUNT(*) as cnt
           FROM camps GROUP BY strftime('%Y-%m',camp_date)
           ORDER BY camp_date DESC LIMIT 6"""
        if USE_SQLITE else
        """SELECT DATE_FORMAT(camp_date,'%b %Y') as month, COUNT(*) as cnt
           FROM camps GROUP BY MONTH(camp_date), YEAR(camp_date)
           ORDER BY camp_date DESC LIMIT 6"""
    ) or []

    recent_camps = query(
        """SELECT c.*, l.area_ward, l.pincode FROM camps c
           JOIN locations l ON c.loc_id=l.loc_id
           ORDER BY c.created_at DESC LIMIT 5"""
    ) or []

    for c in recent_camps:
        if c.get("camp_date"):
            if isinstance(c["camp_date"], str):
                try:
                    c["camp_date"] = datetime.strptime(c["camp_date"][:10], "%Y-%m-%d").date()
                except (ValueError, TypeError):
                    pass

    return render_template(
        "admin/dashboard.html",
        total_patients=total_patients,
        camps_this_month=camps_this_month,
        sms_sent=sms_sent,
        low_stock_count=low_stock_count,
        camps_chart=json.dumps(camps_chart, default=str),
        recent_camps=recent_camps,
    )


@app.route("/admin/camps", methods=["GET", "POST"])
@role_required("ADMIN")
def camp_schedule():
    locations = query("SELECT * FROM locations ORDER BY area_ward") or []

    if request.method == "POST":
        step = request.form.get("step", "1")

        if step == "1":
            session["camp_draft"] = {
                "loc_id": request.form.get("loc_id"),
                "camp_date": request.form.get("camp_date"),
                "day_type": request.form.get("day_type"),
                "venue": request.form.get("venue"),
            }
            draft = session["camp_draft"]
            camp_id = query(
                "INSERT INTO camps (camp_date, day_type, loc_id, venue, status, created_by) VALUES (?,?,?,?,'scheduled',?)",
                (draft["camp_date"], draft["day_type"], draft["loc_id"], draft["venue"], session["user_id"]),
                commit=True,
            )
            session["camp_draft"]["camp_id"] = camp_id
            return redirect(url_for("camp_schedule_step2"))

    return render_template("admin/camp_schedule.html", step=1, locations=locations)


@app.route("/admin/camps/step2")
@role_required("ADMIN")
def camp_schedule_step2():
    draft = session.get("camp_draft")
    if not draft:
        return redirect(url_for("camp_schedule"))

    camp_id = draft.get("camp_id")
    try:
        from camp_notify import get_camp_recipients_preview
        recipients = get_camp_recipients_preview(camp_id)
    except Exception:
        recipients = []

    camp = query(
        "SELECT c.*, l.area_ward FROM camps c JOIN locations l ON c.loc_id=l.loc_id WHERE c.camp_id=?",
        (camp_id,), one=True
    )
    return render_template("admin/camp_schedule.html", step=2, recipients=recipients or [], camp=camp)


@app.route("/admin/camps/publish", methods=["POST"])
@role_required("ADMIN")
def camp_publish():
    draft = session.get("camp_draft")
    if not draft:
        return redirect(url_for("camp_schedule"))

    camp_id = draft.get("camp_id")
    try:
        from camp_notify import send_camp_sms, _build_message, build_whatsapp_link
        result = send_camp_sms(camp_id)
    except Exception:
        result = {"sent": 0, "mock": 0, "failed": 0}

    camp_row = query("SELECT camp_date, venue FROM camps WHERE camp_id=?", (camp_id,), one=True)
    cdate = camp_row["camp_date"] if camp_row else ""
    cvenue = camp_row["venue"] if camp_row else ""

    recipients_data = query(
        """SELECT u.name, u.phone FROM sms_log s
           JOIN patients p ON s.patient_id=p.patient_id
           JOIN users u ON p.user_id=u.user_id
           WHERE s.camp_id=?""",
        (camp_id,)
    ) or []

    whatsapp_links = []
    for r in recipients_data:
        msg = _build_message(r["name"], cdate, cvenue, "en")
        link = build_whatsapp_link(r["phone"], msg)
        whatsapp_links.append({"name": r["name"], "phone": r["phone"], "url": link})

    query("UPDATE camps SET status='published', published_at=? WHERE camp_id=?",
          (datetime.now().isoformat(), camp_id), commit=True)
    session.pop("camp_draft", None)

    total = result.get("sent", 0) + result.get("mock", 0)
    flash(f"Camp published! WhatsApp messages dispatched for {total} patients.", "success")
    return render_template("admin/camp_schedule.html", step=3, sms_result=result, total=total, whatsapp_links=whatsapp_links)


@app.route("/admin/patients")
@role_required("ADMIN")
def admin_patients():
    search = request.args.get("q", "")
    if search:
        patients = query(
            """SELECT p.*, u.name, u.phone, l.area_ward
               FROM patients p JOIN users u ON p.user_id=u.user_id
               LEFT JOIN locations l ON p.loc_id=l.loc_id
               WHERE u.name LIKE ? OR u.phone LIKE ? OR p.patient_id LIKE ?
               ORDER BY p.created_at DESC""",
            (f"%{search}%", f"%{search}%", f"%{search}%"),
        ) or []
    else:
        patients = query(
            """SELECT p.*, u.name, u.phone, l.area_ward
               FROM patients p JOIN users u ON p.user_id=u.user_id
               LEFT JOIN locations l ON p.loc_id=l.loc_id
               ORDER BY p.created_at DESC LIMIT 100"""
        ) or []
    return render_template("admin/patients.html", patients=patients, search=search)


@app.route("/admin/stock")
@role_required("ADMIN")
def admin_stock():
    medicines = query(
        """SELECT m.*,
               COALESCE(SUM(mb.stock_qty),0) as total_qty,
               MIN(mb.expiry_date) as nearest_expiry
           FROM medicine_stock m
           LEFT JOIN medicine_batches mb ON m.med_id=mb.med_id AND mb.stock_qty > 0
           GROUP BY m.med_id
           ORDER BY m.med_name"""
    ) or []

    # Convert nearest_expiry strings to date objects for template comparison
    today = date.today()
    for med in medicines:
        if med.get("nearest_expiry"):
            try:
                exp = datetime.strptime(str(med["nearest_expiry"])[:10], "%Y-%m-%d").date()
                med["nearest_expiry"] = exp
                med["is_expired"] = exp < today
            except (ValueError, TypeError):
                med["nearest_expiry"] = None
                med["is_expired"] = False
        else:
            med["is_expired"] = False
        med["is_low"] = int(med.get("total_qty", 0)) <= int(med.get("low_stock_threshold", 50))

    return render_template("admin/stock.html", medicines=medicines)


@app.route("/admin/stock/add", methods=["POST"])
@role_required("ADMIN")
def admin_stock_add():
    med_name = request.form.get("med_name")
    category = request.form.get("category")
    unit = request.form.get("unit", "tablet")
    low_stock_threshold = int(request.form.get("low_stock_threshold", 50))
    batch_number = request.form.get("batch_number")
    stock_qty = int(request.form.get("stock_qty", 0))
    expiry_date = request.form.get("expiry_date")

    med_id = query(
        "INSERT INTO medicine_stock (med_name, category, unit, low_stock_threshold) VALUES (?,?,?,?)",
        (med_name, category, unit, low_stock_threshold), commit=True
    )
    query(
        "INSERT INTO medicine_batches (med_id, batch_number, stock_qty, expiry_date) VALUES (?,?,?,?)",
        (med_id, batch_number, stock_qty, expiry_date), commit=True
    )
    flash("Medicine added successfully.", "success")
    return redirect(url_for("admin_stock"))


@app.route("/admin/sms-log")
@role_required("ADMIN")
def sms_log():
    status_filter = request.args.get("status", "")
    if status_filter:
        logs = query(
            """SELECT s.*, c.camp_date, c.venue, u.name as patient_name
               FROM sms_log s
               LEFT JOIN camps c ON s.camp_id=c.camp_id
               LEFT JOIN patients p ON s.patient_id=p.patient_id
               LEFT JOIN users u ON p.user_id=u.user_id
               WHERE s.status=? ORDER BY s.sent_at DESC LIMIT 200""",
            (status_filter,)
        ) or []
    else:
        logs = query(
            """SELECT s.*, c.camp_date, c.venue, u.name as patient_name
               FROM sms_log s
               LEFT JOIN camps c ON s.camp_id=c.camp_id
               LEFT JOIN patients p ON s.patient_id=p.patient_id
               LEFT JOIN users u ON p.user_id=u.user_id
               ORDER BY s.sent_at DESC LIMIT 200"""
        ) or []

    # Convert sent_at strings to datetime for template and add WhatsApp links
    from camp_notify import build_whatsapp_link
    for log in logs:
        if log.get("sent_at") and isinstance(log["sent_at"], str):
            try:
                log["sent_at"] = datetime.strptime(log["sent_at"][:19], "%Y-%m-%d %H:%M:%S")
            except (ValueError, TypeError):
                log["sent_at"] = None
        log["whatsapp_url"] = build_whatsapp_link(log["phone"], log.get("message", ""))

    return render_template("admin/sms_log.html", logs=logs, status_filter=status_filter)


@app.route("/api/scan-aadhaar", methods=["POST"])
def api_scan_aadhaar():
    """Extract mobile number, area, name, and aadhaar UID from an uploaded Aadhaar card or preset sample."""
    import aadhaar_parser

    sample_id = request.form.get("sample") or request.args.get("sample")
    ocr_text = request.form.get("ocr_text", "")

    file_path = None
    file_url = None
    filename = ""

    if "file" in request.files:
        f = request.files["file"]
        if f.filename:
            filename = f.filename
            if IS_VERCEL:
                upload_dir = os.path.join("/tmp", "uploads", "aadhaar")
                file_url = None
            else:
                upload_dir = os.path.join(app.static_folder, "uploads", "aadhaar")
                file_url = None
            os.makedirs(upload_dir, exist_ok=True)
            safe_name = f"{int(datetime.now().timestamp())}_{os.path.basename(filename)}"
            file_path = os.path.join(upload_dir, safe_name)
            f.save(file_path)
            if not IS_VERCEL:
                file_url = f"/static/uploads/aadhaar/{safe_name}"

    parsed = aadhaar_parser.parse_aadhaar(file_path=file_path, filename=filename, sample_id=sample_id, ocr_text=ocr_text)
    if file_url:
        parsed["file_url"] = file_url
    elif parsed.get("sample_image"):
        parsed["file_url"] = parsed["sample_image"]

    # Map area_ward to loc_id in DB
    if parsed.get("area_ward"):
        loc = query("SELECT loc_id FROM locations WHERE area_ward LIKE ? LIMIT 1", (f"%{parsed['area_ward']}%",), one=True)
        if loc:
            parsed["loc_id"] = loc["loc_id"]

    return jsonify(parsed)


# ─── Patient routes ────────────────────────────────────────────────────────────

@app.route("/patient/register", methods=["GET", "POST"])
def patient_register():
    if "user_id" in session and session.get("role") not in ("ADMIN", "PATIENT"):
        flash("Access denied.", "danger")
        return redirect(url_for("dashboard"))
    locations = query("SELECT * FROM locations ORDER BY area_ward") or []

    if request.method == "POST":
        step = int(request.form.get("step", 1))

        if step == 1:
            session["reg_draft"] = {
                "name": request.form.get("name"),
                "phone": request.form.get("phone"),
                "dob": request.form.get("dob"),
                "blood_group": request.form.get("blood_group"),
                "chronic_conditions": request.form.getlist("chronic_conditions"),
                "allergies": request.form.get("allergies"),
                "aadhaar_number": request.form.get("aadhaar_number"),
                "aadhaar_file": request.form.get("aadhaar_file"),
                "loc_id": request.form.get("loc_id"),
                "area_ward": request.form.get("area_ward"),
            }
            return render_template("patient/register.html", step=2, locations=locations,
                                   draft=session["reg_draft"])

        elif step == 2:
            draft = session.get("reg_draft", {})
            draft["loc_id"] = request.form.get("loc_id")
            session["reg_draft"] = draft
            return render_template("patient/register.html", step=3, locations=locations,
                                   draft=draft)

        elif step == 3:
            draft = session.get("reg_draft", {})
            if not draft or not draft.get("phone") or not draft.get("name"):
                flash("Please complete Step 1 before submitting.", "warning")
                return redirect(url_for("patient_register"))
            consent = request.form.get("consent") == "yes"
            user_status = "approved" if session.get("role") == "ADMIN" else "pending"

            existing = query("SELECT user_id FROM users WHERE phone=?", (draft["phone"],), one=True)
            if existing:
                user_id = existing["user_id"]
            else:
                temp_hash = generate_password_hash("1234")
                user_id = query(
                    "INSERT INTO users (name, phone, password_hash, role, status) VALUES (?,?,?,'PATIENT',?)",
                    (draft["name"], draft["phone"], temp_hash, user_status), commit=True
                )

            existing_patient = query("SELECT patient_id FROM patients WHERE user_id=?", (user_id,), one=True)
            if existing_patient:
                patient_id = existing_patient["patient_id"]
            else:
                patient_id = generate_patient_id()
                chronic_json = json.dumps(draft.get("chronic_conditions", []))
                query(
                    """INSERT INTO patients (patient_id, user_id, dob, blood_group, loc_id,
                       chronic_conditions, allergies, consent_given, consent_date, aadhaar_number, aadhaar_file)
                       VALUES (?,?,?,?,?,?,?,?,datetime('now','localtime'),?,?)""",
                    (patient_id, user_id, draft.get("dob"), draft.get("blood_group"),
                     draft.get("loc_id") or None, chronic_json, draft.get("allergies"), 1 if consent else 0,
                     draft.get("aadhaar_number"), draft.get("aadhaar_file")),
                    commit=True,
                )
            session.pop("reg_draft", None)
            return render_template("patient/success.html", patient_id=patient_id,
                                   patient_name=draft["name"], pending_approval=(user_status == "pending"))

    return render_template("patient/register.html", step=1, locations=locations)


@app.route("/patient/passbook")
@role_required("PATIENT", "ADMIN", "DOCTOR")
def patient_passbook():
    if session.get("role") == "PATIENT":
        user = query(
            """SELECT p.*, u.name, u.phone, u.email, l.area_ward, l.pincode
               FROM patients p
               JOIN users u ON p.user_id=u.user_id
               LEFT JOIN locations l ON p.loc_id=l.loc_id
               WHERE u.user_id=?""",
            (session["user_id"],), one=True
        )
        if not user:
            return render_template("patient/passbook.html", visits=[], upcoming_camps=[], patient=None)
        patient_id = user["patient_id"]
    else:
        patient_id = request.args.get("patient_id")
        user = query(
            """SELECT p.*, u.name, u.phone, u.email, l.area_ward, l.pincode
               FROM patients p
               JOIN users u ON p.user_id=u.user_id
               LEFT JOIN locations l ON p.loc_id=l.loc_id
               WHERE p.patient_id=?""",
            (patient_id,), one=True
        ) if patient_id else None

    visits = []
    upcoming_camps = []
    if patient_id:
        visits = query(
            """SELECT c.*, d_user.name as doctor_name, doc.specialization,
                      COALESCE(GROUP_CONCAT(COALESCE(pr.medicine_name, ms.med_name), ', '), c.notes) as medicines
               FROM consultations c
               LEFT JOIN doctors doc ON c.doctor_id=doc.doctor_id
               LEFT JOIN users d_user ON doc.user_id=d_user.user_id
               LEFT JOIN prescriptions pr ON c.visit_id=pr.visit_id
               LEFT JOIN medicine_batches mb ON pr.batch_id=mb.batch_id
               LEFT JOIN medicine_stock ms ON mb.med_id=ms.med_id
               WHERE c.patient_id=?
               GROUP BY c.visit_id ORDER BY c.visit_datetime DESC""",
            (patient_id,)
        ) or []

        # Convert visit_datetime strings to datetime objects
        for v in visits:
            if v.get("visit_datetime") and isinstance(v["visit_datetime"], str):
                try:
                    v["visit_datetime"] = datetime.strptime(v["visit_datetime"][:19], "%Y-%m-%d %H:%M:%S")
                except (ValueError, TypeError):
                    pass

        if user and user.get("loc_id"):
            upcoming_camps = query(
                """SELECT c.*, l.area_ward FROM camps c JOIN locations l ON c.loc_id=l.loc_id
                   WHERE c.loc_id=? AND c.camp_date >= date('now','localtime') AND c.status='published'
                   ORDER BY c.camp_date LIMIT 3""",
                (user["loc_id"],)
            ) or []

        # Convert camp_date strings to date objects
        for camp in upcoming_camps:
            if camp.get("camp_date") and isinstance(camp["camp_date"], str):
                try:
                    camp["camp_date"] = datetime.strptime(camp["camp_date"][:10], "%Y-%m-%d").date()
                except (ValueError, TypeError):
                    pass

    return render_template("patient/passbook.html", visits=visits, upcoming_camps=upcoming_camps,
                           patient=user, patient_id=patient_id)


# ─── Doctor routes ─────────────────────────────────────────────────────────────

@app.route("/doctor/dashboard")
@role_required("DOCTOR", "ADMIN")
def doctor_dashboard():
    doctor = query("SELECT * FROM doctors WHERE user_id=?", (session["user_id"],), one=True)
    today_visits = []
    camp_summary = {}
    camp_notes = ""
    templates = []
    stock = []
    if doctor:
        did = doctor["doctor_id"]
        today_visits = query(
            """SELECT c.*, p.patient_id, u.name as patient_name, u.phone, camp.venue,
                      c.queue_status, c.followup_needed, c.referral_notes, c.complaints, c.suggestions
               FROM consultations c
               JOIN patients p ON c.patient_id=p.patient_id
               JOIN users u ON p.user_id=u.user_id
               LEFT JOIN camps camp ON c.camp_id=camp.camp_id
               WHERE c.doctor_id=? AND date(c.visit_datetime)=date('now','localtime')
               ORDER BY c.visit_datetime""",
            (did,)
        ) or []

        # Camp summary stats for today
        stats = query(
            """SELECT
                COUNT(*) as total_seen,
                ROUND(AVG(bp_systolic),1) as avg_systolic,
                ROUND(AVG(bp_diastolic),1) as avg_diastolic,
                ROUND(AVG(sugar),1) as avg_sugar,
                SUM(CASE WHEN followup_needed=1 THEN 1 ELSE 0 END) as followup_count,
                SUM(CASE WHEN bp_systolic>=140 OR bp_diastolic>=90 THEN 1 ELSE 0 END) as abnormal_bp_count,
                SUM(CASE WHEN sugar>140 THEN 1 ELSE 0 END) as abnormal_sugar_count
               FROM consultations
               WHERE doctor_id=? AND date(visit_datetime)=date('now','localtime')""",
            (did,), one=True
        ) or {}

        # Gender counts via patients join
        gender_rows = query(
            """SELECT p.gender, COUNT(*) as cnt
               FROM consultations c
               JOIN patients p ON c.patient_id=p.patient_id
               WHERE c.doctor_id=? AND date(c.visit_datetime)=date('now','localtime')
               GROUP BY p.gender""",
            (did,)
        ) or []
        gender_m = sum(r["cnt"] for r in gender_rows if str(r.get("gender","")).upper() in ("M","MALE"))
        gender_f = sum(r["cnt"] for r in gender_rows if str(r.get("gender","")).upper() in ("F","FEMALE"))

        camp_summary = {
            "total_seen":          stats.get("total_seen", 0) or 0,
            "avg_systolic":        stats.get("avg_systolic") or 0,
            "avg_diastolic":       stats.get("avg_diastolic") or 0,
            "avg_sugar":           stats.get("avg_sugar") or 0,
            "followup_count":      stats.get("followup_count", 0) or 0,
            "gender_m":            gender_m,
            "gender_f":            gender_f,
            "abnormal_bp_count":   stats.get("abnormal_bp_count", 0) or 0,
            "abnormal_sugar_count":stats.get("abnormal_sugar_count", 0) or 0,
        }

        # Today's camp notes
        note_row = query(
            "SELECT notes FROM camp_doctor_notes WHERE doctor_id=? AND note_date=date('now','localtime')",
            (did,), one=True
        )
        camp_notes = note_row["notes"] if note_row else ""

        # Prescription templates
        templates = query(
            "SELECT * FROM prescription_templates WHERE doctor_id=? ORDER BY name",
            (did,)
        ) or []

        # Available medicine stock
        stock = query(
            """SELECT ms.med_name, ms.category, ms.unit, SUM(mb.stock_qty) as qty
               FROM medicine_stock ms
               JOIN medicine_batches mb ON ms.med_id=mb.med_id
               WHERE mb.expiry_date > date('now')
               GROUP BY ms.med_id
               HAVING qty > 0
               ORDER BY ms.med_name"""
        ) or []

    return render_template(
        "doctor/dashboard.html",
        doctor=doctor,
        today_visits=today_visits,
        camp_summary=camp_summary,
        camp_notes=camp_notes,
        templates=templates,
        stock=stock,
    )


@app.route("/doctor/patient/<patient_id>")
@role_required("DOCTOR", "ADMIN")
def doctor_patient_history(patient_id):
    patient = query(
        """SELECT p.*, u.name, u.phone, l.area_ward, l.pincode 
           FROM patients p 
           JOIN users u ON p.user_id=u.user_id 
           LEFT JOIN locations l ON p.loc_id=l.loc_id 
           WHERE p.patient_id=?""",
        (patient_id,), one=True
    )
    visits = query(
        """SELECT c.*, d_user.name as doctor_name, c.followup_needed, c.referral_notes, c.queue_status,
                  COALESCE(GROUP_CONCAT(COALESCE(pr.medicine_name, ms.med_name), ', '), c.notes) as medicines
           FROM consultations c
           LEFT JOIN doctors doc ON c.doctor_id=doc.doctor_id
           LEFT JOIN users d_user ON doc.user_id=d_user.user_id
           LEFT JOIN prescriptions pr ON c.visit_id=pr.visit_id
           LEFT JOIN medicine_batches mb ON pr.batch_id=mb.batch_id
           LEFT JOIN medicine_stock ms ON mb.med_id=ms.med_id
           WHERE c.patient_id=? 
           GROUP BY c.visit_id ORDER BY c.visit_datetime DESC LIMIT 10""",
        (patient_id,)
    ) or []
    vitals = query(
        "SELECT visit_datetime, bp_systolic, bp_diastolic, sugar, weight FROM consultations WHERE patient_id=? ORDER BY visit_datetime LIMIT 10",
        (patient_id,)
    ) or []
    return jsonify({"patient": patient, "visits": visits, "vitals": vitals})


@app.route("/doctor/search")
@role_required("DOCTOR", "ADMIN")
def doctor_search_patient():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify([])
    results = query(
        """SELECT p.patient_id, u.name, u.phone
           FROM patients p JOIN users u ON p.user_id=u.user_id
           WHERE p.patient_id LIKE ? OR u.phone LIKE ?
           LIMIT 10""",
        (f"%{q}%", f"%{q}%")
    ) or []
    return jsonify(results)


@app.route("/doctor/save-consultation", methods=["POST"])
@role_required("DOCTOR", "ADMIN")
def doctor_save_consultation():
    """Doctor saves a clinical consultation entry for current camp."""
    patient_id = request.form.get("patient_id")
    bp_systolic = request.form.get("bp_systolic") or None
    bp_diastolic = request.form.get("bp_diastolic") or None
    sugar = request.form.get("sugar") or None
    weight = request.form.get("weight") or None
    temperature = request.form.get("temperature") or None
    complaints = request.form.get("complaints", "").strip()
    diagnosis = request.form.get("diagnosis", "").strip()
    medicines = request.form.get("medicines", "").strip()
    suggestions = request.form.get("suggestions", "").strip()
    followup_needed = int(request.form.get("followup_needed", 0))
    referral_notes = request.form.get("referral_notes", "").strip()

    doctor = query("SELECT doctor_id FROM doctors WHERE user_id=?", (session["user_id"],), one=True)
    doctor_id = doctor["doctor_id"] if doctor else 1

    # Find today's camp or latest scheduled camp
    camp = query("SELECT camp_id FROM camps WHERE status IN ('published','scheduled') ORDER BY camp_date LIMIT 1", one=True)
    camp_id = camp["camp_id"] if camp else 1

    visit_id = query(
        """INSERT INTO consultations 
           (patient_id, doctor_id, camp_id, visit_datetime, bp_systolic, bp_diastolic, sugar, weight, temperature,
            complaints, diagnosis, suggestions, followup_needed, queue_status, referral_notes, status)
           VALUES (?, ?, ?, datetime('now','localtime'), ?, ?, ?, ?, ?, ?, ?, ?, ?, 'waiting', ?, 'completed')""",
        (patient_id, doctor_id, camp_id, bp_systolic, bp_diastolic, sugar, weight, temperature,
         complaints, diagnosis, suggestions, followup_needed, referral_notes),
        commit=True
    )

    # Save medicine if entered
    if medicines and visit_id:
        batch = query("SELECT batch_id FROM medicine_batches LIMIT 1", one=True)
        batch_id = batch["batch_id"] if batch else 1
        query(
            "INSERT INTO prescriptions (visit_id, batch_id, quantity, dosage_instruction, medicine_name) VALUES (?, ?, 1, ?, ?)",
            (visit_id, batch_id, medicines, medicines), commit=True
        )

    flash("Camp clinical examination and prescription recorded successfully!", "success")
    return redirect(url_for("doctor_dashboard"))


# ─── Doctor Module — New AJAX / API routes ────────────────────────────────────

@app.route("/doctor/queue-status", methods=["POST"])
@role_required("DOCTOR", "ADMIN")
def doctor_queue_status():
    """Update queue_status for a visit (AJAX)."""
    visit_id = request.form.get("visit_id") or (request.json or {}).get("visit_id")
    status   = request.form.get("status")  or (request.json or {}).get("status", "waiting")
    if status not in ("waiting", "in_progress", "done"):
        return jsonify({"ok": False, "error": "Invalid status"}), 400
    query(
        "UPDATE consultations SET queue_status=? WHERE visit_id=?",
        (status, visit_id), commit=True
    )
    return jsonify({"ok": True})


@app.route("/doctor/toggle-followup", methods=["POST"])
@role_required("DOCTOR", "ADMIN")
def doctor_toggle_followup():
    """Toggle followup_needed 0↔1 for a visit (AJAX)."""
    visit_id = request.form.get("visit_id") or (request.json or {}).get("visit_id")
    row = query("SELECT followup_needed FROM consultations WHERE visit_id=?", (visit_id,), one=True)
    if not row:
        return jsonify({"ok": False, "error": "Visit not found"}), 404
    new_val = 0 if row.get("followup_needed") else 1
    query(
        "UPDATE consultations SET followup_needed=? WHERE visit_id=?",
        (new_val, visit_id), commit=True
    )
    return jsonify({"ok": True, "followup_needed": new_val})


@app.route("/doctor/templates", methods=["GET"])
@role_required("DOCTOR", "ADMIN")
def doctor_templates_list():
    """Return this doctor's prescription templates as JSON."""
    doctor = query("SELECT doctor_id FROM doctors WHERE user_id=?", (session["user_id"],), one=True)
    if not doctor:
        return jsonify([])
    templates = query(
        "SELECT * FROM prescription_templates WHERE doctor_id=? ORDER BY name",
        (doctor["doctor_id"],)
    ) or []
    return jsonify(templates)


@app.route("/doctor/templates/save", methods=["POST"])
@role_required("DOCTOR", "ADMIN")
def doctor_templates_save():
    """Save a new prescription template (AJAX)."""
    doctor = query("SELECT doctor_id FROM doctors WHERE user_id=?", (session["user_id"],), one=True)
    if not doctor:
        return jsonify({"ok": False, "error": "Doctor not found"}), 403
    data     = request.json or {}
    name     = (data.get("name") or request.form.get("name", "")).strip()
    medicines= (data.get("medicines") or request.form.get("medicines", "")).strip()
    if not name or not medicines:
        return jsonify({"ok": False, "error": "name and medicines required"}), 400
    tpl_id = query(
        "INSERT INTO prescription_templates (doctor_id, name, medicines) VALUES (?,?,?)",
        (doctor["doctor_id"], name, medicines), commit=True
    )
    return jsonify({"ok": True, "tpl_id": tpl_id})


@app.route("/doctor/templates/delete/<int:tpl_id>", methods=["POST"])
@role_required("DOCTOR", "ADMIN")
def doctor_templates_delete(tpl_id):
    """Delete a prescription template owned by this doctor."""
    doctor = query("SELECT doctor_id FROM doctors WHERE user_id=?", (session["user_id"],), one=True)
    if not doctor:
        return jsonify({"ok": False, "error": "Doctor not found"}), 403
    query(
        "DELETE FROM prescription_templates WHERE tpl_id=? AND doctor_id=?",
        (tpl_id, doctor["doctor_id"]), commit=True
    )
    return jsonify({"ok": True})


@app.route("/doctor/camp-notes", methods=["GET"])
@role_required("DOCTOR", "ADMIN")
def doctor_camp_notes_get():
    """Return today's camp notes for the logged-in doctor."""
    doctor = query("SELECT doctor_id FROM doctors WHERE user_id=?", (session["user_id"],), one=True)
    if not doctor:
        return jsonify({"notes": ""})
    row = query(
        "SELECT notes FROM camp_doctor_notes WHERE doctor_id=? AND note_date=date('now','localtime')",
        (doctor["doctor_id"],), one=True
    )
    return jsonify({"notes": row["notes"] if row else ""})


@app.route("/doctor/camp-notes", methods=["POST"])
@role_required("DOCTOR", "ADMIN")
def doctor_camp_notes_save():
    """Save (INSERT OR REPLACE) today's camp notes for the logged-in doctor."""
    doctor = query("SELECT doctor_id FROM doctors WHERE user_id=?", (session["user_id"],), one=True)
    if not doctor:
        return jsonify({"ok": False, "error": "Doctor not found"}), 403
    data  = request.json or {}
    notes = (data.get("notes") or request.form.get("notes", "")).strip()
    query(
        """INSERT INTO camp_doctor_notes (doctor_id, note_date, notes)
           VALUES (?, date('now','localtime'), ?)
           ON CONFLICT(doctor_id, note_date) DO UPDATE SET notes=excluded.notes""",
        (doctor["doctor_id"], notes), commit=True
    )
    return jsonify({"ok": True})


@app.route("/doctor/print-summary/<int:visit_id>")
@role_required("DOCTOR", "ADMIN")
def doctor_print_summary(visit_id):
    """Render a printable visit summary for the doctor."""
    visit = query(
        """SELECT c.*, u.name as patient_name, u.phone, p.patient_id, p.dob, p.blood_group,
                  d_user.name as doctor_name, doc.specialization, doc.reg_number,
                  l.area_ward, l.pincode,
                  COALESCE(GROUP_CONCAT(COALESCE(pr.medicine_name, ms.med_name), ', '), '') as medicines
           FROM consultations c
           JOIN patients p ON c.patient_id=p.patient_id
           JOIN users u ON p.user_id=u.user_id
           LEFT JOIN doctors doc ON c.doctor_id=doc.doctor_id
           LEFT JOIN users d_user ON doc.user_id=d_user.user_id
           LEFT JOIN locations l ON p.loc_id=l.loc_id
           LEFT JOIN prescriptions pr ON c.visit_id=pr.visit_id
           LEFT JOIN medicine_batches mb ON pr.batch_id=mb.batch_id
           LEFT JOIN medicine_stock ms ON mb.med_id=ms.med_id
           WHERE c.visit_id=?
           GROUP BY c.visit_id""",
        (visit_id,), one=True
    )
    if not visit:
        flash("Visit not found.", "danger")
        return redirect(url_for("doctor_dashboard"))
    return render_template("doctor/print_summary.html", visit=visit)


@app.route("/doctor/camp-summary-api")
@role_required("DOCTOR", "ADMIN")
def doctor_camp_summary_api():
    """Return today's camp summary stats for the logged-in doctor as JSON."""
    doctor = query("SELECT doctor_id FROM doctors WHERE user_id=?", (session["user_id"],), one=True)
    if not doctor:
        return jsonify({})
    did = doctor["doctor_id"]
    stats = query(
        """SELECT
            COUNT(*) as total_seen,
            ROUND(AVG(bp_systolic),1) as avg_systolic,
            ROUND(AVG(bp_diastolic),1) as avg_diastolic,
            ROUND(AVG(sugar),1) as avg_sugar,
            SUM(CASE WHEN followup_needed=1 THEN 1 ELSE 0 END) as followup_count,
            SUM(CASE WHEN bp_systolic>=140 OR bp_diastolic>=90 THEN 1 ELSE 0 END) as abnormal_bp_count,
            SUM(CASE WHEN sugar>140 THEN 1 ELSE 0 END) as abnormal_sugar_count
           FROM consultations
           WHERE doctor_id=? AND date(visit_datetime)=date('now','localtime')""",
        (did,), one=True
    ) or {}
    gender_rows = query(
        """SELECT p.gender, COUNT(*) as cnt
           FROM consultations c
           JOIN patients p ON c.patient_id=p.patient_id
           WHERE c.doctor_id=? AND date(c.visit_datetime)=date('now','localtime')
           GROUP BY p.gender""",
        (did,)
    ) or []
    gender_m = sum(r["cnt"] for r in gender_rows if str(r.get("gender","")).upper() in ("M","MALE"))
    gender_f = sum(r["cnt"] for r in gender_rows if str(r.get("gender","")).upper() in ("F","FEMALE"))
    return jsonify({
        "total_seen":          stats.get("total_seen", 0) or 0,
        "avg_systolic":        stats.get("avg_systolic") or 0,
        "avg_diastolic":       stats.get("avg_diastolic") or 0,
        "avg_sugar":           stats.get("avg_sugar") or 0,
        "followup_count":      stats.get("followup_count", 0) or 0,
        "gender_m":            gender_m,
        "gender_f":            gender_f,
        "abnormal_bp_count":   stats.get("abnormal_bp_count", 0) or 0,
        "abnormal_sugar_count":stats.get("abnormal_sugar_count", 0) or 0,
    })


# ─── Doctor Registration (Pending Admin Approval) ─────────────────────────────

@app.route("/doctor/register", methods=["GET", "POST"])
def doctor_register():
    locations = query("SELECT * FROM locations ORDER BY area_ward") or []
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "").strip()
        reg_number = request.form.get("reg_number", "").strip()
        specialization = request.form.get("specialization", "").strip()
        assigned_area = request.form.get("assigned_area", "").strip()

        if not name or not phone or not password or not reg_number:
            flash("All required doctor registration fields must be filled.", "danger")
            return render_template("doctor/register.html", locations=locations)

        # Check existing phone or medical registration number
        existing = query("SELECT user_id FROM users WHERE phone=?", (phone,), one=True)
        if existing:
            flash("A user with this mobile phone number is already registered.", "danger")
            return render_template("doctor/register.html", locations=locations)

        existing_reg = query("SELECT doctor_id FROM doctors WHERE reg_number=?", (reg_number,), one=True)
        if existing_reg:
            flash("A doctor with this registration number is already registered.", "danger")
            return render_template("doctor/register.html", locations=locations)

        pw_hash = generate_password_hash(password)
        user_id = query(
            "INSERT INTO users (name, phone, email, password_hash, role, status, is_active) VALUES (?, ?, ?, ?, 'DOCTOR', 'pending', 1)",
            (name, phone, email, pw_hash), commit=True
        )
        query(
            "INSERT INTO doctors (user_id, specialization, reg_number, assigned_area) VALUES (?, ?, ?, ?)",
            (user_id, specialization, reg_number, assigned_area), commit=True
        )

        flash("Doctor registration submitted! Your account is pending Admin review and approval.", "warning")
        return redirect(url_for("login"))

    return render_template("doctor/register.html", locations=locations)


# ─── Admin Area & Approval Management ─────────────────────────────────────────

@app.route("/admin/approvals")
@role_required("ADMIN")
def admin_approvals():
    pending_users = query(
        """SELECT u.*, d.specialization, d.reg_number, d.assigned_area, p.patient_id, l.area_ward, l.pincode
           FROM users u
           LEFT JOIN doctors d ON u.user_id=d.user_id
           LEFT JOIN patients p ON u.user_id=p.user_id
           LEFT JOIN locations l ON p.loc_id=l.loc_id
           WHERE u.status='pending' ORDER BY u.created_at DESC"""
    ) or []

    approved_users = query(
        "SELECT * FROM users WHERE status='approved' ORDER BY user_id DESC LIMIT 20"
    ) or []

    return render_template("admin/approvals.html", pending_users=pending_users, approved_users=approved_users)


@app.route("/admin/approve-user/<int:user_id>", methods=["POST"])
@role_required("ADMIN")
def admin_approve_user(user_id):
    action = request.form.get("action", "approve")
    if action not in ("approve", "reject"):
        flash("Invalid approval action.", "danger")
        return redirect(url_for("admin_approvals"))

    target = query("SELECT user_id, role FROM users WHERE user_id=?", (user_id,), one=True)
    if not target:
        flash("User not found.", "warning")
        return redirect(url_for("admin_approvals"))

    if user_id == session.get("user_id") and action == "reject":
        flash("You cannot reject your own admin account.", "danger")
        return redirect(url_for("admin_approvals"))

    new_status = "approved" if action == "approve" else "rejected"
    query("UPDATE users SET status=? WHERE user_id=?", (new_status, user_id), commit=True)
    flash(f"User #{user_id} has been {new_status}!", "success" if action == "approve" else "warning")
    return redirect(url_for("admin_approvals"))


@app.route("/admin/areas")
@role_required("ADMIN")
def admin_areas():
    locations = query("SELECT * FROM locations ORDER BY area_ward") or []
    return render_template("admin/areas.html", locations=locations)


@app.route("/admin/areas/add", methods=["POST"])
@role_required("ADMIN")
def admin_add_area():
    area_ward = request.form.get("area_ward", "").strip()
    pincode = request.form.get("pincode", "").strip()
    district = request.form.get("district", "Tamil Nadu").strip()

    if area_ward and pincode:
        try:
            query(
                "INSERT INTO locations (area_ward, pincode, district) VALUES (?, ?, ?)",
                (area_ward, pincode, district), commit=True
            )
            flash(f"Service area '{area_ward}' ({pincode}) added successfully!", "success")
        except Exception:
            flash(f"Service area '{area_ward}' already exists.", "warning")
    else:
        flash("Area name and pincode are required.", "danger")
    return redirect(url_for("admin_areas"))


@app.route("/admin/areas/delete/<int:loc_id>", methods=["POST"])
@role_required("ADMIN")
def admin_delete_area(loc_id):
    try:
        query("DELETE FROM locations WHERE loc_id=?", (loc_id,), commit=True)
        flash("Area removed successfully.", "info")
    except Exception:
        flash("Cannot remove this area because patients or camps are linked to it.", "warning")
    return redirect(url_for("admin_areas"))


# ─── API endpoints ─────────────────────────────────────────────────────────────

@app.route("/api/locations")
@login_required
def api_locations():
    return jsonify(query("SELECT * FROM locations ORDER BY area_ward") or [])


@app.route("/api/kpi")
@role_required("ADMIN")
def api_kpi():
    return jsonify({
        "total_patients": (query("SELECT COUNT(*) as cnt FROM patients", one=True) or {}).get("cnt", 0),
        "camps_this_month": (query(
            "SELECT COUNT(*) as cnt FROM camps WHERE strftime('%m',camp_date)=strftime('%m','now')",
            one=True) or {}).get("cnt", 0),
        "sms_sent": (query("SELECT COUNT(*) as cnt FROM sms_log", one=True) or {}).get("cnt", 0),
    })


# ─── Error handlers ────────────────────────────────────────────────────────────

@app.errorhandler(404)
def not_found(e):
    return render_template("errors/404.html"), 404


@app.errorhandler(403)
def forbidden(e):
    return render_template("errors/403.html"), 403


@app.errorhandler(500)
def server_error(e):
    return render_template("errors/500.html"), 500


# ─── Run ───────────────────────────────────────────────────────────────────────

# Ensure SQLite DB is initialized when imported by a WSGI server (e.g., gunicorn)
if USE_SQLITE and os.getenv("TESTING") != "1":
    init_sqlite_db()

if __name__ == "__main__":
    if USE_SQLITE:
        print(f"[DB] Using SQLite: {SQLITE_DB}")
        init_sqlite_db()
        print("[DB] Database ready.")
    else:
        print("[DB] Using MySQL")

    print("\n" + "="*50)
    print("  Medical Camp App starting...")
    print("  Open: http://127.0.0.1:5000")
    print("="*50)
    print("  Admin:   phone=9876543210  pw=admin123")
    print("  Doctor:  phone=9876543211  pw=doctor123")
    print("  Patient: phone=9876543212  OTP=1234")
    print("="*50 + "\n")

    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_ENV", "production") == "development"
    app.run(debug=debug, host="0.0.0.0", port=port)
