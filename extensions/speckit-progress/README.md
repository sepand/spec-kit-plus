# speckit-progress

Extension ID: `plus-progress`. Use the ID with `install.py --only` and `specify extension`; type `/speckit-progress` in Claude Code.

Live dashboard for `/speckit-implement`. It works offline and sends nothing off your machine.
It needs Python and Claude Code. Tested with Python 3.12 and Spec Kit 1.5.1 on Windows.

## Use

It starts by itself before `/speckit-implement` and opens **http://localhost:7777** in your browser; the page refreshes
every 2 seconds. The server keeps running in the background. Set `SPECKIT_PROGRESS_NO_OPEN=1` to only get the link. The
port is always the same, and only this computer can open it. While nothing serves it, the printed `file:///` link works too.

| Command | What it does |
|---|---|
| `/speckit-progress` | Installs the hooks if needed, marks a new run, serves and opens the page, prints the link |
| `/speckit-progress status` | Short text summary |
| `/speckit-progress <word>` | `link`, `serve`, `reset`, `ensure`, `uninstall` |

`/speckit-plus-progress-start`, `-status` and `-manage` are the full names that Spec Kit needs; they do the same.
To use another port, set `SPECKIT_PROGRESS_PORT`.

Task counts come from the checkboxes in `tasks.md`: "done" means marked done, not verified.

## What it writes to your project

| Place | What |
|---|---|
| `.specify/progress/` | The page and your history. Git ignores it. It is outside the extension folder so updates cannot delete it |
| `.claude/settings.local.json` | Four Claude Code hooks. They hold paths from this machine, so do not commit this file |

If you move the project folder or Python, run `/speckit-progress ensure`.

The hooks are written by this extension and not through Spec Kit's `events` setting, because `events` cannot
report failed commands (checked in Spec Kit 1.5.1).

### Git worktrees

Each worktree has its own history. http://localhost:7777 shows the checkout with the latest activity and names it. The Claude desktop app runs the main checkout's hooks for a
session in a worktree, so install this extension in the main checkout too, and run `ensure` there after each
update. If something is missing there, `start` in the worktree says so.

## Remove

1. `/speckit-progress uninstall`
2. `specify extension remove plus-progress`

If you skip step 1, the leftover hooks do nothing.

## Switch from the loose-file version

Keep this order: the old hooks must be replaced before their script is deleted. Leave
`.specify/progress/data/` alone, because it is your history.

1. In `.specify/extensions.yml`, delete the two entries that say `extension: progress`, and delete
   `.claude/skills/speckit-progress/`: this extension brings its own `/speckit-progress`.
2. Install this extension.
3. Run `/speckit-progress`. It replaces the old hooks in `.claude/settings.json`.
4. Start a new Claude Code session.
5. Delete `hook.py`, `progress.py` and `README.md` in `.specify/progress/`.
6. If git tracks the page, stop tracking it: `git rm --cached .specify/progress/index.html`.
