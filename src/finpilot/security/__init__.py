"""Security, authentication, RBAC, prompt-injection protection, and audit logging."""

from finpilot.security.auth import (
    ALL_PERMISSIONS,
    ROLE_PERMISSIONS,
    AuthenticatedPrincipal,
    PromptInjectionError,
    create_access_token,
    decode_access_token,
    get_current_principal,
    hash_password,
    mask_sensitive_text,
    record_audit_log,
    require_permission,
    sanitize_user_prompt,
    verify_password,
)

__all__ = [
    "ALL_PERMISSIONS",
    "AuthenticatedPrincipal",
    "PromptInjectionError",
    "ROLE_PERMISSIONS",
    "create_access_token",
    "decode_access_token",
    "get_current_principal",
    "hash_password",
    "mask_sensitive_text",
    "record_audit_log",
    "require_permission",
    "sanitize_user_prompt",
    "verify_password",
]
