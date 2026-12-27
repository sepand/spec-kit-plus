# Changelog

## 1.2.0 - 2026-12-27

- `start` now serves the dashboard in the background and opens it in your browser. Before, it only printed a link, and
  the page stayed closed unless the agent started the server. Set `SPECKIT_PROGRESS_NO_OPEN=1` to only print the link.

## 1.1.0 - 2026-12-22

- `/speckit-progress` is back as the short name for everything: `start` (default), `status`, `link`, `serve`, `reset`,
  `ensure`, `uninstall`.
- The dashboard is always at http://localhost:7777 (before: 8765).
- Fixed: the served page showed only the checkout it was started in, so it seemed to stop while the work went on in a git
  worktree. It now shows the checkout with the latest activity, and says which one.
- `serve` no longer starts a second server on the same port. If another program has the port, it says so.
- Fixed: a successful build was shown as failing when its output had the word "error" somewhere in a line.
- `start`, `status` and `link` say whether the page is being served.

## 1.0.2 - 2026-12-22

- Fixed: when many hooks ran at once, one that could not get the lock within 3 seconds wrote without it, and two hooks
  could overwrite each other's counts. It now leaves its event for the next hook, which records it with its own time.
- A lock that was taken over from a stopped hook is no longer released by that hook.
- `reset` waits for a hook that is still writing.

## 1.0.1 - 2026-12-22

- Fixed: in a git worktree opened by the Claude desktop app, the dashboard stopped after its first update, because
  the app runs the main checkout's hooks. Events now go to the worktree that the session is in.
- An event that reaches the hooks of both the worktree and the main checkout is counted once.
- `start` and `ensure` in a worktree say so if the main checkout needs installing or updating.

## 1.0.0 - 2026-12-21

First version as a Spec Kit extension.
