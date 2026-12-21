# Dellivery NDR Rescue

An AI agent that contacts customers after a failed cash-on-delivery attempt (an NDR), fixes the problem on a WhatsApp-style chat in English, Hinglish, Hindi or Tamil, and writes the result back to Dellivery's transport system (TMS). The ops desk watches every conversation and can take over.

**Live link:** not deployed yet

## Docs

- [Discovery note](docs/discovery.md): users, process, metrics, scope, risks
- [Architecture](ARCHITECTURE.md): diagram, data model, trade-offs
- [AI usage log](docs/AI_USAGE.md)

## Feature status

| ID | Feature | Status |
|---|---|---|
| M1 | Discovery note | Done |
| M2 | TMS integration: retries, rate limit, pagination, idempotent writes | Not started |
| M3 | Conversation agent | Not started |
| M4 | Write-back and timeline | Not started |
| M5 | Ops console | Not started |
| M6 | Safety: PII masking, no promises, STOP | Not started |
| G1 | Eval harness and cost per rescue | Not started |
| G2 | Per-brand config | Not started |
| Bonus | Pincode serviceability check, Hindi and Tamil script, voice call | Not started |

## Setup

There is no application code yet. Run steps will be added with the first service. Configuration is listed in [.env.example](.env.example): copy it to `.env` and fill it in. `.env` is git-ignored.

## Test logins

Added when the ops console is deployed.

## Test hooks

Planned, enabled with `EVAL_HOOKS_ENABLED=true`:

- `POST /api/eval/conversations` with `{"awb", "tms_api_key"}` returns `{"conversation_id", "messages": [{"text"}]}`
- `POST /api/eval/conversations/{id}/messages` with `{"text"}` returns `{"messages": [{"text"}]}` after any TMS write-back has finished
