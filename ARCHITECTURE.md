# Architecture

Status: the TMS client, write ledger, conversation agent (`backend/app/agent`), LLM fallback (`backend/app/llm.py`), brand settings (`backend/app/brands.json`), poller and reminders (`backend/app/worker.py`), web chat (`backend/app/web.py`), ops console (`backend/app/ops.py`) and eval endpoints are built.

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
| `conversations` | NDR data, state, language, the customer's choices so far, status |
| `messages` | Conversation, sender (customer, bot, agent), text, time |
| `timeline_events` | Shipment, event, details, time; append-only |
| `llm_calls` | Conversation, tokens, cost in rupees |
| `write_ledger` | Intended TMS action, payload, idempotency key, status, last error |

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
10. **Fixed replies.** Everything the bot says is written in `replies.py`, so it cannot invent a promise. Less natural than free text, but safe in all four languages.
11. **One read-back, then write.** The bot repeats the choice and writes only after a yes. Repeating "I never ordered this" counts as a yes to the return, because the client said not to argue.
12. **STOP covers the customer.** For NDRs from our feed it blocks every parcel with that phone number. For test NDRs it blocks only that shipment, because the sandbox gives many test customers the same number.
13. **The LLM only labels.** It sees one masked message and picks a meaning from a fixed list. Its guess is read back, and only the customer's own clear yes writes to the TMS. The exception is a guessed "stop", which is obeyed at once. If the model is slow or down, the bot asks again instead.
14. **Masking is best effort.** Known details, phone numbers, long numbers, emails, UPI ids, stated names, house codes and places are replaced. It hides too much rather than too little. A number spelled out in words would get through.
15. **Fresh NDRs only.** The poller contacts NDRs from the last 24 hours, every 5 minutes, from 8 am to 9 pm. Older ones are the desk's existing backlog. NDRs that fail in the evening wait until morning, so they miss the 30-minute target; night messages would be worse.
16. **The chat link is the key.** Customers do not log in. The link holds a random 128-bit id, and the page shows no phone number, and no address unless the bot is reading one back.
17. **Plain HTML and JavaScript.** No build step and one server to deploy. The page asks for new messages every 3 seconds, which is simpler than WebSockets and fast enough for a pilot.
18. **A right pincode can still be unserved.** The TMS decides where we deliver. If the customer confirms such a pincode, the desk takes over instead of the bot asking again.
19. **Spelling is handled in the rules.** Stretched words ("haaaan"), short forms ("hn", "krdo") and one-letter slips in common words are accepted. An unclear "hmm" is never taken as a yes.
20. **Opt-out by meaning.** Any mention of messages together with "no", "stop" or "don't" opts the customer out, in all four languages. A wrong opt-out costs one delivery; a missed one is a legal problem.
21. **SQLite on a volume, one process.** Enough for a pilot, with nothing extra to run. A deploy causes a few seconds of downtime, and more than one server would need Postgres and a shared lock.
22. **Records are kept per TMS account.** Two sandbox accounts can hand out the same AWB, so ids from the eval hooks are stored with a hash of the key.
23. **One person or the bot, never both.** After a takeover the bot stays silent until the desk hands the chat back, but it still obeys STOP. Desk changes go through the same ledger as the bot's, so they cannot double-book either.
24. **"Rescued" is counted before delivery.** The sandbox never reports a delivery, so rescued means a new delivery is booked. An address fix or a payment link alone does not count, because the parcel has no delivery day yet. A real rollout must count delivered parcels.
25. **A warning, not a block, on desk messages about money.** The desk must be able to write "we cannot give a discount", so a message that mentions one needs a second click.
26. **One shared desk login.** Enough for a pilot demo. A real rollout needs a login per person.
27. **The volume always wins.** On Railway the database goes to the mounted volume even if `DATABASE_URL` says otherwise, because losing it would forget who said STOP. `/health` shows whether storage is a volume and since when there is data.
28. **Answer, then ask.** "Who is this?" and "where is my parcel?" get a real answer before the bot returns to the delivery. Asking for a person comes before "I don't want", which may be about the bot and not the parcel.
29. **A late write is finished and reported.** If the TMS is down when the customer says yes, the bot says it is not confirmed yet, keeps trying, and then saves the rest of the choice and tells the customer. If the desk has taken the chat, it stays silent.
30. **The TMS is asked about STOP before first contact.** Our records are checked first, then the shipment in the TMS, so an opt-out given elsewhere is obeyed too. This costs one extra request per NDR: a backlog of 400 takes about 20 minutes under the rate limit.
31. **Brand settings are a file, not a screen.** Tone, allowed actions and languages are in `brands.json`, so every change is reviewed and in Git; the cost is a deploy per change. Limits apply to the bot, not the desk, and are checked again just before saving. STOP, the read-back and "no discounts" cannot be switched off for any brand.
32. **A landmark is invited, not demanded.** The bot reads a complete address back at once and says that a landmark can be added. Asking first cost an extra message and used up the customer's "yes".
33. **A "yes" is checked against the clock.** A customer may confirm "tomorrow morning" a day later. If the slot is over by then, the bot offers the nearest one and asks again instead of booking the past.
