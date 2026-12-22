---
description: "Settle every open decision in the spec by asking questions in rounds"
---

# Deep interview

## User Input

```text
$ARGUMENTS
```

Ask until nothing important is assumed. Vanilla `__SPECKIT_COMMAND_CLARIFY__` asks up to five questions; this goes on
until no decision is open. Use one or the other, not both.

This command needs a person to answer. If nobody can, stop and say so. Never answer for them.

## 1. Prepare

Find the feature folder with Spec Kit's own script, whichever is installed, and use the `FEATURE_DIR` it prints:
`pwsh .specify/scripts/powershell/check-prerequisites.ps1 -Json -PathsOnly` or
`bash .specify/scripts/bash/check-prerequisites.sh --json --paths-only`. If it reports no feature, stop and say so.
Do not guess the folder from names or dates.

Read `spec.md`, the constitution, `GLOSSARY.md` and `docs/adr/` if they exist, and the code the feature touches.

List the decisions this feature still needs, and which ones depend on others. Look for: who may do what, what happens
when things go wrong or are empty, limits and amounts, what is kept and for how long, what is out of scope, words with
two meanings, and how anyone will know that it works.

Facts are your job: look them up in the code or documents. Ask the user only for decisions.

## 2. Ask in rounds

In each round, ask every question that does not depend on another open question, at most five at a time. Number them
and give your recommendation, worded so that "yes" accepts it:

```text
**Q1 - Who can delete a note?** Only its writer, or anyone in the team?
Recommended: only the writer, because deleting cannot be undone. OK?
```

Use plain words and real examples ("Ana deletes a note Ben is reading: what does Ben see?"). If an answer conflicts
with the code, the glossary or an earlier answer, say so and ask which one is right. Then wait for the answers.

After each round, save the answers before you ask more, work out which questions are now open, and go on. "You decide"
is an answer: use your recommendation and mark it as yours. If the user wants to stop, stop, and list what is still
open.

## 3. Save each answer

- **In `spec.md`,** the way vanilla clarify does it, so that planning reads it: under `## Clarifications` and
  `### Session YYYY-MM-DD`, add `- Q: <question> → A: <answer>`. Then change the requirement, scenario, edge case or
  success measure it affects, and remove any text it makes wrong. The spec says what and why, not how.
- **In `GLOSSARY.md`** at the project root, only when a word needed settling: `**Word**:` with one or two sentences,
  and `_Avoid_:` with the words not to use. Only words special to this project.
- **In `docs/adr/NNNN-title.md`,** only when all three are true: it is hard to undo, it would surprise a later
  reader, and there was a real alternative. One to three sentences: the situation, the decision and the reason.
  Technical choices that matter go here, or in the closing message for `__SPECKIT_COMMAND_PLAN__`, never in the spec.

## 4. Finish

When no decision is open, sum up the decisions in a few lines and ask the user to confirm that this is what they mean.
Correct what they correct. Check that the spec has no contradictions and no `[NEEDS CLARIFICATION]` left.

Report how many decisions were settled, which files changed, and anything left open. Next is
`__SPECKIT_COMMAND_PLAN__`: include any technical wishes the user gave as text to pass to it.
