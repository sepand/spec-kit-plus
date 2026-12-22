# spec-kit-plus

Extra capabilities for [GitHub Spec Kit](https://github.com/github/spec-kit), built as standard Spec Kit
extensions. Spec Kit's own files are never edited, so you can upgrade Spec Kit whenever you like and keep these.

## What you get

| Extension | What it adds | When it runs |
|---|---|---|
| [plus-deep-interview](extensions/plus-deep-interview) | Asks questions until every decision is settled; saves answers, glossary and key decisions | Offered after specify |
| [plus-design-options](extensions/plus-design-options) | Compares two designs, tries out the uncertain part, checks official docs | Offered after plan |
| [plus-progress](extensions/plus-progress) | Live dashboard: tasks done, pace, test results, failures | By itself before implement; summary offered after |
| [plus-quality-bar](extensions/plus-quality-bar) | Catches silenced checkers, skipped or deleted tests, stubs and failing checks | By itself before, during and after implement |
| [tdd](vendor/tdd) ([community](https://github.com/d0whc3r/spec-kit-tdd), unmodified) | A failing test before the code | By itself before implement |
| [plus-app-proof](extensions/plus-app-proof) | Uses the real app and saves evidence for each story | By itself after implement |
| [plus-deep-review](extensions/plus-deep-review) | Reviews standards, spec, security and side effects; reports only proven findings | By itself after converge finds nothing left |

IDs start with `plus-` because the community catalog already has a different extension called `progress`.

## Install or update

```text
python C:\sepand\spec-kit-plus\install.py <your project folder>
```

Then start a new Claude Code session in that project. Run the same command to update. Add `--without tdd` to leave
one out, or `--only plus-progress` to add just one. To switch one off in a project:
`specify extension disable <id>`. It stays off when you update. If you edited `.specify/extensions.yml` by hand,
check it after an update, because updating rewrites the entries of these extensions.

## The flow

1. `/speckit-specify`, then `/speckit-plus-deep-interview-run` (instead of `/speckit-clarify`)
2. `/speckit-plan`, then `/speckit-plus-design-options-run` if the design matters
3. `/speckit-tasks`, then `/speckit-tdd-plan`
4. `/speckit-implement`: dashboard, quality bar, tests first, then proof in the real app
5. `/speckit-converge`: when nothing is left, the deep review starts

Once per project: `/speckit-tdd-setup` and `/speckit-plus-quality-bar-setup`.

Good to know:

- **tdd stops `/speckit-implement`** if its setup or the feature's test list is missing. That is how it was designed.
- **An implement run takes longer and uses more tokens**, because the app is tried out and tests come first. The deep
  review starts four extra agents.
- The quality bar compares text. It sees a removed assertion, but not one that was made weaker.

## When Spec Kit gets a new version

1. Upgrade Spec Kit as usual.
2. Read its release notes. If it now does something natively, remove that extension:
   `specify extension remove <id>`.
3. Run the tests below, then `/speckit-implement` in a small project.

## Tests

Needs Python (tested on 3.12, on Windows), git and the `specify` command:

```text
python tests/run.py
```

They cover the scripts, the installer, a vanilla upgrade and removal. They cannot judge how well an agent follows the
written instructions.

Sources and credits are in [SOURCES.md](SOURCES.md).
