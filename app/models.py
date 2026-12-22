from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class PersonRecord(db.Model):
    """Detailed Person / Patient Record with Insurance Policy & Governance Metadata."""
    __tablename__ = "person_records"

    id = db.Column(db.Integer, primary_key=True)
    record_uid = db.Column(db.String(32), unique=True, nullable=False, index=True)  # e.g., MV-2026-0001
    record_type = db.Column(db.String(20), nullable=False, default="SYNTHETIC")  # SYNTHETIC | GOVERNED_REAL
    data_classification = db.Column(db.String(20), nullable=False, default="Confidential")

    # 1. Personal Identity
    full_name = db.Column(db.String(150), nullable=False)
    gender = db.Column(db.String(30), nullable=False)  # Male, Female, Non-binary, Prefer not to say
    date_of_birth = db.Column(db.Date, nullable=True)
    age = db.Column(db.Integer, nullable=True)
    blood_group = db.Column(db.String(10), nullable=True)

    # 2. Contact Information
    phone_number = db.Column(db.String(25), nullable=False)
    alternate_phone = db.Column(db.String(25), nullable=True)
    email = db.Column(db.String(150), nullable=True)
    address_line = db.Column(db.String(255), nullable=True)
    city = db.Column(db.String(100), nullable=True)
    state = db.Column(db.String(100), nullable=True)
    postal_code = db.Column(db.String(20), nullable=True)

    # 3. Insurance Policy Details
    has_insurance = db.Column(db.Boolean, default=False, nullable=False)
    insurance_provider = db.Column(db.String(150), nullable=True)
    insurance_policy_number = db.Column(db.String(100), nullable=True)
    insurance_plan_type = db.Column(db.String(50), nullable=True)  # Individual, Family, Employer, Govt
    insurance_coverage_amount = db.Column(db.Float, nullable=True)
    insurance_valid_from = db.Column(db.Date, nullable=True)
    insurance_valid_until = db.Column(db.Date, nullable=True)
    insurance_holder_name = db.Column(db.String(150), nullable=True)

    # 4. Emergency & Clinical Metadata
    emergency_contact_name = db.Column(db.String(150), nullable=True)
    emergency_contact_phone = db.Column(db.String(25), nullable=True)
    department = db.Column(db.String(100), nullable=True)
    primary_diagnosis = db.Column(db.String(255), nullable=True)
    consent_status = db.Column(db.String(30), default="Granted")  # Granted, Pending, Revoked

    # Audit Timestamps
    created_by = db.Column(db.String(100), default="System Admin")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "record_uid": self.record_uid,
            "full_name": self.full_name,
            "gender": self.gender,
            "phone_number": self.phone_number,
            "email": self.email,
            "has_insurance": self.has_insurance,
            "insurance_provider": self.insurance_provider,
            "insurance_policy_number": self.insurance_policy_number,
            "data_classification": self.data_classification,
            "record_type": self.record_type,
        }


class AuditLog(db.Model):
    """Hash-chained, tamper-evident audit log."""
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    actor = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(60), default="Administrator")
    action = db.Column(db.String(100), nullable=False)
    resource_type = db.Column(db.String(60), nullable=False)
    resource_id = db.Column(db.String(60), nullable=True)
    status = db.Column(db.String(30), default="SUCCESS")
    details = db.Column(db.Text, nullable=True)
    ip_address = db.Column(db.String(50), nullable=True)
    prev_hash = db.Column(db.String(64), nullable=False)
    entry_hash = db.Column(db.String(64), nullable=False)