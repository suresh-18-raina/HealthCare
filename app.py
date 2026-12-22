import csv
import io
import json
import os
from app.models import db
from app.blueprints.persons import persons_bp
from app.blueprints.audit import audit_bp
from datetime import datetime, timezone
from pathlib import Path
from flask import (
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
from vault.data.generator import (
    AGE_GROUPS,
    COHORTS,
    DEPARTMENTS,
    export_records_to_csv,
    generate_synthetic_records,
)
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


@app.context_processor
def inject_globals():
    if "csrf_token" not in session:
        session["csrf_token"] = generate_csrf_token()
    return {
        "csrf_token": session["csrf_token"],
        "current_user": session.get("username"),
        "current_role": session.get("role"),
        "has_permission": lambda p: has_permission(session.get("role", ""), p),
        "storage_mode": Config.STORAGE_MODE,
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
            return redirect(url_for("dashboard"))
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


# ---------- Main Dashboard ----------
@app.route("/")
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


# ---------- Module 1: Synthetic Data Generator (Custom Selection) ----------
@app.route("/generator", methods=["GET", "POST"])
@permission_required("generate_data")
def data_generator():
    generated = []
    filename = None
    if request.method == "POST":
        try:
            count = int(request.form.get("count", 50))
            min_visits = int(request.form.get("min_visits", 1))
            max_visits = int(request.form.get("max_visits", 18))
            days_back = int(request.form.get("days_back", 180))
        except ValueError:
            flash("Please enter valid numeric values.", "danger")
            return redirect(url_for("data_generator"))

        selected_ages = request.form.getlist("age_groups")
        selected_depts = request.form.getlist("departments")
        selected_cohorts = request.form.getlist("cohorts")

        if not selected_ages or not selected_depts or not selected_cohorts:
            flash("Please select at least one age group, department, and cohort.", "warning")
            return redirect(url_for("data_generator"))

        if not (1 <= count <= 5000):
            flash("Record count must be between 1 and 5000.", "warning")
            return redirect(url_for("data_generator"))

        if not (1 <= min_visits <= max_visits <= 100):
            flash("Visit range must be between 1 and 100, with min <= max.", "warning")
            return redirect(url_for("data_generator"))

        records = generate_synthetic_records(
            count=count,
            age_groups=selected_ages,
            departments=selected_depts,
            cohorts=selected_cohorts,
            min_visits=min_visits,
            max_visits=max_visits,
            days_back=max(1, min(days_back, 1095)),
        )
        repo.extend("records", records)
        filename = f"synthetic_{count}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        export_records_to_csv(records, Config.DATASET_DIR / filename)
        repo.append("datasets", {
            "filename": filename,
            "count": count,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "created_by": session["username"],
            "source": "generator",
        })
        audit.log(
            session["username"],
            "GENERATE_DATA",
            filename,
            "SUCCESS",
            f"Generated {count} custom records | depts={selected_depts} | cohorts={selected_cohorts}",
            request.remote_addr or "127.0.0.1",
        )
        flash(f"Successfully generated {count} synthetic records and saved to {filename}.", "success")
        generated = records[:15]

    datasets = list(reversed(repo.read("datasets")))
    return render_template(
        "data_generator.html",
        generated=generated,
        filename=filename,
        datasets=datasets,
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
    aws_health = dynamo_mgr.health_check()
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
    return jsonify({"status": "ok", "storage_mode": Config.STORAGE_MODE})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", os.urandom(32))
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///medvault.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)
app.register_blueprint(persons_bp)
app.register_blueprint(audit_bp)

with app.app_context():
    db.create_all()