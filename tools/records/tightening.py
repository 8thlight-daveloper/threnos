"""Prove that a change to a contract only adds whole cases to its fixtures. See ADR 0160."""
import io
import json
import subprocess
import tarfile
import tempfile
from pathlib import Path

import yaml

import layout
import ledger

DATA = {".json", ".yaml", ".yml"}


def parse(path):
    text = path.read_text()
    return json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)


def adds_elements(old, new):
    """True when new holds every element of old, in order and equal, plus any others anywhere."""
    if not isinstance(old, list) or not isinstance(new, list):
        return False
    remaining = iter(new)
    return all(any(each == candidate for candidate in remaining) for each in old)


def adds_cases(old, new):
    """True when new equals old with whole elements added to its top-level lists."""
    if isinstance(old, list):
        return adds_elements(old, new)
    if isinstance(old, dict):
        if not isinstance(new, dict) or set(old) != set(new):
            return False
        return all(
            adds_elements(value, new[key]) if isinstance(value, list) else value == new[key] for key, value in old.items()
        )
    return old == new


def files_under(folder):
    return {each.relative_to(folder).as_posix(): each for each in sorted(folder.rglob("*")) if each.is_file()} if folder.is_dir() else {}


def fixture_problems(label, old_file, new_file):
    if old_file is None:
        return [] if new_file.suffix in DATA else [f"{label}: a new file that is not JSON or YAML"]
    if new_file is None:
        return [f"{label}: removed"]
    if old_file.read_bytes() == new_file.read_bytes():
        return []
    if new_file.suffix not in DATA:
        return [f"{label}: changed, and only JSON and YAML fixtures can be compared as data"]
    try:
        old, new = parse(old_file), parse(new_file)
    except (ValueError, yaml.YAMLError) as error:
        return [f"{label}: does not parse: {error}"]
    return [] if adds_cases(old, new) else [f"{label}: changes or removes existing content"]


def folder_problems(old_folder, new_folder, root, fixtures):
    old, new = files_under(old_folder), files_under(new_folder)
    label = new_folder.relative_to(root).as_posix()
    problems = []
    for name in sorted(set(old) | set(new)):
        where = f"{label}/{name}"
        if fixtures:
            problems += fixture_problems(where, old.get(name), new.get(name))
        elif name not in old or name not in new or old[name].read_bytes() != new[name].read_bytes():
            problems.append(f"{where}: changed, and only the fixtures may change in a tightening approval")
    return problems


def head_copy(root, folders, into):
    """Extract the folders as they are at HEAD into the directory `into`."""
    paths = [folder.relative_to(root).as_posix() for folder in folders]
    listed = subprocess.run(["git", "ls-tree", "-r", "--name-only", "HEAD", "--", *paths], cwd=root, capture_output=True, text=True, check=True).stdout.split()
    if not listed:
        return
    archive = subprocess.run(["git", "archive", "HEAD", "--", *paths], cwd=root, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(into, filter="data")


def problems(root, architecture, unit, approved_hash):
    """Return why the change to a contract unit is not a tightening change, or [] when it is."""
    root = Path(root)
    contracts_root, _ = layout.contract_roots(architecture)
    component = unit[len(f"{contracts_root}/{layout.SPECIFICATIONS}/"):]
    folders = layout.mirror_folders(root, architecture, component)
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary)
        try:
            head_copy(root, folders, base)
        except subprocess.CalledProcessError as error:
            return [f"{unit}: cannot read the contract at HEAD: {error.stderr.strip() if error.stderr else error}"]
        if approved_hash is None:
            return [f"{unit}: has no approval to tighten from. A first approval goes to whoever approvals.contracts lists"]
        if ledger.unit_digest(base, architecture, unit) != approved_hash:
            return [f"{unit}: at HEAD it does not match its approval, so the change does not start from approved content"]
        found = []
        for index, folder in enumerate(folders):
            found += folder_problems(base / folder.relative_to(root), folder, root, fixtures=index == 1)
        return found
