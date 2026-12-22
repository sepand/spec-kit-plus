#!/usr/bin/env python3
"""Start the plus-progress hook, or do nothing if the extension is gone or disabled.

progress.py copies this file to .specify/progress/launch.py and points the Claude Code hooks
at that copy. It sits outside the extension folder on purpose: `specify extension remove`
deletes the folder but not the hooks, and a hook whose script is missing fails on every
tool call.

A session in a git worktree may run the main checkout's hooks (the Claude desktop app does this), so
the event goes to the worktree that the session is in, not to the folder this file is in.
"""
import io
import json
import os
import runpy
import sys

EXTENSION = "plus-progress"
SPECIFY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def hook_in(specify):
    return os.path.join(specify, "extensions", EXTENSION, "scripts", "python", "hook.py")


def git_common_dir(root):
    """The .git folder that all worktrees of a repository share, or None if root is not a checkout."""
    git = os.path.join(root, ".git")
    try:
        if os.path.isfile(git):  # a linked worktree: "gitdir: <repository>/.git/worktrees/<name>"
            with open(git, encoding="utf-8") as f:
                git = os.path.join(root, f.read().partition("gitdir:")[2].strip())
            with open(os.path.join(git, "commondir"), encoding="utf-8") as f:
                git = os.path.join(git, f.read().strip())
        return os.path.normcase(os.path.realpath(git)) if os.path.isdir(git) else None
    except (OSError, ValueError):
        return None


def specify_for(cwd):
    """The .specify folder of the checkout that cwd is in, if it belongs to this repository; else our own."""
    ours = git_common_dir(os.path.dirname(SPECIFY))
    d = cwd if ours and isinstance(cwd, str) and os.path.isabs(cwd) else ""
    while d:
        theirs = os.path.join(d, ".specify")
        if os.path.isfile(hook_in(theirs)) and git_common_dir(d) == ours:
            return theirs
        d = os.path.dirname(d) if os.path.dirname(d) != d else ""
    return SPECIFY


def main():
    raw = b"" if sys.stdin.isatty() else sys.stdin.buffer.read()
    try:
        cwd = json.loads(raw.decode("utf-8", "replace")).get("cwd")
    except (ValueError, AttributeError):
        cwd = None
    specify = specify_for(cwd)
    hook = hook_in(specify)
    try:
        with open(os.path.join(specify, "extensions", ".registry"), encoding="utf-8") as f:
            entry = json.load(f)["extensions"].get(EXTENSION)
        if not entry or entry.get("enabled") is False:
            return
    except (OSError, ValueError, KeyError, AttributeError):
        pass  # unreadable registry: fall back to whether the hook file exists
    if os.path.isfile(hook):
        sys.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8")  # hook.py reads the event again
        runpy.run_path(hook, run_name="__main__")


if __name__ == "__main__":
    main()
