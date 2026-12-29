# spec-kit-plus

Extra capabilities for [GitHub Spec Kit](https://github.com/github/spec-kit), built as standard Spec Kit
extensions. Spec Kit's own files are never edited, so you can upgrade Spec Kit whenever you like and keep these.

## What you get

| Extension | What it adds | When it runs |
|---|---|---|
| [plus-deep-interview](extensions/plus-deep-interview) | Asks questions until every decision is settled; saves answers, glossary and key decisions | Offered after specify |
| [plus-design-options](extensions/plus-design-options) | Compares two designs, tries out the uncertain part, checks official docs | Offered after plan |
| [speckit-progress](extensions/speckit-progress) | Live dashboard at http://localhost:7777: tasks done, pace, test results, failures | By itself before implement, or any time with **`/speckit-progress`** |
| [plus-quality-bar](extensions/plus-quality-bar) | Catches silenced checkers, skipped or deleted tests, stubs and failing checks | By itself before, during and after implement |
| [tdd](vendor/tdd) ([community](https://github.com/d0whc3r/spec-kit-tdd), unmodified) | A failing test before the code | By itself before implement |
| [plus-mutation-check](extensions/plus-mutation-check) | Makes small faults in the changed JavaScript or TypeScript lines and adds a test for each one the tests miss | By itself after implement |
| [plus-app-proof](extensions/plus-app-proof) | Uses the real app and saves evidence for each story | By itself after implement |
| [plus-deep-review](extensions/plus-deep-review) | Reviews standards, spec, security and side effects; reports only proven findings | By itself after converge finds nothing left |

IDs start with `plus-` because the community catalog already has a different extension called `progress`. The dashboard's
folder is named after its command, but its ID, for `--only` and `specify extension`, is `plus-progress`:

```text
/speckit-progress           start the dashboard and open it in your browser
/speckit-progress status    short summary; also: link, serve, reset, ensure, uninstall
```

## Install or update

```text
git clone https://github.com/sepand/spec-kit-plus.git
python spec-kit-plus/install.py <your project folder>
```

Then start a new Claude Code session in that project. To update, run `git pull` in the
`spec-kit-plus` folder and the same `install.py` command again. Add `--without tdd` to leave
one out, or `--only plus-progress` to add just one. To switch one off in a project:
`specify extension disable <id>`. It stays off when you update. If you edited `.specify/extensions.yml` by hand,
check it after an update, because updating rewrites the entries of these extensions.

## The flow

1. `/speckit-specify`, then `/speckit-plus-deep-interview-run` (instead of `/speckit-clarify`)
2. `/speckit-plan`, then `/speckit-plus-design-options-run` if the design matters
3. `/speckit-tasks`, then `/speckit-tdd-plan`
4. `/speckit-implement`: dashboard (http://localhost:7777), quality bar, tests first, then the mutation check and proof in
   the real app
5. `/speckit-converge`: when nothing is left, the deep review starts

Once per project: `/speckit-tdd-setup` and `/speckit-plus-quality-bar-setup`. For the mutation check, also
[add StrykerJS](extensions/plus-mutation-check#what-it-needs) to the project.

Good to know:

- **tdd stops `/speckit-implement`** if its setup or the feature's test list is missing. That is how it was designed.
- **An implement run takes longer and uses more tokens**, because the app is tried out and tests come first. The deep
  review starts four extra agents.
- The quality bar compares text. It sees a removed assertion, but not one that was made weaker. The mutation check looks for
  those, in JavaScript and TypeScript.
- **The mutation check needs StrykerJS in the project.** Without it, it says "not measured" and the run goes on. With it,
  one run can take up to 5 minutes; you can change that limit.

## When Spec Kit gets a new version

1. Upgrade Spec Kit as usual.
2. Read its release notes. If it now does something natively, remove that extension:
   `specify extension remove <id>`.
3. Run the tests below, then `/speckit-implement` in a small project.

## Sources, and how to follow their updates

Checked on **2026-12-21**. "Changes" lists every later edit to that one skill, so anything dated after the check is new.

| Extension | Source | Version used | Updates |
|---|---|---|---|
| [plus-deep-interview](extensions/plus-deep-interview) | mattpocock: [grilling](https://github.com/mattpocock/skills/tree/main/skills/productivity/grilling) | [what I used](https://github.com/mattpocock/skills/tree/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/productivity/grilling) | [changes](https://github.com/mattpocock/skills/commits/main/skills/productivity/grilling) |
|  | mattpocock: [domain-modeling](https://github.com/mattpocock/skills/tree/main/skills/engineering/domain-modeling) | [what I used](https://github.com/mattpocock/skills/tree/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/domain-modeling) | [changes](https://github.com/mattpocock/skills/commits/main/skills/engineering/domain-modeling) |
| [plus-design-options](extensions/plus-design-options) | pstack: [architect](https://github.com/cursor/plugins/tree/main/pstack/skills/architect) | [what I used](https://github.com/cursor/plugins/tree/8b0fbc14f93f77c8f7f882a9c9d0d493a857e922/pstack/skills/architect) | [changes](https://github.com/cursor/plugins/commits/main/pstack/skills/architect) |
|  | pstack: [arena](https://github.com/cursor/plugins/tree/main/pstack/skills/arena) | [what I used](https://github.com/cursor/plugins/tree/8b0fbc14f93f77c8f7f882a9c9d0d493a857e922/pstack/skills/arena) | [changes](https://github.com/cursor/plugins/commits/main/pstack/skills/arena) |
|  | mattpocock: [prototype](https://github.com/mattpocock/skills/tree/main/skills/engineering/prototype) | [what I used](https://github.com/mattpocock/skills/tree/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/prototype) | [changes](https://github.com/mattpocock/skills/commits/main/skills/engineering/prototype) |
|  | addyosmani: [source-driven-development](https://github.com/addyosmani/agent-skills/tree/main/skills/source-driven-development) | [what I used](https://github.com/addyosmani/agent-skills/tree/6d9652ef3c1d10676d2bd61284e66c86cd3c6b41/skills/source-driven-development) | [changes](https://github.com/addyosmani/agent-skills/commits/main/skills/source-driven-development) |
| [plus-quality-bar](extensions/plus-quality-bar) | addyosmani: [constraint-driven-development](https://github.com/addyosmani/agent-skills/tree/main/skills/constraint-driven-development) | [what I used](https://github.com/addyosmani/agent-skills/tree/6d9652ef3c1d10676d2bd61284e66c86cd3c6b41/skills/constraint-driven-development) | [changes](https://github.com/addyosmani/agent-skills/commits/main/skills/constraint-driven-development) |
|  | pstack: [correct](https://github.com/cursor/plugins/tree/main/pstack/skills/correct) | [what I used](https://github.com/cursor/plugins/tree/8b0fbc14f93f77c8f7f882a9c9d0d493a857e922/pstack/skills/correct) | [changes](https://github.com/cursor/plugins/commits/main/pstack/skills/correct) |
| [plus-app-proof](extensions/plus-app-proof) | pstack: [create-verification-skill](https://github.com/cursor/plugins/tree/main/pstack/skills/create-verification-skill) | [what I used](https://github.com/cursor/plugins/tree/8b0fbc14f93f77c8f7f882a9c9d0d493a857e922/pstack/skills/create-verification-skill) | [changes](https://github.com/cursor/plugins/commits/main/pstack/skills/create-verification-skill) |
|  | pstack: [maintain-verification-skill](https://github.com/cursor/plugins/tree/main/pstack/skills/maintain-verification-skill) | [what I used](https://github.com/cursor/plugins/tree/8b0fbc14f93f77c8f7f882a9c9d0d493a857e922/pstack/skills/maintain-verification-skill) | [changes](https://github.com/cursor/plugins/commits/main/pstack/skills/maintain-verification-skill) |
| [plus-deep-review](extensions/plus-deep-review) | mattpocock: [code-review](https://github.com/mattpocock/skills/tree/main/skills/engineering/code-review) | [what I used](https://github.com/mattpocock/skills/tree/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/code-review) | [changes](https://github.com/mattpocock/skills/commits/main/skills/engineering/code-review) |
|  | pstack: [interrogate](https://github.com/cursor/plugins/tree/main/pstack/skills/interrogate) | [what I used](https://github.com/cursor/plugins/tree/8b0fbc14f93f77c8f7f882a9c9d0d493a857e922/pstack/skills/interrogate) | [changes](https://github.com/cursor/plugins/commits/main/pstack/skills/interrogate) |
|  | pstack: [blast-radius](https://github.com/cursor/plugins/tree/main/pstack/skills/blast-radius) | [what I used](https://github.com/cursor/plugins/tree/8b0fbc14f93f77c8f7f882a9c9d0d493a857e922/pstack/skills/blast-radius) | [changes](https://github.com/cursor/plugins/commits/main/pstack/skills/blast-radius) |
|  | addyosmani: [security-and-hardening](https://github.com/addyosmani/agent-skills/tree/main/skills/security-and-hardening) | [what I used](https://github.com/addyosmani/agent-skills/tree/6d9652ef3c1d10676d2bd61284e66c86cd3c6b41/skills/security-and-hardening) | [changes](https://github.com/addyosmani/agent-skills/commits/main/skills/security-and-hardening) |
| [tdd](vendor/tdd) | [d0whc3r/spec-kit-tdd](https://github.com/d0whc3r/spec-kit-tdd) | [v2.0.1](https://github.com/d0whc3r/spec-kit-tdd/tree/v2.0.1) | [changes](https://github.com/d0whc3r/spec-kit-tdd/compare/v2.0.1...main), [releases](https://github.com/d0whc3r/spec-kit-tdd/releases) |
| [speckit-progress](extensions/speckit-progress) | Original work | | |
| [plus-mutation-check](extensions/plus-mutation-check) | Original work. Uses the project's own [StrykerJS](https://github.com/stryker-mutator/stryker-js) | Tested with 10.3.0 | [releases](https://github.com/stryker-mutator/stryker-js/releases) |

There are two kinds of update:

- **tdd is an exact copy.** Replace the files in `vendor/tdd` with the same files from the new release, change the version
  in `vendor/README.md` and in the table, and run the tests.
- **The `plus-` extensions are rewritten, so a new version cannot be copied in.** Open "changes", decide whether the new
  idea is worth having, and add it to the extension's `commands/` file. Then raise the version in its `extension.yml` and
  `CHANGELOG.md`, update the link and the date here, and run the tests. You can ask Claude: "Check the sources in the
  README for changes since the last check, and suggest what to adopt."

After either kind, run `install.py` again in each project.

All sources use the MIT licence. Each extension with rewritten material carries the original notices in its
`THIRD-PARTY-NOTICES.txt`.

## Tests

Needs Python (tested on 3.12, on Windows), git and the `specify` command:

```text
python tests/run.py
```

They cover the scripts, the installer, a vanilla upgrade and removal. They cannot judge how well an agent follows the
written instructions.
