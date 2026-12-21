# Architecture

Status: design. Nothing here is built yet; this file is updated as each part lands.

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
3. **Polling over webhooks.** The TMS team says webhooks drop events. Polling uses part of the 30 requests per minute, so writes get priority.
4. **Ledger before write.** The action and its idempotency key are saved before the TMS call, and every retry reuses that key. If a response is lost, the retry cannot create a second re-attempt.
5. **TMS key per request in the eval hooks.** Each sandbox key has its own AWBs, so the client is built from the key in the request and AWBs are never hard-coded.
6. **Eval replies are synchronous.** The message hook returns only after the TMS write has finished, so a slow TMS makes for a slow reply.
7. **Dates in IST.** "Tomorrow" is worked out from the current date in Asia/Kolkata, not the server's clock zone.
