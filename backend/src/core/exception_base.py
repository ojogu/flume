# Base exception storing .message for the error handler factory to read at runtime


class BaseExceptionClass(Exception):
    def __init__(self, message: str | None = None):
        self.message = message
        if message is not None:
            super().__init__(message)


class Environment_Variable_Exception(BaseExceptionClass):
    pass


class InUseError(BaseExceptionClass):
    pass


class InvalidToken(BaseExceptionClass):
    pass


class TokenExpired(BaseExceptionClass):
    pass


class NotFoundError(BaseExceptionClass):
    pass


class AlreadyExistsError(BaseExceptionClass):
    pass


class InvalidEmailPassword(BaseExceptionClass):
    pass

class Unauthorized(BaseExceptionClass):
    pass


class BadRequest(BaseExceptionClass):
    pass


class NotVerified(BaseExceptionClass):
    pass


class EmailVerificationError(BaseExceptionClass):
    pass


class DatabaseError(BaseExceptionClass):
    pass


class ServerError(BaseExceptionClass):
    pass


class NotActive(BaseExceptionClass):
    pass


# Includes status_code introspection for upstream error handling (rate limits, server errors)
class ExternalAPIError(Exception):
    """Raised when external API returns an error status"""

    def __init__(self, message: str, status_code: int | None = None):
        self.status_code = status_code
        super().__init__(message)

    @property
    def is_rate_limited(self) -> bool:
        return self.status_code == 429

    @property
    def is_server_error(self) -> bool:
        return self.status_code and 500 <= self.status_code < 600