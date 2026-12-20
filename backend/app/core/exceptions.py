"""Domain exceptions mapped consistently to HTTP responses."""

from fastapi import status


class DomainError(Exception):
    def __init__(self, message: str, *, code: str = "DOMAIN_ERROR", status_code: int = 400, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class NotFoundError(DomainError):
    def __init__(self, entity: str, identifier: object):
        super().__init__(
            f"{entity} '{identifier}' was not found.",
            code="NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class ConflictError(DomainError):
    def __init__(self, message: str, *, details: dict | None = None):
        super().__init__(message, code="CONFLICT", status_code=status.HTTP_409_CONFLICT, details=details)
