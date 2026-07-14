"""Unit tests for the AI Intake Qualifier pipeline (offline, deterministic).

Run:  python -m unittest discover -s tests -v
"""
import json
import unittest
from pathlib import Path

from pipeline.schema import RawLead
from pipeline.normalize import normalize
from pipeline.classify import classify_offline
from pipeline.score import score_lead
from pipeline.validate import validate, REVIEW_THRESHOLD
from pipeline import process_lead, process_batch


def _norm(**kw):
    return normalize(RawLead.from_dict({"lead_id": "T", **kw}))


class TestNormalize(unittest.TestCase):
    def test_email_validity(self):
        self.assertTrue(_norm(email="a@b.com").email_valid)
        self.assertFalse(_norm(email="not-an-email").email_valid)
        self.assertFalse(_norm(email="tom[at]outlook").email_valid)

    def test_phone_parsing(self):
        n = _norm(phone="(415) 555-0192")
        self.assertEqual(n.phone, "4155550192")
        self.assertTrue(n.phone_valid)
        self.assertFalse(_norm(phone="abc").phone_valid)

    def test_budget_parsing(self):
        self.assertEqual(_norm(budget="$1,500/month").budget_amount, 1500.0)
        self.assertEqual(_norm(message="around 2k please").budget_amount, 2000.0)
        # a bare small number with no currency/k is ignored
        self.assertIsNone(_norm(message="2 parents need help").budget_amount)

    def test_urgency(self):
        self.assertEqual(_norm(timeline="asap").urgency, "urgent")
        self.assertEqual(_norm(message="this week please").urgency, "soon")
        self.assertEqual(_norm(message="no rush at all").urgency, "flexible")
        self.assertEqual(_norm(message="hello").urgency, "unknown")


class TestClassify(unittest.TestCase):
    def test_spam(self):
        c = classify_offline(_norm(message="Buy backlinks, rank #1, click here http://x"))
        self.assertEqual(c.category, "spam")

    def test_new_inquiry(self):
        c = classify_offline(_norm(service_type="cleaning",
                                   message="Looking for a quote, interested, can you help?"))
        self.assertEqual(c.category, "new_service_inquiry")

    def test_billing(self):
        c = classify_offline(_norm(message="I was charged twice on my invoice, need a refund"))
        self.assertEqual(c.category, "billing_question")

    def test_unclear_is_low_confidence(self):
        c = classify_offline(_norm(message="hi"))
        self.assertEqual(c.category, "unclear")
        self.assertLess(c.confidence, REVIEW_THRESHOLD)

    def test_ambiguous_spam_is_capped(self):
        # spam signals + a genuine question -> confidence capped so it gets reviewed
        c = classify_offline(_norm(
            message="Great crypto investment opportunity, but do you do bookkeeping automation? Interested if so."))
        self.assertEqual(c.category, "spam")
        self.assertLessEqual(c.confidence, 0.6)


class TestScore(unittest.TestCase):
    def test_spam_scores_zero(self):
        n = _norm(message="crypto investment click here http://x")
        c = classify_offline(n)
        score, tier, _ = score_lead(n, c)
        self.assertEqual(score, 0)
        self.assertEqual(tier, "disqualified")

    def test_hot_lead(self):
        n = _norm(email="a@b.com", phone="212-555-0100",
                  service_type="home care",
                  message="Need a caregiver for my mother, urgent, budget $1500",
                  timeline="asap", budget="$1500")
        c = classify_offline(n)
        score, tier, _ = score_lead(n, c)
        self.assertGreaterEqual(score, 70)
        self.assertEqual(tier, "hot")

    def test_no_contact_penalized(self):
        with_contact = _norm(email="a@b.com", service_type="cleaning",
                             message="interested in a quote please")
        without = _norm(service_type="cleaning", message="interested in a quote please")
        c1 = classify_offline(with_contact)
        c2 = classify_offline(without)
        s1, _, _ = score_lead(with_contact, c1)
        s2, _, _ = score_lead(without, c2)
        self.assertGreater(s1, s2)


class TestValidationGate(unittest.TestCase):
    def test_no_contact_routes_to_review(self):
        n = _norm(service_type="roof repair", message="need a quote urgently please")
        c = classify_offline(n)
        _, tier, _ = score_lead(n, c)
        v = validate(n, c, tier)
        self.assertTrue(v.needs_review)
        self.assertTrue(any("contact" in r.lower() for r in v.reasons))

    def test_unclear_routes_to_review(self):
        n = _norm(message="hi")
        c = classify_offline(n)
        _, tier, _ = score_lead(n, c)
        v = validate(n, c, tier)
        self.assertTrue(v.needs_review)

    def test_clear_spam_autofiled(self):
        n = _norm(message="rank #1 guaranteed traffic buy backlinks click here http://x make money")
        c = classify_offline(n)
        _, tier, _ = score_lead(n, c)
        v = validate(n, c, tier)
        self.assertFalse(v.needs_review)  # high-confidence spam is auto-filed

    def test_good_lead_auto_routed(self):
        n = _norm(email="a@b.com", phone="212-555-0100", service_type="office cleaning",
                  message="Looking for weekly cleaning, please send pricing this week")
        c = classify_offline(n)
        _, tier, _ = score_lead(n, c)
        v = validate(n, c, tier)
        self.assertFalse(v.needs_review)
        self.assertGreaterEqual(v.confidence, REVIEW_THRESHOLD)


class TestEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads((Path(__file__).resolve().parents[1] / "data" / "sample_leads.json").read_text())
        cls.results = process_batch(data)
        cls.by_id = {q.lead_id: q for q in cls.results}

    def test_all_processed(self):
        self.assertEqual(len(self.results), 10)

    def test_reachable_hot_lead_auto(self):
        q = self.by_id["L-1001"]
        self.assertEqual(q.tier, "hot")
        self.assertFalse(q.validation.needs_review)
        self.assertTrue(q.suggested_reply)  # a draft was generated

    def test_unreachable_lead_reviewed(self):
        # strong intent but malformed email + no phone -> human review
        self.assertTrue(self.by_id["L-1006"].validation.needs_review)
        self.assertTrue(self.by_id["L-1010"].validation.needs_review)

    def test_ambiguous_spam_reviewed_but_pure_spam_auto(self):
        self.assertTrue(self.by_id["L-1008"].validation.needs_review)   # mixed
        self.assertFalse(self.by_id["L-1004"].validation.needs_review)  # pure spam

    def test_no_reply_drafted_for_spam(self):
        self.assertEqual(self.by_id["L-1004"].suggested_reply, "")

    def test_row_is_flat_and_crm_ready(self):
        row = self.by_id["L-1001"].to_row()
        for v in row.values():
            self.assertNotIsInstance(v, (dict, list))


if __name__ == "__main__":
    unittest.main(verbosity=2)
