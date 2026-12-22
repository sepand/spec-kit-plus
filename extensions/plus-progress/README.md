# plus-progress

Live dashboard for `/speckit-implement`. It works offline, needs no server, and sends nothing off your machine.
It needs Python and Claude Code. Tested with Python 3.12 and Spec Kit 1.5.1 on Windows.

## Use

It starts by itself before `/speckit-implement` and prints a link to open in your browser. The page refreshes
every 2 seconds.

| Command | What it does |
|---|---|
| `/speckit-plus-progress-start` | Installs the hooks if needed, marks a new run, prints the link |
| `/speckit-plus-progress-status` | Short text summary |
| `/speckit-plus-progress-manage` | `link`, `reset`, `serve`, `ensure`, `uninstall` |

Task counts come from the checkboxes in `tasks.md`: "done" means marked done, not verified.

## What it writes to your project

| Place | What |
|---|---|
| `.specify/progress/` | The page and your history. Git ignores it. It is outside the extension folder so updates cannot delete it |
| `.claude/settings.local.json` | Four Claude Code hooks. They hold paths from this machine, so do not commit this file |

If you move the project folder or Python, run `/speckit-plus-progress-manage ensure`.

The hooks are written by this extension and not through Spec Kit's `events` setting, because `events` cannot
report failed commands (checked in Spec Kit 1.5.1).

### Git worktrees

Each worktree has its own dashboard and history. The Claude desktop app runs the main checkout's hooks for a
session in a worktree, so install this extension in the main checkout too, and run `ensure` there after each
update. If something is missing there, `start` in the worktree says so.

## Remove

1. `/speckit-plus-progress-manage uninstall`
2. `specify extension remove plus-progress`

If you skip step 1, the leftover hooks do nothing.

## Switch from the loose-file version

Keep this order: the old hooks must be replaced before their script is deleted. Leave
`.specify/progress/data/` alone, because it is your history.

1. Install this extension.
2. In `.specify/extensions.yml`, delete the two entries that say `extension: progress`.
3. Run `/speckit-plus-progress-start`. It replaces the old hooks in `.claude/settings.json`.
4. Start a new Claude Code session.
5. Delete `.claude/skills/speckit-progress/`, and `hook.py`, `progress.py` and `README.md` in `.specify/progress/`.
6. If git tracks the page, stop tracking it: `git rm --cached .specify/progress/index.html`.
