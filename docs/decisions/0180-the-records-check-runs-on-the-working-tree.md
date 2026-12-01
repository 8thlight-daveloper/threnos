---
category: regenerative-process
status: accepted
approval: agent
approver: {kind: agent, harness: claude-code, session: afe8bed21758187f0}
author: {kind: agent, harness: claude-code, session: 0f6e0f4e-94f8-4aa9-8e06-0c501d6925fb}
builds-on: ['0050', '0110']
note: Adds a records app that runs on the working tree, and has just check run it before the flake checks.
---

# 0180. The records check runs on the working tree

Builds on [0050](0050-records-and-checked-files.md) and [0110](0110-core-approval-gates-and-the-approvals-ledger.md).

## Context

`nix flake check` builds a flake from its Git tree. It sees tracked files, with their edits, and omits untracked files.
A new decision record, a new principles file, or a new contract is invisible to the records check until someone stages
it. The check then passes on the old content and reports the result as previously built.

A person or an agent writes a record, runs `just check`, sees it pass, and commits a record the check never read. To see
the real result today, an author runs `check.py` by hand or stages the file first.

CI is not affected. A clean checkout has no untracked files, so CI sees every file a pull request adds.

## Decision

### Threnos ships a records app

**`nix run .#records` runs the records check on the working tree.** It is the same `check.py` the flake check runs, with
the same Python, run against the files on disk. The app changes to the repository root first, from
`git rev-parse --show-toplevel`, because `nix run` keeps the caller's directory. A Threnos project keeps its flake at
that root, and the app stops with an error when `flake.nix` is not there. The app needs Git at run time, as `approve`
does. It passes `-v` through. It reads `.threnos/config.toml` and never `.threnos/local.toml` or the global file, as the
flake check does, so a person's own approvals cannot pass locally and fail in CI. A project gets the app from
`mkProject`, beside `sync` and `approve`. Threnos's root flake gains an `apps` output with its own `records` app, which
runs the check with `--framework` on its own tree.

**The app warns about every untracked file that Git does not ignore.** The flake checks read paths that a project
configures, such as the contract roots in `architecture.yaml` and the principles folder, and they read the `justfile`.
Any untracked file may be one of them, so the app does not guess. Each line names the file and says that
`nix flake check` cannot see it until it is staged. A warning does not fail the app, because an untracked scratch file
is normal while work is in progress. A project that wants fewer warnings ignores its scratch files in `.gitignore`. A
file that Git ignores gets no warning. The app checks it, and CI never sees it, so a project must not ignore a file the
checks read. That includes a file inside a protected unit, because the unit's approval hash covers every file in it.

### `just check` runs it first

**A project's `check` recipe runs `nix run .#records` before `nix flake check`.** A records problem then fails on the
files the author is looking at, and the flake checks still run on the tracked tree that CI sees.
`process/task-recipes.md` says so where it describes `check`, and the `check` stub in the scaffold `justfile` names both
steps in its message. Threnos's own `justfile` does the same.

## Consequences

- A new record, principles file, or settings change is checked before it is staged. The author sees the failure that CI
  would report.
- `just check` runs the records check twice: once on the working tree and once in the flake. Run on Threnos's own
  records, the check took under a second.
- The app reads `.threnos/config.toml` from disk, so an edited or untracked settings file is checked at once. Sync,
  drift, and the other flake checks still read the settings from the Git tree. The app must not take its settings from
  the resolved flake settings.
- Drift, seeds, and other flake checks still read only the Git tree. The warning names the untracked files they miss, so
  the author knows to stage them.
- A project whose `check` recipe predates this record keeps working and lacks the earlier check until it adds the line.
  Sync does not edit the project's `justfile`.
- The skills README still tells people to stage `.agents` and `.claude` after sync, because the drift check reads the
  Git tree. The app's warning names those files too.

## Alternatives considered

- **Check with `path:.` instead of the Git tree.** It sees untracked files. It also copies ignored and private files,
  such as `.threnos/local.toml`, into the Nix store, and it builds a different tree from the one CI sees.
- **Stage new files with `git add -N` inside the check.** It makes the flake see them. A check that changes the index is
  a surprise, and it would stage scratch files the author never meant to commit.
- **Fail when untracked files exist.** It forces a decision. It also blocks every check while work is in progress, so
  people would learn to ignore it or stage files early.
- **Document the staging step only.** It costs nothing and is what projects do now. It is the gap this record closes.
- **Run every flake check on the working tree.** It would catch untracked seeds and drift too. Those checks compare
  against the Nix store and need the flake's view of the tree. The records check is the one people meet when they write
  a new file, so this record starts there.
