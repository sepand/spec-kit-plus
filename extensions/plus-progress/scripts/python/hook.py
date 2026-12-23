#!/usr/bin/env python3
"""Spec Kit implement progress hook.

Claude Code runs this script on PostToolUse, PostToolUseFailure, Stop and
UserPromptSubmit, through .specify/progress/launch.py (see progress.py). Each run:

  1. reads the hook payload (JSON) from stdin,
  2. re-parses tasks.md and diffs it against the last snapshot, stamping the
     time of every task that flipped [ ] -> [X] (or back),
  3. records build/test/typecheck/lint results and the files being edited,
  4. writes data/status.js, which the dashboard page reloads every few seconds.

It never prints anything and always exits 0, so it can never block or
slow down Claude. Errors go to data/hook-errors.log.

Environment overrides (used for testing):
  SPECKIT_TASKS          path to a tasks.md to watch instead of the active feature's
  SPECKIT_PROGRESS_OUT   output directory instead of .specify/progress/data
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback
from datetime import datetime, timezone



def find_specify(start):
    """Return the .specify directory that contains this installed extension."""
    d = start
    while os.path.basename(d) != ".specify":
        parent = os.path.dirname(d)
        if parent == d:
            raise RuntimeError(f"{start} is not inside a .specify directory; install the extension first")
        d = parent
    return d


SPECIFY = find_specify(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(SPECIFY)
# History lives outside the extension folder: updating an extension deletes that folder.
OUT = os.environ.get("SPECKIT_PROGRESS_OUT") or os.path.join(SPECIFY, "progress", "data")

MAX_EVENTS_KEPT = 2000      # events.jsonl is trimmed to this many lines
MAX_EVENTS_SHOWN = 300      # events embedded in status.js
MAX_FILES = 60
MAX_FAILURES = 40
MAX_COMMANDS = 60

TASK_RE = re.compile(r"^- \[([ xX])\] (T\d{3,})((?: \[P\])?)((?: \[US\d+\])?) (.*)$")
PHASE_RE = re.compile(r"^## Phase (\d+):\s*(.+?)\s*$")
CHECKPOINT_RE = re.compile(r"^\*\*Checkpoint\*\*:\s*(.+)$")
GOAL_RE = re.compile(r"^\*\*(Goal|Purpose)\*\*:\s*(.+)$")
FILE_RE = re.compile(r"\bin ([A-Za-z0-9_.\-/\[\]]+\.[A-Za-z0-9]+)\s*$")
TASK_REF_RE = re.compile(r"\bT\d{3,}\b")

# MVP membership is read from tasks.md itself (works for any feature):
#   * phases whose heading contains "MVP" (the template's 🎯 MVP marker), plus Phases 1-2;
#   * task IDs/ranges named on a line that also says "MVP" and "required" (e.g. a Polish
#     purpose line "T188–T193 are required before the public MVP release").
# If no phase carries an MVP marker, every task counts as MVP.
RANGE_RE = re.compile(r"\b(T\d{3,})(?:\s*[–\-]\s*(T\d{3,}))?\b")

# A tool name counts only where a command can start, so "pip install pytest" is not a test run.
RUN = r"(?:^|[;&|(]\s*|\b\w+=\S*\s+|\bpython[\d.]* -m |\b(?:uv|poetry|pipenv|bundle) (?:run|exec) |\b(?:npx|bunx|pnpm exec|pnpm|yarn) )"
PM = r"\b(?:npm|pnpm|yarn|bun) (?:run )?"
CMD_KINDS = [
    ("e2e", re.compile(r"playwright (?!install)|test:e2e|" + RUN + r"cypress run", re.I)),
    ("test", re.compile(
        r"vitest|test:unit|" + PM + r"test\b|" + RUN + r"(?:jest|pytest|unittest|rspec)\b"
        r"|\bcargo (?:test|nextest)\b|\bgo test\b|\bdotnet test\b|\bgradlew?\b.*\btest\b"
        r"|\bmvnw?\b.*\b(?:test|verify)\b|\bmix test\b|\b(?:make|just) test\b", re.I | re.M)),
    ("typecheck", re.compile(r"\btsc\b|typecheck|" + RUN + r"(?:mypy|pyright)\b|\bcargo check\b", re.I | re.M)),
    ("lint", re.compile(
        r"eslint|\blint\b|prettier --check|" + RUN + r"(?:ruff|flake8|rubocop)\b|\bclippy\b|\bgolangci-lint\b",
        re.I | re.M)),
    ("build", re.compile(
        r"vite build|" + PM + r"build\b|\b(?:cargo|go|dotnet) build\b|\bgradlew?\b.*\b(?:build|assemble)\b"
        r"|\bmvnw?\b.*\bpackage\b|\b(?:make|just) build\b", re.I)),
    ("install", re.compile(
        r"\b(?:npm|pnpm|yarn|bun) (?:install|ci|i|add)\b|\bpip3? install\b|\buv (?:sync|add|pip install)\b|\bpoetry install\b",
        re.I)),
]


HEREDOC_RE = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?^\s*\1\s*$", re.S | re.M)
QUOTED_RE = re.compile(r"'[^'\n]*'|\"[^\"\n]*\"")


def classify_command(cmd: str):
    """Classify a shell command by what it runs, ignoring heredoc bodies and quoted strings
    (a heredoc that merely mentions "playwright" is not an e2e run)."""
    head = QUOTED_RE.sub(" ", HEREDOC_RE.sub(" ", cmd))
    return next((k for k, rx in CMD_KINDS if rx.search(head)), None)


def now_iso() -> str:
    fake = os.environ.get("SPECKIT_NOW")  # testing only: pretend the event happened at this ISO time
    if fake:
        return fake
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --------------------------------------------------------------------------- io


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_atomic(path, text):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    for attempt in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:  # Windows: a reader may hold the file for a moment
            time.sleep(0.05 * (attempt + 1))
    os.replace(tmp, path)


class Lock:
    """Tiny cross-process lock: parallel tool calls fire several hooks at once. Check `held` before writing."""

    def __init__(self, path, wait=3.0, stale=15.0):
        self.path, self.wait, self.stale, self.held = path, wait, stale, False
        self.owner = f"{os.getpid()}-{time.time_ns()}"

    def __enter__(self):
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, self.owner.encode())
                os.close(fd)
                self.held = True
                return self
            except (FileExistsError, PermissionError):  # Windows: PermissionError while the file is being deleted
                try:
                    if time.time() - os.path.getmtime(self.path) > self.stale:
                        os.remove(self.path)  # its hook was stopped before it could let go
                        continue
                except OSError:
                    pass
                if time.time() > deadline:
                    return self
                time.sleep(0.05)

    def __exit__(self, *exc):
        if not self.held:
            return
        for _ in range(20):
            try:
                with open(self.path, encoding="utf-8") as f:
                    if f.read() != self.owner:  # taken over as stale: it is another hook's lock now
                        return
                os.remove(self.path)
                return
            except FileNotFoundError:
                return
            except OSError:  # Windows: another hook may be looking at it
                time.sleep(0.02)


# ---------------------------------------------------------------------- tasks.md


def locate_tasks():
    env = os.environ.get("SPECKIT_TASKS")
    if env:
        return env
    feature = read_json(os.path.join(SPECIFY, "feature.json"), {})
    fdir = feature.get("feature_directory")
    if fdir:
        return os.path.join(ROOT, fdir, "tasks.md")
    specs = os.path.join(ROOT, "specs")
    if not os.path.isdir(specs):
        return None
    cands = sorted(d for d in os.listdir(specs) if os.path.isfile(os.path.join(specs, d, "tasks.md")))
    return os.path.join(specs, cands[-1], "tasks.md") if cands else None


def parse_tasks(path):
    with open(path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    title, phases, tasks = "", [], []
    phase = None
    section = ""
    for i, line in enumerate(lines, 1):
        if not title and line.startswith("# "):
            title = line[2:].strip()
        m = PHASE_RE.match(line)
        if m:
            name = m.group(2)
            story = re.search(r"User Story (\d+)", name)
            phase = {
                "num": int(m.group(1)),
                "name": name,
                "story": f"US{story.group(1)}" if story else None,
                "mvp": "MVP" in name or int(m.group(1)) <= 2,
                "priority": (re.search(r"Priority: (P\d)", name) or [None, None])[1],
                "goal": "",
                "checkpoint": "",
                "line": i,
                "tasks": [],
            }
            phases.append(phase)
            section = ""
            continue
        if line.startswith("## ") and phase is not None and not PHASE_RE.match(line):
            phase = None  # left the phase list (Dependencies, Strategy, …)
            continue
        if phase is None:
            continue
        if line.startswith("### "):
            section = line[4:].strip()
            continue
        m = GOAL_RE.match(line)
        if m and not phase["goal"]:
            phase["goal"] = m.group(2).strip()
            continue
        m = CHECKPOINT_RE.match(line)
        if m:
            phase["checkpoint"] = m.group(1).strip()
            continue
        m = TASK_RE.match(line)
        if m:
            desc = m.group(5).strip()
            fm = FILE_RE.search(desc)
            path_ = fm.group(1) if fm else ""
            low = desc.lower()
            is_test = (
                section.lower().startswith("tests")
                or path_.startswith("tests/")
                or low.startswith("write ")
                or "(tests first)" in section.lower() and ("test" in low.split(",")[0])
            )
            tid = m.group(2)
            refs = sorted(set(TASK_REF_RE.findall(desc)) - {tid})
            t = {
                "id": tid,
                "done": m.group(1) in "xX",
                "p": bool(m.group(3)),
                "story": m.group(4).strip()[1:-1] if m.group(4) else None,
                "phase": phase["num"],
                "section": section,
                "kind": "test" if is_test else ("manual" if low.startswith("run ") else "impl"),
                "file": path_,
                "desc": desc,
                "refs": refs,
                "line": i,
                "mvp": phase["mvp"],
            }
            tasks.append(t)
            phase["tasks"].append(tid)
    extra = set()
    for line in lines:
        if "MVP" in line and "required" in line.lower() and not TASK_RE.match(line):
            for a, b in RANGE_RE.findall(line):
                lo, hi = int(a[1:]), int((b or a)[1:])
                extra.update(f"T{n:03d}" for n in range(lo, hi + 1))
    any_marker = any("MVP" in p["name"] for p in phases)
    for t in tasks:
        t["mvp"] = (not any_marker) or t["mvp"] or t["id"] in extra
    return title, phases, tasks


# --------------------------------------------------------------- command results


def response_text(resp):
    if resp is None:
        return ""
    if isinstance(resp, str):
        return resp
    if isinstance(resp, dict):
        parts = []
        for k in ("stdout", "stderr", "output", "error", "content", "result"):
            v = resp.get(k)
            if isinstance(v, str):
                parts.append(v)
            elif isinstance(v, list):
                parts.extend(x.get("text", "") if isinstance(x, dict) else str(x) for x in v)
        return "\n".join(parts) if parts else json.dumps(resp)[:20000]
    if isinstance(resp, list):
        return "\n".join(x.get("text", "") if isinstance(x, dict) else str(x) for x in resp)
    return str(resp)


def exit_code_of(resp):
    if isinstance(resp, dict):
        for k in ("exit_code", "exitCode", "returnCode", "return_code", "code", "status"):
            v = resp.get(k)
            if isinstance(v, int):
                return v
        if resp.get("interrupted") is True:
            return -1
    return None


ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def summarise(kind, text, failed_event, code):
    """Return (status, summary) from tool output. status: pass | fail | unknown."""
    t = ANSI.sub("", text or "")
    fails = passes = None
    summary = ""
    m = re.search(r"Tests?\s+(?:(\d+)\s+failed\s*\|\s*)?(\d+)\s+passed(?:\s*\|\s*(\d+)\s+skipped)?", t)
    if m:  # vitest
        fails = int(m.group(1) or 0)
        passes = int(m.group(2))
        summary = f"{passes} passed" + (f", {fails} failed" if fails else "")
    m2 = re.search(r"Tests?\s+(\d+)\s+failed(?!\s*\|)", t)
    if m2 and fails is None:
        fails, summary = int(m2.group(1)), f"{m2.group(1)} failed"
    m = re.search(r"(\d+) passed[^\n]*?(?:\((\d[\d.]*m?s)\))?", t) if kind == "e2e" else None
    if m and passes is None:
        passes = int(m.group(1))
        mf = re.search(r"(\d+) failed", t)
        fails = int(mf.group(1)) if mf else 0
        summary = f"{passes} passed" + (f", {fails} failed" if fails else "")
    if kind == "test" and passes is None and fails is None:
        # pytest "2 failed, 5 passed in 0.1s"; cargo "5 passed; 2 failed"; dotnet "Failed: 2, Passed: 5"
        got = {}
        for n, word in re.findall(r"\b(\d+) (passed|failed|error)s?\b", t):
            got[word] = got.get(word, 0) + int(n)
        for word, n in re.findall(r"\b(Passed|Failed):\s*(\d+)", t):
            got[word.lower()] = got.get(word.lower(), 0) + int(n)
        if got:
            passes, fails = got.get("passed", 0), got.get("failed", 0) + got.get("error", 0)
            summary = f"{passes} passed" + (f", {fails} failed" if fails else "")
    m = re.search(r"Found (\d+) errors?", t)
    if m:  # tsc
        fails = int(m.group(1))
        summary = f"{fails} type error(s)"
    elif kind == "typecheck":
        n = len(re.findall(r"error TS\d+", t))
        if n:
            fails, summary = n, f"{n} type error(s)"
    m = re.search(r"✖\s*(\d+) problems?\s*\((\d+) errors?, (\d+) warnings?\)", t)
    if m:  # eslint
        fails = int(m.group(2))
        summary = f"{m.group(2)} error(s), {m.group(3)} warning(s)"
    if kind == "build" and re.search(r"built in [\d.]+m?s", t):
        summary = summary or "built"
    if kind == "build" and re.search(r"^\s*error\b|Build failed|ERR!", t, re.I | re.M) and not summary:
        summary = "build reported errors"
        fails = fails or 1
    if re.search(r"npm ERR!|Missing script", t) and not summary:
        summary = "npm error"
        fails = fails or 1

    if failed_event or (code is not None and code != 0):
        status = "fail"
    elif fails:
        status = "fail"
    else:
        # PostToolUse only fires for commands that succeeded; non-zero exits arrive as PostToolUseFailure.
        status = "pass"
    if not summary:
        last = [ln.strip() for ln in t.splitlines() if ln.strip()]
        summary = (last[-1] if last else "")[:160]
        mcode = re.match(r"Exit code (-?\d+)", t.strip())
        if status == "fail" and mcode:
            summary = f"exit {mcode.group(1)} · {summary}"
    return status, summary[:200]


def tail_lines(text, n=12):
    t = ANSI.sub("", text or "")
    lines = [ln.rstrip() for ln in t.splitlines() if ln.strip()]
    return "\n".join(lines[-n:])[-2000:]


# ------------------------------------------------------------------------- main


def rel(path):
    if not path:
        return ""
    p = path.replace("\\", "/")
    r = ROOT.replace("\\", "/")
    if p.lower().startswith(r.lower() + "/"):
        return p[len(r) + 1:]
    return p


def archive_feature(state):
    """Move state.json + events.jsonl of the previous feature to data/archive/<feature>-<stamp>/."""
    slug = os.path.basename(os.path.dirname(state.get("tasks_path") or "unknown")) or "unknown"
    dest = os.path.join(OUT, "archive", f"{slug}-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
    os.makedirs(dest, exist_ok=True)
    for name in ("state.json", "events.jsonl", "status.js"):
        src = os.path.join(OUT, name)
        if os.path.exists(src):
            os.replace(src, os.path.join(dest, name))


def already_recorded(state, payload, ts):
    """True if this event came before: in a worktree both its own and the main checkout's hooks may run."""
    sid, use = payload.get("session_id"), payload.get("tool_use_id")
    if not sid:
        return False
    key = "|".join((sid, str(payload.get("hook_event_name")), use or ""))
    seen = state.setdefault("recent_events", {})
    last = seen.pop(key, None)
    seen[key] = ts
    for old in list(seen)[:-50]:
        del seen[old]
    # Events without a tool ID (a prompt, the end of a turn) are the same one only if they come together.
    return last is not None and (
        bool(use) or (datetime.fromisoformat(ts) - datetime.fromisoformat(last)).total_seconds() < 3)


def handle(payload):
    """Record this event, after any that had to wait. If another hook keeps the lock, leave the event for the next one."""
    os.makedirs(OUT, exist_ok=True)
    ts = now_iso()
    with Lock(os.path.join(OUT, ".lock")) as lock:
        if not lock.held:
            defer(payload, ts)
            return
        for path in deferred():
            event = read_json(path, None)
            try:
                if event:
                    record(event["payload"], event["ts"])
            except Exception:
                log_error(f"DEFERRED: {path}")  # one bad event must not hold up the rest
            try:
                os.remove(path)
            except OSError:
                pass  # still open elsewhere; already_recorded() skips it next time
        record(payload, ts)


def defer(payload, ts):
    folder = os.path.join(OUT, "deferred")
    os.makedirs(folder, exist_ok=True)
    write_atomic(os.path.join(folder, f"{time.time_ns():020d}-{os.getpid()}.json"), json.dumps({"ts": ts, "payload": payload}))


def deferred():
    """Events that found the lock taken, oldest first."""
    folder = os.path.join(OUT, "deferred")
    names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    return [os.path.join(folder, n) for n in names if n.endswith(".json")]


def record(payload, ts):
    """Update the state and the dashboard with one event. Only while holding the lock."""
    state_path = os.path.join(OUT, "state.json")
    events_path = os.path.join(OUT, "events.jsonl")
    event = payload.get("hook_event_name") or ("manual" if not payload else "unknown")
    tool = payload.get("tool_name") or ""
    tin = payload.get("tool_input") or {}
    if not isinstance(tin, dict):
        tin = {}

    state = read_json(state_path, {})
    tasks_path = locate_tasks()
    # A different feature became active (new /speckit-specify, feature.json changed):
    # archive the old feature's history so task IDs (T001…) never collide.
    if state.get("tasks_path") and tasks_path and rel(state["tasks_path"]) != rel(tasks_path):
        archive_feature(state)
        state = {}
    new_events = []
    first_run = not state
    if already_recorded(state, payload, ts):
        return

    def emit(etype, **kw):
        e = {"ts": ts, "type": etype}
        e.update(kw)
        new_events.append(e)

    state.setdefault("created_at", ts)
    state.setdefault("completions", {})       # id -> iso | null (null = already done before monitoring)
    state.setdefault("runs", [])
    state.setdefault("commands", {})          # kind -> last result
    state.setdefault("command_history", [])
    state.setdefault("failures", [])
    state.setdefault("files", [])
    state.setdefault("tool_counts", {})
    state.setdefault("session_ids", [])

    sid = payload.get("session_id")
    if sid and sid not in state["session_ids"]:
        state["session_ids"] = (state["session_ids"] + [sid])[-10:]

    # ---- run start / stop
    if event == "UserPromptSubmit":
        prompt = str(payload.get("prompt") or "")
        if "speckit-implement" in prompt or "speckit.implement" in prompt:
            state["runs"].append({"started_at": ts, "prompt": prompt[:200]})
            state["runs"] = state["runs"][-20:]
            emit("run_start", text=prompt[:200])
        state["activity"] = "working"
    elif event == "SpeckitRunStart":  # sent by progress.py start (before_implement extension hook)
        last = state["runs"][-1]["started_at"] if state["runs"] else None
        recent = last and (datetime.fromisoformat(ts) - datetime.fromisoformat(last)).total_seconds() < 300
        if not recent:
            state["runs"].append({"started_at": ts, "prompt": "/speckit-implement (extension hook)"})
            state["runs"] = state["runs"][-20:]
            emit("run_start", text="/speckit-implement started")
        state["activity"] = "working"
    elif event == "Stop":
        state["activity"] = "idle"
        state["idle_since"] = ts
        emit("stop", text="Claude finished its turn (waiting for you)")
    elif event == "SessionStart":
        emit("session_start", text=str(payload.get("source") or ""))
    elif event in ("PostToolUse", "PostToolUseFailure"):
        state["activity"] = "working"
        state["tool_counts"][tool] = state["tool_counts"].get(tool, 0) + 1

    # ---- file edits
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit") and event.startswith("PostToolUse"):
        fp = rel(tin.get("file_path") or tin.get("notebook_path") or "")
        tasks_md = rel(locate_tasks() or "")
        if fp and not fp.startswith((".specify/progress/", ".specify/extensions/")) and fp != tasks_md:
            entry = {"ts": ts, "path": fp, "tool": tool, "ok": event == "PostToolUse"}
            files = [f for f in state["files"] if f["path"] != fp]
            prev = next((f for f in state["files"] if f["path"] == fp), None)
            entry["count"] = (prev or {}).get("count", 0) + 1
            state["files"] = ([entry] + files)[:MAX_FILES]
            if event == "PostToolUseFailure":
                err = response_text(payload.get("tool_response") or payload.get("error"))
                state["failures"] = ([{"ts": ts, "what": f"{tool} {fp}", "detail": tail_lines(err, 6)}]
                                     + state["failures"])[:MAX_FAILURES]
                emit("edit_failed", text=f"{tool} failed on {fp}")
            else:
                emit("edit", text=f"{tool} {fp}", path=fp)

    # ---- shell commands
    if tool in ("Bash", "PowerShell") and event.startswith("PostToolUse"):
        cmd = str(tin.get("command") or "")
        kind = classify_command(cmd)
        resp = payload.get("tool_response")
        if resp is None:
            resp = payload.get("error")
        failed_event = event == "PostToolUseFailure"
        text = response_text(resp)
        code = exit_code_of(resp)
        if kind:
            status, summary = summarise(kind, text, failed_event, code)
            rec = {"ts": ts, "kind": kind, "status": status, "summary": summary,
                   "command": cmd[:300], "tail": tail_lines(text) if status == "fail" else ""}
            state["commands"][kind] = rec
            state["command_history"] = ([rec] + state["command_history"])[:MAX_COMMANDS]
            emit(f"cmd_{status}", text=f"{kind}: {summary}", kind=kind, command=cmd[:160])
            if status == "fail":
                state["failures"] = ([{"ts": ts, "kind": kind, "what": f"{kind}: {cmd[:120]}", "detail": rec["tail"]}]
                                     + state["failures"])[:MAX_FAILURES]
        elif failed_event:
            state["failures"] = ([{"ts": ts, "what": f"{tool}: {cmd[:120]}", "detail": tail_lines(text, 6)}]
                                 + state["failures"])[:MAX_FAILURES]
            emit("cmd_fail", text=f"{tool} command failed: {cmd[:120]}", kind="other")

    # ---- tasks.md diff
    title, phases, tasks = ("", [], [])
    parse_error = None
    if tasks_path and os.path.isfile(tasks_path):
        try:
            title, phases, tasks = parse_tasks(tasks_path)
        except Exception as ex:  # keep last good snapshot
            parse_error = f"{type(ex).__name__}: {ex}"
    else:
        parse_error = f"tasks.md not found ({tasks_path})"

    if tasks:
        prev_done = set(state.get("done_ids", []))
        done_now = {t["id"] for t in tasks if t["done"]}
        if first_run or "done_ids" not in state:
            for tid in done_now:
                state["completions"].setdefault(tid, None)
            emit("baseline", text=f"Monitoring started: {len(done_now)}/{len(tasks)} already done")
        else:
            byid = {t["id"]: t for t in tasks}
            for tid in sorted(done_now - prev_done):
                state["completions"][tid] = ts
                emit("task_done", id=tid, text=byid[tid]["desc"][:160])
            for tid in sorted(prev_done - done_now):
                state["completions"].pop(tid, None)
                if tid in byid:
                    emit("task_reopened", id=tid, text=byid[tid]["desc"][:160])
        state["done_ids"] = sorted(done_now)
        state["last_tasks_mtime"] = os.path.getmtime(tasks_path)

    # Relative, so moving the project folder does not look like a change of feature.
    state["tasks_path"] = rel(tasks_path) or state.get("tasks_path")
    state["last_event"] = {"ts": ts, "event": event, "tool": tool}
    state["updated_at"] = ts

    # ---- persist events
    if new_events:
        with open(events_path, "a", encoding="utf-8", newline="\n") as f:
            for e in new_events:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    events = []
    try:
        with open(events_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        if len(lines) > MAX_EVENTS_KEPT:
            lines = lines[-MAX_EVENTS_KEPT:]
            write_atomic(events_path, "".join(lines))
        for ln in lines[-MAX_EVENTS_SHOWN:]:
            try:
                events.append(json.loads(ln))
            except Exception:
                pass
    except FileNotFoundError:
        pass

    write_atomic(state_path, json.dumps(state, indent=1, ensure_ascii=False))

    status = {
        "schema": 1,
        "generated_at": ts,
        "feature": {"title": title, "tasks_path": rel(tasks_path or ""), "parse_error": parse_error},
        "phases": phases,
        "tasks": tasks,
        "completions": state["completions"],
        "runs": state["runs"],
        "activity": state.get("activity", "unknown"),
        "idle_since": state.get("idle_since"),
        "last_event": state["last_event"],
        "commands": state["commands"],
        "command_history": state["command_history"],
        "failures": state["failures"],
        "files": state["files"],
        "tool_counts": state["tool_counts"],
        "monitor_started_at": state["created_at"],
        "events": events[::-1],
    }
    blob = json.dumps(status, ensure_ascii=False, separators=(",", ":"))
    write_atomic(os.path.join(OUT, "status.js"), "window.SPECKIT_STATUS = " + blob + ";\n")


def log_error(about):
    try:
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, "hook-errors.log"), "a", encoding="utf-8") as f:
            f.write(f"--- {now_iso()}\n{traceback.format_exc()}\n{about}\n")
    except Exception:
        pass


def main():
    raw = ""
    try:
        if not sys.stdin.isatty():
            raw = sys.stdin.buffer.read().decode("utf-8", "replace")
        payload = json.loads(raw) if raw.strip() else {}
        if os.environ.get("SPECKIT_PROGRESS_DEBUG") or os.path.exists(os.path.join(OUT, ".debug")):
            os.makedirs(OUT, exist_ok=True)
            with open(os.path.join(OUT, "payload-debug.jsonl"), "a", encoding="utf-8") as f:
                f.write(raw.strip()[:20000] + "\n")
        handle(payload)
    except Exception:
        log_error(f"PAYLOAD: {raw[:2000]}")
    sys.exit(0)


if __name__ == "__main__":
    main()
