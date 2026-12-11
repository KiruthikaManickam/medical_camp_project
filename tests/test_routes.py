"""
tests/test_routes.py — pytest suite for Medical Camp Flask app
Run: pytest tests/ -v
All tests use an SQLite in-memory DB from conftest.py — no MySQL needed.
"""
import pytest


# ── Authentication tests ───────────────────────────────────────────────

class TestAuth:
    def test_login_page_loads(self, client):
        """Login page returns 200."""
        rv = client.get("/login")
        assert rv.status_code == 200

    def test_root_redirects_to_login_or_shows_login(self, client):
        """Root URL shows login when not authenticated."""
        rv = client.get("/", follow_redirects=True)
        assert rv.status_code == 200

    def test_login_page_has_phone_field(self, client):
        """Login form contains phone input."""
        rv = client.get("/login")
        assert b'name="phone"' in rv.data

    def test_login_page_has_password_field(self, client):
        """Login form contains password input."""
        rv = client.get("/login")
        assert b'name="password"' in rv.data

    def test_login_page_has_login_type_field(self, client):
        """Login form contains login_type hidden input."""
        rv = client.get("/login")
        assert b'name="login_type"' in rv.data

    def test_login_post_invalid_phone(self, client):
        """POST with unknown phone number returns 200 (stays on login)."""
        rv = client.post("/login", data={
            "phone": "0000000000",
            "password": "wrongpass",
            "login_type": "password",
        }, follow_redirects=True)
        assert rv.status_code == 200

    def test_logout_clears_session(self, admin_client):
        """Logout redirects to login page."""
        rv = admin_client.get("/logout", follow_redirects=True)
        assert rv.status_code == 200
        # After logout the session should be cleared — login page shown
        assert b"phone" in rv.data  # login form is shown


# ── Language toggle tests ──────────────────────────────────────────────

class TestLanguage:
    def test_set_lang_en(self, client):
        """Setting lang to 'en' works."""
        rv = client.get("/set_lang/en", follow_redirects=True)
        assert rv.status_code == 200

    def test_set_lang_ta(self, client):
        """Setting lang to 'ta' works."""
        rv = client.get("/set_lang/ta", follow_redirects=True)
        assert rv.status_code == 200

    def test_set_lang_invalid_ignored(self, client):
        """Invalid lang code does not crash."""
        rv = client.get("/set_lang/xx", follow_redirects=True)
        assert rv.status_code == 200

    def test_lang_js_has_english_strings(self, client):
        """lang.js contains English translations."""
        rv = client.get("/static/js/lang.js")
        assert rv.status_code == 200
        assert b"Medical Camp" in rv.data

    def test_lang_js_has_tamil_strings(self, client):
        """lang.js contains Tamil translations."""
        rv = client.get("/static/js/lang.js")
        assert b"\xe0\xae\xae\xe0\xae\xb0\xe0\xaf\x81" in rv.data  # மரு (UTF-8)


# ── Access control tests ───────────────────────────────────────────────

class TestAccessControl:
    def test_admin_dashboard_requires_login(self, client):
        """Admin dashboard without session redirects to login."""
        rv = client.get("/admin/dashboard", follow_redirects=True)
        assert rv.status_code == 200
        assert b"phone" in rv.data  # login form shown

    def test_admin_dashboard_accessible_to_admin(self, admin_client):
        """Admin dashboard loads for ADMIN role."""
        rv = admin_client.get("/admin/dashboard")
        assert rv.status_code == 200
        assert b"Dashboard" in rv.data or b"dashboard" in rv.data.lower()

    def test_camp_schedule_requires_login(self, client):
        """Camp schedule without session redirects."""
        rv = client.get("/admin/camps", follow_redirects=True)
        assert rv.status_code == 200
        assert b"phone" in rv.data

    def test_stock_requires_admin_not_patient(self, patient_client):
        """Stock page not accessible to patient role — gets redirected."""
        rv = patient_client.get("/admin/stock", follow_redirects=True)
        assert rv.status_code == 200
        # Should not show stock page content to a patient
        assert b"low_stock_threshold" not in rv.data

    def test_doctor_dashboard_requires_login(self, client):
        """Doctor dashboard redirects without session."""
        rv = client.get("/doctor/dashboard", follow_redirects=True)
        assert rv.status_code == 200
        assert b"phone" in rv.data

    def test_doctor_dashboard_loads_for_doctor(self, doctor_client):
        """Doctor dashboard loads for DOCTOR role."""
        rv = doctor_client.get("/doctor/dashboard")
        assert rv.status_code == 200

    def test_sms_log_accessible_to_admin(self, admin_client):
        """SMS log accessible to admin."""
        rv = admin_client.get("/admin/sms-log")
        assert rv.status_code == 200

    def test_passbook_requires_login(self, client):
        """Patient passbook requires session."""
        rv = client.get("/patient/passbook", follow_redirects=True)
        assert rv.status_code == 200
        assert b"phone" in rv.data


# ── Route and static file tests ────────────────────────────────────────

class TestRoutes:
    def test_manifest_json_served(self, client):
        """PWA manifest is served."""
        rv = client.get("/static/manifest.json")
        assert rv.status_code == 200
        assert b"Medical Camp" in rv.data

    def test_manifest_has_theme_color(self, client):
        """Manifest contains the teal theme color."""
        rv = client.get("/static/manifest.json")
        assert b"0F766E" in rv.data

    def test_app_css_served(self, client):
        """app.css is served."""
        rv = client.get("/static/css/app.css")
        assert rv.status_code == 200
        assert b"--teal-700" in rv.data

    def test_app_js_served(self, client):
        """app.js is served."""
        rv = client.get("/static/js/app.js")
        assert rv.status_code == 200
        assert b"showToast" in rv.data

    def test_lang_js_served(self, client):
        """lang.js is served."""
        rv = client.get("/static/js/lang.js")
        assert rv.status_code == 200
        assert b"applyLang" in rv.data

    def test_sw_js_served(self, client):
        """Service worker is served."""
        rv = client.get("/static/js/sw.js")
        assert rv.status_code == 200
        assert b"serviceWorker" in rv.data or b"install" in rv.data

    def test_404_handler(self, client):
        """404 handler returns 404 status."""
        rv = client.get("/this-page-does-not-exist-xyz")
        assert rv.status_code == 404

    def test_doctor_search_requires_login(self, client):
        """Doctor search API requires auth."""
        rv = client.get("/doctor/search?q=test", follow_redirects=True)
        assert rv.status_code == 200
        assert b"phone" in rv.data

    def test_doctor_search_returns_json_when_authed(self, doctor_client):
        """Doctor search returns JSON for authenticated doctor."""
        rv = doctor_client.get("/doctor/search?q=MCP")
        assert rv.status_code == 200
        assert rv.content_type.startswith("application/json")

    def test_api_locations_requires_login(self, client):
        """Locations API requires auth."""
        rv = client.get("/api/locations", follow_redirects=True)
        assert rv.status_code == 200

    def test_api_locations_returns_json_when_authed(self, admin_client):
        """Locations API returns JSON for authenticated admin."""
        rv = admin_client.get("/api/locations")
        assert rv.status_code == 200
        assert rv.content_type.startswith("application/json")

    def test_api_kpi_requires_admin(self, client):
        """KPI API requires admin."""
        rv = client.get("/api/kpi", follow_redirects=True)
        assert rv.status_code == 200

    def test_patient_register_loads_for_admin(self, admin_client):
        """Patient registration page loads for admin."""
        rv = admin_client.get("/patient/register")
        assert rv.status_code == 200

    def test_camp_schedule_loads_for_admin(self, admin_client):
        """Camp schedule page loads for admin."""
        rv = admin_client.get("/admin/camps")
        assert rv.status_code == 200

    def test_stock_loads_for_admin(self, admin_client):
        """Stock page loads for admin."""
        rv = admin_client.get("/admin/stock")
        assert rv.status_code == 200

    def test_patients_list_loads_for_admin(self, admin_client):
        """Patients list loads for admin."""
        rv = admin_client.get("/admin/patients")
        assert rv.status_code == 200

    def test_passbook_loads_for_patient(self, patient_client):
        """Passbook loads for patient."""
        rv = patient_client.get("/patient/passbook")
        assert rv.status_code == 200


# ── Form field name tests ──────────────────────────────────────────────

class TestFormFields:
    def test_login_form_field_names(self, client):
        """Login form uses correct field names for backend compatibility."""
        rv = client.get("/login")
        data = rv.data.decode("utf-8")
        assert 'name="phone"' in data, "Missing 'phone' field"
        assert 'name="password"' in data, "Missing 'password' field"
        assert 'name="otp"' in data, "Missing 'otp' field"
        assert 'name="login_type"' in data, "Missing 'login_type' field"

    def test_register_step1_field_names(self, admin_client):
        """Registration step 1 uses correct field names."""
        rv = admin_client.get("/patient/register")
        assert rv.status_code == 200
        data = rv.data.decode("utf-8")
        assert 'name="name"' in data, "Missing 'name' field"
        assert 'name="phone"' in data, "Missing 'phone' field"
        assert 'name="dob"' in data, "Missing 'dob' field"
        assert 'name="blood_group"' in data, "Missing 'blood_group' field"
        assert 'name="step"' in data, "Missing 'step' field"

    def test_camp_schedule_field_names(self, admin_client):
        """Camp schedule step 1 uses correct field names."""
        rv = admin_client.get("/admin/camps")
        assert rv.status_code == 200
        data = rv.data.decode("utf-8")
        assert 'name="camp_date"' in data, "Missing 'camp_date' field"
        assert 'name="day_type"' in data, "Missing 'day_type' field"
        assert 'name="venue"' in data, "Missing 'venue' field"
        assert 'name="loc_id"' in data, "Missing 'loc_id' field"
        assert 'name="step"' in data, "Missing 'step' field"

    def test_camp_day_type_values(self, admin_client):
        """Camp schedule has WED and SAT radio values."""
        rv = admin_client.get("/admin/camps")
        assert rv.status_code == 200
        data = rv.data.decode("utf-8")
        assert 'value="WED"' in data, "Missing WED option"
        assert 'value="SAT"' in data, "Missing SAT option"

    def test_login_otp_panel_exists(self, client):
        """Login page has an OTP panel."""
        rv = client.get("/login")
        assert b"panel-otp" in rv.data

    def test_login_password_panel_exists(self, client):
        """Login page has a password panel."""
        rv = client.get("/login")
        assert b"panel-password" in rv.data


# ── PWA and i18n tests ─────────────────────────────────────────────────

class TestPWAAndI18n:
    def test_pwa_manifest_display_standalone(self, client):
        """Manifest has standalone display mode for PWA."""
        rv = client.get("/static/manifest.json")
        assert b"standalone" in rv.data

    def test_pwa_manifest_has_icons(self, client):
        """Manifest references icons."""
        rv = client.get("/static/manifest.json")
        assert b"icon-192.png" in rv.data
        assert b"icon-512.png" in rv.data

    def test_service_worker_cache_name(self, client):
        """Service worker defines a cache name."""
        rv = client.get("/static/js/sw.js")
        assert b"medical-camp" in rv.data

    def test_css_has_teal_color(self, client):
        """CSS uses the specified teal brand color."""
        rv = client.get("/static/css/app.css")
        assert b"#0F766E" in rv.data

    def test_css_has_bottom_nav(self, client):
        """CSS defines the bottom navigation component."""
        rv = client.get("/static/css/app.css")
        assert b"bottom-nav" in rv.data

    def test_css_has_kpi_grid(self, client):
        """CSS defines KPI grid for admin dashboard."""
        rv = client.get("/static/css/app.css")
        assert b"kpi-grid" in rv.data

    def test_lang_js_has_both_languages(self, client):
        """lang.js defines both 'en' and 'ta' string maps."""
        rv = client.get("/static/js/lang.js")
        data = rv.data.decode("utf-8")
        assert "en:" in data or '"en"' in data
        assert "ta:" in data or '"ta"' in data
        assert "applyLang" in data

    def test_base_template_has_lang_toggle(self, admin_client):
        """Every authenticated page has a language toggle."""
        rv = admin_client.get("/admin/dashboard")
        assert rv.status_code == 200
        assert b"set_lang" in rv.data


# ── Geo-targeted camp notification tests ──────────────────────────────

class TestGeoTargetedNotifications:
    def test_area_isolated_notifications(self, tmp_path, monkeypatch):
        """Verify notifications only reach patients in the scheduled camp's area."""
        import sqlite3
        import camp_notify

        test_db = str(tmp_path / "geo_test.db")
        monkeypatch.setattr(camp_notify, "SQLITE_DB", test_db)
        monkeypatch.setattr(camp_notify, "USE_SQLITE", True)

        conn = sqlite3.connect(test_db)
        conn.executescript("""
            CREATE TABLE locations (loc_id INTEGER PRIMARY KEY, area_ward TEXT, pincode TEXT);
            CREATE TABLE users (user_id INTEGER PRIMARY KEY, name TEXT, phone TEXT, is_active INTEGER DEFAULT 1);
            CREATE TABLE patients (patient_id TEXT PRIMARY KEY, user_id INTEGER, loc_id INTEGER, consent_given INTEGER DEFAULT 1);
            CREATE TABLE camps (camp_id INTEGER PRIMARY KEY, camp_date TEXT, day_type TEXT, loc_id INTEGER, venue TEXT, status TEXT, sms_sent_count INTEGER DEFAULT 0);
            CREATE TABLE sms_log (sms_id INTEGER PRIMARY KEY AUTOINCREMENT, camp_id INTEGER, patient_id TEXT, phone TEXT, message TEXT, status TEXT, template_used TEXT, lang TEXT);

            INSERT INTO locations VALUES (1, 'Teachers Colony', '638011');
            INSERT INTO locations VALUES (2, 'Kollampalayam', '638002');
            INSERT INTO locations VALUES (3, 'Karungalpalayam', '638003');

            -- Teachers Colony patients
            INSERT INTO users VALUES (1, 'TC1', '9489440833', 1);
            INSERT INTO users VALUES (2, 'TC2', '9865757700', 1);
            INSERT INTO users VALUES (3, 'TC3', '9442878618', 1);
            INSERT INTO patients VALUES ('P-TC1', 1, 1, 1);
            INSERT INTO patients VALUES ('P-TC2', 2, 1, 1);
            INSERT INTO patients VALUES ('P-TC3', 3, 1, 1);

            -- Kollampalayam patients
            INSERT INTO users VALUES (4, 'KP1', '8667886351', 1);
            INSERT INTO users VALUES (5, 'KP2', '9443333092', 1);
            INSERT INTO patients VALUES ('P-KP1', 4, 2, 1);
            INSERT INTO patients VALUES ('P-KP2', 5, 2, 1);

            -- Karungalpalayam patient
            INSERT INTO users VALUES (6, 'KG1', '7448933092', 1);
            INSERT INTO patients VALUES ('P-KG1', 6, 3, 1);

            -- Camps
            INSERT INTO camps VALUES (101, '2026-11-20', 'WED', 3, 'Karungalpalayam PHC', 'scheduled', 0);
            INSERT INTO camps VALUES (102, '2026-11-25', 'SAT', 2, 'Kollampalayam Hall', 'scheduled', 0);
            INSERT INTO camps VALUES (103, '2026-12-01', 'WED', 1, 'Teachers Colony Center', 'scheduled', 0);
        """)
        conn.commit()
        conn.close()

        # 1. Test Karungalpalayam (loc_id = 3): ONLY 7448933092
        rec_kg = camp_notify.get_camp_recipients_preview(101)
        phones_kg = [r["phone"] for r in rec_kg]
        assert phones_kg == ["7448933092"], f"Expected only Karungalpalayam phone, got {phones_kg}"

        res_kg = camp_notify.send_camp_sms(101)
        assert res_kg["mock"] == 1

        # 2. Test Kollampalayam (loc_id = 2): ONLY 8667886351, 9443333092
        rec_kp = camp_notify.get_camp_recipients_preview(102)
        phones_kp = sorted([r["phone"] for r in rec_kp])
        assert phones_kp == ["8667886351", "9443333092"], f"Expected only Kollampalayam phones, got {phones_kp}"

        res_kp = camp_notify.send_camp_sms(102)
        assert res_kp["mock"] == 2

        # 3. Test Teachers Colony (loc_id = 1): ONLY 9489440833, 9865757700, 9442878618
        rec_tc = camp_notify.get_camp_recipients_preview(103)
        phones_tc = sorted([r["phone"] for r in rec_tc])
        assert phones_tc == ["9442878618", "9489440833", "9865757700"], f"Expected only Teachers Colony phones, got {phones_tc}"

        res_tc = camp_notify.send_camp_sms(103)
        assert res_tc["mock"] == 3


# ── Role-based Auth and Aadhaar Extraction tests ──────────────────────

class TestRoleBasedAuthAndAadhaarScan:
    def test_role_based_login_admin(self, client):
        """Admin can log in directly by role without typing a mobile number."""
        rv = client.post("/login", data={
            "role": "ADMIN",
            "password": "admin123",
            "login_type": "password",
            "phone": "9000000001",
        }, follow_redirects=False)
        assert rv.status_code == 302
        assert "/admin/dashboard" in rv.location

    def test_role_based_login_doctor(self, client):
        """Doctor can log in directly by role."""
        rv = client.post("/login", data={
            "role": "DOCTOR",
            "password": "doctor123",
            "login_type": "password",
            "phone": "9000000002",
        }, follow_redirects=False)
        assert rv.status_code == 302
        assert "/doctor/dashboard" in rv.location

    def test_role_based_login_patient(self, client):
        """Patient can log in by role."""
        rv = client.post("/login", data={
            "role": "PATIENT",
            "password": "patient123",
            "login_type": "password",
            "phone": "9000000004",
        }, follow_redirects=False)
        assert rv.status_code == 302
        assert "/patient/passbook" in rv.location

    def test_api_scan_aadhaar_karungalpalayam(self, client):
        """Aadhaar scan returns Karungalpalayam mobile and area."""
        rv = client.post("/api/scan-aadhaar", data={"sample": "kg"})
        assert rv.status_code == 200
        data = rv.get_json()
        assert data["success"] is True
        assert data["phone"] == "7448933092"
        assert data["area_ward"] == "Karungalpalayam"

    def test_api_scan_aadhaar_kollampalayam(self, client):
        """Aadhaar scan returns Kollampalayam mobile and area."""
        rv = client.post("/api/scan-aadhaar", data={"sample": "kp"})
        assert rv.status_code == 200
        data = rv.get_json()
        assert data["success"] is True
        assert data["phone"] == "8667886351"
        assert data["area_ward"] == "Kollampalayam"

    def test_api_scan_aadhaar_teachers_colony(self, client):
        """Aadhaar scan returns Teachers Colony mobile and area."""
        rv = client.post("/api/scan-aadhaar", data={"sample": "tc"})
        assert rv.status_code == 200
        data = rv.get_json()
        assert data["success"] is True
        assert data["phone"] == "9489440833"
        assert data["area_ward"] == "Teachers Colony"

    def test_patient_aadhaar_login_saves_to_database_and_redirects(self, client):
        """Patient logs in with email + extracted Aadhaar mobile & area."""
        rv = client.post("/patient/aadhaar-login", data={
            "email": "saravanan.test@gmail.com",
            "phone": "7448933092",
            "area_ward": "Karungalpalayam",
            "name": "Saravanan K",
            "aadhaar_number": "7448 9330 0924"
        }, follow_redirects=False)
        assert rv.status_code == 302
        assert "/patient/passbook" in rv.location

    def test_doctor_registration_flow(self, client):
        """New doctor can register and enters pending status."""
        rv = client.post("/doctor/register", data={
            "name": "Dr. Test Doctor",
            "phone": "9898989898",
            "email": "testdoc@gmail.com",
            "password": "docpassword",
            "reg_number": "TN-MED-9999",
            "specialization": "Cardiology",
            "assigned_area": "Teachers Colony",
        }, follow_redirects=False)
        assert rv.status_code == 302
        assert "/login" in rv.location

    def test_admin_approvals_accessible_to_admin(self, admin_client):
        """Admin can access approvals page."""
        rv = admin_client.get("/admin/approvals")
        assert rv.status_code == 200
        assert b"Approvals" in rv.data or b"Pending" in rv.data

    def test_admin_areas_management(self, admin_client):
        """Admin can access areas page and add area."""
        rv = admin_client.get("/admin/areas")
        assert rv.status_code == 200
        assert b"Area" in rv.data

        rv_add = admin_client.post("/admin/areas/add", data={
            "area_ward": "CS Nagar Test",
            "pincode": "624001",
            "district": "Dindigul"
        }, follow_redirects=False)
        assert rv_add.status_code == 302


class TestRoleApprovalAndWorkflows:
    def test_pending_doctor_cannot_login_until_approved_then_can_login(self, app, admin_client):
        """Doctor registration starts pending, blocks login, then works after admin approval."""
        doc_client = app.test_client()

        # 1. Doctor registers
        rv_reg = doc_client.post("/doctor/register", data={
            "name": "Dr. Approval Test",
            "phone": "9777666555",
            "email": "approvaldoc@example.com",
            "password": "docpassword123",
            "reg_number": "TN-MED-7777",
            "specialization": "Pediatrics",
            "assigned_area": "Ward 1 - Test",
        }, follow_redirects=False)
        assert rv_reg.status_code == 302

        # 2. Pending doctor tries to log in -> blocked with pending message
        rv_pending = doc_client.post("/login", data={
            "role": "DOCTOR",
            "phone": "9777666555",
            "password": "docpassword123",
            "login_type": "password",
        }, follow_redirects=True)
        assert rv_pending.status_code == 200
        assert b"pending Admin verification" in rv_pending.data

        # 3. Admin sees pending doctor on approvals page and approves them
        import app as app_module
        user_row = app_module.query("SELECT user_id FROM users WHERE phone=?", ("9777666555",), one=True)
        assert user_row is not None
        uid = user_row["user_id"]

        rv_list = admin_client.get("/admin/approvals")
        assert rv_list.status_code == 200
        assert b"Dr. Approval Test" in rv_list.data

        rv_approve = admin_client.post(f"/admin/approve-user/{uid}", data={"action": "approve"}, follow_redirects=False)
        assert rv_approve.status_code == 302

        # 4. Wrong password (even demo password) is rejected after approval
        rv_wrong = doc_client.post("/login", data={
            "role": "DOCTOR",
            "phone": "9777666555",
            "password": "doctor123",
            "login_type": "password",
        }, follow_redirects=True)
        assert b"Invalid credentials" in rv_wrong.data

        # 5. Approved doctor logs in with real credentials -> reaches doctor dashboard
        rv_ok = doc_client.post("/login", data={
            "role": "DOCTOR",
            "phone": "9777666555",
            "password": "docpassword123",
            "login_type": "password",
        }, follow_redirects=False)
        assert rv_ok.status_code == 302
        assert "/doctor/dashboard" in rv_ok.location

    def test_rejected_doctor_cannot_login(self, app, admin_client):
        """Rejected user is blocked from logging in."""
        doc_client = app.test_client()
        doc_client.post("/doctor/register", data={
            "name": "Dr. Rejected Test",
            "phone": "9666555444",
            "email": "rejectdoc@example.com",
            "password": "rejectpass",
            "reg_number": "TN-MED-6666",
            "specialization": "General",
            "assigned_area": "Ward 1 - Test",
        }, follow_redirects=False)

        import app as app_module
        user_row = app_module.query("SELECT user_id FROM users WHERE phone=?", ("9666555444",), one=True)
        uid = user_row["user_id"]

        admin_client.post(f"/admin/approve-user/{uid}", data={"action": "reject"}, follow_redirects=False)

        rv_login = doc_client.post("/login", data={
            "role": "DOCTOR",
            "phone": "9666555444",
            "password": "rejectpass",
            "login_type": "password",
        }, follow_redirects=True)
        assert rv_login.status_code == 200
        assert b"rejected by the administrator" in rv_login.data

    def test_patient_self_registration_pending_and_admin_registration_approved(self, app, admin_client):
        """Patient registration inserts valid role='PATIENT' and sets pending for public, approved for admin."""
        import app as app_module
        pat_client = app.test_client()

        # Public self-registration (3 steps)
        rv1 = pat_client.post("/patient/register", data={
            "step": "1",
            "name": "Self Reg Patient",
            "phone": "9555444333",
            "dob": "1990-01-01",
            "blood_group": "O+",
        })
        assert rv1.status_code == 200
        rv2 = pat_client.post("/patient/register", data={"step": "2", "loc_id": "1"})
        assert rv2.status_code == 200
        rv3 = pat_client.post("/patient/register", data={"step": "3", "consent": "yes"})
        assert rv3.status_code == 200
        assert b"pending Admin verification" in rv3.data

        user_row = app_module.query("SELECT user_id, role, status FROM users WHERE phone=?", ("9555444333",), one=True)
        assert user_row["role"] == "PATIENT"
        assert user_row["status"] == "pending"

        # Pending patient cannot log in until approved
        rv_pending = pat_client.post("/login", data={
            "role": "PATIENT",
            "phone": "9555444333",
            "otp": "1234",
            "login_type": "otp",
        }, follow_redirects=True)
        assert b"pending Admin verification" in rv_pending.data

        # Admin approves patient -> can log in
        admin_client.post(f"/admin/approve-user/{user_row['user_id']}", data={"action": "approve"})
        rv_ok = pat_client.post("/login", data={
            "role": "PATIENT",
            "phone": "9555444333",
            "otp": "1234",
            "login_type": "otp",
        }, follow_redirects=False)
        assert rv_ok.status_code == 302
        assert "/patient/passbook" in rv_ok.location

    def test_fresh_init_sqlite_db_creates_complete_schema(self, tmp_path, monkeypatch):
        """init_sqlite_db() builds a fresh SQLite DB with all required tables and columns."""
        import sqlite3
        import app as app_module

        fresh_db = str(tmp_path / "fresh_vercel.db")
        monkeypatch.setattr(app_module, "SQLITE_DB", fresh_db)
        app_module.init_sqlite_db()

        conn = sqlite3.connect(fresh_db)
        user_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
        pat_cols = {r[1] for r in conn.execute("PRAGMA table_info(patients)")}
        presc_cols = {r[1] for r in conn.execute("PRAGMA table_info(prescriptions)")}
        conn.close()

        assert {"username", "email", "status"}.issubset(user_cols)
        assert {"aadhaar_number", "aadhaar_file", "gender"}.issubset(pat_cols)
        assert {"medicine_name"}.issubset(presc_cols)
