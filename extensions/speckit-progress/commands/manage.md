---
description: "Live progress dashboard: start (default), status, link, serve, reset, ensure or uninstall"
---

# Progress dashboard

## User Input

```text
$ARGUMENTS
```

Take the first word of the user input as the sub-command. If it is empty, use `start`. If it is not in this table, show
the table and stop.

| Sub-command | What it does |
|---|---|
| `start` | Installs the hooks if needed, marks a new implement run, prints the link and the position |
| `status` | Prints a short summary |
| `link` | Prints the dashboard link |
| `serve` | Serves the dashboard on http://localhost:7777. It keeps running, so run it in the background |
| `reset` | Archives the current history and starts a fresh baseline. Deletes nothing |
| `ensure` | Installs or repairs the Claude Code hooks |
| `uninstall` | Removes the Claude Code hooks and keeps the history. Run it before `specify extension remove plus-progress` |

Run this from the repository root. If `python` is not found or does nothing, use `python3`.

```text
python .specify/extensions/plus-progress/scripts/python/progress.py <sub-command>
```

If `start` or `link` prints `NOT SERVED`, also run `serve` in the background, and give http://localhost:7777 as the link.
If `serve` prints an ERROR, pass it on and give the `file:///` link instead. Report the output briefly.
