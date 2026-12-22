---
description: "Manage the progress dashboard: link, reset, serve, ensure or uninstall"
---

# Manage the progress dashboard

## User Input

```text
$ARGUMENTS
```

Take the first word of the user input as the sub-command. If it is empty or not in this table, show the table
and stop.

| Sub-command | What it does |
|---|---|
| `link` | Prints the dashboard links |
| `reset` | Archives the current history and starts a fresh baseline. Deletes nothing |
| `serve` | Serves the dashboard on http://127.0.0.1:8765. It keeps running, so run it in the background |
| `ensure` | Installs or repairs the Claude Code hooks |
| `uninstall` | Removes the Claude Code hooks and keeps the history. Run it before `specify extension remove plus-progress` |

Run this from the repository root. If `python` is not found or does nothing, use `python3`.

```text
python .specify/extensions/plus-progress/scripts/python/progress.py <sub-command>
```

Report the output briefly.
