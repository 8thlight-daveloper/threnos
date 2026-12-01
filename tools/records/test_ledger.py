import datetime
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import approve
import check
import ledger

ARCHITECTURE = "components:\n  - name: plan/decoder\nmodel: model\n"
PERSON = {"kind": "person", "name": "Dana"}
AUTHOR = {"kind": "agent", "harness": "claude-code", "session": "aaa"}
REVIEWER = {"kind": "agent", "harness": "claude-code", "session": "bbb"}

_HOME = None
_PATCH = None


def setUpModule():
    global _HOME, _PATCH
    _HOME = tempfile.TemporaryDirectory()
    _PATCH = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": _HOME.name})
    _PATCH.start()


def tearDownModule():
    _PATCH.stop()
    _HOME.cleanup()


def write(root, files):
    for name, text in files.items():
        path = Path(root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


UNIT = "contracts/specifications/plan/decoder"
ARCH = {"contracts_root": "contracts", "contract_tests_root": "contract-tests", "model": "model"}


def contract_files(text, component="plan/decoder"):
    return {
        f"contracts/specifications/{component}/contract.md": text,
        f"contracts/fixtures/{component}/cases.json": "[]\n",
        f"contract-tests/runner/{component}/suite.go": "package suite\n",
        f"contract-tests/wiring/{component}/wire_test.go": "package wiring\n",
    }


def entry(root, gate, unit, approver=PERSON, author=None, **changes):
    found = {"gate": gate, "unit": unit, "approver": approver, "date": datetime.date(2026, 11, 11)}
    if gate != "build":
        found["hash"] = ledger.unit_digest(Path(root), ARCH, unit)
    if author:
        found["author"] = author
    return {**found, **changes}


class LedgerChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        write(self.root, {
            "architecture.yaml": ARCHITECTURE,
            **contract_files("Decodes.\n"),
            "contract-tests/harness/helper.go": "package harness\n",
            "acceptance/scenarios/a.yaml": "name: a\n",
            "model/model.go": "package model\n",
        })

    def everything(self, **per_gate):
        return [
            entry(self.root, "contracts", UNIT, **per_gate.get("contracts", {})),
            entry(self.root, "acceptance", "acceptance", **per_gate.get("acceptance", {})),
            entry(self.root, "architecture", "architecture.yaml", **per_gate.get("architecture", {})),
            entry(self.root, "model", "model", **per_gate.get("model", {})),
        ]

    def problems(self, entries, config=None):
        text = "approvals: []\n" if not entries else None
        if entries:
            import yaml
            text = yaml.safe_dump({"approvals": entries}, sort_keys=False)
        write(self.root, {".threnos/approvals.yaml": text})
        architecture = {"contracts_root": "contracts", "model": "model"}
        return ledger.ledger_problems(self.root, config or {}, architecture)

    def assertProblem(self, problems, fragment):
        self.assertTrue(any(fragment in each for each in problems), f"{fragment!r} not in {problems}")

    def test_no_ledger_means_no_checks(self):
        self.assertEqual(ledger.ledger_problems(self.root, {}, {"model": "model"}), [])

    def test_a_complete_ledger_passes(self):
        self.assertEqual(self.problems(self.everything()), [])

    def test_a_specification_folder_is_a_unit_and_the_harness_is_not(self):
        known = ledger.units(self.root, {"model": "model"})
        self.assertEqual(known["contracts"], [UNIT])

    def test_a_unit_with_no_entry_is_reported(self):
        problems = self.problems(self.everything()[:3])
        self.assertProblem(problems, "model model has no approval. Run: nix run .#approve -- model model")

    def test_a_unit_that_changed_after_approval_is_reported(self):
        entries = self.everything()
        write(self.root, {"contracts/fixtures/plan/decoder/cases.json": "[1]\n"})
        self.assertProblem(self.problems(entries), f"contracts {UNIT} changed since it was approved on 2026-11-11")

    def test_a_new_file_in_a_unit_changes_its_hash(self):
        entries = self.everything()
        write(self.root, {"acceptance/runner/run.go": "package runner\n"})
        self.assertProblem(self.problems(entries), "acceptance acceptance changed")

    def test_an_unknown_unit_is_reported(self):
        entries = self.everything() + [{**entry(self.root, "contracts", UNIT), "unit": "contracts/ghost"}]
        self.assertProblem(self.problems(entries), "is not a contracts unit in this project")

    def test_two_entries_for_one_unit_are_reported(self):
        self.assertProblem(self.problems(self.everything() + [self.everything()[0]]), "has more than one entry")

    def test_an_approver_kind_outside_the_list_is_reported(self):
        problems = self.problems(self.everything(model={"approver": REVIEWER, "author": AUTHOR}))
        self.assertProblem(problems, "approver agent is not in approvals.model ['person']")

    def test_an_agent_may_approve_when_the_gate_allows_it_and_the_session_differs(self):
        config = {"approvals": {"model": ["person", "agent"]}}
        problems = self.problems(self.everything(model={"approver": REVIEWER, "author": AUTHOR}), config)
        self.assertEqual(problems, [])

    def test_the_author_may_not_approve_in_their_own_session(self):
        config = {"approvals": {"model": ["agent"]}}
        problems = self.problems(self.everything(model={"approver": AUTHOR, "author": AUTHOR}), config)
        self.assertProblem(problems, "the approving agent is the author's session")

    def test_the_same_harness_in_another_session_passes_by_default_and_fails_when_harness_is_required(self):
        entries = self.everything(model={"approver": REVIEWER, "author": AUTHOR})
        config = {"approvals": {"model": ["agent"]}}
        self.assertEqual(self.problems(entries, config), [])
        config["approvals"]["independence"] = "harness"
        self.assertProblem(self.problems(entries, config), "use the same harness")

    def test_an_agent_approval_needs_an_author(self):
        config = {"approvals": {"model": ["agent"]}}
        self.assertProblem(self.problems(self.everything(model={"approver": REVIEWER}), config), "needs an author")

    def test_a_person_may_approve_what_an_agent_wrote(self):
        self.assertEqual(self.problems(self.everything(model={"author": AUTHOR})), [])

    def test_a_party_needs_its_fields(self):
        problems = self.problems(self.everything(model={"approver": {"kind": "agent", "harness": "claude-code"}}))
        self.assertProblem(problems, "an agent approver needs session")
        problems = self.problems(self.everything(model={"approver": {"kind": "robot"}}))
        self.assertProblem(problems, "kind 'robot'")

    def test_the_date_must_parse(self):
        self.assertProblem(self.problems(self.everything(model={"date": "soon"})), "date must be a date")

    def test_a_build_entry_names_a_commit_and_needs_no_hash_or_author(self):
        build = entry(self.root, "build", "a" * 40)
        self.assertEqual(self.problems(self.everything() + [build]), [])
        bad = entry(self.root, "build", "main")
        self.assertProblem(self.problems(self.everything() + [bad]), "is a commit, as 7 to 40 hex digits")

    def test_an_agent_build_review_needs_the_gate_to_allow_it(self):
        build = entry(self.root, "build", "abc1234", approver=REVIEWER)
        self.assertProblem(self.problems(self.everything() + [build]), "approver agent is not in approvals.build")
        config = {"approvals": {"build": ["person", "agent"]}}
        self.assertEqual(self.problems(self.everything() + [build], config), [])

    def test_the_hash_ignores_editor_files_and_bytecode(self):
        before = ledger.digest(self.root / "model")
        write(self.root, {"model/.DS_Store": "x", "model/__pycache__/m.pyc": "x"})
        self.assertEqual(ledger.digest(self.root / "model"), before)

    def test_a_ledger_that_does_not_parse_is_reported(self):
        write(self.root, {".threnos/approvals.yaml": "approvals: [\n"})
        self.assertProblem(ledger.ledger_problems(self.root, {}, {}), "approvals.yaml:")

    def test_the_records_check_runs_the_ledger(self):
        write(self.root, {".threnos/approvals.yaml": "approvals: []\n"})
        problems, _ = check.check(self.root)
        self.assertProblem(problems, f"contracts {UNIT} has no approval")

    def test_identity_is_validated_where_a_user_may_set_it(self):
        self.assertEqual(check.local_problems({"identity": {"name": "Dana"}}), [])
        self.assertProblem(check.local_problems({"identity": {"name": ""}}), "identity.name must be a one-line name")
        self.assertProblem(check.local_problems({"identity": {"email": "x"}}), "identity.email is not a setting")
        self.assertProblem(check.local_problems({"identity": "Dana"}), "identity must be a table")

    def test_the_project_file_may_not_set_identity(self):
        write(self.root, {".threnos/config.toml": '[identity]\nname = "Dana"\n'})
        problems, _ = check.check(self.root)
        self.assertProblem(problems, "identity is user-only")
        problems, _ = check.settings_problems(self.root)
        self.assertProblem(problems, "identity is user-only")

    def test_the_global_file_may_set_identity_only(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "config.toml"
            path.write_text('[identity]\nname = "Dana"\n[approvals]\nmodel = ["agent"]\n')
            self.assertProblem(check.global_problems(path), "approvals is not a global setting")
            path.write_text("[identity\n")
            self.assertTrue(check.global_problems(path))
            self.assertEqual(check.global_problems(Path(home) / "missing.toml"), [])

    def test_the_global_path_follows_xdg_and_falls_back_to_home_config(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/x/y"}):
            self.assertEqual(check.global_config_path(), Path("/x/y/threnos/config.toml"))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("XDG_CONFIG_HOME", None)
            self.assertEqual(check.global_config_path(), Path.home() / ".config" / "threnos" / "config.toml")

    def test_independence_is_validated_in_settings(self):
        problems = check.approvals_problems({"approvals": {"independence": "never"}}, "config")
        self.assertProblem(problems, "independence must be session or harness")
        self.assertEqual(check.approvals_problems({"approvals": {"independence": "harness", "build": ["person"]}}, "c"), [])


class Approve(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "project"
        self.root.mkdir()
        self.home = Path(folder.name) / "home"
        patch = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.home)})
        patch.start()
        self.addCleanup(patch.stop)
        write(self.root, {
            "architecture.yaml": ARCHITECTURE,
            **contract_files("Decodes.\n"),
            "model/model.go": "package model\n",
        })

    def run_approve(self, *args, config=None, local=None, terminal=lambda: False, answers=()):
        if config is not None:
            write(self.root, {".threnos/config.toml": config})
        if local is not None:
            write(self.root, {".threnos/local.toml": local})
        self.asked = []
        replies = iter(answers)

        def ask(prompt):
            self.asked.append(prompt)
            return next(replies)

        return approve.main(["--root", str(self.root), *args], terminal=terminal, ask=ask)

    def set_global(self, text):
        write(self.home, {"threnos/config.toml": text})

    def read(self):
        import yaml
        return yaml.safe_load((self.root / ledger.LEDGER).read_text())["approvals"]

    def test_it_writes_an_entry_with_the_current_hash(self):
        self.assertEqual(self.run_approve("architecture", "--approver", "person:Dana", "--date", "2026-11-11"), 0)
        written = self.read()[0]
        self.assertEqual(written["unit"], "architecture.yaml")
        self.assertEqual(written["hash"], ledger.digest(self.root / "architecture.yaml"))
        self.assertEqual(written["approver"], {"kind": "person", "name": "Dana"})

    def test_a_gate_with_one_unit_needs_no_unit_name(self):
        self.assertEqual(self.run_approve("model", "--approver", "person:Dana"), 0)
        self.assertEqual(self.read()[0]["unit"], "model")

    def test_a_second_approval_replaces_the_first(self):
        self.run_approve("model", "--approver", "person:Dana")
        write(self.root, {"model/model.go": "package model\n\ntype T struct{}\n"})
        self.run_approve("model", "--approver", "person:Ana")
        entries = self.read()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["approver"]["name"], "Ana")
        self.assertEqual(entries[0]["hash"], ledger.digest(self.root / "model"))

    def test_an_entry_the_settings_reject_is_not_written(self):
        code = self.run_approve("model", "--approver", "agent:claude-code:bbb", "--author", "agent:claude-code:aaa")
        self.assertEqual(code, 1)
        self.assertFalse((self.root / ledger.LEDGER).exists())

    def test_a_local_list_lets_an_agent_write_and_a_warning_says_ci_will_fail(self):
        code = self.run_approve(
            "model", "--approver", "agent:claude-code:bbb", "--author", "agent:claude-code:aaa",
            config="", local='[approvals]\nmodel = ["agent"]\n',
        )
        self.assertEqual(code, 0)
        self.assertEqual(self.read()[0]["approver"]["kind"], "agent")
        problems, _ = check.check(self.root)
        self.assertTrue(any("approver agent is not in approvals.model" in each for each in problems), problems)

    def test_a_unit_that_is_not_one_is_refused(self):
        self.assertEqual(self.run_approve("contracts", "contracts/ghost", "--approver", "person:Dana"), 1)

    def test_a_gate_with_many_units_needs_a_name(self):
        write(self.root, contract_files("Other.\n", "plan/other"))
        self.assertEqual(self.run_approve("contracts", "--approver", "person:Dana"), 1)

    def stale_entry(self):
        self.run_approve("contracts", UNIT, "--approver", "person:Dana")
        self.run_approve("model", "--approver", "person:Dana")
        write(self.root, contract_files("Codec.\n", "plan/codec"))
        import shutil
        for folder in ("contracts/specifications", "contracts/fixtures", "contract-tests/runner", "contract-tests/wiring"):
            shutil.rmtree(self.root / folder / "plan/decoder")

    def test_remove_drops_the_entry_of_a_unit_that_is_gone_and_keeps_the_others(self):
        self.stale_entry()
        problems, _ = check.check(self.root)
        self.assertTrue(any(f"run: nix run .#approve -- --remove contracts {UNIT}" in each for each in problems), problems)
        self.assertEqual(self.run_approve("--remove", "contracts", UNIT), 0)
        self.assertEqual([(each["gate"], each["unit"]) for each in self.read()], [("model", "model")])

    def test_remove_refuses_while_the_unit_exists(self):
        self.run_approve("model", "--approver", "person:Dana")
        self.assertEqual(self.run_approve("--remove", "model", "model"), 1)
        self.assertEqual(len(self.read()), 1)

    def test_remove_refuses_when_there_is_no_entry_and_for_build(self):
        self.run_approve("model", "--approver", "person:Dana")
        self.assertEqual(self.run_approve("--remove", "contracts", "contracts/ghost"), 1)
        self.assertEqual(self.run_approve("--remove", "build", "abc1234"), 1)

    def test_remove_needs_a_unit_and_no_approver(self):
        self.assertEqual(self.run_approve("--remove", "contracts"), 1)

    def test_without_a_terminal_a_missing_approver_is_refused(self):
        self.set_global('[identity]\nname = "Dana"\n')
        self.assertEqual(self.run_approve("model"), 1)
        self.assertFalse((self.root / ledger.LEDGER).exists())
        self.assertEqual(self.asked, [])

    def test_at_a_terminal_the_global_name_is_confirmed_and_recorded(self):
        self.set_global('[identity]\nname = "Dana"\n')
        code = self.run_approve("model", terminal=lambda: True, answers=["y"])
        self.assertEqual(code, 0)
        self.assertEqual(self.asked, ["Approve model model as Dana? [y/N] "])
        self.assertEqual(self.read()[0]["approver"], {"kind": "person", "name": "Dana"})

    def test_the_project_name_beats_the_global_name(self):
        self.set_global('[identity]\nname = "Dana"\n')
        code = self.run_approve("model", local='[identity]\nname = "dana-client"\n', terminal=lambda: True, answers=["yes"])
        self.assertEqual(code, 0)
        self.assertEqual(self.read()[0]["approver"]["name"], "dana-client")

    def test_the_flag_beats_every_file_and_asks_nothing(self):
        self.set_global('[identity]\nname = "Dana"\n')
        code = self.run_approve("model", "--approver", "person:Ana", local='[identity]\nname = "x"\n', terminal=lambda: True)
        self.assertEqual(code, 0)
        self.assertEqual(self.asked, [])
        self.assertEqual(self.read()[0]["approver"]["name"], "Ana")

    def test_with_no_name_set_the_person_types_one(self):
        code = self.run_approve("model", terminal=lambda: True, answers=["Ana", "y"])
        self.assertEqual(code, 0)
        self.assertEqual(self.asked, ["Your name: ", "Approve model model as Ana? [y/N] "])
        self.assertEqual(self.read()[0]["approver"]["name"], "Ana")

    def test_anything_but_yes_writes_nothing(self):
        for answer in ("", "n", "maybe"):
            self.assertEqual(self.run_approve("model", terminal=lambda: True, answers=["Ana", answer]), 1)
        self.assertFalse((self.root / ledger.LEDGER).exists())

    def test_a_closed_terminal_or_an_interrupt_refuses_cleanly(self):
        for error in (EOFError, KeyboardInterrupt):
            def ask(prompt, error=error):
                raise error

            code = approve.main(["--root", str(self.root), "model"], terminal=lambda: True, ask=ask)
            self.assertEqual(code, 1)
        self.assertFalse((self.root / ledger.LEDGER).exists())

    def test_an_empty_typed_name_is_refused(self):
        self.assertEqual(self.run_approve("model", terminal=lambda: True, answers=["  "]), 1)

    def test_a_build_approval_names_the_commit_in_the_prompt(self):
        with mock.patch.object(approve, "head", return_value="a" * 40):
            self.run_approve("build", terminal=lambda: True, answers=["Ana", "y"])
        self.assertEqual(self.asked[1], f"Approve build {'a' * 40} as Ana? [y/N] ")

    def test_a_broken_global_file_is_reported_and_blocks_the_default(self):
        self.set_global("[identity\n")
        self.assertEqual(self.run_approve("model", terminal=lambda: True, answers=["y"]), 1)
        self.assertEqual(self.asked, [])

    def test_an_agent_approval_never_asks(self):
        config = '[approvals]\nmodel = ["agent"]\n'
        code = self.run_approve("model", "--approver", "agent:claude-code:bbb", "--author", "agent:claude-code:aaa", config=config)
        self.assertEqual(code, 0)
        self.assertEqual(self.asked, [])

    def test_a_malformed_party_is_refused(self):
        with self.assertRaises(SystemExit):
            self.run_approve("model", "--approver", "agent:claude-code")


class SplitContractUnit(unittest.TestCase):
    FILES = {
        "contracts/specifications/plan/decoder/contract.md": "Decodes.\n",
        "contracts/fixtures/plan/decoder/cases.json": "[]\n",
        "contract-tests/runner/plan/decoder/suite.go": "package decoder\n",
        "contract-tests/wiring/plan/decoder/wire_test.go": "package decoder\n",
    }
    ARCHITECTURE = {"contracts_root": "contracts", "contract_tests_root": "contract-tests", "model": "model"}
    UNIT = "contracts/specifications/plan/decoder"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        write(self.root, self.FILES)

    def digest(self):
        return ledger.unit_digest(self.root, self.ARCHITECTURE, self.UNIT)

    def test_the_specification_folder_is_the_unit(self):
        self.assertEqual(ledger.units(self.root, self.ARCHITECTURE)["contracts"], [self.UNIT])

    def test_a_change_in_any_of_the_four_folders_changes_the_hash(self):
        first = self.digest()
        for name in self.FILES:
            write(self.root, {name: "changed\n"})
            self.assertNotEqual(self.digest(), first, name)
            write(self.root, {name: self.FILES[name]})
            self.assertEqual(self.digest(), first, name)

    def test_a_missing_folder_changes_the_hash(self):
        first = self.digest()
        (self.root / "contract-tests/wiring/plan/decoder/wire_test.go").unlink()
        self.assertNotEqual(self.digest(), first)

    def test_the_harness_is_not_part_of_the_unit(self):
        first = self.digest()
        write(self.root, {"contract-tests/harness/load.go": "package harness\n"})
        self.assertEqual(self.digest(), first)

    def test_the_ledger_reports_a_change_after_approval(self):
        entries = [entry(self.root, "contracts", self.UNIT, hash=self.digest())]
        import yaml
        write(self.root, {".threnos/approvals.yaml": yaml.safe_dump({"approvals": entries}, sort_keys=False)})
        self.assertEqual(ledger.ledger_problems(self.root, {}, self.ARCHITECTURE), [])
        write(self.root, {"contract-tests/runner/plan/decoder/suite.go": "package decoder // edited\n"})
        found = ledger.ledger_problems(self.root, {}, self.ARCHITECTURE)
        self.assertTrue(any("changed since it was approved" in each for each in found), found)


if __name__ == "__main__":
    unittest.main()


class TighteningApproval(unittest.TestCase):
    AGENT = ("--approver", "agent:claude-code:bbb", "--author", "agent:claude-code:aaa")
    run_approve = Approve.run_approve
    read = Approve.read

    def setUp(self):
        Approve.setUp(self)
        import subprocess
        self.assertEqual(self.run_approve("contracts", UNIT, "--approver", "person:Dana"), 0)
        for command in (["init", "-q"], ["add", "."], ["-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "base"]):
            subprocess.run(["git", *command], cwd=self.root, check=True)

    def add_case(self):
        write(self.root, {"contracts/fixtures/plan/decoder/cases.json": '[{"name": "one", "source": "0010"}]\n'})

    def test_an_agent_approves_an_added_case_by_default(self):
        self.add_case()
        self.assertEqual(self.run_approve("contracts", UNIT, *self.AGENT, "--note", "One case, from 0010."), 0)
        self.assertEqual(self.read()[0]["approver"]["kind"], "agent")
        problems = ledger.ledger_problems(self.root, {}, {"components": [{"name": "plan/decoder"}], "model": "model"})
        self.assertFalse(any("contracts" in each for each in problems), problems)

    def test_a_tightening_approval_needs_a_note_and_an_author(self):
        self.add_case()
        self.assertEqual(self.run_approve("contracts", UNIT, "--approver", "agent:claude-code:bbb", "--note", "One case."), 1)
        self.assertEqual(self.run_approve("contracts", UNIT, *self.AGENT), 1)

    def test_a_change_outside_the_fixtures_is_refused(self):
        write(self.root, {f"{UNIT}/contract.md": "Decodes, except on Sundays.\n"})
        self.assertEqual(self.run_approve("contracts", UNIT, *self.AGENT, "--note", "None."), 1)

    def test_a_project_can_require_a_person(self):
        self.add_case()
        code = self.run_approve("contracts", UNIT, *self.AGENT, "--note", "One case.", config='[approvals]\ntightening = ["person"]\n')
        self.assertEqual(code, 1)

    def test_the_records_check_wants_a_note_on_a_tightening_entry(self):
        found = entry(self.root, "contracts", UNIT, approver=REVIEWER, author=AUTHOR)
        problems = ledger.entry_problems(found, {"contracts": [UNIT]}, ["person"], "session", ledger.DEFAULT_TIGHTENING)
        self.assertTrue(any("needs a note" in each for each in problems), problems)
        problems = ledger.entry_problems({**found, "note": "One case."}, {"contracts": [UNIT]}, ["person"], "session", ledger.DEFAULT_TIGHTENING)
        self.assertEqual(problems, [])
