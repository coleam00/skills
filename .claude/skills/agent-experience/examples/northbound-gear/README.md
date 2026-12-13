# Example: Northbound Gear

This is the skill after it was made specific to one agent: a shopping assistant for a made-up outdoor gear store, running on Claude, traced in Langfuse, with an LLM judge scoring every reply for accuracy, tool use and helpfulness. It's the one I run in the video, exactly as it is in that agent's repo, so it won't run here on its own. It's what the general skill's first-run setup is aiming for.

| File | In that repo it lives at |
|---|---|
| `SKILL.md` | `.claude/skills/agent-experience/SKILL.md` |
| `scripts/ax_report.py` | `.claude/skills/agent-experience/scripts/ax_report.py` |
| `tools/pull_sessions.py` | `tools/pull_sessions.py` (its Langfuse exporter; it uses the agent's own settings, so it sits with the agent's code) |

## What got customised

- **Intents written into the skill**: `budget`, `fit`, `size_availability`, `specific_product`, `order_status` and `other`, each with a one-line rule, so every run labels the same way and two versions of the agent compare fairly.
- **What bad looks like here**: the store logs `chat_opened`, `chat_closed`, `site_search`, `product_view`, `add_to_cart` and `purchase`. A site search while the chat is open counts against confirmed success, and a purchase on the site after the chat counts as a failure of the chat.
- **The exporter summarises tool results** (`summarize_result` in `tools/pull_sessions.py`), one line per tool. The first version dropped the order tracking and product spec fields, and the labelers then said the agent made up a tracking number it had actually been given. The general exporter passes results through whole instead, and marks any it has to cut.
- **The judge's three scores are named** (`accuracy`, `tool_use`, `helpfulness`), and agent versions are `v1` and `v2`, so the report shows the fix next to the original.

## What it found

On a random 10 conversations the judge averaged 0.85, and only 3 of the 10 were a confirmed success. Customers with a budget were the problem: the search tool had no price filter, so the agent put the budget into the search text. On every conversation from the week, after the fix, confirmed success for "is this in stock in my size" went from 18% to 73%, and the judge gave both versions the same 0.85.
