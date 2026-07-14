"""Step 5 — the verification gate (the differentiator).

Anyone can have an LLM label a lead. The value is deciding *which* leads are
trustworthy enough to auto-route into the CRM and which a human must see first.
This module makes that call explicit and auditable: an overall confidence score,
a needs_review flag, and human-readable reasons for every flag.

Design choice: when in doubt, route to a human. A missed auto-route costs a
click; a wrong auto-route (spam in the CRM, unreachable "hot" lead, misfiled
billing complaint) costs trust.
"""
from __future__ import annotations

from .schema import NormalizedLead, Classification, ValidationResult

# Below this overall confidence, a human reviews before the lead is acted on.
REVIEW_THRESHOLD = 0.60
# Classifier self-confidence below this is treated as "not sure".
MIN_CLASS_CONFIDENCE = 0.55


def validate(lead: NormalizedLead, cls: Classification, tier: str) -> ValidationResult:
    reasons: list[str] = []
    checks: dict[str, bool] = {}

    # --- individual checks -------------------------------------------------
    has_contact = lead.email_valid or lead.phone_valid
    checks["reachable_contact"] = has_contact
    if not has_contact:
        reasons.append("No valid contact (email or phone) — cannot follow up.")

    checks["email_valid"] = lead.email_valid
    if lead.email and not lead.email_valid:
        reasons.append(f"Email present but malformed: '{lead.email}'.")

    class_confident = cls.confidence >= MIN_CLASS_CONFIDENCE
    checks["classification_confident"] = class_confident
    if not class_confident:
        reasons.append(
            f"Low classification confidence ({cls.confidence:.2f}) for "
            f"category '{cls.category}'."
        )

    category_known = cls.category != "unclear"
    checks["category_known"] = category_known
    if not category_known:
        reasons.append("Intent unclear from the message.")

    has_content = lead.message_len >= 10 or bool(lead.service_type)
    checks["has_content"] = has_content
    if not has_content:
        reasons.append("Message too thin to act on confidently.")

    # --- overall confidence -----------------------------------------------
    # Blend: classifier self-confidence (60%) + completeness/contactability (40%).
    completeness = 0.0
    completeness += 0.5 if has_contact else 0.0
    completeness += 0.25 if has_content else 0.0
    completeness += 0.15 if lead.service_type else 0.0
    completeness += 0.10 if lead.budget_amount is not None else 0.0
    completeness = min(1.0, completeness)

    confidence = round(0.6 * cls.confidence + 0.4 * completeness, 3)

    # --- routing decision --------------------------------------------------
    needs_review = False
    if confidence < REVIEW_THRESHOLD:
        needs_review = True
    if not has_contact:
        needs_review = True
    if not category_known:
        needs_review = True
    # Spam that the classifier is unsure about should be eyeballed, not auto-filed.
    if cls.category == "spam" and cls.confidence < 0.7:
        needs_review = True
        reasons.append("Possible spam but not certain — confirm before discarding.")

    # Clear, high-confidence spam is auto-filed (no human time needed).
    if cls.category == "spam" and cls.confidence >= 0.7:
        needs_review = False
        reasons = ["Classified as spam with high confidence — auto-filed."]

    return ValidationResult(
        confidence=confidence,
        needs_review=needs_review,
        reasons=reasons,
        checks=checks,
    )
