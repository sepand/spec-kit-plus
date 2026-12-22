---
description: "Use the real app like a person would and save evidence for each user story"
---

# Prove it in the real app

## User Input

```text
$ARGUMENTS
```

A ticked task is a claim. This command checks the claim by using the app itself. It changes no product code.

## 1. Decide what to prove

Find the feature folder with Spec Kit's own script, whichever is installed, and use the `FEATURE_DIR` it prints:
`pwsh .specify/scripts/powershell/check-prerequisites.ps1 -Json -PathsOnly` or
`bash .specify/scripts/bash/check-prerequisites.sh --json --paths-only`. If it reports no feature, stop and say so.
Do not guess the folder from names or dates.

Read `spec.md` and `tasks.md`. Take every user story whose tasks are all ticked, except tasks that only a person can
do. If the user input names a story, take only that one. If no story is finished, say "App proof: skipped, no finished
story" and stop.

For each story, list its acceptance scenarios. Those are what you prove, including the error cases.

## 2. Get the app guide

`.specify/memory/app-proof.md` says how to run this app. If it exists, follow it, and correct it where it is wrong.
If not, work it out from the repository, without asking the user anything you can find yourself, and write it with
these parts:

- **What a person touches:** web page, command line, API, desktop app, or library.
- **Start:** the exact command, and the sign that it is ready to use, not only that something answers.
- **Drive:** how to use it from here. Prefer what the project already has, such as Playwright. Otherwise use a
  browser tool for a web page, the real command for a command line, and HTTP for an API. A library's surface is its
  public functions, called from a small script outside the source folders.
- **Keep apart:** the port and data folder to use so that a copy the user has open is not touched.
- **Clean up:** how to stop exactly what was started.

Never put a password, key or token in the guide: name where it comes from.

## 3. Use it

Start the app, then go through each scenario on the path a person would take. Do not call internals, set state
directly, or use a mock, unless the project already replaces that outside service.

Save what you saw in `FEATURE_DIR/proof/`: a screenshot, the command with its output and exit code, or the request
with its response. Show the action and the result. Also check what the action should leave behind, such as a saved
file. Leave out personal data and secrets.

If a scenario fails, run it once more to rule out a slip of yours, then record what happened. Do not fix the code
here and do not change the scenario until it passes.

Stop only what you started, by its process id or the tool that started it, never by program name. Remove temporary
data that you made. Keep the evidence.

## 4. Write the verdict

Write `FEATURE_DIR/proof.md`:

```markdown
# App proof: <feature>

Date, commit, and how the app was run.

| Story | Scenario | Verdict | Evidence |
|---|---|---|---|
| US1 | 1. Prints the slug | PROVEN | proof/us1-1.txt |
```

Verdicts: **PROVEN** means you saw it happen. **FAILED** means you saw it go wrong: add what was expected and what
happened. **BLOCKED** means you could not try it: add the reason and what is needed. Never write PROVEN for something
you only read in the code or in a test result.

Report the counts, each FAILED and BLOCKED scenario in one line, and the path to `proof.md`. If anything failed, say
clearly that the story is not finished, and offer to reopen its tasks in `tasks.md`. Reopen them only if the user agrees.
