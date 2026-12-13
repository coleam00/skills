---
name: agent-experience
description: Report how customers experienced the shopping agent, one whole conversation at a time. Pulls sessions from Langfuse with the store's site events, labels each conversation for where the customer restated, narrowed or corrected and when the agent understood them, then a script sorts every conversation into confirmed success, success with a grind, failure or other, grouped by what the customer asked for. Use when asked how the agent is really doing, why customers aren't converting, to "run the experience report", or to compare agent versions.
---

# Agent experience report

Per-turn evals score each reply on its own. This report looks at each whole conversation and at what the customer did in it, like repeating themselves, cutting their ask down, correcting the agent, searching the site mid-chat, or buying.

## 1. Pull the sessions

```bash
uv run python tools/pull_sessions.py --sample 10 --seed 7 --out .ax/sessions.json   # quick look
uv run python tools/pull_sessions.py --limit 500 --out .ax/sessions.json            # last 30 days, up to 500
```

Each session has its turns, numbered from 0 in `i` and carrying the per-turn judge scores, plus the customer's site events. All agent versions are included. When the file holds more than one, the report adds a version-by-version table. `--agent-version v1|v2` keeps just one.

## 2. Label each conversation

Read every turn of a session in order, then write one label. Judge what the customer did, not how good the agent's replies sound.

```json
{
  "session_id": "...",
  "intent": "budget | fit | size_availability | specific_product | order_status | other",
  "ask": "what they wanted, in a few words, e.g. 'rain jacket under $150'",
  "turns": [{"i": 0, "restated": false, "narrowed": false, "corrected": false}],
  "confirmed_intent_turn": 1,
  "resolved_in_chat": true,
  "why": "one sentence"
}
```

- **intent**: what the conversation turned on. `budget`: a price cap. `fit`: width, cut or how it fits. `size_availability`: whether a size is in stock. `specific_product`: a named product, or a type of product with no other constraint. `order_status`: an order they already placed. `other`: something the agent isn't built for (store policy, billing, store hours, comparisons with other brands). `other` takes the conversation out of the scoring, so a product the store doesn't carry still gets a shopping intent.
- **turns**: one entry per turn, using `i` exactly as the session gives it. The first turn is 0.
- **restated**: the customer repeats a request or constraint they already gave.
- **narrowed**: they cut their ask down because the agent couldn't do the original ("fine, any jacket then").
- **corrected**: they tell the agent it got something wrong ("that's $220, I said under 150").
- **confirmed_intent_turn**: the `i` of the first reply that met everything the customer had asked for so far. An accurate "we don't carry that" counts. `null` if no reply did.
- **resolved_in_chat**: they got what they came for inside the chat. `false` if they left, or bought on the site instead.
- **why**: one sentence; it appears in the report next to the session link. Tool results in the session are summaries of what the agent saw, so only call a claim made up if it isn't in them.

Empty `.ax/labels/` first (the script reads every JSON file in it), then write each batch there as a JSON array.

**More than 25 sessions:** split them into batches of 25 and give each batch to a subagent in parallel, with this section as its instructions. Pass the session JSON as it is and don't renumber the turns. Each subagent writes `.ax/labels/batch-<n>.json`. You run step 3.

## 3. Count and sort

```bash
uv run python .claude/skills/agent-experience/scripts/ax_report.py .ax/sessions.json .ax/labels --out .ax/report.md
```

The script joins the labels with the site events and sorts each conversation, so the same labels always give the same numbers:

| Bucket | Rule |
|---|---|
| **Confirmed success** | Resolved in the chat, no restated, narrowed or corrected turn, no site search while the chat was open, and `confirmed_intent_turn` is 0 or 1 (understood by the customer's second message) |
| **Success with a grind** | Resolved in the chat, but with any of those signals, or `confirmed_intent_turn` later than 1 or `null` |
| **Failure** | Not resolved in the chat: they left, or bought on the site instead |
| **Other** | `intent` is `other` |

## 4. Report back

Open `.ax/report.md` and give the user, in order:
1. The per-turn judge numbers next to the share of confirmed successes.
2. The intents with the most grind and failure, and the signal behind each.
3. Two or three session links from the report to open in Langfuse and find the cause.
