"""Create and verify a doctor account in a local development database only.

Run from the backend directory with its virtual environment active. Delete this
one-time helper after testing. It never writes credentials or JWTs to disk.
"""

import getpass
import ipaddress
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pwdlib import PasswordHash
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.exc import IntegrityError

from app.config import DB_HOST
from app.database import SessionLocal
from app.models import User


LOGIN_URL = "http://127.0.0.1:8000/auth/login"


def is_loopback_host(host: str) -> bool:
    normalized = host.strip().lower()
    if normalized == "localhost" or normalized.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def main() -> int:
    if not is_loopback_host(DB_HOST):
        print("Refusing to use a non-local database target.")
        return 2

    full_name = input("Doctor name: ").strip()
    email_input = input("Doctor email: ").strip().lower()
    phone = input("Doctor phone (10-15 digits): ").strip()
    password = getpass.getpass("Doctor password (hidden): ")
    confirmation = getpass.getpass("Confirm password (hidden): ")

    if len(full_name) < 2 or len(full_name) > 150:
        print("Doctor name must be between 2 and 150 characters.")
        return 2
    try:
        email = TypeAdapter(EmailStr).validate_python(email_input)
    except ValidationError:
        print("Enter a valid doctor email address.")
        return 2
    if len(email) > 150:
        print("Doctor email must be at most 150 characters.")
        return 2
    if not phone.isdigit() or not 10 <= len(phone) <= 15:
        print("Doctor phone must contain 10 to 15 digits.")
        return 2
    if not 8 <= len(password) <= 128:
        print("Password must be between 8 and 128 characters.")
        return 2
    if password != confirmation:
        print("Passwords did not match.")
        return 2

    db = SessionLocal()
    try:
        if db.query(User.id).filter(User.email == email).first():
            print("An account already uses that email; no account was changed.")
            return 3

        doctor = User(
            full_name=full_name,
            email=email,
            phone=phone,
            role="doctor",
            hashed_password=PasswordHash.recommended().hash(password),
            is_active=True,
        )
        db.add(doctor)
        try:
            db.commit()
            db.refresh(doctor)
        except IntegrityError:
            db.rollback()
            print("Account creation conflicted with an existing account; nothing was overwritten.")
            return 3

        doctor_id = doctor.id
        if doctor.role != "doctor" or not doctor.is_active:
            print("Account creation did not produce an active doctor account.")
            return 4
    finally:
        db.close()

    payload = json.dumps(
        {"email": email, "password": password, "role": "doctor"}
    ).encode("utf-8")
    request = Request(
        LOGIN_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    password = None
    confirmation = None

    try:
        with urlopen(request, timeout=15) as response:
            result = json.loads(response.read())
    except HTTPError as error:
        print(f"Account created, but login verification failed (HTTP {error.code}).")
        return 5
    except (URLError, TimeoutError, json.JSONDecodeError):
        print("Account created, but login verification could not reach the local API.")
        return 5

    user = result.get("user", {})
    verified = (
        response.status == 200
        and result.get("token_type") == "bearer"
        and user.get("id") == doctor_id
        and user.get("role") == "doctor"
        and user.get("is_active") is True
    )
    del result
    if not verified:
        print("Account created, but the login response did not verify the doctor role.")
        return 5

    print("Account creation: succeeded (active doctor role).")
    print("Login API verification: succeeded (doctor role).")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Cancelled.")
        raise SystemExit(130)
