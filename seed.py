"""
seed.py — Populate the medical_camp database with demo data.
Run: python seed.py
"""
import os
import pymysql
import json
from datetime import date, timedelta
from werkzeug.security import generate_password_hash
from dotenv import load_dotenv

load_dotenv()

conn = pymysql.connect(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", 3306)),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", ""),
    database=os.getenv("DB_NAME", "medical_camp"),
    charset="utf8mb4",
    cursorclass=pymysql.cursors.DictCursor,
    autocommit=False,
)

cur = conn.cursor()

# Locations
locations = [
    ("600001", "Ward 1 - Washermanpet", "Chennai"),
    ("600002", "Ward 2 - Tondiarpet", "Chennai"),
    ("600003", "Ward 3 - Royapuram", "Chennai"),
    ("641001", "Ward 1 - RS Puram", "Coimbatore"),
    ("641002", "Ward 2 - Gandhipuram", "Coimbatore"),
    ("638011", "Teachers Colony", "Erode"),
    ("638002", "Kollampalayam", "Erode"),
    ("638003", "Karungalpalayam", "Erode"),
]
for pincode, area, district in locations:
    cur.execute(
        "INSERT IGNORE INTO locations (pincode, area_ward, district) VALUES (%s,%s,%s)",
        (pincode, area, district),
    )

conn.commit()

# Fetch location IDs
cur.execute("SELECT * FROM locations")
locs = {r["area_ward"]: r["loc_id"] for r in cur.fetchall()}

# Users
users = [
    ("Admin User", "9000000001", "ADMIN", "admin123"),
    ("Dr. Priya Raman", "9000000002", "DOCTOR", "doctor123"),
    ("Dr. Karthik Murugan", "9000000003", "DOCTOR", "doctor123"),
    ("Murugan Selvam", "9000000004", "PATIENT", None),
    ("Lakshmi Devi", "9000000005", "PATIENT", None),
    ("Ramasamy K", "9000000006", "PATIENT", None),
    ("Kamala Krishnan", "9000000007", "PATIENT", None),
    ("Senthil Nathan", "9000000008", "PATIENT", None),
    ("TC Resident 1", "9489440833", "PATIENT", None),
    ("TC Resident 2", "9865757700", "PATIENT", None),
    ("TC Resident 3", "9442878618", "PATIENT", None),
    ("Kollampalayam Resident 1", "8667886351", "PATIENT", None),
    ("Kollampalayam Resident 2", "9443333092", "PATIENT", None),
    ("Karungalpalayam Resident 1", "7448933092", "PATIENT", None),
]

user_ids = {}
for name, phone, role, password in users:
    cur.execute("SELECT user_id FROM users WHERE phone=%s", (phone,))
    existing = cur.fetchone()
    if existing:
        user_ids[phone] = existing["user_id"]
        continue
    pw_hash = generate_password_hash(password) if password else generate_password_hash("1234")
    cur.execute(
        "INSERT INTO users (name, phone, password_hash, role) VALUES (%s,%s,%s,%s)",
        (name, phone, pw_hash, role),
    )
    user_ids[phone] = cur.lastrowid

conn.commit()

# Doctors
doctor_data = [
    ("9000000002", "General Medicine", "TN-MED-2345", "Ward 2 - Tondiarpet"),
    ("9000000003", "Diabetology", "TN-MED-6789", "Ward 1 - Washermanpet"),
]
doctor_ids = {}
for phone, spec, reg, area in doctor_data:
    uid = user_ids[phone]
    cur.execute("SELECT doctor_id FROM doctors WHERE user_id=%s", (uid,))
    existing = cur.fetchone()
    if existing:
        doctor_ids[phone] = existing["doctor_id"]
        continue
    cur.execute(
        "INSERT INTO doctors (user_id, specialization, reg_number, assigned_area) VALUES (%s,%s,%s,%s)",
        (uid, spec, reg, area),
    )
    doctor_ids[phone] = cur.lastrowid

conn.commit()

# Patients
patient_data = [
    ("9000000004", "MCP-20240001", "1990-05-15", "O+", locs["Ward 2 - Tondiarpet"], ["diabetes"], "Penicillin"),
    ("9000000005", "MCP-20240002", "1965-11-20", "A+", locs["Ward 2 - Tondiarpet"], ["hypertension"], None),
    ("9000000006", "MCP-20240003", "1978-03-08", "B+", locs["Ward 1 - Washermanpet"], ["diabetes", "hypertension"], None),
    ("9000000007", "MCP-20240004", "1985-07-12", "AB+", locs["Ward 1 - Washermanpet"], [], None),
    ("9000000008", "MCP-20240005", "1972-09-25", "O+", locs["Ward 1 - RS Puram"], ["hypertension"], None),
    ("9489440833", "MCP-TC0001", "1988-04-12", "B+", locs["Teachers Colony"], [], None),
    ("9865757700", "MCP-TC0002", "1992-09-25", "O+", locs["Teachers Colony"], [], None),
    ("9442878618", "MCP-TC0003", "1975-11-05", "A+", locs["Teachers Colony"], [], None),
    ("8667886351", "MCP-KP0001", "1984-02-18", "AB+", locs["Kollampalayam"], [], None),
    ("9443333092", "MCP-KP0002", "1990-07-30", "O-", locs["Kollampalayam"], [], None),
    ("7448933092", "MCP-KG0001", "1982-12-10", "B-", locs["Karungalpalayam"], [], None),
]
for phone, pid, dob, bg, loc_id, chronic, allergies in patient_data:
    uid = user_ids[phone]
    cur.execute("SELECT patient_id FROM patients WHERE patient_id=%s", (pid,))
    if cur.fetchone():
        continue
    cur.execute(
        """INSERT INTO patients (patient_id, user_id, dob, blood_group, loc_id,
           chronic_conditions, allergies, consent_given, consent_date)
           VALUES (%s,%s,%s,%s,%s,%s,%s,1,NOW())""",
        (pid, uid, dob, bg, loc_id, json.dumps(chronic), allergies),
    )

conn.commit()

# Camps
today = date.today()
camps_data = [
    (today - timedelta(days=5), "SAT", locs["Ward 2 - Tondiarpet"], "Ward 2 Community Hall", "published"),
    (today - timedelta(days=12), "WED", locs["Ward 1 - Washermanpet"], "Washermanpet PHC", "completed"),
    (today + timedelta(days=2), "WED", locs["Ward 2 - Tondiarpet"], "Ward 2 Community Hall", "published"),
    (today + timedelta(days=5), "SAT", locs["Ward 1 - RS Puram"], "RS Puram Govt School", "scheduled"),
]
camp_ids = []
admin_id = user_ids["9000000001"]
for cdate, dtype, loc_id, venue, status in camps_data:
    cur.execute(
        """INSERT INTO camps (camp_date, day_type, loc_id, venue, status, created_by, sms_sent_count)
           VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (cdate, dtype, loc_id, venue, status, admin_id, 4 if status == "published" else 0),
    )
    camp_ids.append(cur.lastrowid)

conn.commit()

# Medicine stock
medicines = [
    ("Metformin 500mg", "Antidiabetic", "tablet", 100),
    ("Amlodipine 5mg", "Antihypertensive", "tablet", 50),
    ("Paracetamol 500mg", "Analgesic", "tablet", 200),
    ("ORS Sachets", "Electrolyte", "sachet", 30),
    ("Vitamin D3 1000IU", "Supplement", "capsule", 50),
]
med_ids = []
for name, cat, unit, threshold in medicines:
    cur.execute("SELECT med_id FROM medicine_stock WHERE med_name=%s", (name,))
    existing = cur.fetchone()
    if existing:
        med_ids.append(existing["med_id"])
        continue
    cur.execute(
        "INSERT INTO medicine_stock (med_name, category, unit, low_stock_threshold) VALUES (%s,%s,%s,%s)",
        (name, cat, unit, threshold),
    )
    med_ids.append(cur.lastrowid)

conn.commit()

# Batches
import random
batches = [
    ("BATCH-001", 250, "2026-06-30"),
    ("BATCH-002", 40, "2025-12-31"),   # low stock
    ("BATCH-003", 500, "2026-09-15"),
    ("BATCH-004", 15, "2025-10-01"),   # expired + very low
    ("BATCH-005", 120, "2027-01-01"),
]
batch_ids = []
for i, (med_id, (bnum, qty, exp)) in enumerate(zip(med_ids, batches)):
    cur.execute("SELECT batch_id FROM medicine_batches WHERE batch_number=%s", (bnum,))
    existing = cur.fetchone()
    if existing:
        batch_ids.append(existing["batch_id"])
        continue
    cur.execute(
        "INSERT INTO medicine_batches (med_id, batch_number, stock_qty, expiry_date) VALUES (%s,%s,%s,%s)",
        (med_id, bnum, qty, exp),
    )
    batch_ids.append(cur.lastrowid)

conn.commit()

# Consultations
visits = [
    ("MCP-20240001", doctor_ids["9000000002"], camp_ids[0], "120/80", 95.0, "Diabetes follow-up", "done"),
    ("MCP-20240002", doctor_ids["9000000002"], camp_ids[0], "140/90", None, "Hypertension control", "done"),
    ("MCP-20240003", doctor_ids["9000000003"], camp_ids[1], "130/85", 180.0, "Diabetes + Hypertension", "done"),
]
visit_ids = []
for pid, did, cid, bp, sugar, diag, status in visits:
    bp_parts = bp.split("/")
    cur.execute(
        """INSERT INTO consultations (patient_id, doctor_id, camp_id, bp_systolic, bp_diastolic,
           sugar, weight, temperature, diagnosis, status)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (pid, did, cid, int(bp_parts[0]), int(bp_parts[1]), sugar, 65.0, 98.6, diag, status),
    )
    visit_ids.append(cur.lastrowid)

conn.commit()

# Prescriptions
for vid in visit_ids:
    if batch_ids:
        cur.execute(
            "INSERT INTO prescriptions (visit_id, batch_id, quantity, dosage_instruction) VALUES (%s,%s,%s,%s)",
            (vid, batch_ids[0], 30, "1 tablet twice daily after food"),
        )

conn.commit()

# SMS log (mock entries)
sms_entries = [
    (camp_ids[0], "MCP-20240001", "9000000004", "Dear Murugan, a medical camp is on Saturday at Ward 2 Community Hall.", "mock"),
    (camp_ids[0], "MCP-20240002", "9000000005", "Dear Lakshmi, a medical camp is on Saturday at Ward 2 Community Hall.", "mock"),
    (camp_ids[2], "MCP-20240001", "9000000004", "Dear Murugan, upcoming medical camp on Wednesday at Ward 2 Community Hall.", "mock"),
    (camp_ids[2], "MCP-20240002", "9000000005", "Dear Lakshmi, upcoming medical camp on Wednesday at Ward 2 Community Hall.", "mock"),
]
for cid, pid, phone, msg, status in sms_entries:
    cur.execute("SELECT sms_id FROM sms_log WHERE camp_id=%s AND patient_id=%s LIMIT 1", (cid, pid))
    if cur.fetchone():
        continue
    cur.execute(
        "INSERT INTO sms_log (camp_id, patient_id, phone, message, status, template_used) VALUES (%s,%s,%s,%s,%s,'camp_alert')",
        (cid, pid, phone, msg, status),
    )

conn.commit()
cur.close()
conn.close()

print("✅ Seed data loaded successfully!")
print("\nDemo accounts:")
print("  Admin:   phone=9000000001  password=admin123")
print("  Doctor:  phone=9000000002  password=doctor123")
print("  Patient: phone=9000000004  OTP=1234")
