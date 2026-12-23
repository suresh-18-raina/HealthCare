from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from vault.database.person_db import (
    init_person_db,
    add_person,
    get_all_persons,
    get_person_by_id,
    delete_person,
    get_person_stats,
)

persons_bp = Blueprint("persons_bp", __name__)

# Ensure SQLite table exists as soon as blueprint is loaded
init_person_db()


@persons_bp.route("/person-dashboard", methods=["GET"])
def person_dashboard():
    search = request.args.get("q", "").strip()
    persons = get_all_persons(search=search)
    stats = get_person_stats()
    return render_template(
        "person_dashboard.html",
        persons=persons,
        stats=stats,
        search=search,
    )


@persons_bp.route("/person-dashboard/create", methods=["POST"])
def create_single_person():
    full_name = request.form.get("full_name", "").strip()
    gender = request.form.get("gender", "").strip()
    phone_number = request.form.get("phone_number", "").strip()

    if not full_name or not gender or not phone_number:
        flash("Full Name, Gender, and Phone Number are required.", "danger")
        return redirect(url_for("persons_bp.person_dashboard"))

    age_raw = request.form.get("age", "").strip()
    age = int(age_raw) if age_raw.isdigit() else None

    has_insurance = request.form.get("has_insurance") == "yes"
    coverage_raw = request.form.get("insurance_coverage_amount", "").strip()
    try:
        coverage_amount = float(coverage_raw) if (has_insurance and coverage_raw) else None
    except ValueError:
        coverage_amount = None

    person_data = {
        "full_name": full_name,
        "gender": gender,
        "date_of_birth": request.form.get("date_of_birth") or None,
        "age": age,
        "blood_group": request.form.get("blood_group") or None,
        "phone_number": phone_number,
        "email": request.form.get("email", "").strip() or None,
        "address": request.form.get("address", "").strip() or None,
        "city": request.form.get("city", "").strip() or None,
        "state": request.form.get("state", "").strip() or None,
        "postal_code": request.form.get("postal_code", "").strip() or None,
        "has_insurance": has_insurance,
        "insurance_provider": request.form.get("insurance_provider", "").strip() if has_insurance else None,
        "insurance_policy_number": request.form.get("insurance_policy_number", "").strip() if has_insurance else None,
        "insurance_plan_type": request.form.get("insurance_plan_type") if has_insurance else None,
        "insurance_coverage_amount": coverage_amount,
        "insurance_valid_until": request.form.get("insurance_valid_until") if has_insurance else None,
        "emergency_contact_name": request.form.get("emergency_contact_name", "").strip() or None,
        "emergency_contact_phone": request.form.get("emergency_contact_phone", "").strip() or None,
        "department": request.form.get("department", "").strip() or None,
        "primary_diagnosis": request.form.get("primary_diagnosis", "").strip() or None,
    }

    uid = add_person(person_data)
    flash(f"Person record {uid} ({full_name}) saved to database.", "success")
    return redirect(url_for("persons_bp.person_dashboard"))


@persons_bp.route("/person-dashboard/<int:person_id>", methods=["GET"])
def view_single_person(person_id: int):
    person = get_person_by_id(person_id)
    if not person:
        flash("Person record not found.", "danger")
        return redirect(url_for("persons_bp.person_dashboard"))
    return render_template("person_detail.html", person=person)


@persons_bp.route("/person-dashboard/<int:person_id>/delete", methods=["POST"])
def delete_single_person(person_id: int):
    delete_person(person_id)
    flash("Person record deleted from database.", "warning")
    return redirect(url_for("persons_bp.person_dashboard"))


@persons_bp.route("/api/persons", methods=["GET"])
def api_persons():
    return jsonify(get_all_persons())