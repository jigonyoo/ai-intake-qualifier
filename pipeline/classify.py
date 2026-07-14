"""Step 2 — classify intent + service line.

Offline: transparent keyword rules that also emit a self-assessed confidence
(how strongly the text matched). Production: same contract via OpenAI JSON mode.
Both return a Classification, so the rest of the pipeline is backend-agnostic.
"""
from __future__ import annotations

from .schema import NormalizedLead, Classification
from . import llm

# service_line keyword map (generic SMB services; extend per client vertical)
_SERVICE_LINES = {
    "home_care": ["home care", "homecare", "caregiver", "elderly", "senior", "in-home", "nursing", "parents", "grandparent"],
    "cleaning": ["cleaning", "clean", "housekeeping", "maid"],
    "legal": ["legal", "lawyer", "attorney", "law firm", "contract review"],
    "dental_medical": ["dental", "dentist", "clinic", "appointment", "patient"],
    "home_services": ["plumbing", "hvac", "roofing", "landscaping", "handyman", "renovation", "remodel"],
    "marketing_web": ["website", "seo", "marketing", "ads", "automation", "crm"],
}

_SPAM_SIGNALS = ["seo services", "rank #1", "guaranteed traffic", "buy followers",
                 "crypto", "investment opportunity", "click here", "http://", "https://",
                 "backlinks", "bit.ly", "make money", "work from home"]

_BILLING_SIGNALS = ["invoice", "refund", "overcharged", "my bill", "payment failed",
                    "charged twice", "receipt", "billing"]

_EXISTING_SIGNALS = ["my account", "already a client", "existing customer",
                     "my appointment", "reschedule", "current service", "account number"]

_VENDOR_CAREER_SIGNALS = ["resume", "cv", "job application", "hiring", "partnership",
                          "vendor", "wholesale", "collaborat", "apply for"]

_INQUIRY_SIGNALS = ["quote", "pricing", "how much", "interested", "need help",
                    "looking for", "can you", "do you", "book", "schedule", "request"]


def _score_keywords(blob: str, words: list[str]) -> int:
    return sum(1 for w in words if w in blob)


def classify_offline(lead: NormalizedLead) -> Classification:
    blob = f"{lead.service_type} {lead.message}".lower()

    # detect service line (highest keyword match wins)
    best_line, best_hits = "general", 0
    for line, words in _SERVICE_LINES.items():
        hits = _score_keywords(blob, words)
        if hits > best_hits:
            best_line, best_hits = line, hits

    spam = _score_keywords(blob, _SPAM_SIGNALS)
    billing = _score_keywords(blob, _BILLING_SIGNALS)
    existing = _score_keywords(blob, _EXISTING_SIGNALS)
    vendor = _score_keywords(blob, _VENDOR_CAREER_SIGNALS)
    inquiry = _score_keywords(blob, _INQUIRY_SIGNALS)

    scores = {
        "spam": spam * 2,                         # spam signals are strong
        "billing_question": billing,
        "existing_client": existing,
        "careers_or_vendor": vendor,
        "new_service_inquiry": inquiry + (1 if best_hits else 0),
    }
    category = max(scores, key=scores.get)
    top = scores[category]

    if top == 0:
        # nothing matched — genuinely unclear, low confidence, needs a human
        return Classification(
            category="unclear",
            service_line=best_line if best_hits else "unknown",
            confidence=0.25,
            rationale="No strong intent keywords matched; needs human read.",
        )

    # confidence: reward a clear margin over the runner-up (ambiguity -> low).
    ordered = sorted(scores.values(), reverse=True)
    margin = ordered[0] - (ordered[1] if len(ordered) > 1 else 0)
    confidence = min(0.95, 0.5 + 0.12 * margin + 0.06 * top)
    rationale = f"Matched {top} '{category}' signal(s); service_line='{best_line}'."

    # Ambiguity guard: spam text that also carries a genuine inquiry (a real
    # question buried in a pitch) is exactly what a human should eyeball, not
    # something to auto-discard. Cap confidence so the gate routes it to review.
    if category == "spam" and inquiry >= 2:
        confidence = min(confidence, 0.55)
        rationale += " Contains inquiry signals too — ambiguous, flag for human."

    return Classification(
        category=category,
        service_line=best_line if best_hits else "general",
        confidence=round(confidence, 3),
        rationale=rationale,
    )


_LLM_SYSTEM = (
    "You are an intake classifier for a small-business service company. "
    "Classify the lead into exactly one category and a service line, and give a "
    "calibrated confidence in [0,1]. Respond ONLY as JSON with keys: "
    f"category (one of {['new_service_inquiry','existing_client','billing_question','careers_or_vendor','spam','unclear']}), "
    "service_line (short slug), confidence (number), rationale (short string)."
)


def classify_llm(lead: NormalizedLead) -> Classification:
    user = (
        f"service_type: {lead.service_type}\n"
        f"message: {lead.message}\n"
        f"source: {lead.source}"
    )
    data = llm.complete_json(_LLM_SYSTEM, user)
    return Classification(
        category=str(data.get("category", "unclear")),
        service_line=str(data.get("service_line", "unknown")),
        confidence=float(data.get("confidence", 0.5)),
        rationale=str(data.get("rationale", "")),
    )


def classify(lead: NormalizedLead, mode: str = "offline") -> Classification:
    if mode == "openai":
        try:
            return classify_llm(lead)
        except llm.LLMUnavailable:
            # graceful fallback keeps the pipeline running without a key
            return classify_offline(lead)
    return classify_offline(lead)
