import random
import uuid
from datetime import datetime, timedelta
from app.models import db, PersonRecord

FIRST_NAMES_MALE = [
    "Aarav", "Rohan", "Vikram", "Karan", "Siddharth", "Arjun", "Aditya", "Nikhil", "Rahul", "Pranav"
]
FIRST_NAMES_FEMALE = [
    "Ananya", "Priya", "Sneha", "Kavya", "Divya", "Meera", "Neha", "Pooja", "Riya", "Shruti"
]
LAST_NAMES = [
    "Sharma", "Reddy", "Nair", "Patel", "Verma", "Rao", "Iyer", "Gupta", "Mehta", "Kulkarni"
]
CITIES_STATES = [
    ("Hyderabad", "Telangana", "500001"),
    ("Bengaluru", "Karnataka", "560001"),
    ("Chennai", "Tamil Nadu", "600001"),
    ("Mumbai", "Maharashtra", "400001"),
    ("Pune", "Maharashtra", "411001"),
    ("New Delhi", "Delhi", "110001"),
]
DEPARTMENTS = ["Cardiology", "General Medicine", "Orthopedics", "Neurology", "Pediatrics", "Dermatology"]
DIAGNOSES = [
    "Hypertension", "Type 2 Diabetes", "Migraine", "Asthma", "Routine Checkup", "Osteoarthritis"
]
BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

INSURANCE_PROVIDERS = [
    "Star Health Insurance",
    "HDFC ERGO Health",
    "ICICI Lombard",
    "Care Health Insurance",
    "Niva Bupa",
    "Apollo Munich",
]
PLAN_TYPES = ["Individual", "Family Floater", "Employer Group", "Government Scheme"]
COVERAGE_AMOUNTS = [200000.0, 300000.0, 500000.0, 750000.0, 1000000.0]


def generate_synthetic_persons(count: int = 10, seed: int | None = None, created_by: str = "System Admin"):
    """Generate synthetic PersonRecord rows including Name, Phone, Gender, and Insurance terms."""
    rng = random.Random(seed) if seed is not None else random.Random()
    created = []
    today = datetime.utcnow().date()

    for _ in range(count):
        gender = rng.choice(["Male", "Female", "Non-binary"])
        if gender == "Male":
            first_name = rng.choice(FIRST_NAMES_MALE)
        elif gender == "Female":
            first_name = rng.choice(FIRST_NAMES_FEMALE)
        else:
            first_name = rng.choice(FIRST_NAMES_MALE + FIRST_NAMES_FEMALE)

        last_name = rng.choice(LAST_NAMES)
        full_name = f"{first_name} {last_name}"

        age = rng.randint(18, 78)
        dob = today - timedelta(days=age * 365 + rng.randint(0, 364))

        # Clearly synthetic phone number (non-routable placeholder pattern)
        phone_number = f"+91-9000{rng.randint(100000, 999999)}"
        email = f"{first_name.lower()}.{last_name.lower()}.{rng.randint(10, 99)}@synthetic.medvault.local"
        city, state, postal_code = rng.choice(CITIES_STATES)

        # Insurance policy terms (~80% insured, ~20% uninsured)
        has_insurance = rng.random() < 0.8
        if has_insurance:
            provider = rng.choice(INSURANCE_PROVIDERS)
            policy_no = f"SYN-POL-{today.year}-{rng.randint(100000, 999999)}"
            plan_type = rng.choice(PLAN_TYPES)
            coverage = rng.choice(COVERAGE_AMOUNTS)
            valid_from = today - timedelta(days=rng.randint(30, 300))
            valid_until = valid_from + timedelta(days=365)
            holder_name = full_name
        else:
            provider = None
            policy_no = None
            plan_type = None
            coverage = None
            valid_from = None
            valid_until = None
            holder_name = None

        record_uid = f"MV-{today.year}-{str(uuid.uuid4())[:6].upper()}"

        record = PersonRecord(
            record_uid=record_uid,
            record_type="SYNTHETIC",
            data_classification="Internal",
            full_name=full_name,
            gender=gender,
            date_of_birth=dob,
            age=age,
            blood_group=rng.choice(BLOOD_GROUPS),
            phone_number=phone_number,
            email=email,
            city=city,
            state=state,
            postal_code=postal_code,
            has_insurance=has_insurance,
            insurance_provider=provider,
            insurance_policy_number=policy_no,
            insurance_plan_type=plan_type,
            insurance_coverage_amount=coverage,
            insurance_valid_from=valid_from,
            insurance_valid_until=valid_until,
            insurance_holder_name=holder_name,
            department=rng.choice(DEPARTMENTS),
            primary_diagnosis=rng.choice(DIAGNOSES),
            consent_status="Granted",
            created_by=created_by,
        )
        db.session.add(record)
        created.append(record)

    db.session.commit()
    return created