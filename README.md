# Dellivery NDR Rescue

An AI agent that contacts customers after a failed cash-on-delivery attempt (an NDR), fixes the problem on a WhatsApp-style chat in English, Hinglish, Hindi or Tamil, and writes the result back to Dellivery's transport system (TMS). The ops desk watches every conversation and can take over.

**Live link:** https://delliveryndr-rescue-production.up.railway.app (no login needed for the customer chat)

## Docs

- [Discovery note](docs/discovery.md): users, process, metrics, scope, risks
- [Architecture](ARCHITECTURE.md): diagram, data model, trade-offs
- [AI usage log](docs/AI_USAGE.md)

## Feature status

| ID | Feature | Status |
|---|---|---|
| M1 | Discovery note | Done |
| M2 | TMS integration: retries, rate limit, pagination, idempotent writes | Done: client, write ledger and poller. `scripts/live_check.py` checks the client on the real sandbox |
| M3 | Conversation agent | Done: rules in 4 languages, AI fallback, one reminder, web chat page, eval endpoints |
| M4 | Write-back and timeline | Done: all five write-backs, and a timeline for each shipment in the ops console |
| M5 | Ops console | Done: live list with filters, conversation view, takeover, desk changes, metrics |
| M6 | Safety: PII masking, no promises, STOP | Done: personal details are masked before AI calls and kept out of logs, replies are fixed texts, STOP is obeyed at once |
| G1 | Eval harness and cost per rescue | Done: 300 of 300 samples pass; the console shows AI cost per rescue (WhatsApp fees not included). On four later sets of conversations, written with the answers fixed first, the first runs gave 55 of 60, 59 of 59, 62 of 74 (the hardest set) and, after fixes, 47 of 48, all without the AI model (`backend/tests/test_unseen_chats.py`) |
| G2 | Per-brand config | Done: tone, allowed actions and languages in `backend/app/brands.json`; shown in the ops console |
| Bonus | Pincode serviceability check | Done, live |
| Bonus | Replies in Hindi and Tamil script | Done, live |
| Bonus | Outbound voice call | Not built: planned only if time allowed, and making the chat reliable came first |

## Setup

Needs Python 3.10 or newer.

```
cp .env.example .env          # then add your TMS_API_KEY; .env is git-ignored
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
python -m evals.run            # score the 300 sample conversations
python -m uvicorn --factory app.main:create_app   # open http://127.0.0.1:8000
```

The start page creates a test NDR and opens the customer's chat. While the app runs it also contacts fresh NDRs in your sandbox between 8 am and 9 pm IST; set `POLL_SECONDS=0` to stop that.

The ops console at `/ops` stays off until you set `OPS_USERNAME` and `OPS_PASSWORD` in `.env`.

Run one worker only; see [ARCHITECTURE.md](ARCHITECTURE.md).

From the repo root, `python scripts/live_check.py` checks the client against the real sandbox. It creates one test NDR and books it. `python scripts/live_chat.py` plays six conversations there, and `python scripts/live_llm.py` checks the AI model.

`scripts/probe_tms.sh` (macOS) records real sandbox responses in `tms_probe.log`, which is git-ignored.

## Brand settings

`backend/app/brands.json` sets the tone (`standard`, `warm` or `formal`), what the bot may do itself (`reattempt`, `address`, `prepaid`, `rto`) and the languages it may use. A brand lists only what differs from `default`. What the bot may not do goes to the desk. A mistake in the file stops the app at startup.

The tones given to real brand names are examples, not the brands' own choices. To see limits in action, pick "Sitara Demo", a made-up brand, on the start page.

## Deployment

The app runs on Railway from the `Dockerfile`, as one service with one volume.

| Setting | Value |
|---|---|
| Volume mount path | `/data` (the app will not start without it) |
| Healthcheck path | `/health` |
| Replicas | 1 |
| Variables | `TMS_API_KEY`, `LLM_API_KEY`, `EVAL_HOOKS_ENABLED=true`, `OPS_USERNAME`, `OPS_PASSWORD`, `SESSION_SECRET` (any long random text) |

Check a deployment with `python scripts/live_chat.py https://your-app.url`. Do not run the app locally with the same `TMS_API_KEY` at the same time: both copies would contact the same customers.

## Demo data

The chats in the live console are not real customers. The orders come from the TMS sandbox and the bot handles every message itself, but `scripts/fill_console.py` plays the customers, using the client's sample messages. So the rescue rate on the live link shows that the metrics work; it is not a pilot result.

To fill a console: start the app with a new sandbox key and `CONTACT_WITHIN_HOURS=3` between 8 am and 9 pm IST, then run `python scripts/fill_console.py https://your-app.url`.

## Test logins

Ops console: https://delliveryndr-rescue-production.up.railway.app/ops

Username `desk`, password `ndr-demo-2026`. This is a demo login for made-up sandbox data only.

## Test hooks

Enabled with `EVAL_HOOKS_ENABLED=true`:

- `POST /api/eval/conversations` with `{"awb", "tms_api_key"}` returns `{"conversation_id", "messages": [{"text"}]}`
- `POST /api/eval/conversations/{id}/messages` with `{"text"}` returns `{"messages": [{"text"}]}` after any TMS write-back has finished
