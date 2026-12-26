# NDR rescue architecture

```text
Vercel static desk + customer chat
               | HTTPS
               v
         Render / FastAPI <--- flagged evaluation routes
           |          |
        SQLite    language rules + confirmation
           ^          |
           |          v
      poller <---- TMS client ----> sandbox
```

## Data and isolation

Each shipment belongs to a key fingerprint and AWB. Conversations link a
shipment to messages and a JSON draft in chat_context. The operator sees
message references, reminder and takeover events, attempts and outcomes
from timeline_events. A unique reminder row and a shipment opt_outs row
survive restarts on a persistent disk. An opaque chat link grants access to
one conversation. Treat the entire link as confidential.

The public demo uses random browser workspaces with synthetic shipments
and simulated writes. Live operators supply a shared token. Sandbox keys
for evaluation remain in worker memory. The live key is a server secret.
No transcripts go to external language models. SQLite stores unmasked
message content and action details for authorized review.

## Failures and trade-offs

Run one worker. Per-shipment locks serialize customer and operator changes.
A rolling limiter caps requests per key. Polling starts at boot and repeats
five minutes after each scan. Repeated AWBs reuse the existing conversation.
A new NDR cycle on the same AWB needs a separate lifecycle before rollout.

The agent checks dates in IST and looks up PINs before requesting consent.
It stores a pending action before sending a write. A lost response reuses
the same idempotency key. If retries fail, the customer can repeat the
confirmation. STOP blocks outgoing messages locally before the network
call. Failed opt-outs retry every five minutes while credentials are available.

The reminder job runs every 15 seconds while the service is awake. One
interval without a reply triggers a reminder. A second interval routes the
case to the desk. The web chat reads messages on demand. There is no SMS,
push notification or production WhatsApp delivery.

## Operational review

For a disputed reschedule, locate the AWB, compare the requested day in IST,
the confirmation, write attempts and the courier timeline. Take over any
open chat and coordinate correction with dispatch before booking again.
Track contact, opt-out, correction and duplicate rates in week one. The
dashboard measures elapsed time from import and provisional rescue based on
confirmed actions. Reconcile with final courier delivery and RTO data before
claiming savings. A production rollout also needs individual operator
accounts, link expiry, retention limits and a durable shared work queue.
