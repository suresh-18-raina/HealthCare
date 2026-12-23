import os
import sqlite3
import uuid
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB_PATH = os.path.join(BASE_DIR, "storage", "patients.db")


def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_person_db():
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS persons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                person_uid TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                gender TEXT NOT NULL,
                date_of_birth TEXT,
                age INTEGER,
                blood_group TEXT,
                phone_number TEXT NOT NULL,
                email TEXT,
                address TEXT,
                city TEXT,
                state TEXT,
                postal_code TEXT,
                has_insurance INTEGER NOT NULL DEFAULT 0,
                insurance_provider TEXT,
                insurance_policy_number TEXT,
                insurance_plan_type TEXT,
                insurance_coverage_amount REAL,
                insurance_valid_until TEXT,
                emergency_contact_name TEXT,
                emergency_contact_phone TEXT,
                department TEXT,
                primary_diagnosis TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def add_person(data: dict) -> str:
    person_uid = f"PAT-{datetime.now().year}-{uuid.uuid4().hex[:6].upper()}"
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO persons (
                person_uid, full_name, gender, date_of_birth, age, blood_group,
                phone_number, email, address, city, state, postal_code,
                has_insurance, insurance_provider, insurance_policy_number,
                insurance_plan_type, insurance_coverage_amount, insurance_valid_until,
                emergency_contact_name, emergency_contact_phone,
                department, primary_diagnosis, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                person_uid,
                data.get("full_name"),
                data.get("gender"),
                data.get("date_of_birth"),
                data.get("age"),
                data.get("blood_group"),
                data.get("phone_number"),
                data.get("email"),
                data.get("address"),
                data.get("city"),
                data.get("state"),
                data.get("postal_code"),
                1 if data.get("has_insurance") else 0,
                data.get("insurance_provider"),
                data.get("insurance_policy_number"),
                data.get("insurance_plan_type"),
                data.get("insurance_coverage_amount"),
                data.get("insurance_valid_until"),
                data.get("emergency_contact_name"),
                data.get("emergency_contact_phone"),
                data.get("department"),
                data.get("primary_diagnosis"),
                created_at,
            ),
        )
        conn.commit()
        return person_uid
    finally:
        conn.close()


def get_all_persons(search: str = "") -> list[dict]:
    conn = get_connection()
    try:
        if search:
            like = f"%{search}%"
            rows = conn.execute(
                """
                SELECT * FROM persons
                WHERE person_uid LIKE ?
                   OR full_name LIKE ?
                   OR phone_number LIKE ?
                   OR insurance_provider LIKE ?
                   OR insurance_policy_number LIKE ?
                   OR city LIKE ?
                ORDER BY id DESC
                """,
                (like, like, like, like, like, like),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM persons ORDER BY id DESC").fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_person_by_id(person_id: int) -> dict | None:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM persons WHERE id = ?", (person_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def delete_person(person_id: int) -> None:
    conn = get_connection()
    try:
        conn.execute("DELETE FROM persons WHERE id = ?", (person_id,))
        conn.commit()
    finally:
        conn.close()


def get_person_stats() -> dict:
    conn = get_connection()
    try:
        total = conn.execute("SELECT COUNT(*) FROM persons").fetchone()[0]
        insured = conn.execute("SELECT COUNT(*) FROM persons WHERE has_insurance = 1").fetchone()[0]
        return {
            "total": total,
            "insured": insured,
            "uninsured": total - insured,
        }
    finally:
        conn.close()