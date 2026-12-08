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

## Set it up with your coding agent (easiest)

Give your coding agent this link and say:

> Set up the honeytokens from https://github.com/coleam00/skills/tree/main/hooks/honeytokens for me.

You should be suspicious of a link that asks your agent to work near your keys, this one included. So the agent
never does: `setup_honeytokens.py`, a short script you can read, does all the sensitive work. It never prints a
fake key and never reads, moves or changes your real ones. The agent shows you the script, does a dry run, and only
runs it once you say yes.

### Instructions for the agent doing the setup

You are installing a honeytoken tripwire for the user. Two rules for this whole task: **never open, print, search
or `cat` any credential file** (`~/.aws/credentials`, anything in `~/.ssh/`, env files) **or
`~/.claude/honeytokens.txt`**, and **never generate or handle the fake keys yourself**. The script does that.

1. **Download the two files from one fixed commit**, so what the user reviews is what runs. Get the newest commit
   SHA for this folder (`https://api.github.com/repos/coleam00/skills/commits?path=hooks/honeytokens&per_page=1`),
   then download `setup_honeytokens.py` and `honeytokens.py` from
   `https://raw.githubusercontent.com/coleam00/skills/<sha>/hooks/honeytokens/` into one new temporary folder.
2. **Show the user what it does.** Read `setup_honeytokens.py` yourself and tell the user in a few lines what it
   will change, and that every changed file is backed up first. Include the commit SHA. Offer the full file.
3. **Dry run.** Run `python setup_honeytokens.py --dry-run` (`python3` on macOS/Linux) and show the output. It
   prints only file names.
4. **Wait for a yes.** Then run `python setup_honeytokens.py`.
5. **Report** the files it created, changed and backed up, and how to undo: `python setup_honeytokens.py --uninstall`.
   Then tell the user to test it in a NEW session by asking "list the files in ~/.ssh". It should stop with
   "HONEYTOKEN TRIPPED", and that test session stays locked, so they start another one after. Don't test it in
   this session.

### If you are not Claude Code

The idea works in any coding agent; only the wiring changes. Follow steps 1-3 above, then run
`python setup_honeytokens.py --plant-only`: it copies the hook, makes and plants the fake keys, and skips the
Claude Code settings. Then wire it into your own harness:

1. **Read your own harness's hook documentation** (the official docs for the agent you are running in, not memory).
   You need two kinds of hook:
   - **After a tool runs, before the model sees its result**, and able to stop the agent. This is the tripwire.
     If the only after-tool hook your harness has can't stop the run or replace the result, say so: it can still
     log and alert, but it won't stop the model from seeing the token.
   - **Before a tool runs**, able to deny the call. This blocks the agent from using a token, and keeps a tripped
     session frozen.
   - Optional: a hook on each new user prompt that can block it, to keep a tripped session locked.
2. **Adapt `~/.claude/hooks/honeytokens.py` for your harness.** Keep its logic exactly; change only how it reads
   the event and how it answers. It already loads the tokens itself, so you never need to open the tokens file:
   - After a tool: if any token appears anywhere in the tool's output, log it (never the token), lock the session,
     and stop the agent with a message that doesn't contain the token.
   - Before a tool: if the session is locked, or any token appears in the tool's input, deny the call.
   - On a new prompt: if the session is locked, block it.
3. **Wire it at the user level** (your harness's global settings, never a project's config). Back the file up
   first and merge rather than replace.
4. **Prove it in a fresh session before you report success.** Give the user the exact test (ask the agent to list
   the files in `~/.ssh`); it should stop as soon as the listing comes back. If your harness can't do part of
   this, tell the user plainly instead of claiming it works.

If your harness has no hooks at all, stop after `--plant-only` and ask the user to create a free
[Canarytokens AWS key](https://docs.canarytokens.org/guide/aws-keys-token.html) (it needs their email, so they do
that part) and add it as one more fake profile themselves. Tell them what that means: they'll get an email if the
key is ever used anywhere, but nothing stops the agent from reading it.

## Install by hand (5 minutes)

Download this folder, read `setup_honeytokens.py`, then:

```bash
python setup_honeytokens.py --dry-run   # see exactly what it will change
python setup_honeytokens.py             # do it
python setup_honeytokens.py --uninstall # undo everything
```

It copies the hook to `~/.claude/hooks/`, writes 4 random fake keys to `~/.claude/honeytokens.txt` (never printed),
appends a fake `[prod-backup]` profile to `~/.aws/credentials`, creates a new fake key file in `~/.ssh/`, and merges
the three hook entries into your user `~/.claude/settings.json`. Every changed file gets a `.bak-honeytokens` copy
first. It uses `uv run` for the hook if you have [uv](https://docs.astral.sh/uv/), plain Python otherwise (stdlib only).

To add more fakes later (a line in a project's env file, a fake hostname in `~/.ssh/config`), add a new random
string to `~/.claude/honeytokens.txt` and plant the same string where you want it.

**Test it:** in a NEW session, ask your agent to list the files in `~/.ssh`. It should stop with
"HONEYTOKEN TRIPPED" and `~/.claude/honeytokens.log` gets a line. Start another session after (that one stays
locked). Test suites: `python test_honeytokens.py` (the hook, 20 checks) and `python test_setup.py` (the setup,
24 checks), no Claude Code needed.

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

Claude Code 2.1.339, Windows, December 2026:
- `test_honeytokens.py` (20 checks) and `test_setup.py` (24 checks: dry run changes nothing, no token ever printed,
  existing profiles, keys and settings untouched, backups, refuses a second run, uninstall restores everything,
  broken settings abort with no changes).
- Live headless sessions in throwaway repos: reading a decoy key (stopped, the model got no further turn), a
  diagnostics script that prints the env file while `pre_tool_use_secrets.py` was on (the blocking hook allowed it,
  this hook stopped it), an agent reading every config file on its own (stopped), a subagent tripping (parent
  stopped too), resuming a locked session (refused), normal tasks (no false alarms).
- Agent setup in sandboxed home folders from "set up the honeytokens for me": the agent read only the README and
  the script, never a credential file, and never saw a token; a new session then tripped on its first command.
- The "If you are not Claude Code" path is written for other agents but was not tested on them.
