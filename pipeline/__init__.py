"""AI Intake Qualifier — a reproducible lead-intake pipeline with a verification layer.

An LLM can label a lead. The value is knowing *which* leads you can trust to
auto-route into your CRM and which need a human to look first. This package makes
that decision explicit: every lead gets a confidence score and is routed to
auto-process or a human-review queue.
"""

from .schema import RawLead, NormalizedLead, QualifiedLead, ValidationResult
from .pipeline import process_lead, process_batch

__all__ = [
    "RawLead",
    "NormalizedLead",
    "QualifiedLead",
    "ValidationResult",
    "process_lead",
    "process_batch",
]
