# Delivery roadmap

This plan turns the hackathon brief into reviewable increments. Each milestone
must pass its checks, be committed, and be pushed to GitHub before the next
milestone begins. Do not commit the raw pilot pack or secrets.

## Milestones and acceptance gates

1. **Discovery and scope — complete**
   - Publish the user/workflow, targets, scope, non-scope, and risks in
     `docs/discovery.md` (maximum two pages).
   - Record the architecture and staged acceptance gates.
   - Keep raw pilot data and credentials out of Git.

2. **Application foundation**
   - Establish the backend, configuration, persistence, health endpoint, and
     local run/test instructions.
   - Add migrations/schema for shipments, conversations, messages, actions,
     opt-outs, and timeline events.
   - Validate startup, persistence, and configuration failures explicitly.

3. **TMS integration**
   - Implement authentication, pagination, a shared 30-requests/minute limiter,
     bounded retries/backoff for transient errors, and `Retry-After` handling.
   - Persist idempotency keys for each logical write; cover a lost-success
     response without double-booking.
   - Test NDR polling, shipment reads, pincode serviceability, and all outcome
     write-backs against a stub, then verify the sandbox contract.

4. **Conversation agent**
   - Implement the NDR reason flows and English/Hinglish/Hindi/Tamil responses.
   - Collect and validate a delivery slot, full corrected address/landmark and
     serviceable pincode, prepaid consent, or refusal/RTO.
   - Confirm only after successful write-back; handle abuse, ambiguity, one
     reminder, and `STOP`.
   - Add focused tests for state transitions, language/script, and unsafe
     requests; keep PII masked at model/log boundaries.

5. **Timeline and ops console**
   - Record an append-only per-shipment timeline, including retries and human
     actions.
   - Build the live case list, filters, transcript, human takeover, and the
     agreed metrics.
   - Test that operator actions and agent actions share the same audit trail.

6. **Evaluation and deployment**
   - Add the exact opt-in evaluation endpoints:
     `POST /api/eval/conversations` and
     `POST /api/eval/conversations/{id}/messages`.
   - Run the 300 labeled sample conversations locally; report outcome accuracy
     by language/reason and disclose unsupported or ambiguous cases.
   - Add deployment configuration, smoke tests, and a walkthrough covering a
     wrong reschedule, scoping trade-offs, and week-one measures.

## Target repository layout

```text
app/
  api/             HTTP routes, webhooks, health, and gated eval endpoints
  agent/           conversation state machine, language templates, policies
  tms/             authenticated client, limiter, retries, idempotent writes
  storage/         persistence models, repositories, and timeline
  ops/              operator-facing queue and conversation actions
tests/
  unit/            policies, state transitions, masking, and metrics
  integration/     TMS contract, retry/idempotency, API and persistence
  eval/            local-only labeled conversation evaluation runner
docs/
  discovery.md
  roadmap.md
data/
  raw/              local-only pilot inputs; ignored by Git
```

The implementation may adjust this layout to match the selected framework, but
the acceptance gates and public evaluation contract remain fixed.
