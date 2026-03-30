"""
Application-level exception hierarchy.

All exceptions that the API layer knows how to handle extend AppError.
HTTP status codes are baked into each class so callers don't need to
decide what status code to return.
"""

from __future__ import annotations


class AppError(Exception):
    """Base class for all handled application errors."""

    code: str = "INTERNAL_ERROR"
    message: str = "An unexpected error occurred."
    status_code: int = 500

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        details: dict | None = None,
    ) -> None:
        self.message = message or self.__class__.message
        self.code = code or self.__class__.code
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "message": self.message,
            "details": self.details,
        }


# ── 400 Bad Request ────────────────────────────────────────────────────────────

class BadRequestError(AppError):
    code = "BAD_REQUEST"
    message = "The request is malformed."
    status_code = 400


# ── 404 Not Found ──────────────────────────────────────────────────────────────

class NotFoundError(AppError):
    code = "NOT_FOUND"
    message = "The requested resource was not found."
    status_code = 404


class DocNotFoundError(NotFoundError):
    code = "DOC_NOT_FOUND"
    message = "Document not found."


class SessionNotFoundError(NotFoundError):
    code = "SESSION_NOT_FOUND"
    message = "Chat session not found."


# ── 409 Conflict ───────────────────────────────────────────────────────────────

class ConflictError(AppError):
    code = "CONFLICT"
    message = "Resource already exists or state conflict."
    status_code = 409


# ── 413 Payload Too Large ──────────────────────────────────────────────────────

class FileTooLargeError(AppError):
    code = "FILE_TOO_LARGE"
    message = "Uploaded file exceeds the maximum allowed size."
    status_code = 413


# ── 422 Unprocessable Entity ───────────────────────────────────────────────────

class ValidationError(AppError):
    code = "VALIDATION_ERROR"
    message = "Input validation failed."
    status_code = 422


class FileTypeNotAllowedError(ValidationError):
    code = "FILE_TYPE_NOT_ALLOWED"
    message = "File type is not supported. Allowed: PDF, TXT, MD."


class ParseFailedError(ValidationError):
    code = "PARSE_FAILED"
    message = "Could not extract text from the uploaded file."


class QueryTooLongError(ValidationError):
    code = "QUERY_TOO_LONG"
    message = "Query exceeds the maximum allowed length."


class EmptyDocumentError(ValidationError):
    code = "EMPTY_DOCUMENT"
    message = "Document contains no extractable text."


# ── 429 Too Many Requests ──────────────────────────────────────────────────────

class RateLimitError(AppError):
    code = "RATE_LIMIT_EXCEEDED"
    message = "Too many requests. Please slow down."
    status_code = 429


# ── 502 Bad Gateway ────────────────────────────────────────────────────────────

class LLMError(AppError):
    code = "LLM_ERROR"
    message = "The language model returned an unexpected response."
    status_code = 502


class EmbeddingError(AppError):
    code = "EMBEDDING_ERROR"
    message = "Failed to generate text embeddings."
    status_code = 502
