from __future__ import annotations

import asyncio
from functools import partial
from pathlib import Path
from typing import AsyncIterator, Callable

from .client import MailDropWeb, clamp_interval
from .models import Inbox, Message, MessageSummary


class AsyncMailDropWeb:
    def __init__(self, address: str | None = None, **options):
        self._sync = MailDropWeb(address, **options)
        self._lock = asyncio.Lock()

    @property
    def address(self) -> str | None:
        return self._sync.address

    async def _run(self, func, *args, **kwargs):
        async with self._lock:
            return await asyncio.to_thread(partial(func, *args, **kwargs))

    async def suffixes(self, *, refresh: bool = False) -> list[str]:
        return await self._run(self._sync.suffixes, refresh=refresh)

    async def generate_prefix(self) -> str:
        return await self._run(self._sync.generate_prefix)

    async def new_address(self, prefix: str | None = None, suffix: str | None = None) -> str:
        return await self._run(self._sync.new_address, prefix, suffix)

    async def inbox(self, address: str | None = None, *, page: int = 1, limit: int = 20) -> Inbox:
        return await self._run(self._sync.inbox, address, page=page, limit=limit)

    async def messages(self, address: str | None = None, *, page: int = 1, limit: int = 20) -> list[MessageSummary]:
        return (await self.inbox(address, page=page, limit=limit)).messages

    async def get_message(self, message: MessageSummary | str | int, address: str | None = None) -> Message:
        return await self._run(self._sync.get_message, message, address)

    async def download_attachment(self, message: Message, index: int = 0,
                                  path: str | Path | None = None) -> bytes | Path:
        return await self._run(self._sync.download_attachment, message, index, path)

    async def watch(
        self,
        address: str | None = None,
        *,
        interval: float = 10,
        predicate: Callable[[MessageSummary], bool] | None = None,
        ignore_existing: bool = True,
        fetch_body: bool = True,
    ) -> AsyncIterator[Message | MessageSummary]:
        addr = self._sync._addr(address)
        interval = clamp_interval(interval)
        seen = {m.id for m in await self.messages(addr)} if ignore_existing else set()
        while True:
            for m in reversed(await self.messages(addr)):
                if m.id in seen:
                    continue
                seen.add(m.id)
                if predicate is None or predicate(m):
                    yield await self.get_message(m, addr) if fetch_body else m
            await asyncio.sleep(interval)

    async def _first(self, gen, timeout, message, accept=None):
        async def loop():
            try:
                async for msg in gen:
                    if accept is None or accept(msg):
                        return msg
            finally:
                await gen.aclose()
        try:
            return await asyncio.wait_for(loop(), timeout)
        except asyncio.TimeoutError:
            raise TimeoutError(message) from None

    async def wait_for_message(self, address: str | None = None, *, timeout: float | None = 180,
                               **options) -> Message | MessageSummary:
        gen = self.watch(address, **options)
        return await self._first(gen, timeout, f"{timeout} 秒以内にメールが届きませんでした")

    async def wait_for_otp(self, address: str | None = None, *, timeout: float | None = 180,
                           interval: float = 10, ignore_existing: bool = True) -> str:
        gen = self.watch(address, interval=interval, ignore_existing=ignore_existing)
        msg = await self._first(gen, timeout, f"{timeout} 秒以内に認証コードが届きませんでした",
                                accept=lambda m: m.otp)
        return msg.otp

    def __repr__(self) -> str:
        return f"AsyncMailDropWeb(address={self.address!r})"
