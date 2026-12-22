# Changelog

## 1.0.1 - 2026-12-22

- Fixed: in a git worktree opened by the Claude desktop app, the dashboard stopped after its first update, because
  the app runs the main checkout's hooks. Events now go to the worktree that the session is in.
- An event that reaches the hooks of both the worktree and the main checkout is counted once.
- `start` and `ensure` in a worktree say so if the main checkout needs installing or updating.

## 1.0.0 - 2026-12-21

First version as a Spec Kit extension.
