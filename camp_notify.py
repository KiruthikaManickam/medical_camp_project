"""
camp_notify.py — SMS notification engine (mock mode by default)
Supports SQLite (default) and MySQL.
"""
import os
import sqlite3
import urllib.parse
from datetime import datetime
import requests

WHATSAPP_API_TOKEN = os.getenv("WHATSAPP_API_TOKEN", "")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
SMS_MODE = os.getenv("SMS_MODE", "mock")
IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
USE_SQLITE = os.getenv("DB_HOST", "sqlite") == "sqlite" or os.getenv("DB_ENGINE", "sqlite") == "sqlite"
_DEFAULT_SQLITE_DB = os.path.join(os.path.dirname(__file__), "medical_camp.db")
SQLITE_DB = os.getenv("SQLITE_DB", "/tmp/medical_camp.db" if IS_VERCEL else _DEFAULT_SQLITE_DB)


def send_whatsapp_cloud_api(to_phone: str, message_text: str) -> bool:
    """
    Directly dispatch an automated WhatsApp message via Meta's WhatsApp Cloud API.
    Returns True if accepted by Meta, False otherwise.
    """
    token = os.getenv("WHATSAPP_API_TOKEN") or WHATSAPP_API_TOKEN
    phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID") or WHATSAPP_PHONE_NUMBER_ID

    if not token or not phone_id:
        return False

    clean_phone = "".join(filter(str.isdigit, str(to_phone)))
    if len(clean_phone) == 10:
        clean_phone = "91" + clean_phone

    url = f"https://graph.facebook.com/v19.0/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": clean_phone,
        "type": "text",
        "text": {"preview_url": False, "body": message_text},
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=10)
        return resp.status_code in (200, 201)
    except Exception as e:
        print(f"[WhatsApp API Error] {e}")
        return False


def _get_sqlite_conn():
    conn = sqlite3.connect(SQLITE_DB)
    conn.row_factory = sqlite3.Row
    return conn


def _get_mysql_conn():
    import pymysql
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "medical_camp"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


def _build_message(patient_name: str, camp_date: str, venue: str, lang: str = "en") -> str:
    """Build the message text in English or Tamil."""
    if lang == "ta":
        return (
            f"வணக்கம் {patient_name}! உங்கள் பகுதியில் {camp_date} அன்று "
            f"மருத்துவ முகாம் ({venue}) நடைபெறும். தவறாமல் கலந்துகொள்ளவும். "
            f"நலவாழ்வு முகாம் குழு."
        )
    return (
        f"Hello {patient_name}! A free medical camp is scheduled on {camp_date} "
        f"at {venue}. Please attend for free health checkup. - Medical Camp Team."
    )


def build_whatsapp_link(phone: str, message: str) -> str:
    """Generate 1-click WhatsApp wa.me link for sending messages without paid API."""
    clean_phone = "".join(filter(str.isdigit, str(phone)))
    if len(clean_phone) == 10:
        clean_phone = "91" + clean_phone
    encoded_text = urllib.parse.quote(message)
    return f"https://wa.me/{clean_phone}?text={encoded_text}"


def send_camp_sms(camp_id: int) -> dict:
    """
    Geo-filter patients matching the camp's loc_id and send SMS.
    Returns {'sent': n, 'failed': 0, 'mock': n} depending on SMS_MODE.
    """
    result = {"sent": 0, "failed": 0, "mock": 0}

    if USE_SQLITE:
        conn = _get_sqlite_conn()
        try:
            camp = conn.execute(
                """SELECT c.camp_id, c.camp_date, c.venue, c.loc_id, l.area_ward
                   FROM camps c JOIN locations l ON c.loc_id=l.loc_id
                   WHERE c.camp_id=?""",
                (camp_id,)
            ).fetchone()
            if not camp:
                return result

            camp = dict(camp)
            camp_date_str = camp["camp_date"][:10] if camp["camp_date"] else "TBD"

            patients = conn.execute(
                """SELECT p.patient_id, u.name, u.phone
                   FROM patients p JOIN users u ON p.user_id=u.user_id
                   WHERE p.loc_id=? AND u.is_active=1 AND p.consent_given=1""",
                (camp["loc_id"],)
            ).fetchall()

            for pat in patients:
                pat = dict(pat)
                existing = conn.execute(
                    "SELECT sms_id FROM sms_log WHERE camp_id=? AND patient_id=? LIMIT 1",
                    (camp_id, pat["patient_id"])
                ).fetchone()
                if existing:
                    continue

                lang = "en"
                msg = _build_message(pat["name"], camp_date_str, camp["venue"] or "TBD", lang)

                # Attempt automatic direct dispatch via WhatsApp Cloud API
                api_sent = send_whatsapp_cloud_api(pat["phone"], msg)

                if api_sent:
                    status = "sent"
                    result["sent"] += 1
                elif SMS_MODE != "mock":
                    status = "failed"
                    result["failed"] += 1
                else:
                    status = "mock"
                    result["mock"] += 1

                conn.execute(
                    """INSERT INTO sms_log (camp_id, patient_id, phone, message, status, template_used, lang)
                       VALUES (?,?,?,?,?,'camp_alert',?)""",
                    (camp_id, pat["patient_id"], pat["phone"], msg, status, lang)
                )

            total = result["sent"] + result["mock"]
            conn.execute(
                "UPDATE camps SET sms_sent_count=?, status='published' WHERE camp_id=?",
                (total, camp_id)
            )
            conn.commit()
        finally:
            conn.close()

    else:
        conn = _get_mysql_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT c.camp_id, c.camp_date, c.venue, c.loc_id, l.area_ward
                       FROM camps c JOIN locations l ON c.loc_id=l.loc_id
                       WHERE c.camp_id=%s""",
                    (camp_id,)
                )
                camp = cur.fetchone()
                if not camp:
                    return result

                camp_date_str = camp["camp_date"].strftime("%d %b %Y") if hasattr(camp["camp_date"], "strftime") else str(camp["camp_date"])

                cur.execute(
                    """SELECT p.patient_id, u.name, u.phone
                       FROM patients p JOIN users u ON p.user_id=u.user_id
                       WHERE p.loc_id=%s AND u.is_active=1 AND p.consent_given=1""",
                    (camp["loc_id"],)
                )
                for pat in cur.fetchall():
                    cur.execute("SELECT sms_id FROM sms_log WHERE camp_id=%s AND patient_id=%s LIMIT 1",
                                (camp_id, pat["patient_id"]))
                    if cur.fetchone():
                        continue

                    lang = "en"
                    msg = _build_message(pat["name"], camp_date_str, camp["venue"], lang)
                    api_sent = send_whatsapp_cloud_api(pat["phone"], msg)
                    if api_sent:
                        status = "sent"
                        result["sent"] += 1
                    elif SMS_MODE != "mock":
                        status = "failed"
                        result["failed"] += 1
                    else:
                        status = "mock"
                        result["mock"] += 1

                    cur.execute(
                        """INSERT INTO sms_log (camp_id, patient_id, phone, message, status, template_used, lang)
                           VALUES (%s,%s,%s,%s,%s,'camp_alert',%s)""",
                        (camp_id, pat["patient_id"], pat["phone"], msg, status, lang)
                    )

                total = result["sent"] + result["mock"]
                cur.execute("UPDATE camps SET sms_sent_count=%s, status='published' WHERE camp_id=%s",
                            (total, camp_id))
                conn.commit()
        finally:
            conn.close()

    return result


def get_camp_recipients_preview(camp_id: int) -> list:
    """Return masked phone list for recipient preview (step 2 of camp scheduler)."""
    if USE_SQLITE:
        conn = _get_sqlite_conn()
        try:
            rows = conn.execute(
                """SELECT p.patient_id, u.name, u.phone
                   FROM patients p JOIN users u ON p.user_id=u.user_id
                   JOIN camps c ON c.loc_id=p.loc_id
                   WHERE c.camp_id=? AND u.is_active=1 AND p.consent_given=1""",
                (camp_id,)
            ).fetchall()
            result = []
            for r in rows:
                r = dict(r)
                ph = r["phone"]
                r["masked_phone"] = ph[:3] + "****" + ph[-2:] if len(ph) >= 6 else "****"
                result.append(r)
            return result
        finally:
            conn.close()
    else:
        conn = _get_mysql_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT p.patient_id, u.name, u.phone
                       FROM patients p JOIN users u ON p.user_id=u.user_id
                       JOIN camps c ON c.loc_id=p.loc_id
                       WHERE c.camp_id=%s AND u.is_active=1 AND p.consent_given=1""",
                    (camp_id,)
                )
                rows = cur.fetchall()
                for r in rows:
                    ph = r["phone"]
                    r["masked_phone"] = ph[:3] + "****" + ph[-2:] if len(ph) >= 6 else "****"
                return rows
        finally:
            conn.close()
