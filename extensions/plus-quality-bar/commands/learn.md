---
description: "Turn a mistake that keeps coming back into a check that catches it"
---

# Learn from a repeated mistake

## User Input

```text
$ARGUMENTS
```

Make a repeated mistake impossible, or at least impossible to miss.

1. **Find the mistake.** Use the one the user named. Otherwise look in recent commits, reverts, review notes,
   `review.md` files in the feature folders and correction notes in CLAUDE.md. It counts once it has happened twice.
   Show the evidence. If nothing qualifies, say so and stop.
2. **Choose the strongest fix that is reasonable**, in this order:
   1. Structure: remove the wrong way, so that only the right way exists.
   2. Types: make the wrong state fail to compile.
   3. A rule in the linter the project already uses, with a message that names the fix.
   4. A pattern in `.specify/memory/quality-bar.json`.
   5. A test of the behaviour.
   6. A written rule, only when it is a matter of judgement. Nothing fails when a written rule is ignored.
3. **Ask before changing anything.** Show the mistake, the fix and why a stronger one does not fit. One question.
4. **Prove it.** Run the new check on the real past mistake and confirm that it fails there. Then confirm that it
   passes on the current code. If it cannot catch the past mistake, do not keep it.

Report the mistake, the fix, and both results.
