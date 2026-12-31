import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).parents[1]))
import ci_investigate  # noqa: E402
import issue_fixer  # noqa: E402


def test_excerpt_keeps_the_end_of_each_failed_job():
    log = "".join(
        f"{job}\tRun tests\t2026-01-01T10:00:00.0000000Z {job} line {i}\n"
        for job in ("backend", "frontend")
        for i in range(500)
    )
    text = ci_investigate.excerpt(log, size=400)
    assert "=== backend" in text and "=== frontend" in text
    assert "backend line 499" in text and "frontend line 499" in text
    assert "line 0\n" not in text and "2026-01-01" not in text
    assert len(text) < 500


def test_excerpt_of_an_empty_or_plain_log():
    assert ci_investigate.excerpt("") == ""
    assert "Error: boom" in ci_investigate.excerpt("Error: boom")


def test_report_shows_the_patch_only_when_there_is_one():
    assert "git apply" not in ci_investigate.report("network problem", "")
    assert "+fixed" in ci_investigate.report("typo", "+fixed\n")


def diagnosis(evidence):
    fields = {"cause": "x was wrong.", "change": "set x to 2", "confidence": "high"}
    return json.dumps({**fields, "evidence": evidence})


def test_evidence_must_come_from_the_log():
    context = {"log": "AssertionError: x is 1"}
    parse = ci_investigate.issue_fixer.parse
    assert parse(diagnosis("x is 1"), ci_investigate.Diagnosis, context).evidence == "x is 1"
    with pytest.raises(ValidationError, match="not in the log"):
        parse(diagnosis("KeyError: y"), ci_investigate.Diagnosis, context)


def test_main_writes_the_answer_and_the_patch(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("x = 1\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    monkeypatch.chdir(repo)
    (tmp_path / "log").write_text("job\tstep\tAssertionError: x is 1\n")
    for name, file in [
        ("LOG_FILE", "log"),
        ("PATCH_FILE", "patch"),
        ("GITHUB_STEP_SUMMARY", "s"),
        ("REPORT_FILE", "r"),
    ]:
        monkeypatch.setenv(name, str(tmp_path / file))

    arguments = '{"path": "app.py", "old": "x = 1", "new": "x = 2"}'
    call = {"id": "1", "function": {"name": "edit_file", "arguments": arguments}}
    replies = iter([{"tool_calls": [call]}, {"content": diagnosis("AssertionError: x is 1")}])
    monkeypatch.setattr(issue_fixer, "api_ask", lambda messages: next(replies))

    ci_investigate.main()

    assert "+x = 2" in (tmp_path / "patch").read_text()
    assert "x was wrong." in (tmp_path / "s").read_text()
    assert (tmp_path / "r").read_text() == (tmp_path / "s").read_text()
