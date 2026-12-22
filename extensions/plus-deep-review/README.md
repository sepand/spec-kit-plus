# plus-deep-review

Four independent reviews of a finished feature: standards, spec, security and side effects. Command:
`/speckit-plus-deep-review-run`.

It runs after `/speckit-converge`, and stops at once if converge added tasks. Every finding is checked again before it is
reported. It writes `review.md` in the feature folder and never changes product code.
