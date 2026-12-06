from __future__ import annotations


class MailDropWebError(Exception):
    def __init__(self, message: str, *, status: int | None = None, url: str | None = None):
        super().__init__(message)
        self.status = status
        self.url = url


class BlockedError(MailDropWebError):
    pass


class ConnectionFailedError(MailDropWebError):
    pass


class AddressUnavailableError(MailDropWebError):
    pass


class MessageNotFoundError(MailDropWebError):
    pass


class InvalidPrefixError(MailDropWebError, ValueError):
    pass


class InvalidDomainError(MailDropWebError, ValueError):
    pass
