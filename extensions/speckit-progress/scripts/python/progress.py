#!/usr/bin/env python3
"""plus-progress: live progress dashboard for /speckit-implement.

Usage: python .specify/extensions/plus-progress/scripts/python/progress.py <command>

  start      install the hooks if needed, mark a new implement run, serve and open the page, print the status
  status     one-screen text summary
  link       print the dashboard links
  reset      archive the current history and start a fresh baseline
  serve      serve the dashboard on http://localhost:7777
  ensure     install or repair the Claude Code hooks only
  uninstall  remove the Claude Code hooks (history is kept)
"""
from __future__ import annotations

import http.server
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True  # keep __pycache__ out of the project
import hook as hook_module  # noqa: E402
import launch  # noqa: E402

HOOK = os.path.join(HERE, "hook.py")
WEB = os.path.join(os.path.dirname(os.path.dirname(HERE)), "web", "index.html")
ROOT = hook_module.ROOT
DATA = hook_module.OUT
HOME = os.path.join(hook_module.SPECIFY, "progress")
PAGE = os.path.join(HOME, "index.html")
LAUNCHER = os.path.join(HOME, "launch.py")
# The hook command holds this machine's Python path, so it belongs in the personal settings file.
SETTINGS = os.path.join(ROOT, ".claude", "settings.local.json")
SHARED_SETTINGS = os.path.join(ROOT, ".claude", "settings.json")
PORT = int(os.environ.get("SPECKIT_PROGRESS_PORT") or 7777)  # the same for every checkout, so that it is easy to remember
URL = f"http://localhost:{PORT}"
TOOLS = "Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell"
EVENTS = {
    "PostToolUse": TOOLS,
    "PostToolUseFailure": TOOLS,
    "UserPromptSubmit": None,
    "Stop": None,
}


def fwd(p: str) -> str:
    return p.replace("\\", "/")


def show(p: str) -> str:
    return fwd(os.path.relpath(p, ROOT))


def is_ours(entry) -> bool:
    """True for our hooks, including those of the loose-file version that predates the extension."""
    command = fwd(str(entry.get("command", ""))) if isinstance(entry, dict) else ""
    return ".specify/progress/launch.py" in command or ".specify/progress/hook.py" in command


class SettingsError(Exception):
    pass


def read_settings(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except ValueError as ex:
        raise SettingsError(f"{show(path)} is not valid JSON ({ex}); it was not changed.")
    hooks = data.get("hooks", {}) if isinstance(data, dict) else None
    if not isinstance(hooks, dict) or not all(isinstance(g, list) for g in hooks.values()):
        raise SettingsError(f"{show(path)} has an unexpected structure; it was not changed.")
    return data


def without_ours(settings):
    """Return a copy of settings with our hook entries, and only those, taken out."""
    out = json.loads(json.dumps(settings))
    hooks = out.get("hooks", {})
    for event in list(hooks):
        kept = []
        for group in hooks[event]:
            entries = group.get("hooks") if isinstance(group, dict) else None
            if isinstance(entries, list) and any(is_ours(h) for h in entries):
                group["hooks"] = [h for h in entries if not is_ours(h)]
                if not group["hooks"]:
                    continue
            kept.append(group)
        hooks[event] = kept
        if not kept and settings["hooks"][event]:
            del hooks[event]
    if not hooks and settings.get("hooks"):
        del out["hooks"]
    return out


def with_ours(settings):
    out = without_ours(settings)
    command = f'"{fwd(sys.executable)}" "{fwd(LAUNCHER)}"'
    for event, matcher in EVENTS.items():
        group = {"matcher": matcher} if matcher else {}
        group["hooks"] = [{"type": "command", "command": command, "timeout": 15, "async": True}]
        out.setdefault("hooks", {}).setdefault(event, []).append(group)
    return out


def update_settings(path, change) -> bool:
    before = read_settings(path)
    after = change(before)
    if after == before:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    hook_module.write_atomic(path, json.dumps(after, indent=2, ensure_ascii=False) + "\n")
    return True


def git_ignores(path) -> bool:
    try:
        return subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT, capture_output=True).returncode != 1
    except OSError:
        return True  # no git: nothing can be committed by accident


def same_text(a, b) -> bool:
    try:
        with open(a, encoding="utf-8") as x, open(b, encoding="utf-8") as y:
            return x.read() == y.read()
    except (OSError, ValueError):
        return False


def check_main_checkout():
    """In a worktree, say so if the main checkout's hooks are missing or too old to send us its events."""
    common = launch.git_common_dir(ROOT)
    if not common or not os.path.isfile(os.path.join(ROOT, ".git")) or os.path.basename(common) != ".git":
        return
    main_root = os.path.dirname(common)
    try:
        settings = read_settings(os.path.join(main_root, ".claude", "settings.local.json"))
    except SettingsError:
        settings = {}
    launcher = os.path.join(main_root, ".specify", "progress", "launch.py")
    if without_ours(settings) != settings and same_text(launcher, os.path.join(HERE, "launch.py")):
        return
    print("WARNING: this is a git worktree, and the Claude desktop app runs the hooks of the main checkout, "
          "which are missing or out of date, so the dashboard may not update. Install or update plus-progress "
          f"in {fwd(main_root)}, then run its progress.py ensure there.")


def ensure():
    os.makedirs(HOME, exist_ok=True)
    with open(os.path.join(HOME, ".gitignore"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Generated by the plus-progress extension: this machine's history and page.\n*\n")
    shutil.copyfile(WEB, PAGE)
    shutil.copyfile(os.path.join(HERE, "launch.py"), LAUNCHER)
    moved = update_settings(SHARED_SETTINGS, without_ours)
    changed = update_settings(SETTINGS, with_ours)
    print(("Installed" if changed else "Already installed") + f": progress hooks in {show(SETTINGS)}")
    if moved:
        print(f"Removed the old progress hooks from {show(SHARED_SETTINGS)}.")
    if changed:
        print("If the dashboard does not update, start a new Claude Code session so it loads the hooks.")
        if not git_ignores(SETTINGS):
            print(f"WARNING: git does not ignore {show(SETTINGS)}. Add it to .gitignore: it holds paths from this machine.")
    check_main_checkout()


def uninstall():
    changed = [show(p) for p in (SETTINGS, SHARED_SETTINGS) if update_settings(p, without_ours)]
    print(f"Removed the progress hooks from {', '.join(changed)}." if changed else "No progress hooks were installed.")
    print(f"History is kept in {show(DATA)}. Delete {show(HOME)} if you no longer want it.")


def fire(event: str):
    subprocess.run([sys.executable, HOOK], input=json.dumps({"hook_event_name": event}).encode(), check=False)


def load_status():
    try:
        with open(os.path.join(DATA, "status.js"), encoding="utf-8") as f:
            s = f.read()
        return json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))
    except (OSError, ValueError):
        return None


def link():
    if served_repository() == repository():
        print(f"Dashboard: {URL}")
    else:
        print(f"Dashboard: file:///{fwd(PAGE).lstrip('/')}")
        print(f"NOT SERVED: {URL} works only while the serve command runs.")


def status():
    d = load_status()
    if not d:
        print("No progress data yet. Run the start command first.")
        return
    tasks = d["tasks"]
    done = [t for t in tasks if t["done"]]
    mvp = [t for t in tasks if t["mvp"]]
    print(d["feature"]["title"] or "(no feature yet)")
    print(f"  tasks.md : {d['feature']['tasks_path']}")
    print(f"  overall  : {len(done)}/{len(tasks)} ({round(100 * len(done) / max(len(tasks), 1))}%)"
          f"   MVP: {sum(t['done'] for t in mvp)}/{len(mvp)}")
    nxt = next((t for t in tasks if not t["done"]), None)
    if nxt:
        cur = next(p for p in d["phases"] if p["num"] == nxt["phase"])
        print(f"  phase    : {cur['num']} - {cur['name']}")
        print(f"  next     : {nxt['id']} {nxt['desc'][:90]}")
    for k, c in (d.get("commands") or {}).items():
        print(f"  {k:<9}: {c['status']} - {c['summary']}  ({c['ts']})")
    print(f"  activity : {d.get('activity')}, last event {d['generated_at']}")
    if d["feature"].get("parse_error"):
        print(f"  WARNING  : {d['feature']['parse_error']}")
    link()


def reset():
    dest = os.path.join(DATA, "archive", f"reset-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
    moved = False
    os.makedirs(DATA, exist_ok=True)
    with hook_module.Lock(os.path.join(DATA, ".lock")) as lock:
        if not lock.held:
            sys.exit("ERROR: the history is being written to right now. Nothing was changed; try again in a moment.")
        for name in ("state.json", "events.jsonl", "status.js", "deferred"):
            src = os.path.join(DATA, name)
            if os.path.exists(src):
                os.makedirs(dest, exist_ok=True)
                os.replace(src, os.path.join(dest, name))
                moved = True
    if moved:
        print(f"Archived the previous history to {show(dest)}")
    fire("manual")
    print("Fresh baseline written.")


def repository() -> str:
    """What all checkouts of this project have in common."""
    return fwd(launch.git_common_dir(ROOT) or os.path.normcase(os.path.realpath(ROOT)))


def served_repository():
    """The repository whose dashboard is on our port, or None if there is no dashboard there."""
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{PORT}/repository", timeout=1) as r:
            return json.load(r)["plus-progress"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def checkouts():
    """This checkout, the main one and every worktree of the repository."""
    found = [ROOT]
    common = launch.git_common_dir(ROOT)
    if common:
        if os.path.basename(common) == ".git":
            found.append(os.path.dirname(common))
        trees = os.path.join(common, "worktrees")
        for name in os.listdir(trees) if os.path.isdir(trees) else []:
            try:
                with open(os.path.join(trees, name, "gitdir"), encoding="utf-8") as f:
                    found.append(os.path.dirname(os.path.join(trees, name, f.read().strip())))
            except OSError:
                pass  # removed just now
    return found


def latest_status():
    """(checkout, status.js) of the checkout with the latest hook event, or None."""
    best = None
    for root in checkouts():
        path = os.path.join(root, ".specify", "progress", "data", "status.js")
        try:
            at = os.path.getmtime(path)
            if best is None or at > best[0]:
                with open(path, "rb") as f:
                    best = (at, root, f.read())
        except OSError:
            pass  # no dashboard there, or it is being replaced; the page asks again in 2 seconds
    return best and best[1:]


class Dashboard(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.partition("?")[0]
        try:
            if path in ("/", "/index.html"):
                with open(WEB, "rb") as f:
                    self.reply("text/html; charset=utf-8", f.read())
            elif path == "/repository":
                self.reply("application/json", json.dumps({"plus-progress": repository()}).encode())
            elif path == "/data/status.js" and (latest := latest_status()):
                name = os.path.basename(os.path.realpath(latest[0]))
                self.reply("text/javascript; charset=utf-8",
                           latest[1] + f"\nwindow.SPECKIT_CHECKOUT = {json.dumps(name)};\n".encode())
            else:
                self.send_error(404)
        except ConnectionError:
            pass  # the page was closed

    def reply(self, kind, body):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # a line every 2 seconds would fill the session


class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # on Windows it lets two servers share one port


def serve():
    ensure()
    try:
        server = Server(("127.0.0.1", PORT), Dashboard)
    except OSError as ex:
        there = served_repository()
        if there == repository():
            print(f"Already running: {URL}")
            return
        what = f"the dashboard of {there}" if there else f"another program ({ex})"
        sys.exit(f"ERROR: port {PORT} is used by {what}. Stop that first, or set SPECKIT_PROGRESS_PORT to another port.")
    print(f"Serving the dashboard on {URL}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def serve_in_background() -> bool:
    """Serve the page from a process that outlives this command. True once it answers."""
    if served_repository() == repository():
        return True
    # Prefer the main checkout: a worktree may be deleted while the server still runs.
    script = os.path.abspath(__file__)
    common = launch.git_common_dir(ROOT)
    if common and os.path.basename(common) == ".git":
        main_script = os.path.join(os.path.dirname(common), os.path.relpath(script, ROOT))
        script = main_script if os.path.isfile(main_script) else script
    options = {"start_new_session": True}
    if os.name == "nt":
        options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    try:
        # Not in ROOT: on Windows a running process locks the folder it was started in.
        subprocess.Popen([sys.executable, script, "serve"], cwd=os.path.expanduser("~"), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
    except OSError:
        return False
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if served_repository() == repository():
            return True
        time.sleep(0.2)
    return False


def start():
    ensure()
    fire("SpeckitRunStart")
    # Set SPECKIT_PROGRESS_NO_OPEN to only print the link, for example in tests.
    if not os.environ.get("SPECKIT_PROGRESS_NO_OPEN") and serve_in_background():
        try:
            webbrowser.open(URL)
        except (OSError, webbrowser.Error):
            pass  # the link is printed below
    status()


COMMANDS = {f.__name__: f for f in (start, status, link, reset, serve, ensure, uninstall)}


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    except AttributeError:
        pass
    command = COMMANDS.get(sys.argv[1].lower() if len(sys.argv) > 1 else "")
    if not command:
        print(__doc__)
        sys.exit(2)
    try:
        command()
    except SettingsError as ex:
        print(f"ERROR: {ex}")
        sys.exit(1)


if __name__ == "__main__":
    main()
