#!/usr/bin/env python3
"""plus-quality-bar: stop a change from quietly lowering the project's quality bar.

Usage: python .specify/extensions/plus-quality-bar/scripts/quality.py <command>

  start    remember the current state; from now on only new problems count
  check    report new problems without ending the watch
  finish   report new problems; end the watch if there are none
  accept   treat every current problem, and the current bar, as agreed (only after the user says yes)
  off      end the watch without checking
  status   show the bar and whether a watch is on
  hook     used by the Stop event: reads the event from stdin

Exit codes: 0 no new problems, 1 problems or an error, 2 (hook only) tell the agent to keep working.
The rules it needs from the project are in .specify/memory/quality-bar.json; without that file only
the built-in rules apply.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import date

DEFAULT_SECONDS = 90
# Not source code: Spec Kit's own files, prose, and generated lock files.
SKIP = [".specify/*", ".claude/*", "specs/*", "*.md", "*.lock", "*package-lock.json", "*pnpm-lock.yaml"]
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|spec)/|[._-](test|spec)s?\.|(^|/)test_|Tests?\.(cs|java|kt)$")
ASSERTION = re.compile(r"\b(expect|assert\w*|should|Assert)\b")
BUILT_IN = [
    ("silenced-checker", re.compile(
        r"@ts-ignore|@ts-nocheck|@ts-expect-error|eslint-disable|biome-ignore|stylelint-disable|#\s*noqa|#\s*type:\s*ignore"
        r"|pylint:\s*disable|istanbul ignore|v8 ignore|pragma:\s*no cover|nosemgrep|gitleaks:allow|Stryker disable"
        r"|#\[allow\(|//\s*nolint|@SuppressWarnings|#pragma warning disable"),
     "a checker was switched off for this code"),
    ("unfinished-work", re.compile(
        r"\b(TODO|FIXME)\b|throw new \w*(Error|Exception)\([^)\n]*[Nn]ot implemented|raise NotImplementedError"
        r"|\b(todo|unimplemented)!\(|catch\s*(\([^)]*\))?\s*\{\s*\}|except[^:\n]*:\s*\n?\s*pass\b"),
     "a stub, a TODO or an error that is swallowed"),
]
SKIPPED_TEST = re.compile(
    r"\b(describe|it|test|context)\.(skip|todo|only)\b|\bx(it|describe|test)\(|\bskip:\s*true|@pytest\.mark\.(skip|xfail)"
    r"|@(unittest\.)?skip\b|\bt\.Skip\(|#\[ignore|@(Disabled|Ignore)\b|\[Ignore")


class Problem(Exception):
    """Something the user must fix before the script can work."""


def find_root():
    d = os.path.dirname(os.path.abspath(__file__))
    while os.path.basename(d) != ".specify":
        parent = os.path.dirname(d)
        if parent == d:
            raise Problem("this script is not inside a .specify folder; install the extension first")
        d = parent
    return os.path.dirname(d)


ROOT = os.environ.get("QUALITY_BAR_ROOT") or find_root()
BAR = os.path.join(ROOT, ".specify", "memory", "quality-bar.json")
HOME = os.path.join(ROOT, ".specify", "quality-bar")
STATE = os.path.join(HOME, "state.json")


def git(*args, ok=(0,), stdin=None):
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT, input=stdin, capture_output=True)
    if r.returncode not in ok:
        raise Problem(f"git {args[0]} failed: {r.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return r.stdout.decode("utf-8", "replace")


def is_git():
    try:
        return git("rev-parse", "--is-inside-work-tree", ok=(0, 128)).strip() == "true"
    except OSError:
        return False


def current_commit():
    head = git("rev-parse", "--verify", "-q", "HEAD", ok=(0, 1, 128)).strip()
    return head or git("hash-object", "-t", "tree", "--stdin", stdin=b"").strip()  # no commits yet: empty tree


def base_exists(base):
    return subprocess.run(["git", "cat-file", "-e", base + "^{tree}"], cwd=ROOT, capture_output=True).returncode == 0


# ----------------------------------------------------------------- the bar


def load_bar():
    try:
        with open(BAR, encoding="utf-8-sig") as f:
            bar = json.load(f)
    except FileNotFoundError:
        return None
    except ValueError as ex:
        raise Problem(f".specify/memory/quality-bar.json is not valid JSON: {ex}")
    if not isinstance(bar, dict):
        raise Problem(".specify/memory/quality-bar.json must hold an object")
    for key in ("checks", "patterns", "exceptions", "ignore"):
        if not isinstance(bar.setdefault(key, []), list):
            raise Problem(f"quality-bar.json: {key} must be a list")
    for c in bar["checks"]:
        if not isinstance(c, dict) or not c.get("name") or not c.get("command"):
            raise Problem("quality-bar.json: every check needs a name and a command")
    for p in bar["patterns"]:
        if not isinstance(p, dict) or not p.get("name") or not p.get("pattern") or not p.get("message"):
            raise Problem("quality-bar.json: every pattern needs a name, a pattern and a message")
        try:
            re.compile(p["pattern"])
        except re.error as ex:
            raise Problem(f"quality-bar.json: pattern {p['name']} is not a valid regular expression: {ex}")
    for e in bar["exceptions"]:
        try:
            ok = e["rule"] and e["file"] and e["reason"] and date.fromisoformat(e["expires"])
        except (TypeError, KeyError, ValueError):
            ok = False
        if not ok:
            raise Problem("quality-bar.json: every exception needs a rule, file, reason and expires (YYYY-MM-DD)")
    if bar.setdefault("mode", "block") not in ("block", "warn"):
        raise Problem('quality-bar.json: mode must be "block" or "warn"')
    if not isinstance(bar.setdefault("max_seconds", DEFAULT_SECONDS), (int, float)) or bar["max_seconds"] <= 0:
        raise Problem("quality-bar.json: max_seconds must be a positive number")
    return bar


EMPTY = {"checks": [], "patterns": [], "exceptions": [], "ignore": [], "mode": "block", "max_seconds": DEFAULT_SECONDS}


def lowered(before, now):
    """Name each way the bar is lower than it was. Raising it is always fine."""
    if before is None:
        return []
    if now is None:
        return ["quality-bar.json was deleted"]
    out = []
    for key, what in (("checks", "command"), ("patterns", "pattern")):
        current = {x["name"]: x for x in now[key]}
        for x in before[key]:
            y = current.get(x["name"])
            if y is None:
                out.append(f"{key[:-1]} {x['name']} was removed")
            elif y[what] != x[what] or y.get("files") != x.get("files"):
                out.append(f"{key[:-1]} {x['name']} was changed")
    out += [f"exception added for {e['rule']} in {e['file']}" for e in now["exceptions"] if e not in before["exceptions"]]
    out += [f"files now ignored: {g}" for g in now["ignore"] if g not in before["ignore"]]
    if before["mode"] == "block" and now["mode"] == "warn":
        out.append("mode was changed from block to warn")
    return out


# ---------------------------------------------------------------- the change


def matches(path, globs):
    return any(fnmatch.fnmatch(path, g) or fnmatch.fnmatch(path, g.replace("**/", "")) for g in globs)


def read_change(base):
    """Return (added blocks, removed lines, deleted files) between base and the working tree."""
    text = git("diff", "--no-color", "--no-ext-diff", "--unified=0", "-M", base, "--")
    blocks, removed, deleted = [], [], []
    old = new = ""
    header, line_no, open_block = False, 0, None
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            header, open_block = True, None
        elif line.startswith("@@"):
            header, open_block = False, None
            line_no = int(re.match(r"@@ -\S+ \+(\d+)", line).group(1))
        elif header:
            if line.startswith("--- "):
                old = line[4:].rstrip("\t").strip('"')[2:]
            elif line.startswith("+++ "):
                new = line[4:].rstrip("\t").strip('"')
                new = None if new == "/dev/null" else new[2:]
                if new is None:
                    deleted.append(old)
        elif line.startswith("+"):
            if open_block is None:
                open_block = [new, line_no, []]
                blocks.append(open_block)
            open_block[2].append(line[1:])
        elif line.startswith("-"):
            removed.append((new or old, line[1:]))
    for path in git("ls-files", "--others", "--exclude-standard", "-z").split("\0"):
        if path:
            try:
                with open(os.path.join(ROOT, path), "rb") as f:
                    raw = f.read(2_000_000)
            except OSError:
                continue
            if b"\0" not in raw:
                blocks.append([path, 1, raw.decode("utf-8", "replace").splitlines()])
    return blocks, removed, deleted


def finding(rule, where, detail, identity):
    # The offending text is never stored or printed: it can hold a secret.
    digest = hashlib.sha256(identity.encode("utf-8", "replace")).hexdigest()[:16]
    return {"rule": rule, "where": where, "detail": detail, "key": f"{rule}|{where.split(':')[0]}|{digest}"}


def scan(base, bar):
    blocks, removed, deleted = read_change(base)
    skip = SKIP + bar["ignore"]
    rules = [(n, rx, d, None) for n, rx, d in BUILT_IN]
    rules += [(p["name"], re.compile(p["pattern"]), p["message"], p.get("files")) for p in bar["patterns"]]
    out, assertions = [], Counter()
    for path, first, lines in blocks:
        if matches(path, skip):
            continue
        text = "\n".join(lines)
        here = rules + ([("skipped-test", SKIPPED_TEST, "a test was skipped or narrowed", None)] if TEST_FILE.search(path) else [])
        for name, rx, detail, files in here:
            if files and not matches(path, [files] if isinstance(files, str) else files):
                continue
            for m in rx.finditer(text):
                at = text.count("\n", 0, m.start())
                out.append(finding(name, f"{path}:{first + at}", detail, lines[at].strip()))
        if TEST_FILE.search(path):
            assertions[path] += sum(bool(ASSERTION.search(x)) for x in lines)
    for path, line in removed:
        if TEST_FILE.search(path) and path not in deleted and not matches(path, skip) and ASSERTION.search(line):
            assertions[path] -= 1
    for path, n in assertions.items():
        if n < 0:
            out.append(finding("fewer-assertions", path, f"this test file checks {-n} thing(s) less than before", str(n)))
    for path in deleted:
        if TEST_FILE.search(path) and not matches(path, skip):
            out.append(finding("deleted-test", path, "a test file was deleted", path))
    today = date.today().isoformat()
    live = [e for e in bar["exceptions"] if e["expires"] >= today]
    return [f for f in out if not any(e["rule"] == f["rule"] and matches(f["where"].split(":")[0], [e["file"]]) for e in live)]


# ------------------------------------------------------------ project checks


def run_command(command, seconds):
    """Run a check. Return (exit code or None if it timed out, last lines of output)."""
    with tempfile.TemporaryFile() as out:
        flags = {} if os.name == "nt" else {"start_new_session": True}
        p = subprocess.Popen(command, shell=True, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **flags)
        try:
            code = p.wait(timeout=max(seconds, 1))
        except subprocess.TimeoutExpired:
            code = None  # stop the whole tree: the shell's children outlive the shell
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            else:
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()
        out.seek(0)
        text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", out.read().decode("utf-8", "replace"))
    return code, "\n".join([ln.rstrip() for ln in text.splitlines() if ln.strip()][-15:])[-2000:]


def run_checks(bar):
    results, end = {}, time.monotonic() + bar["max_seconds"]
    for c in bar["checks"]:
        left = end - time.monotonic()
        if left <= 0:
            results[c["name"]] = {"status": "not run", "output": ""}
            continue
        code, output = run_command(c["command"], left)
        results[c["name"]] = {"status": "pass" if code == 0 else "timed out" if code is None else "fail", "output": output}
    return results


# -------------------------------------------------------------------- state


def load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state):
    os.makedirs(HOME, exist_ok=True)
    with open(os.path.join(HOME, ".gitignore"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Generated by the plus-quality-bar extension: this machine's watch state.\n*\n")
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f, indent=1)
    os.replace(tmp, STATE)


def feature():
    try:
        with open(os.path.join(ROOT, ".specify", "feature.json"), encoding="utf-8") as f:
            return json.load(f).get("feature_directory")
    except (OSError, ValueError, AttributeError):
        return None


def fingerprint(base):
    """Changes when the code or the bar changes, so an unchanged tree is not checked twice."""
    h = hashlib.sha256(git("diff", "--no-ext-diff", base, "--").encode("utf-8", "replace"))
    for path in sorted(git("ls-files", "--others", "--exclude-standard", "-z").split("\0")):
        if path:
            try:
                s = os.stat(os.path.join(ROOT, path))
                h.update(f"{path}|{s.st_size}|{s.st_mtime_ns}".encode("utf-8", "replace"))
            except OSError:
                pass
    return h.hexdigest()


def evaluate(state):
    """Return (new problems, notes)."""
    bar = load_bar()
    problems = [{"rule": "bar-lowered", "where": ".specify/memory/quality-bar.json", "detail": d} for d in lowered(state["bar"], bar)]
    # A lowered bar must not hide what the agreed bar would have caught.
    agreed = state["bar"] or bar or EMPTY
    extra = {k: [x for x in (bar or EMPTY)[k] if x["name"] not in {y["name"] for y in agreed[k]}] for k in ("checks", "patterns")}
    active = dict(agreed, checks=agreed["checks"] + extra["checks"], patterns=agreed["patterns"] + extra["patterns"])
    known = Counter(state["known"])
    for f in scan(state["base"], active):
        if known[f["key"]] > 0:
            known[f["key"]] -= 1
        else:
            problems.append(f)
    notes = []
    for name, r in run_checks(active).items():
        if r["status"] == "fail" and name not in state["failing"]:
            problems.append({"rule": f"check {name}", "where": "failed", "detail": r["output"] or "no output"})
        elif r["status"] != "pass":
            why = "was already failing before this run" if r["status"] == "fail" else r["status"]
            notes.append(f"check {name}: {why}. This is not a pass.")
    return problems, notes


def report(problems, notes):
    lines = []
    if problems:
        lines.append(f"Quality bar: {len(problems)} new problem(s).")
        lines += [f"- [{p['rule']}] {p['where']}: {p['detail']}" for p in problems]
        lines.append("Fix the cause. Do not silence the check, weaken a test or edit the bar. "
                     "If a problem is justified, explain it to the user and let them decide.")
    else:
        lines.append("Quality bar: no new problems.")
    return "\n".join(lines + [f"NOTE: {n}" for n in notes])


# ----------------------------------------------------------------- commands


def baseline():
    bar = load_bar()
    base = current_commit()
    checks = run_checks(bar) if bar else {}
    save_state({
        "armed": True, "feature": feature(), "base": base, "bar": bar,
        "known": dict(Counter(f["key"] for f in scan(base, bar or EMPTY))),
        "failing": [n for n, r in checks.items() if r["status"] == "fail"],
    })
    return bar, checks


def start():
    if not is_git():
        print("Quality bar: skipped. It compares changes with git, and this folder is not a git repository.")
        return 0
    state = load_state()
    if state.get("armed") and state.get("feature") == feature() and base_exists(state["base"]):
        print("Quality bar: already watching this feature. Earlier problems still count.")
        return 0
    bar, checks = baseline()
    print(f"Quality bar: watching. {len(checks)} project check(s) plus the built-in rules.")
    for name, r in checks.items():
        print(f"  {name}: {r['status']}" + ("  (already failing: it will not count against this run)" if r["status"] == "fail" else ""))
    if bar is None:
        print("No project bar is set, so only the built-in rules apply. The setup command adds your own checks.")
    return 0


def need_watch():
    state = load_state()
    if not state.get("armed"):
        print("Quality bar: no watch is on. The start command begins one.")
        return None
    return state


def check(end=False):
    state = need_watch()
    if state is None:
        return 0
    problems, notes = evaluate(state)
    print(report(problems, notes))
    if end and not problems:
        state["armed"] = False
        save_state(state)
    return 1 if problems else 0


def finish():
    return check(end=True)


def accept():
    if not is_git():
        raise Problem("this folder is not a git repository")
    baseline()
    print("Quality bar: the current state is now the agreed state. The watch stays on.")
    return 0


def off():
    state = load_state()
    if state:
        state["armed"] = False
        save_state(state)
    print("Quality bar: the watch is off. Nothing was checked.")
    return 0


def status():
    bar, state = load_bar(), load_state()
    print(f"Watch: {'on, since commit ' + state['base'][:8] if state.get('armed') else 'off'}")
    if bar is None:
        print("Project bar: not set. Built-in rules only.")
    else:
        print(f"Project bar: mode {bar['mode']}, time limit {bar['max_seconds']} s")
        for c in bar["checks"]:
            print(f"  check {c['name']}: {c['command']}" + (f"  ({c['why']})" if c.get("why") else ""))
        for p in bar["patterns"]:
            print(f"  pattern {p['name']}: {p['message']}")
        for e in bar["exceptions"]:
            print(f"  exception {e['rule']} in {e['file']} until {e['expires']}: {e['reason']}")
    return 0


def hook():
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
    except ValueError:
        event = {}
    state = load_state()
    # stop_hook_active: the agent already had one turn to react. Letting go prevents an endless loop.
    if not state.get("armed") or event.get("stop_hook_active"):
        return 0
    mark = fingerprint(state["base"])
    if state.get("clean") == mark:
        return 0
    problems, notes = evaluate(state)
    if not problems:
        state["clean"] = mark
        save_state(state)
        return 0
    sys.stderr.write(report(problems, notes) + "\n")
    return 2 if (state["bar"] or EMPTY)["mode"] == "block" else 1


COMMANDS = {f.__name__: f for f in (start, check, finish, accept, off, status, hook)}


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    command = COMMANDS.get(sys.argv[1].lower() if len(sys.argv) > 1 else "")
    if not command:
        print(__doc__)
        return 1
    try:
        return command()
    except Problem as ex:
        sys.stderr.write(f"Quality bar ERROR: {ex}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
