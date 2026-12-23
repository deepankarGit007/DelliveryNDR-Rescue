# AI usage log

What AI tools did on this project and how the output was checked. Newest entries last.

| Date | Tool | Used for | How it was checked |
|---|---|---|---|
| 2026-12-22 | Claude | Explained the brief; drafted `docs/discovery.md` from the client brief, kick-off transcript and pilot data | Reason-code shares counted by script from the 2,000 events; page length checked by rendering to A4 |
| 2026-12-22 | Claude | Drafted the repo skeleton: README, ARCHITECTURE, `.gitignore`, `.env.example` | To be filled in after review |
| 2026-12-22 | Claude | Wrote the TMS client, write ledger, their tests and the sandbox scripts (M2) | 31 automated tests, including deliberately broken code to see that they fail; `scripts/live_check.py` against the real sandbox |
| 2026-12-22 | Claude | Wrote the conversation rules, replies, flow, eval endpoints and the 300-sample evaluation (M3) | 165 automated tests, including wording that is not in the samples; `scripts/live_chat.py` against the real sandbox. Hindi and Tamil replies still need a check by a native speaker |
| 2026-12-22 | Claude; Sarvam-105B at run time | Claude wrote the masking and the AI fallback; Sarvam labels messages the rules cannot read | 199 automated tests, including attempts to leak personal details and to write without a customer's yes; `scripts/live_llm.py` against the real model |
| 2026-12-22 | Claude | Wrote the poller, reminders and chat page | 220 automated tests with a controlled clock; the chat page was used in a real browser at phone size |
| 2026-12-22 | Claude | Fixed problems found by chatting with the bot by hand: short forms of yes and no, cash read as online payment, repeated questions for an unserved pincode | The real chats were replayed as tests, with about 150 more ways of typing yes, no and dates |
| 2026-12-22 | Claude | Audited M3 against the brief and fixed what it found, including missed opt-outs and a cancelled day read as a return | 47 new conversations read by hand, then 27 more with the expected result written first (21 passed before fixes); all are now tests |
| 2026-12-22 | Claude | Reviewed everything built so far; fixed two TMS accounts sharing records and STOP covering only one parcel | Simulated 40 graders' chats at once on one rate-limited key, and the samples on every date from 22 December to 12 January at different hours |
| 2026-12-22 | Claude | Wrote the ops console: login, live list, takeover, desk changes, timeline, metrics | 28 tests; used in a real browser at desktop, tablet and phone sizes with 160 sample NDRs |
| 2026-12-22 | Claude | Fixed problems found by hand on the live site: data lost on redeploy, "I don't want to talk to a bot" read as a return, questions left unanswered | The real messages are now tests, with about 35 more like them |
| 2026-12-23 | Claude | Added "Send a payment link" to the ops console, after hand testing showed the desk could not do it; the bot now asks for the day when such a chat is handed back | Tested for lost TMS replies, sending twice, returned orders and STOP |
| 2026-12-23 | Claude | Audited M1 to M6 against the client pack and fixed four problems: a late STOP counted as a rescue, a second reminder after a hand-back, customers not told about a booking saved late, and some addresses not fully masked | New tests with a failing TMS; every message in the 300 samples was masked and checked for its address, landmark and pincode |
| 2026-12-23 | Claude | Explained unexpected chats in the console: leftover test orders from the sandbox feed. The bot now also checks the TMS for a STOP before the first message | Repeated the case in tests: STOP through the test hooks, and STOP known only to the TMS |
| 2026-12-24 | Claude | Added per-brand settings: tone, allowed actions, languages (G2) | 23 new tests; the 300 samples replayed in each of the three tones; a restricted demo brand tried in a real browser. The new Hindi and Tamil lines need a native speaker's check |
| 2026-12-24 | Claude | Fixed what hand testing showed after a hand-back: the customer was not told that a day is still needed, "is there anything more?" got the wrong answer, a lost payment link could not be sent again by the bot, and a sent link counted as resolved | The real chat is now a test, with more ways of asking in four languages |
| 2026-12-24 | Claude | Demo chats now carry a courier note that fits the failure reason; the sandbox puts the same note on every test order | Notes and reasons compared across the client's 2,000 events |
