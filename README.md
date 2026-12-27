# Dellivery NDR rescue

[Open the desk](https://india-ai-open-rho.vercel.app) · [Direct Render desk](https://india-ai-open-3q8y.onrender.com/desk) | [Backend health](https://india-ai-open-3q8y.onrender.com/health) · [Architecture](ARCHITECTURE.md) · [Discovery](docs/discovery.md)

The public demo needs no login. Select a shipment and open **Try customer chat**.
Send "Pay online" and confirm. Return to the desk to see the write in the
timeline. Try **Take over** on another shipment. Demo changes are simulated
and isolated by browser. Use only synthetic data in the demo.

The pilot supports English, Hinglish, Hindi and Tamil using local rules.
It can reschedule, collect an address and landmark, check a PIN, switch to
prepaid, confirm a return, decline commercial requests and process STOP.
It cannot send actual payment links. Unseen phrasing may need an operator.

## Run locally

Python 3.12 and Node 20+ are sufficient. In PowerShell from the repository root

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt pytest
.venv/Scripts/python.exe -m pytest -q
$env:FRONTEND_ORIGIN="http://localhost:3000"
$env:EVAL_ENABLED="true"
.venv/Scripts/python.exe -m uvicorn app.api.main:app --no-access-log
```

In a second terminal

```powershell
$env:VITE_API_URL="http://localhost:8000"
node build.mjs
.venv/Scripts/python.exe -m http.server 3000 --directory dist
```

Open http://localhost:3000. Use a fresh SQLite file if running a database
from the first foundation commit. Keep raw samples, tokens and databases
out of Git. See [.env.example](.env.example) for server settings.

## Deployment

Vercel uses the repository root and vercel.json. Vercel forwards /api requests to Render using the rewrite in vercel.json.
Local static builds use VITE_API_URL. If the Render hostname changes,
update the rewrite destination as well.
No secret belongs in the frontend. Redeploy after environment changes.

Render uses one Python worker. Build with `pip install -r requirements.txt`.
Start with `uvicorn app.api.main:app --host 0.0.0.0 --port $PORT --no-access-log`.
Use /health. Set FRONTEND_ORIGIN to the exact frontend origin without a
trailing slash. The production Vercel origin above is the default.
Set EVAL_ENABLED=true for evaluation. Keep a persistent disk mounted at
/var/data with DATABASE_PATH=/var/data/dellivery.db and use an always-on
instance for continuous polling. Local ephemeral data can disappear.

Live sign-in requires two Render secrets. Set OPS_TOKEN to an independently
generated random token and enter that value at **Live sign in**. Set
TMS_API_KEY to the api_key returned by the [sandbox](https://d2fx6o52qv8n2b.cloudfront.net/)
when creating a tenant. The backend automatically polls open cases.
Only share each private chat link with its intended recipient.

```powershell
Invoke-RestMethod -Method Post -Uri "https://d2fx6o52qv8n2b.cloudfront.net/v1/sandbox/tenants" -ContentType application/json -Body '{"name":"ndr-rescue-pilot"}'
py -c "import secrets; print(secrets.token_urlsafe(32))"
```

## Evaluation

POST /api/eval/conversations accepts JSON with awb and tms_api_key.
POST /api/eval/conversations/{id}/messages accepts text as a JSON field.
After a restart repeat the start request to restore the key in memory.

Run `python evaluate.py data/raw/sample_conversations.jsonl` in the virtual
environment. Offline replay matched 300/300 supplied samples after tuning on
those examples. The runner uses Monday 21 December 2026 and accepts valid
six-digit PINs. It checks outcomes, structured fields and basic reply patterns.
This does not measure unseen conversations, translation quality or live delivery.
Sandbox smoke checks covered polling, PIN lookup and an opt-out write.
Voice calls are outside this web pilot. On Render the RENDER=true environment
flag enables evaluation by default. Explicit EVAL_ENABLED=false disables it.

## Pilot settings and walkthrough

Set BRAND_POLICIES to a JSON object keyed by the exact TMS brand name.
For example, `{"Wakefit":{"tone":"warm","languages":["hi","en"],"actions":["reattempt","address","rto"]}}`
adds a greeting, falls back to Hindi and routes prepaid requests to the desk.
Defaults are neutral tone, all four languages and all four actions including
payment-mode. STOP always applies. Existing shipments imported before brand
metadata was added retain defaults.

The cost estimate divides all outbound messages times OUTBOUND_INR plus
PILOT_OVERHEAD_INR for the workspace by confirmed non-return writes.
The defaults of ₹0.25 and ₹0 are illustrative. Replace them with actual
channel costs and cohort overhead including staff and hosting. A dash means
zero rescues. Compare to the ₹10 target and reconcile with final deliveries.

For a wrong reschedule, tell ops which slot was booked and whether the TMS
acknowledged it. Ask dispatch to hold the run, check the transcript, IST date,
confirmation and write attempts. Have an operator reconfirm with the customer
and coordinate correction in the TMS. The pilot cannot undo a closed write.
Never retry a correction as a fresh booking. Add the incident to regression
tests and audit similar cases before resuming the affected flow.

Week one, compare matched brands and failure reasons against manual handling.
Track first outreach within 30 minutes, reply rate, median time from failed
attempt to write (import time fallback), confirmed writes, duplicate bookings,
STOP violations, handoffs, cost and eventual courier delivery and RTO rates.
The web chat requires sharing a private link. Creating an opening message
does not establish that the recipient saw it.

## AI usage log

Copilot assisted the earlier reverted foundation. Codex helped revise
persistence, build the TMS client, conversation rules, API, web screens,
tests, documentation and deployment configuration. Validation used pytest,
offline sample replay, the sandbox and Chrome.
