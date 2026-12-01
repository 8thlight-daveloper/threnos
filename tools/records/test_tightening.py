import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import ledger
import tightening

UNIT = "contracts/specifications/plan/decoder"
ARCHITECTURE = {"components": [{"name": "plan/decoder"}]}
CASES = [{"name": "empty", "source": "0010", "input": [], "accepts": ["a"]}]


class AddsCases(unittest.TestCase):
    def test_a_list_may_gain_elements_anywhere(self):
        self.assertTrue(tightening.adds_cases([1, 2], [0, 1, 3, 2, 4]))

    def test_a_list_may_not_lose_reorder_or_change_elements(self):
        self.assertFalse(tightening.adds_cases([1, 2], [2]))
        self.assertFalse(tightening.adds_cases([1, 2], [2, 1]))
        self.assertFalse(tightening.adds_cases([{"a": 1}], [{"a": 2}]))

    def test_an_existing_case_may_not_gain_an_accepted_input(self):
        changed = [dict(CASES[0], accepts=["a", "b"])]
        self.assertFalse(tightening.adds_cases(CASES, changed))

    def test_a_mapping_keeps_its_keys_and_extends_its_lists(self):
        old = {"version": 1, "cases": [1]}
        self.assertTrue(tightening.adds_cases(old, {"version": 1, "cases": [1, 2]}))
        self.assertFalse(tightening.adds_cases(old, {"version": 2, "cases": [1, 2]}))
        self.assertFalse(tightening.adds_cases(old, {"version": 1, "cases": [1], "extra": 0}))


class Problems(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.write("contracts/specifications/plan/decoder/contract.md", "# Decoder\n")
        self.write("contracts/fixtures/plan/decoder/cases.json", json.dumps(CASES))
        self.write("contract-tests/runner/plan/decoder/suite.go", "package suite\n")
        self.write("contract-tests/wiring/plan/decoder/wiring_test.go", "package wiring\n")
        for command in (["init", "-q"], ["add", "."], ["-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "base"]):
            subprocess.run(["git", *command], cwd=self.root, check=True)
        self.approved = ledger.unit_digest(self.root, ARCHITECTURE, UNIT)

    def tearDown(self):
        self.temporary.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def problems(self, approved=None):
        return tightening.problems(self.root, ARCHITECTURE, UNIT, approved or self.approved)

    def test_an_unchanged_contract_passes(self):
        self.assertEqual(self.problems(), [])

    def test_an_added_case_passes(self):
        self.write("contracts/fixtures/plan/decoder/cases.json", json.dumps(CASES + [{"name": "one", "source": "0010"}]))
        self.assertEqual(self.problems(), [])

    def test_a_new_yaml_file_passes_and_a_new_text_file_does_not(self):
        self.write("contracts/fixtures/plan/decoder/more.yaml", "- name: two\n")
        self.assertEqual(self.problems(), [])
        self.write("contracts/fixtures/plan/decoder/notes.txt", "x\n")
        self.assertTrue(any("not JSON or YAML" in each for each in self.problems()))

    def test_a_changed_case_fails(self):
        self.write("contracts/fixtures/plan/decoder/cases.json", json.dumps([dict(CASES[0], accepts=["b"])]))
        self.assertTrue(any("changes or removes" in each for each in self.problems()))

    def test_a_removed_fixture_fails(self):
        (self.root / "contracts/fixtures/plan/decoder/cases.json").unlink()
        self.assertTrue(any("removed" in each for each in self.problems()))

    def test_a_change_outside_the_fixtures_fails(self):
        self.write("contracts/specifications/plan/decoder/contract.md", "# Decoder\n\nAn exception.\n")
        self.assertTrue(any("only the fixtures may change" in each for each in self.problems()))

    def test_head_must_match_the_approval(self):
        self.assertTrue(any("does not match its approval" in each for each in self.problems(approved="sha256:other")))


if __name__ == "__main__":
    unittest.main()
