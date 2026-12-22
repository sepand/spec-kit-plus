#!/usr/bin/env python3
"""Start the plus-progress hook, or do nothing if the extension is gone or disabled.

progress.py copies this file to .specify/progress/launch.py and points the Claude Code hooks
at that copy. It sits outside the extension folder on purpose: `specify extension remove`
deletes the folder but not the hooks, and a hook whose script is missing fails on every
tool call.
"""
import json
import os
import runpy
import sys

EXTENSION = "plus-progress"
SPECIFY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    hook = os.path.join(SPECIFY, "extensions", EXTENSION, "scripts", "python", "hook.py")
    try:
        with open(os.path.join(SPECIFY, "extensions", ".registry"), encoding="utf-8") as f:
            entry = json.load(f)["extensions"].get(EXTENSION)
        if not entry or entry.get("enabled") is False:
            return
    except (OSError, ValueError, KeyError, AttributeError):
        pass  # unreadable registry: fall back to whether the hook file exists
    if os.path.isfile(hook):
        runpy.run_path(hook, run_name="__main__")


if __name__ == "__main__":
    main()
