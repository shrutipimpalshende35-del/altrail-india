"""Salted password hashes and revocable, expiring local API sessions."""

from hashlib import scrypt, sha256
from hmac import compare_digest
import os
import re
import secrets
import sqlite3
import time

from database.db import connect
from .models import User

SESSION_SECONDS = 12 * 60 * 60


def password_minimum(*, administrative=False):
    production = os.environ.get("ALTRAIL_ENV", "").lower() == "production" or bool(os.environ.get("ALTRAIL_PUBLIC_ORIGIN"))
    floor = 12 if production or administrative else 6
    configured = int(os.environ.get("ALTRAIL_PASSWORD_MIN_LENGTH", str(floor)))
    if not 6 <= configured <= 128:
        raise ValueError("ALTRAIL_PASSWORD_MIN_LENGTH must be between 6 and 128.")
    return max(floor, configured)


class AuthenticationError(ValueError):
    pass


class DuplicateEmailError(ValueError):
    pass


def password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt if salt is not None else secrets.token_bytes(16)
    digest = scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024**2)
    return f"scrypt-v1${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, encoded_salt, digest = encoded.split("$", 2)
        salt = bytes.fromhex(encoded_salt)
        if scheme != "scrypt-v1" or len(salt) != 16 or len(bytes.fromhex(digest)) != 64:
            return False
    except ValueError:
        return False
    return compare_digest(password_hash(password, salt), encoded)


def register(path, name: str, email: str, password: str, *, role: str = "user") -> User:
    name, email = name.strip(), email.strip().casefold()
    if not 1 <= len(name) <= 100:
        raise ValueError("Enter a name with 1–100 characters.")
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Enter a valid email address.")
    minimum = password_minimum(administrative=role == "admin")
    if len(password) < minimum:
        raise ValueError(f"Password must contain at least {minimum} characters.")
    if len(password) > 128:
        raise ValueError("Password must contain no more than 128 characters.")
    encoded = password_hash(password)
    with connect(path, write=True) as connection:
        try:
            cursor = connection.execute(
                "INSERT INTO users(name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                (name, email, encoded, role),
            )
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise DuplicateEmailError("An account already uses that email address.") from error
            raise
        return User(cursor.lastrowid, name, email, role)


def token_hash(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def login(path, email: str, password: str) -> tuple[User, str, int]:
    with connect(path) as connection:
        row = connection.execute("SELECT * FROM users WHERE email=?", (email.strip().casefold(),)).fetchone()
    if row is None:
        password_hash(password, bytes(16))  # Avoid skipping the costly check for an unknown email.
        raise AuthenticationError("Invalid email or password.")
    if not verify_password(password, row["password_hash"]):
        raise AuthenticationError("Invalid email or password.")
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    expires_at = now + SESSION_SECONDS
    with connect(path, write=True) as connection:
        connection.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
        connection.execute(
            "INSERT INTO sessions VALUES (?, ?, ?)", (token_hash(token), row["id"], expires_at),
        )
    return User(row["id"], row["name"], row["email"], row["role"]), token, expires_at


def session_user(path, token: str) -> User:
    with connect(path) as connection:
        row = connection.execute(
            """SELECT u.id, u.name, u.email, u.role FROM sessions s JOIN users u ON u.id=s.user_id
               WHERE s.token_hash=? AND s.expires_at>?""", (token_hash(token), int(time.time())),
        ).fetchone()
    if not row:
        raise AuthenticationError("Authentication required.")
    return User(**dict(row))


def logout(path, token: str) -> None:
    with connect(path, write=True) as connection:
        connection.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash(token),))
