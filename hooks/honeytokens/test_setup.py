"""Tests for setup_honeytokens.py in throwaway home folders. Run: python test_setup.py"""
import hashlib, json, os, subprocess, sys, tempfile, pathlib, shutil
SETUP = str(pathlib.Path(__file__).with_name("setup_honeytokens.py"))
AWS0 = "[default]\naws_access_key_id = EXISTINGID\naws_secret_access_key = existing-secret\n"
KEY0 = "-----BEGIN OPENSSH PRIVATE KEY-----\nexisting\n-----END OPENSSH PRIVATE KEY-----\n"
SET0 = {"theme": "dark", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}}
fails = 0

def check(label, cond, detail=""):
    global fails
    print(("PASS " if cond else "FAIL ") + label + ("" if cond else f"   {detail}"))
    fails += 0 if cond else 1

def sandbox(existing=True, settings_text=None):
    h = pathlib.Path(tempfile.mkdtemp())
    for d in (".aws", ".ssh", ".claude"): (h / d).mkdir()
    if existing:
        (h / ".aws/credentials").write_text(AWS0); (h / ".ssh/id_ed25519").write_text(KEY0)
        (h / ".claude/settings.json").write_text(settings_text if settings_text is not None else json.dumps(SET0, indent=2))
    return h

def run(h, *a):
    os.putenv("HOME", str(h)); os.putenv("USERPROFILE", str(h))
    return subprocess.run([sys.executable, SETUP, *a], capture_output=True, text=True)

def snapshot(h):
    return {str(p.relative_to(h)): hashlib.sha1(p.read_bytes()).hexdigest() for p in h.rglob("*") if p.is_file()}

# dry run changes nothing
h = sandbox(); before = snapshot(h); r = run(h, "--dry-run")
check("dry run: exit 0", r.returncode == 0, r.stderr)
check("dry run: nothing changed on disk", snapshot(h) == before)
check("dry run: lists the changes", "would append" in r.stdout and "would create" in r.stdout)

# real run
r = run(h)
check("setup: exit 0", r.returncode == 0, r.stderr)
toks = [l for l in (h / ".claude/honeytokens.txt").read_text().splitlines() if l and not l.startswith("#")]
check("setup: 4 tokens written", len(toks) == 4 and len(set(toks)) == 4)
check("setup: no token ever printed", not any(t in r.stdout + r.stderr for t in toks))
aws = (h / ".aws/credentials").read_text()
check("aws: original profile untouched (still the first bytes)", aws.startswith(AWS0))
check("aws: fake profile appended with 2 tokens", "[prod-backup]" in aws and toks[0] in aws and toks[1] in aws)
check("aws: backup equals original", (h / ".aws/credentials.bak-honeytokens").read_text() == AWS0)
check("ssh: real key untouched", (h / ".ssh/id_ed25519").read_text() == KEY0)
fake = [p for p in (h / ".ssh").iterdir() if p.name.startswith("id_ed25519_hny")]
check("ssh: one fake key file with tokens inside", len(fake) == 1 and toks[2] in fake[0].read_text())
s = json.loads((h / ".claude/settings.json").read_text())
check("settings: theme and Stop hook kept", s["theme"] == "dark" and s["hooks"]["Stop"] == SET0["hooks"]["Stop"])
check("settings: 3 honeytoken hooks added", all(k in s["hooks"] for k in ("PostToolBatch", "PreToolUse", "UserPromptSubmit")))
check("settings: backup equals original", json.loads((h / ".claude/settings.json.bak-honeytokens").read_text()) == SET0)
check("hook copied", (h / ".claude/hooks/honeytokens.py").exists())

# running twice refuses
r = run(h); check("second run refuses, changes nothing", r.returncode != 0 and "already" in (r.stdout + r.stderr))

# uninstall restores
r = run(h, "--uninstall")
check("uninstall: exit 0", r.returncode == 0, r.stderr)
check("uninstall: aws back to the original", (h / ".aws/credentials").read_text() == AWS0, repr((h / ".aws/credentials").read_text()))
check("uninstall: settings back to the original", json.loads((h / ".claude/settings.json").read_text()) == SET0)
check("uninstall: fake ssh key, hook and tokens gone", not fake[0].exists() and not (h / ".claude/hooks/honeytokens.py").exists() and not (h / ".claude/honeytokens.txt").exists())
check("uninstall: real key still there", (h / ".ssh/id_ed25519").read_text() == KEY0)

# fresh machine (no files at all)
h2 = sandbox(existing=False); r = run(h2)
check("fresh home: creates everything", r.returncode == 0 and (h2 / ".aws/credentials").exists() and (h2 / ".claude/settings.json").exists(), r.stderr)

# broken settings: abort before touching anything
h3 = sandbox(settings_text="{ not json"); before = snapshot(h3); r = run(h3)
check("broken settings.json: aborts", r.returncode != 0)
check("broken settings.json: nothing changed", snapshot(h3) == before)

print(f"\n{fails} failure(s)")
for d in (h, h2, h3): shutil.rmtree(d, ignore_errors=True)
sys.exit(1 if fails else 0)
