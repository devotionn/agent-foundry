"""Shared error types used across the API and agent packages."""
from __future__ import annotations


class AgentError(Exception):
    """Base class for application-level errors."""


class NotFoundError(AgentError):
    """Resource not found."""
    def __init__(self, resource: str, id: str) -> None:
        self.resource = resource
        self.id = id
        super().__init__(f"{resource} {id!r} not found")


class InvalidStateError(AgentError):
    """State machine transition not allowed."""
    def __init__(self, current: str, allowed: set[str]) -> None:
        self.current = current
        self.allowed = allowed
        super().__init__(f"State {current!r} is not in allowed set {sorted(allowed)!r}")
