# India-AI-Open

Dellivery NDR rescue pilot: a multilingual, chat-first agent that helps COD
customers resolve failed delivery attempts and safely writes the outcome back
to the transport management system (TMS).

## Build status

| Milestone | Status |
| --- | --- |
| Discovery, scope, and delivery roadmap | Complete |
| Application foundation and persistence | Complete |
| Resilient, idempotent TMS integration | Planned |
| Multilingual conversation agent and eval harness | Planned |
| Shipment timeline and operations console | Planned |
| Deployment, test hooks, and walkthrough | Planned |

Run and test the foundation with [README.foundation.md](README.foundation.md).

Work is delivered in small, verified milestones. Each completed milestone is
committed and pushed to `main` with its tests and documentation before the next
one starts. See [docs/roadmap.md](docs/roadmap.md) for the sequence and
acceptance gates, and [docs/discovery.md](docs/discovery.md) for the product
scope.

## Architecture target

```text
TMS poller + best-effort webhook
            |
     event intake / dedupe
            |
 conversation orchestrator ---- customer chat web app
       |             |
  safe outcome       | customer/agent messages
 extraction          |
       |             |
       +---- persistent shipment timeline
                       |
                 ops console
```

The TMS poller is the recovery path because webhook delivery can be lost. Every
write is rate-limited and retried safely with a stable idempotency key. Customer
PII from the pilot pack is not committed; keep local source data under
`data/raw/` (ignored by Git).

## Pilot requirements

- Start a conversation for an NDR, in the customer's language.
- Collect and confirm a permitted outcome: re-attempt slot, corrected/serviceable
  address, prepaid switch, or RTO.
- Send no more than one reminder; honor `STOP` immediately.
- Never promise refunds, discounts, or free delivery.
- Make every action visible in a per-shipment timeline and the ops console.
- Keep PII out of third-party AI prompts and application logs.
- Expose the required `/api/eval/conversations` hooks only when enabled by an
  environment flag.

## Source brief

The local pilot pack is intentionally not checked in because it contains
customer data. It includes the client brief, kick-off transcript, 2,000 NDRs,
and 300 labeled conversations. The mock TMS documentation is at
<https://d2fx6o52qv8n2b.cloudfront.net/>.
