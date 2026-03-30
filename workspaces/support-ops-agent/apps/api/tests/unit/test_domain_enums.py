"""
Unit tests for the domain enums package.
"""
from domain.enums import (
    TicketStatus, TicketPriority, UserRole, SuggestedAction,
    PolicyFlag, BLOCKING_FLAGS, AuditAction,
)


def test_ticket_status_values():
    assert TicketStatus.OPEN == "OPEN"
    assert TicketStatus.ESCALATED == "ESCALATED"
    statuses = list(TicketStatus)
    assert len(statuses) == 7


def test_blocking_flags_subset_of_policy_flags():
    all_flags = set(PolicyFlag)
    assert BLOCKING_FLAGS.issubset(all_flags)


def test_blocking_flags_contains_pii():
    assert PolicyFlag.CONTAINS_PII in BLOCKING_FLAGS
    assert PolicyFlag.CONTAINS_LEGAL_ADMISSION in BLOCKING_FLAGS


def test_blocking_flags_excludes_warning_flags():
    assert PolicyFlag.CONTAINS_REFUND_COMMITMENT not in BLOCKING_FLAGS
    assert PolicyFlag.EXCEEDS_LENGTH not in BLOCKING_FLAGS


def test_suggested_action_count():
    # Exactly 9 actions as specified in workflow.md
    assert len(list(SuggestedAction)) == 9


def test_audit_action_values_are_screaming_snake():
    for action in AuditAction:
        assert action.value == action.value.upper(), f"{action.value} should be UPPER_SNAKE"


def test_user_roles_complete():
    roles = {r.value for r in UserRole}
    assert roles == {"operator", "reviewer", "manager", "admin"}
