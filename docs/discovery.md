# Discovery: Dellivery NDR Rescue

Sources: client brief, kick-off call (Ritu, ops head; Karan, TMS; Fatima, NDR desk), 2,000 pilot NDR events, 300 sample conversations.

## 1. Users

- **COD customer:** a short chat in their own language that fixes the delivery.
- **NDR desk** (40 people, Gurugram): one screen for every conversation, with takeover and a hand-off queue.
- **Ops head:** shipments rescued, RTO trend, cost per rescue.
- **TMS team:** no load spikes, no duplicate writes.
- **Brands** (indirect): lower RTO, and no promises made in their name.

## 2. Today's process

A COD attempt fails and becomes an NDR in the TMS. Agents call customers from a spreadsheet and reach about **35%**, usually after the shipment is already marked for return. Each return (RTO) costs the brand **₹150–200**. Pilot brands run at **31% RTO**.

## 3. Pilot flows

The bot reads every outcome back and writes to the TMS only after the customer says yes.

| Reason (share of 2,000 NDRs) | Outcome to collect |
|---|---|
| Not reachable (38%), asked for later (14%) | New day and slot |
| Address issue (23%) | Address, landmark, serviceable pincode |
| Refused or "not ordered" (13%) | Confirm the return once; never argue |
| COD not ready (12%) | Switch to prepaid; the TMS sends the link |

- **STOP:** opt out in the TMS, confirm once, never message again.
- **Abuse:** close politely, no write. **Off-topic:** steer back.
- **Discount or refund request:** no promise; offer a re-attempt or return.
- **No reply:** one reminder, then the desk.
- **Slots:** today to 3 days ahead (IST), no Sundays; morning, afternoon or evening.

## 4. Success metrics (4 weeks)

| Metric | Today | Target |
|---|---|---|
| RTO rate, pilot brands | 31% | < 24% |
| Re-attempt success | not known | > 70% |
| Median time to resolve | not known | < 2 hours |
| Messaged in 30 minutes | not known | every customer |
| Cost per rescue | not known | ≤ ₹10 |

Re-attempt success means delivered on the attempt the bot booked. Resolved means the outcome is in the TMS. RTO is compared with a holdout group. Must stay at zero: duplicate re-attempts, promises of money, messages after STOP.

## 5. Scope

**In:** TMS client and write-backs; chat agent in English, Hinglish, Hindi and Tamil; pincode check; shipment timeline; ops console with takeover and metrics; PII masking; evaluation on the 300 conversations.

**Out:** real WhatsApp Business API (a web chat stands in); webhooks (they drop events, so we poll); payment handling; brand self-serve settings; refunds or discounts of any kind. Voice calls only if time allows.

## 6. Risks

| Risk | Mitigation |
|---|---|
| Double-booked re-attempt when the TMS loses a response | One idempotency key per action, saved before the call and reused on every retry |
| TMS errors and the 30 requests/min limit | Backoff, shared rate limiter, writes before polling |
| Customer data reaching the LLM or logs | Mask names, phones and addresses first |
| Bot promises money | Code decides actions; the bot can only send fixed replies |
| Message sent after STOP | Opt-out check before every send |
| Wrong language | Follow the customer's last message; default by city |

## 7. Assumptions to confirm

Reminder after 2 hours, between 8 am and 9 pm. Abusive chats are closed, not returned; the desk can reopen them. An address fix or prepaid switch does not book a new attempt in the TMS, so the bot then asks for a day.
