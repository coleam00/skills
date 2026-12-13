---
name: agent-experience
description: Measure how people actually experienced a conversational AI agent, one whole conversation at a time, instead of grading each reply on its own. Pulls sessions from Langfuse (plus anything the user did outside the chat), has Claude label every conversation for where the user repeated themselves, settled for less or corrected the agent and when the agent finally understood them, then a script sorts each one into confirmed success, success with a grind, failure or out of scope, grouped by what the user wanted and by agent version. Use when asked how an agent is really doing, why users aren't converting even though the evals pass, to "run the experience report", or to compare two versions of an agent.
---

# Agent experience report

Per-turn evals score each reply on its own. This skill looks at each whole conversation and at what the user did in it: repeating themselves, cutting their ask down, correcting the agent, going off to do it themselves, or getting what they came for.

Claude does the reading and labelling. A script does all the counting, so the same labels always give the same numbers.

This is the general starting point. `examples/northbound-gear/` is the version built for one shopping agent, to show what making it your own looks like.

## 0. Set it up for your agent (first run only)

Save these to `.ax/config.md` and reuse them on every run, or the numbers won't compare between runs. Add `.ax/` to `.gitignore`: it holds real conversations.

1. **Langfuse access.** `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in the environment or a `.env` in the directory you run from. The scripts never print them.
2. **What one turn is.** Each turn should be one trace in a Langfuse session, with the user message as its input and the agent's reply as its output. If your sessions have other root observations too (a judge, a background job), pass the turn's name with `--turn-name`.
3. **Intents.** Read the agent's system prompt and tools, or 10 sessions, and pick 3 to 8 names for what users come to do (for a shopping agent: `budget`, `fit`, `size_availability`, `specific_product`, `order_status`). Always add `other` for things the agent isn't built for.
4. **Events (optional, and the most useful thing you can add).** A JSONL file of what each user did outside the chat, one event per line: `{"session_id": "...", "ts": "2026-12-01T18:59:35+00:00", "type": "site_search"}`. The report uses `chat_opened` and `chat_closed` to find the chat window, the types passed to `--self-serve` (default `site_search`) as "did it themselves", and the types passed to `--conversion` (default `purchase`) as "got it done outside the chat". Use whatever your product logs, like `ticket_opened`, `docs_search` or `checkout`.

## 1. Pull the sessions

```bash
uv run "${CLAUDE_SKILL_DIR}/scripts/pull_sessions.py" --sample 10 --seed 7 --out .ax/sessions.json    # a quick look
uv run "${CLAUDE_SKILL_DIR}/scripts/pull_sessions.py" --limit 500 --out .ax/sessions.json             # last 30 days, up to 500
```

Add `--events <file>` to join the events, `--since 7d` to change the window, and `--agent-version v2` to keep one version (read from the trace metadata key `agent_version`, or `--version-key`). Each session has its turns, numbered from 0 in `i`, every numeric score on each turn, and the tool calls with their results. When the file holds more than one version, the report adds a version-by-version table.

## 2. Label each conversation

Read every turn of a session in order, then write one label. Judge what the user did, not how good the agent's replies sound.

```json
{
  "session_id": "...",
  "intent": "one of the intents from .ax/config.md, or other",
  "ask": "what they wanted, in a few words, e.g. 'rain jacket under $150'",
  "turns": [{"i": 0, "restated": false, "narrowed": false, "corrected": false}],
  "confirmed_intent_turn": 1,
  "resolved_in_chat": true,
  "why": "one sentence"
}
```

- **intent**: what the conversation turned on. `other` takes it out of the scoring, so only use it for things the agent was never meant to do.
- **turns**: one entry per turn, using `i` exactly as the session gives it. The first turn is 0.
- **restated**: the user repeats a request or constraint they already gave.
- **narrowed**: they cut their ask down because the agent couldn't do the original ("fine, anything then").
- **corrected**: they tell the agent it got something wrong.
- **confirmed_intent_turn**: the `i` of the first reply that met everything the user had asked for so far. An accurate "we can't do that" counts. `null` if no reply did.
- **resolved_in_chat**: they got what they came for inside the chat. `false` if they left, or got it done some other way.
- **why**: one sentence; it shows up in the report next to the session. Only call something made up if it isn't in the tool results (a result cut short ends in `...[cut N chars]`).

Empty `.ax/labels/` first (the report reads every JSON file in it), then write each batch there as a JSON array.

**More than 25 sessions:** split them into batches of 25 and give each batch to a subagent in parallel, with this section and the intents as its instructions. Pass the session JSON as it is and don't renumber the turns. Each subagent writes `.ax/labels/batch-<n>.json`. You run step 3.

## 3. Count and sort

```bash
uv run "${CLAUDE_SKILL_DIR}/scripts/ax_report.py" .ax/sessions.json .ax/labels --out .ax/report.md
```

Pass `--session-url "https://<langfuse host>/project/<project id>/sessions/{id}"` to turn session ids into links.

| Bucket | Rule |
|---|---|
| **Confirmed success** | Resolved in the chat, no restated, narrowed or corrected turn, didn't go off to do it themselves mid-chat, and `confirmed_intent_turn` is 0 or 1 (understood by their second message; change with `--confirm-by`) |
| **Success with a grind** | Resolved in the chat, but with any of those signals, or understood later or never |
| **Failure** | Not resolved in the chat: they left, or got it done some other way |
| **Other** | `intent` is `other` |

## 4. Report back

Open `.ax/report.md` and give the user, in order:
1. The per-turn judge numbers next to the share of confirmed successes. If the judge looks about the same for the good and bad conversations, say so.
2. The intents with the most grind and failure, and the signal behind each.
3. Two or three sessions to open in Langfuse to find the cause, then go find it in the traces if they want.
