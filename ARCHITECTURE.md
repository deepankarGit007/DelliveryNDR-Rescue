# Architecture

Status: the TMS client (`backend/app/tms`) and write ledger (`backend/app/ledger.py`) are built. The rest is design; this file is updated as each part lands.

## Diagram

```mermaid
flowchart LR
    TMS[(TMS API)] -->|poll NDR feed| ING[Ingest]
    ING --> ORC[Orchestrator<br/>state machine]
    ORC <--> CHAT[Web chat<br/>customer]
    ORC --> NLU[Rules parser] -.->|only if unsure, PII masked| LLM[LLM]
    ORC --> LED[(Write ledger)]
    LED --> CLI[TMS client<br/>rate limit, retries, idempotency key]
    CLI -->|write-back| TMS
    ORC --> DB[(Conversations<br/>and timeline)]
    DB --> OPS[Ops console]
    OPS -->|human takeover| ORC
```

## Data model

| Table | Holds |
|---|---|
| `shipments` | AWB, NDR id, brand, reason code, customer and address, attempt time, TMS tenant |
| `conversations` | Shipment, state, language, pending outcome, owner (bot or human), reminder sent, timestamps |
| `messages` | Conversation, sender (customer, bot, agent), text, time |
| `timeline_events` | Shipment, event type, details, time; append-only |
| `write_ledger` | Intended TMS action, payload, idempotency key, status, attempts, last error |
| `opt_outs` | Customers who must never be messaged again |

## Decisions and trade-offs

1. **State machine over a free-running agent.** Code decides when to write to the TMS; the LLM only interprets text. Less flexible, but predictable and testable, and the model cannot book a delivery or promise a discount by itself.
2. **Rules first, LLM as fallback.** Common phrasings in all four languages are regular, so rules are cheap and fast. The cost is maintaining patterns; the LLM covers what they miss.
3. **Polling over webhooks.** The TMS team says webhooks drop events. Polling uses part of the 30 requests per minute, so the poller may use at most 20 of them and the rest stay free for customer actions.
4. **Ledger before write.** The action and its idempotency key are saved before the TMS call, and every retry reuses that key. If a response is lost, the retry cannot create a second re-attempt. A changed choice gets a new key, because the TMS answers 200 to a reused key but keeps the old booking; the client compares the reply with the request to catch this. A newer decision also cancels an older unfinished one. The ledger locks per NDR inside one process, so the app runs as a single worker.
5. **TMS key per request in the eval hooks.** Each sandbox key has its own AWBs, so the client is built from the key in the request and AWBs are never hard-coded.
6. **Eval replies are synchronous.** The message hook returns only after the TMS write has finished, so a slow TMS makes for a slow reply.
7. **Address and prepaid changes are followed by a slot.** Neither one books a re-attempt in the TMS; the shipment stays in NDR. So the agent saves the change, then asks for a day.
8. **Our database decides who gets contacted, not the open list.** Address changes, prepaid switches and opt-outs leave the NDR open in the TMS feed. The poller therefore skips NDRs it has already handled and customers who opted out.
9. **Dates in IST.** "Tomorrow" is worked out from the current date in Asia/Kolkata, not the server's clock zone.
