import base64
import hashlib
import hmac
import json
import os
import time
from typing import Optional
from cryptography.fernet import Fernet
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import AuditLog, User

settings = get_settings()
_fernet = Fernet(settings.encryption_key.encode("utf-8"))

VALID_ROLES = ("AGENT", "L1_MGR", "L2_MGR", "EXEC")


def encrypt_phone(raw_phone: str) -> str:
    return _fernet.encrypt(raw_phone.strip().encode("utf-8")).decode("utf-8")


def decrypt_phone(token: str) -> str:
    return _fernet.decrypt(token.encode("utf-8")).decode("utf-8")


def mask_phone_for_role(phone_encrypted: str, role: str) -> str:
    """Apply least-privilege PII masking based on the viewer's RBAC role."""
    try:
        raw = decrypt_phone(phone_encrypted)
    except Exception:
        return "••••••••••"

    digits = "".join(ch for ch in raw if ch.isdigit())
    last4 = digits[-4:] if len(digits) >= 4 else "XXXX"
    prefix = digits[:-8] if len(digits) > 8 else ""
    cc = f"+{prefix} " if prefix else ""

    if role == "EXEC":
        return "+91 •••••••••• (Masked)"
    if role == "L2_MGR":
        return f"{cc}••••••{last4}"
    if role == "L1_MGR":
        first2 = digits[-10:-8] if len(digits) >= 10 else "9X"
        return f"{cc}{first2}••••{last4}"
    # AGENT assigned to the case gets operational callback mask with first 2 & last 4 visible
    first2 = digits[-10:-8] if len(digits) >= 10 else "9X"
    return f"{cc}{first2}••••{last4}"


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = os.urandom(16)
    iterations = 100_000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"


def verify_password(password: str, password_hash: Optional[str]) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    if not password_hash or "$" not in password_hash:
        return False
    try:
        algo, iters_str, salt_hex, hash_hex = password_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iters_str),
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def create_access_token(
    user_id: str,
    role: str,
    expires_minutes: Optional[int] = None,
) -> str:
    """Create an HMAC-SHA256 signed JWT access token."""
    now = int(time.time())
    exp_minutes = expires_minutes if expires_minutes is not None else settings.jwt_expire_minutes
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload = _b64url_encode(
        json.dumps(
            {"sub": user_id, "role": role, "iat": now, "exp": now + exp_minutes * 60},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}"
    secret = os.getenv("RECOVERIQ_JWT_SECRET", settings.jwt_secret).encode("utf-8")
    sig = _b64url_encode(hmac.new(secret, signing_input.encode("ascii"), hashlib.sha256).digest())
    return f"{signing_input}.{sig}"


def decode_access_token(token: str) -> dict:
    """Validate an HMAC-SHA256 JWT and return its decoded payload."""
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token format")
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}"
    secret = os.getenv("RECOVERIQ_JWT_SECRET", settings.jwt_secret).encode("utf-8")
    expected_sig = _b64url_encode(hmac.new(secret, signing_input.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig_b64, expected_sig):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token signature")
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")
    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(time.time()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    if not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")
    return payload


def get_current_user(
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_role: Optional[str] = Header(default=None, alias="X-User-Role"),
    db: Session = Depends(get_db),
) -> User:
    """Resolve active user from Bearer JWT first, falling back to demo headers if DEMO_MODE is enabled."""
    if authorization:
        if not authorization.startswith("Bearer "):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Authorization header")
        token = authorization[len("Bearer "):].strip()
        payload = decode_access_token(token)
        user = db.query(User).filter(User.id == payload["sub"], User.active.is_(True)).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
        return user

    demo_mode = os.getenv("DEMO_MODE", "true").lower() in ("1", "true", "yes")
    if not demo_mode:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    if x_user_id:
        user = db.query(User).filter(User.id == x_user_id, User.active.is_(True)).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid X-User-Id")
        return user

    if x_user_role:
        role = x_user_role.upper()
        if role not in VALID_ROLES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid X-User-Role")
        user = db.query(User).filter(User.role == role, User.active.is_(True)).first()
        if user:
            return user

    # Fallback to default seeded Executive user for quick exploratory calls
    user = db.query(User).filter(User.role == "EXEC", User.active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No active users seeded")
    return user


def require_roles(*allowed_roles: str):
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' lacks permission. Required: {list(allowed_roles)}",
            )
        return current_user

    return _checker


def compute_audit_row_hash(
    *,
    prev_hash: str,
    case_id: Optional[str],
    actor_id: Optional[str],
    actor_role: str,
    action: str,
    old_state: Optional[dict],
    new_state: Optional[dict],
) -> str:
    payload = json.dumps(
        {
            "prev_hash": prev_hash,
            "case_id": case_id,
            "actor_id": actor_id,
            "actor_role": actor_role,
            "action": action,
            "old_state": old_state,
            "new_state": new_state,
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def write_audit_log(
    db: Session,
    *,
    actor: Optional[User],
    actor_role: str,
    action: str,
    case_id: Optional[str] = None,
    old_state: Optional[dict] = None,
    new_state: Optional[dict] = None,
) -> AuditLog:
    last_entry = (
        db.query(AuditLog)
        .order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
        .first()
    )
    prev_hash = last_entry.row_hash if last_entry and last_entry.row_hash else "GENESIS"
    actor_id = actor.id if actor else None
    row_hash = compute_audit_row_hash(
        prev_hash=prev_hash,
        case_id=case_id,
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        old_state=old_state,
        new_state=new_state,
    )
    entry = AuditLog(
        case_id=case_id,
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        old_state=old_state,
        new_state=new_state,
        prev_hash=prev_hash,
        row_hash=row_hash,
    )
    db.add(entry)
    db.flush()
    return entry
