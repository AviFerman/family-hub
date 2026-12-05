"""OTP filter — the first thing every SMS, email and scraper message passes through.

Policy (docs/SECURITY.md §1): one-time passwords are never accessed, stored, logged, displayed,
forwarded or sent to an AI model. This module decides, in memory, whether a message is (or may be) an
OTP. Callers must drop the message entirely when ``is_otp`` returns True and must not log its content.

The filter is deliberately fail-closed: a promo SMS such as "קוד הנחה 4521" is also dropped.
False positives are acceptable; leaks are not.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

# Phrases that mark a message as an OTP on their own, with or without a visible code.
_STRONG_PHRASES: tuple[str, ...] = (
    # Hebrew
    "סיסמה חד פעמית",
    "סיסמא חד פעמית",
    "סיסמה חד-פעמית",
    "סיסמא חד-פעמית",
    "קוד חד פעמי",
    "קוד חד-פעמי",
    "קוד אימות",
    "קוד האימות",
    "קוד לאימות",
    "קוד הזדהות",
    "קוד ההזדהות",
    "קוד כניסה",
    "קוד הכניסה",
    "קוד גישה",
    "קוד סודי",
    "קוד אישור",
    "קוד לאישור",
    "קוד האישור",
    "לאימות זהותך",
    "אין למסור את הקוד",
    "אל תמסור את הקוד",
    "אל תעביר את הקוד",
    # English
    "one-time password",
    "one time password",
    "one-time code",
    "one time code",
    "one-time passcode",
    "verification code",
    "verification pin",
    "security code",
    "authentication code",
    "auth code",
    "login code",
    "sign-in code",
    "sign in code",
    "access code",
    "confirmation code",
    "passcode",
    "do not share this code",
    "don't share this code",
    "never share this code",
)

# Whole-word tokens that are strong on their own.
_STRONG_TOKENS_RE = re.compile(r"(?<![a-z])(otp|2fa|mfa|tan)(?![a-z])", re.IGNORECASE)

# Weak words: only an OTP when a code-like number is also present.
_WEAK_RE = re.compile(
    r"(קוד|סיסמ[הא]|הקוד|בקוד|pin|code|password|token|verify|verification)",
    re.IGNORECASE,
)

# 4–8 digit codes, also grouped like "123-456" or "12 34 56" or "G-123456".
_CODE_RE = re.compile(
    r"(?<!\d)(?:[A-Z]{1,3}-)?(?:\d{4,8}|\d{3}[-\s]\d{3}|\d{2}\s\d{2}\s\d{2}|\d{4}[-\s]\d{4})(?!\d)"
)

# Android SMS Retriever format: "<#> Your code is 123456 FA+9qCX9VSu"
_SMS_RETRIEVER_RE = re.compile(r"^\s*<#>")


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    # Remove Hebrew niqqud and bidi/zero-width marks that can hide keywords.
    text = re.sub(r"[֑-ׇ​-‏‪-‮⁦-⁩﻿]", "", text)
    text = text.replace("־", "-")  # Hebrew maqaf → hyphen
    return re.sub(r"\s+", " ", text).strip().lower()


@dataclass(frozen=True)
class OtpFilter:
    """Configurable OTP detector. ``blocked_senders`` are matched case-insensitively."""

    blocked_senders: frozenset[str] = frozenset()

    @classmethod
    def from_list(cls, senders: Iterable[str]) -> OtpFilter:
        return cls(frozenset(s.strip().lower() for s in senders if s.strip()))

    def is_otp(self, text: str | None, sender: str | None = None, subject: str | None = None) -> bool:
        if sender and sender.strip().lower() in self.blocked_senders:
            return True

        raw = " ".join(part for part in (subject, text) if part)
        if not raw:
            return False
        if _SMS_RETRIEVER_RE.search(raw):
            return True

        norm = _normalize(raw)
        if any(phrase in norm for phrase in _STRONG_PHRASES):
            return True
        if _STRONG_TOKENS_RE.search(norm):
            return True
        # Use the un-lowered (but normalized) text for code matching so "G-123456" works.
        has_code = bool(_CODE_RE.search(unicodedata.normalize("NFKC", raw)))
        return has_code and bool(_WEAK_RE.search(norm))


_default = OtpFilter()


def is_otp(text: str | None, sender: str | None = None, subject: str | None = None) -> bool:
    """Module-level helper using the default filter (no sender blocklist)."""
    return _default.is_otp(text, sender=sender, subject=subject)
