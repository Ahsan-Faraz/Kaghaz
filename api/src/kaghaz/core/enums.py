"""Shared enums. Values are persisted, so never rename a value without a migration."""

from enum import StrEnum


class Role(StrEnum):
    """User role inside a tenant (CLAUDE.md section 7)."""

    ADMIN = "admin"
    CONSULTANT = "consultant"
    VIEWER = "viewer"


class AuditAction(StrEnum):
    """Actions written to the append-only audit log."""

    TENANT_REGISTERED = "tenant.registered"
    LOGIN_SUCCEEDED = "auth.login_succeeded"
    LOGIN_FAILED = "auth.login_failed"
    LOGOUT = "auth.logout"
    REFRESH_REUSE_DETECTED = "auth.refresh_reuse_detected"
    USER_CREATED = "user.created"
    DOCUMENT_UPLOADED = "document.uploaded"


class DocumentKind(StrEnum):
    """What a document is (CLAUDE.md section 7)."""

    LAW = "law"
    SRO = "sro"
    CIRCULAR = "circular"
    FINANCE_ACT = "finance_act"
    NOTICE = "notice"


class DocumentStatus(StrEnum):
    """Ingestion lifecycle."""

    QUEUED = "queued"
    PROCESSING = "processing"
    READY = "ready"
    QUARANTINED = "quarantined"
    FAILED = "failed"


class TextSource(StrEnum):
    """Where a line of text came from."""

    PDF = "pdf"
    OCR = "ocr"
