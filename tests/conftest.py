"""
conftest.py — pytest configuration with SQLite test database
Provides a fully-working in-memory test database so tests run
without needing a MySQL server.
"""
import os
import sqlite3
import pytest
import tempfile

# Configure app for testing BEFORE importing the app module
os.environ["TESTING"] = "1"
os.environ["DB_NAME"] = ":memory:"   # will be overridden by fixture
os.environ["DB_HOST"] = "sqlite"     # sentinel to use SQLite


from app import app as flask_app


# ── SQLite-compatible schema (subset needed for tests) ─────────────────
SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS locations (
    loc_id INTEGER PRIMARY KEY AUTOINCREMENT,
    pincode TEXT NOT NULL,
    area_ward TEXT NOT NULL,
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
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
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
    consent_date DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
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
    published_at DATETIME,
    sms_sent_count INTEGER DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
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
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS medicine_batches (
    batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
    med_id INTEGER NOT NULL,
    batch_number TEXT,
    stock_qty INTEGER NOT NULL DEFAULT 0,
    expiry_date TEXT NOT NULL,
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS consultations (
    visit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL,
    doctor_id INTEGER,
    camp_id INTEGER,
    visit_datetime DATETIME DEFAULT CURRENT_TIMESTAMP,
    bp_systolic INTEGER,
    bp_diastolic INTEGER,
    sugar REAL,
    weight REAL,
    temperature REAL,
    diagnosis TEXT,
    notes TEXT,
    complaints TEXT,
    suggestions TEXT,
    followup_needed INTEGER DEFAULT 0,
    queue_status TEXT DEFAULT 'waiting',
    referral_notes TEXT,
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

CREATE TABLE IF NOT EXISTS prescription_templates (
    tpl_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    medicines TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS camp_doctor_notes (
    note_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id INTEGER NOT NULL,
    note_date TEXT NOT NULL,
    notes TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(doctor_id, note_date)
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
    sent_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT,
    table_name TEXT,
    record_id TEXT,
    details TEXT,
    ip_address TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""

SEED_SQL = """
INSERT OR IGNORE INTO locations (pincode, area_ward) VALUES ('600001','Ward 1 - Test');
INSERT OR IGNORE INTO users (user_id, name, phone, password_hash, role)
    VALUES (1,'Admin User','9000000001',
        'pbkdf2:sha256:260000$x$hash_placeholder','ADMIN');
INSERT OR IGNORE INTO users (user_id, name, phone, password_hash, role)
    VALUES (2,'Dr. Test','9000000002',
        'pbkdf2:sha256:260000$x$hash_placeholder','DOCTOR');
INSERT OR IGNORE INTO users (user_id, name, phone, password_hash, role)
    VALUES (3,'Test Patient','9000000004',
        'pbkdf2:sha256:260000$x$hash_placeholder','PATIENT');
INSERT OR IGNORE INTO doctors (user_id, specialization, reg_number)
    VALUES (2,'General Medicine','TN-TEST-001');
INSERT OR IGNORE INTO patients (patient_id, user_id, loc_id, consent_given)
    VALUES ('MCP-TEST0001', 3, 1, 1);
INSERT OR IGNORE INTO medicine_stock (med_name, category, unit, low_stock_threshold)
    VALUES ('Paracetamol 500mg','Analgesic','tablet',50);
"""


@pytest.fixture(scope="session")
def db_path():
    """Create a temporary SQLite database file for the test session."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    conn = sqlite3.connect(path)
    conn.executescript(SQLITE_SCHEMA)
    conn.executescript(SEED_SQL)
    conn.commit()
    conn.close()
    yield path
    os.unlink(path)


@pytest.fixture(scope="session")
def app(db_path):
    """Configure Flask app to use SQLite test database."""
    flask_app.config.update({
        "TESTING": True,
        "SECRET_KEY": "test-secret-key",
        "DB_PATH": db_path,   # custom key for SQLite override
        "WTF_CSRF_ENABLED": False,
        "SERVER_NAME": None,
    })
    # Patch the get_db function to use SQLite
    import app as app_module

    def _sqlite_query(sql, args=(), one=False, commit=False):
        """SQLite-compatible query replacement for tests."""
        # Translate MySQL-isms to SQLite
        sql = sql.replace("%s", "?")
        sql = sql.replace("MONTH(camp_date)=MONTH(NOW())", "1=1")
        sql = sql.replace("MONTH(camp_date), YEAR(camp_date)", "1")
        sql = sql.replace("DATE_FORMAT(camp_date,'%b %Y')", "camp_date")
        sql = sql.replace("YEAR(camp_date)=YEAR(NOW())", "1=1")
        sql = sql.replace("CURDATE()", "date('now')")
        sql = sql.replace("NOW()", "datetime('now')")
        sql = sql.replace("CURRENT_TIMESTAMP", "datetime('now')")
        sql = sql.replace("AUTO_INCREMENT", "AUTOINCREMENT")

        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        try:
            cur.execute(sql, args)
            if commit:
                conn.commit()
                return cur.lastrowid
            result = cur.fetchone() if one else cur.fetchall()
            # Convert sqlite3.Row to dict-like
            if one and result:
                return dict(result)
            elif not one and result:
                return [dict(r) for r in result]
            return result
        finally:
            conn.close()

    app_module.query = _sqlite_query
    yield flask_app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def admin_client(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 1
        sess["user_name"] = "Admin User"
        sess["role"] = "ADMIN"
        sess["lang"] = "en"
    return client


@pytest.fixture
def doctor_client(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 2
        sess["user_name"] = "Dr. Test"
        sess["role"] = "DOCTOR"
        sess["lang"] = "en"
    return client


@pytest.fixture
def patient_client(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 3
        sess["user_name"] = "Test Patient"
        sess["role"] = "PATIENT"
        sess["lang"] = "en"
    return client
