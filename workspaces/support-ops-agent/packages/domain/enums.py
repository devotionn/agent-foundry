"""
Shared domain enumerations and constants.
Import from here everywhere — never hardcode string values inline.
"""
from enum import StrEnum


class TicketStatus(StrEnum):
    OPEN = "OPEN"
    CLASSIFYING = "CLASSIFYING"
    PENDING_REVIEW = "PENDING_REVIEW"
    AUTO_DRAFT = "AUTO_DRAFT"
    APPROVED = "APPROVED"
    RESOLVED = "RESOLVED"
    ESCALATED = "ESCALATED"


class TicketPriority(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


class TicketCategory(StrEnum):
    BILLING = "billing"
    ACCOUNT = "account"
    TECHNICAL = "technical"
    SHIPPING = "shipping"
    GENERAL = "general"


class RiskLevel(StrEnum):
    NONE = "NONE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class UserRole(StrEnum):
    OPERATOR = "operator"
    REVIEWER = "reviewer"
    MANAGER = "manager"
    ADMIN = "admin"


class ReviewAction(StrEnum):
    APPROVE = "approve"
    ESCALATE = "escalate"
    REJECT = "reject"


class SuggestedAction(StrEnum):
    SEND_REPLY = "SEND_REPLY"
    REQUEST_MORE_INFO = "REQUEST_MORE_INFO"
    ISSUE_REFUND = "ISSUE_REFUND"
    RESET_ACCOUNT = "RESET_ACCOUNT"
    ESCALATE_TO_LEGAL = "ESCALATE_TO_LEGAL"
    ESCALATE_TO_SECURITY = "ESCALATE_TO_SECURITY"
    ESCALATE_TO_MANAGER = "ESCALATE_TO_MANAGER"
    FLAG_FOR_REVIEW = "FLAG_FOR_REVIEW"
    CLOSE_NO_ACTION = "CLOSE_NO_ACTION"


class PolicyFlag(StrEnum):
    CONTAINS_PII = "contains_pii"
    CONTAINS_REFUND_COMMITMENT = "contains_refund_commitment"
    CONTAINS_LEGAL_ADMISSION = "contains_legal_admission"
    EXCEEDS_LENGTH = "exceeds_length"
    MISSING_CITATIONS = "missing_citations"
    LOW_KB_COVERAGE = "low_kb_coverage"


# Flags that block auto-approval
BLOCKING_FLAGS: frozenset[PolicyFlag] = frozenset({
    PolicyFlag.CONTAINS_PII,
    PolicyFlag.CONTAINS_LEGAL_ADMISSION,
})


class AuditAction(StrEnum):
    TICKET_CREATED = "TICKET_CREATED"
    AGENT_RUN_STARTED = "AGENT_RUN_STARTED"
    AGENT_RUN_COMPLETED = "AGENT_RUN_COMPLETED"
    AGENT_RUN_FAILED = "AGENT_RUN_FAILED"
    TICKET_CLASSIFIED = "TICKET_CLASSIFIED"
    HITL_TRIGGERED = "HITL_TRIGGERED"
    REVIEW_SUBMITTED = "REVIEW_SUBMITTED"
    REVIEW_APPROVED = "REVIEW_APPROVED"
    REVIEW_ESCALATED = "REVIEW_ESCALATED"
    REVIEW_REJECTED = "REVIEW_REJECTED"
    TICKET_RESOLVED = "TICKET_RESOLVED"
    TICKET_ESCALATED = "TICKET_ESCALATED"
    KB_DOCUMENT_UPLOADED = "KB_DOCUMENT_UPLOADED"
    KB_DOCUMENT_DELETED = "KB_DOCUMENT_DELETED"
    SETTINGS_CHANGED = "SETTINGS_CHANGED"
    API_KEY_CREATED = "API_KEY_CREATED"
    API_KEY_REVOKED = "API_KEY_REVOKED"
    POLICY_FLAG_TRIGGERED = "POLICY_FLAG_TRIGGERED"
    INJECTION_ATTEMPT_DETECTED = "INJECTION_ATTEMPT_DETECTED"
