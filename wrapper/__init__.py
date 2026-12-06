from .aio import AsyncMailDropWeb
from .client import DEFAULT_BASE_URL, MailDropWeb
from .exceptions import (
    AddressUnavailableError,
    BlockedError,
    ConnectionFailedError,
    InvalidDomainError,
    InvalidPrefixError,
    MailDropWebError,
    MessageNotFoundError,
)
from .models import Attachment, Inbox, Message, MessageSummary
from .otp import extract_otp

__all__ = [
    "MailDropWeb", "AsyncMailDropWeb", "DEFAULT_BASE_URL",
    "MailDropWebError", "BlockedError", "ConnectionFailedError", "AddressUnavailableError",
    "MessageNotFoundError", "InvalidPrefixError", "InvalidDomainError",
    "Attachment", "Inbox", "Message", "MessageSummary", "extract_otp",
]
__version__ = "0.2.0"
