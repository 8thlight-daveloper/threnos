---
category: regenerative-process
status: accepted
approval: agent
approver: {kind: agent, harness: claude-code, session: a5cb1db0bbee05f4f}
author: {kind: agent, harness: claude-code, session: 0f6e0f4e-94f8-4aa9-8e06-0c501d6925fb}
builds-on: ['0050', '0070', '0080', '0090', '0150']
partly-supersedes: ['0090']
note: Replaces the one principles file of 0090 with a folder of principles files. The method of 0090 stays.
---

# 0161. Principles live in a folder

Builds on [0050](0050-records-and-checked-files.md), [0070](0070-settings-live-in-settings-files.md),
[0080](0080-approval-gates-are-settings.md), [0090](0090-product-principles-live-in-a-file.md), and
[0150](0150-contracts-hold-data-and-contract-tests-hold-the-code.md). It replaces the part of 0090 that puts all of a
project's principles in one file at `docs/reference/product-principles.md`.

## Context

[0090](0090-product-principles-live-in-a-file.md) put a project's principles in one file, and the records check reads
that file at a fixed path. Projects now keep more than one kind of principle. One project added a coding principles file
for how the system is built. Another is adding interface principles for how the program shows things, as
[judgment](../../process/judgment.md) describes. Each file has the same front matter and the same `Records:` lines.

The check reads only `docs/reference/product-principles.md`. A second file gets no check of its front matter, its
approval, or its citations. When a record that it cites is superseded, the principle goes stale and nothing fails.

The check also finds a principle only by a heading that starts `### P`. A file whose labels start with another letter,
such as `C1`, has no principles as far as the check can tell.

`docs/reference/` holds exact definitions of formats. Principles are approved, curated judgment that a skill applies.
They do not fit there.

## Decision

### Principles files live in one folder

**Every regular file directly in `docs/principles/` whose name ends in `.md`, in lower case, is a principles file.** The
check reads each one, in name order. It ignores subfolders, symbolic links, and other files, such as `.gitkeep`. A
project may name each file for its kind, such as `product-principles.md`, `coding-principles.md`, or
`design-principles.md`. A Markdown file in the folder without front matter fails the check, so an explanation or a
README belongs elsewhere.

**A missing or empty folder at the default path passes.** A project with no principles yet has nothing to check, as
under 0090, and the behavior citation rule does not run. A folder that a project names in `[paths]` must exist and be a
folder, or the check fails. A mistyped setting then fails instead of turning the check off.

**A project may name another folder** with `principles` under `[paths]` in `.threnos/config.toml`. The default is
`docs/principles`. The value is a path relative to the project root, with no `..` part. It may not be `docs/reference`,
a folder inside it, or a folder that contains it. The format definitions and the seeded skeletons there are not
principles. Any other key under `[paths]` is an error. The setting is project-only, like `[seeds]`, so
`.threnos/local.toml` may not set it. The records check and sync both reject a value of the wrong shape.

### Each file follows 0090

Each file has the front matter, sections, and `Records:` lines that 0090 gives the product principles. A change to any
of them is the `principles` gate, with one list in `[approvals]` for all the files. Each file keeps its own `approval`
and `reviewed`.

**A principle heading is `### <label>. <title>`, under `## Principles`.** A label is one or more capital letters
followed by a number, such as `P1`, `C1`, or `D2`. Every `###` heading under `## Principles` is a principle heading, and
one that does not match the form fails the check, so a mistyped heading cannot drop a principle from the check. A
principle's section ends at the next `###`, `##`, or `#` heading. `###` headings in other sections, such as the known
tensions, are not principles. A label is unique across the folder, so a citation such as "C3" names one principle.

### The check reads every file

For each file, the check reports what 0090 lists, and these:

- a file with no `## Principles` heading, so a mistyped section heading cannot leave a file with nothing to check;
- a `###` heading under `## Principles` that is not `### <label>. <title>`;
- a label used twice, in one file or in two, with both files named;
- a file with no front matter, or a field other than `approval` and `reviewed`.

**A behavior record is cited when any principle in the folder cites it.** The rule of 0090 that an accepted `behavior`
record is cited, or says `principle: none`, counts citations from every file. A citation from a coding or design
principle shows that someone decided where the record belongs. A rule that required a product principle would need a way
to tell the files apart, and the files share a format and a gate.

**The old location fails.** When a file matching `docs/reference/*-principles.md` exists, the check fails. That covers
`product-principles.md` and any second file a project put beside it, such as `coding-principles.md`. The message says to
move the file into the folder and to update its `AGENTS.md` row. Sync does not move it. Without this rule, a project
that had not moved its file would pass with its principles unchecked.

### Pointers and skills

The `AGENTS.md` pointer table keeps one row per principles file that a skill reads, so the behavior judge still finds
the product principles by their row. Sync still seeds the skeleton to `docs/reference/templates/product-principles.md`,
outside the folder, and a person copies it in.

## Consequences

- A project adds a kind of principle by adding a file, with no setting and no change to the check.
- A cited record that is superseded fails the check in every principles file, not only the product file.
- Every project with a principles file in `docs/reference/` fails its check after the update until it moves the file
  into `docs/principles/` and updates the `AGENTS.md` row. The check names both steps. A principles file kept anywhere
  else, under another name, is not caught.
- The `principles` gate covers every file in the folder. A project that lists `agent` under `principles` lets an agent
  add a new principles file, which a skill then reads. That is intended: a new file is a change to the principles and
  passes the same gate.
- Deleting a principles file removes its checks. The check fails only when a behavior record loses its last citation. A
  reviewer of the change sees the deletion, as with any edit under the `principles` gate.
- The check does not verify the `AGENTS.md` rows. A row that names a missing file is for the skill that reads it to
  report, as the behavior judge does today.
- A citation from any principles file satisfies the behavior citation rule, which is looser than 0090 for a project with
  more than one file.
- Principles approvals live in each file's front matter. The approvals ledger and its hashes do not cover them, so the
  move changes no hash.
- The check reads labels with any capital-letter prefix. A file that used `### P1.` headings keeps working. A file with
  another `###` heading under `## Principles` now fails until the heading is fixed or moved.
- `--framework` mode is unaffected. Threnos has no principles folder.
- The records check and sync gain `[paths]` validation. The shared rules, the schema doc, the README, the templates, the
  process docs, and the skills that name the old path change. The shared rules' table of doc folders gains
  `docs/principles/`.

## Alternatives considered

- **A list of principles files in `.threnos/config.toml`.** It is explicit. A new file is unchecked until someone adds
  it to the list, which is the gap this record closes.
- **Read the files from the `AGENTS.md` pointer table.** The table already lists them. The check would parse prose meant
  for agents, and a file missing from the table would go unchecked.
- **Keep `docs/reference/` and match `*-principles.md`.** No move. The folder still mixes principles with format
  definitions, and a file named another way is skipped.
- **Accept both paths for a while.** It spares projects a move now. Two locations stay in the docs and the check, and
  the move to the contract layout of [0150](0150-contracts-hold-data-and-contract-tests-hold-the-code.md) dropped its
  older layout rather than keep both.
- **Count only product principles for the behavior citation rule.** It keeps 0090 as written. The check would need to
  tell the files apart by name or by a new field, for a distinction that no record has needed.
- **One label prefix per file.** It would make a label show its file. Nothing reads that, and uniqueness across the
  folder already makes a citation unambiguous.
