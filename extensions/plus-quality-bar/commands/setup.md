---
description: "Choose the project's own checks and limits in four questions"
---

# Set up the quality bar

## User Input

```text
$ARGUMENTS
```

The bar is one file, `.specify/memory/quality-bar.json`. It holds only checks that a command or a pattern can
decide. If the file exists, show it and ask what to change.

## 1. Look before you ask

Read the project's manifests, scripts, linter settings, CI files, constitution and test setup. Run each candidate
check once and time it. Never install a tool here: name what is missing and let the user decide.

## 2. Ask at most four questions

Ask one at a time, each with your recommendation and the reason, so that "yes" is a full answer.

1. **Which checks?** Recommend the ones that exist and pass today: types, lint, unit tests.
2. **Block or warn?** Recommend block: a warning during a long run is easily missed.
3. **How long may all checks take together?** Recommend 90 seconds. The most that works is 170, because the
   event that runs them stops after 180. Slower checks belong in CI.
4. **Which project rules do people keep repeating?** Offer the ones you found written in the constitution or
   CLAUDE.md that a text pattern can decide.

Do not invent a number such as "80% coverage". Measure today's value and hold that.

## 3. Write the file

```json
{
  "mode": "block",
  "max_seconds": 90,
  "checks": [
    { "name": "lint", "command": "npm run lint", "why": "Agreed style, passes today" }
  ],
  "patterns": [
    { "name": "no-raw-colors", "pattern": "#[0-9a-fA-F]{6}\\b", "files": "src/**/*.css", "message": "use a design token" }
  ],
  "exceptions": [
    { "rule": "no-raw-colors", "file": "src/legacy.css", "reason": "removed in the redesign", "expires": "2027-03-01" }
  ],
  "ignore": ["vendor/*"]
}
```

Leave out the lists you do not need. `*` in a file pattern also matches folders. Patterns look only at lines a
change adds, so old code is not reported.

## 4. Prove it

For each check and pattern, make a small violation, confirm that `python .specify/extensions/plus-quality-bar/scripts/quality.py start` followed by `check` reports it, and
undo it. Run `off` at the end. A check that you never saw fail is not proven: say so.

Report the bar in plain words, with how long it takes. Offer, but do not make, a one-line pointer to it in the
constitution.
