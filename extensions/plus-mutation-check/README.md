# plus-mutation-check

Checks that the tests would notice a fault. After `/speckit-implement` it makes small faults, called mutants, in the
lines the feature changed, such as `>` turned into `>=`. If the tests still pass, they miss something. Claude then sorts
each survivor and adds the missing test. Command: `/speckit-plus-mutation-check-run`.

A test added this way passes at once, because the code is already right. The mutant takes the place of the red step: the
test must fail on the mutant and pass on the real code. The script checks both.

It writes `tdd/mutation.md` in the feature folder. It never changes product code, never hides a mutant and has no score
target. Without a tool, or when time runs out, the result is "not measured", never "passed".

## What it needs

Python, git, and [StrykerJS](https://stryker-mutator.io/docs/stryker-js/introduction/) in your project. It installs nothing
itself. For Vitest:

```text
npm i --save-dev @stryker-mutator/core @stryker-mutator/vitest-runner
```

and a `stryker.config.json` next to that `package.json`:

```json
{ "testRunner": "vitest" }
```

Your other Stryker settings are kept, except those that would hide a result or touch your real files: score limits,
`incremental`, `inPlace` and reporters. StrykerJS works in a copy of the folder that holds its settings. Its Vitest runner
does not support Browser Mode. Other languages and `.vue` or `.svelte` files are reported as not measured;
`/speckit-tdd-verify` can use the tool named in your TDD profile for those.

## Limits

To change these starting values, write `.specify/memory/mutation-check.json`:

```json
{ "max_seconds": 300, "max_shown": 7, "max_rounds": 2, "ignore": ["src/generated/*"] }
```

| Setting | Meaning |
|---|---|
| `max_seconds` | Time for one run of the tool. Above 540, Claude has to run it in the background |
| `max_shown` | Survivors to work on in one round. The report says how many more there are |
| `max_rounds` | Times that tests are added and the survivors tried again |
| `ignore` | Files to leave alone. `*` also matches folders |

## Which lines count

The lines changed since the implement run started, committed or not. The starting commit comes from `plus-quality-bar`. If
that is not there, it is where the branch left the default branch, or else the commit before this feature's `spec.md` was
added. If none of these is known, it asks for one: `/speckit-plus-mutation-check-run --base <commit>`.
