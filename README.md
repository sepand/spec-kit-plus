# spec-kit-plus

Extra capabilities for [GitHub Spec Kit](https://github.com/github/spec-kit), built as standard Spec Kit
extensions. Spec Kit's own files are never edited, so you can upgrade Spec Kit whenever you like and keep these.

## Extensions

| Extension | What it adds | When it runs | Status |
|---|---|---|---|
| [plus-progress](extensions/plus-progress) | Live dashboard: tasks done, pace, test results, failures | Before and after implement | Ready |
| [tdd](https://github.com/d0whc3r/spec-kit-tdd) (community, not ours) | Failing test first | Before implement | Trial run next |
| plus-quality-bar | Enforces quality limits and turns repeated mistakes into checks | Before implement, and while Claude works | Planned |
| plus-app-proof | Drives the real app and saves evidence that it works | After implement | Planned |
| plus-deep-review | Reviews standards, spec, security and side effects; reports only proven findings | After converge | Planned |
| plus-deep-interview | Asks questions until every decision is settled | After specify | Planned |
| plus-design-options | Compares two designs and prototypes the uncertain parts | After plan | Planned |

IDs start with `plus-` because the community catalog already has a different extension called `progress`.

## Install

Run in the project that uses Spec Kit:

```text
specify extension add --dev C:\sepand\spec-kit-plus\extensions\plus-progress
```

`--dev` installs a copy. To update it after this repo changes, run the same command with `--force` added.
`specify extension update` skips it, because it only updates extensions listed in a catalog.

## When Spec Kit gets a new version

1. Upgrade Spec Kit as usual.
2. Read its release notes. If it now does something natively, remove that extension:
   `specify extension remove <id>`.
3. Run the tests below, then `/speckit-implement` in a small project.

## Tests

Needs only Python (tested on 3.12, on Windows):

```text
python -m unittest discover tests
```

Sources and credits are in [SOURCES.md](SOURCES.md).
