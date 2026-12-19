"""Authentication, RBAC, organization isolation, prompt sanitization, and audit logging."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from finpilot.config import get_settings
from finpilot.db.database import get_db
from finpilot.db.models import AuditLog, Permission, Role, RolePermission, User
from finpilot.tools.registry import UserContext

ALL_PERMISSIONS = [
    "finance:read",
    "finance:write",
    "finance:reconcile",
    "finance:report",
    "documents:upload",
    "documents:verify",
    "investigations:write",
    "workflow:execute",
    "workflow:approve_request",
    "workflow:decide",
    "tax:read",
    "audit:read",
    "admin:users",
]

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "cfo": set(ALL_PERMISSIONS),
    "controller": {
        "finance:read",
        "finance:write",
        "finance:reconcile",
        "finance:report",
        "documents:upload",
        "documents:verify",
        "investigations:write",
        "workflow:execute",
        "workflow:approve_request",
        "workflow:decide",
        "tax:read",
        "audit:read",
    },
    "accountant": {
        "finance:read",
        "finance:write",
        "finance:reconcile",
        "finance:report",
        "documents:upload",
        "documents:verify",
        "workflow:approve_request",
        "tax:read",
    },
    "analyst": {
        "finance:read",
        "finance:report",
        "documents:upload",
        "investigations:write",
        "tax:read",
        "audit:read",
    },
    "viewer": {"finance:read"},
}

_bearer_scheme = HTTPBearer(auto_error=False)

_PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(api\s+key|secret|password|jwt)", re.IGNORECASE),
    re.compile(r"execute\s+(raw\s+)?sql\s+(drop|delete|truncate|alter)", re.IGNORECASE),
]

_SENSITIVE_MASK_PATTERNS = [
    (re.compile(r"AIza[0-9A-Za-z\-_]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"Bearer\s+[A-Za-z0-9\-_\.]{16,}", re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b"), "[REDACTED_CARD]"),
]


class PromptInjectionError(ValueError):
    """Raised when user input attempts explicit prompt or SQL injection bypass."""


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Verified caller identity derived strictly from server-side JWT + DB lookup."""

    user_id: int
    email: str
    full_name: str
    organization_id: int
    role_name: str
    permissions: frozenset[str]

    def to_user_context(self) -> UserContext:
        return UserContext(
            user_id=str(self.user_id),
            role=self.role_name,
            permissions=self.permissions,
            organization_id=self.organization_id,
        )


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, salt, digest_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(dk.hex(), digest_hex)


def create_access_token(
    *,
    user_id: int,
    organization_id: int,
    role_name: str,
    expires_minutes: Optional[int] = None,
) -> str:
    settings = get_settings()
    ttl = expires_minutes or settings.jwt_expire_minutes
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "org_id": organization_id,
        "role": role_name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc


def get_current_principal(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthenticatedPrincipal:
    """Resolve authenticated principal from JWT and verify active DB user + permissions."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token.",
        )
    claims = decode_access_token(credentials.credentials)
    user_id = int(claims["sub"])
    token_org_id = int(claims["org_id"])

    user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.organization_id == token_org_id,
            User.is_active.is_(True),
            User.is_deleted.is_(False),
        )
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or not found.",
        )

    role = db.scalar(select(Role).where(Role.id == user.role_id))
    role_name = role.name if role else "viewer"
    perm_rows = list(
        db.scalars(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == user.role_id)
        )
    )
    perms = frozenset(perm_rows) if perm_rows else frozenset(ROLE_PERMISSIONS.get(role_name, set()))

    return AuthenticatedPrincipal(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_id=user.organization_id,
        role_name=role_name,
        permissions=perms,
    )


def require_permission(permission: str) -> Callable[..., AuthenticatedPrincipal]:
    """FastAPI dependency enforcing server-side RBAC permission."""

    def _checker(
        principal: AuthenticatedPrincipal = Depends(get_current_principal),
    ) -> AuthenticatedPrincipal:
        if permission not in principal.permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission}",
            )
        return principal

    return _checker


def sanitize_user_prompt(text: str) -> str:
    """Detect obvious prompt-injection / secret-exfiltration attempts."""
    cleaned = text.strip()
    for pattern in _PROMPT_INJECTION_PATTERNS:
        if pattern.search(cleaned):
            raise PromptInjectionError(
                "Input blocked by prompt-injection guardrail."
            )
    return cleaned


def mask_sensitive_text(text: str) -> str:
    """Mask API keys, bearer tokens, and card numbers before writing logs."""
    masked = text
    for pattern, replacement in _SENSITIVE_MASK_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


def record_audit_log(
    db: Session,
    *,
    organization_id: int,
    user_id: Optional[int],
    action: str,
    resource_type: str,
    resource_id: str,
    details: Optional[dict[str, Any]] = None,
) -> None:
    """Persist immutable security and financial audit trail."""
    safe_details = mask_sensitive_text(json.dumps(details or {}, default=str))
    db.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details_json=safe_details,
        )
    )
    db.commit()
