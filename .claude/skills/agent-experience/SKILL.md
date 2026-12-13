---
name: agent-experience
description: Measure how people actually experienced a conversational AI agent, one whole conversation at a time, instead of grading each reply on its own. Exports conversations from your eval or tracing platform (Langfuse included, others by writing a small exporter), has Claude label each one for where the user repeated themselves, settled for less or corrected the agent, then a script sorts every conversation into confirmed success, success with a grind or failure, by what the user wanted and by agent version. Not set up yet; the first run sets it up for your agent and rewrites this file. Use when asked how an agent is really doing, why users aren't getting what they came for even though the evals pass, to "run the experience report", or to compare two versions of an agent.
---

# Agent experience report

Per-turn evals score each reply on its own. This skill looks at each whole conversation and at what the user did in it: repeating themselves, cutting their ask down, correcting the agent, going off to do it themselves, or getting what they came for.

Claude does the reading and labelling. A script does all the counting, so the same labels always give the same numbers.

## Setup (first run: do this, then replace this section)

This file is a starting point. What a good and a bad experience looks like depends on the agent, so before the first report, make it this agent's own.

1. **Make it editable.** If this folder is inside a plugin install (its path contains `plugins`), copy it to `.claude/skills/agent-experience/` in the project and make every change to that copy.
2. **Work out as much as you can yourself, then ask once.**
   - **Platform:** look at the dependencies, imports and the names (never the values) of the environment variables for `langfuse`, `langsmith`, `braintrust`, `phoenix`/`arize`, `helicone`, or the agent's own conversation table or logs.
   - **The agent:** read its system prompt and tools, then a few real conversations once you can reach them.
   - **Events:** look for anything that logs what users do outside the chat (site search, tickets, checkout).
   - Then send the user ONE message with what you found and what you propose, so they only confirm or correct: where the conversations are, the intents with their rules, what counts as getting it done, which events mean "did it themselves" and which mean "got it done elsewhere". Ask what a bad experience looks like for this agent beyond the usual signs below. Anything you couldn't find becomes a question in that same message.
3. **Exporter.** Get the conversations into the format in [references/sessions-format.md](references/sessions-format.md). For Langfuse, `exporters/langfuse.py` works as is (keys from the environment or a `.env`). For anything else, write `exporters/<platform>.py` the way that file describes, and check 3 sessions against the platform.
4. **Intents.** 3 to 8 names for what users come to do, each with a one-line rule for when it applies, plus `other` for things the agent was never meant to do.
5. **Signals and buckets.** Keep the defaults below unless the user's answer to "what does bad look like" needs something else. A new per-turn signal goes in the label format and in the grind rule in `scripts/ax_report.py`. Map the outside-the-chat events: which types mean "did it themselves" (`--self-serve`) and which mean "got it done outside the chat" (`--conversion`).
6. **Rewrite this file.** Replace this whole Setup section with a `## This agent` section: what the agent does, the export command with its real flags, the intents with their rules, the event types, and what good and bad look like. Put the agent's name in the description, drop "Not set up yet" from it, and put the real flags into the commands in steps 1 and 3. `examples/northbound-gear/SKILL.md` is a finished one for a shopping agent.
7. **Run a quick look** (steps 1 to 4 on 10 conversations) and show the user the report.

## 1. Export the conversations

```bash
uv run "${CLAUDE_SKILL_DIR}/exporters/langfuse.py" --sample 10 --seed 7 --out .ax/sessions.json    # a quick look
uv run "${CLAUDE_SKILL_DIR}/exporters/langfuse.py" --limit 500 --out .ax/sessions.json             # last 30 days, up to 500
```

`--events <file>` joins what users did outside the chat, `--since 7d` changes the window, and `--agent-version v2` keeps one version. `.ax/` holds real conversations: keep it in `.gitignore`.

## 2. Label each conversation

Read every turn of a session in order, then write one label. Judge what the user did, not how good the agent's replies sound.

```json
{
  "session_id": "...",
  "intent": "one of this agent's intents, or other",
  "ask": "what they wanted, in a few words, e.g. 'rain jacket under $150'",
  "turns": [{"i": 0, "restated": false, "narrowed": false, "corrected": false}],
  "confirmed_intent_turn": 1,
  "resolved_in_chat": true,
  "why": "one sentence"
}
```

- **intent**: what the conversation turned on. `other` takes it out of the scoring.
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

`--session-url "https://<platform>/.../{id}"` turns session ids into links.

| Bucket | Rule |
|---|---|
| **Confirmed success** | Resolved in the chat, no restated, narrowed or corrected turn, didn't go off to do it themselves mid-chat, and `confirmed_intent_turn` is 0 or 1 (understood by their second message; change with `--confirm-by`) |
| **Success with a grind** | Resolved in the chat, but with any of those signals, or understood later or never |
| **Failure** | Not resolved in the chat: they left, or got it done some other way |
| **Other** | `intent` is `other` |

## 4. Report back

Open `.ax/report.md` and give the user, in order:
1. The per-turn eval numbers next to the share of confirmed successes. If the scores look about the same for the good and bad conversations, say so.
2. The intents with the most grind and failure, and the signal behind each.
3. Two or three sessions to open in the platform to find the cause, then go find it in the traces if they want.
