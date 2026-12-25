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
    DOCUMENT_HELD = "document.held"
    DOCUMENT_RELEASED = "document.released"
    DOCUMENT_REJECTED = "document.rejected"
    ANSWER_REPORTED = "answer.reported"
    REPORT_CONFIRMED = "answer_report.confirmed"
    REPORT_REJECTED = "answer_report.rejected"
    REPORT_PROMOTED = "answer_report.promoted"
    NOTICE_READ_REQUESTED = "notice.read_requested"
    NOTICE_REPLY_DRAFTED = "notice.reply_drafted"


class FailedStage(StrEnum):
    """Which stage made an answer wrong (CLAUDE.md section 15)."""

    SOURCE_DATA = "source_data"  # the stored law is missing or misread
    SEARCH = "search"  # the right passage was not found
    TAX_YEAR = "tax_year"  # the wrong edition was used
    WRITING = "writing"  # the right passage was found, the answer is still wrong


class ReportStatus(StrEnum):
    """Life of a reported answer."""

    NEW = "new"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    PROMOTED = "promoted"  # its test case has been handed out for the regression set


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


class ScanStatus(StrEnum):
    """Injection scan of an upload."""

    CLEAN = "clean"
    HELD = "held"  # waits for an admin; no model reads it
    RELEASED = "released"  # an admin found it harmless
    REJECTED = "rejected"


class NoticeStatus(StrEnum):
    """Reading of an uploaded notice, which starts when its document is ready."""

    QUEUED = "queued"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class RiskLevel(StrEnum):
    """How serious a notice is."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TextSource(StrEnum):
    """Where a line of text came from."""

    PDF = "pdf"
    OCR = "ocr"
