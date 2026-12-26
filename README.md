# India-AI-Open

Dellivery NDR rescue pilot: a multilingual, chat-first agent that helps COD
customers resolve failed delivery attempts and safely writes the outcome back
to the transport management system (TMS).

## Build status

| Milestone | Status |
| --- | --- |
| Discovery, scope, and delivery roadmap | Complete |
| Application foundation and persistence | Complete |
| Resilient, idempotent TMS integration | Stub tests pass, live check pending |
| Multilingual conversation agent and eval harness | Rule-based flows and offline replay available |
| Shipment timeline and operations console | Planned |
| Deployment, test hooks, and walkthrough | Eval routes available locally |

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

## Local development

Use Python 3.12. From the repository root in PowerShell run

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt pytest
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m uvicorn app.api.main:app --env-file .env.example
```

Check GET /health at http://localhost:8000/health. Startup creates the SQLite
file at DATABASE_PATH. Copy .env.example to .env and change the command to
--env-file .env for private settings. Set EVAL_ENABLED=true in .env to enable the evaluation routes.

## AI usage log

Codex helped revise the reverted FastAPI and SQLite setup and test startup
validation and persistence across restarts.
Codex also implemented the TMS client and mock transport tests. The sandbox
returned HTTP 500 during tenant creation on 26 December.

## Import open NDRs

Set TMS_API_KEY in the shell environment using a sandbox tenant key. Run one poll
from the project root with the same virtual environment as above.

```powershell
.venv/Scripts/python.exe -m app.tms
```

Each poll follows next_page and records one opening event per key and AWB.
Repeated polls skip known shipments. A second failure on the same AWB still
needs a separate event lifecycle. Use a fresh database if you ran the first
foundation commit, which required globally unique AWBs.

Call TMS.write with an imported AWB, outcome, payload and a stable confirmation
ID. After a timeout, replay that same decision. SQLite stores the payload and
key before the request, so replay uses the same key after a restart. A changed
payload needs a new confirmation. Treat the database as private customer data.

Run one process per key. The rolling request limit is shared within a process.
Scheduled polling, recovery of pending actions and customer-facing validation
are still pending.

## Conversation tests

Run one server worker. POST /api/eval/conversations with awb and tms_api_key
to start or resume a shipment. POST /api/eval/conversations/{id}/messages
with text to reply. Both accept JSON. The key stays in process memory.
After restart, repeat the start request to reconnect the stored transcript.
These endpoints are for the sandbox only. Keep the database private because
it contains messages and delivery addresses.

Run `python evaluate.py data/raw/sample_conversations.jsonl` with the pilot
file placed locally. The offline replay matched 300 of 300 supplied examples
after tuning on those same examples. It uses Monday 21 December 2026 and
assumes syntactically valid PINs are serviceable. It checks action selection,
structured fields and basic reply patterns. It does not test live writes,
reminder timing, translation quality or unseen phrasing.

Codex helped implement and test the multilingual rules, evaluation routes
and offline runner. The rules use no external model. Reminders, automated
recovery of failed opt-out writes, the web chat and ops console remain open.
