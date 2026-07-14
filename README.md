# AI Intake Qualifier

**A reproducible lead-intake pipeline with a verification layer.** Turns raw form
submissions into classified, scored, CRM-ready leads — and, crucially, decides
*which* leads are trustworthy enough to auto-route and which a human should see
first.

> An LLM can label a lead. The value is knowing which leads you can **trust** to
> auto-route into your CRM, and which need a human to look before you act. That
> routing decision is this project's whole point — it's made explicit, scored,
> and auditable.

Built by [Jigon Yoo](https://jigonyoo.vercel.app) — data & AI-automation engineer.
Human-first AI: the pipeline does the heavy lifting, a person approves anything
that gets sent.

---

## What it does

```
raw form submission
  → normalize     clean + parse (email/phone validity, budget, urgency)
  → classify      intent + service line  (+ self-assessed confidence)
  → qualify       0–100 lead score + tier (hot / warm / cold / disqualified)
  → summarize     one-line staff summary + a personalized reply draft
  → validate      ← THE GATE: overall confidence + human-review routing
  → outputs       structured.json · qualified_leads.csv · review_queue.csv
```

Every step is a small, legible module. The scoring and classification rules are
**transparent, not a black box** — qualification is a business policy the client
owns and can tune.

## The verification gate (the differentiator)

Most "AI intake" demos stop at "the model labeled it." This one adds the layer
that actually earns trust: for each lead it computes an **overall confidence**
and routes accordingly.

A lead is sent to the **human-review queue** when:

- there's **no reachable contact** (missing/malformed email *and* phone),
- the classifier isn't confident, or the **intent is unclear**,
- the message is **too thin** to act on, or
- it looks like **spam but isn't certain** (a real question buried in a pitch).

Clear, high-confidence spam is auto-filed (no human time wasted). Everything
reachable and unambiguous is auto-routed. **When in doubt, a human looks** — a
missed auto-route costs a click; a wrong one (spam in the CRM, an unreachable
"hot" lead, a misfiled billing complaint) costs trust.

### Sample run (offline, deterministic)

```
Processed 10 leads (mode=offline)
  auto-routed : 6
  need review : 4
------------------------------------------------------------------------
[auto  ] L-1001  hot         score=100 conf=0.81  new_service_inquiry
[auto  ] L-1002  hot         score=100 conf=0.97  new_service_inquiry
[auto  ] L-1003  warm        score= 55 conf=0.91  billing_question
[auto  ] L-1004  disqualified score=  0 conf=0.87  spam
[REVIEW] L-1005  disqualified score=  0 conf=0.15  unclear
          ↳ No valid contact (email or phone) — cannot follow up.; Intent unclear; message too thin.
[REVIEW] L-1006  warm        score= 53 conf=0.57  new_service_inquiry
          ↳ No valid contact (email or phone) — cannot follow up.; Email malformed: 'tom.baker[at]outlook'.
[auto  ] L-1007  disqualified score=  5 conf=0.87  careers_or_vendor
[REVIEW] L-1008  disqualified score=  0 conf=0.69  spam
          ↳ Possible spam but not certain — confirm before discarding.
[auto  ] L-1009  hot         score=100 conf=0.92  new_service_inquiry
[REVIEW] L-1010  warm        score= 53 conf=0.57  new_service_inquiry
          ↳ No valid contact (email or phone) — cannot follow up.; Email malformed: 'not-an-email'.
```

Note L-1006 and L-1010: strong, urgent intent — exactly the leads you must not
drop — but they're **unreachable as submitted** (malformed email, no phone), so a
human is told to chase the contact instead of the system silently failing.

## Run it

Offline mode needs **no API key and no dependencies** (Python 3.9+ stdlib only):

```bash
python run_demo.py
```

Production mode uses OpenAI for classification/summaries (same interface, so the
rest of the pipeline is unchanged). It falls back to the offline rules if no key
is present:

```bash
export OPENAI_API_KEY=sk-...
python run_demo.py --mode openai
```

Outputs land in `sample_output/` (a committed copy is included so you can see
results without running anything).

## Tests

```bash
python -m unittest discover -s tests -v
```

22 tests cover normalization, classification (incl. the ambiguous-spam guard),
scoring, and — most importantly — the routing decisions of the verification gate.

## Design notes & honesty

- **Two backends, one contract.** `mode="offline"` is rule-based and fully
  deterministic (great for testing and for running with zero cost); `mode="openai"`
  swaps in an LLM for classification/summaries. Same `Classification` /
  summary contract either way.
- **The reply is a draft.** The pipeline drafts a first reply; a human approves
  and sends it. Nothing is auto-sent.
- **Rules are legible on purpose.** Lead scoring and classification are simple,
  attributable rules so a client can see *why* a lead is hot/cold and tune the
  policy. Swap in the LLM where nuance helps.
- **Best-effort parsing, stated as such.** Budget detection only trusts amounts
  with a currency or `k` marker, so invoice numbers (`#4471`) and square footage
  (`2,000 sq ft`) aren't misread as budgets.
- **Synthetic data.** `data/sample_leads.json` is hand-written to exercise the
  edge cases (spam, unreachable, ambiguous, thin). Real intake traffic is
  messier — which is exactly why the confidence gate and human-review queue
  exist.

## From no-code hero to reproducible code

This is the code-native sibling of my no-code intake build (form → Make.com →
OpenAI → Google Sheet):

- Live walkthrough (Loom): https://www.loom.com/share/70296fb33bc9496fab540f085fdfd4ca
- Public form template (Tally): https://tally.so/r/obQ8Xx

Same intake logic — classify, qualify, route — now as a versioned, tested Python
pipeline you can drop into any stack and extend per vertical.

## Structure

```
pipeline/
  normalize.py    parse + validate raw fields
  classify.py     intent + service line (offline rules / OpenAI)
  score.py        transparent 0–100 lead scoring
  summarize.py    staff summary + reply draft
  validate.py     the verification gate (confidence + review routing)
  pipeline.py     end-to-end orchestration
  llm.py          optional OpenAI backend (lazy import)
data/             synthetic sample leads
tests/            unit tests (offline, deterministic)
sample_output/    committed example outputs
run_demo.py       CLI
```

## License

MIT — see [LICENSE](LICENSE).
