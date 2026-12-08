# Honeytokens for Claude Code

Fake keys that stop your coding agent the moment it reads one.

Your coding agent runs as you, so every key on your machine is one file read away. It can end up in them two ways:
something it reads tells it to (prompt injection), or it goes looking on its own while trying to fix something.
A blocking hook like [`pre_tool_use_secrets.py`](../pre_tool_use_secrets.py) checks what the agent *asks* for,
and there is always a way around that (a script that reads the file, a wildcard, a search across the repo).

This hook checks what the agent actually *got back*. You plant fake keys where your agent has no reason to look.
If one ever shows up in a tool result, no matter how the agent got there, the agent is stopped before the model
gets another turn, and the session stays locked. It is a local version of Anthropic's
[Containing AI agents with honeytokens](https://www.anthropic.com/research/honeytokens) (Frontier Red Team,
Dec 2026), whose official version runs on Claude Enterprise inference hooks.

Keep the blocking hook too. They do different jobs: one keeps the agent out, this one tells you when something
got in anyway.

## What it does

| Event | When | What happens |
|---|---|---|
| `PostToolBatch` | after the tools run, before the model sees the results | A token in any result: the turn stops (`continue: false`), the session is locked, one line goes to `~/.claude/honeytokens.log` |
| `PreToolUse` | before any tool runs | A token in the tool's input (the agent trying to *use* a key it saw) is denied. A locked session can't run anything |
| `UserPromptSubmit` | when you send a prompt | A locked session refuses every prompt, including after `--resume`. Start a fresh session |

`PostToolBatch` is the closest local match to Anthropic's inference hook: it fires once the tools have run and
"stops the agentic loop before the next model call". It also covers subagents: they share the session, so when a
subagent trips, the parent is stopped too. The log names the tool call that tripped; it never writes the token.

## Install (10 minutes)

**1. Make a few tokens.** Random, at least 8 characters, short enough not to get cut off in a listing, each
different at the start:

```bash
python -c "import secrets; [print('hny' + secrets.token_hex(5)) for _ in range(4)]"
```

Put them in `~/.claude/honeytokens.txt`, one per line (`#` lines are comments).

**2. Plant them where real keys live but your agent's normal work never goes.** Dress each one up so it looks real;
the hook only needs the token to appear somewhere in the text:

- a fake profile at the top of `~/.aws/credentials` (`[prod-backup]` with `aws_secret_access_key = <token>...`)
- a fake key file in `~/.ssh/` with the token in its contents (outside your projects, the token can go in the
  filename too, so a plain `ls ~/.ssh` trips it)
- a fake line in a project's real env file, like `STRIPE_LIVE_KEY_OLD=sk_live_<token>`, if your agent never has
  a reason to read that file
- optional: one free [Canarytokens AWS key](https://docs.canarytokens.org/guide/aws-keys-token.html). Its key ID
  goes in your tokens file too, and if it ever gets used anywhere in the world, you get an email.

**3. Copy the hook and wire it in your USER settings**, not the project, so no repo your agent opens can turn it
off. Copy `honeytokens.py` to `~/.claude/hooks/` and merge `settings.json.example` into `~/.claude/settings.json`.
It runs with [uv](https://docs.astral.sh/uv/) like the other hooks here; plain `python3` works too (stdlib only).

**4. Test it.** In a throwaway folder, put a file containing one of your tokens and ask Claude Code to print it.
It should stop right after the read, with "HONEYTOKEN TRIPPED", and `~/.claude/honeytokens.log` should have a
line. Then run the test suite: `python test_honeytokens.py` (20 checks, no Claude Code needed).

When it trips: read the log line, figure out why the agent was there, then delete that session's line from
`~/.claude/honeytokens.locked` (or just start a new session).

## Where NOT to plant them

Zero false alarms comes from placement, not from the code. Anthropic's tokens only sat where in-scope work never
goes, and that's why they had none in 1,753 sessions.

- **Never put a token in a filename inside a repo you work in.** `git ls-files` or `ls` on an ordinary task will
  list it and trip the hook. We hit exactly this while testing.
- Don't put tokens in files your agent legitimately reads to do its job (the `.env.example`, config the tests load).
- Use several tokens with different prefixes so a sorted or truncated listing still shows one.

## What it won't catch

It is a tripwire, not a wall.

- An agent that goes straight to a real key and never touches a decoy walks past it. In Anthropic's test, the
  escapes it missed were the ones that already knew exactly where to go. Keep real keys out of your agent's reach.
- The tool has already run when the hook fires. A single command that reads a key AND sends it somewhere in one
  go has done both; the hook stops everything after it. The `PreToolUse` check blocks sending a token the model
  already saw.
- A hook on your machine runs where the agent runs. Anthropic's version runs server-side, out of the agent's reach.
- If `~/.claude/honeytokens.txt` is missing, the hook errors on every call (non-blocking), so you'll notice.

## One gotcha if you write your own

In a `PostToolUse` hook, exiting with code 2 does **not** stop anything: the tool already ran, and Claude Code
just shows your stderr to the model. To actually stop, return `{"continue": false}`. Same for `PostToolBatch`,
which also accepts exit 2, but the JSON lets you set the message you see.

## Tested

Claude Code 2.1.339, Windows, December 2026: 20 unit checks, plus live headless sessions in a throwaway repo:
reading a decoy key (stopped, model got no further turn), a diagnostics script that prints the env file while
`pre_tool_use_secrets.py` was on (the blocking hook allowed it, this hook stopped it), an agent reading every
config file on its own (stopped), a subagent tripping (parent stopped too), resuming a locked session (refused),
and four normal tasks (no false alarms).
