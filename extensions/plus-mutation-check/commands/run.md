---
description: "Check that the tests would notice a fault in the lines this feature changed, and add the tests that are missing"
---

# Check the tests with mutants

## User Input

```text
$ARGUMENTS
```

A mutant is a small fault made on purpose in a copy of the code. A mutant that survives is a fault that no test notices.
Find the survivors in the lines this feature changed, and close the gaps that matter. There is no score to reach.

Run commands from the repository root. If `python` is not found or does nothing, use `python3`. The first run can take five
minutes, so give the call a time limit of ten minutes, or run it in the background and wait for it. If
`.specify/memory/mutation-check.json` sets `max_seconds` above 540, use the background.

If the user input is `status`, run `python .specify/extensions/plus-mutation-check/scripts/mutants.py status`, report the
result and stop.

## 1. Find the survivors

Run `python .specify/extensions/plus-mutation-check/scripts/mutants.py run`. Add `--base <commit>` only if the user named a
commit.

- **No open survivors**, or nothing to measure: go to step 4.
- **NOT MEASURED**: go to step 4 and say why. If no test runs the changed files, the feature has no working tests: say that
  first. Never install a tool, change a setting or raise a limit to get past it. If
  some survivors are listed too, go on with those.

## 2. Sort each survivor

Open the code at each place, read what `spec.md` says about it, and pick one:

| What you see | What to do |
|---|---|
| The spec asks for this, and a test is missing or too weak | Step 3 |
| The change makes no difference that anyone could see | `sort <ID> equivalent <reason>` |
| The code does something the spec does not ask for | `sort <ID> not-in-spec <reason>`. Ask the user in your report: remove the code, or add it to the spec? |
| The real code is wrong | `sort <ID> bug <reason>`. Do not fix it here. Offer to add it as a new behaviour and take it through `__SPECKIT_COMMAND_TDD_RUN__` |

`sort` is a command of the same script: `python .specify/extensions/plus-mutation-check/scripts/mutants.py sort M2 equivalent
"only the wording of a log line"`. The reason must be true for this place, not general. If you are not sure that a change is
invisible, it is not equivalent.

## 3. Add the missing tests

- Make an existing test stricter, or add one, in the project's own style. One good test often catches several mutants.
- Take the expected value from the spec, never from what the code returns now. If the spec does not give it, the survivor is
  `not-in-spec`.
- Name the test after the behaviour, not after the mutant.
- Change tests only. Never change product code to catch a mutant, never add a `Stryker disable` comment, never leave a file
  out, and never loosen another test.

Then run `python .specify/extensions/plus-mutation-check/scripts/mutants.py again`. It tries the same mutants once more. A
test counts only if it passes on the real code and fails on the mutant, and the script checks both.

If survivors are still open, go back to step 2 with the ones it lists, until it says that the rounds are used. Then stop.

If the feature has `tdd/cycle-log.md`, append one entry for each test you added, in that file's own format, with the mutant
as its `red` evidence. If this run commits its work, commit the tests in the same way.

## 4. Report

The script wrote `tdd/mutation.md` in the feature folder. Do not edit it. Tell the user in a few lines:

- how many mutants were tried, how many the tests caught before and after, and which tests you added
- every survivor that is still open, `not-in-spec` or `bug`, and how many were not listed
- what was not measured, and why. This is never a pass. If StrykerJS is missing, name the packages and let the user decide

A good result does not prove that the spec is right or that something is not missing: mutants only test code that exists.
