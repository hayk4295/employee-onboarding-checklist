import copy
import csv
from datetime import date
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest

from onboarding_checklist import compile_plan, csv_cell

ROOT = Path(__file__).resolve().parent


class ChecklistTest(unittest.TestCase):
    def setUp(self):
        self.template = json.loads((ROOT / "template.json").read_text())
        self.intake = json.loads((ROOT / "intake.json").read_text())
        self.check_date = date(2026, 12, 17)

    def plan(self):
        return compile_plan(self.template, self.intake, self.check_date)

    def test_role_status_holiday_and_overdue(self):
        result = self.plan()
        self.assertEqual(result["summary"], {"complete": 1, "ready": 1, "blocked": 2, "overdue": 2})
        rows = {x["task_id"]: x for x in result["tasks"]}
        self.assertNotIn("dev-tools", rows)
        self.assertEqual(rows["mfa"]["due"], "2026-12-15")
        self.assertEqual(rows["desk-tools"]["blocked_by"], ["mfa"])
        self.assertFalse(rows["handoff"]["overdue"])

    def test_reject_completion_before_prerequisite(self):
        self.intake["completed"].append("handoff")
        with self.assertRaisesRegex(ValueError, "prerequisite"):
            self.plan()

    def test_invalid_dependency_and_cycle(self):
        original = copy.deepcopy(self.template)
        self.template["tasks"][0]["requires"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.plan()
        self.template = original
        self.template["tasks"][0]["requires"] = ["mfa"]
        self.template["tasks"][1]["requires"] = ["inventory"]
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.plan()

    def test_formula_like_csv_cells_are_escaped(self):
        self.assertEqual(csv_cell(" =1+1"), "' =1+1")
        self.assertEqual(csv_cell("\ttext"), "'\ttext")
        self.assertEqual(csv_cell("plain text"), "plain text")

    def test_real_csv_cli(self):
        command = [sys.executable, str(ROOT / "onboarding_checklist.py"),
                   str(ROOT / "template.json"), str(ROOT / "intake.json"),
                   "--as-of", "2026-12-17", "--format", "csv"]
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        rows = list(csv.DictReader(StringIO(result.stdout)))
        self.assertEqual([x["task_id"] for x in rows], ["inventory", "mfa", "desk-tools", "handoff"])
        self.assertEqual(rows[2]["status"], "blocked")
