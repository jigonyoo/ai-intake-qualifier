"""Step 3 — qualify the lead (0..100 score + tier).

Transparent, explainable scoring: every point is attributable to a signal, so a
sales lead can see *why* a lead is hot or cold. This is deliberately rule-based
(not a black box) — qualification logic is a business policy the client owns.
"""
from __future__ import annotations

from .schema import NormalizedLead, Classification

# Weights are intentionally simple and legible. Tune per client.
_URGENCY_POINTS = {"urgent": 25, "soon": 18, "flexible": 8, "unknown": 5}


def score_lead(lead: NormalizedLead, cls: Classification) -> tuple[int, str, dict]:
    """Return (score 0..100, tier, signals-breakdown)."""
    signals: dict[str, int] = {}

    # Disqualifiers first.
    if cls.category == "spam":
        return 0, "disqualified", {"spam": True}
    if cls.category in ("careers_or_vendor",):
        return 5, "disqualified", {"not_a_buyer": True}

    # Contactability (can we even reach them?)
    if lead.email_valid:
        signals["valid_email"] = 20
    if lead.phone_valid:
        signals["valid_phone"] = 15
    if not lead.email_valid and not lead.phone_valid:
        signals["no_reachable_contact"] = -10

    # Intent strength
    if cls.category == "new_service_inquiry":
        signals["new_inquiry"] = 20
    elif cls.category == "existing_client":
        signals["existing_client"] = 10
    elif cls.category == "billing_question":
        signals["billing"] = 8

    # Clarity of need
    if lead.service_type:
        signals["named_service"] = 8
    if lead.message_len >= 40:
        signals["detailed_message"] = 10
    elif lead.message_len < 10:
        signals["thin_message"] = -5

    # Urgency
    signals["urgency"] = _URGENCY_POINTS.get(lead.urgency, 5)

    # Budget signal
    if lead.budget_amount is not None:
        signals["has_budget"] = 12

    raw = sum(signals.values())
    score = max(0, min(100, raw))

    if score >= 70:
        tier = "hot"
    elif score >= 45:
        tier = "warm"
    elif score >= 20:
        tier = "cold"
    else:
        tier = "disqualified"

    return score, tier, signals
