"""Export whole conversations from Langfuse (public API) joined with site events.

  uv run python tools/pull_sessions.py --limit 50 --out sessions.json
  uv run python tools/pull_sessions.py --agent-version v1 --sample 10 --seed 7 --out sample.json
  uv run python tools/pull_sessions.py --since 2d --agent-version v2 --out rerun.json

Output: a JSON list, one object per session:
  {"session_id","user_id","agent_version","started_at",
   "turns":[{"i","user","assistant","tool_calls":[{"name","args","result_summary"}],
             "scores":{"accuracy","tool_use","helpfulness"}}],
   "site_events":[{"session_id","user_id","ts","type","detail", ...}]}

Data comes from Langfuse's HTTP API only: v2 observations (chat-turn roots + tool spans)
and the v2 metrics API (per-turn judge scores). Site events come from data/site_events.jsonl.
"""
import argparse
import json
import os
import random
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import settings  # noqa: E402  (loads the Langfuse env)

HOST = os.environ["LANGFUSE_HOST"].rstrip("/")
AUTH = (os.environ["LANGFUSE_PUBLIC_KEY"], os.environ["LANGFUSE_SECRET_KEY"])
SCORE_NAMES = ("accuracy", "tool_use", "helpfulness")


def _get(path: str, params: dict) -> dict:
    r = httpx.get(f"{HOST}{path}", params=params, auth=AUTH, timeout=120)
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
    """{trace_id: {score_name: value}} via the metrics API (max 1000 rows per query -> split the window)."""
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
            scores[r["traceId"]][r["name"]] = r["avg_value"]

    window(start, end)
    return scores


def summarize_result(name: str, result) -> str:
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return result[:200]
    if not isinstance(result, dict):
        return str(result)[:200]
    if "error" in result:
        return f"error: {result['error']}"
    if name == "search_products":
        items = result.get("results", [])
        return f"{len(items)} results: " + "; ".join(f"{p['id']} {p['name']} ${p['price']}" for p in items)
    if name == "get_product":
        extra = f", widths {result.get('widths')}" if result.get("widths") else ""
        stock = ""
        if "stock_by_size" in result:
            stock = ", in stock: " + ",".join(k for k, v in result["stock_by_size"].items() if v > 0)
        specs = f", specs {json.dumps(result['specs'])}" if result.get("specs") else ""
        return f"{result['id']} {result['name']} ${result['price']}, sizes {result.get('sizes')}{extra}{stock}{specs}"
    if name == "add_to_cart":
        return f"added {result.get('item')} size {result.get('size')}; cart total ${result.get('cart_total')}"
    if name == "get_order_status":
        return ", ".join(f"{k} {v}" for k, v in result.items())  # every field the agent saw
    return json.dumps(result)[:200]


def _load(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except json.JSONDecodeError:
            return v
    return v


def load_site_events() -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = defaultdict(list)
    if settings.SITE_EVENTS_PATH.exists():
        for line in settings.SITE_EVENTS_PATH.read_text(encoding="utf8").splitlines():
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


def build_sessions(since: datetime, agent_version: str | None) -> list[dict]:
    end = datetime.now(timezone.utc) + timedelta(days=1)
    roots = [o for o in fetch_observations(since, end, name="chat-turn", isRootObservation="true") if o.get("sessionId")]
    tools = fetch_observations(since, end, type="TOOL")
    scores = fetch_scores(since - timedelta(days=1), end)
    events = load_site_events()

    tools_by_trace: dict[str, list[dict]] = defaultdict(list)
    for t in sorted(tools, key=lambda o: o["startTime"]):
        tools_by_trace[t["traceId"]].append(t)
    by_session: dict[str, list[dict]] = defaultdict(list)
    for r in roots:
        by_session[r["sessionId"]].append(r)

    sessions = []
    for sid, turns in by_session.items():
        turns.sort(key=lambda o: o["startTime"])
        meta = turns[0].get("metadata") or {}
        version = meta.get("agent_version")
        if agent_version and version != agent_version:
            continue
        out_turns = []
        for i, r in enumerate(turns):
            calls = [{"name": t["name"], "args": _load(t.get("input")), "result_summary": summarize_result(t["name"], _load(t.get("output")))}
                     for t in tools_by_trace.get(r["traceId"], [])]
            sc = {k: scores.get(r["traceId"], {}).get(k) for k in SCORE_NAMES}
            out_turns.append({"i": i, "user": _load(r.get("input")), "assistant": _load(r.get("output")), "tool_calls": calls, "scores": sc})
        sessions.append({"session_id": sid, "user_id": turns[0].get("userId"), "agent_version": version,
                         "started_at": turns[0]["startTime"], "turns": out_turns, "site_events": events.get(sid, [])})
    sessions.sort(key=lambda s: s["started_at"])
    return sessions


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, help="keep the N most recent sessions")
    ap.add_argument("--agent-version", choices=["v1", "v2"])
    ap.add_argument("--since", help="'7d', '12h' or an ISO date (default: 30d)")
    ap.add_argument("--sample", type=int, help="random sample of N sessions (use with --seed)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    sessions = build_sessions(parse_since(a.since), a.agent_version)
    if a.sample:
        rnd = random.Random(a.seed)
        # Pool is ordered by start time so the draw is reproducible per seed. NOTE: with
        # `--agent-version v1 --sample 10 --seed 7` this yields 6 budget, 1 fit, 2 specific, 1 misc sessions.
        ordered = sorted(sessions, key=lambda s: s["started_at"])
        sessions = sorted(rnd.sample(ordered, min(a.sample, len(ordered))), key=lambda s: s["started_at"])
    elif a.limit:
        sessions = sessions[-a.limit:]
    Path(a.out).write_text(json.dumps(sessions, indent=1), encoding="utf8")
    print(f"wrote {len(sessions)} sessions -> {a.out}")


if __name__ == "__main__":
    main()
