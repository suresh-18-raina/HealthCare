import uuid
from datetime import datetime
from flask import render_template, request, redirect, url_for, flash, session
from app.models import db, PersonRecord
from app.services.person_generator import generate_synthetic_persons
from app.services.audit_service import log_event
from app.services.privacy_service import mask_phone, mask_policy_number, mask_email
from . import persons_bp


def _parse_date(date_str: str | None):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


@persons_bp.route("/")
def list_persons():
    query = request.args.get("q", "").strip()
    insurance_filter = request.args.get("insurance", "all")
    reveal_pii = request.args.get("reveal") == "1"

    records_q = PersonRecord.query
    if query:
        like = f"%{query}%"
        records_q = records_q.filter(
            db.or_(
                PersonRecord.full_name.ilike(like),
                PersonRecord.record_uid.ilike(like),
                PersonRecord.phone_number.ilike(like),
                PersonRecord.insurance_provider.ilike(like),
                PersonRecord.insurance_policy_number.ilike(like),
            )
        )
    if insurance_filter == "yes":
        records_q = records_q.filter(PersonRecord.has_insurance.is_(True))
    elif insurance_filter == "no":
        records_q = records_q.filter(PersonRecord.has_insurance.is_(False))

    records = records_q.order_by(PersonRecord.created_at.desc()).all()

    return render_template(
        "persons/list.html",
        records=records,
        query=query,
        insurance_filter=insurance_filter,
        reveal_pii=reveal_pii,
        mask_phone=mask_phone,
        mask_policy_number=mask_policy_number,
        mask_email=mask_email,
    )


@persons_bp.route("/create", methods=["GET", "POST"])
def create_person():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone_number = request.form.get("phone_number", "").strip()
        gender = request.form.get("gender", "").strip()

        if not full_name or not phone_number or not gender:
            flash("Full Name, Phone Number, and Gender are required fields.", "danger")
            return redirect(url_for("persons.create_person"))

        has_insurance = request.form.get("has_insurance") == "yes"
        record_uid = f"MV-{datetime.utcnow().year}-{str(uuid.uuid4())[:6].upper()}"

        age_raw = request.form.get("age", "").strip()
        coverage_raw = request.form.get("insurance_coverage_amount", "").strip()

        record = PersonRecord(
            record_uid=record_uid,
            record_type=request.form.get("record_type", "SYNTHETIC"),
            data_classification=request.form.get("data_classification", "Confidential"),
            full_name=full_name,
            gender=gender,
            date_of_birth=_parse_date(request.form.get("date_of_birth")),
            age=int(age_raw) if age_raw.isdigit() else None,
            blood_group=request.form.get("blood_group") or None,
            phone_number=phone_number,
            alternate_phone=request.form.get("alternate_phone") or None,
            email=request.form.get("email") or None,
            address_line=request.form.get("address_line") or None,
            city=request.form.get("city") or None,
            state=request.form.get("state") or None,
            postal_code=request.form.get("postal_code") or None,
            has_insurance=has_insurance,
            insurance_provider=request.form.get("insurance_provider") if has_insurance else None,
            insurance_policy_number=request.form.get("insurance_policy_number") if has_insurance else None,
            insurance_plan_type=request.form.get("insurance_plan_type") if has_insurance else None,
            insurance_coverage_amount=float(coverage_raw) if (has_insurance and coverage_raw) else None,
            insurance_valid_from=_parse_date(request.form.get("insurance_valid_from")) if has_insurance else None,
            insurance_valid_until=_parse_date(request.form.get("insurance_valid_until")) if has_insurance else None,
            insurance_holder_name=request.form.get("insurance_holder_name") if has_insurance else None,
            emergency_contact_name=request.form.get("emergency_contact_name") or None,
            emergency_contact_phone=request.form.get("emergency_contact_phone") or None,
            department=request.form.get("department") or None,
            primary_diagnosis=request.form.get("primary_diagnosis") or None,
            consent_status=request.form.get("consent_status", "Granted"),
            created_by=session.get("username", "System Admin"),
        )

        db.session.add(record)
        db.session.commit()

        log_event(
            actor=session.get("username", "System Admin"),
            action="PERSON_RECORD_CREATED",
            resource_type="PersonRecord",
            resource_id=record.record_uid,
            details=f"Created record for {record.full_name} (Insurance: {'Yes' if has_insurance else 'No'})",
        )

        flash(f"Person record {record.record_uid} created successfully.", "success")
        return redirect(url_for("persons.list_persons"))

    return render_template("persons/create.html")


@persons_bp.route("/<int:record_id>/delete", methods=["POST"])
def delete_person(record_id: int):
    record = PersonRecord.query.get_or_404(record_id)
    uid = record.record_uid
    db.session.delete(record)
    db.session.commit()

    log_event(
        actor=session.get("username", "System Admin"),
        action="PERSON_RECORD_DELETED",
        resource_type="PersonRecord",
        resource_id=uid,
        details=f"Deleted person record {uid}",
    )
    flash(f"Record {uid} removed and logged in Audit Trail.", "warning")
    return redirect(url_for("persons.list_persons"))

@persons_bp.route("/generate", methods=["POST"])
def generate_persons():
    count_raw = request.form.get("count", "5").strip()
    seed_raw = request.form.get("seed", "").strip()

    try:
        count = max(1, min(int(count_raw), 200))
    except ValueError:
        count = 5

    seed = int(seed_raw) if seed_raw.isdigit() else None
    actor = session.get("username", "System Admin")

    created = generate_synthetic_persons(count=count, seed=seed, created_by=actor)

    log_event(
        actor=actor,
        action="SYNTHETIC_PERSONS_GENERATED",
        resource_type="PersonRecord",
        resource_id=f"BATCH-{len(created)}",
        details=f"Generated {len(created)} synthetic person records with name, phone, gender, and insurance policy terms.",
    )

    flash(f"Generated {len(created)} synthetic person records (including name, phone, and insurance details).", "success")
    return redirect(url_for("persons.list_persons"))