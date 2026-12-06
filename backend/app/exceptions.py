from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DomainError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class NotFoundError(DomainError):
    def __init__(self, entity: str, identifier: Any) -> None:
        super().__init__(
            code="NOT_FOUND",
            message=f"{entity} not found",
            status_code=404,
            details={"entity": entity, "id": identifier},
        )


class ConflictError(DomainError):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(code=code, message=message, status_code=409, details=details)


class ValidationDomainError(DomainError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="VALIDATION_ERROR",
            message=message,
            status_code=422,
            details=details,
        )


class UnauthorizedError(DomainError):
    def __init__(
        self, code: str = "UNAUTHORIZED", message: str = "Authentication required"
    ) -> None:
        super().__init__(code=code, message=message, status_code=401)


class ForbiddenError(DomainError):
    def __init__(
        self, code: str = "FORBIDDEN", message: str = "Insufficient permissions"
    ) -> None:
        super().__init__(code=code, message=message, status_code=403)


class TooManyRequestsError(DomainError):
    def __init__(self, message: str = "Too many failed login attempts") -> None:
        super().__init__(code="ACCOUNT_LOCKED", message=message, status_code=429)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "message": exc.message, "details": exc.details},
        )
