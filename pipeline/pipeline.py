"""End-to-end orchestration.

raw form dict
  -> normalize
  -> classify (intent + service line)
  -> score (qualify: 0..100 + tier)
  -> summarize (staff line + reply draft)
  -> validate (confidence + human-review routing)  <-- the gate
  -> QualifiedLead

Two backends via `mode`: "offline" (deterministic, zero deps) or "openai".
"""
from __future__ import annotations

from typing import Any

from .schema import RawLead, QualifiedLead
from .normalize import normalize
from .classify import classify
from .score import score_lead
from .summarize import summarize
from .validate import validate


def process_lead(raw_input: dict[str, Any] | RawLead, mode: str = "offline") -> QualifiedLead:
    raw = raw_input if isinstance(raw_input, RawLead) else RawLead.from_dict(raw_input)

    normalized = normalize(raw)
    cls = classify(normalized, mode=mode)
    score, tier, signals = score_lead(normalized, cls)
    summary, reply = summarize(normalized, cls, tier, mode=mode)
    validation = validate(normalized, cls, tier)

    return QualifiedLead(
        lead_id=normalized.lead_id,
        category=cls.category,
        service_line=cls.service_line,
        tier=tier,
        score=score,
        summary=summary,
        suggested_reply=reply,
        classification_confidence=cls.confidence,
        validation=validation,
        normalized=normalized,
        signals=signals,
    )


def process_batch(rows: list[dict[str, Any]], mode: str = "offline") -> list[QualifiedLead]:
    return [process_lead(r, mode=mode) for r in rows]
