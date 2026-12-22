---
description: "Start the live progress dashboard for an implement run"
---

# Start the progress dashboard

Run this from the repository root. If `python` is not found or does nothing, use `python3`.

```text
python .specify/extensions/plus-progress/scripts/python/progress.py start
```

Then report in one or two lines: the dashboard link exactly as printed, and the current position
(for example "0/200, Phase 1"). Pass on any WARNING or ERROR line, and the line about starting a new
session if it is printed.

This command runs automatically before `__SPECKIT_COMMAND_IMPLEMENT__`. Do not ask questions. If it fails,
say so in one line and let implementation continue: the dashboard is never a reason to stop the work.
