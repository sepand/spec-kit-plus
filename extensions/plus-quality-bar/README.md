# plus-quality-bar

Stops an implement run from quietly lowering quality. It remembers the state before `/speckit-implement` and then
reports only what is new:

- a checker switched off (`eslint-disable`, `@ts-ignore`, `# noqa` and others)
- a test skipped, deleted, or with fewer assertions
- stubs, TODOs and errors that are swallowed
- one of your own checks that passed before and fails now
- the bar itself made lower

While the watch is on, Claude cannot end its turn with a new problem without being told once to fix it.

| Command | What it does |
|---|---|
| `/speckit-plus-quality-bar-setup` | Four questions; writes `.specify/memory/quality-bar.json` |
| `/speckit-plus-quality-bar-start` | Starts the watch. Runs by itself before implement |
| `/speckit-plus-quality-bar-check` | Checks and ends the watch. Runs by itself after implement. Also `status`, `accept`, `off` |
| `/speckit-plus-quality-bar-learn` | Turns a mistake that keeps coming back into a check |

It works without setup, using only the built-in rules. The commands in `quality-bar.json` run on your computer, so
review changes to that file as you would review code. It needs Python and git.
