"""Sort every labelled conversation into a bucket and write the report.

The same labels always give the same numbers.

    uv run python ax_report.py .ax/sessions.json .ax/labels --out .ax/report.md
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
from collections import defaultdict
from pathlib import Path

BUCKETS = ["confirmed_success", "success_with_grind", "failure", "other"]
BUCKET_NAMES = {
    "confirmed_success": "Confirmed success",
    "success_with_grind": "Success with a grind",
    "failure": "Failure",
    "other": "Other",
}
GOOD_SCORE = 0.8


def load_labels(path: Path) -> dict[str, dict]:
    files = sorted(path.glob("*.json")) if path.is_dir() else [path]
    labels: dict[str, dict] = {}
    for f in files:
        for label in json.loads(f.read_text(encoding="utf-8")):
            labels[label["session_id"]] = label
    return labels


def mid_chat_searches(events: list[dict]) -> int:
    """Site searches the customer ran while the chat was still open."""
    opened = closed = None
    for e in events:
        if e["type"] == "chat_opened" and opened is None:
            opened = e["ts"]
        if e["type"] == "chat_closed":
            closed = e["ts"]
    if opened is None:
        return 0
    return sum(
        1
        for e in events
        if e["type"] == "site_search" and e["ts"] >= opened and (closed is None or e["ts"] <= closed)
    )


def classify(session: dict, label: dict) -> tuple[str, dict]:
    events = sorted(session.get("site_events", []), key=lambda e: e["ts"])
    turns = label.get("turns", [])
    signals = {
        "restated": sum(t.get("restated", False) for t in turns),
        "narrowed": sum(t.get("narrowed", False) for t in turns),
        "corrected": sum(t.get("corrected", False) for t in turns),
        "mid_chat_searches": mid_chat_searches(events),
        "turns": len(session.get("turns", [])),
        "turns_to_confirmed_intent": label.get("confirmed_intent_turn"),
        "purchased": any(e["type"] == "purchase" for e in events),
    }
    scores = [
        v
        for t in session.get("turns", [])
        for v in (t.get("scores") or {}).values()
        if isinstance(v, (int, float))
    ]
    signals["judge_mean"] = round(statistics.mean(scores), 2) if scores else None

    if label.get("intent") == "other":
        return "other", signals
    if not label.get("resolved_in_chat"):
        signals["finished_on_site"] = signals["purchased"]
        return "failure", signals
    confirmed = signals["turns_to_confirmed_intent"]
    friction = (
        signals["restated"]
        or signals["narrowed"]
        or signals["corrected"]
        or signals["mid_chat_searches"]
        or confirmed is None
        or confirmed > 1  # turns are numbered from 0: got it by the customer's second message
    )
    return ("success_with_grind" if friction else "confirmed_success"), signals


def pct(n: int, d: int) -> str:
    return f"{round(100 * n / d)}%" if d else "-"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sessions")
    ap.add_argument("labels")
    ap.add_argument("--out", default=".ax/report.md")
    args = ap.parse_args()

    sessions = {s["session_id"]: s for s in json.loads(Path(args.sessions).read_text(encoding="utf-8"))}
    labels = load_labels(Path(args.labels))
    missing = [sid for sid in sessions if sid not in labels]

    try:  # the repo's settings load LANGFUSE_HOST and the project id
        import sys
        sys.path.insert(0, os.getcwd())
        from agent import settings  # noqa: F401
    except Exception:
        pass
    session_url = os.environ.get("LANGFUSE_SESSION_URL") or (
        f"{os.environ['LANGFUSE_HOST'].rstrip('/')}/project/{os.environ['LANGFUSE_INIT_PROJECT_ID']}/sessions/{{id}}"
        if os.environ.get("LANGFUSE_HOST") and os.environ.get("LANGFUSE_INIT_PROJECT_ID") else ""
    )
    rows = []
    for sid, label in labels.items():
        if sid not in sessions:
            continue
        bucket, signals = classify(sessions[sid], label)
        rows.append({"session_id": sid, "intent": label.get("intent", "other"), "ask": label.get("ask", ""),
                     "why": label.get("why", ""), "bucket": bucket, **signals})

    labelled = {r["session_id"] for r in rows}
    turn_scores = [
        v for sid, s in sessions.items() if sid in labelled for t in s.get("turns", [])
        for v in (t.get("scores") or {}).values() if isinstance(v, (int, float))
    ]
    total = len(rows)
    by_bucket = defaultdict(int)
    for r in rows:
        by_bucket[r["bucket"]] += 1

    out = ["# Agent experience report", ""]
    out.append(f"**{total} conversations, {len(turn_scores)} judge scores (3 per reply).**")
    out.append("")
    out.append("| What the per-turn judge says | What the customers experienced |")
    out.append("|---|---|")
    out.append(
        f"| {pct(sum(v >= GOOD_SCORE for v in turn_scores), len(turn_scores))} of judge scores >= {GOOD_SCORE} "
        f"(mean {statistics.mean(turn_scores):.2f}) | "
        f"{pct(by_bucket['confirmed_success'], total)} confirmed success, "
        f"{pct(by_bucket['success_with_grind'], total)} success with a grind, "
        f"{pct(by_bucket['failure'], total)} failure, "
        f"{pct(by_bucket['other'], total)} other (out of scope) |"
        if turn_scores else "| - | - |"
    )
    on_site = sum(1 for r in rows if r["bucket"] == "failure" and r.get("finished_on_site"))
    out.append("")
    out.append(f"{on_site} of {by_bucket['failure']} failures ended with the customer buying on the site instead.")
    out.append("")

    out.append("## By what the customer wanted")
    out.append("")
    out.append("| Intent | Conversations | Confirmed success | Grind | Failure | Restated turns | Mid-chat searches | Judge mean |")
    out.append("|---|---|---|---|---|---|---|---|")
    groups = defaultdict(list)
    for r in rows:
        groups[r["intent"]].append(r)
    for intent, rs in sorted(groups.items(), key=lambda kv: -sum(r["bucket"] in ("failure", "success_with_grind") for r in kv[1])):
        n = len(rs)
        judged = [r["judge_mean"] for r in rs if r["judge_mean"] is not None]
        judge = f"{statistics.mean(judged):.2f}" if judged else "-"
        out.append(
            f"| {intent} | {n} | {pct(sum(r['bucket'] == 'confirmed_success' for r in rs), n)} | "
            f"{pct(sum(r['bucket'] == 'success_with_grind' for r in rs), n)} | "
            f"{pct(sum(r['bucket'] == 'failure' for r in rs), n)} | "
            f"{sum(r['restated'] for r in rs)} | {sum(r['mid_chat_searches'] for r in rs)} | {judge} |"
        )
    out.append("")

    versions = sorted({sessions[r["session_id"]].get("agent_version") or "?" for r in rows})
    if len(versions) > 1:
        out.append("## By agent version (same kinds of request)")
        out.append("")
        out.append("| Intent | Version | Conversations | Confirmed success | Grind | Failure | Mid-chat site searches per conversation |")
        out.append("|---|---|---|---|---|---|---|")
        for intent in sorted(groups):
            per = {v: [r for r in groups[intent] if (sessions[r["session_id"]].get("agent_version") or "?") == v] for v in versions}
            if sum(1 for v in versions if per[v]) < 2:
                continue  # only compare intents both versions saw
            for v in versions:
                rs = per[v]
                n = len(rs)
                out.append(
                    f"| {intent} | {v} | {n} | {pct(sum(r['bucket'] == 'confirmed_success' for r in rs), n)} | "
                    f"{pct(sum(r['bucket'] == 'success_with_grind' for r in rs), n)} | "
                    f"{pct(sum(r['bucket'] == 'failure' for r in rs), n)} | "
                    f"{(sum(r['mid_chat_searches'] for r in rs) / n):.1f} |" if n else f"| {intent} | {v} | 0 | - | - | - | - |"
                )
        out.append("")

    out.append("## Conversations")
    out.append("")
    out.append("| Bucket | Intent | Ask | Restated | Narrowed | Corrected | Mid-chat searches | Judge mean | Why | Session |")
    out.append("|---|---|---|---|---|---|---|---|---|---|")
    order = {"failure": 0, "success_with_grind": 1, "confirmed_success": 2, "other": 3}
    for r in sorted(rows, key=lambda r: (order[r["bucket"]], r["intent"])):
        link = session_url.replace("{id}", r["session_id"]) if session_url else r["session_id"]
        out.append(
            f"| {BUCKET_NAMES[r['bucket']]} | {r['intent']} | {r['ask']} | {r['restated']} | {r['narrowed']} | "
            f"{r['corrected']} | {r['mid_chat_searches']} | "
            f"{'-' if r['judge_mean'] is None else format(r['judge_mean'], '.2f')} | {r['why']} | {link} |"
        )
    if missing:
        out.append("")
        out.append(f"_{len(missing)} sessions have no label yet: {', '.join(missing[:10])}_")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    Path(args.out).with_suffix(".json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print("\n".join(out[:10]))
    print(f"\nFull report: {args.out}")


if __name__ == "__main__":
    main()
