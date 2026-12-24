# Dellivery NDR rescue pilot — discovery

## Users and current workflow

- **COD customer:** missed a delivery and needs to resolve it in English,
  Hinglish, Hindi, or Tamil.
- **NDR desk (40 people, Gurugram):** calls from a spreadsheet, reaches about
  35% of customers, and often calls after return processing starts. It needs a
  live queue, conversation context, and human takeover.
- **Courier/TMS team:** needs one timely, accurate shipment outcome; duplicate
  re-attempts can penalize couriers.
- **Brand operations:** needs fewer returns and measurable recovery, without
  unauthorized promises.

About 18% of COD orders fail on the first attempt. Unresolved NDRs can become
returns-to-origin (RTO), costing brands ₹150–₹200 each. Pilot-brand RTO is
currently 31%.

## Targets and measures

Within four weeks, reduce pilot-brand RTO from **31% to below 24%**, achieve
**over 70% re-attempt success**, and keep **median resolution under two hours**.
The operational target is customer contact within 30 minutes of failure.

- **Contacted:** NDRs with a customer reply / eligible NDRs. Report delivery
  attempts separately.
- **Resolved:** confirmed customer outcome with successful TMS write-back.
- **Rescued:** resolved shipment not subsequently marked RTO. Measure
  re-attempt success only after courier outcome is available.
- **Time to resolve:** NDR creation to confirmed outcome; report median and
  sample count.
- **Cost per rescued shipment:** measured pilot operating cost / rescued
  shipments; show inputs and do not report an estimate as an actual.

Compare RTO rates over the same eligible cohort. Break outcomes down by reason;
a chat or attempted write alone is not a rescue.

## Scope

1. Poll the paginated TMS feed as the reliable intake path; use webhooks as a
   low-latency hint and deduplicate both.
2. Start a language-matched chat for unreachable, address issue,
   future-delivery, COD-not-ready, and refusal NDRs.
3. Collect a valid delivery date/slot, corrected address plus landmark and
   serviceable pincode, prepaid consent, or confirmed RTO. Confirm only after
   the TMS write succeeds.
4. Send at most one reminder. Then queue the case for operations. Close
   politely on refusal or abuse. Persist `STOP` opt-out immediately and block
   all later outbound messages.
5. Record messages, decisions, TMS attempts/results, reminder, opt-out, and
   takeover in a per-shipment timeline.
6. Provide a filtered ops queue, conversation view, human takeover, and the
   contacted/resolved/rescued/time-to-resolve metrics.
7. Expose the required evaluation endpoints only behind an environment flag.

## Out of scope

- Production WhatsApp, voice calls, or live courier dispatch; the pilot channel
  is a web chat.
- Refunds, discounts, free delivery, or commercial negotiation.
- Re-attempts outside today to three days ahead, on Sundays, or outside the
  supported slots.
- Arguing about disputed orders. Close a clear refusal as RTO; send ambiguous
  cases to human review.
- Sending unmasked customer PII to third-party AI, analytics, or logs.

## Risks and controls

- **TMS instability and 30 requests/minute/key:** shared rate limiter, bounded
  retry/backoff, honor `Retry-After`, and expose exhausted failures.
- **Lost response after successful write:** persist and reuse one idempotency
  key per logical shipment action; test that retries cannot double-book.
- **Dropped webhooks:** polling remains authoritative.
- **Invalid pincode or slot:** check pincode serviceability and enforce date,
  Sunday, and slot rules before writing.
- **Sensitive pilot data:** keep raw files out of Git; minimize stored fields,
  mask PII before any model boundary, and redact logs.
- **Abuse, ambiguity, or unsafe promises:** constrain actions, hand off unclear
  cases, close politely, and never claim an unconfirmed write succeeded.
- **Reminder/opt-out errors:** allow one durable reminder maximum; opt-out must
  suppress all subsequent messages.
- **Offline data may not predict live results:** label evaluation metrics
  separately and measure courier outcomes during the pilot.
