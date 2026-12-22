---
description: "Start watching an implement run for new quality problems"
---

# Start the quality bar

Run this from the repository root. If `python` is not found or does nothing, use `python3`.

```text
python .specify/extensions/plus-quality-bar/scripts/quality.py start
```

Report the result in one or two lines, including any check that already fails. Do not ask questions.

While the watch is on:

- Fix the cause of a problem. Never silence a checker, skip or delete a test, remove an assertion, leave a stub,
  or edit `.specify/memory/quality-bar.json` to get past a check.
- If a rule is wrong for this case, say so in your report and let the user decide.

If the command fails, say so in one line and let implementation continue. Do not claim that quality was checked.
