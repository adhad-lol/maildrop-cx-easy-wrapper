from __future__ import annotations

import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterator

from .exceptions import (
    AddressUnavailableError,
    BlockedError,
    ConnectionFailedError,
    InvalidDomainError,
    InvalidPrefixError,
    MailDropWebError,
    MessageNotFoundError,
)
from .models import Inbox, Message, MessageSummary

DEFAULT_BASE_URL = "https://maildrop.cx"
DEFAULT_USER_AGENT = "maildrop-cx-easy-wrapper-python/0.2 (unofficial; educational)"
PREFIX_RE = re.compile(r"^[a-zA-Z0-9_]{3,20}$")
MIN_POLL_INTERVAL = 5.0
MAX_POLL_INTERVAL = 30.0


def clamp_interval(value: float) -> float:
    return min(max(value, MIN_POLL_INTERVAL), MAX_POLL_INTERVAL)


class MailDropWeb:
    def __init__(
        self,
        address: str | None = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 15.0,
        user_agent: str = DEFAULT_USER_AGENT,
        min_request_interval: float = 1.0,
        max_retries: int = 2,
    ):
        self.address = address
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.user_agent = user_agent
        self.min_request_interval = min_request_interval
        self.max_retries = max_retries
        self._suffixes: list[str] | None = None
        self._last_request = 0.0
        self.cookies = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))

    def _throttle(self) -> None:
        wait = self._last_request + self.min_request_interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def _get(self, path: str, params: dict[str, Any] | None = None, *, raw: bool = False):
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "*/*" if raw else "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": self.base_url + "/app",
        }
        attempt = 0
        while True:
            self._throttle()
            req = urllib.request.Request(url, headers=headers)
            try:
                with self._opener.open(req, timeout=self.timeout) as resp:
                    body = resp.read()
                    ctype = resp.headers.get("Content-Type", "")
                break
            except urllib.error.HTTPError as e:
                if 500 <= e.code < 600 and attempt < self.max_retries:
                    attempt += 1
                    time.sleep(2 ** attempt)
                    continue
                snippet = e.read()[:200].decode("utf-8", "ignore")
                cls = BlockedError if e.code in (403, 429, 503) and "<html" in snippet.lower() else MailDropWebError
                raise cls(f"HTTP {e.code}: {path}", status=e.code, url=url) from None
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < self.max_retries:
                    attempt += 1
                    time.sleep(2 ** attempt)
                    continue
                raise ConnectionFailedError(f"接続に失敗しました: {e}", url=url) from e

        if raw:
            return body, ctype
        try:
            return json.loads(body)
        except ValueError:
            head = body[:200].decode("utf-8", "ignore")
            raise BlockedError(
                f"JSON ではない応答が返りました（Bot 対策ページの可能性）: {head!r}", url=url) from None

    def suffixes(self, *, refresh: bool = False) -> list[str]:
        if self._suffixes is None or refresh:
            data = self._get("/api/suffixes.php")
            if not isinstance(data, list):
                raise MailDropWebError(f"想定外の応答: {data!r}")
            self._suffixes = [str(s) for s in data]
        return list(self._suffixes)

    def generate_prefix(self) -> str:
        data = self._get("/api/generate_prefix.php")
        prefix = data.get("prefix") if isinstance(data, dict) else None
        if not prefix:
            raise MailDropWebError(f"prefix を取得できませんでした: {data!r}")
        return prefix

    def new_address(self, prefix: str | None = None, suffix: str | None = None) -> str:
        if prefix is not None and not PREFIX_RE.match(prefix):
            raise InvalidPrefixError(f"prefix が不正です: {prefix!r}（3〜20 文字、英数字と _）")
        domains = self.suffixes()
        if suffix is None:
            if not domains:
                raise MailDropWebError("選べるドメインがありません")
            suffix = domains[0]
        suffix = suffix.lstrip("@")
        if suffix not in domains:
            raise InvalidDomainError(f"ドメイン {suffix!r} は選べません。候補: {domains}")
        self.address = f"{prefix or self.generate_prefix()}@{suffix}"
        return self.address

    def _addr(self, address: str | None) -> str:
        addr = address or self.address
        if not addr:
            raise MailDropWebError("アドレスが未設定です。new_address() を先に呼んでください")
        return addr

    def inbox(self, address: str | None = None, *, page: int = 1, limit: int = 20) -> Inbox:
        addr = self._addr(address)
        data = self._get("/api/emails.php", {"addr": addr, "page": page, "limit": limit})
        if isinstance(data, dict) and data.get("reload"):
            raise AddressUnavailableError(f"{addr} は使えません（別のアドレスを作ってください）")
        emails = data.get("emails") if isinstance(data, dict) else None
        if not isinstance(emails, list):
            raise MailDropWebError(f"想定外の応答: {str(data)[:200]}")
        return Inbox(address=addr, page=page, limit=limit, total=int(data.get("total", len(emails))),
                     messages=[MessageSummary.from_api(e) for e in emails])

    def messages(self, address: str | None = None, *, page: int = 1, limit: int = 20) -> list[MessageSummary]:
        return self.inbox(address, page=page, limit=limit).messages

    def iter_messages(self, address: str | None = None, *, limit: int = 20) -> Iterator[MessageSummary]:
        page = 1
        while True:
            box = self.inbox(address, page=page, limit=limit)
            yield from box.messages
            if not box.messages or page >= box.pages:
                return
            page += 1

    def get_message(self, message: MessageSummary | str | int, address: str | None = None) -> Message:
        addr = self._addr(address)
        mid = message.id if isinstance(message, MessageSummary) else str(message)
        data = self._get("/api/email_content.php", {"id": mid, "addr": addr})
        if not isinstance(data, dict) or data.get("id") is None:
            raise MessageNotFoundError(f"id={mid} のメールが見つかりません（{addr}）")
        return Message.from_api(data, addr)

    def download_attachment(self, message: Message, index: int = 0,
                            path: str | Path | None = None) -> bytes | Path:
        if not 0 <= index < len(message.attachments):
            raise IndexError(f"添付ファイルは {len(message.attachments)} 個です")
        body, _ = self._get("/api/download.php",
                            {"id": message.id, "addr": message.address, "i": index}, raw=True)
        if path is None:
            return body
        p = Path(path)
        if p.is_dir():
            p = p / Path(message.attachments[index].filename).name
        p.write_bytes(body)
        return p

    def wait_for_message(
        self,
        address: str | None = None,
        *,
        timeout: float = 180,
        interval: float = 10,
        predicate: Callable[[MessageSummary], bool] | None = None,
        ignore_existing: bool = True,
        fetch_body: bool = True,
    ) -> Message | MessageSummary:
        addr = self._addr(address)
        interval = clamp_interval(interval)
        seen = {m.id for m in self.messages(addr)} if ignore_existing else set()
        deadline = time.monotonic() + timeout
        while True:
            for m in self.messages(addr):
                if m.id in seen:
                    continue
                seen.add(m.id)
                if predicate is None or predicate(m):
                    return self.get_message(m, addr) if fetch_body else m
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"{timeout} 秒以内に {addr} へメールが届きませんでした")
            time.sleep(min(interval, remaining))

    def wait_for_otp(self, address: str | None = None, *, timeout: float = 180,
                     interval: float = 10, ignore_existing: bool = True) -> str:
        addr = self._addr(address)
        deadline = time.monotonic() + timeout
        seen = {m.id for m in self.messages(addr)} if ignore_existing else set()
        while True:
            remaining = deadline - time.monotonic()
            try:
                msg = self.wait_for_message(addr, timeout=max(remaining, 0), interval=interval,
                                            ignore_existing=False,
                                            predicate=lambda m: m.id not in seen)
            except TimeoutError:
                raise TimeoutError(f"{timeout} 秒以内に認証コードが届きませんでした") from None
            seen.add(msg.id)
            if msg.otp:
                return msg.otp

    def __repr__(self) -> str:
        return f"MailDropWeb(address={self.address!r})"
