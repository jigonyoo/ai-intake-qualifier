"""Typed data structures for the intake pipeline.

Plain dataclasses (no pydantic) so the offline path has zero third-party
dependencies and stays trivially testable.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Optional


# Categories the classifier can assign. "spam" and "unclear" are first-class
# outcomes, not errors — routing them correctly is the whole point.
CATEGORIES = [
    "new_service_inquiry",
    "existing_client",
    "billing_question",
    "careers_or_vendor",
    "spam",
    "unclear",
]

# Lead qualification tiers.
TIERS = ["hot", "warm", "cold", "disqualified"]


@dataclass
class RawLead:
    """Whatever the intake form / channel actually sent us (untrusted)."""
    lead_id: str
    submitted_at: str = ""
    name: str = ""
    email: str = ""
    phone: str = ""
    service_type: str = ""      # free text the person picked/typed
    message: str = ""           # free text body
    budget: str = ""            # free text, may be empty
    timeline: str = ""          # free text, e.g. "asap", "next month"
    source: str = ""            # where the lead came from
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RawLead":
        known = {f for f in cls.__dataclass_fields__ if f != "raw"}
        kwargs = {k: d.get(k, "") for k in known if k != "lead_id"}
        kwargs["lead_id"] = str(d.get("lead_id") or d.get("id") or "")
        kwargs["raw"] = d
        return cls(**kwargs)


@dataclass
class NormalizedLead:
    """Cleaned + parsed fields derived from a RawLead."""
    lead_id: str
    name: str
    email: str
    email_valid: bool
    phone: str
    phone_valid: bool
    service_type: str
    message: str
    message_len: int
    budget_amount: Optional[float]   # parsed number if we could find one
    urgency: str                     # normalized: "urgent" | "soon" | "flexible" | "unknown"
    source: str
    submitted_at: str


@dataclass
class Classification:
    category: str
    service_line: str
    confidence: float                # 0..1, model/rule self-assessed
    rationale: str


@dataclass
class ValidationResult:
    """The verification layer's verdict on whether this lead is trustworthy
    enough to auto-process, or must be seen by a human first."""
    confidence: float                # 0..1 overall pipeline confidence
    needs_review: bool
    reasons: list[str] = field(default_factory=list)   # why it was flagged
    checks: dict[str, bool] = field(default_factory=dict)


@dataclass
class QualifiedLead:
    """The fully-processed lead: classification + score + summary + verdict."""
    lead_id: str
    category: str
    service_line: str
    tier: str
    score: int                       # 0..100 lead-qualification score
    summary: str                     # one line for staff
    suggested_reply: str             # personalized draft (human approves/sends)
    classification_confidence: float
    validation: ValidationResult
    normalized: NormalizedLead
    signals: dict[str, Any] = field(default_factory=dict)

    def to_row(self) -> dict[str, Any]:
        """Flat, CRM-friendly row (no nested objects)."""
        return {
            "lead_id": self.lead_id,
            "name": self.normalized.name,
            "email": self.normalized.email,
            "phone": self.normalized.phone,
            "category": self.category,
            "service_line": self.service_line,
            "tier": self.tier,
            "score": self.score,
            "confidence": round(self.validation.confidence, 3),
            "needs_review": self.validation.needs_review,
            "urgency": self.normalized.urgency,
            "budget_amount": self.normalized.budget_amount,
            "summary": self.summary,
            "review_reasons": "; ".join(self.validation.reasons),
        }

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d
