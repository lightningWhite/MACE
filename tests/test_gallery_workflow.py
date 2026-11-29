"""The gallery workflow and issue form, checked as files.

The scripts' behaviour is in test_gallery_scripts.py. These tests pin the
properties of the YAML that make it safe, so an edit that quietly widens a
permission or interpolates issue text into a shell line fails loudly.
"""

import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "gallery"))

import importlib  # noqa: E402

parser = importlib.import_module("parse_submission")

WORKFLOW = ROOT / ".github" / "workflows" / "gallery.yml"
FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / "gallery-submission.yml"


def workflow() -> dict[Any, Any]:
    loaded: dict[Any, Any] = yaml.safe_load(WORKFLOW.read_text())
    return loaded


def test_no_expression_is_ever_interpolated_into_a_shell_line() -> None:
    for job in workflow()["jobs"].values():
        for step in job["steps"]:
            assert "${{" not in step.get("run", ""), step


def test_every_action_is_pinned_to_a_full_commit_sha() -> None:
    for job in workflow()["jobs"].values():
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", step["uses"]), step


def test_privileges_are_split_and_the_trigger_is_the_maintainer_label() -> None:
    flow = workflow()
    assert flow["permissions"] == {}
    jobs = flow["jobs"]
    assert jobs["vet"]["permissions"] == {"contents": "read"}
    assert set(jobs["report"]["permissions"]) == {"contents", "issues"}
    assert jobs["publish"]["permissions"]["contents"] == "write"
    assert "gallery-check" in jobs["vet"]["if"]
    # YAML 1.1 reads the key `on` as True.
    assert flow[True] == {"issues": {"types": ["labeled"]}}


def test_only_the_publish_job_can_write_contents() -> None:
    for name, job in workflow()["jobs"].items():
        wrote = job["permissions"].get("contents") == "write"
        assert wrote == (name == "publish")


def test_the_issue_form_headings_are_the_ones_the_parser_reads() -> None:
    form = yaml.safe_load(FORM.read_text())
    labels = {
        item["attributes"]["label"]
        for item in form["body"]
        if item["type"] != "markdown"
    }
    assert labels == {
        parser.F_TITLE,
        parser.F_REPO,
        parser.F_PATH,
        parser.F_COMMIT,
        parser.F_RIGHTS,
        parser.F_NOTES,
    }
    # The form may apply its own label but never the one that starts a check.
    assert form["labels"] == ["gallery-submission"]
