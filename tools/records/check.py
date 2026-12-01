"""Check a project's decision records against the front matter schema.

Usage: check.py [-v] [--framework] [--settings] [project root]

The schema is templates/decision-record-front-matter.md. Exits 1 when a check
fails. Notes are printed only with -v. A project must have an architecture.yaml.
--settings checks only .threnos/config.toml and the user layer .threnos/local.toml, which sync runs.
The record check reads the project file and never the user file, so it judges every record the way CI does.
--framework is for Threnos itself, which holds records but is not a project, and skips that requirement.
"""
import datetime
import os
import re
import sys
import tomllib
from pathlib import Path, PurePosixPath

import yaml

import layout
import ledger

DECISIONS = "docs/decisions"
CATEGORIES = ["architecture", "behavior", "ux", "regenerative-process", "operations"]
STATUSES = ["proposed", "accepted", "superseded", "withdrawn"]
APPROVALS = ["person", "agent", "unrecorded"]
PRODUCT_REQUIRED = ["behavior", "ux"]
PRODUCT_ALLOWED = ["architecture", "behavior", "ux"]
FIELDS = {
    "category", "status", "approval", "approver", "author", "note", "affects", "builds-on", "principle",
    "supersedes", "superseded-by", "partly-supersedes", "partly-superseded-by",
}
LINK_FIELDS = ["builds-on", "supersedes", "superseded-by", "partly-supersedes", "partly-superseded-by"]
REVERSE = {
    "supersedes": "superseded-by",
    "superseded-by": "supersedes",
    "partly-supersedes": "partly-superseded-by",
    "partly-superseded-by": "partly-supersedes",
}
PRINCIPLES = "docs/principles"
OLD_PRINCIPLES = "docs/reference"
PRINCIPLES_FIELDS = {"approval", "reviewed"}
PATHS = {"principles"}
LABELED = re.compile(r"^### ([A-Z]+\d+)\. \S")
APPROVERS = ["person", "agent"]
GATES = ["principles", "decisions"] + ledger.LEDGER_GATES
GATED_STATUSES = ["accepted", "superseded"]
UNRECORDED = "approval is unrecorded"
DEFAULT_APPROVERS = ["person"]
NOT_GATES = {"independence", "escalations", "tightening"}
USER_SETTINGS = {"approvals", "identity"}
GLOBAL_SETTINGS = {"identity"}
RECORD_FILE = re.compile(r"^(\d{4})-.+\.md$")
LANGUAGE = "names language-specific constructs"
FENCE = re.compile(r"^```.*?^```", re.DOTALL | re.MULTILINE)
BACKTICKED = re.compile(r"`([^`\n]+)`")
LANGUAGE_SHAPES = re.compile(
    r"\w\(\)|\b[a-z]\w*\.[A-Z]\w*|\b[A-Z][a-z0-9]+[A-Z]\w*|::|\.(?:go|py|rs|ts|js|java|rb|swift|kt|cpp|c|h)\b"
)
CITATION = re.compile(r"\[(\d{4})\]|decisions/(\d{4})-|\bADRs? (\d{4})\b")


class Record:
    def __init__(self, number, file, heading, front, body=""):
        self.number = number
        self.file = file
        self.heading = heading
        self.front = front
        self.body = body

    def list_of(self, field):
        return [str(each) for each in (self.front.get(field) or [])]

    @property
    def has_affects(self):
        return "affects" in self.front


def parse_record(number, file, text):
    if not text.startswith("---\n"):
        return None, f"{file}: no front matter"
    block, closed, body = text[4:].partition("\n---\n")
    if not closed:
        return None, f"{file}: front matter is not closed"
    try:
        front = yaml.safe_load(block) or {}
    except yaml.YAMLError as error:
        return None, f"{file}: front matter: {error}"
    if not isinstance(front, dict):
        return None, f"{file}: front matter is not a mapping"
    unknown = sorted(set(front) - FIELDS)
    if unknown:
        return None, f"{file}: front matter has unknown fields: {', '.join(unknown)}"
    heading = next((line for line in body.split("\n") if line.startswith("# ")), "")
    return Record(number, file, heading, front, body), None


def load_records(root):
    folder = root / DECISIONS
    if not folder.is_dir():
        return [], []
    records, problems = [], []
    for path in sorted(folder.iterdir()):
        match = RECORD_FILE.match(path.name)
        if not match:
            continue
        record, problem = parse_record(match.group(1), path.name, path.read_text())
        if problem:
            problems.append(problem)
        else:
            records.append(record)
    return records, problems


def load_architecture(root):
    path = root / "architecture.yaml"
    if not path.is_file():
        return None, "contracts"
    data = yaml.safe_load(path.read_text()) or {}
    components = data.get("components") or []
    if isinstance(components, dict):
        ids = set(components)
    else:
        ids = {each["name"] for each in components if isinstance(each, dict) and "name" in each}
    return ids, data.get("contracts_root") or "contracts"


def load_contracts(root, contracts_root):
    base = root / contracts_root / layout.SPECIFICATIONS
    contracts = {}
    if not base.is_dir():
        return contracts
    for path in sorted(base.rglob("contract.md")):
        cited = {number for found in CITATION.findall(path.read_text()) for number in found if number}
        contracts[path.parent.relative_to(base).as_posix()] = cited
    return contracts


def field_problems(one):
    problems = []
    if not one.heading.startswith(f"# {one.number}. "):
        problems.append(f"{one.file}: the first heading must start with \"# {one.number}. \"")
    category, status = one.front.get("category"), one.front.get("status")
    if category not in CATEGORIES:
        problems.append(f"{one.file}: category {category!r} is not one of {', '.join(CATEGORIES)}")
    if status not in STATUSES:
        problems.append(f"{one.file}: status {status!r} is not one of {', '.join(STATUSES)}")
    approval = one.front.get("approval")
    if status != "proposed" and approval not in APPROVALS:
        problems.append(f"{one.file}: approval {approval!r} is not one of {', '.join(APPROVALS)}")
    if "principle" in one.front and (category != "behavior" or one.front["principle"] != "none"):
        problems.append(f"{one.file}: principle may only be none, and only on a behavior record")
    return problems


def approval_gate_problems(one, config):
    """Check a gated record's approval against the decisions gate, and its parties."""
    problems = []
    table = config.get("approvals") or {}
    approval = one.front.get("approval")
    if one.front.get("status") in GATED_STATUSES and approval in ("person", "agent"):
        allowed = table.get("decisions", DEFAULT_APPROVERS)
        if approval not in allowed:
            problems.append(
                f"{one.file}: approval {approval} is not in approvals.decisions {allowed}. "
                "A person ratifies it by reading it and setting approval: person"
            )
    parties = {field: one.front[field] for field in ("approver", "author") if field in one.front}
    for field, who in parties.items():
        problems += ledger.party_problems(one.file, field, who)
    approver = parties.get("approver")
    if isinstance(approver, dict) and approver.get("kind") in ledger.KINDS and approval in ("person", "agent"):
        if approver["kind"] != approval:
            problems.append(f"{one.file}: approver kind {approver['kind']} does not match approval {approval}")
    if approval == "agent" and one.front.get("status") in GATED_STATUSES:
        for field in ("approver", "author"):
            if field not in parties:
                problems.append(f"{one.file}: approval agent needs {field}, so independence can be checked")
        if len(parties) == 2:
            problems += ledger.independence_problems(one.file, parties, table.get("independence", "session"))
    return problems


def unrecorded_note(one):
    if one.front.get("status") in GATED_STATUSES and one.front.get("approval") == "unrecorded":
        return f"{one.file}: {UNRECORDED}"
    return None


def language_note(one):
    prose = FENCE.sub("", one.body)
    found = []
    for span in BACKTICKED.findall(prose):
        if LANGUAGE_SHAPES.search(span) and span not in found:
            found.append(span)
    return f"{one.file}: {LANGUAGE}: " + ", ".join(f"`{each}`" for each in found) if found else None


def affects_problems(one, components):
    problems = []
    category = one.front.get("category")
    if one.has_affects and category not in PRODUCT_ALLOWED:
        problems.append(f"{one.file}: a {category} record has no affects field")
    if not one.has_affects and category in PRODUCT_REQUIRED:
        problems.append(f"{one.file}: a {category} record needs an affects field, empty while the component is not built")
    if components is not None:
        for each in one.list_of("affects"):
            if each not in components:
                problems.append(f"{one.file}: affects {each!r} is not a component in architecture.yaml")
    return problems


def link_problems(one, by_number):
    problems = []
    for field in LINK_FIELDS:
        for number in one.list_of(field):
            target = by_number.get(number)
            if number == one.number:
                problems.append(f"{one.file}: {field} lists the record itself")
            elif target is None:
                problems.append(f"{one.file}: {field} {number} is not a record")
            elif field in REVERSE and one.number not in target.list_of(REVERSE[field]):
                problems.append(
                    f"{one.file}: {field} {number}, but {target.file} does not list {one.number} in {REVERSE[field]}"
                )
    return problems


def citation_problems(one, contracts):
    if not one.has_affects or one.front.get("category") not in PRODUCT_ALLOWED:
        return []
    affected = one.list_of("affects")
    return [
        f"{one.file}: the contract of {component} cites this record, so affects must list it"
        for component, cited in sorted(contracts.items())
        if one.number in cited and component not in affected
    ]


def uncited_note(one, contracts):
    missing = [each for each in one.list_of("affects") if each in contracts and one.number not in contracts[each]]
    return f"{one.file}: contracts of {', '.join(missing)} do not cite it" if missing else None


def load_toml(path, label=None):
    """Return (settings, problem). A file that does not parse is a problem and no settings."""
    if not path.is_file():
        return {}, None
    try:
        return tomllib.loads(path.read_text()), None
    except tomllib.TOMLDecodeError as error:
        return {}, f"{label or '.threnos/' + path.name}: {error}"


def global_config_path():
    """The person's own settings file, outside any repository."""
    base = os.environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else Path.home() / ".config") / "threnos" / "config.toml"


def identity_problems(settings, label):
    table = settings.get("identity")
    if table is None:
        return []
    if not isinstance(table, dict):
        return [f"{label}: identity must be a table with a name"]
    problems = [f"{label}: identity.{key} is not a setting. Set name" for key in sorted(set(table) - {"name"})]
    name = table.get("name")
    if "name" in table and (not isinstance(name, str) or not name.strip() or "\n" in name):
        problems.append(f"{label}: identity.name must be a one-line name")
    return problems


def identity_name(*files):
    """Return the first identity.name among the settings, or None."""
    for settings in files:
        name = (settings.get("identity") or {}).get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    return None


def escalations_problems(value, label):
    if isinstance(value, list) and all(isinstance(each, str) and each.strip() for each in value):
        return []
    return [f"{label}: approvals.escalations must be a list of non-empty strings"]


def approvals_problems(settings, label, user_layer=False):
    problems = []
    table = settings.get("approvals") or {}
    if not isinstance(table, dict):
        return [f"{label}: approvals must be a table of gates"]
    for gate, who in table.items():
        if gate == "escalations":
            if user_layer:
                problems.append(f"{label}: approvals.escalations is project-only. Set it in .threnos/config.toml")
            else:
                problems += escalations_problems(who, label)
        elif gate == "tightening":
            if not isinstance(who, list) or not who or any(each not in APPROVERS for each in who):
                problems.append(f"{label}: approvals.tightening must be a non-empty list of {' or '.join(APPROVERS)}")
        elif gate == "independence":
            if who not in ledger.INDEPENDENCE:
                problems.append(f"{label}: approvals.independence must be {' or '.join(ledger.INDEPENDENCE)}")
        elif gate not in GATES:
            problems.append(f"{label}: approvals.{gate} is not a gate. Gates: {', '.join(GATES)}")
        elif not isinstance(who, list) or not who or any(each not in APPROVERS for each in who):
            problems.append(f"{label}: approvals.{gate} must be a non-empty list of {' or '.join(APPROVERS)}")
    return problems


def local_problems(local):
    problems = [
        f".threnos/local.toml: {key} is project-only. A user file may set only {', '.join(sorted(USER_SETTINGS))}"
        for key in sorted(set(local) - USER_SETTINGS)
    ]
    return problems + approvals_problems(local, ".threnos/local.toml", user_layer=True) + identity_problems(local, ".threnos/local.toml")


def global_problems(path):
    settings, error = load_toml(path, str(path))
    problems = [error] if error else []
    problems += [
        f"{path}: {key} is not a global setting. The global file may set only {', '.join(sorted(GLOBAL_SETTINGS))}"
        for key in sorted(set(settings) - GLOBAL_SETTINGS)
    ]
    return problems + identity_problems(settings, str(path))

def approvers(config, gate):
    return (config.get("approvals") or {}).get(gate, DEFAULT_APPROVERS)


def settings_problems(root):
    """Validate the project settings and the user layer. Returns (problems, warnings)."""
    config, config_error = load_toml(root / ".threnos" / "config.toml")
    local, local_error = load_toml(root / ".threnos" / "local.toml")
    problems = [each for each in (config_error, local_error) if each]
    problems += approvals_problems(config, ".threnos/config.toml") + paths_problems(config, ".threnos/config.toml")
    problems += local_problems(local)
    problems += global_problems(global_config_path())
    if "identity" in config:
        problems.append(".threnos/config.toml: identity is user-only. Set it in .threnos/local.toml or the global file")
    warnings = [
        f"{label}: approvals.{gate} lists only agent, so a person may not approve"
        for label, settings in ((".threnos/config.toml", config), (".threnos/local.toml", local))
        for gate, who in (settings.get("approvals") or {}).items()
        if gate not in NOT_GATES and who == ["agent"]
    ]
    warnings += [
        f"{label}: approvals.build lists agent, so no person reviews a running build"
        for label, settings in ((".threnos/config.toml", config), (".threnos/local.toml", local))
        if "agent" in (settings.get("approvals") or {}).get("build", [])
    ]
    return problems, warnings


def paths_problems(settings, label):
    """Validate [paths]. Each value is a folder relative to the project root."""
    table = settings.get("paths", {})
    if not isinstance(table, dict):
        return [f"{label}: paths must be a table"]
    problems = [f"{label}: paths.{key} is not a path setting. Settings: {', '.join(sorted(PATHS))}" for key in sorted(set(table) - PATHS)]
    if "principles" in table:
        value = table["principles"]
        parts = PurePosixPath(value).parts if isinstance(value, str) else ()
        reference = PurePosixPath(OLD_PRINCIPLES).parts
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{label}: paths.principles must be a folder, such as {PRINCIPLES}")
        elif PurePosixPath(value).is_absolute() or ".." in parts:
            problems.append(f"{label}: paths.principles must be relative to the project root, with no .. part")
        elif reference[: len(parts)] == parts or parts[: len(reference)] == reference:
            problems.append(f"{label}: paths.principles may not be {OLD_PRINCIPLES}, inside it, or a folder that contains it")
    return problems


def principles_folder(config):
    """Return (folder, configured), or (None, True) when the setting is invalid."""
    if paths_problems(config, ""):
        return None, True
    table = config.get("paths") or {}
    if "principles" not in table:
        return PRINCIPLES, False
    return str(PurePosixPath(table["principles"])), True


def principle_sections(body):
    """Return (sections, bad headings, whether the file has a Principles section)."""
    sections, bad, current, inside, found = [], [], None, False, False
    for line in body.split("\n"):
        if line.startswith("# ") or line.startswith("## "):
            inside = line.rstrip() == "## Principles"
            found = found or inside
            current = None
        elif line.startswith("### ") and inside:
            match = LABELED.match(line)
            current = (match.group(1), []) if match else None
            if match:
                sections.append(current)
            else:
                bad.append(line)
        elif line.startswith("### "):
            current = None
        elif current is not None:
            current[1].append(line)
    return sections, bad, found


def principles_front_problems(name, text, config):
    """Return (problems, body). body is None when the front matter cannot be read."""
    if not text.startswith("---\n"):
        return [f"{name}: no front matter. It needs approval and reviewed"], None
    block, closed, body = text[4:].partition("\n---\n")
    if not closed:
        return [f"{name}: front matter is not closed"], None
    try:
        front = yaml.safe_load(block) or {}
    except yaml.YAMLError as error:
        return [f"{name}: front matter: {error}"], None
    if not isinstance(front, dict):
        return [f"{name}: front matter must be a mapping"], None
    problems = []
    unknown = sorted(set(front) - PRINCIPLES_FIELDS)
    if unknown:
        problems.append(f"{name}: front matter has unknown fields: {', '.join(unknown)}")
    approval = front.get("approval")
    allowed = approvers(config, "principles")
    if approval not in APPROVERS:
        problems.append(f"{name}: approval {approval!r} is not one of {', '.join(APPROVERS)}")
    elif approval not in allowed:
        problems.append(
            f"{name}: approval {approval} is not in approvals.principles {allowed}. "
            "A person ratifies it by reading the changes and setting approval: person"
        )
    if not isinstance(front.get("reviewed"), datetime.date):
        problems.append(f"{name}: reviewed must be a date, such as 2026-01-31")
    return problems, body


def principles_files(root, folder):
    path = root / folder
    if not path.is_dir():
        return []
    return sorted(
        each for each in path.iterdir() if each.name.endswith(".md") and each.is_file() and not each.is_symlink()
    )


def old_principles_problems(root, folder):
    old = root / OLD_PRINCIPLES
    if not old.is_dir():
        return []
    return [
        f"{OLD_PRINCIPLES}/{each.name}: principles files live in {folder}/. "
        f"Move it there with git mv, and update its row in AGENTS.md"
        for each in sorted(old.glob("*-principles.md"))
        if each.is_file()
    ]


def principles_problems(root, records, config):
    folder, configured = principles_folder(config)
    if folder is None:
        return []
    problems = old_principles_problems(root, folder)
    if configured and not (root / folder).is_dir():
        return problems + [f".threnos/config.toml: paths.principles names {folder}, which is not a folder"]
    files = principles_files(root, folder)
    if not files:
        return problems
    by_number = {one.number: one for one in records}
    cited, labels, complete = set(), {}, True
    for path in files:
        name = f"{folder}/{path.name}"
        found, body = principles_front_problems(name, path.read_text(), config)
        problems += found
        if body is None:
            complete = False
            continue
        sections, bad, has_section = principle_sections(body)
        if not has_section:
            problems.append(f"{name}: no ## Principles section, so no principle in it is checked")
        for heading in bad:
            problems.append(f"{name}: {heading!r} is not a principle heading. Write ### <label>. <title>, such as ### P1. Title")
        for label, lines in sections:
            if label in labels:
                where = "twice in this file" if labels[label] == name else f"also in {labels[label]}"
                problems.append(f"{name}: label {label} is used {where}. Labels are unique across {folder}/")
            else:
                labels[label] = name
            found = next((line for line in lines if line.startswith("Records:")), None)
            if found is None:
                problems.append(f"{name}: {label} has no Records line. List the records it comes from, or none")
                continue
            for number in re.findall(r"\b\d{4}\b", found):
                target = by_number.get(number)
                if target is None:
                    problems.append(f"{name}: {label} cites {number}, which is not a record")
                elif target.front.get("status") in ("superseded", "withdrawn"):
                    problems.append(f"{name}: {label} cites {number}, which is {target.front['status']}. Update the principle")
                cited.add(number)
    if not complete:
        return problems
    for one in records:
        if (
            one.front.get("category") == "behavior"
            and one.front.get("status") == "accepted"
            and one.number not in cited
            and one.front.get("principle") != "none"
        ):
            problems.append(
                f"{one.file}: no principle cites this record. Cite it in a principles file in {folder}/, or set principle: none"
            )
    return problems


def check(root, require_architecture=True):
    """Return (problems, notes) for the project at root."""
    records, problems = load_records(root)
    components, contracts_root = load_architecture(root)
    contracts = load_contracts(root, contracts_root)
    if components is None:
        contracts = {}
        if require_architecture:
            problems.append(f"{root / 'architecture.yaml'} does not exist. Every project needs one, and affects ids and contract citations are checked against it")
    config, config_error = load_toml(root / ".threnos" / "config.toml")
    if config_error:
        problems.append(config_error)
    by_number = {one.number: one for one in records}
    notes = []
    for one in records:
        problems += field_problems(one) + affects_problems(one, components) + link_problems(one, by_number)
        problems += citation_problems(one, contracts) + approval_gate_problems(one, config)
        notes += [note for note in (uncited_note(one, contracts), unrecorded_note(one), language_note(one)) if note]
    problems += approvals_problems(config, ".threnos/config.toml") + paths_problems(config, ".threnos/config.toml")
    problems += principles_problems(root, records, config)
    if "identity" in config:
        problems.append(".threnos/config.toml: identity is user-only. Set it in .threnos/local.toml or the global file")
    architecture = yaml.safe_load((root / "architecture.yaml").read_text()) or {} if (root / "architecture.yaml").is_file() else {}
    problems += ledger.ledger_problems(root, config, architecture)
    problems += layout.acceptance_problems(root, architecture) + layout.contracts_problems(root, architecture)
    return sorted(problems), notes


def main_settings(root):
    problems, warnings = settings_problems(root)
    for warning in warnings:
        print("warning:", warning, file=sys.stderr)
    if problems:
        print("found problems:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    return 0


def main(args):
    verbose = "-v" in args
    paths = [each for each in args if each not in ("-v", "--framework", "--settings")]
    if "--settings" in args:
        return main_settings(Path(paths[0]) if paths else Path("."))
    problems, notes = check(Path(paths[0]) if paths else Path("."), require_architecture="--framework" not in args)
    unrecorded = [note for note in notes if note.endswith(UNRECORDED)]
    language = [note for note in notes if LANGUAGE in note]
    uncited = [note for note in notes if note not in unrecorded and note not in language]
    if verbose:
        for note in notes:
            print("note:", note)
    else:
        if uncited:
            print(f"records that list a component whose contract does not cite them: {len(uncited)}, see check.py -v")
        if unrecorded:
            print(f"accepted records with approval unrecorded: {len(unrecorded)}, see check.py -v")
        if language:
            print(f"records that name language-specific constructs: {len(language)}, see check.py -v")
    if problems:
        print("found problems:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    print("decision records are consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
