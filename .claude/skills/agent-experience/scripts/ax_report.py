# /// script
# requires-python = ">=3.10"
# ///
"""Sort every labelled conversation into a bucket and write the report.

The model labels, this script counts, so the same labels always give the same numbers.

  uv run ax_report.py .ax/sessions.json .ax/labels --out .ax/report.md
  uv run ax_report.py .ax/sessions.json .ax/labels --session-url "https://cloud.langfuse.com/project/<id>/sessions/{id}"
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
from collections import defaultdict
from pathlib import Path

BUCKET_NAMES = {
    "confirmed_success": "Confirmed success",
    "success_with_grind": "Success with a grind",
    "failure": "Failure",
    "other": "Other",
}


def load_labels(path: Path) -> dict[str, dict]:
    files = sorted(path.glob("*.json")) if path.is_dir() else [path]
    labels: dict[str, dict] = {}
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        for label in data if isinstance(data, list) else [data]:
            labels[label["session_id"]] = label
    return labels


def self_serve_mid_chat(events: list[dict], types: set[str]) -> int:
    """Times the customer went and did it themselves while the chat was still open."""
    opened = next((e["ts"] for e in events if e["type"] == "chat_opened"), None)
    closed = next((e["ts"] for e in reversed(events) if e["type"] == "chat_closed"), None)
    if opened is None:
        return 0
    return sum(1 for e in events if e["type"] in types and e["ts"] >= opened and (closed is None or e["ts"] <= closed))


def classify(session: dict, label: dict, a: argparse.Namespace) -> tuple[str, dict]:
    events = sorted(session.get("events") or session.get("site_events") or [], key=lambda e: e["ts"])
    turns = label.get("turns", [])
    scores = [v for t in session.get("turns", []) for v in (t.get("scores") or {}).values() if isinstance(v, (int, float))]
    signals = {
        "restated": sum(bool(t.get("restated")) for t in turns),
        "narrowed": sum(bool(t.get("narrowed")) for t in turns),
        "corrected": sum(bool(t.get("corrected")) for t in turns),
        "self_serve": self_serve_mid_chat(events, a.self_serve),
        "turns": len(session.get("turns", [])),
        "confirmed_intent_turn": label.get("confirmed_intent_turn"),
        "converted_outside": any(e["type"] in a.conversion for e in events),
        "judge_mean": round(statistics.mean(scores), 2) if scores else None,
    }
    if label.get("intent") == "other":
        return "other", signals
    if not label.get("resolved_in_chat"):
        return "failure", signals
    confirmed = signals["confirmed_intent_turn"]
    grind = (signals["restated"] or signals["narrowed"] or signals["corrected"] or signals["self_serve"]
             or confirmed is None or confirmed > a.confirm_by)
    return ("success_with_grind" if grind else "confirmed_success"), signals


def pct(n: int, d: int) -> str:
    return f"{round(100 * n / d)}%" if d else "-"


def share(rs: list[dict], bucket: str) -> str:
    return pct(sum(r["bucket"] == bucket for r in rs), len(rs))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sessions")
    ap.add_argument("labels", help="a labels JSON file, or a folder of them")
    ap.add_argument("--out", default=".ax/report.md")
    ap.add_argument("--good-score", type=float, default=0.8, help="a judge score at or above this counts as a pass")
    ap.add_argument("--confirm-by", type=int, default=1, help="latest confirmed_intent_turn (0-based) that still counts as understood quickly")
    ap.add_argument("--self-serve", default="site_search", help="comma-separated event types that mean the customer did it themselves")
    ap.add_argument("--conversion", default="purchase", help="comma-separated event types that mean they got it done outside the chat")
    ap.add_argument("--session-url", default=os.environ.get("AX_SESSION_URL", ""), help="link template with {id}, e.g. https://cloud.langfuse.com/project/<project>/sessions/{id}")
    a = ap.parse_args()
    a.self_serve = {t.strip() for t in a.self_serve.split(",") if t.strip()}
    a.conversion = {t.strip() for t in a.conversion.split(",") if t.strip()}

    sessions = {s["session_id"]: s for s in json.loads(Path(a.sessions).read_text(encoding="utf-8"))}
    labels = load_labels(Path(a.labels))
    missing = [sid for sid in sessions if sid not in labels]
    has_events = any(s.get("events") or s.get("site_events") for s in sessions.values())

    rows = []
    for sid, label in labels.items():
        if sid in sessions:
            bucket, signals = classify(sessions[sid], label, a)
            rows.append({"session_id": sid, "intent": label.get("intent", "other"), "ask": label.get("ask", ""),
                         "why": label.get("why", ""), "bucket": bucket, **signals})
    if not rows:
        raise SystemExit("No labels match these sessions.")

    labelled = {r["session_id"] for r in rows}
    turn_scores = [v for sid in labelled for t in sessions[sid].get("turns", [])
                   for v in (t.get("scores") or {}).values() if isinstance(v, (int, float))]
    replies = sum(len(sessions[sid].get("turns", [])) for sid in labelled)
    total = len(rows)
    by_bucket = defaultdict(int)
    for r in rows:
        by_bucket[r["bucket"]] += 1

    out = ["# Agent experience report", ""]
    head = f"**{total} conversations, {replies} replies"
    out += [head + (f", {len(turn_scores)} judge scores.**" if turn_scores else ".**"), ""]
    experience = (f"{pct(by_bucket['confirmed_success'], total)} confirmed success, "
                  f"{pct(by_bucket['success_with_grind'], total)} success with a grind, "
                  f"{pct(by_bucket['failure'], total)} failure, {pct(by_bucket['other'], total)} other (out of scope)")
    if turn_scores:
        out += ["| What the per-turn judge says | What the customers experienced |", "|---|---|",
                f"| {pct(sum(v >= a.good_score for v in turn_scores), len(turn_scores))} of judge scores >= {a.good_score} "
                f"(mean {statistics.mean(turn_scores):.2f}) | {experience} |"]
    else:
        out.append(f"What the customers experienced: {experience}.")
    if has_events:
        outside = sum(1 for r in rows if r["bucket"] == "failure" and r["converted_outside"])
        out += ["", f"{outside} of {by_bucket['failure']} failures ended with the customer getting it done outside the chat instead."]
    out.append("")

    groups = defaultdict(list)
    for r in rows:
        groups[r["intent"]].append(r)
    cols = ["Intent", "Conversations", "Confirmed success", "Grind", "Failure", "Restated", "Narrowed", "Corrected"]
    cols += ["Did it themselves mid-chat"] if has_events else []
    cols += ["Judge mean"] if turn_scores else []
    out += ["## By what the customer wanted", "", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for intent, rs in sorted(groups.items(), key=lambda kv: -sum(r["bucket"] in ("failure", "success_with_grind") for r in kv[1])):
        cells = [intent, str(len(rs)), share(rs, "confirmed_success"), share(rs, "success_with_grind"), share(rs, "failure"),
                 str(sum(r["restated"] for r in rs)), str(sum(r["narrowed"] for r in rs)), str(sum(r["corrected"] for r in rs))]
        if has_events:
            cells.append(str(sum(r["self_serve"] for r in rs)))
        if turn_scores:
            judged = [r["judge_mean"] for r in rs if r["judge_mean"] is not None]
            cells.append(f"{statistics.mean(judged):.2f}" if judged else "-")
        out.append("| " + " | ".join(cells) + " |")
    out.append("")

    versions = sorted({str(sessions[r["session_id"]].get("agent_version") or "?") for r in rows})
    if len(versions) > 1:
        out += ["## By agent version (same kinds of request)", "",
                "| Intent | Version | Conversations | Confirmed success | Grind | Failure |", "|---|---|---|---|---|---|"]
        for intent in sorted(groups):
            per = {v: [r for r in groups[intent] if str(sessions[r["session_id"]].get("agent_version") or "?") == v] for v in versions}
            if sum(1 for v in versions if per[v]) < 2:
                continue  # only compare kinds of request every version saw
            for v in versions:
                rs = per[v]
                out.append(f"| {intent} | {v} | {len(rs)} | {share(rs, 'confirmed_success')} | {share(rs, 'success_with_grind')} | {share(rs, 'failure')} |")
        out.append("")

    out += ["## Conversations", "", "| Bucket | Intent | Ask | Restated | Narrowed | Corrected | Judge mean | Why | Session |",
            "|---|---|---|---|---|---|---|---|---|"]
    order = {"failure": 0, "success_with_grind": 1, "confirmed_success": 2, "other": 3}
    for r in sorted(rows, key=lambda r: (order[r["bucket"]], r["intent"])):
        link = a.session_url.replace("{id}", r["session_id"]) if a.session_url else r["session_id"]
        judge = "-" if r["judge_mean"] is None else f"{r['judge_mean']:.2f}"
        out.append(f"| {BUCKET_NAMES[r['bucket']]} | {r['intent']} | {r['ask']} | {r['restated']} | {r['narrowed']} | "
                   f"{r['corrected']} | {judge} | {r['why']} | {link} |")
    if missing:
        out += ["", f"_{len(missing)} sessions have no label yet: {', '.join(missing[:10])}_"]

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    Path(a.out).with_suffix(".json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print("\n".join(out[:8]))
    print(f"\nFull report: {a.out}")


if __name__ == "__main__":
    main()
