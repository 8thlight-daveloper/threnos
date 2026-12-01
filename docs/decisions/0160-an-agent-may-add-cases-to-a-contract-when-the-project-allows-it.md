---
category: regenerative-process
status: accepted
approval: agent
approver: {kind: agent, harness: claude-code, session: acf871e8131941cdd}
author: {kind: agent, harness: claude-code, session: 0f6e0f4e-94f8-4aa9-8e06-0c501d6925fb}
builds-on: ['0030', '0040', '0080', '0110', '0140', '0150']
partly-supersedes: ['0030', '0040', '0080', '0110', '0140']
note: Lets an agent approve a contract change that only adds fixture cases, when the project allows it.
---

# 0160. An agent may add cases to a contract when the project allows it

Builds on [0030](0030-contracts-and-tests.md), [0040](0040-behavior-judgment.md),
[0080](0080-approval-gates-are-settings.md), [0110](0110-core-approval-gates-and-the-approvals-ledger.md),
[0140](0140-escalations-are-a-setting.md), and [0150](0150-contracts-hold-data-and-contract-tests-hold-the-code.md). It
replaces, for an insert-only change only:

- the parts of 0030 that have a person approve every change to fixtures, check every value, approve each survivor fix,
  and approve any contract change a rebuild needs;
- the sentence of 0040 that keeps a person approving every protected contract change;
- the rule of 0080 and 0110 that only the gate's own list, with a default of `["person"]`, decides who may approve a
  `contracts` change. The `tightening` list also decides, for this kind of change;
- the sentence of 0140 that has an agent stop when a gate lists only `person`. For an insert-only `contracts` change,
  the agent stops only when `tightening` also lists only `person`.

Each still holds for a change that is not insert-only.

## Context

Many changes to a contract only tighten it. A mutation survivor shows a rule that no case checks, the rule is already in
an accepted record, and someone adds a case. Nothing about the product changes, and still the change waits for a person.

The gates let a project list `agent` for `contracts`, but that covers every change to a contract, including one that
loosens it. A project that wants agents to settle added cases and a person to review the rest has no setting for it. The
shared rules also forbid editing a contract unless a person authorizes the specific change.

## Decision

### A tightening change adds whole cases to the fixtures

A change to a contract is **insert-only** when the specification, the suite, and the wiring are unchanged, and every
change to `contracts/fixtures/<component>/` adds whole cases:

- **A JSON or YAML file whose top level is a list** may gain elements anywhere. The old elements stay, in order and
  equal.
- **A JSON or YAML file whose top level is a mapping** keeps exactly its keys. A value that is a list may gain elements,
  as above. Every other value stays equal.
- **Elements are compared as data**, so layout and comments do not count. A list inside an element is part of that
  element and may not change, so an existing case cannot gain an accepted input.
- **A new JSON or YAML file** may be added. The reviewer checks that the suite reads it as cases.
- **Any other change** is not insert-only: a removed or renamed file, or a change to a file in another format. It goes
  to a person.

### A setting says who may approve a tightening change

`tightening` under `[approvals]` in `.threnos/config.toml` is a list of `person` and `agent`. With `agent` listed, an
agent may approve an insert-only change to a contract even when `contracts` lists only `person`. The default is
`["agent", "person"]`, so a project's first version moves fast. It is a setting, not a gate, so the gates keep their
`["person"]` default. A project sets `tightening = ["person"]` when it wants a person on every contract change. It
follows the gates: the user layer may replace it, the records check reads only the project file, and sync validates its
shape.

### The rule for an agent

When `tightening` lists `agent`, an agent may add cases to a contract's fixtures without asking for that change. It:

1. Cites the source of each case, which is an accepted record or the contract's own text, as
   [0030](0030-contracts-and-tests.md) requires of every fixture. An implementation or a mutation score is not a source.
1. Stops when the case needs anything else: a change to the specification, the suite, or the wiring, a rule the sources
   leave open, or any built-in or project escalation. Those go to the behavior judge or a person.
1. Is not the agent that builds the component, as [0040](0040-behavior-judgment.md) bars a builder from its own
   contract. The `approve` tool requires `--author` for a tightening approval, so the entry names who added the cases,
   and the reviewer checks that the author is not the builder. No record names the builder, so this check rests on the
   reviewer alone.
1. Gets a review from a separate session with the `independent-approval-review` skill, which checks each case against
   its source.
1. Leaves the approval to the reviewing session, which runs the `approve` tool with `--author` naming the agent that
   added the cases and a `note` that says how many cases and their source. The cases stay uncommitted until then, so one
   tightening is approved before the next starts.

### The approve tool proves the change is insert-only

For a `contracts` approval by an agent that `contracts` does not list and `tightening` does, `approve` refuses unless:

- the contract at `HEAD` matches its current ledger entry, so the change starts from approved content. The added cases
  are therefore uncommitted when the agent approves them;
- the working tree differs from `HEAD` only by an insert-only change;
- the approval has a `note`.

The ledger entry has no new field. The records check accepts an agent approval of `contracts` when `tightening` lists
`agent` and the entry has a `note`. It does not repeat the insert-only proof, because the flake check has no Git
history. The independent review, the note, and the pull request diff carry the proof after approval.

### What this does not cover

Acceptance scenarios, `architecture.yaml`, the domain model, and decision records stay with their own gates.

## Consequences

- An agent adds a case and a reviewing agent approves it, with no person in the loop unless the project asks.
- The `approve` tool refuses a loosening change, or any change outside the fixtures, unless `contracts` lists the
  approver. CI does not repeat that proof, as the next point says.
- A rule that lives only in a suite cannot be added this way, which favors writing rules as fixtures, as
  [0150](0150-contracts-hold-data-and-contract-tests-hold-the-code.md) says.
- A project that adopts the ledger gets this behavior from its next sync. One that does not want it sets
  `tightening = ["person"]` first.
- CI trusts the `approve` tool's proof and does not repeat it. An entry written by hand with a `note` passes the records
  check. The review and the diff are the defense against that.
- The shared rules gain one exception to the rule against editing a contract, and it applies only when a project's
  settings allow it.

## Alternatives considered

- **Store the base commit in the ledger and re-prove in CI.** CI would check every tightening on every run. A squash
  merge removes the base commit, the flake check has no Git history, and a shallow checkout lacks it, so the check would
  fail in common setups.
- **A default of `["person"]`.** It matches the other gates. First-version work then stalls on approvals the tool
  already proves insert-only.
- **Gate lists alone.** An agent listed under `contracts` could approve a loosening change too.
- **Let the editing agent decide what tightens.** It costs nothing and proves nothing.
- **Allow insertion at any depth.** An existing case could gain an accepted input, which can loosen it.
