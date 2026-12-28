"""Shared enums. Values are persisted, so never rename a value without a migration."""

from enum import StrEnum


class Role(StrEnum):
    """User role inside a tenant (CLAUDE.md section 7)."""

    ADMIN = "admin"
    CONSULTANT = "consultant"
    VIEWER = "viewer"


class AuditAction(StrEnum):
    """Actions written to the append-only audit log. Never remove one: old entries keep it."""

    TENANT_REGISTERED = "tenant.registered"
    LOGIN_SUCCEEDED = "auth.login_succeeded"
    LOGIN_FAILED = "auth.login_failed"
    LOGOUT = "auth.logout"
    REFRESH_REUSE_DETECTED = "auth.refresh_reuse_detected"
    USER_CREATED = "user.created"
    USER_ROLE_CHANGED = "user.role_changed"
    USER_TURNED_OFF = "user.turned_off"
    USER_TURNED_ON = "user.turned_on"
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
    CASE_FACTS_CORRECTED = "case.facts_corrected"
    AGENT_STARTED = "agent.started"
    AGENT_TOOL_USED = "agent.tool_used"
    AGENT_TOOL_REFUSED = "agent.tool_refused"
    AGENT_TOOL_APPROVED = "agent.tool_approved"
    AGENT_TOOL_DECLINED = "agent.tool_declined"
    API_KEY_CREATED = "api_key.created"
    API_KEY_REVOKED = "api_key.revoked"
    NOTICE_READ_BY_KEY = "notice.read_by_key"


class AgentStatus(StrEnum):
    """Life of an agent run."""

    RUNNING = "running"
    WAITING = "waiting"  # for a person to approve a tool
    INTERRUPTED = "interrupted"  # the user left or a model failed; can be resumed
    DONE = "done"


class ToolOutcome(StrEnum):
    """How a tool call ended."""

    DONE = "done"
    FAILED = "failed"  # nothing found, or arguments that make no sense
    REFUSED = "refused"  # this role may not use the tool
    DECLINED = "declined"  # a person said no


class FailedStage(StrEnum):
    """Which stage made an answer wrong (CLAUDE.md section 15)."""

    SOURCE_DATA = "source_data"  # the stored law or notice is missing or misread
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
    JUDGMENT = "judgment"  # published, or a firm's own case file


class Court(StrEnum):
    """Who decided a case. Most binding first within each kind of court."""

    FEDERAL_CONSTITUTIONAL_COURT = "federal_constitutional_court"
    SUPREME_COURT = "supreme_court"
    ISLAMABAD_HIGH_COURT = "islamabad_high_court"
    LAHORE_HIGH_COURT = "lahore_high_court"
    SINDH_HIGH_COURT = "sindh_high_court"
    PESHAWAR_HIGH_COURT = "peshawar_high_court"
    BALOCHISTAN_HIGH_COURT = "balochistan_high_court"
    APPELLATE_TRIBUNAL = "appellate_tribunal"


class LawCode(StrEnum):
    """The law a section number belongs to."""

    INCOME_TAX = "income_tax"
    SALES_TAX = "sales_tax"
    FEDERAL_EXCISE = "federal_excise"
    CUSTOMS = "customs"


class CaseTopic(StrEnum):
    """What a tax case is about. A case can have several."""

    ASSESSMENT = "assessment"  # show cause, amended or new assessment
    AUDIT = "audit"
    RECOVERY = "recovery"  # attaching bank accounts, collecting before appeal
    UNEXPLAINED_INCOME = "unexplained_income"
    PENALTIES = "penalties"
    RECTIFICATION = "rectification"
    APPEALS = "appeals"  # which remedy to use, and when
    JURISDICTION = "jurisdiction"  # whether the officer had the power
    CONSTITUTIONALITY = "constitutionality"
    EXEMPTIONS = "exemptions"
    DEDUCTIONS = "deductions"
    WITHHOLDING = "withholding"
    MINIMUM_TAX = "minimum_tax"
    SUPER_TAX = "super_tax"
    DEEMED_INCOME = "deemed_income"  # section 7E: tax on holding property
    INTERNATIONAL = "international"  # tax treaties, foreign income
    INPUT_TAX = "input_tax"  # refunds and fake invoices
    FURTHER_AND_EXTRA_TAX = "further_and_extra_tax"
    REGISTRATION = "registration"  # registration and point-of-sale machines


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
