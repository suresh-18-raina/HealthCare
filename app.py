import csv
import io
import json
import os
import random
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from flask import (
    Blueprint,
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from werkzeug.security import generate_password_hash

from config import Config
from vault.analytics.engine import compute_aggregate_analytics, compute_bias_metrics
from vault.audit.logger import AuditLogger
from vault.auth.rbac import (
    ROLES,
    authenticate_user,
    has_permission,
    login_required,
    permission_required,
    seed_default_users,
)
from vault.aws.dynamo_client import DynamoDBManager
from vault.categorization.engine import categorize_visits, seed_default_rules
from vault.data.generator import AGE_GROUPS, COHORTS, DEPARTMENTS
from vault.database.local_repo import LocalRepository
from vault.quarantine.manager import QuarantineManager
from vault.security.protection import allowed_file, generate_csrf_token, safe_filename, safe_join, sanitize_text
from vault.validation.validator import validate_dataset

Config.ensure_dirs()

app = Flask(__name__)
app.config.from_object(Config)

repo = LocalRepository()
audit = AuditLogger(repo)
quarantine_mgr = QuarantineManager(repo)
dynamo_mgr = DynamoDBManager()

seed_default_users(repo)
seed_default_rules(repo)

GENDER_OPTIONS = ["Male", "Female", "Non-binary"]

PERSON_CSV_FIELDS = [
    "person_uid",
    "full_name",
    "gender",
    "date_of_birth",
    "age",
    "blood_group",
    "phone_number",
    "email",
    "address",
    "city",
    "state",
    "postal_code",
    "has_insurance",
    "insurance_provider",
    "insurance_policy_number",
    "insurance_plan_type",
    "insurance_coverage_amount",
    "insurance_valid_until",
    "emergency_contact_name",
    "emergency_contact_phone",
    "department",
    "primary_diagnosis",
    "record_source",
    "dataset_name",
    "created_at",
]

_FIRST_NAMES_MALE = [
    "Aarav", "Rohan", "Vikram", "Karan", "Siddharth",
    "Arjun", "Aditya", "Nikhil", "Rahul", "Pranav",
]
_FIRST_NAMES_FEMALE = [
    "Ananya", "Priya", "Sneha", "Kavya", "Divya",
    "Meera", "Neha", "Pooja", "Riya", "Shruti",
]
_LAST_NAMES = [
    "Sharma", "Reddy", "Nair", "Patel", "Verma",
    "Rao", "Iyer", "Gupta", "Mehta", "Kulkarni",
]
_BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
_CITIES_STATES = [
    ("Hyderabad", "Telangana", "500001"),
    ("Bengaluru", "Karnataka", "560001"),
    ("Chennai", "Tamil Nadu", "600001"),
    ("Mumbai", "Maharashtra", "400001"),
    ("Pune", "Maharashtra", "411001"),
    ("New Delhi", "Delhi", "110001"),
]
_INSURANCE_PROVIDERS = [
    "Star Health Insurance",
    "HDFC ERGO Health",
    "ICICI Lombard",
    "Care Health Insurance",
    "Niva Bupa",
    "Apollo Health Plan",
]
_PLAN_TYPES = ["Individual", "Family Floater", "Employer Group", "Government Scheme"]
_COVERAGE_AMOUNTS = [200000.0, 300000.0, 500000.0, 750000.0, 1000000.0]
_DIAGNOSES = [
    "Hypertension",
    "Type 2 Diabetes",
    "Migraine",
    "Asthma",
    "Routine Checkup",
    "Osteoarthritis",
    "Seasonal Allergy",
    "Anemia",
]


def _age_from_group(age_group_label: str, rng: random.Random) -> int:
    text = str(age_group_label).strip().lower()
    nums = [int(n) for n in re.findall(r"\d+", text)]
    if len(nums) >= 2:
        low, high = min(nums[0], nums[1]), max(nums[0], nums[1])
        return rng.randint(low, high)
    if len(nums) == 1:
        val = nums[0]
        if "+" in text or "over" in text or "above" in text:
            return rng.randint(val, min(val + 25, 95))
        if "<" in text or "under" in text or "below" in text:
            return rng.randint(1, max(1, val - 1))
        return val
    return rng.randint(18, 75)


def generate_synthetic_person_records(
    count: int,
    genders: list[str],
    age_groups: list[str],
    departments: list[str],
    cohorts: list[str],
    insurance_ratio: int = 80,
    min_visits: int = 1,
    max_visits: int = 18,
    days_back: int = 180,
    dataset_name: str = "SYNTHETIC",
    seed: int | None = None,
) -> tuple[list[dict], list[dict]]:
    rng = random.Random(seed) if seed is not None else random.Random()
    today = datetime.now().date()
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    person_records = []
    analytics_records = []
    seen_uids = set()

    for _ in range(count):
        gender = rng.choice(genders)
        if gender == "Male":
            first_name = rng.choice(_FIRST_NAMES_MALE)
        elif gender == "Female":
            first_name = rng.choice(_FIRST_NAMES_FEMALE)
        else:
            first_name = rng.choice(_FIRST_NAMES_MALE + _FIRST_NAMES_FEMALE)
        last_name = rng.choice(_LAST_NAMES)
        full_name = f"{first_name} {last_name}"

        age_group = rng.choice(age_groups)
        age = _age_from_group(age_group, rng)
        dob = (today - timedelta(days=age * 365 + rng.randint(0, 364))).isoformat()

        phone_number = f"+91-9000{rng.randint(100000, 999999)}"
        email = f"{first_name.lower()}.{last_name.lower()}.{rng.randint(100, 999)}@synthetic.local"
        address = f"{rng.randint(1, 240)} Synthetic Health Park, Sector {rng.randint(1, 20)}"
        city, state, postal_code = rng.choice(_CITIES_STATES)

        if rng.randint(1, 100) <= insurance_ratio:
            has_insurance = 1
            insurance_provider = rng.choice(_INSURANCE_PROVIDERS)
            insurance_policy_number = f"SYN-POL-{today.year}-{rng.randint(100000, 999999)}"
            insurance_plan_type = rng.choice(_PLAN_TYPES)
            insurance_coverage_amount = rng.choice(_COVERAGE_AMOUNTS)
            insurance_valid_until = (today + timedelta(days=rng.randint(30, 365))).isoformat()
        else:
            has_insurance = 0
            insurance_provider = None
            insurance_policy_number = None
            insurance_plan_type = None
            insurance_coverage_amount = None
            insurance_valid_until = None

        ec_first = rng.choice(_FIRST_NAMES_MALE + _FIRST_NAMES_FEMALE)
        emergency_contact_name = f"{ec_first} {last_name}"
        emergency_contact_phone = f"+91-9001{rng.randint(100000, 999999)}"

        department = rng.choice(departments)
        cohort = rng.choice(cohorts)
        diagnosis = rng.choice(_DIAGNOSES)

        person_uid = f"PAT-{today.year}-{uuid.uuid4().hex[:8].upper()}"
        while person_uid in seen_uids:
            person_uid = f"PAT-{today.year}-{uuid.uuid4().hex[:8].upper()}"
        seen_uids.add(person_uid)

        person_records.append({
            "person_uid": person_uid,
            "full_name": full_name,
            "gender": gender,
            "date_of_birth": dob,
            "age": age,
            "blood_group": rng.choice(_BLOOD_GROUPS),
            "phone_number": phone_number,
            "email": email,
            "address": address,
            "city": city,
            "state": state,
            "postal_code": postal_code,
            "has_insurance": has_insurance,
            "insurance_provider": insurance_provider,
            "insurance_policy_number": insurance_policy_number,
            "insurance_plan_type": insurance_plan_type,
            "insurance_coverage_amount": insurance_coverage_amount,
            "insurance_valid_until": insurance_valid_until,
            "emergency_contact_name": emergency_contact_name,
            "emergency_contact_phone": emergency_contact_phone,
            "department": department,
            "primary_diagnosis": diagnosis,
            "record_source": "SYNTHETIC",
            "dataset_name": dataset_name,
            "created_at": created_at,
        })

        syn_ts = (datetime.now(timezone.utc) - timedelta(days=rng.randint(0, days_back))).strftime("%Y-%m-%dT%H:%M:%SZ")
        analytics_records.append({
            "record_id": person_uid,
            "age_group": age_group,
            "department": department,
            "visit_count": rng.randint(min_visits, max_visits),
            "cohort": cohort,
            "synthetic_timestamp": syn_ts,
        })

    return person_records, analytics_records


def export_persons_to_csv(records: list[dict], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=PERSON_CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for r in records:
            row_copy = dict(r)
            row_copy["has_insurance"] = "Yes" if r.get("has_insurance") else "No"
            writer.writerow(row_copy)


@app.context_processor
def inject_globals():
    if "csrf_token" not in session:
        session["csrf_token"] = generate_csrf_token()
    return {
        "csrf_token": session["csrf_token"],
        "current_user": session.get("username"),
        "current_role": session.get("role"),
        "has_permission": lambda p: has_permission(session.get("role", ""), p),
        "storage_mode": repo.mode,
    }


@app.after_request
def apply_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", code=403, message="Access Denied: Your role lacks permission for this resource."), 403


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, message="Requested page not found."), 404


# ---------- Authentication ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = sanitize_text(request.form.get("username", ""), 80)
        password = request.form.get("password", "")
        user = authenticate_user(repo, username, password)
        if user:
            session.clear()
            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            session["csrf_token"] = generate_csrf_token()
            audit.log(username, "LOGIN_SUCCESS", "/login", "SUCCESS", f"Role: {user['role']}", request.remote_addr or "127.0.0.1")
            return redirect(url_for("persons_bp.person_dashboard"))
        audit.log(username or "unknown", "LOGIN_FAILED", "/login", "FAILED", "Invalid credentials", request.remote_addr or "127.0.0.1")
        flash("Invalid username or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    actor = session.get("username", "anonymous")
    audit.log(actor, "LOGOUT", "/logout", "SUCCESS", "Session terminated", request.remote_addr or "127.0.0.1")
    session.clear()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("login"))


# ---------- Default Entry & Main Dashboard ----------
@app.route("/")
@login_required
def index():
    return redirect(url_for("persons_bp.person_dashboard"))


@app.route("/dashboard")
@login_required
def dashboard():
    records = repo.read("records")
    quarantine_items = repo.read("quarantine")
    datasets = repo.read("datasets")
    settings = repo.get_settings()
    k = int(settings.get("privacy_k_threshold", Config.PRIVACY_K_THRESHOLD))
    analytics = compute_aggregate_analytics(records, k_threshold=k)
    cat = categorize_visits(records, repo.read("rules"))
    recent_logs = audit.query()[:8]

    stats = {
        "total_records": len(records) + len(quarantine_items),
        "valid_records": len(records),
        "invalid_records": sum(1 for q in quarantine_items if q.get("status") == "QUARANTINED"),
        "quarantined_records": len(quarantine_items),
        "datasets_count": len(datasets),
    }
    return render_template("dashboard.html", stats=stats, analytics=analytics, cat=cat, recent_logs=recent_logs)


# ---------- Single Person Database Dashboard ----------
persons_bp = Blueprint("persons_bp", __name__)


@persons_bp.route("/person-dashboard", methods=["GET"])
@login_required
def person_dashboard():
    search = sanitize_text(request.args.get("q", ""), 100)
    persons = repo.list_persons(search=search)
    stats = repo.person_stats()
    return render_template("person_dashboard.html", persons=persons, stats=stats, search=search)


@persons_bp.route("/person-dashboard/create", methods=["POST"])
@login_required
def create_single_person():
    full_name = sanitize_text(request.form.get("full_name", ""), 120)
    gender = sanitize_text(request.form.get("gender", ""), 30)
    phone_number = sanitize_text(request.form.get("phone_number", ""), 30)

    if not full_name or not gender or not phone_number:
        flash("Full Name, Gender, and Phone Number are required.", "danger")
        return redirect(url_for("persons_bp.person_dashboard"))

    age_raw = request.form.get("age", "").strip()
    age = int(age_raw) if age_raw.isdigit() else None

    has_insurance = 1 if request.form.get("has_insurance") == "yes" else 0
    coverage_raw = request.form.get("insurance_coverage_amount", "").strip()
    try:
        coverage_amount = float(coverage_raw) if (has_insurance and coverage_raw) else None
    except ValueError:
        coverage_amount = None

    person_uid = f"PAT-{datetime.now().year}-{uuid.uuid4().hex[:8].upper()}"
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    repo.add_person({
        "person_uid": person_uid,
        "full_name": full_name,
        "gender": gender,
        "date_of_birth": sanitize_text(request.form.get("date_of_birth", ""), 20) or None,
        "age": age,
        "blood_group": sanitize_text(request.form.get("blood_group", ""), 10) or None,
        "phone_number": phone_number,
        "email": sanitize_text(request.form.get("email", ""), 120) or None,
        "address": sanitize_text(request.form.get("address", ""), 250) or None,
        "city": sanitize_text(request.form.get("city", ""), 80) or None,
        "state": sanitize_text(request.form.get("state", ""), 80) or None,
        "postal_code": sanitize_text(request.form.get("postal_code", ""), 20) or None,
        "has_insurance": has_insurance,
        "insurance_provider": sanitize_text(request.form.get("insurance_provider", ""), 120) if has_insurance else None,
        "insurance_policy_number": sanitize_text(request.form.get("insurance_policy_number", ""), 80) if has_insurance else None,
        "insurance_plan_type": sanitize_text(request.form.get("insurance_plan_type", ""), 50) if has_insurance else None,
        "insurance_coverage_amount": coverage_amount,
        "insurance_valid_until": sanitize_text(request.form.get("insurance_valid_until", ""), 20) if has_insurance else None,
        "emergency_contact_name": sanitize_text(request.form.get("emergency_contact_name", ""), 120) or None,
        "emergency_contact_phone": sanitize_text(request.form.get("emergency_contact_phone", ""), 30) or None,
        "department": sanitize_text(request.form.get("department", ""), 80) or None,
        "primary_diagnosis": sanitize_text(request.form.get("primary_diagnosis", ""), 200) or None,
        "record_source": "MANUAL",
        "dataset_name": "MANUAL_ENTRY",
        "created_at": created_at,
    })

    audit.log(
        session["username"],
        "PERSON_CREATED",
        person_uid,
        "SUCCESS",
        f"Created person record for {full_name} (insured={bool(has_insurance)}) [{repo.mode}]",
        request.remote_addr or "127.0.0.1",
    )
    flash(f"Person record {person_uid} ({full_name}) saved to database ({repo.mode.upper()}).", "success")
    return redirect(url_for("persons_bp.person_dashboard"))


@persons_bp.route("/person-dashboard/<person_uid>", methods=["GET"])
@login_required
def view_single_person(person_uid):
    person = repo.get_person(person_uid)
    if not person:
        flash("Person record not found.", "danger")
        return redirect(url_for("persons_bp.person_dashboard"))

    audit.log(
        session["username"],
        "PERSON_VIEWED",
        person["person_uid"],
        "SUCCESS",
        f"Viewed person profile {person['person_uid']}",
        request.remote_addr or "127.0.0.1",
    )
    return render_template("person_detail.html", person=person)


@persons_bp.route("/person-dashboard/<person_uid>/delete", methods=["POST"])
@login_required
def delete_single_person(person_uid):
    deleted = repo.delete_person(person_uid)
    repo.delete_where("records", "record_id", person_uid)
    if deleted:
        audit.log(
            session["username"],
            "PERSON_DELETED",
            person_uid,
            "SUCCESS",
            f"Deleted person record {person_uid} [{repo.mode}]",
            request.remote_addr or "127.0.0.1",
        )
        flash(f"Person record {person_uid} deleted from database.", "warning")
    else:
        flash("Person record not found.", "danger")
    return redirect(url_for("persons_bp.person_dashboard"))


@persons_bp.route("/api/persons", methods=["GET"])
@login_required
def api_persons():
    return jsonify(repo.list_persons())


app.register_blueprint(persons_bp)


# ---------- Module 1: Synthetic Data Generator (Person Record Format -> DB + CSV) ----------
@app.route("/generator", methods=["GET", "POST"])
@permission_required("generate_data")
def data_generator():
    generated = []
    filename = None
    if request.method == "POST":
        try:
            count = int(request.form.get("count", 10))
            min_visits = int(request.form.get("min_visits", 1))
            max_visits = int(request.form.get("max_visits", 18))
            days_back = int(request.form.get("days_back", 180))
            insurance_ratio = int(request.form.get("insurance_ratio", 80))
        except ValueError:
            flash("Please enter valid numeric values.", "danger")
            return redirect(url_for("data_generator"))

        seed_raw = request.form.get("seed", "").strip()
        try:
            seed = int(seed_raw) if seed_raw != "" else None
        except ValueError:
            flash("Random seed must be an integer (or leave blank).", "warning")
            return redirect(url_for("data_generator"))

        selected_genders = request.form.getlist("genders")
        selected_ages = request.form.getlist("age_groups")
        selected_depts = request.form.getlist("departments")
        selected_cohorts = request.form.getlist("cohorts")

        if not selected_genders or not selected_ages or not selected_depts or not selected_cohorts:
            flash("Please select at least one gender, age group, department, and cohort.", "warning")
            return redirect(url_for("data_generator"))

        if not (1 <= count <= 5000):
            flash("Record count must be between 1 and 5000.", "warning")
            return redirect(url_for("data_generator"))

        if not (1 <= min_visits <= max_visits <= 100):
            flash("Visit range must be between 1 and 100, with min <= max.", "warning")
            return redirect(url_for("data_generator"))

        insurance_ratio = max(0, min(100, insurance_ratio))
        filename = f"synthetic_persons_{count}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        person_records, analytics_records = generate_synthetic_person_records(
            count=count,
            genders=selected_genders,
            age_groups=selected_ages,
            departments=selected_depts,
            cohorts=selected_cohorts,
            insurance_ratio=insurance_ratio,
            min_visits=min_visits,
            max_visits=max_visits,
            days_back=max(1, min(days_back, 1095)),
            dataset_name=filename,
            seed=seed,
        )

        # Save full person records and analytics summary directly to database
        repo.bulk_add_persons(person_records)
        repo.extend("records", analytics_records)

        # Export CSV copy for download
        export_persons_to_csv(person_records, Config.DATASET_DIR / filename)

        repo.append("datasets", {
            "filename": filename,
            "count": count,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "created_by": session["username"],
            "source": "generator",
            "format": "person_records",
        })
        audit.log(
            session["username"],
            "GENERATE_PERSON_DATASET",
            filename,
            "SUCCESS",
            f"Generated {count} person records into {repo.mode} DB | insured={insurance_ratio}%",
            request.remote_addr or "127.0.0.1",
        )
        flash(
            f"Generated {count} synthetic person records in database ({repo.mode.upper()}) and exported {filename}.",
            "success",
        )
        generated = person_records[:25]

    datasets = list(reversed(repo.read("datasets")))
    return render_template(
        "data_generator.html",
        generated=generated,
        filename=filename,
        datasets=datasets,
        genders=GENDER_OPTIONS,
        age_groups=AGE_GROUPS,
        departments=DEPARTMENTS,
        cohorts=COHORTS,
    )


@app.route("/download/dataset/<filename>")
@permission_required("view_individual_records")
def download_dataset(filename):
    path = safe_join(Config.DATASET_DIR, filename)
    if not path.exists():
        flash("Dataset file not found.", "warning")
        return redirect(url_for("data_generator"))
    audit.log(session["username"], "EXPORT_DATASET", filename, "SUCCESS", "Downloaded CSV dataset", request.remote_addr or "127.0.0.1")
    return send_file(path, as_attachment=True, download_name=safe_filename(filename))


# ---------- Module 2: CSV Upload & Validation ----------
@app.route("/upload", methods=["GET", "POST"])
@permission_required("upload_data")
def upload_csv():
    validation_result = None
    if request.method == "POST":
        f = request.files.get("file")
        if not f or f.filename == "":
            flash("Please select a CSV file to upload.", "warning")
            return redirect(url_for("upload_csv"))
        if not allowed_file(f.filename):
            audit.log(session["username"], "UPLOAD_REJECTED", f.filename, "DENIED", "Unsupported file extension", request.remote_addr or "127.0.0.1")
            flash("Only .csv files are permitted.", "danger")
            return redirect(url_for("upload_csv"))

        fname = safe_filename(f.filename)
        save_path = safe_join(Config.DATASET_DIR, fname)
        f.save(save_path)

        with save_path.open("r", encoding="utf-8-sig", errors="replace") as fh:
            reader = csv.DictReader(fh)
            rows = list(reader)

        validation_result = validate_dataset(rows)
        if validation_result["valid_records"]:
            repo.extend("records", validation_result["valid_records"])
        if validation_result["invalid_records"]:
            quarantine_mgr.quarantine_items(validation_result["invalid_records"], fname)

        repo.append("datasets", {
            "filename": fname,
            "count": validation_result["total"],
            "valid_count": validation_result["valid_count"],
            "invalid_count": validation_result["invalid_count"],
            "quality_score": validation_result.get("quality_score", 100.0),
            "quality_grade": validation_result.get("quality_grade", "Excellent"),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "created_by": session["username"],
            "source": "upload",
        })
        audit.log(
            session["username"],
            "UPLOAD_VALIDATE",
            fname,
            "SUCCESS",
            f"Valid: {validation_result['valid_count']}, Quarantined: {validation_result['invalid_count']}, Score: {validation_result.get('quality_score', 100.0)}%",
            request.remote_addr or "127.0.0.1",
        )
        session["last_validation"] = {
            "filename": fname,
            "total": validation_result["total"],
            "valid_count": validation_result["valid_count"],
            "invalid_count": validation_result["invalid_count"],
            "quality_score": validation_result.get("quality_score", 100.0),
            "quality_grade": validation_result.get("quality_grade", "Excellent"),
            "invalid_records": validation_result["invalid_records"][:50],
        }
        flash(
            f"Validated '{fname}': {validation_result['valid_count']} valid, {validation_result['invalid_count']} quarantined (Quality: {validation_result.get('quality_score', 100.0)}%).",
            "info",
        )
    return render_template("upload.html", result=validation_result)


@app.route("/validation")
@permission_required("validate_data")
def validation_view():
    last = session.get("last_validation")
    return render_template("validation.html", result=last)


# ---------- Module 3: Quarantine Management ----------
@app.route("/quarantine", methods=["GET", "POST"])
@permission_required("manage_quarantine")
def quarantine():
    if request.method == "POST":
        qid = sanitize_text(request.form.get("quarantine_id", ""), 40)
        updated = {
            "record_id": sanitize_text(request.form.get("record_id", ""), 40),
            "age_group": sanitize_text(request.form.get("age_group", ""), 20),
            "department": sanitize_text(request.form.get("department", ""), 40),
            "visit_count": sanitize_text(request.form.get("visit_count", ""), 10),
            "cohort": sanitize_text(request.form.get("cohort", ""), 30),
            "synthetic_timestamp": sanitize_text(request.form.get("synthetic_timestamp", ""), 30),
        }
        res = quarantine_mgr.revalidate_item(qid, updated, session["username"])
        if res["valid"]:
            audit.log(session["username"], "QUARANTINE_RESOLVED", qid, "SUCCESS", "Record corrected and moved to valid store", request.remote_addr or "127.0.0.1")
            flash(f"Record {qid} passed revalidation and was moved to valid storage.", "success")
        else:
            audit.log(session["username"], "QUARANTINE_REVALIDATE_FAIL", qid, "FAILED", "; ".join(res["errors"]), request.remote_addr or "127.0.0.1")
            flash(f"Revalidation failed: {'; '.join(res['errors'])}", "danger")
        return redirect(url_for("quarantine"))
    items = list(reversed(quarantine_mgr.list_items()))
    return render_template("quarantine.html", items=items)


# ---------- Module 4: Rule-Based Categorization ----------
@app.route("/categorization")
@permission_required("view_analytics")
def categorization():
    records = repo.read("records")
    rules = repo.read("rules")
    cat = categorize_visits(records, rules)
    return render_template("categorization.html", rules=rules, cat=cat)


# ---------- Module 5: Privacy-Safe Analytics & Bias Analysis ----------
@app.route("/analytics")
@permission_required("view_analytics")
def analytics():
    records = repo.read("records")
    k = int(repo.get_settings().get("privacy_k_threshold", Config.PRIVACY_K_THRESHOLD))
    data = compute_aggregate_analytics(records, k_threshold=k)
    bias = compute_bias_metrics(records)
    return render_template("analytics.html", analytics=data, bias=bias)


@app.route("/export/aggregate/<fmt>")
@permission_required("export_aggregate")
def export_aggregate(fmt):
    records = repo.read("records")
    k = int(repo.get_settings().get("privacy_k_threshold", Config.PRIVACY_K_THRESHOLD))
    data = compute_aggregate_analytics(records, k_threshold=k)
    audit.log(session["username"], "EXPORT_AGGREGATE", f"aggregate.{fmt}", "SUCCESS", f"k={k}", request.remote_addr or "127.0.0.1")

    if fmt == "json":
        return Response(
            json.dumps(data, indent=2),
            mimetype="application/json",
            headers={"Content-Disposition": "attachment; filename=aggregate_report.json"},
        )
    if fmt == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["dimension", "group", "count_or_status", "k_threshold"])
        for dim in ("departments", "cohorts", "age_groups"):
            for grp, info in data[dim]["groups"].items():
                writer.writerow([dim, grp, info["display"], k])
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=aggregate_report.csv"},
        )
    return jsonify({"error": "Invalid format"}), 400


# ---------- Module 6 & 9: Admin Users & Permissions ----------
@app.route("/users", methods=["GET", "POST"])
@permission_required("manage_users")
def users_view():
    if request.method == "POST":
        username = sanitize_text(request.form.get("username", ""), 50)
        full_name = sanitize_text(request.form.get("full_name", ""), 80)
        email = sanitize_text(request.form.get("email", ""), 100)
        role = sanitize_text(request.form.get("role", "Researcher"), 30)
        password = request.form.get("password", "")
        if role not in ROLES or not username or not password:
            flash("Valid username, password, and role are required.", "danger")
        else:
            all_users = repo.read("users")
            if any(u["username"] == username for u in all_users):
                flash("Username already exists.", "warning")
            else:
                new_user = {
                    "user_id": f"USR-{username.upper()[:8]}",
                    "username": username,
                    "full_name": full_name or username,
                    "email": email or f"{username}@vault.local",
                    "role": role,
                    "password_hash": generate_password_hash(password),
                    "active": True,
                }
                repo.append("users", new_user)
                audit.log(session["username"], "USER_CREATED", username, "SUCCESS", f"Role: {role}", request.remote_addr or "127.0.0.1")
                flash(f"User '{username}' created with role '{role}'.", "success")
        return redirect(url_for("users_view"))
    users = repo.read("users")
    return render_template("users.html", users=users, roles=list(ROLES.keys()))


@app.route("/permissions")
@permission_required("manage_permissions")
def permissions_view():
    return render_template("permissions.html", roles=ROLES)


# ---------- Module 8: Security & Audit Logs ----------
@app.route("/audit-logs")
@permission_required("view_audit_logs")
def audit_logs():
    q = sanitize_text(request.args.get("q", ""), 100)
    outcome = sanitize_text(request.args.get("outcome", ""), 20)
    logs = audit.query(search=q, outcome=outcome)
    integrity = audit.verify_integrity()
    return render_template("audit_logs.html", logs=logs, q=q, outcome=outcome, integrity=integrity)


# ---------- Module 10: Governance ----------
@app.route("/governance")
@login_required
def governance():
    return render_template("governance.html")


# ---------- Application Settings ----------
@app.route("/settings", methods=["GET", "POST"])
@permission_required("manage_settings")
def settings_view():
    if request.method == "POST":
        k = max(2, min(50, int(request.form.get("privacy_k_threshold", 5))))
        retention = max(30, min(3650, int(request.form.get("retention_days", 365))))
        repo.update_settings({
            "privacy_k_threshold": k,
            "retention_days": retention,
        })
        audit.log(session["username"], "SETTINGS_UPDATED", "system_settings", "SUCCESS", f"k={k}, retention_days={retention}", request.remote_addr or "127.0.0.1")
        flash("Vault privacy and retention settings updated.", "success")
        return redirect(url_for("settings_view"))
    settings = repo.get_settings()
    aws_health = repo.health_check() if repo.mode == "dynamodb" else dynamo_mgr.health_check()
    return render_template("settings.html", settings=settings, aws_health=aws_health)


# ---------- REST API endpoints ----------
@app.route("/api/analytics")
@permission_required("view_analytics")
def api_analytics():
    records = repo.read("records")
    k = int(repo.get_settings().get("privacy_k_threshold", Config.PRIVACY_K_THRESHOLD))
    return jsonify(compute_aggregate_analytics(records, k_threshold=k))


@app.route("/api/bias")
@permission_required("view_analytics")
def api_bias():
    records = repo.read("records")
    return jsonify(compute_bias_metrics(records))


@app.route("/api/audit/verify")
@permission_required("view_audit_logs")
def api_audit_verify():
    return jsonify(audit.verify_integrity())


@app.route("/api/health")
def api_health():
    return jsonify({"status": "ok", "storage_mode": repo.mode, "db": repo.health_check()})


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8080"))
    app.run(host=host, port=port, debug=False)