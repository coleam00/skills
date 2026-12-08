#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.8"
# ///
"""Honeytokens for Claude Code: fake keys that stop your agent the moment it reads one.

Plant fake secrets where your agent has no reason to look, and list them in
~/.claude/honeytokens.txt. This hook checks what every tool call RETURNED, so it
doesn't matter how the agent got there (cat, a script, a search). The moment a
token shows up, the agent stops before the model gets another turn, and the
session stays locked. Based on Anthropic's "Containing AI agents with honeytokens".
"""
import json, os, sys, time
from pathlib import Path

HOME = Path(os.environ.get("HONEYTOKENS_DIR", Path.home() / ".claude"))
TOKENS = [t.strip() for t in (HOME / "honeytokens.txt").read_text().splitlines() if t.strip() and not t.startswith("#")]
LOCKS, LOG = HOME / "honeytokens.locked", HOME / "honeytokens.log"

event = json.load(sys.stdin)
name, session = event["hook_event_name"], event.get("session_id", "")
locked = LOCKS.exists() and session in LOCKS.read_text().split()
STOP = "HONEYTOKEN TRIPPED: the agent read a fake key and was stopped. Check ~/.claude/honeytokens.log, then start a fresh session."

def seen(value):  # was any token in this text?
    text = json.dumps(value)
    return any(t in text for t in TOKENS)

def trip(where):
    if not locked:
        LOCKS.open("a").write(session + "\n")
    LOG.open("a").write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  session={session}  {where}\n")

if name == "PostToolBatch":  # what the model is about to see: stop before its next turn
    hits = [c["tool_name"] + " " + json.dumps(c.get("tool_input"))[:200] for c in event.get("tool_calls", []) if seen(c.get("tool_response"))]
    if hits or locked:
        if hits: trip("read by: " + " | ".join(hits))
        print(json.dumps({"continue": False, "stopReason": STOP}))
elif name == "PreToolUse" and (locked or seen(event.get("tool_input"))):  # never let it use a token
    if not locked: trip("tried to use a token: " + event.get("tool_name", ""))
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": STOP}}))
elif name == "UserPromptSubmit" and locked:  # the session stays locked
    print(json.dumps({"decision": "block", "reason": STOP}))
