"""Step 1 — normalize a raw form submission into clean, typed fields.

Deterministic, stdlib-only. This is where messy human input becomes something
the rest of the pipeline (and the validation gate) can reason about.
"""
from __future__ import annotations

import re

from .schema import RawLead, NormalizedLead

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DIGITS_RE = re.compile(r"\D+")

# Money like "$1,500", "1500 usd", "around 2k", "₩300,000"
_MONEY_RE = re.compile(r"(?P<cur>[$₩€£])?\s*(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<k>k)?", re.IGNORECASE)

_URGENT_WORDS = ("asap", "urgent", "immediately", "right away", "today", "emergency", "now")
_SOON_WORDS = ("this week", "few days", "soon", "next week", "shortly")
_FLEX_WORDS = ("no rush", "flexible", "sometime", "exploring", "just looking", "next month", "whenever")


def _valid_email(email: str) -> bool:
    return bool(_EMAIL_RE.match(email.strip()))


def _normalize_phone(phone: str) -> tuple[str, bool]:
    digits = _DIGITS_RE.sub("", phone or "")
    # Valid if it has a plausible number of digits (7–15, E.164-ish).
    valid = 7 <= len(digits) <= 15
    return digits, valid


def _money_from(text: str, require_marker: bool) -> float | None:
    """Pull a money amount from text.

    require_marker=True only accepts numbers with a currency symbol or 'k'
    suffix — this keeps free-text noise (invoice numbers like '#4471', square
    footage like '2,000 sq ft') from being misread as a budget. Honesty > recall.
    """
    if not text:
        return None
    for m in _MONEY_RE.finditer(text):
        num_start = m.start("num")
        # skip order/invoice numbers like "#4471"
        if num_start > 0 and text[num_start - 1] == "#":
            continue
        has_marker = bool(m.group("cur") or m.group("k"))
        if require_marker and not has_marker:
            continue
        try:
            val = float(m.group("num").replace(",", ""))
        except ValueError:
            continue
        if m.group("k"):
            val *= 1000
        if val < 50 and not has_marker:
            continue
        return val
    return None


def _parse_budget(budget_field: str, message: str) -> float | None:
    """Prefer the explicit budget field; fall back to a currency-marked amount
    in the message (best-effort — see _money_from)."""
    v = _money_from(budget_field, require_marker=False)
    if v is not None:
        return v
    return _money_from(message, require_marker=True)


def _normalize_urgency(*texts: str) -> str:
    blob = " ".join(t.lower() for t in texts if t)
    if any(w in blob for w in _URGENT_WORDS):
        return "urgent"
    if any(w in blob for w in _SOON_WORDS):
        return "soon"
    if any(w in blob for w in _FLEX_WORDS):
        return "flexible"
    return "unknown"


def normalize(raw: RawLead) -> NormalizedLead:
    email = (raw.email or "").strip().lower()
    phone_norm, phone_valid = _normalize_phone(raw.phone)
    message = (raw.message or "").strip()
    return NormalizedLead(
        lead_id=raw.lead_id,
        name=(raw.name or "").strip(),
        email=email,
        email_valid=_valid_email(email),
        phone=phone_norm,
        phone_valid=phone_valid,
        service_type=(raw.service_type or "").strip(),
        message=message,
        message_len=len(message),
        budget_amount=_parse_budget(raw.budget, raw.message),
        urgency=_normalize_urgency(raw.timeline, raw.message),
        source=(raw.source or "").strip(),
        submitted_at=(raw.submitted_at or "").strip(),
    )
