---
description: "Check the change against the quality bar and fix what is new"
scripts:
  py: scripts/quality.py hook
---

# Check the quality bar

## User Input

```text
$ARGUMENTS
```

Run commands from the repository root. If `python` is not found or does nothing, use `python3`.

If the user input is `status`, `off` or `accept`, run `python .specify/extensions/plus-quality-bar/scripts/quality.py <word>`, report the result and stop.
Run `accept` only when the user asked for it in their own words: it makes every current problem the agreed state.

Otherwise:

1. Run `python .specify/extensions/plus-quality-bar/scripts/quality.py finish`.
2. If it lists new problems, fix the cause of each one and run it again. Stay inside the feature: fix what this
   change caused, nothing else.
3. Stop after three rounds, or sooner if a fix needs a decision from the user. Then list what is left and why.

Report what was found, what you fixed and what is left. A check that was already failing, timed out or did not run
is not a pass: name it. The built-in rules compare text, so they cannot see an assertion that was made weaker
without being removed.
