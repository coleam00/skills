#!/usr/bin/env python3
"""Set up the honeytoken tripwire so no agent (and no terminal) ever sees a secret.

What it does, in order:
  1. Copies honeytokens.py (next to this file) to ~/.claude/hooks/.
  2. Generates 4 random fake keys into ~/.claude/honeytokens.txt. They are never printed.
  3. Plants them: APPENDS a fake [prod-backup] profile to ~/.aws/credentials and CREATES a new
     fake key file in ~/.ssh/. It never prints, moves or changes your existing keys.
  4. Merges the three hook entries into ~/.claude/settings.json (user level), last.
Every file it changes is backed up first as <file>.bak-honeytokens. It only prints file names.

  python setup_honeytokens.py --dry-run     show what would change, touch nothing
  python setup_honeytokens.py               do it
  python setup_honeytokens.py --uninstall   remove everything it added
  python setup_honeytokens.py --plant-only  everything except the Claude Code settings (for other agents)
"""
import argparse, json, os, secrets, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROFILE = "[prod-backup]"
EVENTS = {"PostToolBatch": None, "PreToolUse": "*", "UserPromptSubmit": None}

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--uninstall", action="store_true")
ap.add_argument("--plant-only", action="store_true", help="skip the Claude Code settings (other agents wire their own hooks)")
args = ap.parse_args()

home = Path.home()
claude, aws, ssh = home / ".claude", home / ".aws" / "credentials", home / ".ssh"
hook, tokens_file, settings = claude / "hooks" / "honeytokens.py", claude / "honeytokens.txt", claude / "settings.json"
runner = "uv run" if shutil.which("uv") else ("python" if os.name == "nt" else "python3")
command = f"{runner} ~/.claude/hooks/honeytokens.py"
dry = args.dry_run

def say(msg):
    print(("[dry run] would " if dry else "") + msg)

def backup(p):
    if p.exists() and not dry:
        shutil.copy2(p, p.with_name(p.name + ".bak-honeytokens"))
    if p.exists():
        say(f"back up {p} -> {p.name}.bak-honeytokens")

def load_settings():
    if not settings.exists():
        return {}
    try:
        return json.loads(settings.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        sys.exit(f"{settings} is not valid JSON. Fix it first; nothing was changed.")

def ours(entry):
    return any(h.get("command", "").endswith("hooks/honeytokens.py") for h in entry.get("hooks", []))

def fake_key_files():
    return sorted(ssh.glob("id_ed25519_hny*")) if ssh.exists() else []

if args.uninstall:
    data = load_settings()
    if any(ours(e) for k in EVENTS for e in data.get("hooks", {}).get(k, [])):
        backup(settings)
        for k in EVENTS:
            kept = [e for e in data["hooks"].get(k, []) if not ours(e)]
            data["hooks"][k] = kept
            if not kept: del data["hooks"][k]
        if not dry: settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        say(f"remove the honeytoken hooks from {settings}")
    if aws.exists() and PROFILE in aws.read_text(encoding="utf-8"):
        backup(aws)
        lines, out, skip = aws.read_text(encoding="utf-8").splitlines(keepends=True), [], False
        for line in lines:
            if line.strip().startswith("["): skip = line.strip() == PROFILE
            if not skip: out.append(line)
        rest = "".join(out).rstrip("\n")
        if not dry:
            aws.write_text(rest + "\n", encoding="utf-8") if rest.strip() else aws.unlink()
        say(f"remove the {PROFILE} profile from {aws}")
    for p in fake_key_files() + [hook, tokens_file]:
        if p.exists():
            if not dry: p.unlink()
            say(f"delete {p}")
    sys.exit(0)

if tokens_file.exists():
    sys.exit(f"{tokens_file} already exists, so this looks set up already. Run --uninstall first to start over.")
data = load_settings()  # fail early on broken settings, before changing anything

# 1. the hook
if not (HERE / "honeytokens.py").exists():
    sys.exit("honeytokens.py must be next to this script.")
say(f"copy honeytokens.py -> {hook}")
if not dry:
    hook.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(HERE / "honeytokens.py", hook)

# 2. the tokens (never printed)
tokens = ["hny" + secrets.token_hex(5)] + [p + secrets.token_hex(5) for p in ("qtz", "wbk", "fjd")]
say(f"write 4 new fake keys to {tokens_file} (not shown)")
if not dry:
    tokens_file.write_text("# fake keys for the honeytoken hook\n" + "\n".join(tokens) + "\n", encoding="utf-8")

# 3. plant them: append and create only
backup(aws)
say(f"append a fake {PROFILE} profile to {aws}")
if not dry:
    aws.parent.mkdir(parents=True, exist_ok=True)
    existing = aws.read_text(encoding="utf-8") if aws.exists() else ""
    sep = "" if not existing or existing.endswith("\n") else "\n"
    with aws.open("a", encoding="utf-8") as f:
        f.write(f"{sep}\n{PROFILE}\naws_access_key_id = {tokens[0]}\naws_secret_access_key = {tokens[1]}\n")
fake_ssh = ssh / f"id_ed25519_{tokens[0]}"
say(f"create a fake key file in {ssh} (its name starts with id_ed25519_hny)")
if not dry:
    ssh.mkdir(parents=True, exist_ok=True)
    fake_ssh.write_text(f"-----BEGIN OPENSSH PRIVATE KEY-----\n{tokens[2]}\n{tokens[3]}\n-----END OPENSSH PRIVATE KEY-----\n", encoding="utf-8")
    if os.name != "nt": fake_ssh.chmod(0o600)

# 4. wire the hook last, merging into the user's settings
if args.plant_only:
    print("\nNothing was changed." if dry else "\nPlanted. Now wire ~/.claude/hooks/honeytokens.py into your agent's own hooks (see the README).")
    sys.exit(0)
backup(settings)
hooks = data.setdefault("hooks", {})
for event, matcher in EVENTS.items():
    entry = {"hooks": [{"type": "command", "command": command}]}
    if matcher: entry = {"matcher": matcher, **entry}
    if not any(ours(e) for e in hooks.get(event, [])):
        hooks.setdefault(event, []).append(entry)
say(f"add {', '.join(EVENTS)} hooks running `{command}` to {settings}")
if not dry:
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

print("\nDone." if not dry else "\nNothing was changed.")
if not dry:
    print("Test it in a NEW session: ask your agent to list the files in ~/.ssh. It should stop with HONEYTOKEN TRIPPED.")
    print("Then start another session (that one stays locked). Undo everything: python setup_honeytokens.py --uninstall")
