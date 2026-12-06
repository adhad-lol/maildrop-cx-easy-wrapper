from __future__ import annotations

import html
import re

_KEYWORD = re.compile(
    r"(code|otp|verif|passcode|\bpin\b|one[- ]time|一次性|验证|驗證|認証|認證|コード|c[oó]digo)", re.I)
_DIGITS = re.compile(r"(^|[^\d.])(\d{4,8})([^\d.]|$)")
_TAG = re.compile(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", re.S | re.I)


def html_to_text(content: str | None) -> str:
    if not content:
        return ""
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", content))).strip()


def extract_otp(text: str | None) -> str | None:
    if not text:
        return None
    s = re.sub(r"\s+", " ", str(text))
    km = _KEYWORD.search(s)
    if not km:
        return None
    near = s[max(0, km.start() - 60): km.start() + 90]
    m = _DIGITS.search(near) or _DIGITS.search(s)
    return m.group(2) if m else None
