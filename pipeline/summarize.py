"""Step 4 — one-line staff summary + a personalized reply draft.

Offline: deterministic templates (good enough to route + draft). Production:
OpenAI for natural phrasing. A human always approves/sends the reply — the
pipeline drafts, it does not autosend.
"""
from __future__ import annotations

from .schema import NormalizedLead, Classification
from . import llm


def summarize_offline(lead: NormalizedLead, cls: Classification, tier: str) -> tuple[str, str]:
    name = lead.name or "There"
    svc = lead.service_type or cls.service_line.replace("_", " ")
    urg = "" if lead.urgency in ("unknown",) else f", {lead.urgency}"

    summary = (
        f"[{tier.upper()}] {cls.category.replace('_', ' ')} — "
        f"{svc or 'unspecified'}{urg}"
        + (f", ~{int(lead.budget_amount)} budget" if lead.budget_amount else "")
        + (f", {lead.email}" if lead.email_valid else " (no valid email)")
    )

    if cls.category == "spam":
        reply = ""  # don't draft replies to spam
    elif cls.category == "new_service_inquiry":
        reply = (
            f"Hi {name}, thanks for reaching out about {svc or 'our services'}. "
            "I'd love to help — could you share a couple of details (timing and what "
            "you're hoping for) so I can point you to the right option? "
            "Happy to hop on a quick call as well."
        )
    elif cls.category == "billing_question":
        reply = (
            f"Hi {name}, thanks for flagging this. I'm looking into your billing "
            "question now and will follow up shortly with details. If you have an "
            "invoice or order number handy, that will speed things up."
        )
    elif cls.category == "existing_client":
        reply = (
            f"Hi {name}, good to hear from you. I've pulled up your request and "
            "will get back to you shortly to sort it out."
        )
    else:
        reply = (
            f"Hi {name}, thanks for your message — I want to make sure it reaches "
            "the right person, so I'll review and follow up soon."
        )
    return summary, reply


_LLM_SYSTEM = (
    "You write for a small-business intake desk. Given a lead, produce JSON with "
    "keys: summary (one factual line for staff, <=140 chars) and suggested_reply "
    "(a warm, concise first reply a human will review before sending; empty string "
    "if the lead is spam). Never invent facts not present in the lead."
)


def summarize_llm(lead: NormalizedLead, cls: Classification, tier: str) -> tuple[str, str]:
    user = (
        f"tier: {tier}\ncategory: {cls.category}\nname: {lead.name}\n"
        f"service_type: {lead.service_type}\nmessage: {lead.message}\n"
        f"urgency: {lead.urgency}\nbudget: {lead.budget_amount}"
    )
    data = llm.complete_json(_LLM_SYSTEM, user)
    return str(data.get("summary", "")), str(data.get("suggested_reply", ""))


def summarize(lead: NormalizedLead, cls: Classification, tier: str,
              mode: str = "offline") -> tuple[str, str]:
    if mode == "openai":
        try:
            return summarize_llm(lead, cls, tier)
        except llm.LLMUnavailable:
            return summarize_offline(lead, cls, tier)
    return summarize_offline(lead, cls, tier)
