# The sessions file

Every exporter writes one JSON file in this shape, whatever platform the conversations come from. `ax_report.py` reads only this, so once an exporter produces it, the rest of the skill works unchanged.

```json
[
  {
    "session_id": "conv-097-66876",
    "user_id": "cust_1a2b3c",
    "agent_version": "v1",
    "started_at": "2026-12-01T18:59:35Z",
    "turns": [
      {
        "i": 0,
        "user": "Looking for a rain jacket under $130",
        "assistant": "Here are two that fit your budget...",
        "tool_calls": [
          {"name": "search_products", "args": {"query": "rain jacket", "max_price": 130}, "result": {"count": 2, "results": ["..."]}}
        ],
        "scores": {"accuracy": 0.95, "helpfulness": 0.9}
      }
    ],
    "events": [
      {"session_id": "conv-097-66876", "ts": "2026-12-01T19:03:09Z", "type": "site_search"}
    ]
  }
]
```

| Field | Required | Notes |
|---|---|---|
| `session_id` | yes | One whole conversation. Whatever your platform calls a session, thread or conversation. |
| `turns` | yes | In order. `i` counts from 0. One user message and the agent's reply to it. |
| `turns[].tool_calls` | no | The result as the agent saw it. If you have to cut a long one, end it with `...[cut N chars]` so the labeler knows. |
| `turns[].scores` | no | Any numeric per-reply scores your eval platform already has (LLM judge, heuristics). The report puts them next to the experience. |
| `agent_version` | no | Lets the report compare versions. Read it from wherever you tag releases. |
| `events` | no | What the user did outside the chat, sorted by `ts`. `chat_opened` and `chat_closed` mark the chat window; the other types are yours. |

## Writing an exporter for another platform

1. Find how to read whole conversations: the platform's API or SDK (LangSmith threads, Braintrust or Arize Phoenix traces, Helicone sessions), your own database or logs, or a file export.
2. Copy `exporters/langfuse.py` to `exporters/<platform>.py` and replace the fetching. Keep the flags (`--out`, `--since`, `--limit`, `--sample`, `--seed`, `--agent-version`, `--events`), the inline dependency block, and the rule that keys come from the environment and are never printed.
3. Pull 3 sessions and read them against the platform's UI: every turn there, in order, tool results whole, scores on the right turn. A field the exporter drops looks to the labeler like something the agent made up.
