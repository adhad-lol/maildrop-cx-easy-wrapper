from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .otp import extract_otp, html_to_text


@dataclass
class MessageSummary:
    id: str
    subject: str | None
    sender: str | None
    date: str | None
    description: str | None = None
    is_read: bool = False
    raw: dict = field(default_factory=dict, repr=False)

    @property
    def otp(self) -> str | None:
        return extract_otp(f"{self.subject or ''} {self.description or ''}")

    @classmethod
    def from_api(cls, d: dict) -> "MessageSummary":
        return cls(id=str(d.get("id")), subject=d.get("subject"), sender=d.get("from_addr"),
                   date=d.get("date"), description=d.get("description"),
                   is_read=bool(d.get("isRead")), raw=d)


@dataclass
class Inbox:
    address: str
    page: int
    limit: int
    total: int
    messages: list[MessageSummary]

    @property
    def pages(self) -> int:
        return max(1, -(-self.total // self.limit))

    def __iter__(self):
        return iter(self.messages)

    def __len__(self) -> int:
        return len(self.messages)


@dataclass
class Attachment:
    index: int
    filename: str
    size: int | None = None
    raw: dict = field(default_factory=dict, repr=False)


@dataclass
class Message:
    id: str
    address: str
    subject: str | None
    sender: str | None
    date: str | None
    html: str | None
    attachments: list[Attachment] = field(default_factory=list)
    raw: dict = field(default_factory=dict, repr=False)

    @property
    def text(self) -> str:
        return html_to_text(self.html)

    @property
    def otp(self) -> str | None:
        return extract_otp(f"{self.subject or ''} {self.text}")

    @classmethod
    def from_api(cls, d: dict, address: str) -> "Message":
        atts: list[Any] = []
        try:
            atts = json.loads(d["attachment"]) if d.get("attachment") else []
        except (TypeError, ValueError):
            pass
        return cls(
            id=str(d.get("id")), address=address, subject=d.get("subject"),
            sender=d.get("from_addr"), date=d.get("date"), html=d.get("content"),
            attachments=[Attachment(index=i, filename=str(a.get("filename", "")), size=a.get("size"), raw=a)
                         for i, a in enumerate(atts if isinstance(atts, list) else [])],
            raw=d,
        )
