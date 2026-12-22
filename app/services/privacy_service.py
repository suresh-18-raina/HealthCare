def mask_phone(phone: str | None) -> str:
    if not phone:
        return "—"
    digits = phone.strip()
    if len(digits) <= 4:
        return "****"
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"


def mask_policy_number(policy_no: str | None) -> str:
    if not policy_no:
        return "—"
    p = policy_no.strip()
    if len(p) <= 4:
        return "****"
    return f"{p[:2]}{'*' * (len(p) - 6)}{p[-4:]}" if len(p) > 6 else f"****{p[-4:]}"


def mask_email(email: str | None) -> str:
    if not email or "@" not in email:
        return "—"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        return f"**@{domain}"
    return f"{local[0]}{'*' * (len(local) - 2)}{local[-1]}@{domain}"