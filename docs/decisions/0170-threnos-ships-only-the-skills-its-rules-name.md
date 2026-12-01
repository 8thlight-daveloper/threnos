---
category: regenerative-process
status: accepted
approval: agent
approver: {kind: agent, harness: claude-code, session: af2016108d27acd90}
author: {kind: agent, harness: claude-code, session: 0f6e0f4e-94f8-4aa9-8e06-0c501d6925fb}
builds-on: ['0050', '0070', '0161']
note: Sets which skills Threnos ships, retires three, and adds retirement to sync.
---

# 0170. Threnos ships only the skills its rules name

Builds on [0050](0050-records-and-checked-files.md), [0070](0070-settings-live-in-settings-files.md), and
[0161](0161-principles-live-in-a-folder.md).

## Context

Threnos ships every skill in `skills/`, and sync installs each one into a project unless the project turns it off. No
record says what qualifies a skill. The skills README sorts them into process skills, which assume the regenerative
structure, and code and craft skills, which work in any project.

An agent in a project reads the shared rules and the installed skills. The process docs stay in Threnos and are not
copied into a project, so a skill that only a process doc names never reaches an agent through the project.

Most skills are reached that way. The rules name `ai-tells`, `comments-review`, `commit-message`,
`independent-approval-review`, `writing-issues`, and the behavior judge. `writing-issues` names `contract-hardening`,
which names `behavior-judge` again. A project without one of them has a rule or a skill that points at nothing.

Four are not:

- `ux-designer` judges interfaces. Only `process/judgment.md` names it, as an example.
- `pr-review` reviews someone else's pull request. Nothing names it.
- `pr-draft` drafts a pull request description. Only Threnos's own `CONTRIBUTING.md` names it.
- `wall-of-code-review` splits long functions. Only `process/working-with-agents.md` names it, where it says functions
  read as a table of contents.

Copies of the first three also live in other collections of skills outside Threnos, and a fix made in one copy does not
reach the others.

## Decision

### A skill ships when the rules reach it

**Threnos ships a skill when the shared rules name it, or when a skill that ships names it.** That is what an agent in a
project can follow. A skill that nothing in a project points to lives outside Threnos, in a collection this record does
not choose.

### `wall-of-code-review` becomes a rule

Function shape is a rule for regeneration, as comments are, and the process already treats it as one. The shared rules
gain a rule beside the comments rule: a function reads as a table of contents, and an agent runs `wall-of-code-review`
on code before it commits. The skill gets `citedByRules = true` in `skills/manifest.toml`, as `comments-review` has, so
turning it off warns.

### Three skills retire

`ux-designer`, `pr-review`, and `pr-draft` leave `skills/`. The process and `CONTRIBUTING.md` stop naming them.
`process/judgment.md` keeps its example and names a UX reviewer, not a skill.

**The design principles file stays.** A project's design principles live in `docs/principles/`, as
[0161](0161-principles-live-in-a-folder.md) allows, under the same check and gate. `templates/AGENTS.md` gains an
optional pointer row for them, so a UX skill from any collection finds the file through `AGENTS.md` and not through a
Threnos path.

### Sync retires a skill without breaking a project

`skills/manifest.toml` gains a `retired` table. Each entry names a skill that Threnos no longer ships, with a note for
the person reading the warning.

- **A setting that names a retired skill warns and does not fail.** Today a setting that names a missing skill stops
  sync, so every project that set `ux-designer = "off"` would break on its next update. The check for unknown skill
  names skips retired ones.
- **Sync removes an installed copy.** Sync already removes an entry it installed before and no longer owns, so a skill
  that was `on` leaves `.agents/skills/` and `.claude/skills/` with no new removal code.
- **An ejected copy stays.** A retired skill set to `ejected` counts as ejected, so sync releases it and does not delete
  it, even when the project ejected it in the same update. This is new code, because sync builds its list of ejected
  skills from the folders in `skills/`.
- **A retired name may not also be a folder in `skills/`.** The flake check fails if it is.

## Consequences

- A project updates and loses `ux-designer`, `pr-review`, and `pr-draft` from `.agents/skills/` unless it set them to
  `ejected`. A project that wants one installs it from its new home.
- A project gains a rule to run `wall-of-code-review` before a commit. A project that turned the skill off gets a
  warning from sync.
- A future removal uses the same `retired` table, so retiring a skill is a manifest entry and a record.
- A person adds a skill to Threnos by first naming it in the rules or in a skill that ships. `CONTRIBUTING.md` states
  that test where it says what a new skill needs.
- Threnos's own `CONTRIBUTING.md` loses its pointer to `pr-draft`. A contributor uses whatever pull request skill they
  have.
- The skills README, `skills/manifest.toml`, the scaffold settings, `nix/lib.nix`, the shared rules,
  `process/working-with-agents.md`, `process/judgment.md`, `templates/AGENTS.md`, and `CONTRIBUTING.md` change.

## Alternatives considered

- **Keep every skill.** No project breaks. The copies inside and outside Threnos stay separate, and nothing says when a
  new skill belongs.
- **Ship what the rules or the process docs name.** It keeps `ux-designer` and `wall-of-code-review` as they are. A
  process doc never reaches a project, so a skill named only there is installed and never pointed to.
- **Move every code and craft skill out, including the rule-cited ones.** Threnos becomes process only. The rules then
  name skills that a project gets elsewhere, and a project that lacks one has a rule it cannot follow.
- **Retire `wall-of-code-review` too.** It is general, like `pr-review`. Function shape is already part of how the
  process builds for regeneration, so the rule and its skill belong together.
- **Fail on a retired setting until the project removes it.** It is explicit. Every project then breaks on a removal it
  did not ask for, for a line that is harmless.
- **Turn retired skills off by default and keep the folders.** No project breaks, and Threnos keeps maintaining copies
  it does not use.
