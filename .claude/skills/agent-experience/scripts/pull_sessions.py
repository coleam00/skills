# /// script
# requires-python = ">=3.10"
# dependencies = ["httpx>=0.27", "python-dotenv>=1.0"]
# ///
"""Export whole conversations from Langfuse, one object per session, ready to label.

  uv run pull_sessions.py --sample 10 --seed 7 --out .ax/sessions.json
  uv run pull_sessions.py --limit 500 --out .ax/sessions.json
  uv run pull_sessions.py --since 2d --agent-version v2 --events data/events.jsonl --out .ax/sessions.json

Needs LANGFUSE_HOST (or LANGFUSE_BASE_URL), LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY, from the
environment or a .env file in the current directory.

Each session in the output:
  {"session_id", "user_id", "agent_version", "started_at",
   "turns": [{"i", "user", "assistant", "tool_calls": [{"name", "args", "result"}], "scores": {name: value}}],
   "events": [{"session_id", "ts", "type", ...}]}

A turn is one trace in the session (its root observation's input and output). Tool calls are the trace's
TOOL observations. Scores are every numeric score on the trace, whatever your judge calls them.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path.cwd() / ".env")
HOST = (os.environ.get("LANGFUSE_HOST") or os.environ.get("LANGFUSE_BASE_URL") or "https://cloud.langfuse.com").rstrip("/")


def _auth() -> tuple[str, str]:
    try:
        return os.environ["LANGFUSE_PUBLIC_KEY"], os.environ["LANGFUSE_SECRET_KEY"]
    except KeyError as e:
        raise SystemExit(f"Missing {e.args[0]}: set it in the environment or a .env file in this directory.")


def _get(path: str, params: dict) -> dict:
    r = httpx.get(f"{HOST}{path}", params=params, auth=_auth(), timeout=120)
    r.raise_for_status()
    return r.json()


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def fetch_observations(start: datetime, end: datetime, **filters) -> list[dict]:
    out, cursor = [], None
    while True:
        params = {"limit": 1000, "fields": "core,basic,io,metadata", "fromStartTime": iso(start), "toStartTime": iso(end), **filters}
        if cursor:
            params["cursor"] = cursor
        page = _get("/api/public/v2/observations", params)
        out += page.get("data", [])
        cursor = (page.get("meta") or {}).get("cursor")
        if not cursor:
            return out


def fetch_scores(start: datetime, end: datetime) -> dict[str, dict[str, float]]:
    """{trace_id: {score_name: value}}. The metrics API returns at most 1000 rows, so busy windows are split."""
    scores: dict[str, dict[str, float]] = defaultdict(dict)

    def window(a: datetime, b: datetime) -> None:
        q = {"view": "scores-numeric", "dimensions": [{"field": "name"}, {"field": "traceId"}],
             "metrics": [{"measure": "value", "aggregation": "avg"}], "filters": [],
             "fromTimestamp": iso(a), "toTimestamp": iso(b),
             "orderBy": [{"field": "avg_value", "direction": "desc"}], "config": {"row_limit": 1000}}
        rows = _get("/api/public/v2/metrics", {"query": json.dumps(q)}).get("data", [])
        if len(rows) >= 1000 and (b - a) > timedelta(minutes=1):
            mid = a + (b - a) / 2
            window(a, mid)
            window(mid, b)
            return
        for r in rows:
            if r.get("traceId"):
                scores[r["traceId"]][r["name"]] = round(r["avg_value"], 3)

    window(start, end)
    return scores


def _load(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except json.JSONDecodeError:
            return v
    return v


def clip(value, limit: int):
    """Tool results go to the labeler as the agent saw them. Long ones are cut, and say so."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if len(text) <= limit:
        return value
    return text[:limit] + f" ...[cut {len(text) - limit} chars]"


def load_events(path: str | None) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = defaultdict(list)
    if path:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                by[e["session_id"]].append(e)
    for evs in by.values():
        evs.sort(key=lambda e: e["ts"])
    return by


def parse_since(s: str | None) -> datetime:
    now = datetime.now(timezone.utc)
    if not s:
        return now - timedelta(days=30)
    m = re.fullmatch(r"(\d+)([dh])", s)
    if m:
        n = int(m.group(1))
        return now - (timedelta(days=n) if m.group(2) == "d" else timedelta(hours=n))
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def build_sessions(a: argparse.Namespace) -> list[dict]:
    since = parse_since(a.since)
    end = datetime.now(timezone.utc) + timedelta(days=1)
    root_filter = {"isRootObservation": "true"}
    if a.turn_name:
        root_filter["name"] = a.turn_name
    roots = [o for o in fetch_observations(since, end, **root_filter) if o.get("sessionId")]
    tools = fetch_observations(since, end, type="TOOL")
    scores = fetch_scores(since - timedelta(days=1), end)
    events = load_events(a.events)

    tools_by_trace: dict[str, list[dict]] = defaultdict(list)
    for t in sorted(tools, key=lambda o: o["startTime"]):
        tools_by_trace[t["traceId"]].append(t)
    by_session: dict[str, list[dict]] = defaultdict(list)
    for r in roots:
        by_session[r["sessionId"]].append(r)

    sessions = []
    for sid, turns in by_session.items():
        turns.sort(key=lambda o: o["startTime"])
        first = turns[0]
        version = (first.get("metadata") or {}).get(a.version_key) or first.get("version")
        if a.agent_version and version != a.agent_version:
            continue
        out_turns = []
        for i, r in enumerate(turns):
            calls = [{"name": t["name"], "args": _load(t.get("input")), "result": clip(_load(t.get("output")), a.max_result_chars)}
                     for t in tools_by_trace.get(r["traceId"], [])]
            out_turns.append({"i": i, "user": _load(r.get("input")), "assistant": _load(r.get("output")),
                              "tool_calls": calls, "scores": scores.get(r["traceId"], {})})
        sessions.append({"session_id": sid, "user_id": first.get("userId"), "agent_version": version,
                         "started_at": first["startTime"], "turns": out_turns, "events": events.get(sid, [])})
    sessions.sort(key=lambda s: s["started_at"])
    return sessions


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--since", help="'7d', '12h' or an ISO date (default: 30d)")
    ap.add_argument("--limit", type=int, help="keep the N most recent sessions")
    ap.add_argument("--sample", type=int, help="a random sample of N sessions (same --seed, same sample)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--agent-version", help="keep one version only")
    ap.add_argument("--version-key", default="agent_version", help="trace metadata key that holds the version (falls back to the trace's version field)")
    ap.add_argument("--turn-name", help="name of the root observation for one turn, if your sessions have other root observations too")
    ap.add_argument("--events", help="JSONL of what the customer did outside the chat (see SKILL.md)")
    ap.add_argument("--max-result-chars", type=int, default=4000)
    a = ap.parse_args()

    sessions = build_sessions(a)
    if a.sample:
        sessions = sorted(random.Random(a.seed).sample(sessions, min(a.sample, len(sessions))), key=lambda s: s["started_at"])
    elif a.limit:
        sessions = sessions[-a.limit:]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(sessions, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(sessions)} sessions -> {a.out}")


if __name__ == "__main__":
    main()
